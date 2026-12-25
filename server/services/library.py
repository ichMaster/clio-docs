"""Folders, documents and the trash (ACCESS.md §Library)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.orm import Session

from server.clock import Clock
from server.database import Database
from server.events import announce
from server.models import Comment, Document, Folder, Proposal, Version
from server.services.errors import FolderIntoItself, NotFound

KEPT_IN_TRASH = timedelta(days=30)

Kind = Literal["folder", "document"]


@dataclass(frozen=True)
class FolderItem:
    id: int
    name: str
    parent_id: int | None


@dataclass(frozen=True)
class DocumentItem:
    id: int
    name: str
    folder_id: int | None
    version_created_at: datetime
    version_author: str | None  # the name of an agent
    open_comments: int
    waiting_proposals: int


@dataclass(frozen=True)
class TrashItem:
    kind: Kind
    id: int
    name: str
    was_in: str | None
    documents: int  # inside a folder
    deleted_at: datetime
    removed_at: datetime


class Library:
    def __init__(self, database: Database, clock: Clock) -> None:
        self._database = database
        self._clock = clock

    def tree(self) -> tuple[list[FolderItem], list[DocumentItem]]:
        with self._database.read() as session:
            folders = visible_folders(session)
            last = (
                select(Version.document_id, func.max(Version.number).label("number"))
                .group_by(Version.document_id)
                .subquery()
            )
            rows = session.execute(
                select(
                    Document.id,
                    Document.name,
                    Document.folder_id,
                    Version.created_at,
                    Version.author_name,
                    _count(Comment, Comment.state == "open"),
                    _count(Proposal, Proposal.state == "pending"),
                )
                .join(last, last.c.document_id == Document.id)
                .join(
                    Version,
                    (Version.document_id == Document.id) & (Version.number == last.c.number),
                )
                .where(Document.deleted_at.is_(None))
            )
            documents = [DocumentItem(*row) for row in rows if row[2] is None or row[2] in folders]
            return list(folders.values()), documents

    def create_folder(self, name: str, parent_id: int | None) -> FolderItem:
        with self._database.write() as session:
            announce(session, "tree.changed")
            check_folder(session, parent_id)
            folder = Folder(name=name, parent_id=parent_id)
            session.add(folder)
            session.flush()
            return FolderItem(folder.id, folder.name, folder.parent_id)

    def rename_folder(self, folder_id: int, name: str) -> None:
        with self._database.write() as session:
            announce(session, "tree.changed")
            check_folder(session, folder_id)
            session.get_one(Folder, folder_id).name = name

    def move_folder(self, folder_id: int, parent_id: int | None) -> None:
        with self._database.write() as session:
            announce(session, "tree.changed")
            folders = visible_folders(session)
            if folder_id not in folders or (parent_id is not None and parent_id not in folders):
                raise NotFound
            place = parent_id
            while place is not None:
                if place == folder_id:
                    raise FolderIntoItself
                place = folders[place].parent_id
            session.get_one(Folder, folder_id).parent_id = parent_id

    def rename_document(self, document_id: int, name: str) -> None:
        with self._database.write() as session:
            announce(session, "tree.changed")
            find_document(session, document_id).name = name

    def move_document(self, document_id: int, folder_id: int | None) -> None:
        with self._database.write() as session:
            announce(session, "tree.changed")
            document = find_document(session, document_id)
            check_folder(session, folder_id)
            document.folder_id = folder_id

    def delete_folder(self, folder_id: int) -> None:
        """Move a folder to the trash. What is inside is hidden with it and needs no mark."""
        with self._database.write() as session:
            announce(session, "tree.changed")
            check_folder(session, folder_id)
            session.get_one(Folder, folder_id).deleted_at = self._clock()

    def delete_document(self, document_id: int) -> None:
        with self._database.write() as session:
            announce(session, "tree.changed")
            find_document(session, document_id).deleted_at = self._clock()

    def trash(self) -> list[TrashItem]:
        """Everything that was deleted, the last deleted first."""
        with self._database.read() as session:
            folders = {folder.id: folder for folder in session.scalars(select(Folder))}
            places = list(
                session.execute(select(Document.folder_id).where(Document.deleted_at.is_(None)))
            )
            items = []
            for folder in folders.values():
                if folder.deleted_at is not None:
                    inside = _inside(folder.id, folders.values())
                    documents = sum(place[0] in inside for place in places)
                    items.append(
                        _trash_item("folder", folder, folder.parent_id, folders, documents)
                    )
            for document in session.scalars(
                select(Document).where(Document.deleted_at.isnot(None))
            ):
                items.append(_trash_item("document", document, document.folder_id, folders, 0))
            return sorted(items, key=lambda item: item.deleted_at, reverse=True)

    def recover(self, kind: Kind, item_id: int) -> None:
        """Return an item to its folder, or to the top level when that is gone or deleted too."""
        with self._database.write() as session:
            announce(session, "tree.changed")
            item = _find_deleted(session, kind, item_id)
            item.deleted_at = None
            session.flush()
            folders = visible_folders(session)
            if isinstance(item, Folder):
                if item.parent_id not in folders:
                    item.parent_id = None
            elif item.folder_id not in folders:
                item.folder_id = None

    def remove(self, kind: Kind, item_id: int) -> None:
        with self._database.write() as session:
            announce(session, "tree.changed")
            _remove(session, [_find_deleted(session, kind, item_id)])

    def empty_trash(self) -> None:
        with self._database.write() as session:
            announce(session, "tree.changed")
            _remove(session, _deleted_until(session, self._clock()))

    def remove_expired(self) -> None:
        with self._database.write() as session:
            announce(session, "tree.changed")
            _remove(session, _deleted_until(session, self._clock() - KEPT_IN_TRASH))


def _count(table: type[Comment] | type[Proposal], state: ColumnElement[bool]) -> Any:
    rows = select(func.count()).where(table.document_id == Document.id, state)
    return rows.correlate(Document).scalar_subquery()


def visible_folders(session: Session) -> dict[int, FolderItem]:
    """The folders that are not in the trash, neither themselves nor with a folder above them."""
    found: dict[int, FolderItem] = {}
    rows = session.execute(
        select(Folder.id, Folder.name, Folder.parent_id).where(Folder.deleted_at.is_(None))
    )
    waiting = [FolderItem(*row) for row in rows]
    while True:
        next_level = [f for f in waiting if f.parent_id is None or f.parent_id in found]
        if not next_level:
            return found
        found.update((folder.id, folder) for folder in next_level)
        waiting = [folder for folder in waiting if folder.id not in found]


def find_document(session: Session, document_id: int) -> Document:
    """A document that is not in the trash."""
    document = session.get(Document, document_id)
    if document is None or document.deleted_at is not None:
        raise NotFound
    check_folder(session, document.folder_id)
    return document


def check_folder(session: Session, folder_id: int | None) -> None:
    """Refuse a folder that does not exist or is in the trash. `None` is the top level."""
    if folder_id is not None and folder_id not in visible_folders(session):
        raise NotFound


def _find_deleted(session: Session, kind: Kind, item_id: int) -> Folder | Document:
    item = session.get(Folder if kind == "folder" else Document, item_id)
    if item is None or item.deleted_at is None:
        raise NotFound
    return item


def _deleted_until(session: Session, time: datetime) -> list[Folder | Document]:
    return [
        *session.scalars(select(Folder).where(Folder.deleted_at <= time)),
        *session.scalars(select(Document).where(Document.deleted_at <= time)),
    ]


def _inside(folder_id: int, folders: Iterable[Folder]) -> set[int]:
    """A folder and the folders inside it, except those that were deleted by themselves."""
    found = {folder_id}
    waiting = [folder for folder in folders if folder.deleted_at is None]
    while next_level := {f.id for f in waiting if f.parent_id in found and f.id not in found}:
        found |= next_level
    return found


def _remove(session: Session, items: list[Folder | Document]) -> None:
    """Remove items for good, with everything inside.

    What was deleted by itself before its folder is an item of the trash with its own 30 days, so it
    leaves the folder first.
    """
    folder_ids = [item.id for item in items if isinstance(item, Folder)]
    document_ids = [item.id for item in items if isinstance(item, Document)]
    session.execute(delete(Document).where(Document.id.in_(document_ids)))
    for folder_id in folder_ids:
        inside = _inside(folder_id, session.scalars(select(Folder)))
        session.execute(
            update(Folder)
            .where(Folder.parent_id.in_(inside), Folder.deleted_at.isnot(None))
            .values(parent_id=None)
        )
        session.execute(
            update(Document)
            .where(Document.folder_id.in_(inside), Document.deleted_at.isnot(None))
            .values(folder_id=None)
        )
        # The foreign keys remove the folders, documents and versions inside.
        session.execute(delete(Folder).where(Folder.id == folder_id))


def _trash_item(
    kind: Kind,
    item: Folder | Document,
    place: int | None,
    folders: dict[int, Folder],
    documents: int,
) -> TrashItem:
    assert item.deleted_at is not None
    return TrashItem(
        kind=kind,
        id=item.id,
        name=item.name,
        was_in=folders[place].name if place is not None else None,
        documents=documents,
        deleted_at=item.deleted_at,
        removed_at=item.deleted_at + KEPT_IN_TRASH,
    )
