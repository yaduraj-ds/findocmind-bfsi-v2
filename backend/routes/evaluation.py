from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.dependencies import require_permission
from core.database import get_db
from core.models import EvaluationRun
from core.pipeline import pipeline
from core.schemas import EvaluationRequest, EvaluationRunResponse, UserContext
from phases.phase3_hard.evaluation import run_ragas_evaluation

router = APIRouter(prefix="/api/v1/evaluation", tags=["RAGAS Evaluation"])


@router.post("/run", response_model=EvaluationRunResponse, status_code=status.HTTP_201_CREATED)
def trigger_evaluation(
    payload: EvaluationRequest,
    user: Annotated[UserContext, Depends(require_permission("run_eval"))],
    db: Annotated[Session, Depends(get_db)],
) -> EvaluationRun:
    try:
        return run_ragas_evaluation(
            db=db,
            rag=pipeline,
            user=user,
            samples=payload.samples,
            top_k=payload.top_k,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get("/history", response_model=list[EvaluationRunResponse])
def evaluation_history(
    _user: Annotated[UserContext, Depends(require_permission("run_eval"))],
    db: Annotated[Session, Depends(get_db)],
) -> list[EvaluationRun]:
    return list(db.scalars(select(EvaluationRun).order_by(EvaluationRun.id.desc()).limit(25)).all())