from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_or_404
from ..models import Folder, TestCase, TestCaseVersion
from .. import schemas as s

router = APIRouter(prefix="/api/test-cases", tags=["test-cases"])

# Changing these creates a new version. status/folder moves don't.
CONTENT = ("title", "priority", "tags", "description", "acceptance_criteria", "steps", "expected")

def _snapshot(tc: TestCase) -> dict:
    return {k: getattr(tc, k) for k in CONTENT}

def _save_version(db: Session, tc: TestCase, note: str | None):
    db.add(TestCaseVersion(test_case_id=tc.id, version=tc.version,
                           snapshot=_snapshot(tc), change_note=note))

def _check_folder(db: Session, folder_id: int | None):
    if folder_id is not None:
        get_or_404(db, Folder, folder_id)

def _apply(db: Session, tc: TestCase, data: dict, note: str | None) -> TestCase:
    changed = {k: v for k, v in data.items() if k in CONTENT and getattr(tc, k) != v}
    for k, v in changed.items():
        setattr(tc, k, v)
    if changed:
        tc.version += 1
        if "steps" in changed:
            tc.replay_script = None  # recorded actions no longer match the steps
        _save_version(db, tc, note)
    return tc

@router.get("", response_model=list[s.TestCaseOut])
def list_tests(folder_id: int | None = None, unfiled: bool = False, status: str | None = None,
               tag: str | None = None, q: str | None = None, db: Session = Depends(get_db)):
    stmt = select(TestCase).order_by(TestCase.title)
    if unfiled:
        stmt = stmt.where(TestCase.folder_id.is_(None))
    elif folder_id is not None:
        stmt = stmt.where(TestCase.folder_id == folder_id)
    if status:
        stmt = stmt.where(TestCase.status == status)
    if q:
        stmt = stmt.where(TestCase.title.ilike(f"%{q}%"))
    rows = db.scalars(stmt).all()
    return [t for t in rows if tag in (t.tags or [])] if tag else rows

@router.post("", response_model=s.TestCaseOut, status_code=201)
def create_test(body: s.TestCaseIn, db: Session = Depends(get_db)):
    _check_folder(db, body.folder_id)
    tc = TestCase(**body.model_dump(), version=1)
    db.add(tc)
    db.flush()
    _save_version(db, tc, "created")
    db.commit()
    db.refresh(tc)
    return tc

@router.post("/move", response_model=list[s.TestCaseOut])
def move_tests(body: s.MoveIn, db: Session = Depends(get_db)):
    _check_folder(db, body.folder_id)
    db.execute(update(TestCase).where(TestCase.id.in_(body.ids)).values(folder_id=body.folder_id))
    db.commit()
    return db.scalars(select(TestCase).where(TestCase.id.in_(body.ids))).all()

@router.get("/{tc_id}", response_model=s.TestCaseOut)
def get_test(tc_id: int, db: Session = Depends(get_db)):
    return get_or_404(db, TestCase, tc_id)

@router.patch("/{tc_id}", response_model=s.TestCaseOut)
def update_test(tc_id: int, body: s.TestCasePatch, db: Session = Depends(get_db)):
    tc = get_or_404(db, TestCase, tc_id)
    data = body.model_dump(exclude_unset=True)
    note = data.pop("change_note", None)
    base = data.pop("base_version", None)
    if base is not None and base != tc.version:
        raise HTTPException(409, f"Test changed since v{base} (now v{tc.version}); review again")
    if "folder_id" in data:
        _check_folder(db, data["folder_id"])
        tc.folder_id = data.pop("folder_id")
    if data.get("status"):
        tc.status = data.pop("status")
    _apply(db, tc, {k: v for k, v in data.items() if v is not None or k in ("acceptance_criteria", "description")}, note)
    db.commit()
    db.refresh(tc)
    return tc

@router.delete("/{tc_id}", status_code=204)
def delete_test(tc_id: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, TestCase, tc_id))
    db.commit()

@router.delete("/{tc_id}/replay", response_model=s.TestCaseOut)
def clear_replay(tc_id: int, db: Session = Depends(get_db)):
    """Drop the recorded actions; the next run uses the LLM agent and re-records."""
    tc = get_or_404(db, TestCase, tc_id)
    tc.replay_script = None
    db.commit()
    db.refresh(tc)
    return tc

@router.get("/{tc_id}/versions", response_model=list[s.TestCaseVersionOut])
def list_versions(tc_id: int, db: Session = Depends(get_db)):
    get_or_404(db, TestCase, tc_id)
    q = select(TestCaseVersion).where(TestCaseVersion.test_case_id == tc_id) \
        .order_by(TestCaseVersion.version.desc())
    return db.scalars(q).all()

@router.post("/{tc_id}/versions/{version}/restore", response_model=s.TestCaseOut)
def restore_version(tc_id: int, version: int, db: Session = Depends(get_db)):
    tc = get_or_404(db, TestCase, tc_id)
    v = db.scalar(select(TestCaseVersion).where(
        TestCaseVersion.test_case_id == tc_id, TestCaseVersion.version == version))
    if v is None:
        raise HTTPException(404, f"Version {version} not found")
    _apply(db, tc, v.snapshot, f"restored from v{version}")
    db.commit()
    db.refresh(tc)
    return tc
