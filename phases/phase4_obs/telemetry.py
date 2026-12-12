from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.models import AuditLog, DocumentRecord, IngestionJob, QueryMetric, User


def record_query_metric(
    db: Session,
    user_email: str,
    user_role: str,
    question: str,
    latency_ms: float,
    retrieval_ms: float,
    generation_ms: float,
    estimated_tokens: int,
    source_count: int,
    cache_hit: bool,
    guardrail_flagged: bool,
    model: str,
) -> None:
    metric = QueryMetric(
        user_email=user_email,
        user_role=user_role,
        question_preview=question[:200],
        latency_ms=latency_ms,
        retrieval_ms=retrieval_ms,
        generation_ms=generation_ms,
        estimated_tokens=estimated_tokens,
        source_count=source_count,
        cache_hit=cache_hit,
        guardrail_flagged=guardrail_flagged,
        model=model,
    )
    db.add(metric)
    db.commit()


def get_overview_stats(db: Session, vector_stats: dict[str, object]) -> dict[str, object]:
    total_docs = db.scalar(select(func.count(DocumentRecord.id))) or 0
    total_users = db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0
    total_queries = db.scalar(select(func.count(QueryMetric.id))) or 0
    cache_hits = (
        db.scalar(select(func.count(QueryMetric.id)).where(QueryMetric.cache_hit.is_(True))) or 0
    )
    guardrail_blocks = (
        db.scalar(
            select(func.count(QueryMetric.id)).where(QueryMetric.guardrail_flagged.is_(True))
        )
        or 0
    )
    avg_latency = db.scalar(select(func.avg(QueryMetric.latency_ms))) or 0.0
    total_tokens = db.scalar(select(func.sum(QueryMetric.estimated_tokens))) or 0

    pending_jobs = (
        db.scalar(
            select(func.count(IngestionJob.id)).where(
                IngestionJob.status.in_(["queued", "processing"])
            )
        )
        or 0
    )
    failed_jobs = (
        db.scalar(select(func.count(IngestionJob.id)).where(IngestionJob.status == "failed")) or 0
    )
    audit_events = db.scalar(select(func.count(AuditLog.id))) or 0

    return {
        "total_documents": total_docs,
        "active_users": total_users,
        "total_queries": total_queries,
        "cache_hit_rate": round((cache_hits / total_queries) * 100, 1) if total_queries else 0.0,
        "avg_latency_ms": round(float(avg_latency), 2),
        "total_tokens": int(total_tokens),
        "guardrail_blocks": guardrail_blocks,
        "pending_ingestion_jobs": pending_jobs,
        "failed_ingestion_jobs": failed_jobs,
        "audit_events": audit_events,
        "vector_store": vector_stats,
    }


def get_metrics_series(db: Session, limit: int = 50) -> dict[str, object]:
    recent = list(
        db.scalars(select(QueryMetric).order_by(QueryMetric.id.desc()).limit(limit)).all()
    )
    recent.reverse()

    role_counts: dict[str, int] = {}
    for row in recent:
        role_counts[row.user_role] = role_counts.get(row.user_role, 0) + 1

    return {
        "timestamps": [row.created_at.isoformat() for row in recent],
        "latency_ms": [row.latency_ms for row in recent],
        "retrieval_ms": [row.retrieval_ms for row in recent],
        "generation_ms": [row.generation_ms for row in recent],
        "tokens": [row.estimated_tokens for row in recent],
        "cache_hits": [row.cache_hit for row in recent],
        "queries_by_role": role_counts,
    }