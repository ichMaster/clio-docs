"""The changes an agent sends, and the merge with what happened to the document meanwhile
(ARCHITECTURE.md §Creating a proposal and §Accepting a proposal)."""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from server.services.blocks import Block, parts_of


@dataclass(frozen=True)
class Change:
    action: Literal["replace", "insert_after", "delete"]
    block: int  # counted from 1; 0 with `insert_after` is the start of the document
    text: str = ""


Problem = Literal["no_such_block", "changed_twice", "no_text", "joins_block", "joins_neighbours"]


class ChangeRefused(Exception):
    """The changes cannot be applied because of what is wrong at `block`."""

    def __init__(self, problem: Problem, block: int, blocks: int) -> None:
        super().__init__(problem)
        self.problem = problem
        self.block = block
        self.blocks = blocks  # how many the text has


@dataclass(frozen=True)
class Conflict:
    """A place that was changed on both sides."""

    current: str
    proposed: str
    block: int  # in the current text: where it is, or after which it was


@dataclass(frozen=True)
class Merge:
    text: str | None  # nothing when the proposal is out of date
    conflicts: tuple[Conflict, ...] = ()


@dataclass(frozen=True)
class _Edit:
    """Other text in the place of `parts[first:after]`; an insertion when both are equal."""

    first: int
    after: int
    text: str
    separator: str = ""  # between an inserted text and the part before it
    keys: tuple[str, ...] = ()  # of the units in the text
    block: int = 0  # the number in the agent's change


@dataclass(frozen=True)
class _Piece:
    """A part of the edited text: one that stayed as it was, or the text of an edit."""

    start: int
    end: int
    part: int | None
    edit: _Edit | None


@dataclass(frozen=True)
class _Hunk:
    """The units `base[first:after]` became `new[new_first:new_after]`."""

    first: int
    after: int
    new_first: int
    new_after: int

    def overlaps(self, other: "_Hunk") -> bool:
        """Both changed the same unit, or one inserted something inside what the other changed."""
        return self.first < other.after and other.first < self.after


def apply_changes(text: str, changes: Iterable[Change]) -> str:
    """The text with some blocks replaced, inserted or deleted. The others stay as they are."""
    elements = parts_of(text).elements
    places = [i for i, element in enumerate(elements) if element.kind != "definition"]
    edits = []
    changed = set()
    for change in changes:
        if not (0 if change.action == "insert_after" else 1) <= change.block <= len(places):
            raise ChangeRefused("no_such_block", change.block, len(places))
        new = "" if change.action == "delete" else _clean(change.text, text)
        if not new and change.action != "delete":
            raise ChangeRefused("no_text", change.block, len(places))
        if change.action == "insert_after":
            place = places[change.block - 1] + 1 if change.block else 0
            if place == 0 and elements and elements[0].kind == "yaml":
                place = 1  # front matter is only front matter at the very start
            edits.append(_Edit(place, place, new, _line_end(text) * 2, block=change.block))
            continue
        if change.block in changed:
            raise ChangeRefused("changed_twice", change.block, len(places))
        changed.add(change.block)
        place = places[change.block - 1]
        edits.append(_Edit(place, place + 1, new, block=change.block))

    wrong = edits[0]
    for with_blank_lines in (False, True):
        result, pieces = _edit(text, elements, edits, with_blank_lines)
        found = {
            (element.kind, element.start, element.end) for element in parts_of(result).elements
        }
        kept = [(piece, piece.part) for piece in pieces if piece.part is not None]
        lost = next(
            (
                (part, any(start == piece.start for _, start, _ in found))
                for piece, part in kept
                if (elements[part].kind, piece.start, piece.end) not in found
            ),
            None,
        )
        if lost is None:
            return result
        wrong = _cause(edits, *lost)
    problem: Problem = "joins_block" if wrong.text else "joins_neighbours"
    raise ChangeRefused(problem, wrong.block, len(places))


def _cause(edits: list[_Edit], part: int, goes_on: bool) -> _Edit:
    """The edit because of which a part is no longer there as it was.

    If the part still begins where it did, it goes on into what follows, so the edit after it is the
    cause. Otherwise it became a part of the text before it.
    """
    edits = sorted(edits, key=lambda edit: (edit.first, edit.after))
    before = [edit for edit in edits if edit.after <= part]
    after = [edit for edit in edits if edit.first > part]
    return after[0] if after and (goes_on or not before) else before[-1]


