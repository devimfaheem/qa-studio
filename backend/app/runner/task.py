"""Turns a test case into a browser-use task prompt."""
from urllib.parse import urlparse

# Test steps use <username>/<password>; browser-use substitutes <secret>name</secret> at type time,
# so the model only ever sees the placeholder names.
PLACEHOLDERS = {"<username>": "<secret>username</secret>", "<password>": "<secret>password</secret>"}


def _sub(text: str) -> str:
    for k, v in PLACEHOLDERS.items():
        text = text.replace(k, v)
    return text


def build_task(title: str, base_url: str, steps: list[str], expected: list[str]) -> str:
    lines = [f"Run this UI test case: {title}", f"Start URL: {base_url}", "", "Steps (do them in order):"]
    lines += [f"{i}. {_sub(s)}" for i, s in enumerate(steps, 1)]
    lines += ["", "Expected results (check every one):"]
    lines += [f"- {_sub(e)}" for e in expected] or ["- (none listed)"]
    lines += ["", "Rules:",
              "- Only do what the steps say. Do not explore other pages.",
              "- The start page is already open. Never type a URL that is not written in the steps; "
              "names and section titles are text on the page, not addresses.",
              "- After the steps, check each expected result with assert_text (text visible on the page) "
              "or assert_url (part of the current URL). Use short exact text you can see on the page.",
              "- As soon as every expected result has a PASS, call done right away. Do not navigate, "
              "reload or repeat steps after that.",
              "- Call done with success=true only if every step worked and every expected result was "
              "confirmed. Otherwise call done with success=false and say which step or check failed."]
    return "\n".join(lines)


def heal_task(task: str, done_goals: list[str], error: str) -> str:
    done = "\n".join(f"- {g}" for g in done_goals if g) or "- (only the start page was opened)"
    return (f"{task}\n\nIMPORTANT: this test is already partly done in the open browser. Completed so far:\n"
            f"{done}\nThe next recorded action failed: {error[:300]}\n"
            "Look at the current page and continue from where it stopped. Do not start over.")


def origin(base_url: str) -> str:
    u = urlparse(base_url)
    return f"{u.scheme}://{u.netloc}" if u.scheme and u.netloc else base_url
