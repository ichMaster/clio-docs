"""Runs of Tiro, and which run a proposal or a reply comes from (v0.4)."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    op.create_table(
        "agent_run",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "comment_id",
            sa.Integer(),
            sa.ForeignKey("comment.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("state", sa.String(10), nullable=False),
        sa.Column("error", sa.String(20)),
        sa.Column("starts", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("started_at", sa.DateTime()),
        sa.Column("finished_at", sa.DateTime()),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_agent_run_comment_id", "agent_run", ["comment_id"])
    op.create_index("ix_agent_run_state", "agent_run", ["state"])
    for table in ("proposal", "comment_reply"):
        # SQLite can add such a column in place. Alembic would make a new table, which forgets the
        # highest id that was ever used.
        op.execute(f"ALTER TABLE {table} ADD COLUMN agent_run_id INTEGER REFERENCES agent_run (id)")
        op.create_index(f"ix_{table}_agent_run_id", table, ["agent_run_id"])
