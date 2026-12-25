import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Thread

import httpx2
import pytest
import uvicorn
from fastapi.testclient import TestClient

from server.app import Tiro, create_app
from server.config import Settings
from server.database import Database
from server.listening import Server, open_port
from server.services.anchors import block_texts
from server.services.changes import Change
from server.services.comments import CommentItem, Comments, Place
from server.services.library import Library
from server.services.passwords import hash_password
from server.services.proposals import Proposals
from server.services.runs import Runs
from server.services.texts import Texts
from server.services.versions import DocumentText
from server.tiro.queue import LIMIT, Answer
from tests.agent import Agent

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


@dataclass(frozen=True)
class Services:
    database: Database
    library: Library
    texts: Texts
    comments: Comments
    proposals: Proposals
    runs: Runs

    def comment(self, document_id: int, block: int, text: str = "Shorter.") -> int:
        """The user's comment on a block of the draft."""
        document = self.texts.get(document_id)
        block_text = block_texts(document.text)[block - 1]
        place = Place(document.draft_revision, block, block_text)
        return self.comments.create(document_id, place, text)

    def propose(
        self,
        document_id: int,
        *changes: Change,
        comment_id: int | None = None,
        agent: str = "Agent",
        base: int | None = None,
        run_id: int | None = None,
    ) -> int:
        base = base or self.texts.get(document_id).current_version_id
        return self.proposals.create(
            agent, document_id, base, changes, comment_id, "A note", run_id
        )

    def accept(self, proposal_id: int) -> DocumentText:
        revision = self.proposals.review(proposal_id).draft_revision
        return self.proposals.accept(proposal_id, revision)

    def item(self, document_id: int, comment_id: int) -> CommentItem:
        comments = self.comments.list(document_id, "all").comments
        return next(comment for comment in comments if comment.id == comment_id)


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
def services(database: Database, clock: FakeClock) -> Services:
    parts = (kind(database, clock) for kind in (Library, Texts, Comments, Proposals, Runs))
    return Services(database, *parts)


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


@contextmanager
def serve(
    settings: Settings,
    web_dir: Path,
    clock: FakeClock,
    answer: Answer | None = None,
    limit: float = LIMIT,
) -> Iterator[str]:
    """The service on a port of its own, with Tiro if there is an `answer`."""
    port = open_port("127.0.0.1", 0)
    number = port.getsockname()[1]
    address = f"http://127.0.0.1:{number}"
    tiro = Tiro(answer, number, limit) if answer else None
    app = create_app(replace(settings, public_url=address), web_dir, clock, tiro=tiro)
    config = uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=5)
    server = Server(config, app.state.stopping)
    thread = Thread(target=server.run, kwargs={"sockets": [port]})
    thread.start()
    while not server.started and thread.is_alive():
        time.sleep(0.01)
    try:
        yield address
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        assert not thread.is_alive()


@contextmanager
def signed_in_user(address: str) -> Iterator[httpx2.Client]:
    with httpx2.Client(base_url=address, headers={"Origin": address}) as client:
        assert client.post("/api/login", json={"password": PASSWORD}).status_code == 204
        yield client


@pytest.fixture
def address(settings: Settings, web_dir: Path, clock: FakeClock) -> Iterator[str]:
    """The service on a port of its own, for what a test client cannot do: streams and MCP."""
    with serve(settings, web_dir, clock) as address:
        yield address


@pytest.fixture
def user(address: str) -> Iterator[httpx2.Client]:
    """The signed-in user of the service at `address`."""
    with signed_in_user(address) as client:
        yield client


Connect = Callable[[str], Agent]


@pytest.fixture
def connect(user: httpx2.Client, address: str) -> Connect:
    """Connect an agent that got its token in Settings."""

    def create(name: str) -> Agent:
        return Agent(address, user.post("/api/agent-tokens", json={"name": name}).json()["token"])

    return create


@pytest.fixture
def client(browser: Browser) -> TestClient:
    return browser()


@pytest.fixture
def signed_in(browser: Browser) -> TestClient:
    client = browser()
    assert client.post("/api/login", json={"password": PASSWORD}).status_code == 204
    return client
