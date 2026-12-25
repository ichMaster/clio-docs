"""The ports of the service.

Only the reverse proxy can reach the first port, and it writes the device's address into
`X-Forwarded-For`. Devices in the home network connect to the home port directly. There the header
would be the device's own claim, and with it a device could avoid the wait after wrong passwords.
"""

import socket
import sys
from collections.abc import Callable

import uvicorn
from starlette.types import ASGIApp, Receive, Scope, Send
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware


class ProxyHeaders:
    """Take the client's address from the reverse proxy's headers on one port only."""

    def __init__(self, app: ASGIApp, port: int) -> None:
        self._app = app
        self._behind_proxy = ProxyHeadersMiddleware(app, trusted_hosts="*")
        self._port = port

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        server = scope.get("server")
        if server and server[1] == self._port:
            await self._behind_proxy(scope, receive, send)
        else:
            await self._app(scope, receive, send)


class Server(uvicorn.Server):
    """Calls `stopping` before it closes its ports and waits for the requests that are open."""

    def __init__(self, config: uvicorn.Config, stopping: Callable[[], None]) -> None:
        super().__init__(config)
        self._stopping = stopping

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        self._stopping()
        await super().shutdown(sockets)


def open_port(host: str, port: int) -> socket.socket:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    try:
        opened = socket.create_server((host, port), family=family)
    except OSError as error:
        sys.exit(f"Port {port} of {host} cannot be opened: {error.strerror}")
    # Its connections take this over: small parts, such as an event, are sent at once and do not
    # wait up to 40 ms for the browser's answer to the part before.
    opened.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return opened
