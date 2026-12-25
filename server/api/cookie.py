"""The session cookie."""

from starlette.responses import Response

from server.config import Settings
from server.services.sessions import EXPIRES_AFTER


class SessionCookie:
    def __init__(self, settings: Settings) -> None:
        # Browsers share cookies between all ports of a host name. The `__Host-` prefix keeps
        # another service on the same name from setting this cookie without HTTPS. Browsers accept
        # the prefix only over HTTPS, so a local address without HTTPS uses a plain name.
        self.name = "__Host-clio_session" if settings.is_https else "clio_session"
        self._secure = settings.is_https

    def set(self, response: Response, token: str) -> None:
        response.set_cookie(
            self.name,
            token,
            max_age=int(EXPIRES_AFTER.total_seconds()),
            path="/",
            secure=self._secure,
            httponly=True,
            samesite="lax",
        )

    def clear(self, response: Response) -> None:
        response.delete_cookie(
            self.name, path="/", secure=self._secure, httponly=True, samesite="lax"
        )
