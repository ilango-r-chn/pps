"""Application errors. No FastAPI import, so services can raise them (CLAUDE.md layering)."""

from typing import Any


class ApiError(Exception):
    """An error with an HTTP status and a stable code; rendered as {"error": {...}} by the API."""

    def __init__(self, status: int, code: str, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details


class NotFound(ApiError):
    def __init__(self, what: str):
        super().__init__(404, "not_found", f"{what} not found")


class Forbidden(ApiError):
    def __init__(self, message: str, permission: str | None = None):
        super().__init__(403, "forbidden", message, {"permission": permission} if permission else None)


class Conflict(ApiError):
    def __init__(self, code: str, message: str):
        super().__init__(409, code, message)