def merge(base: str, current: str, proposed: str) -> Merge:
    """Put the changes that lead from `base` to `proposed` into `current`."""
    if current in (base, proposed):
        return Merge(proposed)
    ours, theirs = _hunks(base, proposed), _hunks(base, current)
    waiting = [hunk for hunk in ours if not _is_done(hunk, proposed, theirs, current)]
    both = [
        (min(hunk.first, other.first), max(hunk.after, other.after))
        for hunk in waiting
        for other in theirs
        if hunk.overlaps(other)
    ]
    if not both:
        units, new_units = parts_of(current).units, parts_of(proposed).units
        edits = [
            _hunk_edit(hunk, theirs, current, proposed, new_units[hunk.new_first : hunk.new_after])
            for hunk in waiting
        ]
        edits += _small_edits(base, current, proposed, ours, theirs)
        for with_blank_lines in (False, True):
            result, pieces = _edit(current, units, edits, with_blank_lines)
            expected = [
                key
                for piece in pieces
                for key in (
                    piece.edit.keys if piece.edit else (_key(current, units[piece.part or 0]),)
                )
            ]
            if _keys(result) == expected:
                return Merge(result)
        # The new text joins a neighbour that was changed, such as a list next to a new list.
        both = [(hunk.first, hunk.after) for hunk in waiting]
    return Merge(
        None,
        tuple(
            Conflict(
                _span(current, place, theirs),
                _span(proposed, place, ours),
                _block_at(current, _place(place[0], theirs, after_insertion=place[0] < place[1])),
            )
            for place in _joined(both)
        ),
    )


def _edit(
    text: str, parts: Sequence[Block], edits: Sequence[_Edit], with_blank_lines: bool
) -> tuple[str, list[_Piece]]:
    """The edited text and what it consists of.

    `with_blank_lines` puts an empty line at both sides of every edit. Without one, a paragraph can
    become a part of the block before it.
    """
    # gaps[i] is what stands before part i; the last one is the end of the text.
    ends = [0, *(part.end for part in parts)]
    starts = [*(part.start for part in parts), len(text)]
    gaps = [text[end:start] for end, start in zip(ends, starts, strict=True)]
    blank = _line_end(text) * 2
    result: list[str] = []
    pieces: list[_Piece] = []
    length = 0

    def add(gap: str, new: str, part: int | None, edit: _Edit | None) -> None:
        nonlocal length
        last = pieces[-1].part if pieces else None
        follows = part is not None and last is not None and part == last + 1
        if pieces and with_blank_lines and not follows and gap.count("\n") < 2:
            gap = blank
        result.extend((gap, new))
        length += len(gap) + len(new)
        pieces.append(_Piece(length - len(new), length, part, edit))

    place, gap = 0, gaps[0]
    end = _Edit(len(parts), len(parts), "")
    for edit in [*sorted(edits, key=lambda edit: (edit.first, edit.after)), end]:
        for i in range(place, edit.first):
            add(gap, text[parts[i].start : parts[i].end], i, None)
            gap = gaps[i + 1]
        place = edit.after
        if edit.first == edit.after:
            if edit.text and pieces:
                add(edit.separator, edit.text, None, edit)
            elif edit.text:
                add(gap, edit.text, None, edit)
                gap = edit.separator if parts else ""
        elif edit.text:
            add(gap, edit.text, None, edit)
            gap = gaps[edit.after]
        elif edit.after == len(parts) or (
            pieces and gaps[edit.after].count("\n") > gap.count("\n")
        ):
            gap = gaps[edit.after]
    return "".join([*result, gap]), pieces


def _hunk_edit(
    hunk: _Hunk, theirs: list[_Hunk], current: str, proposed: str, new: Sequence[Block]
) -> _Edit:
    first = _place(hunk.first, theirs)
    after = first + hunk.after - hunk.first
    if not new:
        return _Edit(first, after, "")
    units = parts_of(proposed).units
    separator = _line_end(current) * 2
    if hunk.new_first > 0:
        separator = proposed[units[hunk.new_first - 1].end : new[0].start]
    elif hunk.new_after < len(units):
        separator = proposed[new[-1].end : units[hunk.new_after].start]
    return _Edit(
        first,
        after,
        _with_line_ends(proposed[new[0].start : new[-1].end], current),
        _with_line_ends(separator, current),
        tuple(_key(proposed, unit) for unit in new),
    )


