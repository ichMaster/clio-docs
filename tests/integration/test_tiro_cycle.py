"""The main cycle with Tiro: the real queue and the real MCP server, with the test agent."""

import asyncio
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from socket import socket
from urllib.parse import urlsplit

import httpx2
import pytest

from server.config import Settings
from server.tiro.queue import Job
from tests.conftest import Connect, FakeClock, serve, signed_in_user
from tests.tiro import scripted_tiro

TEXT = "# Trip\n\nWe leave at nine, or maybe at ten, who knows.\n\n- tent\n- stove\n"
BLOCK = "We leave at nine, or maybe at ten, who knows."


class Tiro:
    """The test agent, and the jobs that it got."""

    def __init__(self) -> None:
        self.jobs: list[Job] = []

    async def __call__(self, job: Job) -> None:
        self.jobs.append(job)
        await scripted_tiro(job)


@pytest.fixture
def tiro() -> Tiro:
    return Tiro()


@pytest.fixture
def address(settings: Settings, web_dir: Path, clock: FakeClock, tiro: Tiro) -> Iterator[str]:
    with serve(settings, web_dir, clock, tiro) as address:
        yield address


@pytest.fixture
def document(user: httpx2.Client) -> int:
    return user.post("/api/documents", json={"name": "Trip", "text": TEXT}).json()["id"]


def comment(user: httpx2.Client, document: int, text: str) -> int:
    place = {"draft_revision": 1, "block_index": 2, "block_text": BLOCK}
    answer = user.post(f"/api/documents/{document}/comments", json={**place, "text": text})
    return answer.json()["id"]


def read(user: httpx2.Client, document: int, comment: int) -> dict:
    comments = user.get(f"/api/documents/{document}/comments?state=all").json()["comments"]
    return next(item for item in comments if item["id"] == comment)


def until(condition: Callable[[], object]) -> None:
    end = time.monotonic() + 15
    while not condition():
        assert time.monotonic() < end, "nothing happened"
        time.sleep(0.01)


def test_d0_4_1_a_comment_gets_a_proposal_while_the_user_writes(
    user: httpx2.Client, document: int
) -> None:
    item = comment(user, document, "propose: We leave at ten.")
    # The user goes on typing in another block.
    draft = {"text": TEXT.replace("- stove", "- small stove"), "draft_revision": 1}
    assert user.put(f"/api/documents/{document}/draft", json=draft).status_code == 200
    until(lambda: read(user, document, item)["status"] == "ready")
    (proposal,) = read(user, document, item)["proposals"]
    assert (proposal["agent_name"], proposal["note"]) == ("Tiro", "As you asked.")
    accept = {"draft_revision": 2}
    after = user.post(f"/api/proposals/{proposal['id']}/accept", json=accept).json()
    assert after["text"] == "# Trip\n\nWe leave at ten.\n\n- tent\n- small stove\n"
    versions = user.get(f"/api/documents/{document}/versions").json()
    assert (versions[0]["author_type"], versions[0]["author_name"]) == ("agent", "Tiro")


def test_d0_4_1_a_question_gets_a_reply_and_the_thread_goes_on(
    user: httpx2.Client, document: int, tiro: Tiro
) -> None:
    item = comment(user, document, "reply: Nine or ten?")
    until(lambda: read(user, document, item)["status"] == "replied")
    user.post(f"/api/comments/{item}/replies", json={"text": "propose: We leave at ten."})
    until(lambda: read(user, document, item)["proposals"])
    until(lambda: read(user, document, item)["status"] == "ready")
    # Tiro's own reply has started nothing.
    assert [job.comment_id for job in tiro.jobs] == [item, item]


def test_d0_4_5_a_failure_and_another_attempt(user: httpx2.Client, document: int) -> None:
    item = comment(user, document, "nothing")
    until(lambda: read(user, document, item)["status"] == "failed")
    assert read(user, document, item)["failure"] == "no_answer"
    assert user.post(f"/api/comments/{item}/retry").status_code == 204
    until(lambda: read(user, document, item)["status"] == "failed")
    assert user.post("/api/comments/999/retry").status_code == 404


def test_d0_4_6_without_authorization_everything_else_works(
    user: httpx2.Client, document: int, connect: Connect
) -> None:
    item = comment(user, document, "fail: not_connected")
    until(lambda: read(user, document, item)["failure"] == "not_connected")
    assert user.get("/api/session").json() == {"valid": True, "tiro": "not_connected"}

    draft = {"text": TEXT + "\nMore.\n", "draft_revision": 1}
    body = {"reason": "saved", "draft": draft}
    assert user.post(f"/api/documents/{document}/versions", json=body).status_code < 300
    agent = connect("Claude Code")
    version = agent.call("read_document", document_id=document)["version_id"]
    changes = [{"action": "replace", "block": 2, "text": "We leave at ten."}]
    agent.call(
        "create_proposal",
        document_id=document,
        base_version_id=version,
        changes=changes,
        comment_id=item,
    )
    assert read(user, document, item)["status"] == "ready"

    limit = comment_on_last(user, document, "fail: usage_limit")
    until(lambda: read(user, document, limit)["failure"] == "usage_limit")
    assert user.get("/api/session").json()["tiro"] == "usage_limit"
    works = comment_on_last(user, document, "reply: Yes.")
    until(lambda: read(user, document, works)["status"] == "replied")
    until(lambda: user.get("/api/session").json()["tiro"] == "connected")


