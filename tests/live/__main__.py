"""The live checks of v0.4: Tiro answers the 20 comments of comments.yaml.

    uv run python -m tests.live [--model claude-opus-5-6] [--only 3,7] [--out folder]
    uv run python -m tests.live --long 300000

They use the owner's Claude subscription, through `CLAUDE_CODE_OAUTH_TOKEN` or the login of Claude
Code on this computer. They check that a run has only the tools of Clio Docs (D0.4.2) and what can
be checked by a program (D0.4.3). Whether the changes are good has to be read in the output.
"""

import argparse
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx2
import yaml
from claude_agent_sdk import Message, ResultMessage, SystemMessage

from server.clock import utc_now
from server.config import TIRO_MODEL, Settings
from server.services.anchors import block_texts
from server.tiro.claude import Claude
from server.tiro.queue import Job
from tests.agent import Agent
from tests.conftest import PASSWORD_HASH, PUBLIC_URL, serve, signed_in_user

SAMPLES = Path(__file__).with_name("comments.yaml")
TOOLS = {
    f"mcp__clio__{name}"
    for name in (
        "list_documents",
        "read_document",
        "list_comments",
        "create_comment",
        "reply_to_comment",
        "create_proposal",
    )
}
ENOUGH = 0.9  # of the comments: 18 of 20


