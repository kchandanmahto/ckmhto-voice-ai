import logging
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from app.ai import ProviderError, ProviderNotConfiguredError, generate_reply
from app.config import get_groq_api_key, get_groq_model
from app.database import (
    clear_conversations,
    database_is_available,
    get_conversation,
    get_recent_messages,
    initialize_database,
    list_conversations,
    save_exchange,
)

logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="CKMHTO.AI API",
    description="REST API for multilingual voice-assistant conversations and local history.",
    version="1.0.0",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)
    conversation_id: UUID | None = None
    language: Literal["hinglish", "hi-IN", "en-IN", "en-US"] = "hinglish"

    @field_validator("message")
    @classmethod
    def message_must_contain_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Message cannot be blank.")
        return normalized


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=()"
    return response


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health", tags=["System"])
async def health() -> dict[str, str | bool]:
    try:
        database_is_available()
    except (OSError, sqlite3.Error) as error:
        logger.error("SQLite health check failed (%s)", type(error).__name__)
        raise HTTPException(status_code=503, detail="The local conversation database is unavailable.") from error
    return {
        "status": "ok",
        "database": "ok",
        "groq_configured": get_groq_api_key() is not None,
        "model": get_groq_model(),
    }


@app.get("/api/conversations", tags=["Conversations"])
async def conversations(
    limit: int = Query(default=50, ge=1, le=100),
) -> dict[str, list[dict[str, str]]]:
    return {"conversations": list_conversations(limit)}


@app.get("/api/conversations/{conversation_id}", tags=["Conversations"])
async def conversation_detail(conversation_id: UUID) -> dict:
    conversation = get_conversation(str(conversation_id))
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation


@app.delete("/api/conversations", tags=["Conversations"])
async def delete_conversations() -> dict[str, int | str]:
    deleted = clear_conversations()
    return {"status": "cleared", "deleted": deleted}


@app.post("/api/chat", tags=["Chat"])
async def chat(request: ChatRequest) -> dict:
    if get_groq_api_key() is None:
        raise HTTPException(
            status_code=503,
            detail=ProviderNotConfiguredError.detail,
        )

    provided_id = request.conversation_id is not None
    conversation_id = str(request.conversation_id or uuid4())
    existing = get_conversation(conversation_id) if provided_id else None
    if provided_id and existing is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    history = get_recent_messages(conversation_id) if existing else []
    model_messages = [*history, {"role": "user", "content": request.message}]
    try:
        answer = await generate_reply(model_messages, request.language)
    except ProviderError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail) from error

    title = existing["title"] if existing else " ".join(request.message.split())
    if len(title) > 64:
        title = f"{title[:61].rstrip()}..."
    user_message, assistant_message = save_exchange(
        conversation_id=conversation_id,
        title=title,
        user_message=request.message,
        assistant_message=answer,
        language=request.language,
        create_conversation=existing is None,
    )
    saved_conversation = get_conversation(conversation_id)
    return {
        "conversation_id": conversation_id,
        "title": saved_conversation["title"] if saved_conversation else title,
        "user_message": user_message,
        "assistant_message": assistant_message,
    }
