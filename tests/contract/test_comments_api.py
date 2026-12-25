"""REST addresses of comments, proposals and agent tokens (ACCESS.md §Comments and proposals)."""

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from server.config import Settings
from server.database import Database
from server.services.changes import Change
from server.services.proposals import Proposals
from tests.conftest import PUBLIC_URL, FakeClock

Propose = Callable[[dict, str, int], int]

TEXT = "# Plan\n\nThe first paragraph.\n\nThe end.\n"


@pytest.fixture
def document(signed_in: TestClient) -> dict:
    return signed_in.post("/api/documents", json={"name": "Plan", "text": TEXT}).json()


def comment(client: TestClient, document: dict, block: int = 2, **fields: object) -> dict:
    texts = {1: "# Plan", 2: "The first paragraph.", 3: "The end."}
    body = {
        "draft_revision": 1,
        "block_index": block,
        "block_text": texts[block],
        "text": "Shorter.",
        **fields,
    }
    return client.post(f"/api/documents/{document['id']}/comments", json=body).json()


@pytest.fixture
def propose(settings: Settings, clock: FakeClock) -> Iterator[Propose]:
    """What an agent does through `/mcp`; see test_mcp.py."""
    database = Database(settings.data_dir / "clio.db")

    def create(document: dict, text: str, comment_id: int) -> int:
        changes = [Change("replace", 2, text)]
        base = document["current_version_id"]
        note = "Shorter now."
        return Proposals(database, clock).create(
            "Agent", document["id"], base, changes, comment_id, note
        )

    yield create
    database.close()


def test_the_comment_record(signed_in: TestClient, document: dict, propose: Propose) -> None:
    address = f"/api/documents/{document['id']}/comments"
    created = comment(signed_in, document, text="  Shorter.\n")
    reply = signed_in.post(f"/api/comments/{created['id']}/replies", json={"text": "Please."})
    assert reply.status_code == 201
    proposal = propose(document, "First.", created["id"])
    author = {"author_type": "user", "author_name": None, "created_at": "2027-01-01T12:00:00Z"}
    assert signed_in.get(address).json() == {
        "draft_revision": 1,
        "comments": [
            {
                "id": created["id"],
                "text": "Shorter.",
                **author,
                "state": "open",
                "close_reason": None,
                "closed_at": None,
                "status": "ready",
                "failure": None,
                "block_index": 2,
                "block_text": "The first paragraph.",
                "replies": [{"id": reply.json()["id"], "text": "Please.", **author}],
                "proposals": [
                    {
                        "id": proposal,
                        "agent_name": "Agent",
                        "note": "Shorter now.",
                        "state": "pending",
                        "reject_reason": None,
                        "created_at": "2027-01-01T12:00:00Z",
                        "decided_at": None,
                        "is_out_of_date": False,
                    }
                ],
            }
        ],
    }
    assert signed_in.get("/api/tree").json()["documents"][0]["open_comments"] == 1
    assert signed_in.get("/api/tree").json()["documents"][0]["waiting_proposals"] == 1

    assert signed_in.post(f"/api/comments/{created['id']}/close").status_code == 204
    assert signed_in.get(address).json()["comments"] == []
    closed = signed_in.get(address, params={"state": "closed"}).json()["comments"][0]
    assert (closed["state"], closed["close_reason"]) == ("closed", "by_user")
    assert signed_in.post(f"/api/comments/{created['id']}/reopen", json={}).status_code == 204
    assert len(signed_in.get(address).json()["comments"]) == 1


