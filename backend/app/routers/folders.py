from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_or_404
from ..models import Folder
from .. import schemas as s

router = APIRouter(prefix="/api/folders", tags=["folders"])

def _check_parent(db: Session, folder_id: int | None, parent_id: int | None):
    """Parent must exist and must not be the folder itself or one of its descendants."""
    if parent_id is None:
        return
    get_or_404(db, Folder, parent_id)
    cur = parent_id
    while cur is not None:
        if cur == folder_id:
            raise HTTPException(400, "Folder cannot be moved into itself or a descendant")
        cur = db.scalar(select(Folder.parent_id).where(Folder.id == cur))

@router.get("", response_model=list[s.FolderOut])
def list_folders(db: Session = Depends(get_db)):
    return db.scalars(select(Folder).order_by(Folder.name)).all()

@router.get("/tree", response_model=list[s.FolderNode])
def folder_tree(db: Session = Depends(get_db)):
    nodes = {f.id: s.FolderNode.model_validate(f) for f in
             db.scalars(select(Folder).order_by(Folder.name)).all()}
    roots = []
    for n in nodes.values():
        (nodes[n.parent_id].children if n.parent_id in nodes else roots).append(n)
    return roots

@router.post("", response_model=s.FolderOut, status_code=201)
def create_folder(body: s.FolderIn, db: Session = Depends(get_db)):
    _check_parent(db, None, body.parent_id)
    f = Folder(**body.model_dump())
    db.add(f)
    db.commit()
    db.refresh(f)
    return f

@router.patch("/{folder_id}", response_model=s.FolderOut)
def update_folder(folder_id: int, body: s.FolderPatch, db: Session = Depends(get_db)):
    f = get_or_404(db, Folder, folder_id)
    data = body.model_dump(exclude_unset=True)
    if "parent_id" in data:
        _check_parent(db, folder_id, data["parent_id"])
        f.parent_id = data["parent_id"]
    if data.get("name"):
        f.name = data["name"]
    db.commit()
    db.refresh(f)
    return f

@router.delete("/{folder_id}", status_code=204)
def delete_folder(folder_id: int, db: Session = Depends(get_db)):
    # DB cascades subfolders; test cases in them become unfiled (folder_id SET NULL).
    db.delete(get_or_404(db, Folder, folder_id))
    db.commit()
