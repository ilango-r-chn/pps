"""FastAPI dependencies: current_user() and require(permission) (design.md §5)."""

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.auth.identity import User, resolve_user
from app.auth.permissions import Permission
from app.db.session import get_db
from app.settings import get_settings


def current_user(request: Request, x_user_id: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    settings = get_settings()
    if settings.auth_mode != "dev":  # SSO plugs in here next phase
        raise ApiError(401, "unauthenticated", "Authentication is not configured")
    user = resolve_user(db, x_user_id)
    if user is None:
        raise ApiError(401, "unknown_user", "Unknown or missing user (X-User-Id)")
    request.state.user = user
    return user


def require(permission: Permission):
    def dep(user: User = Depends(current_user)) -> User:
        if not user.can(permission):
            raise ApiError(403, "forbidden", f"Missing permission: {permission.value}",
                           details={"permission": permission.value})
        return user

    return Depends(dep)
