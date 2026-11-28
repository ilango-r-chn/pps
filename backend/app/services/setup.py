"""Setup reads (phase 1). Editing screens arrive in phase 7."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import CommonQuestion, ServiceCategory


def list_service_categories(session: Session) -> Sequence[ServiceCategory]:
    return session.scalars(select(ServiceCategory).order_by(ServiceCategory.sort_order, ServiceCategory.name)).all()


def list_common_questions(session: Session, include_inactive: bool = True) -> Sequence[CommonQuestion]:
    q = select(CommonQuestion).order_by(CommonQuestion.sort_order, CommonQuestion.created_at)
    if not include_inactive:
        q = q.where(CommonQuestion.active.is_(True))
    return session.scalars(q).all()
