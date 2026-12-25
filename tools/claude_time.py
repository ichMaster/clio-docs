#!/usr/bin/env python3
"""Measure how long Claude Code worked on this repository.

Reads the Claude Code session logs of this project on this computer. The time of
one turn runs from the user's message to Claude's last action before the next
message, so the time the user spends reading or away is not counted. Time spent
waiting for the user's permission inside a turn is counted.

    python3 tools/claude_time.py
    python3 tools/claude_time.py --since 2026-12-24T18:00 --until 2026-12-25

Times without a zone are local. Nothing is sent anywhere.
"""

import argparse
import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

NOT_A_PROMPT = (
    "<local-command",
    "<command-name>/model",
    "<command-message>model",
    "[Request interrupted",
)


def moment(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone()


def prompt_text(event):
    """Return the text of a message typed by the user, or None for other events."""
    if event.get("type") != "user" or event.get("isMeta") or event.get("isSidechain"):
        return None
    content = event.get("message", {}).get("content", "")
    if isinstance(content, list):
        if any(part.get("type") == "tool_result" for part in content):
            return None
        content = " ".join(part.get("text", "") for part in content if part.get("type") == "text")
    content = content.strip()
    return None if not content or content.startswith(NOT_A_PROMPT) else content


def turns(log):
    """Yield (start, end, prompt) for every turn in one session log."""
    start = end = prompt = None
    for line in log.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue  # the last line can be incomplete while a session is running
        if event.get("type") not in ("user", "assistant") or "timestamp" not in event:
            continue
        text = prompt_text(event)
        if text is not None:
            if start:
                yield start, end, prompt
            start = end = moment(event["timestamp"])
            prompt = text
        elif start and not event.get("isMeta"):
            is_result = event["type"] == "user" and isinstance(
                event["message"].get("content"), list
            )
            if event["type"] == "assistant" or is_result:
                end = max(end, moment(event["timestamp"]))
    if start:
        yield start, end, prompt


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--since", type=moment, help="count turns that started at or after this time"
    )
    parser.add_argument("--until", type=moment, help="count turns that started before this time")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))
    logs = config / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(root))
    found = sorted(turn for log in logs.glob("*.jsonl") for turn in turns(log))
    found = [
        t
        for t in found
        if (not args.since or t[0] >= args.since) and (not args.until or t[0] < args.until)
    ]
    if not found:
        raise SystemExit(f"No turns found in {logs}")

    total = timedelta()
    for start, end, prompt in found:
        total += end - start
        words = (
            " ".join(re.sub(r"<(\w+)[^>]*>.*?</\1>", "", prompt, flags=re.S).split())
            or prompt.split("\n")[0]
        )
        print(
            f"{start:%Y-%m-%d %H:%M}  {(end - start).total_seconds() / 60:6.1f} min  {words[:70]}"
        )
    print(f"{'Total':16}  {total.total_seconds() / 60:6.1f} min in {len(found)} turns")


if __name__ == "__main__":
    main()
