"""REST addresses of comments, proposals and agent tokens (ACCESS.md §Comments and proposals)."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints

from server.api.library import MAX_TEXT, DocumentResponse
from server.services.agent_tokens import AgentTokens
from server.services.comments import Comments, Place, Shown, Status
from server.services.proposals import Proposals
from server.services.runs import RunError

MAX_COMMENT = 20_000  # characters

CommentText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_COMMENT)
]
TokenName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class EntryResponse(BaseModel, from_attributes=True):
    id: int
    author_type: str
    author_name: str | None
    text: str
    created_at: datetime


class ProposalItemResponse(BaseModel, from_attributes=True):
    id: int
    agent_name: str
    note: str | None
    state: str
    reject_reason: str | None
    created_at: datetime
    decided_at: datetime | None
    is_out_of_date: bool


class CommentResponse(EntryResponse):
    state: str
    close_reason: str | None
    closed_at: datetime | None
    status: Status
    failure: RunError | None
    block_index: int | None
    block_text: str
    replies: list[EntryResponse]
    proposals: list[ProposalItemResponse]


class CommentsResponse(BaseModel, from_attributes=True):
    draft_revision: int
    comments: list[CommentResponse]


class BlockPlace(BaseModel):
    draft_revision: int
    block_index: int
    block_text: Annotated[str, Field(max_length=MAX_TEXT)]

    def place(self) -> Place:
        return Place(self.draft_revision, self.block_index, self.block_text)


class NewComment(BlockPlace):
    text: CommentText


class NewReply(BaseModel):
    text: CommentText


class Reopen(BaseModel):
    place: BlockPlace | None = None


class Created(BaseModel):
    id: int


class WaitingProposalResponse(BaseModel, from_attributes=True):
    id: int
    document_id: int
    document_name: str
    comment_id: int | None
    comment_text: str | None
    agent_name: str
    note: str | None
    created_at: datetime
    is_out_of_date: bool


class ConflictResponse(BaseModel, from_attributes=True):
    block: int
    current: str
    proposed: str


class ReviewResponse(BaseModel, from_attributes=True):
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
    conflicts: list[ConflictResponse]


class Accept(BaseModel):
    draft_revision: int


class TokenResponse(BaseModel, from_attributes=True):
    id: int
    name: str
    created_at: datetime
    last_used_at: datetime | None


class NewToken(BaseModel):
    name: TokenName


class NewTokenResponse(TokenResponse):
    token: str
    mcp_address: str


def comments_router(comments: Comments, proposals: Proposals) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/documents/{document_id}/comments")
    def list_comments(document_id: int, state: Shown = "open") -> CommentsResponse:
        return CommentsResponse.model_validate(comments.list(document_id, state))

    @router.post("/documents/{document_id}/comments", status_code=201)
    def create_comment(document_id: int, body: NewComment) -> Created:
        return Created(id=comments.create(document_id, body.place(), body.text))

    @router.post("/comments/{comment_id}/replies", status_code=201)
    def reply(comment_id: int, body: NewReply) -> Created:
        return Created(id=comments.reply(comment_id, body.text))

    @router.post("/comments/{comment_id}/close", status_code=204)
    def close(comment_id: int) -> None:
        comments.close(comment_id)

    @router.post("/comments/{comment_id}/reopen", status_code=204)
    def reopen(comment_id: int, body: Reopen) -> None:
        comments.reopen(comment_id, body.place.place() if body.place else None)

    @router.post("/comments/{comment_id}/retry", status_code=204)
    def retry(comment_id: int) -> None:
        comments.retry(comment_id)

    @router.get("/proposals")
    def list_proposals(state: Literal["pending"] = "pending") -> list[WaitingProposalResponse]:
        return [WaitingProposalResponse.model_validate(item) for item in proposals.waiting()]

    @router.get("/proposals/{proposal_id}")
    def get_proposal(proposal_id: int) -> ReviewResponse:
        return ReviewResponse.model_validate(proposals.review(proposal_id))

    @router.post("/proposals/{proposal_id}/accept")
    def accept(proposal_id: int, body: Accept) -> DocumentResponse:
        document = proposals.accept(proposal_id, body.draft_revision)
        return DocumentResponse.model_validate(document)

    @router.post("/proposals/{proposal_id}/reject", status_code=204)
    def reject(proposal_id: int) -> None:
        proposals.reject(proposal_id)

    @router.post("/proposals/{proposal_id}/redo", status_code=204)
    def redo(proposal_id: int) -> None:
        proposals.redo(proposal_id)

    return router


def tokens_router(tokens: AgentTokens, mcp_address: str) -> APIRouter:
    router = APIRouter(prefix="/api/agent-tokens")

    @router.get("")
    def list_tokens() -> list[TokenResponse]:
        return [TokenResponse.model_validate(item) for item in tokens.list()]

    @router.post("", status_code=201)
    def create_token(body: NewToken) -> NewTokenResponse:
        item, token = tokens.create(body.name)
        return NewTokenResponse(
            id=item.id,
            name=item.name,
            created_at=item.created_at,
            last_used_at=item.last_used_at,
            token=token,
            mcp_address=mcp_address,
        )

    @router.delete("/{token_id}", status_code=204)
    def revoke_token(token_id: int) -> None:
        tokens.revoke(token_id)

    return router
