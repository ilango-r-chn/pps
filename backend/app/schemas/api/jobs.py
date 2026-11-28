import uuid
from datetime import datetime
from typing import Literal

from app.schemas.api.common import Timestamps

JobStatus = Literal["queued", "running", "done", "failed", "skipped", "cancelled"]


class JobOut(Timestamps):
    type: str
    target_type: str | None
    target_id: uuid.UUID | None
    step: str | None
    status: JobStatus
    progress: int
    message: str | None
    error: str | None
    attempts: int
    started_at: datetime | None
    finished_at: datetime | None
