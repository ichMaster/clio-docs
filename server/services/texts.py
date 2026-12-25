"""The text of a document: the draft and the versions (ARCHITECTURE.md §Drafts and versions)."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from server.clock import Clock
from server.database import Database
from server.models import Document, Version
from server.services.errors import NotFound
from server.services.library import check_folder, find_document

IDLE_TIME = timedelta(minutes=5)

# Why a version was created. The interface has a text for each.
Reason = Literal[
    "created", "imported", "saved", "left", "idle", "conflict", "before_restore", "restored"
]


@dataclass(frozen=True)
class DocumentText:
    id: int
    name: str
    folder_id: int | None
    text: str
    draft_revision: int
    current_version_id: int


@dataclass(frozen=True)
class VersionItem:
    id: int
    number: int
    author_type: str
    author_name: str | None
    reason: str
    restored_number: int | None
    created_at: datetime


@dataclass(frozen=True)
class VersionText(VersionItem):
    document_id: int
    text: str


class DocumentChanged(Exception):
    """The draft is not the one the caller started from. Carries the current state."""

    def __init__(self, current: DocumentText) -> None:
        super().__init__("the document was changed")
        self.current = current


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
            self._add_version(session, document, reason)
            return _state(session, document)

    def get(self, document_id: int) -> DocumentText:
        with self._database.read() as session:
            return _state(session, find_document(session, document_id))

    def save_draft(self, document_id: int, text: str, draft_revision: int) -> DocumentText:
        """Autosave. Never writes over a text the caller has not seen."""
        with self._database.write() as session:
            document = find_document(session, document_id)
            self._change_draft(session, document, text, draft_revision)
            return _state(session, document)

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
            self._add_version(session, document, reason)
            return _state(session, document)

    def versions(self, document_id: int) -> list[VersionItem]:
        """The last one first."""
        with self._database.read() as session:
            find_document(session, document_id)
            rows = session.execute(
                select(
                    Version.id,
                    Version.number,
                    Version.author_type,
                    Version.author_name,
                    Version.reason,
                    Version.restored_number,
                    Version.created_at,
                )
                .where(Version.document_id == document_id)
                .order_by(Version.number.desc())
            )
            return [VersionItem(*row) for row in rows]

    def version(self, version_id: int) -> VersionText:
        with self._database.read() as session:
            version = _find_version(session, version_id)
            return VersionText(
                id=version.id,
                number=version.number,
                author_type=version.author_type,
                author_name=version.author_name,
                reason=version.reason,
                restored_number=version.restored_number,
                created_at=version.created_at,
                document_id=version.document_id,
                text=version.text,
            )

    def restore(self, document_id: int, version_id: int) -> DocumentText:
        """Make an old text the current one. The text before it stays in the history."""
        with self._database.write() as session:
            document = find_document(session, document_id)
            version = _find_version(session, version_id)
            if version.document_id != document_id:
                raise NotFound
            self._add_version(session, document, "before_restore")
            if version.text != document.draft_text:
                document.draft_text = version.text
                document.draft_revision += 1
                self._add_version(session, document, "restored", version.number)
            return _state(session, document)

    def save_idle_drafts(self) -> None:
        """Create the versions of the documents nobody has typed in for five minutes."""
        with self._database.write() as session:
            ready = Document.draft_saved_at <= self._clock() - IDLE_TIME
            for document in session.scalars(select(Document).where(ready)):
                self._add_version(session, document, "idle")

    def _change_draft(
        self, session: Session, document: Document, text: str, draft_revision: int | None
    ) -> None:
        # The same text again is a repeated request whose answer was lost.
        if text == document.draft_text:
            return
        if draft_revision != document.draft_revision:
            raise DocumentChanged(_state(session, document))
        document.draft_text = text
        document.draft_revision += 1
        document.draft_saved_at = self._clock()

    def _add_version(
        self,
        session: Session,
        document: Document,
        reason: Reason,
        restored_number: int | None = None,
    ) -> None:
        document.draft_saved_at = None
        last = _last_version(session, document.id)
        if last is not None and last.text == document.draft_text:
            return
        session.add(
            Version(
                document_id=document.id,
                number=last.number + 1 if last else 1,
                text=document.draft_text,
                author_type="user",
                reason=reason,
                restored_number=restored_number,
                created_at=self._clock(),
            )
        )
        session.flush()


def _last_version(session: Session, document_id: int) -> Version | None:
    return session.scalar(
        select(Version)
        .where(Version.document_id == document_id)
        .order_by(Version.number.desc())
        .limit(1)
    )


def _find_version(session: Session, version_id: int) -> Version:
    version = session.get(Version, version_id)
    if version is None:
        raise NotFound
    find_document(session, version.document_id)
    return version


def _state(session: Session, document: Document) -> DocumentText:
    last = _last_version(session, document.id)
    assert last is not None, "a document always has a version"
    return DocumentText(
        id=document.id,
        name=document.name,
        folder_id=document.folder_id,
        text=document.draft_text,
        draft_revision=document.draft_revision,
        current_version_id=last.id,
    )
