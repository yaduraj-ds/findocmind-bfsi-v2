from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.dependencies import get_current_user
from core.database import get_db
from core.pipeline import pipeline
from core.schemas import UserContext
from phases.phase4_obs.telemetry import get_metrics_series, get_overview_stats

router = APIRouter(prefix="/api/v1/analytics", tags=["Analytics & Observability"])


@router.get("/overview")
def analytics_overview(
    _user: Annotated[UserContext, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, object]:
    try:
        v_stats = pipeline.index_stats()
    except Exception:
        v_stats = {"collection": "findocmind_bfsi", "points_count": 0, "status": "offline"}
    return get_overview_stats(db, v_stats)


@router.get("/metrics")
def analytics_metrics(
    _user: Annotated[UserContext, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=5, le=200)] = 50,
) -> dict[str, object]:
    return get_metrics_series(db, limit=limit)