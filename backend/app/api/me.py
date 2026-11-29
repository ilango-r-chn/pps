from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.auth.identity import User, active_users
from app.db.session import get_db
from app.errors import ApiError
from app.schemas.api.me import MeOut, UserOut
from app.settings import get_settings

router = APIRouter(tags=["session"])


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(current_user)) -> MeOut:
    return MeOut(**user.model_dump(), permissions=sorted(user.permissions),
                 qa_answer_owner_roles=sorted(user.qa_answer_roles), auth_mode=get_settings().auth_mode)


@router.get("/users", response_model=list[UserOut])
def users(db: Session = Depends(get_db)) -> list[UserOut]:
    """Dev mode only: the list for the user switcher. No X-User-Id needed."""
    if get_settings().auth_mode != "dev":
        raise ApiError(404, "not_found", "Not available")
    return [UserOut(**u.model_dump()) for u in active_users(db)]
