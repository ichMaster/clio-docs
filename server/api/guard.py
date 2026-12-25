"""The protection of every address: the session, the `Origin` check and the security headers.

The service has one or two addresses in the browser, `CLIO_PUBLIC_URL` and `CLIO_HOME_URL`. The port
on which a request arrives says which of them was used; nothing in the request can change that.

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
        self, app: ASGIApp, settings: Settings, sessions: Sessions, home_port: int
    ) -> None:
        self._app = app
        self._sessions = sessions
        self._public = (settings.public_url, SessionCookie(settings.public_url))
        self._home = (settings.home_url, SessionCookie(settings.home_url or ""))
        self._home_port = home_port if settings.home_url else None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        port = scope["server"][1] if scope.get("server") else None
        is_home = self._home_port is not None and port == self._home_port
        origin, cookie = self._home if is_home else self._public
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
                    cookie.set(renewal, renewed_token)
                    headers.append("set-cookie", renewal.headers["set-cookie"])
            await send(message)

        if is_api:
            request = Request(scope)
            request.state.origin = origin
            request.state.cookie = cookie
            if request.method not in READING_METHODS and request.headers.get("origin") != origin:
                await error_response(403, "wrong_origin")(scope, receive, send_with_headers)
                return
            if (request.method, scope["path"]) != WITHOUT_SESSION:
                token = request.cookies.get(cookie.name)
                session = (
                    await run_in_threadpool(self._sessions.find, token, origin) if token else None
                )
                if session is None:
                    await error_response(401, "not_signed_in")(scope, receive, send_with_headers)
                    return
                request.state.session_id = session.id
                renewed_token = token if session.renewed else None

        await self._app(scope, receive, send_with_headers)