def comment_on_last(user: httpx2.Client, document: int, text: str) -> int:
    revision = user.get(f"/api/documents/{document}").json()["draft_revision"]
    place = {"draft_revision": revision, "block_index": 4, "block_text": "More."}
    answer = user.post(f"/api/documents/{document}/comments", json={**place, "text": text})
    return answer.json()["id"]


def test_d0_4_7_the_token_of_a_finished_run_gets_401(
    user: httpx2.Client, document: int, tiro: Tiro, address: str
) -> None:
    def status(token: str) -> int:
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
        }
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        return httpx2.post(f"{address}/mcp", headers=headers, json=body).status_code

    item = comment(user, document, "Take your time.")
    until(lambda: tiro.jobs)
    token = tiro.jobs[0].token
    assert status(token) == 200
    headers = {"Authorization": f"Bearer {token}"}
    assert httpx2.get(f"{address}/api/tree", headers=headers).status_code == 401
    user.post(f"/api/comments/{item}/close")
    until(lambda: status(token) == 401)


def test_d0_4_8_both_proposals_are_shown_and_one_is_accepted(
    user: httpx2.Client, document: int, connect: Connect
) -> None:
    item = comment(user, document, "propose: We leave at ten.")
    until(lambda: read(user, document, item)["status"] == "ready")
    agent = connect("Claude Code")
    version = agent.call("read_document", document_id=document)["version_id"]
    changes = [{"action": "replace", "block": 2, "text": "We leave at nine."}]
    other = agent.call(
        "create_proposal",
        document_id=document,
        base_version_id=version,
        changes=changes,
        comment_id=item,
    )["id"]
    proposals = read(user, document, item)["proposals"]
    assert [(p["agent_name"], p["state"]) for p in proposals] == [
        ("Tiro", "pending"),
        ("Claude Code", "pending"),
    ]
    user.post(f"/api/proposals/{other}/accept", json={"draft_revision": 1})
    proposals = read(user, document, item)["proposals"]
    assert [(p["state"], p["reject_reason"]) for p in proposals] == [
        ("rejected", "another_accepted"),
        ("accepted", None),
    ]


@pytest.mark.parametrize("has_answered", [False, True])
def test_d0_4_4_after_a_restart_the_comment_gets_one_answer(
    settings: Settings, web_dir: Path, clock: FakeClock, has_answered: bool
) -> None:
    begun: list[Job] = []

    async def interrupted(job: Job) -> None:
        if has_answered:
            await scripted_tiro(job)
        begun.append(job)
        await asyncio.Event().wait()

    with serve(settings, web_dir, clock, interrupted) as address, signed_in_user(address) as user:
        document = user.post("/api/documents", json={"name": "Trip", "text": TEXT}).json()["id"]
        item = comment(user, document, "propose: We leave at ten.")
        until(lambda: begun)

    after = Tiro()
    with serve(settings, web_dir, clock, after) as address, signed_in_user(address) as user:
        other = comment(user, document, "reply: Yes.")
        until(lambda: read(user, document, other)["status"] == "replied")
        assert len(read(user, document, item)["proposals"]) == 1
        assert read(user, document, item)["status"] == "ready"
        answered = [other] if has_answered else [item, other]
        assert [job.comment_id for job in after.jobs] == answered
        headers = {"Authorization": f"Bearer {begun[0].token}"}
        assert httpx2.post(f"{address}/mcp", headers=headers, json={}).status_code == 401


def test_d0_4_4_stopping_during_an_open_request_loses_no_run(
    settings: Settings, web_dir: Path, clock: FakeClock
) -> None:
    """The server refuses new connections at once, but waits for a request that is still open."""
    begun: list[Job] = []

    async def slow(job: Job) -> None:
        begun.append(job)
        await asyncio.sleep(0.5)
        await scripted_tiro(job)

    with (
        socket() as phone,
        serve(settings, web_dir, clock, slow) as address,
        signed_in_user(address) as user,
    ):
        document = user.post("/api/documents", json={"name": "Trip", "text": TEXT}).json()["id"]
        items = [comment(user, document, "reply: Yes.") for _ in range(3)]
        until(lambda: begun)
        place = urlsplit(address)
        assert place.hostname and place.port
        phone.connect((place.hostname, place.port))
        head = f"POST /api/login HTTP/1.1\r\nHost: {place.netloc}\r\nOrigin: {address}\r\n"
        phone.sendall(f"{head}Content-Length: 1000\r\n\r\n{{".encode())
        time.sleep(0.1)

    with serve(settings, web_dir, clock, scripted_tiro) as address, signed_in_user(address) as user:
        for item in items:
            until(lambda item=item: read(user, document, item)["status"] == "replied")
            assert len(read(user, document, item)["replies"]) == 1


def test_a_new_proposal_for_one_that_is_out_of_date(user: httpx2.Client, document: int) -> None:
    item = comment(user, document, "propose: We leave at ten.")
    until(lambda: read(user, document, item)["status"] == "ready")
    (proposal,) = read(user, document, item)["proposals"]
    assert user.post(f"/api/proposals/{proposal['id']}/redo").json()["code"] == "document_changed"
    draft = {"text": TEXT.replace("who knows", "nobody knows"), "draft_revision": 1}
    user.put(f"/api/documents/{document}/draft", json=draft)
    assert user.post(f"/api/proposals/{proposal['id']}/redo").status_code == 204
    until(lambda: read(user, document, item)["status"] == "ready")
    first, second = read(user, document, item)["proposals"]
    assert (first["reject_reason"], second["state"]) == ("out_of_date", "pending")
