"""Error responses: a status and a `code`, never a text for the user (ACCESS.md §Errors)."""

from collections.abc import Callable
from dataclasses import asdict

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from server.api.comments import ReviewResponse
from server.services.agent_tokens import NameTaken
from server.services.comments import BlockDeleted, CommentClosed, NoSuchBlock
from server.services.errors import FolderIntoItself, NotFound
from server.services.proposals import ProposalRefused
from server.services.versions import DocumentChanged

# What a service function refuses, when the code alone says everything.
REFUSALS: dict[type[Exception], tuple[int, str]] = {
    NotFound: (404, "not_found"),
    FolderIntoItself: (409, "folder_into_itself"),
    CommentClosed: (409, "comment_closed"),
    BlockDeleted: (409, "block_deleted"),
    NoSuchBlock: (422, "no_such_block"),
    NameTaken: (409, "name_taken"),
}
CODES = {404: "not_found", 405: "method_not_allowed"}


class ApiError(Exception):
    def __init__(self, status: int, code: str, **fields: object) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.fields = fields


def error_response(status: int, code: str, **fields: object) -> JSONResponse:
    return JSONResponse({"code": code, **fields}, status_code=status)


def _api_error(_request: Request, error: ApiError) -> JSONResponse:
    return error_response(error.status, error.code, **error.fields)


def _refused(status: int, code: str) -> Callable[[Request, Exception], JSONResponse]:
    return lambda _request, _error: error_response(status, code)


def _document_changed(_request: Request, error: DocumentChanged) -> JSONResponse:
    return error_response(409, "document_changed", document=asdict(error.current))


def _proposal_refused(_request: Request, error: ProposalRefused) -> JSONResponse:
    proposal = ReviewResponse.model_validate(error.current).model_dump(mode="json")
    return error_response(409, error.code, proposal=proposal)


def _http_error(_request: Request, error: HTTPException) -> JSONResponse:
    return error_response(error.status_code, CODES.get(error.status_code, "request_failed"))


def _invalid_request(_request: Request, _error: RequestValidationError) -> JSONResponse:
    # FastAPI's own answer repeats the input, which can be a password.
    return error_response(422, "invalid_request")


def _internal_error(_request: Request, _error: Exception) -> JSONResponse:
    return error_response(500, "internal_error")


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    for error, (status, code) in REFUSALS.items():
        app.add_exception_handler(error, _refused(status, code))
    app.add_exception_handler(ProposalRefused, _proposal_refused)
    app.add_exception_handler(DocumentChanged, _document_changed)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.add_exception_handler(Exception, _internal_error)
