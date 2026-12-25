"""Where the block of a comment is in a newer text (ARCHITECTURE.md §Comment anchors)."""

import re
from collections import Counter
from collections.abc import Callable, Iterable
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
    """The text of a block without its marks, and its sequences of three and of six characters.

    Two blocks are compared by sets of numbers, because there can be very many pairs of blocks. Each
    number stands for a sequence that is there for the first, second, … time.
    """

    text: str
    short: frozenset[int]
    long: frozenset[int]
    counts: Counter[str]  # of the long sequences


_Compare = Callable[[_Words, _Words], float]


def block_texts(text: str) -> list[str]:
    return [text[block.start : block.end].replace("\r\n", "\n") for block in blocks_of(text)]


def move_anchors(
    old_text: str, new_text: str, numbers: Iterable[int], *, is_accepted: bool = False
) -> dict[int, int | None]:
    """The new number of each block, or `None` for a block that was deleted. Counted from 1.

    An accepted proposal can write a block anew, for example in another language. Then the new text
    stands in the place of the old one, and the two need nothing in common.
    """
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
            if found is None and is_accepted:
                found = search.in_its_place(place)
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
        numbers: dict[tuple[str, int], int] = {}
        self._old = {i: _words(old_texts[i], numbers) for i in old}
        self._new = {j: _words(new_texts[j], numbers) for j in new}
        self._in_gap: dict[int, list[int]] = {}
        for i, gap in old.items():
            self._in_gap.setdefault(gap, []).append(i)
        self._origins: dict[tuple[int, _Compare], tuple[float, _Words] | None] = {}

    def find(self, place: int) -> int | None:
        block = self._old[place]
        gap = self._old_gaps[place]
        near = [j for j, new_gap in self._new_gaps.items() if new_gap == gap]
        for j in near:
            if j + 1 in near and _is_split(block, self._new[j], self._new[j + 1]):
                return j
        far = [j for j, new_gap in self._new_gaps.items() if new_gap != gap]
        parts = self._parts(place, near)
        if sum(_common(block.long, self._new[j].long) for j in parts) >= MOVED:
            return parts[0]
        found = self._best(place, near, IN_PLACE)
        return self._best(place, far, MOVED) if found is None else found

    def in_its_place(self, place: int) -> int | None:
        """The new block where this one was, if it is certain which one that is."""
        gap = self._old_gaps[place]
        gone = self._in_gap[gap]
        come = [j for j, new_gap in self._new_gaps.items() if new_gap == gap]
        if not come or len(gone) not in (1, len(come)):
            return None
        there = come[gone.index(place)]
        origin = self._origin(there, _likeness)
        is_other = origin and origin[0] >= IN_PLACE and origin[1] is not self._old[place]
        return None if is_other else there

    def _parts(self, place: int, candidates: list[int]) -> list[int]:
        """The new blocks that were split off this one. Each has a part of it that no other has."""
        block = self._old[place]
        rest = block.counts
        parts = []
        for j in sorted(candidates, key=lambda j: -len(self._new[j].text)):
            new = self._new[j]
            if _is_part(new, block, rest) and not self._other_origin(place, j, _is_from):
                parts.append(j)
                rest = rest - new.counts
        return sorted(parts)

    def _best(self, place: int, candidates: list[int], threshold: float) -> int | None:
        block = self._old[place]
        merged = {j for j in candidates if self._is_merged(place, j)}
        scores = {j: 1.0 if j in merged else _likeness(block, self._new[j]) for j in candidates}
        for j in sorted(candidates, key=lambda j: -scores[j]):
            if scores[j] < threshold:
                break
            if j in merged or not self._other_origin(place, j, _likeness):
                return j
        return None

    def _is_merged(self, place: int, candidate: int) -> bool:
        """The block is in the new one, besides the block that the new one was before."""
        block, new = self._old[place], self._new[candidate]
        if len(block.text) < SHORT:
            if _count(block.text, new.text) == 0:
                return False
        elif _common(block.long, new.long) < WHOLE:
            return False
        main = self._other_origin(place, candidate, _likeness)
        if main is None:
            return True
        if len(block.text) < SHORT:
            return _count(block.text, new.text) > _count(block.text, main.text)
        return _share(block.counts, new.counts - main.counts) >= WHOLE

    def _other_origin(self, place: int, candidate: int, compare: _Compare) -> _Words | None:
        """Another block that is gone too, if the candidate is more like that one."""
        origin = self._origin(candidate, compare)
        if origin is None or origin[0] <= compare(self._old[place], self._new[candidate]):
            return None
        return origin[1]

    def _origin(self, candidate: int, compare: _Compare) -> tuple[float, _Words] | None:
        """What the candidate is most like. It is the same for all comments, so it is kept."""
        key = (candidate, compare)
        if key not in self._origins:
            new = self._new[candidate]
            gone = [self._old[i] for i in self._in_gap.get(self._new_gaps[candidate], [])]
            scores = [(compare(old, new), old) for old in gone]
            self._origins[key] = max(scores, key=lambda item: item[0], default=None)
        return self._origins[key]


def _words(text: str, numbers: dict[tuple[str, int], int]) -> _Words:
    words = " ".join(re.findall(r"\w+", text.lower())) or text
    short, long = _sequences(words, 3), _sequences(words, 6)
    return _Words(words, _numbered(short, numbers), _numbered(long, numbers), long)


def _sequences(words: str, length: int) -> Counter[str]:
    return Counter(words[i : i + length] for i in range(max(1, len(words) - length + 1)))


def _numbered(counts: Counter[str], numbers: dict[tuple[str, int], int]) -> frozenset[int]:
    return frozenset(
        numbers.setdefault((sequence, n), len(numbers))
        for sequence, count in counts.items()
        for n in range(count)
    )


def _common(block: frozenset[int], other: frozenset[int]) -> float:
    """The part of the block that the other one has too."""
    return len(block & other) / len(block)


def _share(block: Counter[str], other: Counter[str]) -> float:
    """The same as `_common`, for what is left after a part was taken away."""
    return (block & other).total() / block.total()


def _likeness(old: _Words, new: _Words) -> float:
    return 2 * len(old.short & new.short) / (len(old.short) + len(new.short))


def _is_from(old: _Words, new: _Words) -> float:
    """How probable it is that the new block was made from the old one, as a whole or as a part."""
    return _likeness(old, new) + _common(new.long, old.long)


def _count(words: str, text: str) -> int:
    """How often the words are in the text."""
    return f" {text.replace(' ', '  ')} ".count(f" {words.replace(' ', '  ')} ")


def _is_split(old: _Words, first: _Words, second: _Words) -> bool:
    """The old block goes on from the end of the first new one to the beginning of the second.

    Spaces do not count, so the place of the split can also be inside a word.
    """
    start, rest = first.text.replace(" ", ""), second.text.replace(" ", "")
    return old.text.replace(" ", "").startswith(start + rest[:SHORT])


def _is_part(new: _Words, old: _Words, rest: Counter[str]) -> bool:
    """The new block is in the rest of the old one, a short one at its beginning."""
    if len(new.text) < SHORT:
        return f"{old.text} ".startswith(f"{new.text} ")
    return _share(new.counts, rest) >= WHOLE
