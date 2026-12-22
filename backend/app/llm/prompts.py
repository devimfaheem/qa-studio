"""Default prompt templates. Editable per install via /api/llm/prompts (stored in llm_settings).

Templates use string.Template syntax: $name or ${name}; write $$ for a literal dollar sign.
"""
from string import Template

SYSTEM = """You are a senior QA engineer writing UI test cases that a browser automation agent will execute.

Each test case has:
- title: short and specific.
- description: 2-4 sentences: what is being tested, why it matters, the starting point
  (preconditions) and what a failure would mean.
- steps: ONE user action each. Start with "Open the start page". Then use these forms:
  Click "exact label"  |  Type "value" into the "exact field label" field  |  Verify "exact text" is shown
- expected: facts true on the final page, each written exactly as one of:
  Page shows "exact text"  |  Page title contains "text"  |  URL contains "fragment"
- priority: low, medium, high or critical. tags: 0-3 short lowercase words.

Rules:
- Use ONLY links, buttons, fields and text listed in the page snapshot, copied character for character.
- Never invent features, fields, messages or pages. A negative test is only allowed when the
  snapshot has an input field or button that can produce it.
- A person's name or a section name is text on the page, never a URL to navigate to.
- Every step must be doable within a few seconds in one browser session.
- For login values write the placeholders <username> and <password>; never invent real credentials.
- Respond only with JSON matching the requested schema."""

GENERATE = """Application: $app_name ($base_url)

Page snapshot of the start page:
$page

Acceptance criteria:
$acceptance_criteria

Write exactly ONE test case that covers all of these criteria, with one description of the whole test.
Every section, name or text the criteria mention needs its own expected result.
Return JSON: {"tests": [ ... ]}"""

EDGE_CASES = """Application: $app_name ($base_url)

Page snapshot of the start page:
$page

Acceptance criteria:
$acceptance_criteria

Existing tests (do NOT duplicate these):
$existing

Write exactly ONE NEW edge-case test that is possible on this page, for example: boundary or invalid
input where there are fields, repeated clicks, navigation between sections, reload.
Return JSON: {"tests": [ ... ]}"""

UPDATE = """Change request:
$instruction

Current test case:
$test

Rewrite the test case so that it fully satisfies EVERY part of the change request: add, remove or
edit the description, steps and expected results as needed. Keep everything the request does not mention.
Return JSON: {"tests": [ <exactly one test> ]}"""

DEFAULTS = {"system": SYSTEM, "generate": GENERATE, "edge_cases": EDGE_CASES, "update": UPDATE}


def render(template: str, **values) -> str:
    return Template(template).safe_substitute(**{k: str(v) for k, v in values.items()})
