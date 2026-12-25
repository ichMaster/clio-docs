"""Comments, replies, proposals and the tokens of external agents (v0.3)."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def _refers_to(name: str, table: str, nullable: bool = False) -> sa.Column:
    key = sa.ForeignKey(f"{table}.id", ondelete="CASCADE")
    return sa.Column(name, sa.Integer(), key, nullable=nullable)


def _author() -> tuple[sa.Column, sa.Column]:
    return (
        sa.Column("author_type", sa.String(10), nullable=False),
        sa.Column("author_name", sa.String(100)),
    )


def upgrade() -> None:
    op.create_table(
        "comment",
        sa.Column("id", sa.Integer(), primary_key=True),
        _refers_to("document_id", "document"),
        *_author(),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("state", sa.String(10), nullable=False),
        sa.Column("close_reason", sa.String(20)),
        sa.Column("block_index", sa.Integer(), nullable=False),
        sa.Column("block_text", sa.Text(), nullable=False),
        _refers_to("anchor_version_id", "version"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("closed_at", sa.DateTime()),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_comment_document_id", "comment", ["document_id"])
    op.create_table(
        "comment_reply",
        sa.Column("id", sa.Integer(), primary_key=True),
        _refers_to("comment_id", "comment"),
        *_author(),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_comment_reply_comment_id", "comment_reply", ["comment_id"])
    op.create_table(
        "proposal",
        sa.Column("id", sa.Integer(), primary_key=True),
        _refers_to("document_id", "document"),
        _refers_to("comment_id", "comment", nullable=True),
        _refers_to("base_version_id", "version"),
        sa.Column("agent_name", sa.String(100), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("note", sa.Text()),
        sa.Column("state", sa.String(10), nullable=False),
        sa.Column("reject_reason", sa.String(20)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("decided_at", sa.DateTime()),
        sqlite_autoincrement=True,
    )
    for column in ("document_id", "comment_id", "state"):
        op.create_index(f"ix_proposal_{column}", "proposal", [column])
    op.create_table(
        "agent_token",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_used_at", sa.DateTime()),
        sa.Column("revoked_at", sa.DateTime()),
    )
    op.add_column("version", sa.Column("proposal_id", sa.Integer()))


def downgrade() -> None:
    op.drop_column("version", "proposal_id")
    for table in ("agent_token", "proposal", "comment_reply", "comment"):
        op.drop_table(table)
