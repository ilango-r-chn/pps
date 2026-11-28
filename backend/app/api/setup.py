from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import require
from app.auth.permissions import Permission
from app.db.session import get_db
from app.schemas.api.ai_models import AiModelsOut
from app.schemas.api.setup import CommonQuestionOut, ServiceCategoryOut
from app.services import ai_models
from app.services import setup as svc

router = APIRouter(prefix="/setup", tags=["setup"])


@router.get("/service-categories", response_model=list[ServiceCategoryOut],
            dependencies=[require(Permission.VIEW)])
def service_categories(db: Session = Depends(get_db)):
    return svc.list_service_categories(db)


@router.get("/common-questions", response_model=list[CommonQuestionOut], dependencies=[require(Permission.VIEW)])
def common_questions(db: Session = Depends(get_db)):
    return svc.list_common_questions(db)


@router.get("/ai-models", response_model=AiModelsOut, dependencies=[require(Permission.AI_MODELS_VIEW)])
def ai_models_overview(db: Session = Depends(get_db)):
    """Active profile, purpose → model, embedding spaces and search outbox status (read-only, FR-31)."""
    return ai_models.overview(db)
