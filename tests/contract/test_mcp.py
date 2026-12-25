"""The MCP server as an agent sees it: over HTTP, with a token (ACCESS.md §MCP)."""

import asyncio

import httpx2
import pytest
from mcp import Client
from mcp.client.oauth import BearerAuth

from tests.agent import Agent, ToolFailed
from tests.conftest import Connect, FakeClock

TEXT = "# Plan\n\nThe first paragraph.\n\n[x]: https://example.com\n\nThe end.\n"
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    },
}
ACCEPTED = {"Accept": "application/json, text/event-stream"}


@pytest.fixture
def agent(connect: Connect) -> Agent:
    return connect("Claude Code")


@pytest.fixture
def document(user: httpx2.Client) -> dict:
    return user.post("/api/documents", json={"name": "Plan", "text": TEXT}).json()


def comment(user: httpx2.Client, document: dict, text: str = "Shorter.") -> int:
    body = {
        "draft_revision": 1,
        "block_index": 2,
        "block_text": "The first paragraph.",
        "text": text,
    }
    return user.post(f"/api/documents/{document['id']}/comments", json=body).json()["id"]


def test_the_six_tools_and_their_parameters(agent: Agent) -> None:
    tools = {
        tool.name: (
            set(tool.input_schema["properties"]),
            set(tool.input_schema.get("required", [])),
        )
        for tool in agent.tools()
    }
    assert tools == {
        "list_documents": (set(), set()),
        "read_document": ({"document_id", "first_block"}, {"document_id"}),
        "list_comments": ({"document_id", "state"}, {"document_id"}),
        "create_comment": (
            {"document_id", "version_id", "block_index", "text"},
            {"document_id", "version_id", "block_index", "text"},
        ),
        "reply_to_comment": ({"comment_id", "text"}, {"comment_id", "text"}),
        "create_proposal": (
            {"document_id", "base_version_id", "changes", "comment_id", "note"},
            {"document_id", "base_version_id", "changes"},
        ),
    }


def test_what_an_agent_reads(user: httpx2.Client, document: dict, agent: Agent) -> None:
    folder = user.post("/api/folders", json={"name": "Notes"}).json()["id"]
    deleted = user.post("/api/documents", json={"name": "Old"}).json()["id"]
    user.delete(f"/api/documents/{deleted}")
    created = comment(user, document)
    user.post(f"/api/comments/{created}/replies", json={"text": "Please."})
    assert agent.call("list_documents") == {
        "folders": [{"id": folder, "name": "Notes", "parent_id": None}],
        "documents": [
            {"id": document["id"], "name": "Plan", "folder_id": None, "open_comments": 1}
        ],
    }
    assert agent.call("read_document", document_id=document["id"]) == {
        "document_id": document["id"],
        "name": "Plan",
        "version_id": document["current_version_id"],
        "blocks": [
            {"number": 1, "text": "# Plan"},
            {"number": 2, "text": "The first paragraph."},
            {"number": None, "text": "[x]: https://example.com"},
            {"number": 3, "text": "The end."},
        ],
        "next_block": None,
    }
    time = "2027-01-01T12:00:00Z"
    assert agent.call("list_comments", document_id=document["id"]) == {
        "document_id": document["id"],
        "version_id": document["current_version_id"],
        "comments": [
            {
                "id": created,
                "author": "user",
                "text": "Shorter.",
                "state": "open",
                "block_index": 2,
                "block_text": "The first paragraph.",
                "created_at": time,
                "replies": [{"author": "user", "text": "Please.", "created_at": time}],
                "proposals": [],
            }
        ],
    }


