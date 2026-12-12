from core.auth import allowed_roles_for_level
from core.embeddings import EmbeddingProvider
from core.ingestion import chunk_pages
from core.pipeline import RAGPipeline
from core.schemas import AccessLevel, ChatRequest, Chunk, DocumentACL, Role, SourceCitation, UserContext
from core.vector_store import VectorStore


class FakeEmbedder(EmbeddingProvider):
    @property
    def dimension(self) -> int:
        return 4

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]


class InMemoryVectorStore(VectorStore):
    def __init__(self) -> None:
        self._chunks: list[Chunk] = []

    def ensure_collection(self, dimension: int) -> None:
        return None

    def upsert_chunks(self, chunks: list[Chunk], embeddings: list[list[float]]) -> int:
        self._chunks.extend(chunks)
        return len(chunks)

    def search(
        self,
        query: str,
        query_vector: list[float],
        user_role: str,
        top_k: int = 5,
        doc_type: str | None = None,
        department: str | None = None,
        doc_name: str | None = None,
    ) -> list[SourceCitation]:
        matched = [
            chunk
            for chunk in self._chunks
            if user_role in chunk.allowed_roles
            and (doc_type is None or chunk.doc_type == doc_type)
            and (department is None or chunk.department == department)
            and (doc_name is None or chunk.doc_name == doc_name)
        ]
        return [
            SourceCitation(
                chunk_id=chunk.chunk_id,
                doc_name=chunk.doc_name,
                page_num=chunk.page_num,
                score=0.95,
                access_level=chunk.access_level.value,
                department=chunk.department,
                doc_type=chunk.doc_type,
                excerpt=chunk.text,
            )
            for chunk in matched[:top_k]
        ]

    def update_document_acl(
        self,
        doc_name: str,
        access_level: str,
        allowed_roles: list[str],
        department: str | None = None,
        doc_type: str | None = None,
    ) -> None:
        for chunk in self._chunks:
            if chunk.doc_name == doc_name:
                chunk.access_level = AccessLevel(access_level)
                chunk.allowed_roles = allowed_roles

    def delete_document(self, doc_name: str) -> None:
        self._chunks = [chunk for chunk in self._chunks if chunk.doc_name != doc_name]

    def collection_stats(self) -> dict[str, object]:
        return {"collection": "in_memory", "points_count": len(self._chunks), "status": "ok"}


def test_chunk_pages_preserves_page_and_acl_metadata() -> None:
    acl = DocumentACL(
        doc_type="Circular",
        department="compliance",
        access_level=AccessLevel.PUBLIC,
        allowed_roles=allowed_roles_for_level(AccessLevel.PUBLIC),
    )
    pages = [(1, "Multi Cap Fund requires 75% equity."), (2, "Large Cap Fund requires 80%.")]
    chunks = chunk_pages(pages, doc_name="sebi.pdf", acl=acl, chunk_size=50, chunk_overlap=10)

    assert len(chunks) == 2
    assert chunks[0].page_num == 1
    assert chunks[1].page_num == 2
    assert "customer_support" in chunks[0].allowed_roles


def test_rbac_zero_leak_between_restricted_and_support() -> None:
    store = InMemoryVectorStore()
    rag = RAGPipeline(embedding_provider=FakeEmbedder(), vector_store=store)

    restricted_acl = DocumentACL(
        doc_type="Master Direction",
        department="compliance",
        access_level=AccessLevel.RESTRICTED,
        allowed_roles=allowed_roles_for_level(AccessLevel.RESTRICTED),
    )
    restricted_chunks = chunk_pages(
        [(1, "Suspicious Transaction Report must be filed with FIU-IND.")],
        doc_name="rbi_kyc.pdf",
        acl=restricted_acl,
    )
    store.upsert_chunks(restricted_chunks, [[1.0, 0.0, 0.0, 0.0]])

    support_user = UserContext(
        user_id=1, email="support@apexbfsi.local", full_name="Support", role=Role.CUSTOMER_SUPPORT
    )
    auditor_user = UserContext(
        user_id=3, email="auditor@apexbfsi.local", full_name="Auditor", role=Role.COMPLIANCE_AUDITOR
    )

    request = ChatRequest(question="Where must STRs be filed?")
    assert rag.retrieve_sources(support_user, request) == []

    auditor_sources = rag.retrieve_sources(auditor_user, request)
    assert len(auditor_sources) == 1
    assert auditor_sources[0].doc_name == "rbi_kyc.pdf"