"""Setup: common questions, departments, users, AI models (spec §11). Thin routes."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import require
from app.auth.identity import User
from app.auth.permissions import Permission
from app.db.session import get_db
from app.schemas.api.ai_models import AiModelsOut
from app.schemas.api.qa import CommonQuestionIn, CommonQuestionUpdate, DuplicateCheckIn, DuplicateMatchOut, ReorderIn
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
from app.services import qa as qa_service
from app.services import setup as svc

router = APIRouter(prefix="/setup", tags=["setup"])


@router.get("/common-questions", response_model=list[CommonQuestionOut], dependencies=[require(Permission.VIEW)])
def common_questions(db: Session = Depends(get_db)):
    return svc.list_common_questions(db)


@router.post("/common-questions/check-duplicates", response_model=list[DuplicateMatchOut],
             dependencies=[require(Permission.VIEW)])
def check_common_duplicates(body: DuplicateCheckIn):
    """FR-28: similar active common questions (≥ QA_DUP_LOW)."""
    return qa_service.similar(body.text, None, body.exclude_id)


@router.post("/common-questions", response_model=CommonQuestionOut, status_code=201)
def create_common_question(body: CommonQuestionIn, user: User = require(Permission.SETUP_COMMON_QUESTIONS),
                           db: Session = Depends(get_db)):
    c = qa_service.create_common(db, body, user)
    db.commit()
    return c


@router.patch("/common-questions/{question_id}", response_model=CommonQuestionOut,
              dependencies=[require(Permission.SETUP_COMMON_QUESTIONS)])
def update_common_question(question_id: uuid.UUID, body: CommonQuestionUpdate, db: Session = Depends(get_db)):
    c = qa_service.update_common(db, question_id, body)
    db.commit()
    return c


@router.post("/common-questions/reorder", status_code=204, dependencies=[require(Permission.SETUP_COMMON_QUESTIONS)])
def reorder_common_questions(body: ReorderIn, db: Session = Depends(get_db)):
    qa_service.reorder_common(db, body.ids)
    db.commit()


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
