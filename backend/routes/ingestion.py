import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.dependencies import get_current_user, require_permission
from core.database import get_db
from core.models import IngestionJob
from core.schemas import AccessLevel, IngestionJobResponse, UserContext
from phases.phase2_async.tasks import ingest_pdf_task

UPLOAD_DIR = Path("data/uploads")
router = APIRouter(prefix="/api/v1/ingestion", tags=["Async Ingestion"])


@router.post("/upload-async", response_model=IngestionJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document_async(
    file: Annotated[UploadFile, File(...)],
    admin: Annotated[UserContext, Depends(require_permission("manage_docs"))],
    db: Annotated[Session, Depends(get_db)],
    access_level: Annotated[AccessLevel, Form()] = AccessLevel.INTERNAL,
    department: Annotated[str, Form()] = "compliance",
    doc_type: Annotated[str, Form()] = "Policy",
    chunk_size: Annotated[int, Form()] = 400,
    chunk_overlap: Annotated[int, Form()] = 50,
) -> IngestionJob:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are supported.",
        )

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename).name
    target_path = UPLOAD_DIR / safe_name
    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    target_path.write_bytes(content)

    job_id = str(uuid.uuid4())
    job = IngestionJob(
        job_id=job_id,
        doc_name=safe_name,
        access_level=access_level.value,
        department=department,
        doc_type=doc_type,
        status="queued",
        uploaded_by=admin.email,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        ingest_pdf_task.delay(
            job_id=job_id,
            pdf_path=str(target_path),
            doc_name=safe_name,
            access_level=access_level.value,
            department=department,
            doc_type=doc_type,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            user_id=admin.user_id,
        )
    except Exception as exc:
        job.status = "failed"
        job.error_message = f"Broker unavailable: {exc}"
        db.commit()
        db.refresh(job)

    return job


@router.get("/jobs", response_model=list[IngestionJobResponse])
def list_ingestion_jobs(
    _user: Annotated[UserContext, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[IngestionJob]:
    return list(db.scalars(select(IngestionJob).order_by(IngestionJob.id.desc()).limit(50)).all())


@router.get("/jobs/{job_id}", response_model=IngestionJobResponse)
def get_ingestion_job(
    job_id: str,
    _user: Annotated[UserContext, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> IngestionJob:
    job = db.scalar(select(IngestionJob).where(IngestionJob.job_id == job_id))
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return job