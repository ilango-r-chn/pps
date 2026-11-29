"""Setup: common questions (read), departments and users (spec §3.8, §12.6). No FastAPI or Celery imports."""

import re
import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AppUser, CommonQuestion, Department, ProposalDepartment
from app.errors import ApiError, NotFound
from app.schemas.api.setup import DepartmentIn, DepartmentUpdate, UserIn, UserUpdate


def list_common_questions(session: Session, include_inactive: bool = True) -> Sequence[CommonQuestion]:
    q = select(CommonQuestion).order_by(CommonQuestion.sort_order, CommonQuestion.created_at)
    if not include_inactive:
        q = q.where(CommonQuestion.active.is_(True))
    return session.scalars(q).all()


# ------------------------------------------------------------------ departments


def list_departments(session: Session) -> Sequence[Department]:
    return session.scalars(select(Department).order_by(Department.type.desc(), Department.sort_order, Department.name)).all()


def _dept(session: Session, dept_id: uuid.UUID) -> Department:
    d = session.get(Department, dept_id)
    if d is None:
        raise NotFound("Department")
    return d


def _unique_dept(session: Session, type_: str, name: str, exclude: uuid.UUID | None = None) -> None:
    q = select(Department.id).where(Department.type == type_, func.lower(Department.name) == name.lower())
    if exclude:
        q = q.where(Department.id != exclude)
    if session.scalar(q) is not None:
        raise ApiError(409, "duplicate_department", f"A {type_} department called “{name}” already exists.")


def create_department(session: Session, data: DepartmentIn) -> Department:
    name = data.name.strip()
    _unique_dept(session, data.type, name)
    last = session.scalar(select(func.max(Department.sort_order)).where(Department.type == data.type)) or 0
    d = Department(name=name, type=data.type, active=True, sort_order=last + 1)
    session.add(d)
    session.flush()
    return d


def update_department(session: Session, dept_id: uuid.UUID, data: DepartmentUpdate) -> Department:
    d = _dept(session, dept_id)
    if data.name is not None:
        _unique_dept(session, d.type, data.name.strip(), exclude=d.id)
        d.name = data.name.strip()
    if data.active is not None:
        d.active = data.active
    return d


def delete_department(session: Session, dept_id: uuid.UUID) -> None:
    """Only unused departments can be deleted; a department with people or proposals is deactivated instead."""
    d = _dept(session, dept_id)
    users = session.scalar(select(func.count()).where(AppUser.department_id == d.id)) or 0
    props = session.scalar(select(func.count()).where(ProposalDepartment.department_id == d.id)) or 0
    if users or props:
        raise ApiError(409, "department_in_use",
                       f"“{d.name}” has {users} user(s) and {props} proposal(s). Deactivate it instead.")
    session.delete(d)


# ------------------------------------------------------------------ users


def list_users(session: Session) -> Sequence[AppUser]:
    return session.scalars(select(AppUser).order_by(AppUser.active.desc(), AppUser.name)).all()


def _user(session: Session, user_id: str) -> AppUser:
    u = session.get(AppUser, user_id)
    if u is None:
        raise NotFound("User")
    return u


def _check_user(session: Session, email: str, department_id: uuid.UUID | None, exclude: str | None = None) -> None:
    q = select(AppUser.id).where(func.lower(AppUser.email) == email.lower())
    if exclude:
        q = q.where(AppUser.id != exclude)
    if session.scalar(q) is not None:
        raise ApiError(409, "duplicate_email", f"A user with the email {email} already exists.")
    if department_id is not None:
        _dept(session, department_id)


def _new_id(session: Session, name: str) -> str:
    base = "u-" + ("-".join(re.findall(r"[a-z0-9]+", name.lower())) or "user")[:60]
    uid, n = base, 2
    while session.get(AppUser, uid) is not None:
        uid, n = f"{base}-{n}", n + 1
    return uid


def create_user(session: Session, data: UserIn) -> AppUser:
    email = data.email.strip()
    _check_user(session, email, data.department_id)
    u = AppUser(id=_new_id(session, data.name), name=data.name.strip(), email=email, department_id=data.department_id,
                role=data.role, active=True)
    session.add(u)
    session.flush()
    return u


def update_user(session: Session, user_id: str, data: UserUpdate, acting_user_id: str) -> AppUser:
    u = _user(session, user_id)
    fields = data.model_fields_set
    email = data.email.strip() if data.email is not None else u.email
    dept = data.department_id if "department_id" in fields else u.department_id
    _check_user(session, email, dept, exclude=u.id)
    if data.active is False and u.id == acting_user_id:
        raise ApiError(422, "cannot_deactivate_self", "You can't deactivate yourself.")
    if data.name is not None:
        u.name = data.name.strip()
    u.email, u.department_id = email, dept
    if data.role is not None:
        u.role = data.role
    if data.active is not None:
        u.active = data.active
    return u
