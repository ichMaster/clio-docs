"""Tiro: the Claude Agent SDK with the MCP server of Clio Docs as its only tools."""

import logging
import tempfile
from pathlib import Path

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    Message,
    RateLimitEvent,
    ResultError,
    ResultMessage,
    query,
)

from server.services.runs import RunError
from server.tiro.queue import Job, RunFailed

INSTRUCTIONS = Path(__file__).with_name("instructions.md")
MAX_TURNS = 20  # (A12)

ENVIRONMENT = {
    # Tiro uses the owner's subscription. A key would come first and be charged for separately.
    "ANTHROPIC_API_KEY": "",
    "ANTHROPIC_AUTH_TOKEN": "",
    # Nothing that the program does not need. It inherits the environment of the service.
    "CLIO_PASSWORD_HASH": "",
    # No update of the program, no usage statistics and no error reports.
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
}

log = logging.getLogger("clio.tiro")


class Claude:
    """Answers a comment with a new session of the `claude` program."""

    def __init__(self, model: str) -> None:
        self._model = model

    async def __call__(self, job: Job) -> None:
        # The comment is not in the prompt: Tiro reads it like any other agent.
        prompt = f"Answer comment {job.comment_id} in document {job.document_id}."
        problem: str | None = None
        with tempfile.TemporaryDirectory(prefix="clio-tiro-") as folder:
            options = tiro_options(job, self._model, folder)
            messages = query(prompt=prompt, options=options)
            try:
                async for message in messages:
                    self.seen(message)
                    problem = _problem(message) or problem
            except ResultError as error:
                log.warning(
                    "Claude ended with %s, %s, status %s",
                    error.subtype,
                    problem,
                    error.api_error_status,
                )
                raise RunFailed(run_error(problem, error)) from None

    def seen(self, message: Message) -> None:
        """For the live checks."""


def tiro_options(job: Job, model: str, folder: str) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        tools=[],
        mcp_servers={
            "clio": {
                "type": "http",
                "url": job.mcp_url,
                "headers": {"Authorization": f"Bearer {job.token}"},
            }
        },
        strict_mcp_config=True,
        allowed_tools=["mcp__clio__*"],
        permission_mode="dontAsk",
        setting_sources=[],
        skills=[],
        model=model,
        max_turns=MAX_TURNS,
        system_prompt=INSTRUCTIONS.read_text(encoding="utf-8"),
        cwd=folder,
        env=ENVIRONMENT,
        # A mention such as @/etc/hosts in a prompt would otherwise be replaced by the file.
        verbatim_prompts=True,
        # A comment is one session that nobody continues, and it would hold the document's text.
        extra_args={"no-session-persistence": None},
        stderr=lambda _line: None,  # it could repeat a part of a document
    )


def _problem(message: Message) -> str | None:
    if isinstance(message, AssistantMessage):
        return message.error
    if isinstance(message, RateLimitEvent) and message.rate_limit_info.status == "rejected":
        return "rate_limit"
    if isinstance(message, ResultMessage) and message.is_error:
        return message.subtype if message.subtype != "success" else None
    return None


def run_error(problem: str | None, error: ResultError) -> RunError:
    """Why the program ended with an error. The names are those of the Agent SDK."""
    if problem == "authentication_failed" or error.api_error_status in (401, 403):
        return "not_connected"
    if problem in ("rate_limit", "billing_error") or error.api_error_status == 429:
        return "usage_limit"
    if error.subtype == "error_max_turns":
        return "too_many_turns"
    return "unavailable"
