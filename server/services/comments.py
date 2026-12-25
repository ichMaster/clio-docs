"""Comments on blocks and their threads (UX.md UC-4 and UC-6)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from server.clock import Clock
from server.database import Database
from server.models import AgentRun, Comment, CommentReply, Document, Proposal, Version
from server.services.agent_tokens import TIRO
from server.services.anchors import block_texts, move_anchors
from server.services.changes import merge
from server.services.errors import NotFound
from server.services.library import find_document
from server.services.runs import ACTIVE, check_run, last_run, queue_run
from server.services.versions import (
    DocumentChanged,
    add_version,
    announce_comment,
    close_comment,
    document_state,
    find_version,
    last_version,
)

# What the user sees about a comment; UX.md §States.
Status = Literal[
    "open",
    "waiting",
    "working",
    "ready",
    "out_of_date",
    "replied",
    "failed",
    "rejected",
    "closed",
]
Shown = Literal["open", "closed", "all"]


@dataclass(frozen=True)
class Place:
    """A block of the draft, as the user's editor sees it.

    The text is there because the editor and the server can count differently in unusual markup. A
    comment must then not end up on another block without anyone noticing.
    """

    draft_revision: int
    block_index: int
    block_text: str


@dataclass(frozen=True)
class Entry:
    """Something that was written: a comment or a reply."""

    id: int
    author_type: str
    author_name: str | None
    text: str
    created_at: datetime


@dataclass(frozen=True)
class ProposalItem:
    id: int
    agent_name: str
    note: str | None
    state: str
    reject_reason: str | None
    created_at: datetime
    decided_at: datetime | None
    is_out_of_date: bool


@dataclass(frozen=True)
class CommentItem(Entry):
    state: str
    close_reason: str | None
    closed_at: datetime | None
    status: Status
    failure: str | None  # why Tiro could not answer, as long as it can try again
    block_index: int | None  # in the current text; nothing when the block was deleted
    block_text: str
    replies: list[Entry]
    proposals: list[ProposalItem]


@dataclass(frozen=True)
class CommentList:
    draft_revision: int  # the block numbers belong to this text
    version_id: int
    comments: list[CommentItem]


class NoSuchBlock(Exception):
    """The text has no such block. Carries the number of its blocks."""

    def __init__(self, blocks: int) -> None:
        super().__init__("no such block")
        self.blocks = blocks


class BlockDeleted(Exception):
    """The block of the comment is not in the current text."""


class CommentClosed(Exception):
    """A closed comment takes no replies and no proposals."""


class Comments:
    def __init__(self, database: Database, clock: Clock) -> None:
        self._database = database
        self._clock = clock

    def list(self, document_id: int, shown: Shown) -> CommentList:
        """The comments in the order of the text, for the draft that the user has open."""
        with self._database.read() as session:
            return _comments(session, find_document(session, document_id), shown)

    def list_for_agent(self, document_id: int, shown: Shown) -> CommentList:
        """The same for the last version, which is the text that agents read."""
        with self._database.write() as session:
            document = find_document(session, document_id)
            add_version(session, self._clock(), document, "before_reading")
            return _comments(session, document, shown)

    def create(self, document_id: int, place: Place, text: str) -> int:
        with self._database.write() as session:
            document = find_document(session, document_id)
            block = _find_block(session, document, place)
            version = add_version(session, self._clock(), document, "before_comment")
            return self._add(session, version, block, text, None)

    def create_by_agent(
        self,
        agent_name: str,
        document_id: int,
        version_id: int,
        block_index: int,
        text: str,
        run_id: int | None = None,
    ) -> int:
        """The agent has read a version, so the number is moved to where the block is now."""
        with self._database.write() as session:
            check_run(session, run_id)
            document = find_document(session, document_id)
            read = version_of(session, document, version_id)
            blocks = len(block_texts(read.text))
            if not 1 <= block_index <= blocks:
                raise NoSuchBlock(blocks)
            version = add_version(session, self._clock(), document, "before_comment")
            block = move_anchors(read.text, version.text, [block_index])[block_index]
            if block is None:
                raise BlockDeleted
            return self._add(session, version, block, text, agent_name)

    def reply(
        self,
        comment_id: int,
        text: str,
        agent_name: str | None = None,
        run_id: int | None = None,
    ) -> int:
        """A reply of the user asks Tiro again. One of an agent does not."""
        with self._database.write() as session:
            check_run(session, run_id, comment_id)
            comment = find_comment(session, comment_id)
            if comment.state != "open":
                raise CommentClosed
            reply = CommentReply(
                comment_id=comment.id,
                author_type="agent" if agent_name else "user",
                author_name=agent_name,
                text=text,
                created_at=self._clock(),
                agent_run_id=run_id,
            )
            session.add(reply)
            session.flush()
            announce_comment(session, comment)
            if agent_name is None:
                queue_run(session, self._clock(), comment)
            return reply.id

    def retry(self, comment_id: int) -> None:
        """Ask Tiro again after a failure."""
        with self._database.write() as session:
            comment = find_comment(session, comment_id)
            if comment.state != "open":
                raise CommentClosed
            run = last_run(session, comment.id)
            if run is not None and run.state == "failed":
                queue_run(session, self._clock(), comment)

    def close(self, comment_id: int) -> None:
        with self._database.write() as session:
            comment = find_comment(session, comment_id)
            if comment.state == "open":
                close_comment(session, self._clock(), comment, "by_user")

    def reopen(self, comment_id: int, place: Place | None) -> None:
        """Open a comment again, on another block if the user chose one."""
        with self._database.write() as session:
            comment = find_comment(session, comment_id)
            if comment.state == "open":
                return
            document = find_document(session, comment.document_id)
            block = _find_block(session, document, place) if place else None
            version = add_version(session, self._clock(), document, "before_comment")
            if block is None:
                old = session.get_one(Version, comment.anchor_version_id)
                block = move_anchors(old.text, version.text, [comment.block_index])[
                    comment.block_index
                ]
            if block is None:
                raise BlockDeleted
            comment.state = "open"
            comment.close_reason = None
            comment.closed_at = None
            _put(comment, version, block)
            announce_comment(session, comment)

    def _add(
        self, session: Session, version: Version, block: int, text: str, agent_name: str | None
    ) -> int:
        comment = Comment(
            document_id=version.document_id,
            author_type="agent" if agent_name else "user",
            author_name=agent_name,
            text=text,
            state="open",
            created_at=self._clock(),
        )
        _put(comment, version, block)
        session.add(comment)
        session.flush()
        announce_comment(session, comment)
        if agent_name != TIRO:  # it would go on answering itself (A6)
            queue_run(session, self._clock(), comment)
        return comment.id


def find_comment(session: Session, comment_id: int) -> Comment:
    """A comment of a document that is not in the trash."""
    comment = session.get(Comment, comment_id)
    if comment is None:
        raise NotFound
    find_document(session, comment.document_id)
    return comment


class WrongVersion(Exception):
    """The version does not exist or belongs to another document."""


def version_of(session: Session, document: Document, version_id: int) -> Version:
    try:
        version = find_version(session, version_id)
    except NotFound:
        raise WrongVersion from None
    if version.document_id != document.id:
        raise WrongVersion
    return version


def is_out_of_date(session: Session, document: Document, proposal: Proposal) -> bool:
    if proposal.state != "pending":
        return False
    base = session.get_one(Version, proposal.base_version_id)
    return merge(base.text, document.draft_text, proposal.text).text is None


def _put(comment: Comment, version: Version, block: int) -> None:
    comment.block_index = block
    comment.block_text = block_texts(version.text)[block - 1]
    comment.anchor_version_id = version.id


def _find_block(session: Session, document: Document, place: Place) -> int:
    """The number of the user's block here; the text decides when the numbers differ."""
    if place.draft_revision != document.draft_revision:
        raise DocumentChanged(document_state(session, document))
    text = place.block_text.replace("\r\n", "\n")
    blocks = block_texts(document.draft_text)
    same = [number for number, block in enumerate(blocks, 1) if block == text]
    if not same:
        raise NoSuchBlock(len(blocks))
    return min(same, key=lambda number: abs(number - place.block_index))


