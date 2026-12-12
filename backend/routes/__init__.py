from backend.routes.analytics import router as analytics_router
from backend.routes.auth import router as auth_router
from backend.routes.chat import router as chat_router
from backend.routes.documents import router as documents_router
from backend.routes.evaluation import router as evaluation_router
from backend.routes.governance import router as governance_router
from backend.routes.ingestion import router as ingestion_router

__all__ = [
    "analytics_router",
    "auth_router",
    "chat_router",
    "documents_router",
    "evaluation_router",
    "governance_router",
    "ingestion_router",
]