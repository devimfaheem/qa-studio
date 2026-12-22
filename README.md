# QA Studio

Write UI tests in plain language with an LLM, run them in a real browser, and export the results.

QA Studio reads your site's start page, drafts a test from your acceptance criteria, runs it with
Playwright, and saves screenshots of every step. It works with a free local model (Ollama) or with
your own API key for Claude, GPT or any OpenAI-compatible service.

> **Security: there is no login yet.** Anyone who can reach the app can run tests, read results and
> spend your API key. It listens only on `127.0.0.1` by default. Do not expose it to a network or the
> internet without putting authentication in front of it. See [Hosting it for others](#hosting-it-for-others).

## Features

- Applications with base URL and encrypted login credentials
- Test library with folders, priorities, tags and version history
- AI drafting: one test with a detailed description per request, plus edge cases and "update with AI"
- Runs with live status and step screenshots
- Recorded replays: a passing test re-runs without the model; the model only repairs broken steps
- Excel export of results

## Requirements

- [Docker](https://docs.docker.com/get-docker/) with Compose
- About 8 GB of free RAM for Docker if you use a local model
- About 10 GB of disk (browser, database and model images)

## Install

1. Get the code and create your settings file:

   ```bash
   git clone https://github.com/devimfaheem/qa-studio.git
   cd qa-studio
   cp .env.example .env
   ```

2. Generate a secret key and paste it after `APP_SECRET_KEY=` in `.env`:

   ```bash
   python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
   ```

3. Start everything (the first build takes several minutes):

   ```bash
   docker compose up -d --build
   ```

4. To use the free local model, download it once (about 2 GB). Skip this if you will use an API key:

   ```bash
   docker compose exec ollama ollama pull qwen2.5:3b
   ```

5. Open <http://localhost:8080>.

## Choose a model

Open **Settings**, pick a **Provider**, and save.

| Provider | What you need | Notes |
| --- | --- | --- |
| Ollama (local) | Nothing | Free and private. Slow on CPU, and small models make mistakes. |
| Anthropic | A key from [platform.claude.com](https://platform.claude.com) | Default `claude-opus-5-6`. Also `claude-opus-5-5`, `claude-sonnet-5-6`, `claude-haiku-5-5`, or any model ID. |
| OpenAI | A key from [platform.openai.com](https://platform.openai.com) | Pick a model from the list after saving the key. |
| OpenAI-compatible | Base URL and key | OpenRouter, Groq, Together, vLLM, LM Studio and similar. The model must handle JSON output. |

To see a provider's model list: enter the key, type a model ID, save, then reopen the model field.
**Test saved connection** sends one tiny request to check the key and model.

Keys are encrypted in the database and are never sent back to the browser. With a hosted provider,
your acceptance criteria and the text of the pages under test are sent to that provider and billed
to your account. Stored passwords are not sent: the model only sees `<username>` and `<password>`.

## Use it

### 1. Add your application

**Applications → New application**: a name and the start URL. If tests need to sign in, add a
credential. Use a test account, never a real user's password.

### 2. Create a test

**Test Library → Generate with AI**: choose the application, paste the acceptance criteria, and click
**Generate**. Put names and section titles you care about in quotes:

```
The home page shows "Jane Doe".
The "What I do" section exists.
```

Read the draft before saving. You can also write tests by hand with **New test**.

### 3. Write steps and expected results

Steps written like this run directly in code, in seconds, with no model:

```
Open the start page
Click "About"
Verify "Our team" is shown
```

Typing and anything less exact is handled by the model:

```
Type "<username>" into the "Email" field
```

Expected results are checked by code when written like this:

| Form | Checks |
| --- | --- |
| `Page shows "Welcome"` | visible text on the page |
| `Page title contains "Dashboard"` | the browser tab title |
| `URL contains "/home"` | the current address |

### 4. Run and export

**Runs → New run**: pick the application, a credential if needed, and the tests. Each result shows its
steps and screenshots. **Export to Excel** downloads summary, results, steps and failures.

Run modes: `direct` (code only), `agent` (the model drove the browser), `replay` (recorded actions),
`healed` (the model repaired a broken replay).

## Troubleshooting

| Problem | What to do |
| --- | --- |
| App does not open | `docker compose ps` and `docker compose logs qa-app` |
| "Can't reach Ollama" | `docker compose logs ollama`, and check Docker has enough memory |
| "Model not found" | Pull it: `docker compose exec ollama ollama pull <name>` |
| API key rejected | Save the key again in Settings, then **Test saved connection** |
| Port 8080 in use | Set `QA_PORT=8081` in `.env` and start again |
| Tests are slow or fail randomly | Use quoted click/verify steps, or a stronger model |

To stop: `docker compose down`. Data stays in Docker volumes; `docker compose down -v` deletes it.

## Hosting it for others

This is a single-team, self-hosted tool. It is **not yet a multi-user SaaS**. Before offering it as a
hosted service it needs at least:

- user accounts and authentication, with data separated per user or organisation
- limits on which addresses the test browser may visit, so users cannot reach your internal network
- per-user API keys, rate limits and run quotas
- HTTPS, database backups and schema migrations

For a private team deployment, keep it behind a VPN or an authenticating reverse proxy.

## Development

```
backend/app/    FastAPI, SQLAlchemy, LLM providers (llm/), browser runner (runner/)
frontend/src/   React + TypeScript (Vite), served by FastAPI at /
backend/tests/  plain Python checks, no real model or API key needed
```

Run the checks inside the app image:

```bash
docker compose run --rm --no-deps -v "$PWD/backend:/src" qa-app sh -c "python /src/tests/test_quality.py && python /src/tests/test_providers.py && python /src/tests/smoke_export.py"
```

After changing code: `docker compose up -d --build qa-app`.

Never commit `.env` or `.data/`. They hold your secrets and data.

## License

[MIT](LICENSE)
