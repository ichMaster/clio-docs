from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server.app import create_app


@pytest.fixture
def web_dir(tmp_path: Path) -> Path:
    """A stand-in for the built interface, so the server tests do not need Node."""
    directory = tmp_path / "web"
    (directory / "assets").mkdir(parents=True)
    (directory / "index.html").write_text("<!doctype html><title>Clio Docs</title>")
    (directory / "assets" / "app.js").write_text("export {};")
    return directory


@pytest.fixture
def client(web_dir: Path) -> Iterator[TestClient]:
    with TestClient(create_app(web_dir)) as test_client:
        yield test_client
