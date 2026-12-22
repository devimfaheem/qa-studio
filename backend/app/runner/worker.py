"""In-process run queue: one worker, one test at a time (one model loaded, one browser)."""
import asyncio
import logging
import os
import time
from datetime import datetime
from sqlalchemy import select
from ..config import settings
from ..crypto import decrypt
from ..db import SessionLocal
from ..llm import store
from ..models import Application, Credential, Run, RunResult, TestCase
from .types import Outcome, RunContext, TestSpec

log = logging.getLogger("qa.runner")
SCREENSHOT_URL = "/screenshots"

_queue: asyncio.Queue[tuple[int, bool]] = asyncio.Queue()
_cancelled: set[int] = set()
_task: asyncio.Task | None = None


def screenshot_root() -> str:
    return os.path.join(settings.data_dir, "screenshots")


async def _default_engine(spec: TestSpec, ctx: RunContext) -> Outcome:
    from .browser_engine import execute  # heavy import; only when a run actually starts
    return await execute(spec, ctx)

engine = _default_engine  # tests swap in a fake


def enqueue(run_id: int, force_agent: bool = False):
    _queue.put_nowait((run_id, force_agent))


def cancel(run_id: int):
    _cancelled.add(run_id)


def start():
    global _task
    os.makedirs(screenshot_root(), exist_ok=True)
    with SessionLocal() as db:  # runs interrupted by a restart
        for run in db.scalars(select(Run).where(Run.status.in_(("queued", "running")))):
            if run.status == "running":
                for r in db.scalars(select(RunResult).where(RunResult.run_id == run.id,
                                                            RunResult.status == "running")):
                    r.status, r.failure_reason = "error", "Interrupted by server restart"
                run.status = "queued"
            enqueue(run.id)
        db.commit()
    _task = asyncio.get_running_loop().create_task(_loop())


async def stop():
    if _task:
        _task.cancel()


async def _loop():
    while True:
        run_id, force = await _queue.get()
        try:
            await process_run(run_id, force)
        except Exception:  # never let one bad run kill the worker
            log.exception("run %s crashed", run_id)
            with SessionLocal() as db:
                run = db.get(Run, run_id)
                if run:
                    run.status, run.finished_at = "error", datetime.utcnow()
                    db.commit()
        finally:
            _queue.task_done()


def _context(db, run: Run, force: bool) -> RunContext:
    app = db.get(Application, run.application_id)
    cred = db.get(Credential, run.credential_id) if run.credential_id else None
    cfg = store.get_llm(db)

    async def should_stop() -> bool:
        return run.id in _cancelled

    return RunContext(
        run_id=run.id, base_url=app.base_url,
        username=cred.username if cred else None,
        password=decrypt(cred.secret_enc) if cred else None,
        model=cfg["name"], ollama_url=settings.ollama_url, ollama_options=cfg["options"],
        screenshot_dir=os.path.join(screenshot_root(), f"run_{run.id}"),
        screenshot_url=f"{SCREENSHOT_URL}/run_{run.id}", force_agent=force, should_stop=should_stop,
        provider=cfg["provider"], api_key=cfg["api_key"], base_llm_url=cfg["base_url"])


def _finish(db, run: Run, cancelled: bool):
    statuses = [r.status for r in db.scalars(select(RunResult).where(RunResult.run_id == run.id))]
    if cancelled:
        run.status = "cancelled"
    elif any(s in ("failed", "error") for s in statuses):
        run.status = "failed"
    else:
        run.status = "passed"
    run.finished_at = datetime.utcnow()
    db.commit()


async def process_run(run_id: int, force: bool = False):
    with SessionLocal() as db:
        run = db.get(Run, run_id)
        if run is None or run.status not in ("queued", "running"):
            return
        run.status, run.started_at = "running", run.started_at or datetime.utcnow()
        db.commit()
        ctx = _context(db, run, force)
        result_ids = list(db.scalars(select(RunResult.id).where(
            RunResult.run_id == run_id, RunResult.status == "queued").order_by(RunResult.id)))
    os.makedirs(ctx.screenshot_dir, exist_ok=True)

    for rid in result_ids:
        if run_id in _cancelled:
            break
        with SessionLocal() as db:
            res = db.get(RunResult, rid)
            tc = db.get(TestCase, res.test_case_id)
            if tc is None:
                res.status, res.failure_reason = "skipped", "Test case was deleted"
                db.commit()
                continue
            spec = TestSpec(tc.id, tc.title, list(tc.steps or []), list(tc.expected or []), tc.replay_script)
            res.status = "running"
            db.commit()

        t0 = time.monotonic()
        try:
            out = await engine(spec, ctx)
        except Exception as e:
            log.exception("test %s failed to execute", spec.id)
            out = Outcome(status="error", mode="agent", failure_reason=f"{type(e).__name__}: {e}"[:2000])

        with SessionLocal() as db:
            res = db.get(RunResult, rid)
            res.status, res.mode = out.status, out.mode
            res.failure_reason, res.steps_log = out.failure_reason, out.steps
            res.duration_ms = int((time.monotonic() - t0) * 1000)
            tc = db.get(TestCase, spec.id)
            if tc is not None:
                if out.replay_script is not None:
                    tc.replay_script = out.replay_script
                elif out.clear_replay:
                    tc.replay_script = None
            db.commit()

    with SessionLocal() as db:
        run = db.get(Run, run_id)
        cancelled = run_id in _cancelled
        if cancelled:
            for r in db.scalars(select(RunResult).where(RunResult.run_id == run_id,
                                                        RunResult.status.in_(("queued", "running")))):
                r.status, r.failure_reason = "skipped", "Run cancelled"
        _finish(db, run, cancelled)
    _cancelled.discard(run_id)
