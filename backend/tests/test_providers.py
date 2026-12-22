"""Cloud providers against a local stand-in server: no real API key or network needed.

Run from the repo root:  python backend/tests/test_providers.py
"""
import asyncio
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from cryptography.fernet import Fernet

tmp = tempfile.mkdtemp(prefix="qa-prov-")
os.environ.update(DATABASE_URL=f"sqlite:///{tmp}/t.db", APP_SECRET_KEY=Fernet.generate_key().decode(), DATA_DIR=tmp)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from fastapi.testclient import TestClient  # noqa: E402
from browser_use.llm.messages import UserMessage  # noqa: E402
from pydantic import BaseModel  # noqa: E402
from app.llm import cloud  # noqa: E402
from app.main import app  # noqa: E402
from app.runner import llm_factory  # noqa: E402
from app.runner.types import RunContext  # noqa: E402

KEY = "sk-test-secret-123"
seen: list[tuple[str, dict, dict]] = []


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body: dict):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send({"data": [{"id": "model-a", "object": "model", "type": "model", "display_name": "A",
                              "created_at": "2026-01-01T00:00:00Z", "created": 0, "owned_by": "x"}],
                    "has_more": False, "object": "list"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen.append((self.path, body, {k.lower(): v for k, v in self.headers.items()}))
        if "chat/completions" in self.path:
            self._send({"id": "c", "object": "chat.completion", "created": 0, "model": body["model"],
                        "choices": [{"index": 0, "finish_reason": "stop",
                                     "message": {"role": "assistant", "content": '{"ok": true}'}}]})
            return
        tools = body.get("tools")
        block = ({"type": "tool_use", "id": "t1", "name": tools[0]["name"], "input": {"ok": True}} if tools
                 else {"type": "text", "text": '{"ok": true}'})
        self._send({"id": "m", "type": "message", "role": "assistant", "model": body["model"],
                    "content": [block], "stop_reason": "tool_use" if tools else "end_turn",
                    "usage": {"input_tokens": 1, "output_tokens": 1}})


server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=server.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{server.server_port}"
SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}


class Out(BaseModel):
    ok: bool


def cfg(provider, model, base=URL):
    return {"provider": provider, "name": model, "api_key": KEY, "base_url": base}


def test_authoring_requests():
    for provider, model, base in (("anthropic", "claude-opus-5-5", URL), ("anthropic", "claude-haiku-4-5", URL),
                                  ("openai_compatible", "some/model", URL + "/v1")):
        seen.clear()
        assert asyncio.run(cloud.chat_json(cfg(provider, model, base), "sys", "usr", SCHEMA)) == {"ok": True}
        path, body, headers = seen[0]
        assert "temperature" not in body and "tool_choice" not in body
        if provider == "anthropic":
            assert headers["x-api-key"] == KEY
            assert body["output_config"]["format"]["schema"]["additionalProperties"] is False
            assert ("fallbacks" in body) == (model == "claude-opus-5-5")
        else:
            assert headers["authorization"] == f"Bearer {KEY}"
    assert asyncio.run(cloud.list_models(cfg("anthropic", "x")))[0]["name"] == "model-a"


def test_runner_model_requests():
    for provider, model, base in (("anthropic", "claude-opus-5-5", URL), ("anthropic", "claude-haiku-4-5", URL),
                                  ("openai_compatible", "some/model", URL + "/v1")):
        seen.clear()
        ctx = RunContext(1, "https://x.test", None, None, model, "", {}, tmp, "", provider=provider,
                         api_key=KEY, base_llm_url=base)
        out = asyncio.run(llm_factory.build(ctx).ainvoke([UserMessage(content="hi")], Out))
        assert out.completion.ok
        body = seen[0][1]
        if provider == "anthropic":
            # newer Claude models reject a forced tool choice
            forced = body["tool_choice"]["type"] != "auto"
            assert forced == (model == "claude-haiku-4-5"), body["tool_choice"]
        assert KEY not in repr(ctx)


def test_settings_api_never_returns_the_key():
    with TestClient(app) as c:
        assert c.get("/api/llm/settings").json()["provider"] == "ollama"
        put = lambda **kw: c.put("/api/llm/settings", json=kw)  # noqa: E731
        r = put(provider="openai_compatible", base_url=URL + "/v1", name="m", api_key=KEY)
        assert r.json()["has_key"] and KEY not in r.text
        assert c.get("/api/llm/models").json()[0]["name"] == "model-a"
        assert c.post("/api/llm/test").json()["ok"]
        # a new server address must not receive the old key
        assert put(base_url="https://elsewhere.test/v1").json()["has_key"] is False
        # other providers have a fixed address
        r = put(provider="anthropic", base_url="https://evil.test", api_key=KEY)
        assert r.json()["base_url"] == "" and r.json()["name"] == "claude-opus-5-6"
        assert c.delete("/api/llm/settings/key").json()["has_key"] is False
        assert c.get("/api/llm/models").status_code == 400


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    server.shutdown()