def test_a_long_document_comes_in_parts(user: httpx2.Client, agent: Agent) -> None:
    """Claude Code puts a longer answer into a file, which Tiro cannot open."""
    long = "word " * 5_000 + "end"
    paragraphs = [f"{number} {long}" for number in range(1, 8)]
    # A definition stays with the block in front of it, also where a part ends.
    texts = [*paragraphs[:3], "[x]: https://example.com", *paragraphs[3:], "x" * 150_000, "Last."]
    body = {"name": "Long", "text": "\n\n".join(texts) + "\n"}
    document = user.post("/api/documents", json=body).json()["id"]

    parts = [agent.call("read_document", document_id=document)]
    while parts[-1]["next_block"]:
        first = parts[-1]["next_block"]
        parts.append(agent.call("read_document", document_id=document, first_block=first))
    assert [block["text"] for part in parts for block in part["blocks"]] == texts
    assert [part["next_block"] for part in parts] == [4, 7, 8, 9, None]
    assert parts[0]["blocks"][-1] == {"number": None, "text": "[x]: https://example.com"}
    assert len({part["version_id"] for part in parts}) == 1

    middle = agent.call("read_document", document_id=document, first_block=6)
    assert [block["number"] for block in middle["blocks"]] == [6, 7]
    with pytest.raises(ToolFailed, match=r"no block 10. This version has the blocks 1 to 9."):
        agent.call("read_document", document_id=document, first_block=10)

    limits = {
        tool.name: tool.meta["anthropic/maxResultSizeChars"] for tool in agent.tools() if tool.meta
    }
    assert limits == {"read_document": 500_000, "list_comments": 500_000}


def test_an_agent_reads_what_was_typed_last(
    user: httpx2.Client, document: dict, agent: Agent
) -> None:
    draft = {"text": "# New\n", "draft_revision": 1}
    user.put(f"/api/documents/{document['id']}/draft", json=draft)
    read = agent.call("read_document", document_id=document["id"])
    assert read["blocks"] == [{"number": 1, "text": "# New"}]
    version = user.get(f"/api/documents/{document['id']}/versions").json()[0]
    assert (version["id"], version["reason"]) == (read["version_id"], "before_reading")


def test_what_an_agent_writes_has_its_name(
    user: httpx2.Client, document: dict, agent: Agent, connect: Connect
) -> None:
    place = {"document_id": document["id"], "version_id": document["current_version_id"]}
    created = agent.call("create_comment", **place, block_index=3, text="Is this the end?")
    connect("Another agent").call("reply_to_comment", comment_id=created["id"], text="Yes.")
    proposal = agent.call(
        "create_proposal",
        document_id=document["id"],
        base_version_id=document["current_version_id"],
        changes=[{"action": "delete", "block": 3}],
        comment_id=created["id"],
        note="Not needed.",
    )
    found = user.get(f"/api/documents/{document['id']}/comments").json()["comments"][0]
    assert (found["author_type"], found["author_name"]) == ("agent", "Claude Code")
    assert found["replies"][0]["author_name"] == "Another agent"
    assert [(p["id"], p["agent_name"], p["note"]) for p in found["proposals"]] == [
        (proposal["id"], "Claude Code", "Not needed.")
    ]


def test_d0_3_6_no_tool_changes_the_text(user: httpx2.Client, document: dict, agent: Agent) -> None:
    address = f"/api/documents/{document['id']}"
    created = comment(user, document)
    base = {"document_id": document["id"]}
    calls = {
        "list_documents": {},
        "read_document": base,
        "list_comments": {**base, "state": "all"},
        "create_comment": {
            **base,
            "version_id": document["current_version_id"],
            "block_index": 1,
            "text": "Good.",
        },
        "reply_to_comment": {"comment_id": created, "text": "Done."},
        "create_proposal": {
            **base,
            "base_version_id": document["current_version_id"],
            "changes": [
                {"action": "replace", "block": 1, "text": "# New"},
                {"action": "insert_after", "block": 0, "text": "First."},
                {"action": "delete", "block": 2},
            ],
            "comment_id": created,
        },
    }
    assert set(calls) == {tool.name for tool in agent.tools()}
    for tool, arguments in calls.items():
        agent.call(tool, **arguments)
        assert user.get(address).json() == document, tool
    assert len(user.get(f"{address}/versions").json()) == 1


