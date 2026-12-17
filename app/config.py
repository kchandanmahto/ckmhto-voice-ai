import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "ckmhto.sqlite3"


def get_groq_api_key() -> str | None:
    value = os.getenv("GROQ_API_KEY", "").strip()
    return value or None


def get_groq_model() -> str:
    return os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL).strip() or DEFAULT_GROQ_MODEL


def get_database_path() -> Path:
    configured_path = os.getenv("DATABASE_PATH", "").strip()
    if not configured_path:
        return DEFAULT_DATABASE_PATH
    return Path(configured_path).expanduser()
