from fastapi import APIRouter
from sqlalchemy import text

from app.db.session import engine
from app.schemas.api.system import HealthOut
from app.search.health import index_status
from app.search.client import is_available
from app.settings import get_settings

router = APIRouter(tags=["system"])


def _db_ok() -> bool:
    try:
        with engine.connect() as c:
            c.execute(text("select 1"))
        return True
    except Exception:
        return False


def _broker_ok() -> bool:
    try:
        import redis

        return bool(redis.Redis.from_url(get_settings().celery_broker_url, socket_timeout=1).ping())
    except Exception:
        return False


@router.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    os_ok = is_available()
    db, broker = _db_ok(), _broker_ok()
    return HealthOut(status="ok" if (db and os_ok and broker) else "degraded", database=db, opensearch=os_ok,
                     broker=broker, search_indexes=index_status() if os_ok else {})
