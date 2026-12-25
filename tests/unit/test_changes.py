"""Applying an agent's changes, and the merge units of ARCHITECTURE.md §Accepting a proposal."""

import random
from pathlib import Path

import pytest

from server.services.blocks import blocks_of, parts_of
from server.services.changes import Change, ChangeRefused, Conflict, Merge, apply_changes, merge

SAMPLES = sorted((Path(__file__).resolve().parents[2] / "samples").glob("*.md"))

TEXT = """\
# Plan
One paragraph.

[ref]: https://example.com

- first
- second
  with a line
- third

| Room  | Seats |
|-------|------:|
| Blue  | 10    |
| Green | 20    |

The end.
"""


def refused(text: str, *changes: Change) -> tuple[str, int]:
    with pytest.raises(ChangeRefused) as error:
        apply_changes(text, changes)
    assert error.value.blocks == len(blocks_of(text))
    return error.value.problem, error.value.block


def test_only_the_listed_blocks_change() -> None:
    new = apply_changes(
        TEXT,
        [
            Change("replace", 2, "\nAnother paragraph.\n\n"),
            Change("delete", 4),
            Change("insert_after", 5, "More."),
            Change("insert_after", 0, "First."),
        ],
    )
    table = TEXT[TEXT.index("| Room") : TEXT.index("The end")]
    expected = (
        TEXT.replace("One", "Another").replace(table, "").replace("# Plan", "First.\n\n# Plan")
    )
    assert new == expected + "\nMore.\n"


def test_front_matter_stays_at_the_start() -> None:
    text = "---\na: 1\n---\n\nText\n"
    new = apply_changes(text, [Change("insert_after", 0, "# Title")])
    assert new == "---\na: 1\n---\n\n# Title\n\nText\n"


def test_the_line_ends_of_the_document_are_used() -> None:
    text = "one\r\n\r\ntwo\r\n"
    assert apply_changes(text, [Change("replace", 1, "a\nb")]) == "a\r\nb\r\n\r\ntwo\r\n"
    assert apply_changes(text, [Change("insert_after", 2, "c")]) == f"{text}\r\nc\r\n".replace(
        "\r\n\r\nc", "\r\nc", 0
    )


def test_an_empty_document_gets_its_first_block() -> None:
    assert apply_changes("", [Change("insert_after", 0, "# Title\n\nText")]) == "# Title\n\nText"


def test_all_blocks_can_be_deleted() -> None:
    assert apply_changes("one\n\ntwo\n", [Change("delete", 1), Change("delete", 2)]) == "\n"


def test_a_paragraph_is_parted_from_a_block_without_an_empty_line() -> None:
    new = apply_changes("# Title\nText\n", [Change("replace", 1, "No heading")])
    assert new == "No heading\n\nText\n"


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ([Change("replace", 6, "x")], ("no_such_block", 6)),
        ([Change("delete", 0)], ("no_such_block", 0)),
        ([Change("insert_after", -1, "x")], ("no_such_block", -1)),
        ([Change("replace", 2, " \n ")], ("no_text", 2)),
        ([Change("delete", 2), Change("replace", 2, "x")], ("changed_twice", 2)),
        # The next blocks would not stay as they are.
        ([Change("insert_after", 3, "- fourth")], ("joins_block", 3)),
        ([Change("replace", 1, "# Ok"), Change("replace", 4, "- fourth")], ("joins_block", 4)),
        ([Change("delete", 1), Change("replace", 2, "```\nopen")], ("joins_block", 2)),
    ],
)
def test_changes_that_are_refused(changes: list[Change], expected: tuple[str, int]) -> None:
    assert refused(TEXT, *changes) == expected


def test_a_block_between_two_lists_cannot_be_deleted_alone() -> None:
    text = "Pros:\n\n- cheap\n\nCons:\n\n- old\n"
    assert refused(text, Change("delete", 3)) == ("joins_neighbours", 3)
    # The change that is far from the lists is not the wrong one.
    assert refused(text, Change("replace", 1, "Good:"), Change("delete", 3)) == (
        "joins_neighbours",
        3,
    )
    both = [Change("replace", 2, "- cheap\n- old"), Change("delete", 3), Change("delete", 4)]
    assert apply_changes(text, both) == "Pros:\n\n- cheap\n- old\n"


@pytest.mark.parametrize("path", SAMPLES, ids=lambda path: path.stem)
def test_every_block_of_a_sample_can_be_replaced_alone(path: Path) -> None:
    text = path.read_bytes().decode()
    for number, block in enumerate(blocks_of(text), 1):
        new = apply_changes(text, [Change("replace", number, "# EDITED")])
        assert new == text[: block.start] + "# EDITED" + text[block.end :]


@pytest.mark.parametrize(
    ("what", "ours", "theirs"),
    [
        ("different paragraphs", ("One par", "1 par"), ("The end", "An end")),
        ("neighbouring blocks", ("# Plan", "# Plans"), ("One par", "1 par")),
        ("items of one list", ("- first", "- 1st"), ("- third", "- 3rd")),
        ("neighbouring items", ("- first", "- 1st"), ("with a line", "with another line")),
        ("rows of one table", ("| 10 ", "| 11 "), ("| 20 ", "| 22 ")),
        ("the header and a row", ("Seats", "Chairs"), ("| 20 ", "| 22 ")),
        ("a new item and an edit", ("- first\n", "- first\n- new\n"), ("- second", "- 2nd")),
        ("a new row and an edit", ("| 20    |\n", "| 20    |\n| Red | 5 |\n"), ("| 20 ", "| 22 ")),
        ("a deleted item and an edit", ("- first\n", ""), ("- second", "- 2nd")),
        ("a definition and a paragraph", ("example.com", "example.org"), ("One par", "1 par")),
    ],
)
def test_d0_3_2_changes_of_different_units_are_merged(
    what: str, ours: tuple[str, str], theirs: tuple[str, str]
) -> None:
    both = TEXT.replace(*theirs).replace(*ours)
    if ours[0].startswith("| 20"):
        both = TEXT.replace(*ours).replace(*theirs)
    assert merge(TEXT, TEXT.replace(*theirs), TEXT.replace(*ours)) == Merge(both), what
    assert merge(TEXT, TEXT.replace(*ours), TEXT.replace(*theirs)) == Merge(both), what


