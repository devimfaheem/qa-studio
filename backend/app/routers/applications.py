from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..crypto import encrypt
from ..db import get_db
from ..deps import get_or_404
from ..models import Application, Credential
from .. import schemas as s

router = APIRouter(prefix="/api/applications", tags=["applications"])

@router.get("", response_model=list[s.ApplicationOut])
def list_apps(db: Session = Depends(get_db)):
    return db.scalars(select(Application).order_by(Application.name)).all()

@router.post("", response_model=s.ApplicationOut, status_code=201)
def create_app(body: s.ApplicationIn, db: Session = Depends(get_db)):
    app = Application(**body.model_dump())
    db.add(app)
    db.commit()
    db.refresh(app)
    return app

@router.get("/{app_id}", response_model=s.ApplicationOut)
def get_app(app_id: int, db: Session = Depends(get_db)):
    return get_or_404(db, Application, app_id)

@router.patch("/{app_id}", response_model=s.ApplicationOut)
def update_app(app_id: int, body: s.ApplicationPatch, db: Session = Depends(get_db)):
    app = get_or_404(db, Application, app_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(app, k, v)
    db.commit()
    db.refresh(app)
    return app

@router.delete("/{app_id}", status_code=204)
def delete_app(app_id: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, Application, app_id))
    db.commit()

# --- Credentials (nested under app for create/list) ---
@router.get("/{app_id}/credentials", response_model=list[s.CredentialOut])
def list_creds(app_id: int, db: Session = Depends(get_db)):
    get_or_404(db, Application, app_id)
    q = select(Credential).where(Credential.application_id == app_id).order_by(Credential.label)
    return db.scalars(q).all()

@router.post("/{app_id}/credentials", response_model=s.CredentialOut, status_code=201)
def create_cred(app_id: int, body: s.CredentialIn, db: Session = Depends(get_db)):
    get_or_404(db, Application, app_id)
    cred = Credential(application_id=app_id, label=body.label, username=body.username,
                      secret_enc=encrypt(body.secret))
    db.add(cred)
    db.commit()
    db.refresh(cred)
    return cred
