"""Checkable expectations, draft grounding and the column migration. No browser or LLM needed.

Run from the repo root:  python backend/tests/test_quality.py
"""
import asyncio
import os
import sys

from cryptography.fernet import Fernet

os.environ.update(DATABASE_URL="sqlite://", APP_SECRET_KEY=Fernet.generate_key().decode())
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from sqlalchemy import create_engine, inspect, text  # noqa: E402
from app import migrate  # noqa: E402
from app.llm import service  # noqa: E402
from app.llm.ground import ground  # noqa: E402
from app.llm.page import PageInfo, _describe  # noqa: E402
from app.runner import checks  # noqa: E402
from app.schemas import GenerateIn, TestCaseIn  # noqa: E402


def test_parse():
    assert checks.parse('Page shows "What I Do"') == ("text", "What I Do")
    assert checks.parse("The page displays 'Welcome, Alice'.") == ("text", "Welcome, Alice")
    assert checks.parse("\u2018Sign out\u2019 is visible") == ("text", "Sign out")
    assert checks.parse('URL contains "/about"') == ("url", "/about")
    assert checks.parse("website is fully loaded and visible") is None
    assert checks.parse_all(['Page shows "A"', "it looks nice"]) is None
    assert checks.parse_all([]) is None


def test_missing_interactions():
    steps = ['Click "About"', 'Type "x" into the Search field']
    assert checks.skipped_actions(steps, []) == ["click", "type"]
    assert checks.skipped_actions(steps, ["click", "input"]) == []
    assert checks.skipped_actions(["Open the start page", 'Verify "A" is shown'], []) == []


def test_plan_and_navigation_rules():
    shows = ['Page shows "A"']
    assert checks.plan(["Open the start page", "Click on About link", "Verify the URL contains '#about'"], shows) == [
        ("open", ""), ("click", "About"), ("url", "#about")]
    assert checks.plan(['Click "What I do"'], ["Page title shows 'X \u2014 Y'"]) == [("click", "What I do")]
    assert checks.plan(['Type "x" into the "Search" field'], shows) is None
    assert checks.plan(["Verify the page looks right"], shows) is None
    assert checks.plan(["Open the start page"], ["looks fine"]) is None
    assert not checks.may_navigate(["Open the start page", 'Click "What I Do"'])
    assert checks.may_navigate(["Navigate to /about"]) and checks.may_navigate(["Go back"])


def test_ground_drops_invented_url():
    page = PageInfo(summary="Links: Blog -> #blog", text="Jane", interactive=False, url="https://x.test/")
    d = _draft(["Open the start page"], ['URL contains "/index.html"', 'URL contains "x.test"'])
    assert ground([d], page)[0].expected == ['URL contains "x.test"']


def _draft(steps, expected):
    return TestCaseIn(title="t", steps=steps, expected=expected)


def test_ground_static_page():
    page = PageInfo(summary="", text="Jane Doe\nWHAT I DO\nContact", interactive=False)
    good = _draft(['Click "Contact"'], ['Page shows "What I do"', 'Page shows "Invalid name"'])
    typing = _draft(['Type "abc" into the name field'], ['Page shows "Contact"'])
    invented = _draft(["Open the start page"], ['Page shows "Error"'])
    out = ground([good, typing, invented], page)
    assert [d.expected for d in out] == [['Page shows "What I do"']], out


def test_ground_keeps_drafts_when_page_can_change():
    page = PageInfo(summary="", text="Sign in", interactive=True)
    d = _draft(['Type "<username>" into the Email field'], ['Page shows "Welcome"'])
    assert ground([d], page) == [d]
    assert ground([d], None) == [d]


def test_migration_adds_description():
    engine = create_engine("sqlite://")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE test_cases (id INTEGER PRIMARY KEY, title VARCHAR(255))"))
    migrate.run(engine)
    migrate.run(engine)  # idempotent
    assert "description" in [c["name"] for c in inspect(engine).get_columns("test_cases")]


def test_one_test_covers_quoted_criteria():
    assert checks.parse("Visible text contains 'hello, I'm Jane'") == ("text", "hello, I'm Jane")
    page = PageInfo(summary="", text="hello,\nI'm Jane\nWHAT I DO", interactive=False)
    d = _draft(["Open the start page"], ["Visible text contains 'hello, I'm Jane'"])
    out = ground([d], page, 'name "Jane" is shown, locate section "What I do", never "Missing"')
    assert out[0].expected == ["Visible text contains 'hello, I'm Jane'", 'Page shows "What I do"']


def test_download_link_is_not_another_page_and_dot_labels_survive():
    d = {"title": "t", "headings": [], "buttons": [], "inputs": [], "text": "",
         "links": ["MF. -> #top", "CV -> books/cv.pdf"]}
    assert not _describe(d, "https://x.test/").interactive
    assert _describe({**d, "links": ["Shop -> /shop"]}, "https://x.test/").interactive
    assert checks.plan(["Click MF."], ['Page shows "A"']) == [("click", "MF.")]
    assert checks.plan(["Click 'About'."], ['Page shows "A"']) == [("click", "About")]


def test_wrong_title_claim_becomes_page_text():
    page = PageInfo(summary="", text="Jane - Engineer\nJane Doe\nWhat I do", interactive=False, title="Jane - Engineer")
    d = _draft(["Open the start page"], ['Page title contains "Engineer"', "Page title contains 'What I do'",
                                        "Page title contains 'Nope'", 'Page shows "What I do"'])
    assert ground([d], page)[0].expected == ['Page title contains "Engineer"', 'Page shows "What I do"']


def test_snapshot_dumps_are_not_expectations():
    assert checks.parse("Page shows 'Education & certification' heading") == ("text", "Education & certification")
    out = service._to_drafts([{"title": "t", "steps": ["Open the start page"],
                               "expected": ["Headings: A; B; C", "Links: X -> #x", 'Page shows "A"']}], None, None)
    assert out[0].expected == ['Page shows "A"']


def test_generate_returns_one_test_and_retries_when_empty():
    replies = [[], [{"title": t, "description": "d", "steps": ["Open the start page"],
                     "expected": ['Page shows "A"']} for t in ("first", "second")]]

    async def fake(db, name, temp_boost=0, **values):
        return replies.pop(0)

    service._run = fake
    out = asyncio.run(service.generate(None, GenerateIn(acceptance_criteria="x")))
    assert [d.title for d in out] == ["first"] and not replies


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
