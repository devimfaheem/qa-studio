"""Smoke test for the Excel export (milestone 6). Fake engine, SQLite, temp data dir.

Run from the repo root:  python backend/tests/smoke_export.py
"""
import asyncio
import io
import os
import sys
import tempfile
import time

from cryptography.fernet import Fernet

tmp = tempfile.mkdtemp(prefix="qa-export-")
os.environ.update(DATABASE_URL=f"sqlite:///{tmp}/t.db", APP_SECRET_KEY=Fernet.generate_key().decode(), DATA_DIR=tmp)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import load_workbook  # noqa: E402
from app.main import app  # noqa: E402
from app.runner import worker  # noqa: E402
from app.runner.types import Outcome  # noqa: E402

SECRET = "s3cr3t-Pa55word!"
STEP = {"mode": "agent", "url": "https://shop.test/login", "goal": "Log in", "results": ["typed"],
        "actions": [{"input": {"index": 3, "text": "<secret>password</secret>"}}, {"click": {"index": 5}}]}


async def fake(spec, ctx):
    assert ctx.password == SECRET  # the engine gets it; the export must not
    await asyncio.sleep(0.05)
    if "bad" in spec.title:
        steps = [{**STEP, "n": 1, "screenshot": f"{ctx.screenshot_url}/1.png"},
                 {**STEP, "n": 2, "error": "Element 5 not found\x07", "screenshot": None}]
        return Outcome("failed", "agent", failure_reason="Dashboard not shown", steps=steps)
    if "boom" in spec.title:
        raise RuntimeError("browser crashed")
    return Outcome("passed", "agent", steps=[{**STEP, "n": i, "screenshot": f"{ctx.screenshot_url}/{i}.png"}
                                             for i in (1, 2, 3)])

worker.engine = fake


def wait(c, rid):
    for _ in range(200):
        r = c.get(f"/api/runs/{rid}").json()
        if r["status"] not in ("queued", "running"):
            return r
        time.sleep(0.05)
    raise AssertionError(f"run {rid} never finished")


def cells(wb):
    return [str(v) for ws in wb for row in ws.iter_rows(values_only=True) for v in row if v is not None]


with TestClient(app) as c:
    a = c.post("/api/applications", json={"name": "Shop", "base_url": "https://shop.test"}).json()
    cr = c.post(f"/api/applications/{a['id']}/credentials",
                json={"label": "admin", "username": "alice", "secret": SECRET}).json()
    f = c.post("/api/folders", json={"name": "Auth"}).json()
    sub = c.post("/api/folders", json={"name": "SSO", "parent_id": f["id"]}).json()
    ids = [c.post("/api/test-cases", json={"title": t, "folder_id": fid, "steps": ["s"], "priority": "high"}).json()["id"]
           for t, fid in (("Login ok", f["id"]), ("Login bad", sub["id"]), ("Crash boom", None))]
    run = c.post("/api/runs", json={"application_id": a["id"], "credential_id": cr["id"], "test_case_ids": ids}).json()
    assert c.get(f"/api/runs/{run['id']}/export.xlsx").status_code in (200, 409)  # 409 while active
    r = wait(c, run["id"])
    assert r["status"] == "failed", r

    res = c.get(f"/api/runs/{run['id']}/export.xlsx")
    assert res.status_code == 200, res.text
    assert res.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert f'qa-run-{run["id"]}.xlsx' in res.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(res.content))
    assert wb.sheetnames == ["Summary", "Results", "Steps", "Failures"], wb.sheetnames
    rows = {ws.title: ws.max_row - 1 for ws in wb}  # minus header
    assert rows == {"Summary": 1, "Results": 3, "Steps": 5, "Failures": 2}, rows

    summary = dict(zip([x.value for x in wb["Summary"][1]], [x.value for x in wb["Summary"][2]]))
    assert summary["Credential"] == "admin" and summary["Application"] == "Shop", summary
    assert (summary["Total"], summary["Passed"], summary["Failed"], summary["Error"]) == (3, 1, 1, 1), summary
    results = {row[2]: row for row in wb["Results"].iter_rows(min_row=2, values_only=True)}
    assert results["Login bad"][3] == "Auth / SSO" and results["Login bad"][5] == "failed", results
    fails = {row[2]: row for row in wb["Failures"].iter_rows(min_row=2, values_only=True)}
    assert fails["Login bad"][7] == 2 and fails["Login bad"][8] == "Element 5 not found", fails
    assert fails["Crash boom"][6].startswith("RuntimeError"), fails
    shot = wb["Steps"]["K2"]
    assert shot.value.startswith("http://testserver/screenshots/run_") and shot.hyperlink, shot.value
    assert wb["Results"].freeze_panes == "A2" and wb["Results"]["A1"].font.bold
    assert wb["Results"]["F2"].fill.fgColor.rgb.endswith("C6EFCE")  # passed = green

    text = "\n".join(cells(wb))
    assert SECRET not in text and cr["id"] and "secret_enc" not in text, "credential secret leaked"
    assert SECRET not in res.content.decode("latin-1")

    # multi-run export
    run2 = wait(c, c.post("/api/runs", json={"application_id": a["id"], "credential_id": cr["id"], "test_case_ids": ids[:1]}).json()["id"])
    m = c.get(f"/api/runs/export.xlsx?ids={run['id']},{run2['id']}")
    assert m.status_code == 200, m.text
    wb2 = load_workbook(io.BytesIO(m.content))
    assert {ws.title: ws.max_row - 1 for ws in wb2} == {"Summary": 2, "Results": 4, "Steps": 8, "Failures": 2}
    assert SECRET not in "\n".join(cells(wb2))
    assert c.get("/api/runs/export.xlsx?ids=x").status_code == 400
    assert c.get("/api/runs/999/export.xlsx").status_code == 404
    print("export smoke OK:", rows)
