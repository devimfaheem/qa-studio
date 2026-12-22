"""Drops what a small model made up. Only strict when the page cannot change (no inputs,
buttons or other pages): then every checkable text must already be on it."""
import re

from ..runner import checks
from ..schemas import TestCaseIn
from .page import PageInfo


_QUOTED = re.compile("[\"\u201c]([^\"\u201c\u201d]{2,80})[\"\u201d]")


def _fix_title(expected: str, title: str, text: str) -> str:
    """Small models claim body text is in the title. Keep the check, but on the page."""
    c = checks.parse(expected)
    if c and c[0] == "title" and checks.squash(c[1]) not in title and checks.squash(c[1]) in text:
        return f'Page shows "{c[1]}"'
    return expected


def ground(drafts: list[TestCaseIn], page: PageInfo | None, criteria: str = "") -> list[TestCaseIn]:
    if page is None or page.interactive:
        return drafts
    text, address, out = checks.squash(page.text), f"{page.url} {page.summary}".lower(), []
    for d in drafts:
        if "type" in checks.needed_actions(d.steps):
            continue  # there is nothing to type into
        title = checks.squash(page.title)
        fixed = dict.fromkeys(_fix_title(e, title, text) for e in d.expected)
        expected = [e for e in fixed
                    if (c := checks.parse(e)) is None or checks.squash(c[1]) in {"url": address, "title": title, "text": text}[c[0]]]
        if expected:
            # text the user quoted and that is on the page must be checked
            covered = checks.squash(" ".join(expected))
            expected += [f'Page shows "{q}"' for q in dict.fromkeys(_QUOTED.findall(criteria))
                         if checks.squash(q) in text and checks.squash(q) not in covered]
            out.append(d.model_copy(update={"expected": expected}))
    return out
