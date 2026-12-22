"""Expected results the code can verify itself, without trusting the model.

Checkable forms:  Page shows "text"  |  URL contains "fragment"  |  "text" is displayed/visible
"""
import re

_Q = "[\"'\u201c\u201d\u2018\u2019]"
_PATTERNS = [
    ("title", re.compile(rf"^\s*(?:the\s+)?page\s+title\s+(?:shows|contains|is)\s+{_Q}(.+){_Q}\s*\.?\s*$", re.I)),
    ("url", re.compile(rf"^\s*(?:the\s+)?(?:current\s+)?url\s+contains\s+{_Q}(.+){_Q}\s*\.?\s*$", re.I)),
    ("text", re.compile(rf"^\s*(?:the\s+)?(?:visible\s+|page\s+)?text\s+(?:shows|contains|includes)\s+{_Q}(.+){_Q}\s*\.?\s*$", re.I)),
    ("text", re.compile(rf"^\s*(?:the\s+)?page\s+(?:shows|contains|displays)\s+(?:the\s+text\s+)?{_Q}(.+){_Q}(?:\s+(?:heading|section|text))?\s*\.?\s*$", re.I)),
    ("text", re.compile(rf"^\s*{_Q}(.+){_Q}\s+is\s+(?:displayed|visible|shown)\s*\.?\s*$", re.I)),
]
# first word of a step -> browser-use action that must have happened
_VERBS = {"click": "click", "press": "click", "tap": "click", "type": "input", "enter": "input", "fill": "input"}


def squash(text: str) -> str:
    """Case and line breaks don't matter when looking for text on a page."""
    return " ".join(text.split()).lower()


def parse(expected: str) -> tuple[str, str] | None:
    for kind, pattern in _PATTERNS:
        m = pattern.match(expected)
        if m:
            return kind, m.group(1)
    return None


def parse_all(expected: list[str]) -> list[tuple[str, str]] | None:
    """All expectations as checks, or None if any of them needs judgement."""
    parsed = [parse(e) for e in expected]
    return parsed if parsed and all(parsed) else None


def needed_actions(steps: list[str]) -> list[str]:
    """Step kinds ('click', 'type') that require interacting with the page."""
    verbs = {(s.split() or [""])[0].lower() for s in steps}
    return sorted({"type" if _VERBS[v] == "input" else "click" for v in verbs if v in _VERBS})


def may_navigate(steps: list[str]) -> bool:
    """Only steps that name an address or going back need the navigate actions; without them a
    small model invents URLs such as /what-i-do and lands on a 404."""
    return any(re.search(r"https?://|(?:^|\s)[\"']?/\w|\b(?:go|navigate)\s+back\b|\breload\b|\brefresh\b", s, re.I)
               for s in steps)


_OPEN = re.compile(r"^\s*open\s+the\s+start\s+page\s*\.?\s*$", re.I)
_CLICK = re.compile(rf"^\s*(?:click|press|tap)(?:\s+on)?(?:\s+the)?\s+(.+?)(?:\s+(?:link|button|tab))?(?:(?<=[\"'\u201d\u2019])\.|(?<=link|tton| tab)\.)?\s*$", re.I)
_VERIFY = re.compile(rf"^\s*(?:verify|check)\b(.*?){_Q}(.+){_Q}[^\"\u201d]*$", re.I)


def plan(steps: list[str], expected: list[str]) -> list[tuple[str, str]] | None:
    """Tests made only of open / click / verify run in code, without the model. Returns
    (op, value) pairs with op in open|click|text|url|title, or None if the model is needed."""
    if parse_all(expected) is None:
        return None
    out = []
    for step in steps:
        if _OPEN.match(step):
            out.append(("open", ""))
        elif m := _CLICK.match(step):
            out.append(("click", m.group(1).strip("\"'\u201c\u201d\u2018\u2019 ")))
        elif m := _VERIFY.match(step):
            about = m.group(1).lower()
            kind = "url" if "url" in about else "title" if "title" in about else "text"
            out.append((kind, m.group(2)))
        else:
            return None
    return out


def skipped_actions(steps: list[str], performed: list[str]) -> list[str]:
    return [k for k in needed_actions(steps) if ("input" if k == "type" else "click") not in performed]
