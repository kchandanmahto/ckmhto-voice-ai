import sqlite3
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient

from app import main
from app.ai import ProviderError, ProviderRateLimitError
from app.config import JWT_AUDIENCE, JWT_ISSUER, PROJECT_ROOT, get_jwt_secret
from app.database import (
    DatabaseSchemaError,
    User,
    database_is_available,
    get_engine,
    initialize_database,
)
from app.security import rate_limiter

TEST_JWT_SECRET = "test-only-signing-secret-with-at-least-32-bytes"


@pytest.fixture
def client(tmp_path, monkeypatch):
    database_path = tmp_path / "test.sqlite3"
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_PATH", str(database_path))
    monkeypatch.setenv("JWT_SECRET_KEY", TEST_JWT_SECRET)
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-key")
    monkeypatch.setenv("CORS_ORIGINS", "")
    rate_limiter.reset()
    initialize_database()

    async def fake_generate_reply(messages, language):
        assert messages[-1]["role"] == "user"
        assert language in {"hinglish", "hi-IN", "en-IN", "en-US"}
        return "Here is a concise test response."

    monkeypatch.setattr(main, "generate_reply", fake_generate_reply)
    with TestClient(main.create_app()) as test_client:
        yield test_client
    get_engine().dispose()


def register(client: TestClient, email: str = "user@example.com") -> dict:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "a-secure-test-password-2026"},
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(auth_response: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {auth_response['access_token']}"}


def test_registration_hashes_password_and_returns_expiring_bearer_token(client):
    response = client.post(
        "/api/auth/register",
        json={"email": "Person@Example.com", "password": "a-secure-test-password-2026"},
    )

    assert response.status_code == 201
    result = response.json()
    assert result["token_type"] == "bearer"
    assert result["expires_in"] == 30 * 60
    assert result["user"]["email"] == "person@example.com"
    assert len(result["access_token"].split(".")) == 3

    from sqlalchemy import select

    with get_engine().connect() as connection:
        row = connection.execute(select(User.email, User.password_hash)).one()
    assert row.email == "person@example.com"
    assert row.password_hash != "a-secure-test-password-2026"
    assert row.password_hash.startswith("$argon2")


def test_duplicate_registration_is_rejected(client):
    register(client)
    response = client.post(
        "/api/auth/register",
        json={"email": "USER@example.com", "password": "a-secure-test-password-2026"},
    )
    assert response.status_code == 409
    assert "already exists" in response.json()["detail"]


def test_login_accepts_valid_credentials_and_rejects_invalid_credentials(client):
    register(client)
    accepted = client.post(
        "/api/auth/login",
        json={"email": "USER@example.com", "password": "a-secure-test-password-2026"},
    )
    rejected = client.post(
        "/api/auth/login",
        json={"email": "user@example.com", "password": "incorrect-password"},
    )

    assert accepted.status_code == 200
    assert rejected.status_code == 401
    assert rejected.json()["detail"] == "Invalid email or password."
    assert "incorrect-password" not in rejected.text


def test_protected_routes_require_a_valid_unexpired_jwt(client):
    unauthenticated = client.get("/api/conversations")
    invalid = client.get(
        "/api/conversations",
        headers={"Authorization": "Bearer not-a-token"},
    )
    expired_token = jwt.encode(
        {
            "sub": str(uuid4()),
            "iss": JWT_ISSUER,
            "aud": JWT_AUDIENCE,
            "iat": datetime.now(timezone.utc) - timedelta(hours=2),
            "exp": datetime.now(timezone.utc) - timedelta(hours=1),
        },
        TEST_JWT_SECRET,
        algorithm="HS256",
    )
    expired = client.get(
        "/api/conversations",
        headers={"Authorization": f"Bearer {expired_token}"},
    )

    assert unauthenticated.status_code == 401
    assert invalid.status_code == 401
    assert expired.status_code == 401


def test_user_can_fetch_profile(client):
    account = register(client, "profile@example.com")
    response = client.get("/api/auth/me", headers=auth_headers(account))
    assert response.status_code == 200
    assert response.json() == account["user"]


def test_conversation_history_is_isolated_and_foreign_ids_are_not_found(client):
    first_user = register(client, "first@example.com")
    second_user = register(client, "second@example.com")
    first_headers = auth_headers(first_user)
    second_headers = auth_headers(second_user)
    created = client.post(
        "/api/chat",
        headers=first_headers,
        json={"message": "A private first-user message", "language": "en-US"},
    )
    conversation_id = created.json()["conversation_id"]

    first_history = client.get("/api/conversations", headers=first_headers)
    second_history = client.get("/api/conversations", headers=second_headers)
    foreign_detail = client.get(
        f"/api/conversations/{conversation_id}",
        headers=second_headers,
    )
    foreign_chat = client.post(
        "/api/chat",
        headers=second_headers,
        json={
            "message": "Try to continue another user's conversation",
            "language": "en-US",
            "conversation_id": conversation_id,
        },
    )

    assert created.status_code == 200
    assert [row["id"] for row in first_history.json()["conversations"]] == [conversation_id]
    assert second_history.json()["conversations"] == []
    assert foreign_detail.status_code == 404
    assert foreign_chat.status_code == 404


def test_clear_history_only_deletes_the_authenticated_users_rows(client):
    first_user = register(client, "owner@example.com")
    second_user = register(client, "other@example.com")
    first_headers = auth_headers(first_user)
    second_headers = auth_headers(second_user)
    first_chat = client.post(
        "/api/chat",
        headers=first_headers,
        json={"message": "Keep this", "language": "en-US"},
    )
    client.post(
        "/api/chat",
        headers=second_headers,
        json={"message": "Clear only this", "language": "en-US"},
    )

    cleared = client.delete("/api/conversations", headers=second_headers)
    remaining = client.get("/api/conversations", headers=first_headers)

    assert cleared.status_code == 200
    assert cleared.json()["deleted"] == 1
    assert [row["id"] for row in remaining.json()["conversations"]] == [
        first_chat.json()["conversation_id"]
    ]


def test_chat_validation_does_not_echo_passwords_or_invalid_input(client):
    register(client)
    invalid_account = client.post(
        "/api/auth/register",
        json={"email": "not-an-email", "password": "short-secret-value"},
    )
    invalid_chat = client.post(
        "/api/chat",
        headers=auth_headers(register(client, "validation@example.com")),
        json={"message": "hi", "language": "unknown"},
    )

    assert invalid_account.status_code == 422
    assert "short-secret-value" not in invalid_account.text
    assert "not-an-email" not in invalid_account.text
    assert invalid_chat.status_code == 422


def test_chat_rejects_blank_oversized_and_invalid_language_messages(client):
    auth = auth_headers(register(client, "chat-validation@example.com"))
    blank = client.post(
        "/api/chat",
        headers=auth,
        json={"message": "   ", "language": "en-US"},
    )
    oversized = client.post(
        "/api/chat",
        headers=auth,
        json={"message": "x" * 5001, "language": "en-US"},
    )
    invalid_language = client.post(
        "/api/chat",
        headers=auth,
        json={"message": "Hello", "language": "fr-FR"},
    )

    assert blank.status_code == 422
    assert oversized.status_code == 422
    assert invalid_language.status_code == 422
    assert "x" * 5001 not in oversized.text


def test_jwt_secret_requires_minimum_length(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "short")
    with pytest.raises(RuntimeError, match="at least 32 bytes"):
        get_jwt_secret()


def test_registration_rate_limit_returns_429_and_retry_after(client, monkeypatch):
    monkeypatch.setattr(main, "hash_password", lambda _password: "test-hash")
    rate_limiter.reset()
    payload = {"email": "limited@example.com", "password": "a-secure-test-password-2026"}
    responses = [client.post("/api/auth/register", json=payload) for _ in range(6)]

    assert [response.status_code for response in responses] == [
        201,
        409,
        409,
        409,
        409,
        429,
    ]
    assert responses[-1].headers["Retry-After"].isdigit()


def test_provider_failures_are_mapped_to_safe_status_and_message(client, monkeypatch):
    auth = register(client, "provider@example.com")

    async def unavailable_reply(_messages, _language):
        raise ProviderError("The provider is unavailable.", status_code=502)

    monkeypatch.setattr(main, "generate_reply", unavailable_reply)
    response = client.post(
        "/api/chat",
        headers=auth_headers(auth),
        json={"message": "Hello", "language": "en-US"},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "The provider is unavailable."
    assert "unit-test-key" not in response.text


def test_provider_rate_limit_and_missing_key_do_not_persist_exchange(client, monkeypatch):
    auth = register(client, "limits@example.com")

    async def rate_limited_reply(_messages, _language):
        raise ProviderRateLimitError

    monkeypatch.setattr(main, "generate_reply", rate_limited_reply)
    rate_limited = client.post(
        "/api/chat",
        headers=auth_headers(auth),
        json={"message": "Hello", "language": "en-US"},
    )
    monkeypatch.setenv("GROQ_API_KEY", "")
    not_configured = client.post(
        "/api/chat",
        headers=auth_headers(auth),
        json={"message": "Hello", "language": "en-US"},
    )

    assert rate_limited.status_code == 429
    assert not_configured.status_code == 503
    assert client.get("/api/conversations", headers=auth_headers(auth)).json()["conversations"] == []


def test_chat_creates_and_retrieves_owned_conversation(client):
    auth = register(client, "history@example.com")
    response = client.post(
        "/api/chat",
        headers=auth_headers(auth),
        json={"message": "Kal ke meeting ke liye agenda bana do.", "language": "hinglish"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["title"] == "Kal ke meeting ke liye agenda bana do."
    assert result["user_message"]["role"] == "user"
    assert result["user_message"]["language"] == "hinglish"
    assert result["assistant_message"]["language"] == "hinglish"
    assert result["assistant_message"]["content"] == "Here is a concise test response."

    history = client.get(
        f"/api/conversations/{result['conversation_id']}",
        headers=auth_headers(auth),
    )
    assert history.status_code == 200
    assert [message["role"] for message in history.json()["messages"]] == ["user", "assistant"]


def test_health_is_public_and_never_returns_configured_secret(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["database"] == "ok"
    assert response.json()["groq_configured"] is True
    assert "unit-test-key" not in response.text


def test_cors_allows_only_configured_origins(client, monkeypatch):
    allowed_origin = "https://voice.example.test"
    monkeypatch.setenv("CORS_ORIGINS", allowed_origin)
    with TestClient(main.create_app()) as cors_client:
        allowed = cors_client.options(
            "/api/health",
            headers={
                "Origin": allowed_origin,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        denied = cors_client.options(
            "/api/health",
            headers={
                "Origin": "https://attacker.example.test",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert allowed.status_code == 200
    assert allowed.headers["Access-Control-Allow-Origin"] == allowed_origin
    assert denied.status_code == 400
    assert "Access-Control-Allow-Origin" not in denied.headers


def test_cors_wildcard_is_rejected(client, monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "*")
    with pytest.raises(RuntimeError, match="explicit trusted origins"):
        main.create_app()


def test_database_health_requires_migrations(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "unmigrated.sqlite3"))
    with pytest.raises(DatabaseSchemaError):
        database_is_available()
    get_engine().dispose()


def test_postgresql_database_url_is_normalized_for_psycopg(monkeypatch):
    from app.config import get_database_url

    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://test-user:test-password@db.example.test/voice",
    )
    database_url = get_database_url()

    assert database_url.startswith("postgresql+psycopg://")
    assert "@db.example.test/voice" in database_url


def test_fresh_database_can_be_created_by_alembic(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "fresh.sqlite3"))
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import inspect

    command.upgrade(Config(str(PROJECT_ROOT / "alembic.ini")), "head")
    tables = set(inspect(get_engine()).get_table_names())
    get_engine().dispose()

    assert {"users", "conversations", "messages", "conversation_owners", "alembic_version"} <= tables


def test_database_adds_ownership_and_language_without_changing_legacy_rows(tmp_path, monkeypatch):
    database_path = tmp_path / "legacy.sqlite3"
    conversation_id = str(uuid4())
    connection = sqlite3.connect(database_path)
    connection.executescript(
        """
        CREATE TABLE conversations (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT NOT NULL REFERENCES conversations(id),
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    connection.execute(
        "INSERT INTO conversations VALUES (?, ?, ?, ?)",
        (conversation_id, "legacy title", "2026-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00"),
    )
    connection.execute(
        "INSERT INTO messages (conversation_id, role, content, created_at) VALUES (?, ?, ?, ?)",
        (conversation_id, "user", "preserve this history", "2026-01-01T00:00:00+00:00"),
    )
    connection.commit()
    connection.close()

    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_PATH", str(database_path))
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(str(PROJECT_ROOT / "alembic.ini")), "head")

    connection = sqlite3.connect(database_path)
    conversation = connection.execute(
        "SELECT id, title FROM conversations WHERE id = ?",
        (conversation_id,),
    ).fetchone()
    owners = connection.execute(
        "SELECT user_id FROM conversation_owners WHERE conversation_id = ?",
        (conversation_id,),
    ).fetchall()
    message = connection.execute(
        "SELECT content, language FROM messages WHERE conversation_id = ?",
        (conversation_id,),
    ).fetchone()
    connection.close()

    assert conversation == (conversation_id, "legacy title")
    assert message == ("preserve this history", None)
    assert owners == []