def long_sample(length: int) -> dict[str, Any]:
    """A question at the end of a document of this length. The answer is far above."""

    def box(shelf: int) -> int:
        return shelf * 48_271 % 999_983  # nobody can guess it from the other shelves

    line = "Shelf {} holds the box {}, which was counted twice and is complete."
    lines = [line.format(shelf, box(shelf)) for shelf in range(1, length // 70)]
    asked = len(lines) * 2 // 3
    end = f"The box {box(asked)} is missing."
    return {
        "name": f"a document of {length} characters",
        "document": "\n\n".join([*lines, end]) + "\n",
        "block": len(lines) + 1,
        "comment": "On which shelf was it? Answer with the number of the shelf.",
        "expect": "reply",
        "has": [str(asked)],
        "language": "en",
    }


class Watched(Claude):
    """Tiro, and what its program reports about each run."""

    def __init__(self, model: str) -> None:
        super().__init__(model)
        self.runs: list[dict[str, Any]] = []

    async def __call__(self, job: Job) -> None:
        self.runs.append({"tools": None, "servers": None, "turns": None, "cost": None})
        await super().__call__(job)

    def seen(self, message: Message) -> None:
        run = self.runs[-1]
        if isinstance(message, SystemMessage) and message.subtype == "init":
            run["tools"] = set(message.data["tools"])
            run["servers"] = [server["name"] for server in message.data["mcp_servers"]]
        if isinstance(message, ResultMessage):
            run["turns"], run["cost"] = message.num_turns, message.total_cost_usd


def ask(user: httpx2.Client, address: str, sample: dict[str, Any]) -> tuple[int, int]:
    """Make the document and the comment. Returns their ids."""
    body = {"name": sample["name"], "text": sample["document"]}
    document = user.post("/api/documents", json=body).json()["id"]
    blocks = block_texts(sample["document"])
    place = {
        "draft_revision": 1,
        "block_index": sample["block"],
        "block_text": blocks[sample["block"] - 1],
    }
    if "rejected" not in sample:
        body = {**place, "text": sample["comment"]}
        return document, user.post(f"/api/documents/{document}/comments", json=body).json()["id"]

    # The thread is there before Tiro begins, so another agent has begun it.
    token = user.post("/api/agent-tokens", json={"name": "Editor"}).json()["token"]
    editor = Agent(address, token)
    comment = user.post(
        f"/api/documents/{document}/comments", json={**place, "text": sample["comment"]}
    ).json()["id"]
    version = editor.call("read_document", document_id=document)["version_id"]
    change = {"action": "replace", "block": sample["block"], "text": sample["rejected"]}
    proposal = editor.call(
        "create_proposal",
        document_id=document,
        base_version_id=version,
        changes=[change],
        comment_id=comment,
    )["id"]
    user.post(f"/api/proposals/{proposal}/reject")
    user.post(f"/api/comments/{comment}/replies", json={"text": sample["reply"]})
    return document, comment


def answer_to(user: httpx2.Client, document: int, comment: int) -> dict[str, Any]:
    """Wait for Tiro's answer."""
    while True:
        comments = user.get(f"/api/documents/{document}/comments?state=all").json()["comments"]
        item = next(item for item in comments if item["id"] == comment)
        if item["failure"]:
            return {"kind": f"failed: {item['failure']}"}
        for proposal in item["proposals"]:
            if proposal["agent_name"] == "Tiro" and proposal["state"] == "pending":
                merged = user.get(f"/api/proposals/{proposal['id']}").json()["merged"]
                return {"kind": "proposal", "text": merged, "words": proposal["note"] or ""}
        for reply in item["replies"]:
            if reply["author_name"] == "Tiro":
                return {"kind": "reply", "words": reply["text"]}
        time.sleep(0.2)


def problems(sample: dict[str, Any], answer: dict[str, Any]) -> list[str]:
    """What a program can see. An empty list does not say that the text is good."""
    if answer["kind"] != sample["expect"]:
        return [f"{answer['kind']} instead of {sample['expect']}"]
    found = []
    changed = answer["words"]
    if answer["kind"] == "proposal":
        old, new = block_texts(sample["document"]), block_texts(answer["text"])
        place = sample["block"] - 1
        after = len(old) - place - 1
        if new[:place] != old[:place] or (after and new[-after:] != old[-after:]):
            found.append("changes other blocks")
        changed = "\n\n".join(new[place : len(new) - after])
    for text in sample.get("has", []):
        if not any(one.lower() in changed.lower() for one in text.split("|")):
            found.append(f"lacks {text!r}")
    for text in sample.get("lacks", []):
        if text.lower() in f"{changed} {answer['words']}".lower():
            found.append(f"has {text!r}")
    places = [changed.find(text) for text in sample.get("order", [])]
    if places != sorted(places):
        found.append("wrong order")
    letters = re.findall(r"[а-яіїєґ]", answer["words"].lower())
    is_ukrainian = len(letters) > len(re.findall(r"[a-z]", answer["words"].lower()))
    if answer["words"] and is_ukrainian != (sample["language"] == "uk"):
        found.append("answers in another language")
    return found


def clean_environment() -> None:
    """Started from Claude Code, the checks must not look like a part of that session."""
    kept = {"CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR"}
    for name in list(os.environ):
        if name.startswith(("CLAUDE", "ANTHROPIC")) and name not in kept:
            del os.environ[name]


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m tests.live", description=__doc__)
    parser.add_argument("--model", default=TIRO_MODEL)
    parser.add_argument("--only", help="numbers of the comments, for example 3,7")
    parser.add_argument("--long", type=int, help="instead: one document of so many characters")
    parser.add_argument("--out", type=Path, help="a folder for the answers")
    args = parser.parse_args()
    clean_environment()
    all_samples = yaml.safe_load(SAMPLES.read_text(encoding="utf-8"))
    samples = dict(enumerate([long_sample(args.long)] if args.long else all_samples, 1))
    only = [int(number) for number in args.only.split(",")] if args.only else list(samples)

    tiro = Watched(args.model)
    results = []
    with tempfile.TemporaryDirectory() as name:
        settings = Settings(PUBLIC_URL, Path(name), PASSWORD_HASH, Path(name) / "backups")
        with (
            serve(settings, Path(name), utc_now, tiro) as address,
            signed_in_user(address) as user,
        ):
            for number in only:
                sample = samples[number]
                begun = time.monotonic()
                answer = answer_to(user, *ask(user, address, sample))
                seconds = time.monotonic() - begun
                found = problems(sample, answer)
                results.append(
                    {"number": number, **sample, **answer, "seconds": seconds, "problems": found}
                )
                state = "; ".join(found) or "ok"
                print(f"{number:2} {seconds:5.1f} s  {sample['name']}: {state}", flush=True)
            # The program of the last run ends a moment after its answer.
            time.sleep(5)

    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        text = json.dumps(results, ensure_ascii=False, indent=2)
        (args.out / f"{args.model}.json").write_text(text, encoding="utf-8")
    good = sum(not result["problems"] for result in results)
    times = sorted(result["seconds"] for result in results)
    turns = [run["turns"] for run in tiro.runs if run["turns"]]
    cost = sum(run["cost"] or 0 for run in tiro.runs)
    print(f"{args.model}: D0.4.3 {good} of {len(results)} comments without a problem")
    print(
        f"seconds: median {times[len(times) // 2]:.0f}, longest {times[-1]:.0f}; "
        f"turns: at most {max(turns, default=0)}; at the prices of the API {cost:.2f} USD"
    )
    has_only_clio = all(run["tools"] == TOOLS and run["servers"] == ["clio"] for run in tiro.runs)
    print(f"D0.4.2 only the tools of Clio Docs in {len(tiro.runs)} runs: {has_only_clio}")
    if not has_only_clio:
        print([(run["tools"], run["servers"]) for run in tiro.runs][:1])
    sys.exit(0 if has_only_clio and good >= ENOUGH * len(results) else 1)


if __name__ == "__main__":
    main()
