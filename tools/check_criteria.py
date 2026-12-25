#!/usr/bin/env python3
"""Check that every ticked DoD item in the ROADMAP has a test or a CI step with its id.

A test for D0.3.3 has `d0_3_3` in its function name in pytest, or `D0.3.3` in its title in Vitest
and Playwright; a CI step has `D0.3.3` in its name. Skipped tests do not count. Items marked Live
or Manual (owner) and the items of v0.7 are checked by other means. Uses only the standard library.
"""

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ITEM = re.compile(r"^- \[(?P<tick>[ x])\] (?P<id>D\d+\.\d+\.\d+)\b(?P<text>.*)$", re.MULTILINE)
ID = re.compile(r"\bD\d+\.\d+\.\d+\b")
PYTHON_ID = re.compile(r"(?<![a-z0-9])d(\d+)_(\d+)_(\d+)(?!\d)")
WEB_TITLE = re.compile(r"\b(?:test|it)(?:\.each\([^)]*\))?\(\s*(['\"`])(?P<title>.*?)\1", re.DOTALL)
CI_STEP = re.compile(r"^\s*(?:- )?name:\s*(?P<name>.+)$", re.MULTILINE)
MARKS = ("**Live**", "**Live:**", "**Manual (owner)**", "**Manual (owner):**")
CHECKED_BY_HAND = "D0.7."


def items_that_need_a_test(roadmap: str) -> set[str]:
    return {
        item["id"]
        for item in ITEM.finditer(roadmap)
        if item["tick"] == "x"
        and not item["id"].startswith(CHECKED_BY_HAND)
        and not any(mark in item["text"] for mark in MARKS)
    }


def _is_skipped(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(
        re.search(r"\bmark\.(skip|skipif|xfail)\b", ast.unparse(decorator))
        for decorator in function.decorator_list
    )


def ids_in_python(source: str) -> set[str]:
    return {
        "D" + ".".join(match.groups())
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and node.name.startswith("test_")
        and not _is_skipped(node)
        for match in PYTHON_ID.finditer(node.name)
    }


def ids_in_web(source: str) -> set[str]:
    return {found for match in WEB_TITLE.finditer(source) for found in ID.findall(match["title"])}


def ids_in_ci(source: str) -> set[str]:
    return {found for match in CI_STEP.finditer(source) for found in ID.findall(match["name"])}


def ids_with_a_test(root: Path) -> set[str]:
    found: set[str] = set()
    for path in (root / "tests").rglob("test_*.py"):
        found |= ids_in_python(path.read_text(encoding="utf-8"))
    for pattern in ("tests/**/*.test.ts", "e2e/**/*.spec.ts"):
        for path in (root / "web").glob(pattern):
            found |= ids_in_web(path.read_text(encoding="utf-8"))
    for path in (root / ".github" / "workflows").glob("*.yml"):
        found |= ids_in_ci(path.read_text(encoding="utf-8"))
    return found


def problems(root: Path) -> list[str]:
    roadmap = (root / "specification" / "ROADMAP.md").read_text(encoding="utf-8")
    known = {item["id"] for item in ITEM.finditer(roadmap)}
    if not known:
        return ["no DoD items found in specification/ROADMAP.md"]
    tested = ids_with_a_test(root)
    return [
        f"{item} is ticked but has no test or CI step with its id"
        for item in sorted(items_that_need_a_test(roadmap) - tested)
    ] + [f"{item} is named in a test but is not in the ROADMAP" for item in sorted(tested - known)]


def main() -> int:
    found = problems(ROOT)
    for problem in found:
        print(f"check_criteria: {problem}", file=sys.stderr)
    if not found:
        print("check_criteria: every ticked DoD item has a test")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
