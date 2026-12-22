"""Collects plain rows for the run export. Reads only what the report needs (never credential secrets)."""
from collections import Counter
from dataclasses import dataclass, field
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import Application, Credential, Folder, Run, RunResult, TestCase

FAILED = ("failed", "error")


@dataclass
class ResultRow:
    run_id: int
    test_id: int
    title: str
    folder: str
    priority: str
    status: str
    mode: str | None
    duration_ms: int | None
    failure_reason: str | None
    steps: list[dict]


@dataclass
class RunRow:
    run: Run
    app_name: str
    base_url: str
    credential_label: str | None
    counts: Counter
    results: list[ResultRow] = field(default_factory=list)


def _folder_paths(db: Session) -> dict[int, str]:
    rows = {f.id: (f.parent_id, f.name) for f in db.scalars(select(Folder))}
    paths: dict[int, str] = {}

    def path(fid: int, depth: int = 0) -> str:
        if fid not in paths:
            parent, name = rows.get(fid, (None, f"#{fid}"))
            up = path(parent, depth + 1) if parent in rows and depth < 50 else ""
            paths[fid] = f"{up} / {name}" if up else name
        return paths[fid]

    return {fid: path(fid) for fid in rows}


def load_runs(db: Session, run_ids: list[int]) -> list[RunRow]:
    folders = _folder_paths(db)
    out = []
    for rid in run_ids:
        run = db.get(Run, rid)
        app = db.get(Application, run.application_id)
        cred = db.get(Credential, run.credential_id) if run.credential_id else None
        rows = db.execute(select(RunResult, TestCase).outerjoin(TestCase, TestCase.id == RunResult.test_case_id)
                          .where(RunResult.run_id == rid).order_by(RunResult.id)).all()
        rr = RunRow(run, app.name if app else f"#{run.application_id}", app.base_url if app else "",
                    cred.label if cred else None, Counter(r.status for r, _ in rows))
        for r, tc in rows:
            rr.results.append(ResultRow(
                rid, r.test_case_id, tc.title if tc else f"Deleted test #{r.test_case_id}",
                folders.get(tc.folder_id, "") if tc and tc.folder_id else "", tc.priority if tc else "",
                r.status, r.mode, r.duration_ms, r.failure_reason, list(r.steps_log or [])))
        out.append(rr)
    return out
