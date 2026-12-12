from backend.routes.auth import router as auth_router
from backend.routes.chat import router as chat_router
from backend.routes.documents import router as documents_router

__all__ = ["auth_router", "chat_router", "documents_router"]