"""Test-authoring tasks. Returns unsaved drafts; the client reviews then saves via the CRUD API.

Never pass credentials here: only app name/URL and test text reach the model.
"""
import json
import re
from pydantic import ValidationError
from sqlalchemy.orm import Session
from ..models import Application, TestCase
from .. import schemas as s
from . import cloud, ollama, page, store
from .ground import ground
from .prompts import render

MAX_INPUT_CHARS = 12000  # keeps prompt + output inside an ~8k-token context
MAX_EXISTING = 40
# small models sometimes copy a whole section of the page snapshot into "expected"
_SNAPSHOT = re.compile(r"\s*(Page title|Headings|Links|Buttons|Input fields|Visible text):", re.I)

TESTS_SCHEMA = {
    "type": "object",
    "properties": {"tests": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "description": {"type": "string"},
            "priority": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
            "tags": {"type": "array", "items": {"type": "string"}},
            "steps": {"type": "array", "items": {"type": "string"}},
            "expected": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["title", "description", "priority", "steps", "expected"],
    }}},
    "required": ["tests"],
}


def _clip(text: str | None, n: int = MAX_INPUT_CHARS) -> str:
    text = (text or "").strip()
    return text if len(text) <= n else text[:n] + "\n[truncated]"


async def _app_ctx(db: Session, app_id: int | None) -> tuple[dict, page.PageInfo | None]:
    app = db.get(Application, app_id) if app_id else None
    info = await page.snapshot(app.base_url) if app else None
    return {"app_name": app.name if app else "(unspecified)", "base_url": app.base_url if app else "-",
            "page": info.summary if info else "(not available)"}, info


def _to_drafts(items: list, ac: str | None, folder_id: int | None) -> list[s.TestCaseIn]:
    drafts = []
    for it in items:
        if not isinstance(it, dict):
            continue
        try:
            drafts.append(s.TestCaseIn(
                title=str(it.get("title", "")).strip()[:255] or "Untitled test",
                description=str(it.get("description") or "").strip() or None,
                priority=it.get("priority") if it.get("priority") in ("low", "medium", "high", "critical") else "medium",
                tags=[str(t).strip().lower()[:40] for t in it.get("tags", []) if str(t).strip()][:5],
                steps=[str(x) for x in it.get("steps", []) if str(x).strip()],
                expected=[str(x) for x in it.get("expected", []) if str(x).strip() and not _SNAPSHOT.match(str(x))],
                acceptance_criteria=ac, folder_id=folder_id, status="draft"))
        except ValidationError:
            continue
    return [d for d in drafts if d.steps]


async def _run(db: Session, prompt_name: str, temp_boost: float = 0, **values) -> list:
    cfg = store.get_llm(db)
    if cfg["provider"] != "ollama" and not (cfg["api_key"] and cfg["name"]):
        raise ollama.OllamaError("Choose a model and save an API key in Settings first")
    if temp_boost:
        cfg["options"]["temperature"] = min(1.0, cfg["options"].get("temperature", 0.2) + temp_boost)
    user = render(store.get_prompt(db, prompt_name), **values)
    system = store.get_prompt(db, "system")
    last_err = None
    for _ in range(2):  # small models occasionally emit broken JSON; retry once
        try:
            if cfg["provider"] == "ollama":
                data = await ollama.chat_json(cfg["name"], system, user, TESTS_SCHEMA, cfg["options"])
            else:
                data = await cloud.chat_json(cfg, system, user, TESTS_SCHEMA)
            return data.get("tests", []) if isinstance(data, dict) else []
        except ollama.OllamaError as e:
            last_err = e
            if "invalid JSON" not in str(e):
                break
    raise last_err


async def _one_draft(db: Session, prompt_name: str, req: s.GenerateIn, **values) -> list[s.TestCaseIn]:
    """Exactly one test per request. Retries warmer if nothing usable comes back."""
    ctx, info = await _app_ctx(db, req.application_id)
    ac = _clip(req.acceptance_criteria)
    for boost in (0, 0.4):
        items = await _run(db, prompt_name, temp_boost=boost, acceptance_criteria=ac, **ctx, **values)
        drafts = ground(_to_drafts(items, req.acceptance_criteria, req.folder_id), info, ac)
        if drafts:
            return drafts[:1]
    return []


async def generate(db: Session, req: s.GenerateIn) -> list[s.TestCaseIn]:
    return await _one_draft(db, "generate", req)


async def edge_cases(db: Session, req: s.EdgeCasesIn) -> list[s.TestCaseIn]:
    titles = list(req.existing_titles)
    if req.folder_id is not None:  # also avoid duplicating what's already in the folder
        titles += [t.title for t in db.query(TestCase).filter(TestCase.folder_id == req.folder_id)]
    existing = "\n".join(f"- {t}" for t in dict.fromkeys(titles[:MAX_EXISTING])) or "(none)"
    drafts = await _one_draft(db, "edge_cases", req, existing=_clip(existing, 3000))
    for d in drafts:
        d.tags = list(dict.fromkeys(d.tags + ["edge-case"]))
    seen = {t.lower() for t in titles}
    return [d for d in drafts if d.title.lower() not in seen]


async def update(db: Session, tc: TestCase, instruction: str) -> s.TestCaseIn | None:
    current = {k: getattr(tc, k) for k in ("title", "description", "priority", "tags", "steps", "expected")}
    if tc.acceptance_criteria:
        current["acceptance_criteria"] = _clip(tc.acceptance_criteria, 4000)
    fields = ("title", "description", "priority", "steps", "expected")
    drafts = []
    for boost in (0, 0.4):  # small models sometimes echo the input; retry warmer once
        items = await _run(db, "update", temp_boost=boost, test=json.dumps(current, indent=1),
                           instruction=_clip(instruction, 2000))
        drafts = _to_drafts(items[:1], tc.acceptance_criteria, tc.folder_id)
        if drafts and any(getattr(drafts[0], k) != current[k] for k in fields):
            break
    if not drafts:
        return None
    if "tag" not in instruction.lower():  # small models invent tags; keep the user's
        drafts[0].tags = list(tc.tags or [])
    return drafts[0]
