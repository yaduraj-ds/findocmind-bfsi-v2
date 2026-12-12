from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.routes import (
    analytics_router,
    auth_router,
    chat_router,
    documents_router,
    evaluation_router,
    governance_router,
    ingestion_router,
)
from core.auth import seed_default_users
from core.config import get_settings
from core.database import SessionLocal, init_db
from core.logging_config import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    init_db()
    with SessionLocal() as db:
        seed_default_users(db)
    logger.info("FinDocMind BFSI startup complete.")
    yield


def create_app() -> FastAPI:
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version="2.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(auth_router)
    application.include_router(documents_router)
    application.include_router(chat_router)
    application.include_router(ingestion_router)
    application.include_router(evaluation_router)
    application.include_router(governance_router)
    application.include_router(analytics_router)

    @application.get("/api/v1/health", tags=["Health"])
    def health_check() -> dict[str, str]:
        return {
            "status": "ok",
            "app": settings.app_name,
            "environment": settings.app_env,
            "llm_provider": settings.llm_provider,
            "vector_store": settings.vector_store_provider,
        }

    frontend_dir = Path("frontend")
    if frontend_dir.exists():
        application.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

    return application


app = create_app()