def _comments(session: Session, document: Document, shown: Shown) -> CommentList:
    last = last_version(session, document.id)
    assert last is not None, "a document always has a version"
    query = select(Comment).where(Comment.document_id == document.id)
    if shown != "all":
        query = query.where(Comment.state == shown)
    comments = list(session.scalars(query.order_by(Comment.id)))
    items = []
    # Open comments have their anchors in the last version, closed ones where they were closed.
    for version_id in {comment.anchor_version_id for comment in comments}:
        anchored = [comment for comment in comments if comment.anchor_version_id == version_id]
        places = move_anchors(
            session.get_one(Version, version_id).text,
            document.draft_text,
            {comment.block_index for comment in anchored},
        )
        items += [
            _comment(session, document, comment, places[comment.block_index])
            for comment in anchored
        ]
    items.sort(key=lambda item: (item.block_index is None, item.block_index or 0, item.id))
    return CommentList(document.draft_revision, last.id, items)


def _comment(
    session: Session, document: Document, comment: Comment, place: int | None
) -> CommentItem:
    replies = list(
        session.scalars(
            select(CommentReply)
            .where(CommentReply.comment_id == comment.id)
            .order_by(CommentReply.id)
        )
    )
    proposals = list(
        session.scalars(
            select(Proposal).where(Proposal.comment_id == comment.id).order_by(Proposal.id)
        )
    )
    items = [
        ProposalItem(
            id=proposal.id,
            agent_name=proposal.agent_name,
            note=proposal.note,
            state=proposal.state,
            reject_reason=proposal.reject_reason,
            created_at=proposal.created_at,
            decided_at=proposal.decided_at,
            is_out_of_date=is_out_of_date(session, document, proposal),
        )
        for proposal in proposals
    ]
    run = last_run(session, comment.id)
    has_failed = comment.state == "open" and run is not None and run.state == "failed"
    return CommentItem(
        id=comment.id,
        author_type=comment.author_type,
        author_name=comment.author_name,
        text=comment.text,
        created_at=comment.created_at,
        state=comment.state,
        close_reason=comment.close_reason,
        closed_at=comment.closed_at,
        status=_status(comment, replies, items, run, _has_answered(run, replies, proposals)),
        failure=run.error if has_failed else None,
        block_index=place,
        block_text=comment.block_text,
        replies=[
            Entry(reply.id, reply.author_type, reply.author_name, reply.text, reply.created_at)
            for reply in replies
        ],
        proposals=items,
    )


