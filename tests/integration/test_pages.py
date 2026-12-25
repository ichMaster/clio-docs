from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server.app import create_app
from server.config import Settings
from tests.conftest import PASSWORD, PUBLIC_URL, FakeClock


def test_health_answers(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("address", ["/", "/settings"])
def test_the_pages_are_open_and_allow_only_their_own_files(
    client: TestClient, address: str
) -> None:
    response = client.get(address)
    assert "Clio Docs" in response.text
    policy = response.headers["content-security-policy"]
    assert "default-src 'self'" in policy
    assert "unsafe" not in policy
    assert response.headers["x-content-type-options"] == "nosniff"


def test_the_files_of_the_interface_are_served(client: TestClient) -> None:
    assert client.get("/assets/app.js").status_code == 200
    assert client.get("/assets/missing.js").status_code == 404


@pytest.mark.parametrize("address", ["/docs", "/redoc", "/openapi.json"])
def test_the_api_description_is_switched_off(client: TestClient, address: str) -> None:
    assert client.get(address).status_code == 404


def test_d0_1_4_a_session_survives_a_restart(
    settings: Settings, web_dir: Path, clock: FakeClock
) -> None:
    cookies = {}
    for is_first_start in (True, False):
        app = create_app(settings, web_dir, clock)
        headers = {"Origin": PUBLIC_URL}
        with TestClient(app, base_url=PUBLIC_URL, headers=headers, cookies=cookies) as client:
            if is_first_start:
                client.post("/api/login", json={"password": PASSWORD})
                cookies = dict(client.cookies)
            assert client.get("/api/session").status_code == 200
