"""Markdown files for downloading (UC-12)."""

import io
import re
import zipfile
from datetime import datetime

from sqlalchemy import select

from server.database import Database
from server.models import Document
from server.services.library import find_document, visible_folders

# Not allowed in file names on Windows, macOS or Linux.
FORBIDDEN = re.compile(r'[\x00-\x1f\x7f/\\:*?"<>|]')
MAX_BYTES = 200  # of a name; file systems allow 255 with the extension


def file_name(name: str) -> str:
    """The name of a document or folder as a safe name of a file, without an extension."""
    name = FORBIDDEN.sub("_", name).encode()[:MAX_BYTES].decode(errors="ignore")
    return name.strip(". ") or "Untitled"


class Export:
    def __init__(self, database: Database) -> None:
        self._database = database

    def document(self, document_id: int) -> tuple[str, bytes]:
        """The name and the content of the file."""
        with self._database.read() as session:
            document = find_document(session, document_id)
            return f"{file_name(document.name)}.md", document.draft_text.encode()

    def library(self, now: datetime) -> bytes:
        """A ZIP archive with the same folders. Equal names in one folder get a number."""
        content = io.BytesIO()
        taken: set[str] = set()

        def free(folder: str, name: str, ending: str) -> str:
            path = f"{folder}{name}{ending}"
            number = 2
            # Windows and macOS do not tell large and small letters apart.
            while path.casefold() in taken:
                path = f"{folder}{name} ({number}){ending}"
                number += 1
            taken.add(path.casefold())
            return path

        def add(path: str, data: bytes) -> None:
            entry = zipfile.ZipInfo(path, now.timetuple()[:6])
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = (0o755 << 16 | 0x10) if path.endswith("/") else 0o644 << 16
            archive.writestr(entry, data)

        with self._database.read() as session, zipfile.ZipFile(content, "w") as archive:
            paths: dict[int | None, str] = {None: ""}
            # `visible_folders` lists a folder after the one it is in.
            for folder in visible_folders(session).values():
                name = file_name(folder.name)
                paths[folder.id] = free(paths[folder.parent_id], name, "/")
                add(paths[folder.id], b"")
            documents = select(Document).where(Document.deleted_at.is_(None)).order_by(Document.id)
            for document in session.scalars(documents):
                if document.folder_id in paths:
                    folder = paths[document.folder_id]
                    add(free(folder, file_name(document.name), ".md"), document.draft_text.encode())
        return content.getvalue()
