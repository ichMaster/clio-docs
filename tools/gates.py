#!/usr/bin/env python3
"""Run every command from the table in CLAUDE.md §Gates, at the same time, and report the result.

The table is the only list of the gates: this script and CI read it. Uses only the standard library.
"""

import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECTION = re.compile(r"^## Gates\n(?P<body>.*?)(?=^## )", re.MULTILINE | re.DOTALL)
ROW = re.compile(r"^\| (?P<name>[^|]+?) \| `(?P<command>[^`]+)`", re.MULTILINE)


def read_gates(claude_md: str) -> dict[str, str]:
    section = SECTION.search(claude_md)
    return {row["name"]: row["command"] for row in ROW.finditer(section["body"])} if section else {}


def run_gates(gates: dict[str, str], root: Path) -> list[str]:
    """Run the commands and return the names of those that failed."""

    def run(command: str) -> tuple[int, str, float]:
        start = time.monotonic()
        result = subprocess.run(
            command,
            shell=True,
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        return result.returncode, result.stdout, time.monotonic() - start

    failed = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        running = {pool.submit(run, command): name for name, command in gates.items()}
        for done in as_completed(running):
            name = running[done]
            code, output, seconds = done.result()
            print(f"{'ok  ' if code == 0 else 'FAIL'} {name} ({seconds:.0f} s)", flush=True)
            if code != 0:
                failed.append(name)
                print(f"$ {gates[name]}\n{output}", flush=True)
    return failed


def main() -> int:
    gates = read_gates((ROOT / "CLAUDE.md").read_text(encoding="utf-8"))
    if not gates:
        print("gates: no commands found in CLAUDE.md §Gates", file=sys.stderr)
        return 1
    failed = run_gates(gates, ROOT)
    print(f"gates: {len(gates) - len(failed)} of {len(gates)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
