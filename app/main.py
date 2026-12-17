import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

import jwt
from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    status,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.cors import CORSMiddleware

from app.ai import ProviderError, ProviderNotConfiguredError, generate_reply
from app.config import (
    get_cors_origins,
    get_groq_api_key,
    get_groq_model,
    get_jwt_secret,
)
from app.database import (
    DatabaseSchemaError,
    User,
    clear_conversations,
    create_user,
    database_is_available,
    get_conversation,
    get_conversation_title,
    get_recent_messages,
    get_user_by_email,
    get_user_by_id,
    list_conversations,
    save_exchange,
)
from app.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    rate_limit,
    verify_password,
)

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"
router = APIRouter()
bearer_scheme = HTTPBearer(auto_error=False)


class APIRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegistrationRequest(APIRequest):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(APIRequest):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ChatRequest(APIRequest):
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


def _user_payload(user: User) -> dict[str, str]:
    return {"id": user.id, "email": user.email}


def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user_id = decode_access_token(credentials.credentials)
    except (jwt.InvalidTokenError, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The access token is invalid or expired. Sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    user = get_user_by_id(user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The access token is invalid or expired. Sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user

AuthenticatedUser = Annotated[User, Depends(get_current_user)]


@router.get("/", include_in_schema=False)
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@router.post(
    "/api/auth/register",
    status_code=status.HTTP_201_CREATED,
    tags=["Authentication"],
    dependencies=[Depends(rate_limit("register", 5, 60))],
)
def register(request: RegistrationRequest) -> dict:
    email = str(request.email).strip().casefold()
    try:
        user = create_user(
            user_id=str(uuid4()),
            email=email,
            password_hash=hash_password(request.password),
        )
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from None

    token, expires_in = create_access_token(user.id)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": _user_payload(user),
    }


@router.post(
    "/api/auth/login",
    tags=["Authentication"],
    dependencies=[Depends(rate_limit("login", 10, 60))],
)
def login(request: LoginRequest) -> dict:
    email = str(request.email).strip().casefold()
    user = get_user_by_email(email)
    valid_password = verify_password(
        request.password,
        user.password_hash if user is not None else None,
    )
    if not valid_password or user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token, expires_in = create_access_token(user.id)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": _user_payload(user),
    }


@router.get("/api/auth/me", tags=["Authentication"])
def current_account(user: AuthenticatedUser) -> dict[str, str]:
    return _user_payload(user)


@router.get("/api/health", tags=["System"])
def health() -> dict[str, str | bool]:
    try:
        database_is_available()
    except (OSError, sqlite3.Error, SQLAlchemyError, DatabaseSchemaError) as error:
        logger.error("Database health check failed (%s)", type(error).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The conversation database is unavailable.",
        ) from None
    return {
        "status": "ok",
        "database": "ok",
        "groq_configured": get_groq_api_key() is not None,
        "model": get_groq_model(),
    }


@router.get(
    "/api/conversations",
    tags=["Conversations"],
    dependencies=[Depends(rate_limit("history", 60, 60))],
)
def conversations(
    user: AuthenticatedUser,
    limit: int = Query(default=50, ge=1, le=100),
) -> dict[str, list[dict]]:
    return {"conversations": list_conversations(user.id, limit)}


@router.get(
    "/api/conversations/{conversation_id}",
    tags=["Conversations"],
    dependencies=[Depends(rate_limit("history", 60, 60))],
)
def conversation_detail(
    conversation_id: UUID,
    user: AuthenticatedUser,
) -> dict:
    conversation = get_conversation(str(conversation_id), user.id)
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return conversation


@router.delete(
    "/api/conversations",
    tags=["Conversations"],
    dependencies=[Depends(rate_limit("clear-history", 5, 60))],
)
def delete_conversations(user: AuthenticatedUser) -> dict[str, int | str]:
    deleted = clear_conversations(user.id)
    return {"status": "cleared", "deleted": deleted}


@router.post(
    "/api/chat",
    tags=["Chat"],
    dependencies=[Depends(rate_limit("chat", 30, 60))],
)
async def chat(request: ChatRequest, user: AuthenticatedUser) -> dict:
    if get_groq_api_key() is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=ProviderNotConfiguredError.detail,
        )

    provided_id = request.conversation_id is not None
    conversation_id = str(request.conversation_id or uuid4())
    existing_title = None
    history: list[dict[str, str]] = []
    if provided_id:
        existing_title = await run_in_threadpool(
            get_conversation_title,
            conversation_id,
            user.id,
        )
        if existing_title is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
        history = await run_in_threadpool(get_recent_messages, conversation_id, user.id)

    model_messages = [*history, {"role": "user", "content": request.message}]
    try:
        answer = await generate_reply(model_messages, request.language)
    except ProviderError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail) from error

    title = existing_title or " ".join(request.message.split())
    if len(title) > 64:
        title = f"{title[:61].rstrip()}..."
    try:
        user_message, assistant_message = await run_in_threadpool(
            save_exchange,
            conversation_id,
            user.id,
            title,
            request.message,
            answer,
            request.language,
            existing_title is None,
        )
    except LookupError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from None

    return {
        "conversation_id": conversation_id,
        "title": title,
        "user_message": user_message,
        "assistant_message": assistant_message,
    }


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        get_jwt_secret()
        try:
            database_is_available()
        except (SQLAlchemyError, DatabaseSchemaError) as error:
            logger.error("Database startup check failed (%s)", type(error).__name__)
            raise RuntimeError("The database is unavailable; verify the URL and apply migrations.") from None
        yield

    application = FastAPI(
        title="CKMHTO.AI API",
        description="Authenticated REST API for multilingual voice-assistant conversations.",
        version="2.0.0",
        lifespan=lifespan,
    )
    origins = get_cors_origins()
    if "*" in origins:
        raise RuntimeError("CORS_ORIGINS must contain explicit trusted origins, not '*'.")
    if origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
        )

    @application.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=()"
        return response

    @application.exception_handler(RequestValidationError)
    async def sanitized_validation_error(
        _request: Request,
        error: RequestValidationError,
    ) -> JSONResponse:
        safe_errors = [
            {
                "type": item.get("type", "value_error"),
                "loc": item.get("loc", ()),
                "msg": item.get("msg", "Invalid request."),
            }
            for item in error.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": safe_errors})

    @application.exception_handler(SQLAlchemyError)
    async def database_error(_request: Request, error: SQLAlchemyError) -> JSONResponse:
        logger.error("Database request failed (%s)", type(error).__name__)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "The database operation could not be completed."},
        )

    @application.exception_handler(Exception)
    async def unexpected_error(_request: Request, error: Exception) -> JSONResponse:
        logger.error("Unhandled API error (%s)", type(error).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An unexpected server error occurred."},
        )

    application.include_router(router)
    application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return application


app = create_app()
