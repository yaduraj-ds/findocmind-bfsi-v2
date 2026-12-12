import hashlib
import json

import redis

from core.config import get_settings
from core.logging_config import get_logger

logger = get_logger(__name__)


class RoleScopedCache:
    def __init__(self, redis_url: str | None = None, ttl_seconds: int = 900) -> None:
        settings = get_settings()
        self._url = redis_url or settings.redis_url
        self._ttl = ttl_seconds
        self._client: redis.Redis | None = None

    def _get_client(self) -> redis.Redis | None:
        if self._client is None:
            try:
                client = redis.from_url(
                    self._url,
                    decode_responses=True,
                    socket_connect_timeout=1.0,
                    socket_timeout=1.0,
                )
                client.ping()
                self._client = client
            except Exception:
                return None
        return self._client

    @staticmethod
    def build_key(
        user_role: str,
        question: str,
        top_k: int,
        doc_type: str | None = None,
        department: str | None = None,
        doc_name: str | None = None,
    ) -> str:
        raw = json.dumps(
            {
                "role": user_role,
                "q": " ".join(question.lower().split()),
                "k": top_k,
                "doc_type": doc_type or "",
                "department": department or "",
                "doc_name": doc_name or "",
            },
            sort_keys=True,
        )
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        return f"findocmind:rag:{user_role}:{digest}"

    def get(self, key: str) -> dict[str, object] | None:
        client = self._get_client()
        if client is None:
            return None
        try:
            raw = client.get(key)
            return json.loads(raw) if raw else None
        except Exception as exc:
            logger.warning("Cache read skipped: %s", exc)
            return None

    def set(self, key: str, value: dict[str, object]) -> None:
        client = self._get_client()
        if client is None:
            return
        try:
            client.setex(key, self._ttl, json.dumps(value))
        except Exception as exc:
            logger.warning("Cache write skipped: %s", exc)

    def invalidate_all(self) -> None:
        client = self._get_client()
        if client is None:
            return
        try:
            keys = list(client.scan_iter(match="findocmind:rag:*"))
            if keys:
                client.delete(*keys)
        except Exception as exc:
            logger.warning("Cache invalidation skipped: %s", exc)