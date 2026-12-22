"""LLM settings + prompt overrides, persisted in the llm_settings key/value table."""
from sqlalchemy.orm import Session
from ..config import settings
from ..crypto import decrypt, encrypt
from ..models import LLMSetting
from .prompts import DEFAULTS
from .providers import PROVIDERS

DEFAULT_OPTIONS = {"num_ctx": 8192, "temperature": 0.2}


def _get(db: Session, key: str) -> dict | None:
    row = db.get(LLMSetting, key)
    return row.value if row else None


def _put(db: Session, key: str, value: dict):
    row = db.get(LLMSetting, key)
    if row:
        row.value = value
    else:
        db.add(LLMSetting(key=key, value=value))
    db.commit()


def get_model(db: Session) -> dict:
    """Public settings: never contains the API key, only whether one is stored."""
    v = _get(db, "model") or {}
    provider = v.get("provider") or "ollama"
    default = settings.default_model if provider == "ollama" else PROVIDERS[provider]["default_model"]
    return {"provider": provider, "name": v.get("name") or default,
            "base_url": v.get("base_url") or "",
            "has_key": _get(db, f"key:{provider}") is not None,
            "options": {**DEFAULT_OPTIONS, **v.get("options", {})}}


def get_llm(db: Session) -> dict:
    """Settings plus the decrypted key, for making calls. Never return this from the API."""
    cfg = get_model(db)
    row = _get(db, f"key:{cfg['provider']}")
    cfg["api_key"] = decrypt(row["enc"]) if row else None
    return cfg


def set_model(db: Session, name: str | None, options: dict | None, provider: str | None = None,
              base_url: str | None = None, api_key: str | None = None) -> dict:
    cur = _get(db, "model") or {}
    if provider and provider != (cur.get("provider") or "ollama"):
        cur = {"provider": provider, "options": cur.get("options", {})}  # names don't carry over
    provider = cur.get("provider") or "ollama"
    if name is not None:
        cur["name"] = name.strip()
    if options is not None:
        cur["options"] = options
    # only the compatible provider has a configurable address: a stored key must never be
    # sent to a server it was not entered for
    if provider == "openai_compatible" and base_url is not None:
        base_url = base_url.strip().rstrip("/")
        previous = _get(db, "key_url")
        if previous and previous["url"] != base_url:
            _delete(db, f"key:{provider}")
        cur["base_url"] = base_url
    _put(db, "model", cur)
    if api_key and PROVIDERS[provider]["needs_key"]:
        _put(db, f"key:{provider}", {"enc": encrypt(api_key.strip())})
        if provider == "openai_compatible":
            _put(db, "key_url", {"url": cur.get("base_url", "")})
    return get_model(db)


def delete_key(db: Session) -> dict:
    _delete(db, f"key:{get_model(db)['provider']}")
    return get_model(db)


def _delete(db: Session, key: str):
    row = db.get(LLMSetting, key)
    if row:
        db.delete(row)
        db.commit()


def get_prompts(db: Session) -> dict[str, dict]:
    out = {}
    for name, default in DEFAULTS.items():
        override = _get(db, f"prompt:{name}")
        out[name] = {"template": override["template"] if override else default,
                     "is_default": override is None}
    return out


def get_prompt(db: Session, name: str) -> str:
    return get_prompts(db)[name]["template"]


def set_prompt(db: Session, name: str, template: str):
    _put(db, f"prompt:{name}", {"template": template})


def reset_prompt(db: Session, name: str):
    _delete(db, f"prompt:{name}")
