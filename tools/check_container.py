#!/usr/bin/env python3
"""Start an image with deploy/compose.yaml, as the server does, and check it.

Usage: tools/check_container.py <image>. It checks that the container starts with only the
documented variables (D0.1.1), that a session survives a restart and a new container (D0.1.4), and
that Tiro's program runs in it. Without an authorization that program ends before it asks Claude
anything, and the comment says so (D0.4.6). Uses only the standard library and Docker.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMAGE = "ghcr.io/ichmaster/clio-docs"
TAG = "check"
PASSWORD = "a password for this check"
PUBLIC_URL = "https://docs.example.com:8220"
HOME_URL = "http://192.168.1.10:8220"
# As in docs/DEPLOY.md, but on a free port of this computer.
OVERRIDE = f"""services:
  clio:
    environment:
      CLIO_HOME_URL: {HOME_URL}
    ports:
      - "127.0.0.1:0:8221"
"""


class Container:
    def __init__(self, folder: Path) -> None:
        self._folder = folder
        # Port 0: the system picks a free one.
        self._environment = os.environ | {"CLIO_IMAGE_TAG": TAG, "CLIO_PORT": "0"}
        self.address = ""
        self.home_address = ""

    def compose(self, *arguments: str) -> str:
        command = ["docker", "compose", "--project-name", f"clio-docs-check-{os.getpid()}"]
        return subprocess.run(
            [*command, *arguments],
            cwd=self._folder,
            env=self._environment,
            check=True,
            text=True,
            stdout=subprocess.PIPE,
        ).stdout

    def wait(self) -> None:
        """Wait for /health. The port can be another one after every start."""
        for _ in range(60):
            try:
                self.address = "http://" + self.compose("port", "clio", "8220").strip()
                self.home_address = "http://" + self.compose("port", "clio", "8221").strip()
                if self.request("GET", "/health")[1] == {"status": "ok"}:
                    return
            except (OSError, subprocess.CalledProcessError):
                pass
            time.sleep(0.5)
        print(self.compose("logs"), file=sys.stderr)
        sys.exit("check_container: /health does not answer")

    def request(
        self, method: str, path: str, body: object = None, cookie: str = "", home: bool = False
    ) -> tuple[int, object, str]:
        request = urllib.request.Request(
            (self.home_address if home else self.address) + path,
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={
                "Origin": HOME_URL if home else PUBLIC_URL,
                "Content-Type": "application/json",
                "Cookie": cookie,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                text = response.read()
                cookie = response.headers.get("Set-Cookie", "").split(";")[0]
                return response.status, json.loads(text) if text else None, cookie
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read()), ""


def expect(what: str, actual: object, expected: object) -> None:
    if actual != expected:
        sys.exit(f"check_container: {what}: expected {expected}, got {actual}")
    print(f"check_container: {what}: ok")


def answer(container: Container, cookie: str) -> object:
    """Why Tiro could not answer a new comment."""
    body: dict[str, object] = {"name": "Check", "text": "One paragraph."}
    _, document, _ = container.request("POST", "/api/documents", body, cookie)
    assert isinstance(document, dict)
    path = f"/api/documents/{document['id']}/comments"
    body = {
        "draft_revision": 1,
        "block_index": 1,
        "block_text": "One paragraph.",
        "text": "Shorter.",
    }
    container.request("POST", path, body, cookie)
    for _ in range(120):
        _, found, _ = container.request("GET", path, cookie=cookie)
        assert isinstance(found, dict)
        (comment,) = found["comments"]
        if comment["status"] not in ("waiting", "working"):
            return comment["failure"]
        time.sleep(0.5)
    return f"still {comment['status']}"


def main(image: str) -> None:
    subprocess.run(["docker", "tag", image, f"{IMAGE}:{TAG}"], check=True)
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        shutil.copy(ROOT / "deploy" / "compose.yaml", folder)
        (folder / "compose.override.yaml").write_text(OVERRIDE)
        (folder / "data").mkdir()
        (folder / "data").chmod(0o777)  # the user of this check need not have the id 1000
        password_hash = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--interactive",
                image,
                "python",
                "-m",
                "server.hash_password",
            ],
            input=PASSWORD,
            check=True,
            text=True,
            stdout=subprocess.PIPE,
        ).stdout
        (folder / "clio.env").write_text(f"CLIO_PUBLIC_URL={PUBLIC_URL}\n{password_hash}")

        container = Container(folder)
        try:
            container.compose("up", "--detach")
            container.wait()
            print("check_container: D0.1.1 the container starts and /health answers: ok")
            status, _, cookie = container.request("POST", "/api/login", {"password": PASSWORD})
            expect("signing in", status, 204)
            status, _, home_cookie = container.request(
                "POST", "/api/login", {"password": PASSWORD}, home=True
            )
            expect("D0.1.10 signing in at the home address", status, 204)
            expect("the cookie of the home address", home_cookie.split("=")[0], "clio_session")
            for how in (["restart"], ["up", "--detach", "--force-recreate"]):
                container.compose(*how)
                container.wait()
                status, _, _ = container.request("GET", "/api/session", cookie=cookie)
                expect(f"D0.1.4 the session after `{how[0]}`", status, 200)
            expect(
                "D0.4.6 a comment without authorization", answer(container, cookie), "not_connected"
            )
            expect(
                "no session without the cookie", container.request("GET", "/api/session")[0], 401
            )
        finally:
            # The container's user owns the files, so the container removes them.
            container.compose("exec", "clio", "sh", "-c", "rm -rf /data/*")
            container.compose("down", "--volumes", "--timeout", "5")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: tools/check_container.py <image>")
    main(sys.argv[1])
