from abc import ABC, abstractmethod
from functools import lru_cache

from flashrank import Ranker, RerankRequest
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchAny,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    VectorParams,
)

from core.config import get_settings
from core.schemas import Chunk, SourceCitation

PAYLOAD_INDEX_FIELDS = ("allowed_roles", "access_level", "department", "doc_name", "doc_type")


class VectorStore(ABC):
    @abstractmethod
    def ensure_collection(self, dimension: int) -> None: ...

    @abstractmethod
    def upsert_chunks(self, chunks: list[Chunk], embeddings: list[list[float]]) -> int: ...

    @abstractmethod
    def search(
        self,
        query: str,
        query_vector: list[float],
        user_role: str,
        top_k: int = 5,
        doc_type: str | None = None,
        department: str | None = None,
        doc_name: str | None = None,
    ) -> list[SourceCitation]: ...

    @abstractmethod
    def update_document_acl(
        self,
        doc_name: str,
        access_level: str,
        allowed_roles: list[str],
        department: str | None = None,
        doc_type: str | None = None,
    ) -> None: ...

    @abstractmethod
    def delete_document(self, doc_name: str) -> None: ...

    @abstractmethod
    def collection_stats(self) -> dict[str, object]: ...


class QdrantVectorStore(VectorStore):
    def __init__(self, url: str, collection_name: str, enable_rerank: bool = True) -> None:
        self._client = QdrantClient(url=url)
        self._collection = collection_name
        self._reranker = Ranker(model_name="ms-marco-MiniLM-L-12-v2") if enable_rerank else None

    def ensure_collection(self, dimension: int) -> None:
        existing = {col.name for col in self._client.get_collections().collections}
        if self._collection not in existing:
            self._client.create_collection(
                collection_name=self._collection,
                vectors_config=VectorParams(size=dimension, distance=Distance.COSINE),
            )
            for field in PAYLOAD_INDEX_FIELDS:
                self._client.create_payload_index(
                    collection_name=self._collection,
                    field_name=field,
                    field_schema=PayloadSchemaType.KEYWORD,
                )

    def upsert_chunks(self, chunks: list[Chunk], embeddings: list[list[float]]) -> int:
        if not chunks:
            return 0
        self.ensure_collection(len(embeddings[0]))

        points = [
            PointStruct(
                id=chunk.chunk_id,
                vector=vector,
                payload={
                    "chunk_id": chunk.chunk_id,
                    "text": chunk.text,
                    "doc_name": chunk.doc_name,
                    "page_num": chunk.page_num,
                    "chunk_index": chunk.chunk_index,
                    "token_count": chunk.token_count,
                    "doc_type": chunk.doc_type,
                    "department": chunk.department,
                    "access_level": chunk.access_level.value,
                    "allowed_roles": chunk.allowed_roles,
                },
            )
            for chunk, vector in zip(chunks, embeddings, strict=True)
        ]

        batch_size = 100
        for idx in range(0, len(points), batch_size):
            self._client.upsert(
                collection_name=self._collection,
                points=points[idx : idx + batch_size],
            )
        return len(points)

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
        existing = {col.name for col in self._client.get_collections().collections}
        if self._collection not in existing:
            return []

        conditions: list[FieldCondition] = [
            FieldCondition(key="allowed_roles", match=MatchAny(any=[user_role]))
        ]
        if doc_type:
            conditions.append(FieldCondition(key="doc_type", match=MatchValue(value=doc_type)))
        if department:
            conditions.append(FieldCondition(key="department", match=MatchValue(value=department)))
        if doc_name:
            conditions.append(FieldCondition(key="doc_name", match=MatchValue(value=doc_name)))

        candidate_limit = max(top_k * 3, 12) if self._reranker else top_k
        response = self._client.query_points(
            collection_name=self._collection,
            query=query_vector,
            query_filter=Filter(must=conditions),
            limit=candidate_limit,
            with_payload=True,
        )

        candidates = [point for point in response.points if point.payload]
        if not candidates:
            return []

        if self._reranker and len(candidates) > 1:
            passages = [
                {
                    "id": str(point.id),
                    "text": str(point.payload["text"]),
                    "meta": point.payload,
                }
                for point in candidates
            ]
            reranked = self._reranker.rerank(RerankRequest(query=query, passages=passages))
            return [
                self._to_citation(item["meta"], float(item["score"]))
                for item in reranked[:top_k]
            ]

        return [
            self._to_citation(point.payload, float(point.score))
            for point in candidates[:top_k]
        ]

    def update_document_acl(
        self,
        doc_name: str,
        access_level: str,
        allowed_roles: list[str],
        department: str | None = None,
        doc_type: str | None = None,
    ) -> None:
        payload: dict[str, object] = {
            "access_level": access_level,
            "allowed_roles": allowed_roles,
        }
        if department:
            payload["department"] = department
        if doc_type:
            payload["doc_type"] = doc_type

        self._client.set_payload(
            collection_name=self._collection,
            payload=payload,
            points=Filter(
                must=[FieldCondition(key="doc_name", match=MatchValue(value=doc_name))]
            ),
        )

    def delete_document(self, doc_name: str) -> None:
        existing = {col.name for col in self._client.get_collections().collections}
        if self._collection not in existing:
            return
        self._client.delete(
            collection_name=self._collection,
            points_selector=Filter(
                must=[FieldCondition(key="doc_name", match=MatchValue(value=doc_name))]
            ),
        )

    def collection_stats(self) -> dict[str, object]:
        existing = {col.name for col in self._client.get_collections().collections}
        if self._collection not in existing:
            return {"collection": self._collection, "points_count": 0, "status": "empty"}
        info = self._client.get_collection(self._collection)
        return {
            "collection": self._collection,
            "points_count": info.points_count or 0,
            "status": str(info.status),
        }

    @staticmethod
    def _to_citation(payload: dict[str, object], score: float) -> SourceCitation:
        return SourceCitation(
            chunk_id=str(payload.get("chunk_id", "")),
            doc_name=str(payload.get("doc_name", "")),
            page_num=int(payload.get("page_num", 1)),
            score=round(score, 4),
            access_level=str(payload.get("access_level", "internal")),
            department=str(payload.get("department", "compliance")),
            doc_type=str(payload.get("doc_type", "Policy")),
            excerpt=str(payload.get("text", "")),
        )


@lru_cache
def get_vector_store() -> VectorStore:
    settings = get_settings()
    provider = settings.vector_store_provider.lower().strip()
    if provider == "qdrant":
        return QdrantVectorStore(
            url=settings.qdrant_url,
            collection_name=settings.qdrant_collection,
        )
    raise ValueError(f"Unsupported vector store provider: '{settings.vector_store_provider}'.")