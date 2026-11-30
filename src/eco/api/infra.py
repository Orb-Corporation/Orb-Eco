"""Bring-your-own-infrastructure targets. Stores configuration only: Eco does
not deploy to these endpoints yet and sends no user data to them."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from eco.api import schemas as s
from eco.api.deps import current_user
from eco.db import get_db
from eco.models import InfraTarget, User

router = APIRouter(prefix="/api/infra", tags=["infrastructure"])
MAX_TARGETS = 10


def _out(t: InfraTarget) -> s.InfraOut:
    return s.InfraOut(id=t.id, name=t.name, kind=t.kind, endpoint=t.endpoint, created_at=t.created_at)


@router.get("/targets", response_model=list[s.InfraOut])
def list_targets(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [_out(t) for t in db.scalars(select(InfraTarget).where(InfraTarget.user_id == user.id))]


@router.post("/targets", response_model=s.InfraOut, status_code=201)
def add_target(body: s.InfraIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    count = db.scalar(select(func.count()).select_from(InfraTarget).where(InfraTarget.user_id == user.id))
    if count >= MAX_TARGETS:
        raise HTTPException(409, f"You can save up to {MAX_TARGETS} infrastructure targets.")
    target = InfraTarget(user_id=user.id, name=body.name.strip(), endpoint=body.endpoint)
    db.add(target)
    db.commit()
    return _out(target)


@router.delete("/targets/{target_id}", status_code=204)
def delete_target(target_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    target = db.get(InfraTarget, target_id)
    if target is None or target.user_id != user.id:
        raise HTTPException(404, "Target not found.")
    db.delete(target)
    db.commit()
