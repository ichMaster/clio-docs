"""What Tiro is started with, and what its failures mean (ARCHITECTURE.md §Tiro)."""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest
from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultError, ResultMessage

from server.config import TIRO_MODEL, load_settings
from server.services.runs import RunError
from server.tiro import claude
from server.tiro.claude import Claude, tiro_options
from server.tiro.queue import LIMIT, Job, RunFailed
from tests.conftest import PASSWORD_HASH

JOB = Job(document_id=3, comment_id=7, mcp_url="http://127.0.0.1:8220/mcp", token="clio_run_x")


def test_the_options_of_the_agent_sdk() -> None:
    options = tiro_options(JOB, "a-model", "/an/empty/folder")
    # Only the tools of Clio Docs, and nothing from the settings of the computer.
    assert options.tools == []
    assert options.mcp_servers == {
        "clio": {
            "type": "http",
            "url": "http://127.0.0.1:8220/mcp",
            "headers": {"Authorization": "Bearer clio_run_x"},
        }
    }
    assert options.allowed_tools == ["mcp__clio__*"]
    assert options.strict_mcp_config is True
    assert options.permission_mode == "dontAsk"
    assert options.setting_sources == []
    assert options.skills == []
    assert options.can_use_tool is None
    assert options.hooks is None
    assert options.agents is None
    assert options.plugins == []
    assert options.add_dirs == []
    assert (options.model, options.cwd, options.max_turns) == ("a-model", "/an/empty/folder", 20)
    assert options.verbatim_prompts is True
    assert options.extra_args == {"no-session-persistence": None}
    assert LIMIT == 5 * 60


def test_the_program_does_not_get_what_it_must_not_use() -> None:
    environment = tiro_options(JOB, "a-model", "/folder").env
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLIO_PASSWORD_HASH"):
        assert environment[name] == ""
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in environment  # it comes from the container


def test_the_instructions_name_only_tools_that_exist() -> None:
    text = claude.INSTRUCTIONS.read_text(encoding="utf-8")
    assert tiro_options(JOB, "a-model", "/folder").system_prompt == text
    for tool in ("list_comments", "read_document", "create_proposal", "reply_to_comment"):
        assert f"`{tool}`" in text


def test_the_model_and_the_authorization_in_the_environment() -> None:
    environment = {
        "CLIO_PUBLIC_URL": "https://docs.example.com",
        "CLIO_DATA_DIR": "/data",
        "CLIO_PASSWORD_HASH": PASSWORD_HASH,
    }
    settings = load_settings(environment)
    assert (settings.tiro_model, settings.has_claude_token) == (TIRO_MODEL, False)
    token = {"CLIO_TIRO_MODEL": "another", "CLAUDE_CODE_OAUTH_TOKEN": "secret-token"}
    settings = load_settings(environment | token)
    assert (settings.tiro_model, settings.has_claude_token) == ("another", True)
    assert "secret-token" not in repr(settings)


def error_message(error: str) -> AssistantMessage:
    return AssistantMessage(content=[], model="<synthetic>", error=error)  # type: ignore[arg-type]


def result(**fields: Any) -> dict[str, Any]:
    return {"subtype": "success", "is_error": True, "terminal_reason": "api_error", **fields}


# As the program of version 0.2.205 reports them, recorded on 2026-12-25 where that was possible.
@pytest.mark.parametrize(
    ("message", "data", "expected"),
    [
        (error_message("authentication_failed"), result(), "not_connected"),
        (error_message("authentication_failed"), result(api_error_status=401), "not_connected"),
        (None, result(api_error_status=403), "not_connected"),
        (error_message("rate_limit"), result(api_error_status=429), "usage_limit"),
        (error_message("billing_error"), result(api_error_status=400), "usage_limit"),
        (error_message("server_error"), result(api_error_status=529), "unavailable"),
        (error_message("model_not_found"), result(api_error_status=404), "unavailable"),
        (None, result(subtype="error_max_turns", terminal_reason="max_turns"), "too_many_turns"),
        (None, result(subtype="error_during_execution"), "unavailable"),
    ],
)
def test_d0_4_6_what_a_failure_means(
    message: AssistantMessage | None,
    data: dict[str, Any],
    expected: RunError,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    asked: list[tuple[str, ClaudeAgentOptions]] = []

    async def query(*, prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Any]:
        asked.append((prompt, options))
        if message is not None:
            yield message
        text = "a sentence of the document"
        yield ResultMessage(data["subtype"], 1, 1, True, 1, "id", result=text)
        raise ResultError(text, {**data, "result": text}, exit_code=1)

    monkeypatch.setattr(claude, "query", query)
    with pytest.raises(RunFailed) as failed:
        asyncio.run(Claude("a-model")(JOB))
    assert failed.value.error == expected
    ((prompt, options),) = asked
    assert prompt == "Answer comment 7 in document 3."
    assert options.model == "a-model"
    assert "a sentence" not in caplog.text