@pytest.mark.parametrize(
    ("what", "ours", "theirs", "conflict"),
    [
        (
            "one paragraph",
            ("One", "1"),
            ("paragraph", "text"),
            Conflict("One text.", "1 paragraph.", 2),
        ),
        (
            "one item",
            ("second", "2nd"),
            ("a line", "two lines"),
            Conflict("- second\n  with two lines", "- 2nd\n  with a line", 3),
        ),
        (
            "one row",
            ("| 10 ", "| 11 "),
            ("Blue", "Navy"),
            Conflict("| Navy  | 10    |", "| Blue  | 11    |", 4),
        ),
        (
            "deleted here, edited there",
            ("The end.\n", ""),
            ("The end", "An end"),
            Conflict("An end.", "", 5),
        ),
        (
            "edited here, deleted there",
            ("- second", "- 2nd"),
            ("- second\n  with a line\n", ""),
            Conflict("", "- 2nd\n  with a line", 3),
        ),
        (
            "new text inside something that was deleted",
            ("- first\n", "- first\n- new\n"),
            ("- first\n- second\n  with a line\n- third\n\n", ""),
            Conflict("", "- first\n- new\n- second\n  with a line\n- third", 3),
        ),
    ],
)
def test_d0_3_3_a_unit_changed_on_both_sides_is_a_conflict(
    what: str, ours: tuple[str, str], theirs: tuple[str, str], conflict: Conflict
) -> None:
    result = merge(TEXT, TEXT.replace(*theirs), TEXT.replace(*ours))
    assert result == Merge(None, (conflict,)), what


def test_new_blocks_at_one_place_are_both_kept() -> None:
    current = TEXT.replace("The end.", "Mine.\n\nThe end.")
    proposed = TEXT.replace("The end.", "Theirs.\n\nThe end.")
    both = TEXT.replace("The end.", "Mine.\n\nTheirs.\n\nThe end.")
    assert merge(TEXT, current, proposed) == Merge(both)


def test_a_change_that_is_already_there_is_not_made_again() -> None:
    proposed = TEXT.replace("One", "1").replace("- third\n", "- third\n- fourth\n")
    current = proposed.replace("The end", "An end")
    assert merge(TEXT, current, proposed) == Merge(current)


def test_other_padding_of_a_table_is_no_change() -> None:
    """An agent often sends the whole table with other spaces."""
    table = "| Room | Seats |\n| --- | ---: |\n| Blue | 10 |\n| Green | 25 |"
    proposed = apply_changes(TEXT, [Change("replace", 4, table)])
    current = TEXT.replace("Blue ", "Navy ")
    merged = merge(TEXT, current, proposed).text
    assert merged is not None
    assert "| Navy  | 10    |\n| Green | 25 |\n" in merged
    assert "| Room | Seats |\n| --- | ---: |\n" in merged


def test_new_numbers_of_a_list_are_no_change() -> None:
    base = "1. one\n2. two\n3. three\n\ntext\n"
    proposed = "1. one\n2. new\n3. two\n4. three\n\ntext\n"
    assert merge(base, base.replace("text", "word"), proposed) == Merge(
        proposed.replace("text", "word")
    )
    assert merge(base, base.replace("three", "3"), proposed) == Merge(
        "1. one\n2. new\n3. two\n3. 3\n\ntext\n"
    )


def test_new_text_that_would_become_a_part_of_other_new_text_is_a_conflict() -> None:
    result = merge("one\n", "one\n\n```\nnever closed\n", "one\n\ntwo\n")
    assert result == Merge(None, (Conflict("```\nnever closed", "two", 2),))


def test_the_same_text_on_both_sides() -> None:
    assert merge(TEXT, TEXT, "new\n") == Merge("new\n")
    assert merge(TEXT, "new\n", "new\n") == Merge("new\n")


def test_random_edits_of_different_units_keep_every_word() -> None:
    """Each side changes its own units; the result has the changes of both and nothing else."""
    pick = random.Random(3)
    for path in SAMPLES:
        base = path.read_bytes().decode()
        units = [unit for unit in parts_of(base).units if unit.kind in ("paragraph", "item", "row")]
        for _ in range(30):
            chosen = pick.sample(units, min(len(units), pick.randint(2, 6)))
            sides = [chosen[::2], chosen[1::2]]

            def edit(units: list, words: str, text: str = base) -> str:
                for unit in sorted(units, key=lambda unit: -unit.start):
                    end = unit.start + len(text[unit.start : unit.end].rstrip(" |\t\r\n"))
                    text = text[:end] + words + text[end:]
                return text

            current, proposed = edit(sides[0], " MINE"), edit(sides[1], " THEIRS")
            merged = merge(base, current, proposed)
            if any(
                len(parts_of(text).units) != len(parts_of(base).units)
                for text in (current, proposed)
            ):
                continue
            assert merged.text is not None, (path.name, current, proposed)
            assert merged.text.replace(" MINE", "").replace(" THEIRS", "") == base
            assert merged.text.count(" MINE") == len(sides[0])
            assert merged.text.count(" THEIRS") == len(sides[1])
