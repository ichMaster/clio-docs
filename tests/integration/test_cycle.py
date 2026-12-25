"""The main cycle with an external agent, as in UX.md UC-4 to UC-6 and UC-9."""

import httpx2

from tests.conftest import Connect, FakeClock

TEXT = "# Trip\n\nWe leave at nine, or maybe at ten, who knows.\n\n- tent\n- stove\n"


def test_a_comment_becomes_a_version_through_an_external_agent(
    user: httpx2.Client, connect: Connect, clock: FakeClock
) -> None:
    document = user.post("/api/documents", json={"name": "Trip", "text": TEXT}).json()["id"]
    agent = connect("Claude Code on my laptop")

    place = {
        "draft_revision": 1,
        "block_index": 2,
        "block_text": "We leave at nine, or maybe at ten, who knows.",
    }
    body = {**place, "text": "Make this definite."}
    comment = user.post(f"/api/documents/{document}/comments", json=body).json()["id"]

    # The agent finds the comment, reads the text and asks back.
    waiting = [item for item in agent.call("list_documents")["documents"] if item["open_comments"]]
    found = agent.call("list_comments", document_id=waiting[0]["id"])["comments"][0]
    assert (found["id"], found["text"], found["block_index"]) == (comment, body["text"], 2)
    clock.advance(minutes=1)
    agent.call("reply_to_comment", comment_id=comment, text="Nine or ten?")
    clock.advance(minutes=1)
    user.post(f"/api/comments/{comment}/replies", json={"text": "Ten."})

    # A first proposal is rejected with a reason, the second one replaces it.
    def propose(text: str) -> int:
        read = agent.call("read_document", document_id=document)
        number = next(b["number"] for b in read["blocks"] if b["text"].startswith("We leave"))
        return agent.call(
            "create_proposal",
            document_id=document,
            base_version_id=read["version_id"],
            changes=[{"action": "replace", "block": number, "text": text}],
            comment_id=comment,
            note="A definite time.",
        )["id"]

    first = propose("Departure: 10:00.")
    user.post(f"/api/proposals/{first}/reject")
    clock.advance(minutes=1)
    user.post(f"/api/comments/{comment}/replies", json={"text": "A full sentence, please."})
    thread = agent.call("list_comments", document_id=document)["comments"][0]
    assert [reply["author"] for reply in thread["replies"]] == [
        "Claude Code on my laptop",
        "user",
        "user",
    ]
    assert [(p["state"], p["reject_reason"]) for p in thread["proposals"]] == [
        ("rejected", "by_user")
    ]
    second = propose("We leave at ten.")

    # The user goes on writing elsewhere, reads the difference and accepts it.
    draft = {"text": TEXT.replace("- stove", "- small stove"), "draft_revision": 1}
    user.put(f"/api/documents/{document}/draft", json=draft)
    review = user.get("/api/proposals").json()[0]
    assert (review["id"], review["document_name"], review["comment_text"]) == (
        second,
        "Trip",
        "Make this definite.",
    )
    seen = user.get(f"/api/proposals/{second}").json()
    accept = {"draft_revision": seen["draft_revision"]}
    after = user.post(f"/api/proposals/{second}/accept", json=accept).json()
    assert after["text"] == "# Trip\n\nWe leave at ten.\n\n- tent\n- small stove\n"

    versions = user.get(f"/api/documents/{document}/versions").json()
    assert versions[0]["author_name"] == "Claude Code on my laptop"
    assert versions[0]["comment_text"] == "Make this definite."
    closed = user.get(f"/api/documents/{document}/comments?state=closed").json()["comments"]
    assert [(item["id"], item["close_reason"]) for item in closed] == [(comment, "accepted")]
