"""The anchor table of ARCHITECTURE.md §Comment anchors as a function of two texts."""

import pytest

from server.services.anchors import move_anchors

AIM = (
    "The aim is a small library for one person. It keeps every document as plain Markdown. "
    "The history shows who changed what."
)
RISK = "The largest risk is the editor. It must not change what the owner did not touch."
COST = "The server costs nothing, because it is the owner's own computer in the home network."
ALL = f"# Plan\n\n{AIM}\n\n{RISK}\n\n{COST}\n"

UKRAINIAN = (
    "Бібліотека зберігає кожен документ як звичайний Markdown. Агент пропонує зміни, "
    "а рішення завжди приймає автор документа."
)


@pytest.mark.parametrize(
    ("what", "new_text", "expected"),
    [
        ("unchanged", ALL, 2),
        ("another block edited", ALL.replace("largest", "smallest"), 2),
        ("moved to the end", f"# Plan\n\n{RISK}\n\n{COST}\n\n{AIM}\n", 4),
        ("a block inserted before it", f"# Plan\n\n{UKRAINIAN}\n\n{AIM}\n\n{RISK}\n\n{COST}\n", 3),
        ("a word changed", ALL.replace("small library", "tiny library"), 2),
        ("shortened to one sentence", ALL.replace(AIM, "The aim is a small library."), 2),
        ("turned into a list", ALL.replace(AIM, "- " + AIM.replace(". ", ".\n- ")), 2),
        ("split in two", ALL.replace("person. It", "person.\n\nIt"), 2),
        ("split, the first part short", ALL.replace("The aim is", "The aim\n\nis"), 2),
        ("merged into the next one", ALL.replace(f"{AIM}\n\n", f"{AIM} "), 2),
        ("merged into the one before", ALL.replace("# Plan\n\n", "# Plan: "), 1),
        ("deleted", ALL.replace(f"{AIM}\n\n", ""), None),
        ("replaced by another one", ALL.replace(AIM, UKRAINIAN), None),
        ("everything deleted", "", None),
    ],
)
def test_the_anchor_of_the_second_block(what: str, new_text: str, expected: int | None) -> None:
    assert move_anchors(ALL, new_text, [2]) == {2: expected}, what


@pytest.mark.parametrize("block", [AIM, UKRAINIAN, "The end of the story.", "See below."])
def test_a_split_at_any_place_leaves_the_comment_on_the_first_part(block: str) -> None:
    text = f"# Plan\n\n{block}\n\n{RISK}\n"
    for place in range(1, len(block)):
        parts = f"{block[:place].rstrip()}\n\n{block[place:].lstrip()}"
        assert move_anchors(text, text.replace(block, parts), [2]) == {2: 2}, parts


def test_a_deleted_block_does_not_take_the_place_of_its_edited_neighbour() -> None:
    new = ALL.replace(f"{AIM}\n\n", "").replace("largest risk", "greatest risk")
    assert move_anchors(ALL, new, [2, 3]) == {2: None, 3: 2}


def test_a_new_heading_does_not_take_the_comment_of_the_paragraph_under_it() -> None:
    new = ALL.replace(AIM, f"## Markdown\n\n{AIM.replace('small', 'tiny')}")
    assert move_anchors(ALL, new, [2]) == {2: 3}


def test_a_short_block_is_found_word_for_word() -> None:
    text = f"## Risk\n\n{RISK}\n\n{COST}\n"
    assert move_anchors(text, text.replace("## Risk", "## Risks"), [1]) == {1: 1}
    assert move_anchors(text, text.replace("## Risk\n\n", "**Risk.** "), [1]) == {1: 1}
    assert move_anchors(text, text.replace("## Risk\n\n", ""), [1]) == {1: None}


def test_the_marks_of_a_table_do_not_make_two_tables_alike() -> None:
    first = "| Place | Price |\n| --- | --- |\n| Lviv | 300 |\n| Kyiv | 500 |"
    second = "| Name | Phone |\n| --- | --- |\n| Olena | 77 |\n| Taras | 81 |"
    assert move_anchors(first, second, [1]) == {1: None}
    assert move_anchors(first, first.replace("300", "350"), [1]) == {1: 1}


def test_of_equal_blocks_the_neighbours_decide() -> None:
    text = f"# One\n\nSee below.\n\n{AIM}\n\n# Two\n\nSee below.\n\n{RISK}\n"
    without_first = text.replace("See below.\n\n", "", 1)
    assert move_anchors(text, without_first, [2, 5]) == {2: None, 5: 4}


def test_a_block_without_words_can_have_a_comment() -> None:
    text = f"{AIM}\n\n---\n\n{RISK}\n"
    assert move_anchors(text, f"{RISK}\n\n{text}", [2]) == {2: 3}
    assert move_anchors(text, text.replace("---\n\n", ""), [2]) == {2: None}


def test_a_different_line_end_is_no_change() -> None:
    text = f"- one\n- two\n\n{AIM}\n"
    assert move_anchors(text, text.replace("\n", "\r\n"), [1, 2]) == {1: 1, 2: 2}


def test_a_number_outside_the_text_has_no_block() -> None:
    assert move_anchors(ALL, ALL, [0, 5]) == {0: None, 5: None}
