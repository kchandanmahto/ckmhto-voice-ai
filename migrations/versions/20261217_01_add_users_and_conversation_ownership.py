"""Add users and a conversation ownership mapping without altering legacy rows.

Revision ID: 20261217_01
Revises:
Create Date: 2026-12-17
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "20261217_01"
down_revision = None
branch_labels = None
depends_on = None


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _columns(bind, table_name: str) -> set[str]:
    return {column["name"] for column in inspect(bind).get_columns(table_name)}


def _indexes(bind, table_name: str) -> set[str]:
    return {index["name"] for index in inspect(bind).get_indexes(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)

    if "users" not in tables:
        op.create_table(
            "users",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("email", sa.String(length=320), nullable=False),
            sa.Column("password_hash", sa.String(length=255), nullable=False),
            sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.UniqueConstraint("email", name="uq_users_email"),
        )

    tables = _tables(bind)
    if "conversations" not in tables:
        op.create_table(
            "conversations",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column(
                "user_id",
                sa.String(length=36),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=True,
            ),
            sa.Column("title", sa.String(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    tables = _tables(bind)
    if "messages" not in tables:
        op.create_table(
            "messages",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column(
                "conversation_id",
                sa.String(length=36),
                sa.ForeignKey("conversations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("role", sa.String(length=9), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("language", sa.String(length=16), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        )
    elif "language" not in _columns(bind, "messages"):
        op.add_column("messages", sa.Column("language", sa.String(length=16), nullable=True))

    if "conversation_owners" not in _tables(bind):
        op.create_table(
            "conversation_owners",
            sa.Column(
                "conversation_id",
                sa.String(length=36),
                sa.ForeignKey("conversations.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column(
                "user_id",
                sa.String(length=36),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
        )

    for table_name, index_name, columns in (
        ("conversations", "idx_conversations_updated", ["updated_at"]),
        ("messages", "idx_messages_conversation", ["conversation_id", "id"]),
    ):
        if index_name not in _indexes(bind, table_name):
            op.create_index(index_name, table_name, columns)
    if "idx_conversation_owners_user" not in _indexes(bind, "conversation_owners"):
        op.create_index(
            "idx_conversation_owners_user",
            "conversation_owners",
            ["user_id"],
        )


def downgrade() -> None:
    raise RuntimeError(
        "This migration is intentionally forward-only to protect users and ownership data. "
        "Restore a verified backup or roll forward with a new migration."
    )
