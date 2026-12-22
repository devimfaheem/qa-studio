"""Hosted model providers: structured JSON output and model listing with the user's API key."""
import json

import anthropic
import openai

from . import claude
from .ollama import OllamaError as LLMError

MAX_TOKENS = 16000


def _strict(schema):
    """Anthropic structured output requires additionalProperties: false on every object."""
    if isinstance(schema, dict):
        out = {k: _strict(v) for k, v in schema.items()}
        if out.get("type") == "object":
            out["additionalProperties"] = False
        return out
    return [_strict(x) for x in schema] if isinstance(schema, list) else schema


def _parse(text: str) -> dict:
    start, end = text.find("{"), text.rfind("}")  # some compatible servers wrap JSON in prose
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as e:
        raise LLMError(f"Model returned invalid JSON: {text[:200]}") from e


def _anthropic(cfg: dict) -> anthropic.AsyncAnthropic:
    return anthropic.AsyncAnthropic(api_key=cfg["api_key"], base_url=cfg.get("base_url") or None, timeout=300.0)


def _openai(cfg: dict) -> openai.AsyncOpenAI:
    return openai.AsyncOpenAI(api_key=cfg["api_key"], base_url=cfg.get("base_url") or None, timeout=300.0)


async def _anthropic_json(cfg: dict, system: str, user: str, schema: dict) -> dict:
    model = cfg["name"]
    request = {"model": model, "max_tokens": MAX_TOKENS, "system": system,
               "messages": [{"role": "user", "content": user}],
               "output_config": {"format": {"type": "json_schema", "schema": _strict(schema)}}}
    async with _anthropic(cfg) as client:
        if claude.has_fallback(model):
            r = await client.beta.messages.create(**request, betas=[claude.FALLBACK_BETA], fallbacks="default")
        else:
            r = await client.messages.create(**request)
    if r.stop_reason != "end_turn":
        raise LLMError(f"Claude stopped without a usable answer ({r.stop_reason})")
    texts = [b.text for b in r.content if b.type == "text"]
    return _parse(texts[-1] if texts else "")


async def _openai_json(cfg: dict, system: str, user: str, schema: dict) -> dict:
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    fmt = {"type": "json_schema", "json_schema": {"name": "result", "schema": schema}}
    async with _openai(cfg) as client:
        try:
            r = await client.chat.completions.create(model=cfg["name"], messages=messages, response_format=fmt)
        except openai.BadRequestError:
            if cfg["provider"] != "openai_compatible":
                raise
            # server without JSON-schema support: ask for plain JSON and describe the shape
            messages[0]["content"] = f"{system}\nJSON schema to follow:\n{json.dumps(schema)}"
            r = await client.chat.completions.create(model=cfg["name"], messages=messages,
                                                     response_format={"type": "json_object"})
    if not r.choices or not r.choices[0].message.content:
        raise LLMError("The model returned an empty answer")
    return _parse(r.choices[0].message.content)


def _explain(e: Exception) -> LLMError:
    """Short, key-free message for the UI."""
    status = getattr(e, "status_code", None)
    if status == 401:
        return LLMError("The API key was rejected (401). Check it in Settings.")
    detail = getattr(e, "message", None) or str(e)
    return LLMError(f"Model provider error{f' {status}' if status else ''}: {detail[:300]}")


async def chat_json(cfg: dict, system: str, user: str, schema: dict) -> dict:
    call = _anthropic_json if cfg["provider"] == "anthropic" else _openai_json
    try:
        return await call(cfg, system, user, schema)
    except (anthropic.APIError, openai.APIError) as e:
        raise _explain(e) from e


async def list_models(cfg: dict) -> list[dict]:
    make = _anthropic if cfg["provider"] == "anthropic" else _openai
    try:
        async with make(cfg) as client:
            return [{"name": m.id, "size": None, "modified_at": None} async for m in client.models.list()]
    except (anthropic.APIError, openai.APIError) as e:
        raise _explain(e) from e
