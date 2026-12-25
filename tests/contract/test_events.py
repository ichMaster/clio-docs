"""The event stream (ACCESS.md §Events): names and ids, never a text."""

import json
from collections.abc import Callable, Iterator

import httpx2
import pytest

import server.api.events as stream
from tests.agent import Agent
from tests.conftest import PASSWORD, Connect

SECRET = "a private text"
TEXT = f"# Plan\n\nThis is {SECRET}.\n"
Next = Callable[[], tuple[str, dict]]


@pytest.fixture
def events(user: httpx2.Client) -> Iterator[Next]:
    """Reads one event after the other. The first one is `ready`."""
    with user.stream("GET", "/api/events", timeout=10) as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.headers["cache-control"] == "no-store"
        lines = response.iter_lines()

        def read() -> tuple[str, dict]:
            fields = {}
            for line in lines:
                assert SECRET not in line
                if line:
                    name, _, value = line.partition(":")
                    fields[name] = value.strip()
                elif "event" in fields:
                    return fields["event"], json.loads(fields["data"])
            raise EOFError

        assert read() == ("ready", {})
        yield read


@pytest.fixture
def agent(connect: Connect) -> Agent:
    return connect("Agent")


def test_every_change_sends_its_event(user: httpx2.Client, agent: Agent, events: Next) -> None:
    document = user.post("/api/documents", json={"name": SECRET, "text": TEXT}).json()
    number = document["id"]
    first = ("document.changed", {"document_id": number, "draft_revision": 1})
    assert [events(), events()] == [first, ("tree.changed", {})]

    place = {"draft_revision": 1, "block_index": 2, "block_text": TEXT.split("\n\n")[1].strip()}
    body = {**place, "text": SECRET}
    comment = user.post(f"/api/documents/{number}/comments", json=body).json()["id"]
    comment_changed = ("comment.changed", {"document_id": number, "comment_id": comment})
    assert events() == comment_changed
    agent.call("reply_to_comment", comment_id=comment, text=SECRET)
    assert events() == comment_changed

    proposal = agent.call(
        "create_proposal",
        document_id=number,
        base_version_id=document["current_version_id"],
        changes=[{"action": "replace", "block": 2, "text": f"Now {SECRET}."}],
        comment_id=comment,
    )["id"]
    proposal_changed = ("proposal.changed", {"document_id": number, "proposal_id": proposal})
    assert [events(), events()] == [comment_changed, proposal_changed]

    draft = {"text": f"{TEXT}\nMore.\n", "draft_revision": 1}
    user.put(f"/api/documents/{number}/draft", json=draft)
    assert events() == ("document.changed", {"document_id": number, "draft_revision": 2})

    user.post(f"/api/proposals/{proposal}/accept", json={"draft_revision": 2})
    assert {json.dumps(events()) for _ in range(4)} == {
        json.dumps(event)
        for event in (
            proposal_changed,
            comment_changed,
            ("document.changed", {"document_id": number, "draft_revision": 2}),
            ("document.changed", {"document_id": number, "draft_revision": 3}),
        )
    }

    user.patch(f"/api/documents/{number}", json={"name": "Other"})
    assert events() == ("tree.changed", {})


def test_a_refused_request_sends_nothing(user: httpx2.Client, events: Next) -> None:
    document = user.post("/api/documents", json={"name": "Plan", "text": "one"}).json()
    assert [events()[0], events()[0]] == ["document.changed", "tree.changed"]
    old = {"text": "two", "draft_revision": 9}
    assert user.put(f"/api/documents/{document['id']}/draft", json=old).status_code == 409
    assert user.post("/api/folders", json={"name": "Notes", "parent_id": 99}).status_code == 404
    user.post("/api/folders", json={"name": "Notes"})
    assert events() == ("tree.changed", {})


def test_an_ended_session_gets_no_more_events(
    user: httpx2.Client, events: Next, address: str
) -> None:
    with httpx2.Client(base_url=address, headers={"Origin": address}) as other:
        other.post("/api/login", json={"password": PASSWORD})
        for device in other.get("/api/sessions").json():
            if not device["current"]:
                other.delete(f"/api/sessions/{device['id']}")
        other.post("/api/folders", json={"name": "Notes"})
    with pytest.raises(EOFError):
        events()
    assert user.get("/api/events").status_code == 401


def test_a_new_session_does_not_give_an_ended_one_its_events_back(
    user: httpx2.Client, events: Next, address: str
) -> None:
    with httpx2.Client(base_url=address, headers={"Origin": address}) as other:
        other.post("/api/login", json={"password": PASSWORD})
        other.post("/api/logout-all")
        other.post("/api/login", json={"password": PASSWORD})
        other.post("/api/folders", json={"name": "Notes"})
    with pytest.raises(EOFError):
        events()


def test_a_quiet_stream_shows_that_it_is_alive(
    user: httpx2.Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(stream, "HEARTBEAT", 0.05)
    with user.stream("GET", "/api/events", timeout=10) as response:
        lines = response.iter_lines()
        assert [next(lines) for _ in range(8)][4:] == [":", "", ":", ""]