def test_d0_3_6_each_credential_works_on_one_side_only(user: httpx2.Client, address: str) -> None:
    token = user.post("/api/agent-tokens", json={"name": "Agent"}).json()["token"]
    bearer = {"Authorization": f"Bearer {token}"}
    session = dict(user.cookies)
    assert session

    with httpx2.Client(base_url=address, cookies={}) as client:
        for method, path in (
            ("GET", "/api/tree"),
            ("GET", "/api/events"),
            ("POST", "/api/proposals/1/accept"),
        ):
            headers = {**bearer, "Origin": address}
            refused = client.request(method, path, headers=headers)
            assert (refused.status_code, refused.json()) == (401, {"code": "not_signed_in"}), path
        value = {"Authorization": f"Bearer {next(iter(session.values()))}"}
        client.cookies.update(session)
        for headers in ({}, value, {"Authorization": f"Basic {token}"}, {"X-Token": token}):
            refused = client.post("/mcp", json=INITIALIZE, headers={**ACCEPTED, **headers})
            assert refused.status_code == 401, headers
        allowed = client.post("/mcp", json=INITIALIZE, headers={**ACCEPTED, **bearer})
        assert allowed.json()["result"]["serverInfo"]["name"] == "clio-docs"


def test_d0_3_7_a_revoked_token_stops_and_the_work_stays(
    user: httpx2.Client, document: dict, agent: Agent, address: str
) -> None:
    created = comment(user, document)
    agent.call("reply_to_comment", comment_id=created, text="Which part?")
    agent.call(
        "create_proposal",
        document_id=document["id"],
        base_version_id=document["current_version_id"],
        changes=[{"action": "replace", "block": 2, "text": "Short."}],
        comment_id=created,
    )
    token = user.get("/api/agent-tokens").json()[0]
    user.delete(f"/api/agent-tokens/{token['id']}")

    bearer = {"Authorization": f"Bearer {agent.token}"}
    refused = httpx2.post(f"{address}/mcp", json=INITIALIZE, headers={**ACCEPTED, **bearer})
    assert refused.status_code == 401
    found = user.get(f"/api/documents/{document['id']}/comments").json()["comments"][0]
    assert [reply["author_name"] for reply in found["replies"]] == ["Claude Code"]
    assert [proposal["agent_name"] for proposal in found["proposals"]] == ["Claude Code"]
    assert found["status"] == "ready"
    assert user.post(f"/api/proposals/{found['proposals'][0]['id']}/reject").status_code == 204


def test_the_last_use_of_a_token(
    user: httpx2.Client, agent: Agent, clock: FakeClock, address: str
) -> None:
    def last_use() -> str | None:
        return user.get("/api/agent-tokens").json()[0]["last_used_at"]

    assert last_use() is None
    agent.call("list_documents")
    assert last_use() == "2027-01-01T12:00:00Z"
    clock.advance(seconds=59)
    agent.call("list_documents")
    assert last_use() == "2027-01-01T12:00:00Z"
    clock.advance(seconds=1)
    agent.call("list_documents")
    assert last_use() == "2027-01-01T12:01:00Z"


