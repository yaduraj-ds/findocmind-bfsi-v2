import json
from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.dependencies import get_current_user
from core.database import get_db
from core.pipeline import pipeline
from core.schemas import ChatRequest, ChatResponse, UserContext

router = APIRouter(prefix="/api/v1/chat", tags=["Chat & RAG"])


@router.post("/query", response_model=ChatResponse)
def query_rag(
    payload: ChatRequest,
    current_user: Annotated[UserContext, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChatResponse:
    try:
        return pipeline.query_document(db=db, user=current_user, request=payload)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/stream")
def stream_rag(
    payload: ChatRequest,
    current_user: Annotated[UserContext, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> StreamingResponse:
    sources, token_stream = pipeline.stream_query_document(
        db=db, user=current_user, request=payload
    )

    def _event_generator() -> Iterator[str]:
        sources_payload = [src.model_dump() for src in sources]
        yield f"event: sources\ndata: {json.dumps(sources_payload)}\n\n"
        try:
            for token in token_stream:
                yield f"event: token\ndata: {json.dumps({'token': token})}\n\n"
            yield "event: done\ndata: {}\n\n"
        except Exception as exc:
            yield f"event: error\ndata: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(_event_generator(), media_type="text/event-stream")