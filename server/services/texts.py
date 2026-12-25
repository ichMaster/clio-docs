"""The text of a document: the draft and the versions (ARCHITECTURE.md §Drafts and versions)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from server.clock import Clock
from server.database import Database
from server.events import announce
from server.models import Comment, Document, Proposal, Version
from server.services.blocks import parts_of
from server.services.errors import NotFound
from server.services.library import check_folder, find_document
from server.services.versions import (
    DocumentChanged,
    DocumentText,
    Reason,
    add_version,
    change_draft,
    document_state,
    find_version,
)

IDLE_TIME = timedelta(minutes=5)

# The columns of a `VersionItem`: everything about a version except its text.
VERSION_ITEM = (
    Version.id,
    Version.number,
    Version.author_type,
    Version.author_name,
    Version.reason,
    Version.restored_number,
    Version.created_at,
    Version.proposal_id,
    Comment.text,
)


@dataclass(frozen=True)
class VersionItem:
    id: int
    number: int
    author_type: str
    author_name: str | None
    reason: str
    restored_number: int | None
    created_at: datetime
    proposal_id: int | None  # for an accepted one, with the comment it answered
    comment_text: str | None


@dataclass(frozen=True)
class VersionText(VersionItem):
    document_id: int
    text: str


class Texts:
    def __init__(self, database: Database, clock: Clock) -> None:
        self._database = database
        self._clock = clock

    def create(self, name: str, folder_id: int | None, text: str, reason: Reason) -> DocumentText:
        with self._database.write() as session:
            check_folder(session, folder_id)
            document = Document(name=name, folder_id=folder_id, draft_text=text, draft_revision=1)
            session.add(document)
            session.flush()
            add_version(session, self._clock(), document, reason)
            announce(session, "tree.changed")
            return document_state(session, document)

    def get(self, document_id: int) -> DocumentText:
        with self._database.read() as session:
            return document_state(session, find_document(session, document_id))

    def read(self, document_id: int) -> tuple[DocumentText, list[tuple[int | None, str]]]:
        """The text for an agent: a version that cannot change any more, in numbered blocks.

        Link definitions have no number.
        """
        with self._database.write() as session:
            document = find_document(session, document_id)
            add_version(session, self._clock(), document, "before_reading")
            state = document_state(session, document)
        blocks: list[tuple[int | None, str]] = []
        number = 0
        for element in parts_of(state.text).elements:
            is_block = element.kind != "definition"
            number += is_block
            text = state.text[element.start : element.end]
            blocks.append((number if is_block else None, text))
        return state, blocks

    def save_draft(self, document_id: int, text: str, draft_revision: int) -> DocumentText:
        """Autosave. Never writes over a text the caller has not seen."""
        with self._database.write() as session:
            document = find_document(session, document_id)
            self._change_draft(session, document, text, draft_revision)
            return document_state(session, document)

    def save_version(
        self,
        document_id: int,
        reason: Reason,
        text: str | None = None,
        draft_revision: int | None = None,
        previous_text: str | None = None,
    ) -> DocumentText:
        """Create a version from the draft, after an autosave when a text is given.

        `previous_text` is one the caller sent shortly before without learning the result. A draft
        with this text is the caller's own, so its revision is not needed.
        """
        with self._database.write() as session:
            document = find_document(session, document_id)
            if text is not None:
                if previous_text == document.draft_text:
                    draft_revision = document.draft_revision
                self._change_draft(session, document, text, draft_revision)
            add_version(session, self._clock(), document, reason)
            return document_state(session, document)

    def versions(self, document_id: int) -> list[VersionItem]:
        """The last one first."""
        with self._database.read() as session:
            find_document(session, document_id)
            rows = session.execute(
                select(*VERSION_ITEM)
                .join(Proposal, Proposal.id == Version.proposal_id, isouter=True)
                .join(Comment, Comment.id == Proposal.comment_id, isouter=True)
                .where(Version.document_id == document_id)
                .order_by(Version.number.desc())
            )
            return [VersionItem(*row) for row in rows]

    def version(self, version_id: int) -> VersionText:
        with self._database.read() as session:
            version = find_version(session, version_id)
            proposal = session.get(Proposal, version.proposal_id) if version.proposal_id else None
            comment_id = proposal.comment_id if proposal else None
            comment = session.get(Comment, comment_id) if comment_id else None
            return VersionText(
                id=version.id,
                number=version.number,
                author_type=version.author_type,
                author_name=version.author_name,
                reason=version.reason,
                restored_number=version.restored_number,
                created_at=version.created_at,
                proposal_id=version.proposal_id,
                comment_text=comment.text if comment else None,
                document_id=version.document_id,
                text=version.text,
            )

    def restore(self, document_id: int, version_id: int) -> DocumentText:
        """Make an old text the current one. The text before it stays in the history."""
        with self._database.write() as session:
            document = find_document(session, document_id)
            version = find_version(session, version_id)
            if version.document_id != document_id:
                raise NotFound
            add_version(session, self._clock(), document, "before_restore")
            if version.text != document.draft_text:
                change_draft(session, document, version.text)
                add_version(
                    session, self._clock(), document, "restored", restored_number=version.number
                )
            return document_state(session, document)

    def save_idle_drafts(self) -> None:
        """Create the versions of the documents nobody has typed in for five minutes."""
        with self._database.write() as session:
            ready = Document.draft_saved_at <= self._clock() - IDLE_TIME
            for document in session.scalars(select(Document).where(ready)):
                add_version(session, self._clock(), document, "idle")

    def _change_draft(
        self, session: Session, document: Document, text: str, draft_revision: int | None
    ) -> None:
        # The same text again is a repeated request whose answer was lost.
        if text == document.draft_text:
            return
        if draft_revision != document.draft_revision:
            raise DocumentChanged(document_state(session, document))
        change_draft(session, document, text)
        document.draft_saved_at = self._clock()