def test_d0_3_8_every_case_of_the_error_table_has_its_message(
    user: httpx2.Client, document: dict, agent: Agent
) -> None:
    number, version = document["id"], document["current_version_id"]
    other = user.post("/api/documents", json={"name": "Other", "text": "x"}).json()
    closed = comment(user, document)
    user.post(f"/api/comments/{closed}/close")

    def fails(tool: str, **arguments: object) -> str:
        with pytest.raises(ToolFailed) as error:
            agent.call(tool, **arguments)
        return str(error.value)

    def proposing(*changes: tuple[str, int, str], **arguments: object) -> str:
        fields = {"document_id": number, "base_version_id": version, **arguments}
        items = [
            {"action": action, "block": block, "text": text} for action, block, text in changes
        ]
        return fails("create_proposal", changes=items, **fields)

    here = {"document_id": number, "version_id": version, "text": "?"}
    edit = ("replace", 1, "# New")

    gone = "There is no document 99. Call list_documents for the documents there are."
    assert fails("read_document", document_id=99) == gone
    assert fails("list_comments", document_id=99) == gone
    assert fails("create_comment", **{**here, "document_id": 99}, block_index=1) == gone
    assert proposing(edit, document_id=99) == gone

    wrong = (
        f"Version {other['current_version_id']} is not a version of document {number}. "
        "Call read_document and use its version_id."
    )
    another = other["current_version_id"]
    assert fails("create_comment", **{**here, "version_id": another}, block_index=1) == wrong
    assert proposing(edit, base_version_id=another) == wrong

    assert fails("create_comment", **here, block_index=4) == (
        "There is no block 4. This version has the blocks 1 to 3."
    )
    assert proposing(("delete", 4, "")) == (
        "There is no block 4. This version has the blocks 1 to 3. "
        "Block 0 with insert_after is the start of the document."
    )

    assert "Do not try again" in proposing(edit, comment_id=closed)
    assert "Do not try again" in fails("reply_to_comment", comment_id=closed, text="?")
    missing = "There is no comment 99 here. Call list_comments for the comments there are."
    assert proposing(edit, comment_id=99) == missing
    assert fails("reply_to_comment", comment_id=99, text="?") == missing

    assert "leave the text as it is" in proposing(("replace", 1, "# Plan\n"))
    assert "reply_to_comment" in proposing(("replace", 1, "# Plan\n"))
    assert "Block 1 is in two changes" in proposing(edit, ("delete", 1, ""))
    assert "use the action delete" in proposing(("replace", 1, " \n"))
    assert "a code fence is not closed" in proposing(("replace", 1, "```\nx"))

    text = "Pros:\n\n- cheap\n\nCons:\n\n- old\n"
    lists = user.post("/api/documents", json={"name": "Lists", "text": text}).json()
    place = {"document_id": lists["id"], "base_version_id": lists["current_version_id"]}
    joined = "Without block 3, the blocks before and after it would become one"
    assert proposing(("delete", 3, ""), **place).startswith(joined)

    draft = {"text": "# Plan\n\nThe end.\n", "draft_revision": 1}
    user.put(f"/api/documents/{number}/draft", json=draft)
    assert fails("create_comment", **here, block_index=2) == (
        f"Block 2 has been deleted since version {version}. Call read_document again."
    )
    # An older version is no error for a proposal.
    agent.call(
        "create_proposal",
        document_id=number,
        base_version_id=version,
        changes=[{"action": "replace", "block": 1, "text": "# New"}],
    )
    assert user.get(f"/api/documents/{number}").json()["text"] == draft["text"]


def test_no_agent_can_keep_a_connection_open(user: httpx2.Client, address: str) -> None:
    """A stream would go on after its token was revoked, and the service would wait for it."""
    token = user.post("/api/agent-tokens", json={"name": "Agent"}).json()["token"]

    async def listen() -> None:
        async with (
            Client(f"{address}/mcp", auth=BearerAuth(token)) as client,
            client.listen(tools_list_changed=True),
        ):
            pass

    with pytest.raises(BaseException) as failed:  # noqa: PT011 - the SDK puts it into a group
        asyncio.run(asyncio.wait_for(listen(), 10))
    assert not isinstance(failed.value, TimeoutError)


def test_only_requests_for_this_service_are_answered(user: httpx2.Client, address: str) -> None:
    token = user.post("/api/agent-tokens", json={"name": "Agent"}).json()["token"]
    headers = {**ACCEPTED, "Authorization": f"Bearer {token}"}
    for more, status in (
        ({"Host": "evil.example"}, 421),
        ({"Origin": "https://evil.example"}, 403),
        ({}, 200),
    ):
        answer = httpx2.post(f"{address}/mcp", json=INITIALIZE, headers={**headers, **more})
        assert answer.status_code == status, more
    assert httpx2.get(f"{address}/mcp", headers=headers).status_code == 405
    description = httpx2.get(f"{address}/.well-known/oauth-protected-resource/mcp")
    assert description.json()["resource"] == f"{address}/mcp"
    nothing = httpx2.get(f"{address}/mcp/other", headers=headers)
    assert (nothing.status_code, nothing.json()) == (404, {"code": "not_found"})
