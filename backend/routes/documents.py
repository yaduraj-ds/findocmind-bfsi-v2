from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from backend.dependencies import get_current_user, require_permission
from core.database import get_db
from core.pipeline import pipeline
from core.schemas import (
    AccessLevel,
    DocumentACL,
    DocumentACLUpdateRequest,
    DocumentResponse,
    IngestResult,
    UserContext,
)

UPLOAD_DIR = Path("data/uploads")
router = APIRouter(prefix="/api/v1/documents", tags=["Documents"])


@router.post("/upload", response_model=IngestResult, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: Annotated[UploadFile, File(...)],
    admin: Annotated[UserContext, Depends(require_permission("manage_docs"))],
    db: Annotated[Session, Depends(get_db)],
    access_level: Annotated[AccessLevel, Form()] = AccessLevel.INTERNAL,
    department: Annotated[str, Form()] = "compliance",
    doc_type: Annotated[str, Form()] = "Policy",
    chunk_size: Annotated[int, Form()] = 400,
    chunk_overlap: Annotated[int, Form()] = 50,
) -> IngestResult:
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
    acl = DocumentACL(doc_type=doc_type, department=department, access_level=access_level)

    try:
        return pipeline.ingest_document(
            db=db,
            user=admin,
            pdf_path=target_path,
            acl=acl,
            doc_name=safe_name,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("", response_model=list[DocumentResponse])
def list_documents(
    current_user: Annotated[UserContext, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[DocumentResponse]:
    return pipeline.list_documents(db, current_user)


@router.get("/stats")
def get_vector_stats(
    _user: Annotated[UserContext, Depends(get_current_user)],
) -> dict[str, object]:
    return pipeline.index_stats()


@router.patch("/{doc_id}/acl", response_model=DocumentResponse)
def update_acl(
    doc_id: int,
    payload: DocumentACLUpdateRequest,
    admin: Annotated[UserContext, Depends(require_permission("manage_docs"))],
    db: Annotated[Session, Depends(get_db)],
) -> DocumentResponse:
    try:
        return pipeline.update_document_acl(
            db=db,
            user=admin,
            doc_id=doc_id,
            access_level=payload.access_level,
            department=payload.department,
            doc_type=payload.doc_type,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/{doc_id}")
def delete_document(
    doc_id: int,
    admin: Annotated[UserContext, Depends(require_permission("manage_docs"))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    try:
        deleted_name = pipeline.delete_document(db=db, user=admin, doc_id=doc_id)
        return {"status": "deleted", "doc_name": deleted_name}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc