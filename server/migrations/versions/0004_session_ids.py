"""The id of an ended session is not given to a new one (v0.3)."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    _make_anew(sqlite_autoincrement=True)


def downgrade() -> None:
    _make_anew(sqlite_autoincrement=False)


def _make_anew(sqlite_autoincrement: bool) -> None:
    op.rename_table("user_session", "old_session")
    op.create_table(
        "user_session",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("device_name", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(), nullable=False),
        sqlite_autoincrement=sqlite_autoincrement,
    )
    op.execute("INSERT INTO user_session SELECT * FROM old_session")
    op.drop_table("old_session")
