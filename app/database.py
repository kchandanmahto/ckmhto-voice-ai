import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from typing import Any

from app.config import get_database_path

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    language TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation
    ON messages(conversation_id, id);

CREATE INDEX IF NOT EXISTS idx_conversations_updated
    ON conversations(updated_at DESC);
"""


def _connect() -> sqlite3.Connection:
    path = get_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def initialize_database() -> None:
    with closing(_connect()) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.executescript(SCHEMA)
        columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(messages)")
        }
        if "language" not in columns:
            connection.execute("ALTER TABLE messages ADD COLUMN language TEXT")
            connection.commit()


def database_is_available() -> bool:
    with closing(_connect()) as connection:
        connection.execute("SELECT 1").fetchone()
    return True


def list_conversations(limit: int = 50) -> list[dict[str, Any]]:
    with closing(_connect()) as connection:
        rows = connection.execute(
            """
            SELECT id, title, created_at, updated_at
            FROM conversations
            ORDER BY updated_at DESC, id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_conversation(conversation_id: str) -> dict[str, Any] | None:
    with closing(_connect()) as connection:
        row = connection.execute(
            """
            SELECT id, title, created_at, updated_at
            FROM conversations
            WHERE id = ?
            """,
            (conversation_id,),
        ).fetchone()
        if row is None:
            return None
        messages = connection.execute(
            """
            SELECT id, role, content, language, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id
            """,
            (conversation_id,),
        ).fetchall()
    conversation = dict(row)
    conversation["messages"] = [dict(message) for message in messages]
    return conversation


def get_recent_messages(conversation_id: str, limit: int = 20) -> list[dict[str, str]]:
    with closing(_connect()) as connection:
        rows = connection.execute(
            """
            SELECT role, content
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (conversation_id, limit),
        ).fetchall()
    return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]


def save_exchange(
    conversation_id: str,
    title: str,
    user_message: str,
    assistant_message: str,
    language: str,
    create_conversation: bool,
) -> tuple[dict[str, int | str | None], dict[str, int | str | None]]:
    user_created_at = _now()
    assistant_created_at = _now()
    conversation_created_at = _now()

    with closing(_connect()) as connection:
        with connection:
            if create_conversation:
                connection.execute(
                    """
                    INSERT INTO conversations (id, title, created_at, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (conversation_id, title, conversation_created_at, assistant_created_at),
                )
            else:
                connection.execute(
                    "UPDATE conversations SET updated_at = ? WHERE id = ?",
                    (assistant_created_at, conversation_id),
                )

            user_cursor = connection.execute(
                """
                INSERT INTO messages (conversation_id, role, content, language, created_at)
                VALUES (?, 'user', ?, ?, ?)
                """,
                (conversation_id, user_message, language, user_created_at),
            )
            assistant_cursor = connection.execute(
                """
                INSERT INTO messages (conversation_id, role, content, language, created_at)
                VALUES (?, 'assistant', ?, ?, ?)
                """,
                (conversation_id, assistant_message, language, assistant_created_at),
            )

    return (
        {
            "id": user_cursor.lastrowid,
            "role": "user",
            "content": user_message,
            "language": language,
            "created_at": user_created_at,
        },
        {
            "id": assistant_cursor.lastrowid,
            "role": "assistant",
            "content": assistant_message,
            "language": language,
            "created_at": assistant_created_at,
        },
    )


def clear_conversations() -> int:
    with closing(_connect()) as connection:
        with connection:
            cursor = connection.execute("DELETE FROM conversations")
            return cursor.rowcount
