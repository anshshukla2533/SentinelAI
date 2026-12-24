"""Routes for filters shared with the workspace. Private ones stay in the browser."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .audit import record
from .auth import get_current_user, get_db, require_editor
from .models import SavedView, User
from .tenancy import tenant_clause

router = APIRouter()

MAX_VIEWS = 50


class SavedViewCreate(BaseModel):
    path: Literal["/dashboard/alerts", "/dashboard/logs", "/dashboard/monitoring", "/dashboard/reports"]
    name: str = Field(max_length=40)
    search: str = Field(min_length=1, max_length=500)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a name")
        return value.strip()


def _serialize(view: SavedView) -> dict:
    return {"id": view.id, "path": view.path, "name": view.name, "search": view.search}


@router.get("/views")
def list_views(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [_serialize(view) for view in db.query(SavedView).filter(tenant_clause(SavedView, user)).order_by(SavedView.name)]


@router.post("/views", status_code=201)
def create_view(payload: SavedViewCreate, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    if db.query(SavedView).filter(tenant_clause(SavedView, user)).count() >= MAX_VIEWS:
        raise HTTPException(status_code=409, detail=f"A workspace can share at most {MAX_VIEWS} views")
    view = SavedView(organization_id=user.workspace_id, **payload.model_dump())
    db.add(view)
    record(db, user, f"Shared the view {view.name}")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A shared view with this name exists. Choose another name.")
    return _serialize(view)


@router.delete("/views/{view_id}", status_code=204)
def delete_view(view_id: int, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    view = db.query(SavedView).filter(SavedView.id == view_id, tenant_clause(SavedView, user)).first()
    if view is None:
        raise HTTPException(status_code=404, detail="View not found")
    record(db, user, f"Removed the shared view {view.name}")
    db.delete(view)
    db.commit()
