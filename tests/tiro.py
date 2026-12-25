"""The test agent that takes the place of Claude. The comment says what it does:

- `propose: <text>` proposes this text for the block of the comment;
- `reply: <text>` replies;
- `fail: <error>` fails with this error, such as `usage_limit`;
- `fail once: <error>` does the same, but replies when it is asked again;
- `nothing` ends without an answer, as in a test of another agent: `nothing: make it shorter`;
- everything else keeps it working until it is stopped.

The browser tests start the service with it: `python -m tests.tiro`, with the options of the server.
"""

import asyncio
from typing import Any

from mcp import Client
from mcp.client.oauth import BearerAuth

from server.__main__ import main
from server.tiro.queue import Job, RunFailed

_failed: set[tuple[str, int]] = set()  # the services and comments that `fail once` has failed for


async def scripted_tiro(job: Job) -> None:
    error = None
    async with Client(job.mcp_url, auth=BearerAuth(job.token)) as client:

        async def call(tool: str, **arguments: Any) -> Any:
            return (await client.call_tool(tool, arguments)).structured_content

        comments = (await call("list_comments", document_id=job.document_id))["comments"]
        comment = next(item for item in comments if item["id"] == job.comment_id)
        replies = [reply["text"] for reply in comment["replies"] if reply["author"] == "user"]
        command, _, text = [comment["text"], *replies][-1].partition(": ")
        match command:
            case "propose":
                document = await call("read_document", document_id=job.document_id)
                change = {"action": "replace", "block": comment["block_index"], "text": text}
                await call(
                    "create_proposal",
                    document_id=job.document_id,
                    base_version_id=document["version_id"],
                    changes=[change],
                    comment_id=job.comment_id,
                    note="As you asked.",
                )
            case "reply":
                await call("reply_to_comment", comment_id=job.comment_id, text=text)
            case "fail once" if (job.mcp_url, job.comment_id) in _failed:
                await call("reply_to_comment", comment_id=job.comment_id, text="It works again.")
            case "fail once":
                _failed.add((job.mcp_url, job.comment_id))
                error = RunFailed(text)  # type: ignore[arg-type]
            case "fail":
                error = RunFailed(text)  # type: ignore[arg-type]
            case "nothing":
                return
            case _:
                await asyncio.Event().wait()
    if error:
        raise error


if __name__ == "__main__":
    main(scripted_tiro)
