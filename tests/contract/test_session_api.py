"""The contract of the session addresses in ACCESS.md: fields, status codes, codes, the cookie."""

import logging
import re
from http.cookies import SimpleCookie

import pytest
from fastapi import FastAPI
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient

from tests.conftest import PASSWORD, PUBLIC_URL, Browser, FakeClock


def api_addresses(client: TestClient) -> list[tuple[str, str]]:
    """Every method and address under /api/ except the sign-in, from the application itself."""
    app = client.app
    assert isinstance(app, FastAPI)
    addresses = [
        (method, re.sub(r"\{\w+\}", "1", route.path))
        for route in iter_route_contexts(app.routes)
        if route.path and route.path.startswith("/api/")
        for method in sorted(route.methods or ())
    ]
    addresses.remove(("POST", "/api/login"))
    return addresses


def test_d0_1_2_every_api_address_needs_a_session(client: TestClient) -> None:
    addresses = api_addresses(client)
    assert {("GET", "/api/session"), ("DELETE", "/api/sessions/1")} <= set(addresses)
    for method, path in [*addresses, ("GET", "/api/unknown"), ("POST", "/api/login/")]:
        response = client.request(method, path)
        assert (response.status_code, response.json()) == (401, {"code": "not_signed_in"}), path


def test_a_made_up_cookie_is_not_a_session(client: TestClient) -> None:
    client.cookies.set("__Host-clio_session", "made-up", domain="docs.example.com")
    assert client.get("/api/session").status_code == 401


@pytest.mark.parametrize("origin", [None, "https://evil.example", "null", f"{PUBLIC_URL}:8443"])
def test_d0_1_5_a_change_needs_the_origin_of_the_service(
    signed_in: TestClient, origin: str | None
) -> None:
    del signed_in.headers["Origin"]
    headers = {} if origin is None else {"Origin": origin}
    changes = [address for address in api_addresses(signed_in) if address[0] != "GET"]
    assert len(changes) >= 3
    for method, path in [*changes, ("POST", "/api/login")]:
        response = signed_in.request(method, path, headers=headers)
        assert (response.status_code, response.json()) == (403, {"code": "wrong_origin"}), path
    # Nothing was changed, and reading does not need the header.
    assert len(signed_in.get("/api/sessions").json()) == 1


def test_the_cookie_is_closed_to_scripts_and_other_sites(client: TestClient) -> None:
    response = client.post("/api/login", json={"password": PASSWORD})
    assert response.status_code == 204
    cookie = SimpleCookie(response.headers["set-cookie"])["__Host-clio_session"]
    assert cookie["httponly"] and cookie["secure"]
    assert cookie["samesite"] == "lax"
    assert cookie["path"] == "/"
    assert cookie["domain"] == ""
    assert int(cookie["max-age"]) == 30 * 24 * 60 * 60


def test_the_cookie_is_renewed_while_the_device_is_used(
    signed_in: TestClient, clock: FakeClock
) -> None:
    assert "set-cookie" not in signed_in.get("/api/session").headers
    clock.advance(minutes=1)
    assert "max-age=2592000" in signed_in.get("/api/session").headers["set-cookie"].lower()


def test_d0_1_3_wrong_passwords_delay_only_their_own_address(browser: Browser) -> None:
    home, other = browser("100.64.0.1"), browser("100.64.0.2")
    for _ in range(5):
        response = home.post("/api/login", json={"password": "wrong"})
        assert (response.status_code, response.json()) == (401, {"code": "wrong_password"})
        assert "set-cookie" not in response.headers
    response = home.post("/api/login", json={"password": PASSWORD})
    assert response.status_code == 429
    assert response.json() == {"code": "too_many_attempts", "retry_after": 60}
    assert other.post("/api/login", json={"password": PASSWORD}).status_code == 204


@pytest.mark.parametrize(
    "body", ['{"password": 1}', "{}", "{", '{"password": "' + "x" * 1001 + '"}']
)
def test_a_malformed_request_gets_a_code_and_is_not_repeated(client: TestClient, body: str) -> None:
    response = client.post("/api/login", content=body, headers={"Content-Type": "application/json"})
    assert (response.status_code, response.json()) == (422, {"code": "invalid_request"})


def test_the_list_of_devices(browser: Browser, clock: FakeClock) -> None:
    phone = browser(user_agent="iPhone Safari/604.1")
    phone.post("/api/login", json={"password": PASSWORD})
    clock.advance(minutes=10)
    computer = browser(user_agent="Macintosh Safari/605.1")
    computer.post("/api/login", json={"password": PASSWORD})
    assert computer.get("/api/session").json() == {"valid": True}
    assert computer.get("/api/sessions").json() == [
        {
            "id": 2,
            "device_name": "Mac, Safari",
            "created_at": "2027-01-01T12:10:00Z",
            "last_used_at": "2027-01-01T12:10:00Z",
            "current": True,
        },
        {
            "id": 1,
            "device_name": "iPhone, Safari",
            "created_at": "2027-01-01T12:00:00Z",
            "last_used_at": "2027-01-01T12:00:00Z",
            "current": False,
        },
    ]


def test_d0_1_4_a_session_that_was_ended_stops_working(browser: Browser, clock: FakeClock) -> None:
    devices = [browser() for _ in range(4)]
    for device in devices:
        device.post("/api/login", json={"password": PASSWORD})
    old_cookie = dict(devices[0].cookies)
    clock.advance(minutes=5)  # the cookie would be renewed now; signing out must win

    response = devices[0].post("/api/logout")
    assert response.status_code == 204
    assert "max-age=0" in response.headers["set-cookie"].lower()
    assert devices[0].get("/api/session").status_code == 401
    # The value of the cookie is worthless even if someone kept it.
    header = "; ".join(f"{name}={value}" for name, value in old_cookie.items())
    assert devices[0].get("/api/session", headers={"Cookie": header}).status_code == 401

    assert devices[1].delete("/api/sessions/3").status_code == 204
    assert devices[2].get("/api/session").status_code == 401
    missing = devices[1].delete("/api/sessions/3")
    assert (missing.status_code, missing.json()) == (404, {"code": "not_found"})

    assert devices[1].post("/api/logout-all").status_code == 204
    assert [device.get("/api/session").status_code for device in devices] == [401] * 4


def test_unknown_addresses_and_methods(signed_in: TestClient) -> None:
    unknown = signed_in.get("/api/unknown")
    assert (unknown.status_code, unknown.json()) == (404, {"code": "not_found"})
    method = signed_in.put("/api/login")
    assert (method.status_code, method.json()) == (405, {"code": "method_not_allowed"})


def test_the_password_is_not_logged(
    client: TestClient, caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    caplog.set_level(logging.DEBUG)
    client.post("/api/login", json={"password": PASSWORD})
    client.post("/api/login", json={"password": "wrong but private"})
    output = caplog.text + "".join(capfd.readouterr())
    assert PASSWORD not in output
    assert "wrong but private" not in output