def _has_answered(
    run: AgentRun | None, replies: list[CommentReply], proposals: list[Proposal]
) -> bool:
    return run is not None and run.id in {row.agent_run_id for row in (*replies, *proposals)}


def _status(
    comment: Comment,
    replies: list[CommentReply],
    proposals: list[ProposalItem],
    run: AgentRun | None,
    has_answered: bool,
) -> Status:
    """What waits for the user comes first, then an answer that is still to come, then what
    happened last. An external agent can answer while Tiro is still working."""
    if comment.state == "closed":
        return "closed"
    is_active = run is not None and run.state in ACTIVE and not has_answered
    asked_at = run.created_at if run is not None and is_active else None

    pending = [
        proposal
        for proposal in proposals
        if proposal.state == "pending" and (asked_at is None or proposal.created_at >= asked_at)
    ]
    if pending:
        return "out_of_date" if all(item.is_out_of_date for item in pending) else "ready"
    if run is not None and is_active:
        return "waiting" if run.state == "queued" else "working"

    rejected = [item.decided_at for item in proposals if item.reject_reason == "by_user"]
    last_rejected = max((time for time in rejected if time), default=None)
    last_reply = replies[-1] if replies else None
    is_answered = last_reply is not None and last_reply.author_type == "agent"
    answers = [last_rejected, last_reply.created_at if last_reply and is_answered else None]
    last_answer = max((time for time in answers if time), default=None)
    failed_at = run.finished_at if run is not None and run.state == "failed" else None
    if failed_at is not None and (last_answer is None or last_answer <= failed_at):
        return "failed"
    if last_rejected and (last_reply is None or last_reply.created_at <= last_rejected):
        return "rejected"
    return "replied" if is_answered else "open"
