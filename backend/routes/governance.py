from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.dependencies import require_permission
from core.database import get_db
from core.models import AuditLog
from core.schemas import AuditLogResponse, UserContext

router = APIRouter(prefix="/api/v1/governance", tags=["Governance & Audit"])


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    _user: Annotated[UserContext, Depends(require_permission("view_audit"))],
    db: Annotated[Session, Depends(get_db)],
    action: Annotated[str | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[AuditLog]:
    stmt = select(AuditLog).order_by(AuditLog.id.desc())
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if status_filter:
        stmt = stmt.where(AuditLog.status == status_filter)
    return list(db.scalars(stmt.limit(limit)).all())


@router.get("/security-events", response_model=list[AuditLogResponse])
def list_security_events(
    _user: Annotated[UserContext, Depends(require_permission("view_audit"))],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[AuditLog]:
    stmt = (
        select(AuditLog)
        .where(AuditLog.status.in_(["denied", "failed", "blocked"]))
        .order_by(AuditLog.id.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt).all())