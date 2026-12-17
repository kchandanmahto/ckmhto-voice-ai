import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import main
from app.ai import ProviderRateLimitError


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.sqlite3"))
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-key")

    async def fake_generate_reply(messages, language):
        assert messages[-1]["role"] == "user"
        assert language in {"hinglish", "hi-IN", "en-IN", "en-US"}
        return "Here is a concise test response."

    monkeypatch.setattr(main, "generate_reply", fake_generate_reply)
    with TestClient(main.app) as test_client:
        yield test_client


def test_chat_creates_and_retrieves_local_conversation(client):
    response = client.post(
        "/api/chat",
        json={"message": "Kal ke meeting ke liye agenda bana do.", "language": "hinglish"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["title"] == "Kal ke meeting ke liye agenda bana do."
    assert result["user_message"]["role"] == "user"
    assert result["user_message"]["language"] == "hinglish"
    assert result["assistant_message"]["language"] == "hinglish"
    assert result["assistant_message"]["content"] == "Here is a concise test response."

    history = client.get(f"/api/conversations/{result['conversation_id']}")
    assert history.status_code == 200
    assert [message["role"] for message in history.json()["messages"]] == ["user", "assistant"]


def test_missing_groq_key_is_clear_and_does_not_store_message(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")

    response = client.post(
        "/api/chat",
        json={"message": "Hello", "language": "en-US"},
    )

    assert response.status_code == 503
    assert "GROQ_API_KEY" in response.json()["detail"]
    assert client.get("/api/conversations").json()["conversations"] == []


def test_provider_rate_limit_is_reported_without_persisting_exchange(client, monkeypatch):
    async def rate_limited_reply(messages, language):
        raise ProviderRateLimitError

    monkeypatch.setattr(main, "generate_reply", rate_limited_reply)
    response = client.post(
        "/api/chat",
        json={"message": "Hello", "language": "en-US"},
    )

    assert response.status_code == 429
    assert "limit" in response.json()["detail"].lower()
    assert client.get("/api/conversations").json()["conversations"] == []


def test_clear_history_removes_all_conversations(client):
    created = client.post(
        "/api/chat",
        json={"message": "Save this conversation", "language": "en-US"},
    )
    assert created.status_code == 200

    cleared = client.delete("/api/conversations")
    assert cleared.status_code == 200
    assert cleared.json()["deleted"] == 1
    assert client.get("/api/conversations").json()["conversations"] == []


def test_health_never_returns_configured_secret(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["groq_configured"] is True
    assert "unit-test-key" not in response.text


def test_unknown_conversation_returns_not_found(client):
    response = client.get("/api/conversations/00000000-0000-0000-0000-000000000001")
    assert response.status_code == 404


def test_blank_and_oversized_messages_are_rejected(client):
    blank = client.post("/api/chat", json={"message": "   "})
    oversized = client.post("/api/chat", json={"message": "x" * 5001})

    assert blank.status_code == 422
    assert oversized.status_code == 422


def test_database_adds_language_column_to_existing_message_table(tmp_path, monkeypatch):
    database_path = tmp_path / "existing.sqlite3"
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
    connection.close()

    monkeypatch.setenv("DATABASE_PATH", str(database_path))
    main.initialize_database()

    connection = sqlite3.connect(database_path)
    columns = {row[1] for row in connection.execute("PRAGMA table_info(messages)")}
    connection.close()
    assert "language" in columns
