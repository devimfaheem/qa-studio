"""Request options that differ between Claude model generations."""
import re

# Models that accept adaptive thinking. Older ones (e.g. Haiku 4.5) reject it.
_ADAPTIVE = re.compile(r"claude-(fable|mythos|(opus|sonnet)-(4-[678]|5)|haiku-5)")
# Models with safety classifiers that support server-side fallback after a refusal.
_FALLBACK = re.compile(r"claude-(fable-5|opus-5|sonnet-5-[56])")
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def adaptive_thinking(model: str) -> bool:
    return bool(_ADAPTIVE.match(model))


def has_fallback(model: str) -> bool:
    return bool(_FALLBACK.match(model))
