"""The session cookie."""

from starlette.responses import Response

from server.services.sessions import EXPIRES_AFTER


class SessionCookie:
    def __init__(self, url: str) -> None:
        # Browsers share cookies between all ports of a host name. The `__Host-` prefix keeps
        # another service on the same name from setting this cookie without HTTPS. Browsers accept
        # the prefix only over HTTPS, so an address without HTTPS uses a plain name.
        self._secure = url.startswith("https://")
        self.name = "__Host-clio_session" if self._secure else "clio_session"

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
