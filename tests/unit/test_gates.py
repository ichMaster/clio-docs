from pathlib import Path

from tools.gates import ROOT, read_gates, run_gates


def test_d0_1_7_the_table_names_a_command_for_every_kind_of_check() -> None:
    commands = " ".join(read_gates((ROOT / "CLAUDE.md").read_text(encoding="utf-8")).values())
    for part in ("ruff", "lint", "typecheck", "pytest", "web test", "e2e", "check_criteria"):
        assert part in commands


def test_d0_1_8_ci_runs_the_gates_on_every_push() -> None:
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "\non:\n  push:\n  pull_request:\n" in workflow  # no filter by branch
    assert "python3 tools/gates.py" in workflow
    assert "continue-on-error" not in workflow
    # A concurrency group cancels waiting runs, so a commit between two others stays unchecked.
    assert "concurrency:" not in workflow


def test_d0_1_8_a_failing_command_is_reported(tmp_path: Path) -> None:
    gates = {"good": "true", "bad": "echo reason && false"}
    assert run_gates(gates, tmp_path) == ["bad"]


def test_only_rows_of_the_gates_section_are_read() -> None:
    text = (
        "## Gates\n\n| Gate | Command |\n| --- | --- |\n| A | `a --x` |\n\n## Next\n| B | `b` |\n"
    )
    assert read_gates(text) == {"A": "a --x"}
    assert read_gates("# Nothing here\n") == {}
