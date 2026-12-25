"""Choose the thresholds of comment anchors: `uv run python tools/anchor_threshold.py`.

It edits every paragraph, list and table of the documents in the repository in ways whose right
result is known, and counts how often `move_anchors` is wrong with each threshold. The chosen values
are in `server/services/anchors.py`, the numbers in ARCHITECTURE.md §Comment anchors.
"""

import random
import re
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server.services import anchors  # noqa: E402
from server.services.anchors import block_texts, move_anchors  # noqa: E402

DOCUMENTS = [*ROOT.glob("samples/*.md"), *ROOT.glob("specification/**/*.md")]
SHORTEST = 60  # characters of a block that is edited here


def main() -> None:
    pick = random.Random(1)
    texts = [block_texts(path.read_bytes().decode()) for path in sorted(DOCUMENTS)]
    long = [block for blocks in texts for block in blocks if len(block) >= SHORTEST]
    cases = {name: [make(pick, texts, long) for _ in range(150)] for name, make in CASES.items()}
    print(f"{len(long)} blocks. Wrong results in per cent, 150 tries each:\n")
    names = [f"{place:.2f}/{moved:.2f}" for place, moved in THRESHOLDS]
    print(f"{'in place/moved':32}", *names)
    for name, tries in cases.items():
        row = []
        for anchors.IN_PLACE, anchors.MOVED in THRESHOLDS:
            wrong = sum(move_anchors(old, new, [n])[n] != right for old, new, n, right in tries)
            row.append(f"{100 * wrong / len(tries):9.0f}")
        print(f"{name:32}", *row)


THRESHOLDS = [(0.2, 0.4), (0.25, 0.45), (0.3, 0.5), (0.35, 0.55), (0.4, 0.6), (0.5, 0.7)]

Case = tuple[str, str, int, int | None]
Texts = list[list[str]]


def _case(
    edit: Callable[[random.Random, str, list[str]], list[str]], follows: bool, moved: int = 0
) -> Callable[[random.Random, Texts, list[str]], Case]:
    """Replace one block by others. The next block changes too, as often happens in real use."""

    def make(pick: random.Random, texts: Texts, long: list[str]) -> Case:
        blocks = pick.choice([blocks for blocks in texts if set(blocks) & set(long)])
        place = pick.choice([i for i, block in enumerate(blocks) if len(block) >= SHORTEST])
        after = blocks[place + 1 :]
        if after and len(after[0]) >= SHORTEST:
            after = [_replace_words(pick, after[0], long, 0.2), *after[1:]]
        new = [*blocks[:place], *edit(pick, blocks[place], long), *after]
        old_text, new_text = "\n\n".join(blocks), "\n\n".join(new)
        if len(block_texts(old_text)) != len(blocks) or len(block_texts(new_text)) != len(new):
            return make(pick, texts, long)  # two lists became one, so the numbers are not known
        return old_text, new_text, place + 1, place + 1 + moved if follows else None

    return make


def _under_heading(
    edit: Callable[[random.Random, str, list[str]], list[str]],
) -> Callable[[random.Random, Texts, list[str]], Case]:
    """A heading and the paragraph under it, which is edited, so it could take the comment."""

    def make(pick: random.Random, texts: Texts, long: list[str]) -> Case:
        blocks = pick.choice(texts)
        places = [i for i, b in enumerate(blocks[1:]) if b in long and blocks[i][0] == "#"]
        if not places:
            return make(pick, texts, long)
        place = pick.choice(places)
        under = _replace_words(pick, blocks[place + 1], long, 0.1)
        heading = edit(pick, blocks[place], long)
        new = [*blocks[:place], *heading, under, *blocks[place + 2 :]]
        right = place + 1 if heading else None
        return "\n\n".join(blocks), "\n\n".join(new), place + 1, right

    return make


def _replace_words(pick: random.Random, block: str, long: list[str], share: float) -> str:
    """The other words come from the same documents, so they are about the same things."""
    pool = re.findall(r"\w+", pick.choice(long))
    return re.sub(
        r"\w+", lambda word: pick.choice(pool) if pick.random() < share else word[0], block
    )


def _shorten(pick: random.Random, block: str, _long: list[str]) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", block)
    return [" ".join(parts[: max(1, len(parts) // 2)])]


def _split(pick: random.Random, block: str, _long: list[str]) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", block)
    middle = max(1, len(parts) // 2)
    return [part for part in (" ".join(parts[:middle]), " ".join(parts[middle:])) if part]


CASES = {
    "20 % of the words changed": _case(
        lambda p, b, others: [_replace_words(p, b, others, 0.2)], True
    ),
    "40 % of the words changed": _case(
        lambda p, b, others: [_replace_words(p, b, others, 0.4)], True
    ),
    "60 % of the words changed": _case(
        lambda p, b, others: [_replace_words(p, b, others, 0.6)], True
    ),
    "half of the sentences deleted": _case(_shorten, True),
    "split in two": _case(_split, True),
    "a block inserted before, edited": _case(
        lambda p, b, others: [p.choice(others), _replace_words(p, b, others, 0.2)], True, moved=1
    ),
    "deleted": _case(lambda p, b, others: [], False),
    "a heading, two words added": _under_heading(lambda p, b, others: [f"{b} and more"]),
    "a heading deleted": _under_heading(lambda p, b, others: []),
    "another block in its place": _case(lambda p, b, others: [p.choice(others)], False),
}

if __name__ == "__main__":
    main()
