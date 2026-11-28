"""Dev-only helpers (AUTH_MODE=dev)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import require
from app.auth.identity import User
from app.auth.permissions import Permission
from app.db.session import get_db
from app.errors import ApiError
from app.schemas.api.jobs import JobOut
from app.services import jobs as job_service
from app.settings import get_settings
from app.workers import dispatch

router = APIRouter(prefix="/dev", tags=["dev"])


@router.post("/dummy-job", response_model=JobOut, status_code=202)
def dummy_job(user: User = require(Permission.DEV_TOOLS), db: Session = Depends(get_db)):
    if get_settings().auth_mode != "dev":
        raise ApiError(404, "not_found", "Not available")
    job = job_service.create_job(db, "dev.dummy", step="dummy", created_by=user.id)
    db.commit()
    job.celery_task_id = dispatch.send("dev.dummy_job", str(job.id))
    db.commit()
    return job
