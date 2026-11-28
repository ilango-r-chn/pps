import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.permissions import Permission
from app.auth.deps import require
from app.db.session import get_db
from app.schemas.api.jobs import JobOut
from app.services import jobs as job_service

router = APIRouter(tags=["jobs"])


@router.get("/jobs/{job_id}", response_model=JobOut, dependencies=[require(Permission.VIEW)])
def get_job(job_id: uuid.UUID, db: Session = Depends(get_db)):
    return job_service.get_job(db, job_id)


@router.get("/jobs", response_model=list[JobOut], dependencies=[require(Permission.VIEW)])
def list_jobs(target_type: str | None = None, target_id: uuid.UUID | None = None, db: Session = Depends(get_db)):
    return job_service.list_jobs(db, target_type=target_type, target_id=target_id)
