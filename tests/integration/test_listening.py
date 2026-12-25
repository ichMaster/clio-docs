"""The real process with its two ports: one for the reverse proxy, one for the home network."""

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import httpx2
import pytest

from server.listening import open_port
from tests.conftest import PASSWORD, PASSWORD_HASH, PUBLIC_URL

ROOT = Path(__file__).resolve().parent.parent.parent
HOME_URL = "http://192.168.1.10:8220"
START = """
import sys
import server.__main__ as main
from pathlib import Path
main.WEB_DIR = Path(sys.argv.pop(1))
main.main()
"""


def free_ports() -> tuple[int, int]:
    with (
        socket.create_server(("127.0.0.1", 0)) as one,
        socket.create_server(("127.0.0.1", 0)) as two,
    ):
        return one.getsockname()[1], two.getsockname()[1]


def request(port: int, path: str, forwarded_for: str = "", **options: str) -> tuple[int, object]:
    body = json.dumps({"password": options["password"]}).encode() if options else None
    headers = {"Origin": options.get("origin", ""), "Content-Type": "application/json"}
    if forwarded_for:
        headers["X-Forwarded-For"] = forwarded_for
    address = f"http://127.0.0.1:{port}{path}"
    try:
        with urllib.request.urlopen(
            urllib.request.Request(address, data=body, headers=headers), timeout=10
        ) as response:
            return response.status, json.loads(response.read() or "null")
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


@dataclass
class Service:
    process: subprocess.Popen
    ports: tuple[int, int]


@pytest.fixture
def service(tmp_path: Path, web_dir: Path) -> Iterator[Service]:
    port, home_port = free_ports()
    process = subprocess.Popen(
        [sys.executable, "-c", START, str(web_dir), "--behind-proxy"]
        + ["--port", str(port), "--home-port", str(home_port)],
        cwd=ROOT,
        env={
            "PATH": os.environ["PATH"],
            "CLIO_PUBLIC_URL": PUBLIC_URL,
            "CLIO_HOME_URL": HOME_URL,
            "CLIO_DATA_DIR": str(tmp_path / "data"),
            "CLIO_PASSWORD_HASH": PASSWORD_HASH,
        },
        stderr=subprocess.PIPE,
        text=True,
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and process.poll() is None:
        try:
            socket.create_connection(("127.0.0.1", home_port), timeout=1).close()
            break
        except OSError:
            time.sleep(0.05)
    yield Service(process, (port, home_port))
    process.terminate()
    _, errors = process.communicate(timeout=10)
    assert "Traceback" not in errors


@pytest.fixture
def ports(service: Service) -> tuple[int, int]:
    return service.ports


def test_d0_1_10_both_ports_answer(ports: tuple[int, int]) -> None:
    assert [request(port, "/health") for port in ports] == [(200, {"status": "ok"})] * 2


def test_d0_1_10_only_the_proxy_can_name_the_address_of_a_device(ports: tuple[int, int]) -> None:
    port, home_port = ports

    def sign_in(number: int, port: int, origin: str, password: str) -> int:
        return request(port, "/api/login", f"100.64.0.{number}", origin=origin, password=password)[
            0
        ]

    # Behind the proxy, five devices with one wrong password each: nobody has to wait.
    answers = [sign_in(number, port, PUBLIC_URL, "wrong") for number in range(5)]
    assert answers == [401] * 5
    assert sign_in(5, port, PUBLIC_URL, PASSWORD) == 204
    # In the home network the header is written by the device itself, so it does not count.
    answers = [sign_in(number, home_port, HOME_URL, "wrong") for number in range(6)]
    assert answers == [401] * 5 + [429]


def test_small_answers_are_sent_at_once() -> None:
    """An event is a few bytes. Without this it could wait for the answer to the one before."""

    async def option() -> int:
        connected = asyncio.get_running_loop().create_future()
        port = open_port("127.0.0.1", 0)
        server = await asyncio.start_server(
            lambda _reader, writer: connected.set_result(writer), sock=port
        )
        async with server:
            _, client = await asyncio.open_connection(*port.getsockname())
            accepted = (await connected).get_extra_info("socket")
            value = accepted.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY)
            (await connected).close()
            client.close()
        return value

    assert asyncio.run(option()) != 0


def test_the_service_stops_while_a_browser_listens(service: Service) -> None:
    # On the home port the cookie is not `Secure`, so it can be sent without HTTPS.
    address = f"http://127.0.0.1:{service.ports[1]}"
    headers = {"Origin": HOME_URL}
    with httpx2.Client(base_url=address, headers=headers, timeout=10) as client:
        assert client.post("/api/login", json={"password": PASSWORD}).status_code == 204
        with client.stream("GET", "/api/events") as response:
            lines = response.iter_lines()
            assert next(lines).startswith("retry:")
            start = time.monotonic()
            service.process.terminate()
            assert "event: ready" in list(lines)
    service.process.wait(timeout=10)
    assert time.monotonic() - start < 5
