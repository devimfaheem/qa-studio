import shutil
from collections import Counter
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..export import data as export_data, xlsx
from ..llm import store
from ..deps import get_or_404
from ..models import Application, Credential, Folder, Run, RunResult, TestCase
from ..runner import worker
from .. import schemas as s

router = APIRouter(prefix="/api/runs", tags=["runs"])


def _folder_ids(db: Session, root: int) -> list[int]:
    ids, frontier = [root], [root]
    while frontier:
        frontier = list(db.scalars(select(Folder.id).where(Folder.parent_id.in_(frontier))))
        ids += frontier
    return ids


def _select_tests(db: Session, body: s.RunIn) -> list[int]:
    q = select(TestCase.id).order_by(TestCase.id)
    if body.test_case_ids:
        found = set(db.scalars(q.where(TestCase.id.in_(body.test_case_ids))))
        missing = set(body.test_case_ids) - found
        if missing:
            raise HTTPException(404, f"Test cases not found: {sorted(missing)}")
        return [i for i in dict.fromkeys(body.test_case_ids)]
    q = q.where(TestCase.status != "archived")
    if body.folder_id is not None:
        get_or_404(db, Folder, body.folder_id)
        return list(db.scalars(q.where(TestCase.folder_id.in_(_folder_ids(db, body.folder_id)))))
    if body.all:
        return list(db.scalars(q))
    raise HTTPException(400, "Choose tests: test_case_ids, folder_id, or all=true")


def _counts(db: Session, run_id: int) -> dict[str, int]:
    return dict(Counter(db.scalars(select(RunResult.status).where(RunResult.run_id == run_id))))


def _out(db: Session, run: Run) -> dict:
    return {**s.RunOut.model_validate(run).model_dump(), "counts": _counts(db, run.id)}


@router.post("", response_model=s.RunDetailOut, status_code=201)
def create_run(body: s.RunIn, db: Session = Depends(get_db)):
    get_or_404(db, Application, body.application_id)
    if body.credential_id is not None:
        cred = get_or_404(db, Credential, body.credential_id)
        if cred.application_id != body.application_id:
            raise HTTPException(400, "Credential belongs to a different application")
    ids = _select_tests(db, body)
    if not ids:
        raise HTTPException(400, "No tests selected")
    run = Run(application_id=body.application_id, credential_id=body.credential_id, status="queued")
    db.add(run)
    db.flush()
    db.add_all(RunResult(run_id=run.id, test_case_id=i, status="queued", steps_log=[]) for i in ids)
    db.commit()
    worker.enqueue(run.id, body.force_agent)
    return get_run(run.id, db)


@router.get("", response_model=list[s.RunOut])
def list_runs(application_id: int | None = None, limit: int = 50, db: Session = Depends(get_db)):
    q = select(Run).order_by(Run.id.desc()).limit(min(limit, 200))
    if application_id is not None:
        q = q.where(Run.application_id == application_id)
    return [_out(db, r) for r in db.scalars(q)]


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx(db: Session, request: Request, ids: list[int], name: str) -> Response:
    for i in ids:
        if get_or_404(db, Run, i).status in ("queued", "running"):
            raise HTTPException(409, f"Run {i} is still active; export it when it finishes")
    body = xlsx.build(export_data.load_runs(db, ids), store.get_model(db)["name"], str(request.base_url))
    return Response(body, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/export.xlsx")  # before /{run_id} so the path isn't parsed as an id
def export_runs(ids: str, request: Request, db: Session = Depends(get_db)):
    try:
        run_ids = list(dict.fromkeys(int(x) for x in ids.split(",") if x.strip()))
    except ValueError:
        raise HTTPException(400, "ids must be comma-separated run ids")
    if not run_ids or len(run_ids) > 50:
        raise HTTPException(400, "Give 1 to 50 run ids")
    return _xlsx(db, request, run_ids, f"qa-runs-{'-'.join(map(str, run_ids[:5]))}.xlsx")


@router.get("/{run_id}/export.xlsx")
def export_run(run_id: int, request: Request, db: Session = Depends(get_db)):
    return _xlsx(db, request, [run_id], f"qa-run-{run_id}.xlsx")


@router.get("/{run_id}", response_model=s.RunDetailOut)
def get_run(run_id: int, db: Session = Depends(get_db)):
    run = get_or_404(db, Run, run_id)
    rows = db.execute(select(RunResult, TestCase.title).outerjoin(TestCase, TestCase.id == RunResult.test_case_id)
                      .where(RunResult.run_id == run_id).order_by(RunResult.id)).all()
    results = [{**s.RunResultOut.model_validate(r).model_dump(), "test_title": t} for r, t in rows]
    return {**_out(db, run), "results": results}


@router.post("/{run_id}/cancel", response_model=s.RunDetailOut)
def cancel_run(run_id: int, db: Session = Depends(get_db)):
    run = get_or_404(db, Run, run_id)
    if run.status == "queued":  # not started: finish it here; the worker will skip it
        for r in db.scalars(select(RunResult).where(RunResult.run_id == run_id)):
            r.status, r.failure_reason = "skipped", "Run cancelled"
        run.status = "cancelled"
        db.commit()
    elif run.status == "running":
        worker.cancel(run_id)  # worker stops after the current step/test
    return get_run(run_id, db)


@router.delete("/{run_id}", status_code=204)
def delete_run(run_id: int, db: Session = Depends(get_db)):
    run = get_or_404(db, Run, run_id)
    if run.status in ("queued", "running"):
        raise HTTPException(409, "Cancel the run before deleting it")
    db.delete(run)
    db.commit()
    shutil.rmtree(f"{worker.screenshot_root()}/run_{run_id}", ignore_errors=True)
