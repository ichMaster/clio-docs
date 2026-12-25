"""The second address, `CLIO_HOME_URL`: HTTP inside the home network, on a port of its own."""

from collections.abc import Iterator
from dataclasses import replace
from http.cookies import SimpleCookie
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server.app import create_app
from server.config import Settings
from tests.conftest import PASSWORD, PUBLIC_URL, FakeClock

HOME_URL = "http://192.168.1.10:8220"
HOME_PORT = 8221  # inside the container; the server publishes it as port 8220 of its home address


def open_browser(app: FastAPI, address: str) -> TestClient:
    # The base URL gives the port on which the request arrives, not the one in the browser.
    base_url = f"http://192.168.1.10:{HOME_PORT}" if address == HOME_URL else PUBLIC_URL
    return TestClient(app, base_url=base_url, headers={"Origin": address})


@pytest.fixture
def app(settings: Settings, web_dir: Path, clock: FakeClock) -> Iterator[FastAPI]:
    app = create_app(replace(settings, home_url=HOME_URL), web_dir, clock, home_port=HOME_PORT)
    with TestClient(app):
        yield app


def test_d0_1_10_signing_in_at_the_home_address(app: FastAPI) -> None:
    home = open_browser(app, HOME_URL)
    response = home.post("/api/login", json={"password": PASSWORD})
    assert response.status_code == 204
    cookies = SimpleCookie(response.headers["set-cookie"])
    # A browser drops a cookie that is `Secure` or has the `__Host-` prefix without HTTPS.
    assert list(cookies) == ["clio_session"]
    assert not cookies["clio_session"]["secure"]
    assert cookies["clio_session"]["httponly"]
    assert cookies["clio_session"]["samesite"] == "lax"
    assert home.get("/api/session").status_code == 200

    response = home.post("/api/logout")
    assert response.headers["set-cookie"].startswith("clio_session=")
    assert home.get("/api/session").status_code == 401


def test_an_agent_gets_the_public_address_also_here(app: FastAPI) -> None:
    # The MCP server refuses requests for the home address.
    home = open_browser(app, HOME_URL)
    home.post("/api/login", json={"password": PASSWORD})
    created = home.post("/api/agent-tokens", json={"name": "Claude Code"}).json()
    assert created["mcp_address"] == f"{PUBLIC_URL}/mcp"


def test_d0_1_10_the_public_address_still_needs_https(app: FastAPI) -> None:
    response = open_browser(app, PUBLIC_URL).post("/api/login", json={"password": PASSWORD})
    cookie = SimpleCookie(response.headers["set-cookie"])["__Host-clio_session"]
    assert cookie["secure"]


def test_d0_1_10_a_cookie_of_one_address_is_not_accepted_at_the_other(app: FastAPI) -> None:
    home, public = open_browser(app, HOME_URL), open_browser(app, PUBLIC_URL)
    for browser, other in ((home, public), (public, home)):
        browser.post("/api/login", json={"password": PASSWORD})
        value = next(iter(browser.cookies.values()))
        # Under both names, because someone who read the value can choose the name.
        header = f"clio_session={value}; __Host-clio_session={value}"
        other.cookies.clear()
        assert browser.get("/api/session").status_code == 200
        assert other.get("/api/session", headers={"Cookie": header}).status_code == 401


@pytest.mark.parametrize(
    ("address", "origin"), [(HOME_URL, PUBLIC_URL), (PUBLIC_URL, HOME_URL), (HOME_URL, "null")]
)
def test_d0_1_10_each_address_accepts_only_its_own_origin(
    app: FastAPI, address: str, origin: str
) -> None:
    response = open_browser(app, address).post(
        "/api/login", json={"password": PASSWORD}, headers={"Origin": origin}
    )
    assert (response.status_code, response.json()) == (403, {"code": "wrong_origin"})


def test_without_a_home_address_its_port_is_not_special(
    settings: Settings, web_dir: Path, clock: FakeClock
) -> None:
    with TestClient(create_app(settings, web_dir, clock, home_port=HOME_PORT)) as client:
        app = client.app
        assert isinstance(app, FastAPI)
        response = open_browser(app, HOME_URL).post("/api/login", json={"password": PASSWORD})
        assert response.status_code == 403
