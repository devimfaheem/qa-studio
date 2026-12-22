from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_or_404
from ..llm import cloud, ollama, service, store
from ..llm.providers import PROVIDERS
from ..llm.prompts import DEFAULTS
from ..models import TestCase
from .. import schemas as s

router = APIRouter(prefix="/api/llm", tags=["llm"])


async def _call(coro):
    try:
        return await coro
    except ollama.OllamaError as e:
        code = 502 if "invalid JSON" in str(e) else 503
        raise HTTPException(code, str(e)) from e


def _need_key(cfg: dict):
    if not cfg["api_key"]:
        raise HTTPException(400, "Save an API key first")


def _prompt_name(name: str) -> str:
    if name not in DEFAULTS:
        raise HTTPException(404, f"Unknown prompt '{name}'. Valid: {', '.join(DEFAULTS)}")
    return name

# --- settings / models ---
@router.get("/settings", response_model=s.ModelSettings)
def get_settings(db: Session = Depends(get_db)):
    return store.get_model(db)

@router.put("/settings", response_model=s.ModelSettings)
def put_settings(body: s.ModelSettingsIn, db: Session = Depends(get_db)):
    return store.set_model(db, body.name, body.options, body.provider, body.base_url, body.api_key)

@router.delete("/settings/key", response_model=s.ModelSettings)
def delete_key(db: Session = Depends(get_db)):
    return store.delete_key(db)

@router.get("/providers")
def providers():
    return [{"id": k, **v} for k, v in PROVIDERS.items()]

@router.post("/test")
async def test_connection(db: Session = Depends(get_db)):
    """One tiny structured call with the saved settings."""
    cfg = store.get_llm(db)
    schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}
    system, user = "Reply with JSON only.", 'Reply with {"ok": true}.'
    if cfg["provider"] == "ollama":
        await _call(ollama.chat_json(cfg["name"], system, user, schema, cfg["options"]))
    else:
        _need_key(cfg)
        await _call(cloud.chat_json(cfg, system, user, schema))
    return {"ok": True, "model": cfg["name"]}

@router.get("/models")
async def models(db: Session = Depends(get_db)):
    cfg = store.get_llm(db)
    if cfg["provider"] == "ollama":
        return await _call(ollama.list_models())
    _need_key(cfg)
    return await _call(cloud.list_models(cfg))

@router.post("/models/pull")
async def pull(body: s.PullIn):
    return await _call(ollama.pull_model(body.name))

@router.post("/benchmark")
async def benchmark(body: s.BenchmarkIn, db: Session = Depends(get_db)):
    cfg = store.get_model(db)
    if cfg["provider"] != "ollama":
        raise HTTPException(400, "The benchmark measures local Ollama models only")
    return await _call(ollama.benchmark(body.name or cfg["name"], cfg["options"]))

# --- prompt templates ---
@router.get("/prompts", response_model=dict[str, s.PromptOut])
def list_prompts(db: Session = Depends(get_db)):
    return store.get_prompts(db)

@router.put("/prompts/{name}", response_model=s.PromptOut)
def put_prompt(name: str, body: s.PromptIn, db: Session = Depends(get_db)):
    store.set_prompt(db, _prompt_name(name), body.template)
    return store.get_prompts(db)[name]

@router.delete("/prompts/{name}", response_model=s.PromptOut)
def reset_prompt(name: str, db: Session = Depends(get_db)):
    store.reset_prompt(db, _prompt_name(name))
    return store.get_prompts(db)[name]

# --- authoring (returns drafts; nothing is saved) ---
@router.post("/generate", response_model=s.DraftsOut)
async def generate(body: s.GenerateIn, db: Session = Depends(get_db)):
    drafts = await _call(service.generate(db, body))
    return {"model": store.get_model(db)["name"], "drafts": drafts}

@router.post("/edge-cases", response_model=s.DraftsOut)
async def edge_cases(body: s.EdgeCasesIn, db: Session = Depends(get_db)):
    drafts = await _call(service.edge_cases(db, body))
    return {"model": store.get_model(db)["name"], "drafts": drafts}

@router.post("/test-cases/{tc_id}/update", response_model=s.UpdateDraftOut)
async def update_test(tc_id: int, body: s.UpdateIn, db: Session = Depends(get_db)):
    tc = get_or_404(db, TestCase, tc_id)
    draft = await _call(service.update(db, tc, body.instruction))
    if draft is None:
        raise HTTPException(502, "Model did not return a usable test case")
    return {"model": store.get_model(db)["name"], "test_case_id": tc.id,
            "base_version": tc.version, "draft": draft}
