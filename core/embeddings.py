from abc import ABC, abstractmethod
from functools import lru_cache

from sentence_transformers import SentenceTransformer

from core.config import get_settings


class EmbeddingProvider(ABC):
    @property
    @abstractmethod
    def dimension(self) -> int: ...

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]


class HuggingFaceEmbeddingProvider(EmbeddingProvider):
    def __init__(self, model_name: str) -> None:
        self._model = SentenceTransformer(model_name)
        dim = self._model.get_sentence_embedding_dimension()
        if dim is None:
            raise RuntimeError(f"Unable to determine embedding dimension for '{model_name}'.")
        self._dimension = int(dim)

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [vector.tolist() for vector in vectors]


@lru_cache
def get_embedding_provider() -> EmbeddingProvider:
    settings = get_settings()
    provider = settings.embedding_provider.lower().strip()
    if provider == "huggingface":
        return HuggingFaceEmbeddingProvider(settings.embedding_model)
    raise ValueError(f"Unsupported embedding provider: '{settings.embedding_provider}'.")