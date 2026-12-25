"""Runs of Tiro (ARCHITECTURE.md §Agent queue).

The table is the queue: the oldest queued run is the next one. Whether a run may still answer is
decided in the transaction that stores its answer, so a run that has ended or was cancelled writes
nothing, however late its program notices.
"""

import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from server.clock import Clock
from server.database import Database
from server.events import announce
from server.models import AgentRun, Comment, CommentReply, Proposal
from server.services.errors import NotFound
from server.services.library import find_document

# Why a run failed. The interface has a text for each.
RunError = Literal[
    "not_connected",
    "usage_limit",
    "too_long",
    "too_many_turns",
    "no_answer",
    "interrupted",
    "unavailable",
]
ACTIVE = ("queued", "running")
# A run that stops the whole service, for example by using up its memory, is not tried for ever.
MAX_STARTS = 3


@dataclass(frozen=True)
class Task:
    """What a run has to answer."""

    run_id: int
    document_id: int
    comment_id: int


class RunEnded(Exception):
    """The run was stopped or cancelled, so its answer is not wanted any more."""


class OtherComment(Exception):
    """A run answers only the comment that it was started for. Carries the id of that comment."""

    def __init__(self, comment_id: int) -> None:
        super().__init__("the run belongs to another comment")
        self.comment_id = comment_id


class Runs:
    def __init__(self, database: Database, clock: Clock) -> None:
        self._database = database
        self._clock = clock

    def next(self) -> Task | None:
        """Start the oldest queued run.

        Only one runs at a time, so one that is still marked as running was interrupted: the service
        was restarted. It begins again, unless it had already answered.
        """
        with self._database.read() as session:
            if not _in_state(session, ACTIVE):
                return None
        with self._database.write() as session:
            now = self._clock()
            for run in _in_state(session, ("running",)):
                if run.starts < MAX_STARTS and not _has_answered(session, run):
                    run.state = "queued"
                else:
                    _finish(session, now, run, "interrupted")
            for run in _in_state(session, ("queued",)):
                comment = session.get_one(Comment, run.comment_id)
                if not _is_visible(session, comment):
                    _end(session, now, run, "cancelled")
                    continue
                run.state = "running"
                run.starts += 1
                run.started_at = now
                _announce(session, comment)
                return Task(run.id, comment.document_id, comment.id)
        return None

    def is_running(self, run_id: int) -> bool:
        """Not after the comment was closed, or its document was put into the trash."""
        with self._database.read() as session:
            run = session.get(AgentRun, run_id)
            if run is None or run.state != "running":
                return False
            return _is_visible(session, session.get_one(Comment, run.comment_id))

    def finish(self, run_id: int, error: RunError | None) -> None:
        """The program of the run has ended. What it has answered counts more than how it ended."""
        with self._database.write() as session:
            run = session.get(AgentRun, run_id)
            if run is not None and run.state == "running":
                _finish(session, self._clock(), run, error or "no_answer")


class RunTokens:
    """The MCP tokens of the runs. They are only in memory, and end with their run."""

    def __init__(self) -> None:
        self._runs: dict[str, int] = {}

    def create(self, run_id: int) -> str:
        token = "clio_run_" + secrets.token_urlsafe(32)
        self._runs[token] = run_id
        return token

    def remove(self, token: str) -> None:
        self._runs.pop(token, None)

    def run(self, token: str) -> int | None:
        return self._runs.get(token)


def queue_run(session: Session, now: datetime, comment: Comment) -> None:
    """Ask Tiro to answer the comment as it is now."""
    active = _active(session, comment)
    for run in active:
        if run.state == "queued":
            # It reads the whole thread when it starts, so it answers this request too.
            run.created_at = now
            return
    for run in active:
        _end(session, now, run, "done" if _has_answered(session, run) else "cancelled")
    session.add(AgentRun(comment_id=comment.id, state="queued", starts=0, created_at=now))
    _announce(session, comment)


def cancel_runs(session: Session, now: datetime, comment: Comment) -> None:
    """The comment needs no answer any more."""
    for run in _active(session, comment):
        _end(session, now, run, "done" if _has_answered(session, run) else "cancelled")


def last_run(session: Session, comment_id: int) -> AgentRun | None:
    query = select(AgentRun).where(AgentRun.comment_id == comment_id)
    return session.scalar(query.order_by(AgentRun.id.desc()).limit(1))


def check_run(session: Session, run_id: int | None, comment_id: int | None = None) -> None:
    """Refuse an answer that is not wanted. An external agent has no run and can answer always."""
    if run_id is None:
        return
    run = session.get(AgentRun, run_id)
    if run is None or run.state != "running":
        raise RunEnded
    if comment_id is not None and comment_id != run.comment_id:
        raise OtherComment(run.comment_id)


def comment_of_run(session: Session, run_id: int) -> int:
    run = session.get(AgentRun, run_id)
    if run is None:
        raise RunEnded
    return run.comment_id


def _in_state(session: Session, states: Sequence[str]) -> list[AgentRun]:
    query = select(AgentRun).where(AgentRun.state.in_(states)).order_by(AgentRun.id)
    return list(session.scalars(query))


def _active(session: Session, comment: Comment) -> list[AgentRun]:
    query = select(AgentRun).where(AgentRun.comment_id == comment.id, AgentRun.state.in_(ACTIVE))
    return list(session.scalars(query))


def _has_answered(session: Session, run: AgentRun) -> bool:
    return any(
        session.scalar(select(kind.id).where(kind.agent_run_id == run.id).limit(1)) is not None
        for kind in (Proposal, CommentReply)
    )


def _is_visible(session: Session, comment: Comment) -> bool:
    try:
        find_document(session, comment.document_id)
    except NotFound:
        return False
    return True


def _finish(session: Session, now: datetime, run: AgentRun, error: RunError) -> None:
    if _has_answered(session, run):
        _end(session, now, run, "done")
    else:
        run.error = error
        _end(session, now, run, "failed")


def _end(
    session: Session, now: datetime, run: AgentRun, state: Literal["done", "failed", "cancelled"]
) -> None:
    run.state = state
    run.finished_at = now
    _announce(session, session.get_one(Comment, run.comment_id))


def _announce(session: Session, comment: Comment) -> None:
    announce(session, "comment.changed", document_id=comment.document_id, comment_id=comment.id)
