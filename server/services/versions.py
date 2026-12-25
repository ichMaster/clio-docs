"""Versions of a document, and what moves with them: the open comments.

Every new version of a text is made by `add_version`, whether the user edited it, accepted a
proposal or restored an old one. So the anchors are moved in one place, in the same transaction.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from server.events import announce
from server.models import Comment, Document, Proposal, Version
from server.services.anchors import block_texts, move_anchors
from server.services.errors import NotFound
from server.services.library import find_document
from server.services.runs import cancel_runs

# Why a version was created. The interface has a text for each.
Reason = Literal[
    "created",
    "imported",
    "saved",
    "left",
    "idle",
    "conflict",
    "before_restore",
    "restored",
    "before_comment",
    "before_reading",
    "before_acceptance",
    "accepted",
]
CloseReason = Literal["accepted", "block_deleted", "by_user"]
RejectReason = Literal["by_user", "replaced", "another_accepted", "comment_closed", "out_of_date"]


@dataclass(frozen=True)
class DocumentText:
    id: int
    name: str
    folder_id: int | None
    text: str
    draft_revision: int
    current_version_id: int


class DocumentChanged(Exception):
    """The draft is not the one the caller started from. Carries the current state."""

    def __init__(self, current: DocumentText) -> None:
        super().__init__("the document was changed")
        self.current = current


def add_version(
    session: Session,
    now: datetime,
    document: Document,
    reason: Reason,
    *,
    agent_name: str | None = None,
    restored_number: int | None = None,
    proposal_id: int | None = None,
    answered: Comment | None = None,
) -> Version:
    """Put the draft into the history, unless the last version has the same text.

    `answered` is the comment of the proposal that is being accepted. It is closed already, but its
    anchor still goes with the text.
    """
    document.draft_saved_at = None
    last = last_version(session, document.id)
    if last is not None and last.text == document.draft_text:
        return last
    version = Version(
        document_id=document.id,
        number=last.number + 1 if last else 1,
        text=document.draft_text,
        author_type="agent" if agent_name else "user",
        author_name=agent_name,
        reason=reason,
        restored_number=restored_number,
        created_at=now,
        proposal_id=proposal_id,
    )
    session.add(version)
    session.flush()
    if last is not None:
        _move_comments(session, now, last, version, answered)
    announce_document(session, document)
    return version


def change_draft(session: Session, document: Document, text: str) -> None:
    document.draft_text = text
    document.draft_revision += 1
    announce_document(session, document)


def last_version(session: Session, document_id: int) -> Version | None:
    return session.scalar(
        select(Version)
        .where(Version.document_id == document_id)
        .order_by(Version.number.desc())
        .limit(1)
    )


def find_version(session: Session, version_id: int) -> Version:
    version = session.get(Version, version_id)
    if version is None:
        raise NotFound
    find_document(session, version.document_id)
    return version


def document_state(session: Session, document: Document) -> DocumentText:
    last = last_version(session, document.id)
    assert last is not None, "a document always has a version"
    return DocumentText(
        id=document.id,
        name=document.name,
        folder_id=document.folder_id,
        text=document.draft_text,
        draft_revision=document.draft_revision,
        current_version_id=last.id,
    )


def close_comment(session: Session, now: datetime, comment: Comment, reason: CloseReason) -> None:
    """Close a comment and reject the proposals that still wait in it."""
    comment.state = "closed"
    comment.close_reason = reason
    comment.closed_at = now
    cancel_runs(session, now, comment)
    waiting = select(Proposal).where(Proposal.comment_id == comment.id, Proposal.state == "pending")
    for proposal in session.scalars(waiting):
        is_accepted = reason == "accepted"
        reject(session, now, proposal, "another_accepted" if is_accepted else "comment_closed")
    announce_comment(session, comment)


def reject(session: Session, now: datetime, proposal: Proposal, reason: RejectReason) -> None:
    proposal.state = "rejected"
    proposal.reject_reason = reason
    proposal.decided_at = now
    announce_proposal(session, proposal)


def announce_document(session: Session, document: Document) -> None:
    revision = document.draft_revision
    announce(session, "document.changed", document_id=document.id, draft_revision=revision)


def announce_comment(session: Session, comment: Comment) -> None:
    announce(session, "comment.changed", document_id=comment.document_id, comment_id=comment.id)


def announce_proposal(session: Session, proposal: Proposal) -> None:
    announce(session, "proposal.changed", document_id=proposal.document_id, proposal_id=proposal.id)


def _move_comments(
    session: Session, now: datetime, old: Version, new: Version, answered: Comment | None
) -> None:
    """The anchors of open comments follow their blocks; without its block a comment closes."""
    comments = list(
        session.scalars(
            select(Comment).where(Comment.document_id == new.document_id, Comment.state == "open")
        )
    )
    if answered is not None and answered.anchor_version_id == old.id:
        comments.append(answered)
    if not comments:
        return
    numbers = {comment.block_index for comment in comments}
    is_accepted = new.reason == "accepted"
    places = move_anchors(old.text, new.text, numbers, is_accepted=is_accepted)
    texts = block_texts(new.text)
    for comment in comments:
        place = places[comment.block_index]
        if place is None:
            if comment is not answered:
                close_comment(session, now, comment, "block_deleted")
        else:
            comment.block_index = place
            comment.block_text = texts[place - 1]
            comment.anchor_version_id = new.id
