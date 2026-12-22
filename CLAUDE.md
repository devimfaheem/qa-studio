# QA Studio

Browser app for LLM-assisted QA: manage target apps + credentials, author/maintain
test cases with an LLM (acceptance criteria -> tests -> edge cases), organize them in
folders, run all/selected tests with browser-use against a target, view/export results.

## Stack (do not change without asking)
- backend/: Python 3.12, FastAPI, SQLAlchemy 2.0, MySQL (pymysql), Alembic later
- frontend/: React + Vite + TypeScript, built and served by FastAPI at /
- LLM: Ollama in its own container (OLLAMA_URL) by default; optionally Anthropic, OpenAI or an
  OpenAI-compatible server with the user's API key (llm/cloud.py, runner/llm_factory.py)
- Runner: browser-use + Playwright Chromium, inside the qa-app container
- One repo, `docker compose up` starts qa-app + mysql + ollama

## Rules
- Credentials encrypted with Fernet (backend/app/crypto.py); never returned by API,
  never sent to the LLM. Use browser-use `sensitive_data` placeholders.
- Keep LLM calls small: text-only page reading, ctx ~8k, one model loaded.
- Replay-first: after a test passes, store its action steps; rerun without LLM,
  only call the LLM to heal a failing step.
- Keep files small and focused. No new deps without a reason.

## Milestones (do one per session)
1. [x] Scaffold: compose, models, config, crypto, health endpoint
2. [x] CRUD API: applications, credentials (write-only secrets), folders, test cases + versions
3. [x] LLM service: Ollama client, editable prompt templates, generate tests from
       acceptance criteria, edge-case pass, update existing test; returns drafts for review
4. [x] Runner: in-process queue, run selected/all tests via browser-use, step screenshots
       to /data/screenshots, results in MySQL, replay cache
       Known limits: browser-use pinned to 0.13.14 (1.x dropped replay). qwen2.5:7b passes simple
       tests but is unreliable on CPU; heal path untested for real. New columns runs.started_at /
       run_results.mode need the mysql volume dropped until Alembic (milestone 7).
5. [x] Frontend: Applications, Test Library (folder tree + editor + LLM draft review),
       Runs (select, live status, results), Settings (model list/pull, params, prompts, benchmark)
6. [x] Excel export (openpyxl): Summary, Results, Steps, Failures sheets
       GET /api/runs/{id}/export.xlsx and /api/runs/export.xlsx?ids=1,2 (409 while active).
       Smoke test: python backend/tests/smoke_export.py
7. [ ] Alembic migrations, basic tests, README

## Test quality (added after milestone 6)
- Each generate / edge-case request returns exactly one test with one description.
- Generation reads the app's start page (llm/page.py); drafts have a `description`.
- Expected results are code-checked: `Page shows "..."`, `Page title contains "..."`, `URL contains "..."`.
- Tests made only of open/click/verify steps run without the LLM (run mode `direct`).
- New columns: app/migrate.py (until Alembic). Checks: python backend/tests/test_quality.py
