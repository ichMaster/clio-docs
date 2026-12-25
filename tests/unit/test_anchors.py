"""The anchor table of ARCHITECTURE.md §Comment anchors as a function of two texts."""

import time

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


ACCEPTING = (
    "Several comments are often open at once, so accepting a proposal makes the others out of date."
)
DESIGN = "The weekly meeting of the design team is on Monday at ten in the small room."
SALES = "The weekly meeting of the sales team is on Friday at ten in the small room."


def test_a_heading_with_words_of_the_paragraph_does_not_take_its_comment() -> None:
    heading = "## Accepting a proposal"
    text = f"{heading}\n\n{ACCEPTING}\n\n{RISK}\n"
    edited = ACCEPTING.replace("often", "usually")
    for new_heading in (f"{heading} (A3)", "## Accepting one proposal"):
        new = text.replace(heading, new_heading).replace(ACCEPTING, edited)
        assert move_anchors(text, new, [1, 2]) == {1: 1, 2: 2}
    # The same when the heading is new.
    without = f"{ACCEPTING}\n\n{RISK}\n"
    new = f"{heading} (A3)\n\n{edited}\n\n{RISK}\n"
    assert move_anchors(without, new, [1]) == {1: 2}


def test_of_two_similar_blocks_each_keeps_its_comment() -> None:
    text = f"{DESIGN}\n\n{SALES}\n"
    new = text.replace("Monday", "Tuesday").replace("Friday", "Thursday")
    assert move_anchors(text, new, [1, 2]) == {1: 1, 2: 2}
    # One is deleted and the other edited.
    assert move_anchors(text, SALES.replace("ten", "nine"), [1, 2]) == {1: None, 2: 1}
    assert move_anchors(text, DESIGN.replace("ten", "nine"), [1, 2]) == {1: 1, 2: None}
    # Both are now one block.
    joined = f"{DESIGN} {SALES.replace('ten', 'nine')}"
    assert move_anchors(text, joined, [1, 2]) == {1: 1, 2: 1}


def test_the_comment_of_a_deleted_heading_does_not_go_to_a_paragraph_with_its_words() -> None:
    text = f"## Budget\n\nThe budget is 100 euro.\n\n{RISK}\n"
    edited = text.replace("100", "200")
    assert move_anchors(text, edited, [1, 2]) == {1: 1, 2: 2}
    assert move_anchors(text, edited.replace("## Budget\n\n", ""), [1, 2]) == {1: None, 2: 1}
    renamed = edited.replace("## Budget", "## Money we have")
    assert move_anchors(text, renamed, [1, 2]) == {1: None, 2: 2}
    long = "## The budget of the whole trip\n\nThe budget of the whole trip is 100 euro.\n"
    new = "The budget of the whole trip is 200 euro.\n"
    assert move_anchors(long, new, [1, 2]) == {1: None, 2: 1}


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


def test_what_an_accepted_proposal_wrote_anew_is_the_same_block() -> None:
    def moved(new_text: str, *numbers: int) -> list[int | None]:
        return list(move_anchors(ALL, new_text, numbers, is_accepted=True).values())

    assert moved(ALL.replace(AIM, UKRAINIAN), 2, 3) == [2, 3]
    assert moved(ALL.replace(AIM, f"{UKRAINIAN}\n\nІ ще один абзац."), 2, 3) == [2, 4]
    both = ALL.replace(AIM, UKRAINIAN).replace(RISK, "Найбільший ризик несе редактор.")
    assert moved(both, 2, 3) == [2, 3]
    assert moved(ALL.replace(f"{AIM}\n\n", ""), 2) == [None]
    # The first block is deleted, the second one is edited, and a new one follows.
    edited = RISK.replace("largest", "biggest")
    assert moved(ALL.replace(f"{AIM}\n\n{RISK}", f"{edited}\n\n{UKRAINIAN}"), 2, 3) == [None, 2]
    # One text for two blocks: nothing says to which of them it belongs.
    assert moved(ALL.replace(f"{AIM}\n\n{RISK}", UKRAINIAN), 2, 3) == [None, None]


def test_many_similar_blocks_that_all_changed_are_compared_quickly() -> None:
    old = [
        f"The meeting about topic number {i} was held on day {i % 30} by the team of the project"
        for i in range(300)
    ]
    new = [text.replace("held", "organised") for text in old]
    numbers = list(range(5, 15))
    start = time.process_time()
    moved = move_anchors("\n\n".join(old), "\n\n".join(new), numbers)
    # Every change of the text waits for this. It took 17 s before the comparisons were kept.
    assert time.process_time() - start < 3
    assert moved == {number: number for number in numbers}
