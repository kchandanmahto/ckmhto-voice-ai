import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from sqlalchemy.engine import URL

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "ckmhto.sqlite3"
JWT_ISSUER = "ckmhto.ai"
JWT_AUDIENCE = "ckmhto.ai-api"
ACCESS_TOKEN_MINUTES = 30


def get_groq_api_key() -> str | None:
    value = os.getenv("GROQ_API_KEY", "").strip()
    return value or None


def get_groq_model() -> str:
    return os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL).strip() or DEFAULT_GROQ_MODEL


def get_database_path() -> Path:
    configured_path = os.getenv("DATABASE_PATH", "").strip()
    if not configured_path:
        return DEFAULT_DATABASE_PATH
    path = Path(configured_path).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


def get_database_url() -> str:
    configured_url = os.getenv("DATABASE_URL", "").strip()
    if configured_url:
        if configured_url.startswith("postgres://"):
            return configured_url.replace("postgres://", "postgresql+psycopg://", 1)
        if configured_url.startswith("postgresql://"):
            return configured_url.replace("postgresql://", "postgresql+psycopg://", 1)
        return configured_url

    return URL.create(
        "sqlite",
        database=str(get_database_path().resolve()),
    ).render_as_string(hide_password=False)


def get_jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if len(secret.encode("utf-8")) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 bytes.")
    return secret


def get_cors_origins() -> list[str]:
    origins = []
    for raw_origin in os.getenv("CORS_ORIGINS", "").split(","):
        origin = raw_origin.strip().rstrip("/")
        if not origin:
            continue
        if origin == "*":
            if origin not in origins:
                origins.append(origin)
            continue
        parsed = urlsplit(origin)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.path
            or parsed.query
            or parsed.fragment
        ):
            raise RuntimeError("CORS_ORIGINS must contain exact http(s) origins only.")
        if origin not in origins:
            origins.append(origin)
    return origins
