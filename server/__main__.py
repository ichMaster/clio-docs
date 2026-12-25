"""Start the service: `python -m server [--host 127.0.0.1] [--port 8220] [--behind-proxy]`.

With `CLIO_HOME_URL`, it listens on a second port as well, 8221.
"""

import argparse
import contextlib
import os
import sys

import uvicorn

from server.app import WEB_DIR, Tiro, create_app
from server.config import HOME_PORT, ConfigError, load_settings
from server.listening import ProxyHeaders, Server, open_port
from server.tiro.claude import Claude
from server.tiro.queue import Answer

STOP_WITHIN = 8  # seconds for the requests that are running; Docker waits 10


def main(answer: Answer | None = None) -> None:
    """Tests give another `answer`, because they must not call Claude."""
    parser = argparse.ArgumentParser(prog="python -m server", description="Clio Docs")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8220)
    parser.add_argument("--home-port", type=int, default=HOME_PORT)
    parser.add_argument(
        "--behind-proxy",
        action="store_true",
        help="take the client's address from X-Forwarded-For; only when nothing but the reverse "
        "proxy can reach the port. It does not apply to the home port",
    )
    args = parser.parse_args()
    if not (WEB_DIR / "index.html").is_file():
        sys.exit("The interface is not built. Run: npm --prefix web run build")
    try:
        settings = load_settings(os.environ)
    except ConfigError as error:
        sys.exit(f"Configuration: {error}")
    tiro = Tiro(answer or Claude(settings.tiro_model), args.port)
    app = create_app(settings, WEB_DIR, home_port=args.home_port, tiro=tiro)
    ports = [args.port, args.home_port] if settings.home_url else [args.port]
    server = Server(
        uvicorn.Config(
            ProxyHeaders(app, args.port) if args.behind_proxy else app,
            workers=1,  # the agent queue and the event stream keep their state in this process
            server_header=False,
            proxy_headers=False,  # uvicorn would trust the headers on both ports
            timeout_graceful_shutdown=STOP_WITHIN,
        ),
        app.state.stopping,
    )
    with contextlib.suppress(KeyboardInterrupt):
        server.run(sockets=[open_port(args.host, port) for port in ports])
    if not server.started:
        sys.exit(1)


if __name__ == "__main__":
    main()
