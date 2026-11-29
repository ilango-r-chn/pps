"""Setup: common questions, departments, users, AI models (spec §11). Thin routes."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import require
from app.auth.identity import User
from app.auth.permissions import Permission
from app.db.session import get_db
from app.schemas.api.ai_models import AiModelsOut
from app.schemas.api.setup import (
    CommonQuestionOut,
    DepartmentIn,
    DepartmentOut,
    DepartmentUpdate,
    UserAdminOut,
    UserIn,
    UserUpdate,
)
from app.services import ai_models
from app.services import setup as svc

router = APIRouter(prefix="/setup", tags=["setup"])


@router.get("/common-questions", response_model=list[CommonQuestionOut], dependencies=[require(Permission.VIEW)])
def common_questions(db: Session = Depends(get_db)):
    return svc.list_common_questions(db)


# ------------------------------------------------------------------ departments


@router.get("/departments", response_model=list[DepartmentOut], dependencies=[require(Permission.VIEW)])
def departments(db: Session = Depends(get_db)):
    return svc.list_departments(db)


@router.post("/departments", response_model=DepartmentOut, status_code=201,
             dependencies=[require(Permission.SETUP_DEPARTMENTS)])
def create_department(body: DepartmentIn, db: Session = Depends(get_db)):
    d = svc.create_department(db, body)
    db.commit()
    return d


@router.patch("/departments/{department_id}", response_model=DepartmentOut,
              dependencies=[require(Permission.SETUP_DEPARTMENTS)])
def update_department(department_id: uuid.UUID, body: DepartmentUpdate, db: Session = Depends(get_db)):
    d = svc.update_department(db, department_id, body)
    db.commit()
    return d


@router.delete("/departments/{department_id}", status_code=204, dependencies=[require(Permission.SETUP_DEPARTMENTS)])
def delete_department(department_id: uuid.UUID, db: Session = Depends(get_db)):
    svc.delete_department(db, department_id)
    db.commit()


# ------------------------------------------------------------------ users


@router.get("/users", response_model=list[UserAdminOut], dependencies=[require(Permission.VIEW)])
def users(db: Session = Depends(get_db)):
    return svc.list_users(db)


@router.post("/users", response_model=UserAdminOut, status_code=201, dependencies=[require(Permission.SETUP_USERS)])
def create_user(body: UserIn, db: Session = Depends(get_db)):
    u = svc.create_user(db, body)
    db.commit()
    return u


@router.patch("/users/{user_id}", response_model=UserAdminOut)
def update_user(user_id: str, body: UserUpdate, user: User = require(Permission.SETUP_USERS), db: Session = Depends(get_db)):
    u = svc.update_user(db, user_id, body, user.id)
    db.commit()
    return u


@router.get("/ai-models", response_model=AiModelsOut, dependencies=[require(Permission.AI_MODELS_VIEW)])
def ai_models_overview(db: Session = Depends(get_db)):
    """Active profile, purpose → model, embedding spaces and search outbox status (read-only, FR-31)."""
    return ai_models.overview(db)