def _small_edits(
    base: str, current: str, proposed: str, ours: list[_Hunk], theirs: list[_Hunk]
) -> list[_Edit]:
    """Changes that are none for the merge: the number of a list item, the padding of a table.

    They are taken over where the current text still has the old ones.
    """
    units, new_units = parts_of(base).units, parts_of(proposed).units
    current_units = parts_of(current).units
    changed = {i for hunk in [*ours, *theirs] for i in range(hunk.first, hunk.after)}
    edits = []
    for i, unit in enumerate(units):
        if i in changed:
            continue
        new, place = new_units[_place(i, ours)], _place(i, theirs)
        old_text, new_text = base[unit.start : unit.end], proposed[new.start : new.end]
        now = current_units[place]
        if old_text != new_text and current[now.start : now.end] == old_text:
            edits.append(_Edit(place, place + 1, new_text, keys=(_key(proposed, new),)))
    return edits


def _hunks(base: str, new: str) -> list[_Hunk]:
    hunks = []
    matcher = SequenceMatcher(None, _keys(base), _keys(new), autojunk=False)
    for action, first, after, new_first, new_after in matcher.get_opcodes():
        if action == "equal":
            continue
        if after - first == new_after - new_first:
            # As many units as before: each was edited by itself.
            count = after - first
            hunks += [
                _Hunk(first + i, first + i + 1, new_first + i, new_first + i + 1)
                for i in range(count)
            ]
        else:
            hunks.append(_Hunk(first, after, new_first, new_after))
    return hunks


def _is_done(hunk: _Hunk, proposed: str, theirs: list[_Hunk], current: str) -> bool:
    """The current text already has this change."""
    new = _keys(proposed)[hunk.new_first : hunk.new_after]
    return any(
        (hunk.first, hunk.after) == (other.first, other.after)
        and new == _keys(current)[other.new_first : other.new_after]
        for other in theirs
    )


def _place(place: int, hunks: list[_Hunk], after_insertion: bool = True) -> int:
    """Where the boundary before unit `place` of the base is in the new text."""
    result = place
    for hunk in hunks:
        if hunk.after > place or (not after_insertion and hunk.first == place):
            break
        result = hunk.new_after + place - hunk.after
    return result


def _joined(places: list[tuple[int, int]]) -> list[tuple[int, int]]:
    result: list[tuple[int, int]] = []
    for first, after in sorted(set(places)):
        if result and first < result[-1][1]:
            result[-1] = (result[-1][0], max(after, result[-1][1]))
        else:
            result.append((first, after))
    return result


def _span(text: str, place: tuple[int, int], hunks: list[_Hunk]) -> str:
    """What stands in the text where the base had the units of `place`."""
    first = _place(place[0], hunks, after_insertion=place[0] < place[1])
    after = _place(place[1], hunks, after_insertion=place[0] == place[1])
    units = parts_of(text).units[first:after]
    return text[units[0].start : units[-1].end] if units else ""


def _block_at(text: str, unit: int) -> int:
    """The number of the block with this unit, or of the last one."""
    parts = parts_of(text)
    start = parts.units[unit].start if unit < len(parts.units) else len(text)
    blocks = [part for part in parts.elements if part.kind != "definition"]
    return max(1, sum(block.start <= start for block in blocks))


def _keys(text: str) -> list[str]:
    return [_key(text, unit) for unit in parts_of(text).units]


def _key(text: str, unit: Block) -> str:
    """Two units with the same key are the same for the merge."""
    content = text[unit.start : unit.end].replace("\r\n", "\n")
    if unit.kind == "item":
        content = re.sub(r"^([ \t]*)\d+([.)])", r"\1\2", content)
    elif unit.kind in ("header", "row"):
        content = re.sub(r"[ \t]*\|[ \t]*", "|", content.strip())
        content = re.sub(r"\n.*", lambda row: re.sub("-+", "-", row[0]), content)
    return f"{unit.kind}:{content}"


def _clean(new: str, text: str) -> str:
    new = re.sub(r"\A(?:[ \t]*\r?\n)+", "", new).rstrip()
    return _with_line_ends(new, text)


def _with_line_ends(new: str, text: str) -> str:
    return new.replace("\r\n", "\n").replace("\n", _line_end(text))


def _line_end(text: str) -> str:
    return "\r\n" if re.match(r"[^\n]*\r\n", text) else "\n"
