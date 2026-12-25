from collections.abc import Callable, Iterator
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server.app import create_app
from server.config import Settings
from server.database import Database
from server.services.passwords import hash_password

PASSWORD = "correct horse battery"
PUBLIC_URL = "https://docs.example.com"
# A cheap hash: the tests check the rules, not the cost.
PASSWORD_HASH = hash_password(PASSWORD, cost=16)


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **time: float) -> None:
        self.now += timedelta(**time)


Browser = Callable[..., TestClient]


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def web_dir(tmp_path: Path) -> Path:
    """A stand-in for the built interface, so the server tests do not need Node."""
    directory = tmp_path / "web"
    (directory / "assets").mkdir(parents=True)
    (directory / "index.html").write_text("<!doctype html><title>Clio Docs</title>")
    (directory / "assets" / "app.js").write_text("export {};")
    return directory


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(PUBLIC_URL, tmp_path / "data", PASSWORD_HASH, tmp_path / "backups")


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    """A new SQLite file made by the migrations."""
    database = Database(tmp_path / "test.db")
    database.migrate()
    yield database
    database.close()


@pytest.fixture
def browser(settings: Settings, web_dir: Path, clock: FakeClock) -> Iterator[Browser]:
    """Open browsers, each with its own cookies and network address, on one running service."""
    app = create_app(settings, web_dir, clock)
    with ExitStack() as stack:
        stack.enter_context(TestClient(app))

        def open_browser(address: str = "100.64.0.1", user_agent: str = "") -> TestClient:
            headers = {"Origin": PUBLIC_URL, "User-Agent": user_agent}
            # Without the context manager: the application is already running.
            return TestClient(app, base_url=PUBLIC_URL, client=(address, 50000), headers=headers)

        yield open_browser


@pytest.fixture
def client(browser: Browser) -> TestClient:
    return browser()


@pytest.fixture
def signed_in(browser: Browser) -> TestClient:
    client = browser()
    assert client.post("/api/login", json={"password": PASSWORD}).status_code == 204
    return client
