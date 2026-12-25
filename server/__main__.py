"""Start the service: `python -m server [--host 127.0.0.1] [--port 8220] [--behind-proxy]`."""

import argparse
import os
import sys

import uvicorn

from server.app import WEB_DIR, create_app
from server.config import ConfigError, load_settings


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m server", description="Clio Docs")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8220)
    parser.add_argument(
        "--behind-proxy",
        action="store_true",
        help="take the client's address from X-Forwarded-For; only when nothing but the reverse "
        "proxy can reach the port",
    )
    args = parser.parse_args()
    if not (WEB_DIR / "index.html").is_file():
        sys.exit("The interface is not built. Run: npm --prefix web run build")
    try:
        settings = load_settings(os.environ)
    except ConfigError as error:
        sys.exit(f"Configuration: {error}")
    uvicorn.run(
        create_app(settings),
        host=args.host,
        port=args.port,
        workers=1,  # the agent queue and the event stream keep their state in this process
        server_header=False,
        proxy_headers=args.behind_proxy,
        forwarded_allow_ips="*" if args.behind_proxy else None,
    )


if __name__ == "__main__":
    main()
