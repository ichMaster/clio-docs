"""Where the block of a comment is in a newer text (ARCHITECTURE.md §Comment anchors)."""

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher

from server.services.blocks import blocks_of

# How much two blocks must have in common to be one block before and after an edit: less when it
# stands between the same neighbours, more when it would also have been moved. Chosen with
# tools/anchor_threshold.py; the numbers are in ARCHITECTURE.md.
IN_PLACE = 0.3
MOVED = 0.5
# How much of a part of a split block is in the old one, and how much of a block is in the one that
# it was merged into. Compared by longer sequences, because a long text has most of the short ones.
WHOLE = 0.6
# Shorter texts are found in many others by accident, so they must be there word for word.
SHORT = 20


@dataclass(frozen=True)
class _Words:
    """The text of a block without its marks, and its sequences of three and of six characters."""

    text: str
    short: Counter[str]
    long: Counter[str]


def block_texts(text: str) -> list[str]:
    return [text[block.start : block.end].replace("\r\n", "\n") for block in blocks_of(text)]


def move_anchors(old_text: str, new_text: str, numbers: Iterable[int]) -> dict[int, int | None]:
    """The new number of each block, or `None` for a block that was deleted. Counted from 1."""
    old, new = block_texts(old_text), block_texts(new_text)
    places, old_gaps, new_gaps = _unchanged(old, new)
    taken = set(places.values())
    search = _Search(
        old={i: gap for i, gap in enumerate(old_gaps) if i not in places},
        new={j: gap for j, gap in enumerate(new_gaps) if j not in taken},
        old_texts=old,
        new_texts=new,
    )
    result: dict[int, int | None] = {}
    for number in numbers:
        place = number - 1
        found = places.get(place)
        if found is None and 0 <= place < len(old):
            found = search.find(place)
        result[number] = None if found is None else found + 1
    return result


def _unchanged(old: list[str], new: list[str]) -> tuple[dict[int, int], list[int], list[int]]:
    """Blocks with the same text: first those that kept their order, then those that were moved.

    The others get the number of the gap between unchanged blocks in which they are. An edited block
    is in the same gap before and after the edit.
    """
    places: dict[int, int] = {}
    old_gaps, new_gaps = [0] * len(old), [0] * len(new)
    gap = i = j = 0
    for match in SequenceMatcher(None, old, new, autojunk=False).get_matching_blocks():
        old_gaps[i : match.a] = [gap] * (match.a - i)
        new_gaps[j : match.b] = [gap] * (match.b - j)
        places.update({match.a + n: match.b + n for n in range(match.size)})
        i, j, gap = match.a + match.size, match.b + match.size, gap + 1
    taken = set(places.values())
    free: dict[str, list[int]] = {}
    for place, text in enumerate(new):
        if place not in taken:
            free.setdefault(text, []).append(place)
    for place, text in enumerate(old):
        if place not in places and free.get(text):
            places[place] = free[text].pop(0)
    return places, old_gaps, new_gaps


class _Search:
    """Finds what became of a block whose text is not in the new version."""

    def __init__(
        self, old: dict[int, int], new: dict[int, int], old_texts: list[str], new_texts: list[str]
    ) -> None:
        self._old_gaps = old
        self._new_gaps = new
        self._old = {i: _words(old_texts[i]) for i in old}
        self._new = {j: _words(new_texts[j]) for j in new}

    def find(self, place: int) -> int | None:
        block = self._old[place]
        gap = self._old_gaps[place]
        near = [j for j, new_gap in self._new_gaps.items() if new_gap == gap]
        for j in near:
            if j + 1 in near and _is_split(block, self._new[j], self._new[j + 1]):
                return j
        far = [j for j, new_gap in self._new_gaps.items() if new_gap != gap]
        parts = [j for j in near if _is_part(self._new[j], block)]
        if sum(_share(block, self._new[j]) for j in parts) >= MOVED:
            return parts[0]
        found = self._best(place, near, IN_PLACE)
        return self._best(place, far, MOVED) if found is None else found

    def _best(self, place: int, candidates: list[int], threshold: float) -> int | None:
        block = self._old[place]
        scores = {j: _likeness(block, self._new[j]) for j in candidates}
        for j in sorted(candidates, key=lambda j: -scores[j]):
            if scores[j] < threshold:
                break
            if _is_inside(block, self._new[j]) or not self._has_other_origin(place, j, scores[j]):
                return j
        return None

    def _has_other_origin(self, place: int, candidate: int, score: float) -> bool:
        """Another block that is gone too is more like the candidate, so that one was edited."""
        new, gap = self._new[candidate], self._new_gaps[candidate]
        return any(
            other != place and other_gap == gap and _likeness(self._old[other], new) > score
            for other, other_gap in self._old_gaps.items()
        )


def _words(text: str) -> _Words:
    words = " ".join(re.findall(r"\w+", text.lower())) or text
    return _Words(words, _sequences(words, 3), _sequences(words, 6))


def _sequences(words: str, length: int) -> Counter[str]:
    return Counter(words[i : i + length] for i in range(max(1, len(words) - length + 1)))


def _share(block: _Words, other: _Words) -> float:
    """The part of the block that the other one has too."""
    return (block.long & other.long).total() / block.long.total()


def _likeness(old: _Words, new: _Words) -> float:
    if _is_inside(old, new):
        return 1.0
    return 2 * (old.short & new.short).total() / (old.short.total() + new.short.total())


def _is_inside(old: _Words, new: _Words) -> bool:
    """The block was merged into the new one."""
    if len(old.text) < SHORT:
        return f" {old.text} " in f" {new.text} "
    return _share(old, new) >= WHOLE


def _is_split(old: _Words, first: _Words, second: _Words) -> bool:
    """The old block goes on from the end of the first new one to the beginning of the second.

    Spaces do not count, so the place of the split can also be inside a word.
    """
    start, rest = first.text.replace(" ", ""), second.text.replace(" ", "")
    return old.text.replace(" ", "").startswith(start + rest[:SHORT])


def _is_part(new: _Words, old: _Words) -> bool:
    """The new block was split off the old one. A short one only when the old one began with it."""
    if len(new.text) < SHORT:
        return f"{old.text} ".startswith(f"{new.text} ")
    return _share(new, old) >= WHOLE
