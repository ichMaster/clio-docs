"""The protection of every address: the session, the `Origin` check and the security headers.

It is a middleware and not a FastAPI dependency, so a new address under `/api/` is protected without
anyone remembering it, and before its body is read.
"""

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from server.api.cookie import SessionCookie
from server.config import Settings
from server.errors import error_response
from server.services.sessions import Sessions

READING_METHODS = ("GET", "HEAD", "OPTIONS")
WITHOUT_SESSION = ("POST", "/api/login")
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; object-src 'none'; base-uri 'none'; "
        "form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class Guard:
    def __init__(
        self, app: ASGIApp, settings: Settings, sessions: Sessions, cookie: SessionCookie
    ) -> None:
        self._app = app
        self._settings = settings
        self._sessions = sessions
        self._cookie = cookie

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        renewed_token: str | None = None
        is_api = scope["path"].startswith("/api/")

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.update(SECURITY_HEADERS)
                if is_api:
                    headers["Cache-Control"] = "no-store"
                # A response that ends the session already sets the cookie; it must stay ended.
                if renewed_token is not None and "set-cookie" not in headers:
                    renewal = Response()
                    self._cookie.set(renewal, renewed_token)
                    headers.append("set-cookie", renewal.headers["set-cookie"])
            await send(message)

        if is_api:
            request = Request(scope)
            if (
                request.method not in READING_METHODS
                and request.headers.get("origin") != self._settings.public_url
            ):
                await error_response(403, "wrong_origin")(scope, receive, send_with_headers)
                return
            if (request.method, scope["path"]) != WITHOUT_SESSION:
                token = request.cookies.get(self._cookie.name)
                session = await run_in_threadpool(self._sessions.find, token) if token else None
                if session is None:
                    await error_response(401, "not_signed_in")(scope, receive, send_with_headers)
                    return
                request.state.session_id = session.id
                renewed_token = token if session.renewed else None

        await self._app(scope, receive, send_with_headers)
