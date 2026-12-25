"""The tables. Every change here needs a migration in `server/migrations/versions/`."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, Text, TypeDecorator, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class UtcDateTime(TypeDecorator[datetime]):
    """SQLite has no time zones: the value is stored in UTC and read back with its zone."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("a time without a time zone")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    pass


class UserSession(Base):
    __tablename__ = "user_session"
    # The event stream of a device knows its session by the id only.
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    device_name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    last_used_at: Mapped[datetime] = mapped_column(UtcDateTime)


class Folder(Base):
    """A folder in the trash hides everything inside, whose own `deleted_at` stays as it was."""

    __tablename__ = "folder"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("folder.id", ondelete="CASCADE"), index=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class Document(Base):
    __tablename__ = "document"
    # An id is never used again: an old link or an agent must not find another document.
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    folder_id: Mapped[int | None] = mapped_column(
        ForeignKey("folder.id", ondelete="CASCADE"), index=True
    )
    draft_text: Mapped[str] = mapped_column(Text)
    draft_revision: Mapped[int]
    # When the draft was saved; empty when the last version has the same text.
    draft_saved_at: Mapped[datetime | None] = mapped_column(UtcDateTime, index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class Version(Base):
    """A full copy of the text. Rows are only added, never changed."""

    __tablename__ = "version"
    __table_args__ = (
        UniqueConstraint("document_id", "number"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("document.id", ondelete="CASCADE"))
    number: Mapped[int]  # counted from 1 in each document
    text: Mapped[str] = mapped_column(Text)
    author_type: Mapped[str] = mapped_column(String(10))  # "user" or "agent"
    author_name: Mapped[str | None] = mapped_column(String(100))  # of an agent
    reason: Mapped[str] = mapped_column(String(20))
    # For a restored text: the number of the version it was taken from.
    restored_number: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    # For an accepted edit. Not a foreign key, because a proposal refers to its version too; both
    # are removed only with their document.
    proposal_id: Mapped[int | None]


class Comment(Base):
    """A comment on one block. While it is open, its anchor is in the last version."""

    __tablename__ = "comment"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), index=True
    )
    author_type: Mapped[str] = mapped_column(String(10))
    author_name: Mapped[str | None] = mapped_column(String(100))
    text: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(10))  # "open" or "closed"
    close_reason: Mapped[str | None] = mapped_column(String(20))
    block_index: Mapped[int]  # counted from 1 in the version of the anchor
    block_text: Mapped[str] = mapped_column(Text)
    anchor_version_id: Mapped[int] = mapped_column(ForeignKey("version.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


def _of_run() -> Mapped[int | None]:
    """The run of Tiro that wrote this; empty for everyone else. Both go with their comment."""
    return mapped_column(ForeignKey("agent_run.id"), index=True)


class AgentRun(Base):
    """One attempt of Tiro to answer a comment. The rows are the queue; see services/runs.py."""

    __tablename__ = "agent_run"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    comment_id: Mapped[int] = mapped_column(
        ForeignKey("comment.id", ondelete="CASCADE"), index=True
    )
    # "queued", "running", "done", "failed" or "cancelled"
    state: Mapped[str] = mapped_column(String(10), index=True)
    error: Mapped[str | None] = mapped_column(String(20))  # why it failed
    starts: Mapped[int]  # more than one after a restart of the service
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)  # when the user asked for it last
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class CommentReply(Base):
    __tablename__ = "comment_reply"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    comment_id: Mapped[int] = mapped_column(
        ForeignKey("comment.id", ondelete="CASCADE"), index=True
    )
    author_type: Mapped[str] = mapped_column(String(10))
    author_name: Mapped[str | None] = mapped_column(String(100))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    agent_run_id: Mapped[int | None] = _of_run()


class Proposal(Base):
    """An edit that an agent proposes: the full text as it would be. The text never changes."""

    __tablename__ = "proposal"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), index=True
    )
    # An edit that was not requested in a comment has none.
    comment_id: Mapped[int | None] = mapped_column(
        ForeignKey("comment.id", ondelete="CASCADE"), index=True
    )
    agent_run_id: Mapped[int | None] = _of_run()
    base_version_id: Mapped[int] = mapped_column(ForeignKey("version.id", ondelete="CASCADE"))
    agent_name: Mapped[str] = mapped_column(String(100))
    text: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(10), index=True)  # "pending", "accepted", "rejected"
    reject_reason: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    decided_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class AgentToken(Base):
    """A token of an external agent. The name is the author of everything the agent creates."""

    __tablename__ = "agent_token"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    last_used_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
