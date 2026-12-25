"""Folders, documents and versions (v0.2)."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.create_table(
        "folder",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("parent_id", sa.Integer(), sa.ForeignKey("folder.id", ondelete="CASCADE")),
        sa.Column("deleted_at", sa.DateTime()),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_folder_parent_id", "folder", ["parent_id"])
    op.create_table(
        "document",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("folder_id", sa.Integer(), sa.ForeignKey("folder.id", ondelete="CASCADE")),
        sa.Column("draft_text", sa.Text(), nullable=False),
        sa.Column("draft_revision", sa.Integer(), nullable=False),
        sa.Column("draft_saved_at", sa.DateTime()),
        sa.Column("deleted_at", sa.DateTime()),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_document_folder_id", "document", ["folder_id"])
    op.create_index("ix_document_draft_saved_at", "document", ["draft_saved_at"])
    op.create_table(
        "version",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "document_id",
            sa.Integer(),
            sa.ForeignKey("document.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("author_type", sa.String(10), nullable=False),
        sa.Column("author_name", sa.String(100)),
        sa.Column("reason", sa.String(20), nullable=False),
        sa.Column("restored_number", sa.Integer()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("document_id", "number"),
        sqlite_autoincrement=True,
    )


def downgrade() -> None:
    op.drop_table("version")
    op.drop_table("document")
    op.drop_table("folder")
