"""Error responses: a status and a `code`, never a text for the user (ACCESS.md §Errors)."""

from dataclasses import asdict

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from server.services.errors import FolderIntoItself, NotFound
from server.services.texts import DocumentChanged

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


def _not_found(_request: Request, _error: NotFound) -> JSONResponse:
    return error_response(404, "not_found")


def _folder_into_itself(_request: Request, _error: FolderIntoItself) -> JSONResponse:
    return error_response(409, "folder_into_itself")


def _document_changed(_request: Request, error: DocumentChanged) -> JSONResponse:
    return error_response(409, "document_changed", document=asdict(error.current))


def _http_error(_request: Request, error: HTTPException) -> JSONResponse:
    return error_response(error.status_code, CODES.get(error.status_code, "request_failed"))


def _invalid_request(_request: Request, _error: RequestValidationError) -> JSONResponse:
    # FastAPI's own answer repeats the input, which can be a password.
    return error_response(422, "invalid_request")


def _internal_error(_request: Request, _error: Exception) -> JSONResponse:
    return error_response(500, "internal_error")


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(NotFound, _not_found)
    app.add_exception_handler(FolderIntoItself, _folder_into_itself)
    app.add_exception_handler(DocumentChanged, _document_changed)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.add_exception_handler(Exception, _internal_error)
