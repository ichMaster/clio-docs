"""Start the service: `python -m server [--host 127.0.0.1] [--port 8220]`."""

import argparse
import sys

import uvicorn

from server.app import WEB_DIR, create_app


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m server", description="Clio Docs")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8220)
    args = parser.parse_args()
    if not (WEB_DIR / "index.html").is_file():
        sys.exit("The interface is not built. Run: npm --prefix web run build")
    # One worker: the agent queue and the event stream keep their state in this process.
    uvicorn.run(create_app(), host=args.host, port=args.port, workers=1, server_header=False)


if __name__ == "__main__":
    main()