def test_the_proposal_record(signed_in: TestClient, document: dict, propose: Propose) -> None:
    created = comment(signed_in, document)
    proposal = propose(document, "First.", created["id"])
    record = {
        "id": proposal,
        "document_id": document["id"],
        "document_name": "Plan",
        "comment_id": created["id"],
        "comment_text": "Shorter.",
        "agent_name": "Agent",
        "note": "Shorter now.",
        "created_at": "2027-01-01T12:00:00Z",
    }
    assert signed_in.get("/api/proposals").json() == [{**record, "is_out_of_date": False}]
    review = {
        **record,
        "state": "pending",
        "reject_reason": None,
        "decided_at": None,
        "draft_revision": 1,
        "current": TEXT,
        "merged": TEXT.replace("The first paragraph.", "First."),
        "conflicts": [],
    }
    address = f"/api/proposals/{proposal}"
    assert signed_in.get(address).json() == review

    draft = {"text": TEXT.replace("first", "1st"), "draft_revision": 1}
    signed_in.put(f"/api/documents/{document['id']}/draft", json=draft)
    out_of_date = {
        **review,
        "draft_revision": 2,
        "current": draft["text"],
        "merged": None,
        "conflicts": [{"block": 2, "current": "The 1st paragraph.", "proposed": "First."}],
    }
    changed = signed_in.post(f"{address}/accept", json={"draft_revision": 1})
    assert (changed.status_code, changed.json()) == (
        409,
        {"code": "document_changed", "proposal": out_of_date},
    )
    refused = signed_in.post(f"{address}/accept", json={"draft_revision": 2})
    assert (refused.status_code, refused.json()) == (
        409,
        {"code": "proposal_out_of_date", "proposal": out_of_date},
    )
    draft = {"text": TEXT, "draft_revision": 2}
    signed_in.put(f"/api/documents/{document['id']}/draft", json=draft)
    accepted = signed_in.post(f"{address}/accept", json={"draft_revision": 3})
    assert accepted.status_code == 200
    assert (accepted.json()["text"], accepted.json()["draft_revision"]) == (review["merged"], 4)
    assert signed_in.get("/api/proposals").json() == []
    decided = signed_in.post(f"{address}/reject")
    assert (decided.status_code, decided.json()["code"]) == (409, "proposal_decided")
    assert decided.json()["proposal"]["state"] == "accepted"
    version = signed_in.get(f"/api/documents/{document['id']}/versions").json()[0]
    assert (version["reason"], version["author_name"]) == ("accepted", "Agent")
    assert (version["proposal_id"], version["comment_text"]) == (proposal, "Shorter.")
    assert signed_in.get(f"/api/versions/{version['id']}").json()["comment_text"] == "Shorter."


def test_what_is_refused(signed_in: TestClient, document: dict) -> None:
    created = comment(signed_in, document)
    old = comment(signed_in, document, draft_revision=7)
    assert old["code"] == "document_changed"
    assert old["document"]["text"] == TEXT
    assert comment(signed_in, document, block_text="Nowhere.") == {"code": "no_such_block"}
    for text in ("  ", "x" * 20_001):
        assert comment(signed_in, document, text=text) == {"code": "invalid_request"}

    draft = {"text": "# Plan\n", "draft_revision": 1}
    versions = f"/api/documents/{document['id']}/versions"
    signed_in.post(versions, json={"reason": "saved", "draft": draft})
    address = f"/api/comments/{created['id']}"
    reply = signed_in.post(f"{address}/replies", json={"text": "Please."})
    assert (reply.status_code, reply.json()) == (409, {"code": "comment_closed"})
    reopened = signed_in.post(f"{address}/reopen", json={})
    assert (reopened.status_code, reopened.json()) == (409, {"code": "block_deleted"})
    place = {"draft_revision": 2, "block_index": 1, "block_text": "# Plan"}
    assert signed_in.post(f"{address}/reopen", json={"place": place}).status_code == 204

    for method, path in (
        ("GET", "/api/documents/99/comments"),
        ("POST", "/api/comments/99/close"),
        ("GET", "/api/proposals/99"),
        ("POST", "/api/proposals/99/reject"),
        ("DELETE", "/api/agent-tokens/99"),
    ):
        response = signed_in.request(method, path)
        assert (response.status_code, response.json()) == (404, {"code": "not_found"}), path


def test_agent_tokens(signed_in: TestClient) -> None:
    created = signed_in.post("/api/agent-tokens", json={"name": " Claude Code "})
    assert created.status_code == 201
    item = created.json()
    token = item.pop("token")
    assert token.startswith("clio_") and len(token) > 40
    assert item.pop("mcp_address") == f"{PUBLIC_URL}/mcp"
    assert item == {
        "id": item["id"],
        "name": "Claude Code",
        "created_at": "2027-01-01T12:00:00Z",
        "last_used_at": None,
    }
    assert signed_in.get("/api/agent-tokens").json() == [item]
    for name in ("claude code", "TIRO"):
        taken = signed_in.post("/api/agent-tokens", json={"name": name})
        assert (taken.status_code, taken.json()) == (409, {"code": "name_taken"})
    assert signed_in.delete(f"/api/agent-tokens/{item['id']}").status_code == 204
    assert signed_in.delete(f"/api/agent-tokens/{item['id']}").status_code == 404
    assert signed_in.get("/api/agent-tokens").json() == []
    assert signed_in.post("/api/agent-tokens", json={"name": "Claude Code"}).status_code == 201


def test_every_address_needs_the_session(client: TestClient) -> None:
    for method, path in (
        ("GET", "/api/documents/1/comments"),
        ("POST", "/api/documents/1/comments"),
        ("POST", "/api/comments/1/replies"),
        ("GET", "/api/proposals"),
        ("POST", "/api/proposals/1/accept"),
        ("GET", "/api/agent-tokens"),
        ("POST", "/api/agent-tokens"),
        ("GET", "/api/events"),
    ):
        assert client.request(method, path).status_code == 401, path
