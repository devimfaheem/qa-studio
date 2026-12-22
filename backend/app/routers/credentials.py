from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..crypto import encrypt
from ..db import get_db
from ..deps import get_or_404
from ..models import Credential
from .. import schemas as s

# Secrets are write-only: responses use CredentialOut, which has no secret field.
router = APIRouter(prefix="/api/credentials", tags=["credentials"])

@router.get("/{cred_id}", response_model=s.CredentialOut)
def get_cred(cred_id: int, db: Session = Depends(get_db)):
    return get_or_404(db, Credential, cred_id)

@router.patch("/{cred_id}", response_model=s.CredentialOut)
def update_cred(cred_id: int, body: s.CredentialPatch, db: Session = Depends(get_db)):
    cred = get_or_404(db, Credential, cred_id)
    data = body.model_dump(exclude_unset=True)
    if data.get("secret"):
        cred.secret_enc = encrypt(data.pop("secret"))
    for k in ("label", "username"):
        if data.get(k) is not None:
            setattr(cred, k, data[k])
    db.commit()
    db.refresh(cred)
    return cred

@router.delete("/{cred_id}", status_code=204)
def delete_cred(cred_id: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, Credential, cred_id))
    db.commit()
