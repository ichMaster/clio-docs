"""Edits proposed by agents, and the user's decision (ARCHITECTURE.md §Accepting a proposal)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from server.clock import Clock
from server.database import Database
from server.models import Comment, Document, Proposal, Version
from server.services.changes import Change, Conflict, apply_changes, merge
from server.services.comments import CommentClosed, find_comment, is_out_of_date, version_of
from server.services.errors import NotFound
from server.services.library import find_document, visible_folders
from server.services.runs import check_run, comment_of_run, queue_run
from server.services.versions import (
    DocumentText,
    add_version,
    announce_comment,
    announce_proposal,
    change_draft,
    close_comment,
    document_state,
    reject,
)

Refusal = Literal[
    "document_changed", "proposal_out_of_date", "proposal_decided", "proposal_without_comment"
]


@dataclass(frozen=True)
class WaitingProposal:
    """A proposal in the list of the whole library."""

    id: int
    document_id: int
    document_name: str
    comment_id: int | None
    comment_text: str | None
    agent_name: str
    note: str | None
    created_at: datetime
    is_out_of_date: bool


@dataclass(frozen=True)
class Review:
    """A proposal against the current text. Without `merged` it cannot be accepted."""

    id: int
    document_id: int
    document_name: str
    comment_id: int | None
    comment_text: str | None
    agent_name: str
    note: str | None
    state: str
    reject_reason: str | None
    created_at: datetime
    decided_at: datetime | None
    draft_revision: int
    current: str
    merged: str | None
    conflicts: tuple[Conflict, ...]


class ProposalRefused(Exception):
    """The proposal cannot be accepted or rejected as asked. Carries its current state."""

    def __init__(self, code: Refusal, current: Review) -> None:
        super().__init__(code)
        self.code = code
        self.current = current


class NoChange(Exception):
    """The proposal would leave the text as it is."""


class WrongComment(Exception):
    """The comment does not exist or belongs to another document."""


class Proposals:
    def __init__(self, database: Database, clock: Clock) -> None:
        self._database = database
        self._clock = clock

    def create(
        self,
        agent_name: str,
        document_id: int,
        base_version_id: int,
        changes: Sequence[Change],
        comment_id: int | None = None,
        note: str | None = None,
        run_id: int | None = None,
    ) -> int:
        with self._database.write() as session:
            if run_id is not None:
                comment_id = comment_id or comment_of_run(session, run_id)
                check_run(session, run_id, comment_id)
            document = find_document(session, document_id)
            base = version_of(session, document, base_version_id)
            comment = _open_comment(session, document, comment_id)
            text = apply_changes(base.text, changes)
            if merge(base.text, document.draft_text, text).text == document.draft_text:
                raise NoChange
            now = self._clock()
            if comment is not None:
                same_agent = select(Proposal).where(
                    Proposal.comment_id == comment.id,
                    Proposal.agent_name == agent_name,
                    Proposal.state == "pending",
                )
                for earlier in session.scalars(same_agent):
                    reject(session, now, earlier, "replaced")
                announce_comment(session, comment)
            proposal = Proposal(
                document_id=document.id,
                comment_id=comment_id,
                agent_run_id=run_id,
                base_version_id=base.id,
                agent_name=agent_name,
                text=text,
                note=note,
                state="pending",
                created_at=now,
            )
            session.add(proposal)
            session.flush()
            announce_proposal(session, proposal)
            return proposal.id

    def waiting(self) -> list[WaitingProposal]:
        """The pending proposals of all documents outside the trash, the oldest first."""
        with self._database.read() as session:
            folders = visible_folders(session)
            rows = session.execute(
                select(Proposal, Document, Comment.text)
                .join(Document, Document.id == Proposal.document_id)
                .join(Comment, Comment.id == Proposal.comment_id, isouter=True)
                .where(Proposal.state == "pending", Document.deleted_at.is_(None))
                .order_by(Proposal.id)
            )
            return [
                WaitingProposal(
                    id=proposal.id,
                    document_id=document.id,
                    document_name=document.name,
                    comment_id=proposal.comment_id,
                    comment_text=comment_text,
                    agent_name=proposal.agent_name,
                    note=proposal.note,
                    created_at=proposal.created_at,
                    is_out_of_date=is_out_of_date(session, document, proposal),
                )
                for proposal, document, comment_text in rows
                if document.folder_id is None or document.folder_id in folders
            ]

    def review(self, proposal_id: int) -> Review:
        with self._database.read() as session:
            proposal, document = _find(session, proposal_id)
            return _review(session, proposal, document)

    def accept(self, proposal_id: int, draft_revision: int) -> DocumentText:
        """Make the proposal a version. All steps happen in one transaction, or none.

        The text of a proposal never changes, so together with the revision of the draft it
        determines the text that the user has seen.
        """
        with self._database.write() as session:
            now = self._clock()
            proposal, document = _find(session, proposal_id)
            seen = _review(session, proposal, document)
            if proposal.state != "pending":
                raise ProposalRefused("proposal_decided", seen)
            if document.draft_revision != draft_revision:
                raise ProposalRefused("document_changed", seen)
            if seen.merged is None:
                raise ProposalRefused("proposal_out_of_date", seen)

            # The decision comes before the versions: the block of the comment can be missing in
            # both, which would close the comment for another reason and reject the proposal.
            proposal.state = "accepted"
            proposal.decided_at = now
            announce_proposal(session, proposal)
            comment = session.get(Comment, proposal.comment_id) if proposal.comment_id else None
            if comment is not None and comment.state == "open":
                close_comment(session, now, comment, "accepted")
            add_version(session, now, document, "before_acceptance", answered=comment)
            if seen.merged != document.draft_text:
                change_draft(session, document, seen.merged)
                add_version(
                    session,
                    now,
                    document,
                    "accepted",
                    agent_name=proposal.agent_name,
                    proposal_id=proposal.id,
                    answered=comment,
                )
            return document_state(session, document)

    def reject(self, proposal_id: int) -> None:
        with self._database.write() as session:
            proposal, document = _find(session, proposal_id)
            if proposal.state == "accepted":
                raise ProposalRefused("proposal_decided", _review(session, proposal, document))
            if proposal.state == "rejected":
                return
            reject(session, self._clock(), proposal, "by_user")
            if proposal.comment_id is not None:
                announce_comment(session, session.get_one(Comment, proposal.comment_id))

    def redo(self, proposal_id: int) -> None:
        """Reject a proposal that is out of date, and ask Tiro for one that fits the text."""
        with self._database.write() as session:
            now = self._clock()
            proposal, document = _find(session, proposal_id)
            if proposal.state != "pending":
                raise ProposalRefused("proposal_decided", _review(session, proposal, document))
            if not is_out_of_date(session, document, proposal):
                raise ProposalRefused("document_changed", _review(session, proposal, document))
            if proposal.comment_id is None:
                current = _review(session, proposal, document)
                raise ProposalRefused("proposal_without_comment", current)
            reject(session, now, proposal, "out_of_date")
            queue_run(session, now, session.get_one(Comment, proposal.comment_id))


def _open_comment(session: Session, document: Document, comment_id: int | None) -> Comment | None:
    if comment_id is None:
        return None
    try:
        comment = find_comment(session, comment_id)
    except NotFound:
        raise WrongComment from None
    if comment.document_id != document.id:
        raise WrongComment
    if comment.state != "open":
        raise CommentClosed
    return comment


def _find(session: Session, proposal_id: int) -> tuple[Proposal, Document]:
    proposal = session.get(Proposal, proposal_id)
    if proposal is None:
        raise NotFound
    return proposal, find_document(session, proposal.document_id)


def _review(session: Session, proposal: Proposal, document: Document) -> Review:
    base = session.get_one(Version, proposal.base_version_id)
    comment = session.get(Comment, proposal.comment_id) if proposal.comment_id else None
    is_pending = proposal.state == "pending"
    result = merge(base.text, document.draft_text, proposal.text) if is_pending else None
    return Review(
        id=proposal.id,
        document_id=document.id,
        document_name=document.name,
        comment_id=proposal.comment_id,
        comment_text=comment.text if comment else None,
        agent_name=proposal.agent_name,
        note=proposal.note,
        state=proposal.state,
        reject_reason=proposal.reject_reason,
        created_at=proposal.created_at,
        decided_at=proposal.decided_at,
        draft_revision=document.draft_revision,
        current=document.draft_text,
        merged=result.text if result else None,
        conflicts=result.conflicts if result else (),
    )
