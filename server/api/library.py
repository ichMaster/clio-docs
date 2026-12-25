"""REST addresses of folders, documents, versions and the trash (ACCESS.md §Library)."""

from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field, StringConstraints

from server.clock import Clock
from server.services.export import Export
from server.services.library import Kind, Library
from server.services.texts import Texts

MAX_TEXT = 5_000_000  # characters

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
MarkdownText = Annotated[str, Field(max_length=MAX_TEXT)]


class FolderResponse(BaseModel, from_attributes=True):
    id: int
    name: str
    parent_id: int | None


class DocumentItemResponse(BaseModel, from_attributes=True):
    id: int
    name: str
    folder_id: int | None
    version_created_at: datetime
    version_author: str | None
    open_comments: int
    waiting_proposals: int


class TreeResponse(BaseModel):
    folders: list[FolderResponse]
    documents: list[DocumentItemResponse]


class NewFolder(BaseModel):
    name: Name
    parent_id: int | None = None


class FolderChange(BaseModel):
    name: Name | None = None
    parent_id: int | None = None  # `null` is the top level, so it differs from a missing field


class NewDocument(BaseModel):
    name: Name
    folder_id: int | None = None
    text: MarkdownText | None = None


class DocumentChange(BaseModel):
    name: Name | None = None
    folder_id: int | None = None


class DocumentResponse(BaseModel, from_attributes=True):
    id: int
    name: str
    folder_id: int | None
    text: str
    draft_revision: int
    current_version_id: int


class DraftState(BaseModel, from_attributes=True):
    draft_revision: int
    current_version_id: int


class Draft(BaseModel):
    text: MarkdownText
    draft_revision: int


class LastDraft(Draft):
    # The text of a request that may have arrived before this one, from a page that was closed.
    previous_text: MarkdownText | None = None


class NewVersion(BaseModel):
    reason: Literal["saved", "left", "conflict"] = "saved"
    # An autosave in the same step, for text that has not been saved yet.
    draft: LastDraft | None = None


class VersionResponse(BaseModel, from_attributes=True):
    id: int
    number: int
    author_type: str
    author_name: str | None
    reason: str
    restored_number: int | None
    created_at: datetime
    proposal_id: int | None
    comment_text: str | None


class VersionTextResponse(VersionResponse):
    document_id: int
    text: str


class Restore(BaseModel):
    version_id: int


class TrashResponse(BaseModel, from_attributes=True):
    kind: Kind
    id: int
    name: str
    was_in: str | None
    documents: int
    deleted_at: datetime
    removed_at: datetime


def library_router(library: Library, texts: Texts, export: Export, clock: Clock) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/tree")
    def tree() -> TreeResponse:
        folders, documents = library.tree()
        return TreeResponse.model_validate(
            {"folders": folders, "documents": documents}, from_attributes=True
        )

    @router.post("/folders", status_code=201)
    def create_folder(body: NewFolder) -> FolderResponse:
        return FolderResponse.model_validate(library.create_folder(body.name, body.parent_id))

    @router.patch("/folders/{folder_id}", status_code=204)
    def change_folder(folder_id: int, body: FolderChange) -> None:
        if "parent_id" in body.model_fields_set:
            library.move_folder(folder_id, body.parent_id)
        if body.name is not None:
            library.rename_folder(folder_id, body.name)

    @router.delete("/folders/{folder_id}", status_code=204)
    def delete_folder(folder_id: int) -> None:
        library.delete_folder(folder_id)

    @router.post("/documents", status_code=201)
    def create_document(body: NewDocument) -> DocumentResponse:
        reason = "created" if body.text is None else "imported"
        document = texts.create(body.name, body.folder_id, body.text or "", reason)
        return DocumentResponse.model_validate(document)

    @router.get("/documents/{document_id}")
    def get_document(document_id: int) -> DocumentResponse:
        return DocumentResponse.model_validate(texts.get(document_id))

    @router.patch("/documents/{document_id}", status_code=204)
    def change_document(document_id: int, body: DocumentChange) -> None:
        if "folder_id" in body.model_fields_set:
            library.move_document(document_id, body.folder_id)
        if body.name is not None:
            library.rename_document(document_id, body.name)

    @router.delete("/documents/{document_id}", status_code=204)
    def delete_document(document_id: int) -> None:
        library.delete_document(document_id)

    @router.put("/documents/{document_id}/draft")
    def save_draft(document_id: int, body: Draft) -> DraftState:
        document = texts.save_draft(document_id, body.text, body.draft_revision)
        return DraftState.model_validate(document)

    @router.get("/documents/{document_id}/versions")
    def list_versions(document_id: int) -> list[VersionResponse]:
        return [VersionResponse.model_validate(item) for item in texts.versions(document_id)]

    @router.post("/documents/{document_id}/versions")
    def save_version(document_id: int, body: NewVersion) -> DraftState:
        draft = body.draft
        document = texts.save_version(
            document_id,
            body.reason,
            text=draft.text if draft else None,
            draft_revision=draft.draft_revision if draft else None,
            previous_text=draft.previous_text if draft else None,
        )
        return DraftState.model_validate(document)

    @router.get("/versions/{version_id}")
    def get_version(version_id: int) -> VersionTextResponse:
        return VersionTextResponse.model_validate(texts.version(version_id))

    @router.post("/documents/{document_id}/restore")
    def restore(document_id: int, body: Restore) -> DocumentResponse:
        return DocumentResponse.model_validate(texts.restore(document_id, body.version_id))

    @router.get("/documents/{document_id}/export")
    def export_document(document_id: int) -> Response:
        name, content = export.document(document_id)
        return _download(name, content, "text/markdown; charset=utf-8")

    @router.get("/export")
    def export_library() -> Response:
        now = clock()
        return _download(f"clio-docs-{now:%Y-%m-%d}.zip", export.library(now), "application/zip")

    @router.get("/trash")
    def trash() -> list[TrashResponse]:
        return [TrashResponse.model_validate(item) for item in library.trash()]

    @router.delete("/trash", status_code=204)
    def empty_trash() -> None:
        library.empty_trash()

    @router.post("/trash/{kind}/{item_id}/recover", status_code=204)
    def recover(kind: Kind, item_id: int) -> None:
        library.recover(kind, item_id)

    @router.delete("/trash/{kind}/{item_id}", status_code=204)
    def remove(kind: Kind, item_id: int) -> None:
        library.remove(kind, item_id)

    return router


def _download(name: str, content: bytes, media_type: str) -> Response:
    disposition = f"attachment; filename*=UTF-8''{quote(name, safe='')}"
    return Response(content, media_type=media_type, headers={"Content-Disposition": disposition})
