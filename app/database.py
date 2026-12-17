from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any, Iterator

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    create_engine,
    delete,
    event,
    inspect,
    select,
    text,
)
from sqlalchemy.engine import Engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.config import get_database_url


class DatabaseSchemaError(RuntimeError):
    pass


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("idx_conversations_updated", "updated_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ConversationOwner(Base):
    __tablename__ = "conversation_owners"
    __table_args__ = (Index("idx_conversation_owners_user", "user_id"),)

    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        Index("idx_messages_conversation", "conversation_id", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(9), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str | None] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


@lru_cache(maxsize=4)
def _engine_for(database_url: str) -> Engine:
    url = make_url(database_url)
    connect_args = {"timeout": 5, "check_same_thread": False} if url.get_backend_name() == "sqlite" else {}
    if url.get_backend_name() == "sqlite" and url.database not in (None, "", ":memory:"):
        from pathlib import Path

        Path(url.database).expanduser().parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=True,
    )
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def enable_sqlite_constraints(connection, _record) -> None:
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.execute("PRAGMA busy_timeout = 5000")
            cursor.close()
    return engine


def get_engine() -> Engine:
    return _engine_for(get_database_url())


def _session_factory() -> sessionmaker:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    session = _session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def initialize_database() -> None:
    """Create tables for isolated tests; deployments must use Alembic migrations."""
    Base.metadata.create_all(get_engine())


def database_is_available() -> bool:
    engine = get_engine()
    with engine.connect() as connection:
        connection.execute(text("SELECT 1")).scalar_one()
    required_tables = set(Base.metadata.tables)
    available_tables = set(inspect(engine).get_table_names())
    if not required_tables.issubset(available_tables):
        raise DatabaseSchemaError("Database migrations have not been applied.")
    return True


def get_user_by_email(email: str) -> User | None:
    with session_scope() as session:
        return session.scalar(select(User).where(User.email == email))


def get_user_by_id(user_id: str) -> User | None:
    with session_scope() as session:
        return session.get(User, user_id)


def create_user(user_id: str, email: str, password_hash: str) -> User:
    with session_scope() as session:
        user = User(id=user_id, email=email, password_hash=password_hash)
        session.add(user)
        session.flush()
        return user


def list_conversations(user_id: str, limit: int = 50) -> list[dict[str, Any]]:
    with session_scope() as session:
        rows = session.scalars(
            select(Conversation)
            .join(ConversationOwner, ConversationOwner.conversation_id == Conversation.id)
            .where(ConversationOwner.user_id == user_id)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .limit(limit)
        ).all()
    return [
        {
            "id": row.id,
            "title": row.title,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }
        for row in rows
    ]


def get_conversation(conversation_id: str, user_id: str) -> dict[str, Any] | None:
    with session_scope() as session:
        conversation = session.scalar(
            select(Conversation)
            .join(ConversationOwner, ConversationOwner.conversation_id == Conversation.id)
            .where(
                Conversation.id == conversation_id,
                ConversationOwner.user_id == user_id,
            )
        )
        if conversation is None:
            return None
        messages = session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.id)
        ).all()
        result = {
            "id": conversation.id,
            "title": conversation.title,
            "created_at": conversation.created_at,
            "updated_at": conversation.updated_at,
            "messages": [
                {
                    "id": message.id,
                    "role": message.role,
                    "content": message.content,
                    "language": message.language,
                    "created_at": message.created_at,
                }
                for message in messages
            ],
        }
    return result


def get_conversation_title(conversation_id: str, user_id: str) -> str | None:
    with session_scope() as session:
        return session.scalar(
            select(Conversation.title)
            .join(ConversationOwner, ConversationOwner.conversation_id == Conversation.id)
            .where(
                Conversation.id == conversation_id,
                ConversationOwner.user_id == user_id,
            )
        )


def get_recent_messages(
    conversation_id: str,
    user_id: str,
    limit: int = 20,
) -> list[dict[str, str]]:
    with session_scope() as session:
        rows = session.execute(
            select(Message.role, Message.content)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .join(
                ConversationOwner,
                ConversationOwner.conversation_id == Conversation.id,
            )
            .where(
                Message.conversation_id == conversation_id,
                ConversationOwner.user_id == user_id,
            )
            .order_by(Message.id.desc())
            .limit(limit)
        ).all()
    return [{"role": row.role, "content": row.content} for row in reversed(rows)]


def save_exchange(
    conversation_id: str,
    user_id: str,
    title: str,
    user_message: str,
    assistant_message: str,
    language: str,
    create_conversation: bool,
) -> tuple[dict[str, Any], dict[str, Any]]:
    user_created_at = datetime.now(timezone.utc)
    assistant_created_at = datetime.now(timezone.utc)

    with session_scope() as session:
        conversation = None
        if create_conversation:
            conversation = Conversation(
                id=conversation_id,
                title=title,
                created_at=user_created_at,
                updated_at=assistant_created_at,
            )
            session.add(conversation)
            session.flush()
            session.add(
                ConversationOwner(conversation_id=conversation_id, user_id=user_id)
            )
        else:
            conversation = session.scalar(
                select(Conversation)
                .join(ConversationOwner, ConversationOwner.conversation_id == Conversation.id)
                .where(
                    Conversation.id == conversation_id,
                    ConversationOwner.user_id == user_id,
                )
            )
            if conversation is None:
                raise LookupError("Conversation not found.")
            conversation.updated_at = assistant_created_at

        user_row = Message(
            conversation_id=conversation_id,
            role="user",
            content=user_message,
            language=language,
            created_at=user_created_at,
        )
        assistant_row = Message(
            conversation_id=conversation_id,
            role="assistant",
            content=assistant_message,
            language=language,
            created_at=assistant_created_at,
        )
        session.add_all((user_row, assistant_row))
        session.flush()

        result = (
            {
                "id": user_row.id,
                "role": user_row.role,
                "content": user_row.content,
                "language": user_row.language,
                "created_at": user_row.created_at,
            },
            {
                "id": assistant_row.id,
                "role": assistant_row.role,
                "content": assistant_row.content,
                "language": assistant_row.language,
                "created_at": assistant_row.created_at,
            },
        )
    return result


def clear_conversations(user_id: str) -> int:
    with session_scope() as session:
        result = session.execute(
            delete(Conversation).where(
                Conversation.id.in_(
                    select(ConversationOwner.conversation_id).where(
                        ConversationOwner.user_id == user_id
                    )
                )
            )
        )
        return result.rowcount or 0
