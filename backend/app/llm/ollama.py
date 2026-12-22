"""Minimal async Ollama client. One request at a time (one model loaded, NUM_PARALLEL=1)."""
import asyncio
import json
import time
import httpx
from ..config import settings

_lock = asyncio.Semaphore(1)
transport: httpx.AsyncBaseTransport | None = None  # tests inject httpx.MockTransport


class OllamaError(Exception):
    pass


def _client(timeout: float | None) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=settings.ollama_url, timeout=timeout, transport=transport)


async def _request(method: str, path: str, timeout: float | None = 30, **kw) -> dict:
    try:
        async with _client(timeout) as c:
            r = await c.request(method, path, **kw)
    except httpx.HTTPError as e:
        raise OllamaError(f"Ollama unreachable: {e}") from e
    if r.status_code >= 400:
        raise OllamaError(f"Ollama {r.status_code}: {r.text[:300]}")
    return r.json()


async def list_models() -> list[dict]:
    data = await _request("GET", "/api/tags")
    return [{"name": m["name"], "size": m.get("size"), "modified_at": m.get("modified_at")}
            for m in data.get("models", [])]


async def pull_model(name: str) -> dict:
    # Blocking pull; can take minutes for multi-GB models.
    return await _request("POST", "/api/pull", timeout=None, json={"model": name, "stream": False})


async def chat_json(model: str, system: str, user: str, schema: dict, options: dict) -> dict:
    """Chat with structured output; returns the parsed JSON object."""
    body = {"model": model, "stream": False, "format": schema, "options": options,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    async with _lock:
        data = await _request("POST", "/api/chat", timeout=300, json=body)
    content = data.get("message", {}).get("content", "")
    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        raise OllamaError(f"Model returned invalid JSON: {content[:200]}") from e


BENCH_SCHEMA = {"type": "object", "required": ["title", "steps"], "properties": {
    "title": {"type": "string"}, "steps": {"type": "array", "items": {"type": "string"}}}}


async def benchmark(model: str, options: dict) -> dict:
    """One small structured-output call; Ollama's own timings tell load / prompt / generation speed."""
    body = {"model": model, "stream": False, "format": BENCH_SCHEMA, "options": options, "messages": [
        {"role": "system", "content": "You write UI test cases. Reply with JSON only."},
        {"role": "user", "content": "Write one test for a login page: a title and 3 short steps."}]}
    t0 = time.monotonic()
    async with _lock:
        data = await _request("POST", "/api/chat", timeout=600, json=body)
    try:
        parsed = json.loads(data.get("message", {}).get("content", ""))
        json_ok = isinstance(parsed, dict) and isinstance(parsed.get("steps"), list)
    except json.JSONDecodeError:
        json_ok = False

    def tps(count_key, dur_key):
        n, d = data.get(count_key) or 0, data.get(dur_key) or 0
        return round(n / (d / 1e9), 1) if d else None

    return {"model": model, "total_ms": int((time.monotonic() - t0) * 1000),
            "load_ms": int((data.get("load_duration") or 0) / 1e6),
            "prompt_tokens": data.get("prompt_eval_count"), "prompt_tps": tps("prompt_eval_count", "prompt_eval_duration"),
            "output_tokens": data.get("eval_count"), "output_tps": tps("eval_count", "eval_duration"),
            "json_ok": json_ok}
