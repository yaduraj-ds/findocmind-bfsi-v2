from sqlalchemy import select

from core.database import SessionLocal
from core.models import IngestionJob, User
from core.pipeline import pipeline
from core.schemas import AccessLevel, DocumentACL, Role, UserContext
from phases.phase2_async.celery_app import celery_app


@celery_app.task(name="findocmind.ingest_pdf")
def ingest_pdf_task(
    job_id: str,
    pdf_path: str,
    doc_name: str,
    access_level: str,
    department: str,
    doc_type: str,
    chunk_size: int,
    chunk_overlap: int,
    user_id: int,
) -> dict[str, object]:
    with SessionLocal() as db:
        job = db.scalar(select(IngestionJob).where(IngestionJob.job_id == job_id))
        if not job:
            return {"status": "missing_job", "job_id": job_id}

        job.status = "processing"
        db.commit()

        try:
            db_user = db.get(User, user_id)
            if not db_user:
                raise ValueError("Uploading user not found.")

            user_ctx = UserContext(
                user_id=db_user.id,
                email=db_user.email,
                full_name=db_user.full_name,
                role=Role(db_user.role),
                is_active=db_user.is_active,
            )
            acl = DocumentACL(
                doc_type=doc_type,
                department=department,
                access_level=AccessLevel(access_level),
            )
            result = pipeline.ingest_document(
                db=db,
                user=user_ctx,
                pdf_path=pdf_path,
                acl=acl,
                doc_name=doc_name,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )
            job.status = "completed"
            job.chunk_count = result.chunk_count
            job.error_message = ""
            db.commit()
            return {"status": "completed", "doc_name": doc_name, "chunks": result.chunk_count}
        except Exception as exc:
            job.status = "failed"
            job.error_message = str(exc)
            db.commit()
            return {"status": "failed", "error": str(exc)}