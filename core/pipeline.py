import time
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.auth import allowed_roles_for_level, has_permission, record_audit_event
from core.embeddings import EmbeddingProvider, get_embedding_provider
from core.generation import generate_answer, stream_answer
from core.ingestion import ingest_pdf
from core.models import DocumentRecord
from core.schemas import (
    AccessLevel,
    ChatRequest,
    ChatResponse,
    DocumentACL,
    DocumentResponse,
    IngestResult,
    SourceCitation,
    UserContext,
)
from core.vector_store import VectorStore, get_vector_store


class RAGPipeline:
    def __init__(
        self,
        embedding_provider: EmbeddingProvider | None = None,
        vector_store: VectorStore | None = None,
    ) -> None:
        self._embedder = embedding_provider
        self._store = vector_store

    @property
    def embedder(self) -> EmbeddingProvider:
        if self._embedder is None:
            self._embedder = get_embedding_provider()
        return self._embedder

    @property
    def store(self) -> VectorStore:
        if self._store is None:
            self._store = get_vector_store()
        return self._store

    def ingest_document(
        self,
        db: Session,
        user: UserContext,
        pdf_path: str | Path,
        acl: DocumentACL,
        doc_name: str | None = None,
        chunk_size: int = 400,
        chunk_overlap: int = 50,
    ) -> IngestResult:
        if not has_permission(user.role, "manage_docs"):
            record_audit_event(db, user.email, user.role.value, "doc:ingest", "denied")
            raise PermissionError("Only admins can ingest documents.")

        resolved_name = doc_name or Path(pdf_path).name
        roles = acl.allowed_roles or allowed_roles_for_level(acl.access_level)
        effective_acl = acl.model_copy(update={"allowed_roles": roles})

        chunks, page_count = ingest_pdf(
            pdf_path=pdf_path,
            acl=effective_acl,
            doc_name=resolved_name,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

        self.store.delete_document(resolved_name)
        embeddings = self.embedder.embed_texts([chunk.text for chunk in chunks])
        self.store.upsert_chunks(chunks, embeddings)

        record = db.scalar(select(DocumentRecord).where(DocumentRecord.doc_name == resolved_name))
        if record:
            record.file_path = str(pdf_path)
            record.doc_type = effective_acl.doc_type
            record.department = effective_acl.department
            record.access_level = effective_acl.access_level.value
            record.allowed_roles = ",".join(roles)
            record.status = "indexed"
            record.page_count = page_count
            record.chunk_count = len(chunks)
            record.uploaded_by = user.email
        else:
            record = DocumentRecord(
                doc_name=resolved_name,
                file_path=str(pdf_path),
                doc_type=effective_acl.doc_type,
                department=effective_acl.department,
                access_level=effective_acl.access_level.value,
                allowed_roles=",".join(roles),
                status="indexed",
                page_count=page_count,
                chunk_count=len(chunks),
                uploaded_by=user.email,
            )
            db.add(record)

        db.commit()
        db.refresh(record)

        record_audit_event(
            db,
            user.email,
            user.role.value,
            "doc:ingest",
            "success",
            f"{resolved_name} ({effective_acl.access_level.value}, {len(chunks)} chunks)",
        )
        return IngestResult(
            doc_id=record.id,
            doc_name=resolved_name,
            page_count=page_count,
            chunk_count=len(chunks),
            total_tokens=sum(chunk.token_count for chunk in chunks),
            access_level=effective_acl.access_level,
            department=effective_acl.department,
            doc_type=effective_acl.doc_type,
        )

    def retrieve_sources(
        self,
        user: UserContext,
        request: ChatRequest,
    ) -> list[SourceCitation]:
        query_vector = self.embedder.embed_query(request.question)
        return self.store.search(
            query=request.question,
            query_vector=query_vector,
            user_role=user.role.value,
            top_k=request.top_k,
            doc_type=request.doc_type,
            department=request.department,
            doc_name=request.doc_name,
        )

    def query_document(
        self,
        db: Session,
        user: UserContext,
        request: ChatRequest,
    ) -> ChatResponse:
        started = time.perf_counter()
        sources = self.retrieve_sources(user, request)
        answer, model = generate_answer(request.question, sources)
        latency_ms = round((time.perf_counter() - started) * 1000, 2)

        cited_docs = sorted({src.doc_name for src in sources})
        record_audit_event(
            db,
            user.email,
            user.role.value,
            "rag:query",
            "success",
            f"docs={cited_docs} latency_ms={latency_ms}",
        )
        return ChatResponse(
            answer=answer,
            sources=sources,
            latency_ms=latency_ms,
            cache_hit=False,
            model=model,
        )

    def stream_query_document(
        self,
        db: Session,
        user: UserContext,
        request: ChatRequest,
    ) -> tuple[list[SourceCitation], Iterator[str]]:
        sources = self.retrieve_sources(user, request)
        cited_docs = sorted({src.doc_name for src in sources})
        record_audit_event(
            db,
            user.email,
            user.role.value,
            "rag:stream_query",
            "success",
            f"docs={cited_docs}",
        )
        return sources, stream_answer(request.question, sources)

    def list_documents(self, db: Session, user: UserContext) -> list[DocumentResponse]:
        records = list(db.scalars(select(DocumentRecord).order_by(DocumentRecord.id.desc())).all())
        visible: list[DocumentResponse] = []
        for rec in records:
            roles = [role for role in rec.allowed_roles.split(",") if role]
            if user.role.value in roles:
                visible.append(
                    DocumentResponse(
                        id=rec.id,
                        doc_name=rec.doc_name,
                        doc_type=rec.doc_type,
                        department=rec.department,
                        access_level=AccessLevel(rec.access_level),
                        allowed_roles=roles,
                        status=rec.status,
                        page_count=rec.page_count,
                        chunk_count=rec.chunk_count,
                        uploaded_by=rec.uploaded_by,
                        created_at=rec.created_at,
                    )
                )
        return visible

    def update_document_acl(
        self,
        db: Session,
        user: UserContext,
        doc_id: int,
        access_level: AccessLevel,
        department: str | None = None,
        doc_type: str | None = None,
    ) -> DocumentResponse:
        if not has_permission(user.role, "manage_docs"):
            record_audit_event(db, user.email, user.role.value, "doc:update_acl", "denied")
            raise PermissionError("Only admins can update document permissions.")

        rec = db.get(DocumentRecord, doc_id)
        if not rec:
            raise FileNotFoundError("Document not found.")

        roles = allowed_roles_for_level(access_level)
        self.store.update_document_acl(
            doc_name=rec.doc_name,
            access_level=access_level.value,
            allowed_roles=roles,
            department=department,
            doc_type=doc_type,
        )

        rec.access_level = access_level.value
        rec.allowed_roles = ",".join(roles)
        if department:
            rec.department = department
        if doc_type:
            rec.doc_type = doc_type
        db.commit()
        db.refresh(rec)

        record_audit_event(
            db,
            user.email,
            user.role.value,
            "doc:update_acl",
            "success",
            f"{rec.doc_name} -> {access_level.value}",
        )
        return DocumentResponse(
            id=rec.id,
            doc_name=rec.doc_name,
            doc_type=rec.doc_type,
            department=rec.department,
            access_level=AccessLevel(rec.access_level),
            allowed_roles=roles,
            status=rec.status,
            page_count=rec.page_count,
            chunk_count=rec.chunk_count,
            uploaded_by=rec.uploaded_by,
            created_at=rec.created_at,
        )

    def delete_document(self, db: Session, user: UserContext, doc_id: int) -> str:
        if not has_permission(user.role, "manage_docs"):
            record_audit_event(db, user.email, user.role.value, "doc:delete", "denied")
            raise PermissionError("Only admins can delete documents.")

        rec = db.get(DocumentRecord, doc_id)
        if not rec:
            raise FileNotFoundError("Document not found.")

        doc_name = rec.doc_name
        self.store.delete_document(doc_name)

        stored_file = Path(rec.file_path)
        if stored_file.exists():
            stored_file.unlink(missing_ok=True)

        db.delete(rec)
        db.commit()
        record_audit_event(db, user.email, user.role.value, "doc:delete", "success", doc_name)
        return doc_name

    def index_stats(self) -> dict[str, object]:
        return self.store.collection_stats()


pipeline = RAGPipeline()