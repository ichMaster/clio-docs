"""The table in ARCHITECTURE.md §Comment anchors, for each way in which a version can appear."""

import pytest

from server.services.anchors import block_texts
from server.services.changes import Change
from tests.conftest import Services

LONG = (
    "The meeting is on Monday at ten. Please bring your own cup. The room is on the second floor."
)
TEXT = f"# Plan\n\nIntroduction to the plan.\n\n{LONG}\n\n- milk\n- bread\n\nThe end of the plan.\n"
COMMENTED = 3
ANOTHER = "Now something entirely different."

TABLE = {
    "unchanged": (TEXT.replace("Introduction to", "A few words about"), LONG),
    "moved": (TEXT.replace(f"{LONG}\n\n", "") + f"\n{LONG}\n", LONG),
    "moved by a new block": (f"New first block.\n\n{TEXT}", LONG),
    "edited": (
        TEXT.replace("Monday at ten", "Friday at noon"),
        LONG.replace("Monday at ten", "Friday at noon"),
    ),
    "split into several": (
        TEXT.replace("ten. Please", "ten.\n\nPlease"),
        "The meeting is on Monday at ten.",
    ),
    "merged into another block": (
        TEXT.replace("the plan.\n\nThe meeting", "the plan. The meeting"),
        f"Introduction to the plan. {LONG}",
    ),
    "deleted": (TEXT.replace(f"{LONG}\n\n", ""), None),
    "replaced by another block": (TEXT.replace(LONG, ANOTHER), None),
}


def edit(services: Services, new: str) -> tuple[int, int]:
    document = services.texts.create("Plan", None, TEXT, "imported").id
    comment = services.comment(document, COMMENTED)
    services.texts.save_version(document, "saved", new, 1)
    return document, comment


def accepted_proposal(services: Services, new: str) -> tuple[int, int]:
    document = services.texts.create("Plan", None, TEXT, "imported").id
    comment = services.comment(document, COMMENTED)
    old = [Change("delete", number) for number in range(1, len(block_texts(TEXT)) + 1)]
    services.accept(services.propose(document, Change("insert_after", 0, new), *old))
    return document, comment


def restored_version(services: Services, new: str) -> tuple[int, int]:
    first = services.texts.create("Plan", None, new, "imported")
    services.texts.save_version(first.id, "saved", TEXT, 1)
    comment = services.comment(first.id, COMMENTED)
    services.texts.restore(first.id, first.current_version_id)
    return first.id, comment


@pytest.mark.parametrize("way", [edit, accepted_proposal, restored_version])
@pytest.mark.parametrize(("new", "block"), TABLE.values(), ids=TABLE.keys())
def test_d0_3_1_the_anchor_follows_its_block(
    services: Services, way: object, new: str, block: str | None
) -> None:
    document, comment = way(services, new)
    if way is accepted_proposal and ANOTHER in new:
        block = ANOTHER  # an accepted proposal can write a block anew

    assert services.texts.get(document).text.strip() == new.strip()
    item = services.item(document, comment)
    if block is None:
        assert (item.state, item.close_reason) == ("closed", "block_deleted")
        assert item.block_index is None
    else:
        assert (item.state, item.block_text) == ("open", block)
        assert item.block_index == block_texts(new).index(block) + 1
