import pytest
from fastapi.testclient import TestClient


def test_health_answers(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_the_page_and_its_files_are_served(client: TestClient) -> None:
    assert "Clio Docs" in client.get("/").text
    assert client.get("/assets/app.js").status_code == 200


@pytest.mark.parametrize("address", ["/docs", "/redoc", "/openapi.json"])
def test_the_api_description_is_switched_off(client: TestClient, address: str) -> None:
    assert client.get(address).status_code == 404
