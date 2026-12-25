"""Accepting a proposal: ARCHITECTURE.md §Accepting a proposal."""

from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from sqlalchemy import event

from server.database import Database
from server.services.changes import Change
from server.services.comments import CommentClosed
from server.services.proposals import NoChange, ProposalRefused, WrongComment
from tests.conftest import Services

TEXT = """\
# Plan

The first paragraph.

- milk
- bread

| Room | Seats |
| ---- | ----- |
| Blue | 10    |
| Red  | 20    |
"""


@pytest.fixture
def document(services: Services) -> int:
    return services.texts.create("Plan", None, TEXT, "imported").id


@pytest.mark.parametrize(
    ("block", "old", "one", "two"),
    [
        (None, "", ("The first", "Our first"), ("# Plan", "# Our plan")),
        (3, "- milk\n- bread", ("milk", "oat milk"), ("bread", "rye bread")),
        (4, TEXT[TEXT.index("| Room") :], ("10 ", "12 "), ("20 ", "24 ")),
    ],
    ids=["paragraphs", "items of a list", "rows of a table"],
)
def test_d0_3_2_two_proposals_from_one_version_are_both_accepted(
    services: Services,
    document: int,
    block: int | None,
    old: str,
    one: tuple[str, str],
    two: tuple[str, str],
) -> None:
    if block is None:
        changes = [
            Change("replace", 2, "Our first paragraph."),
            Change("replace", 1, "# Our plan"),
        ]
    else:
        changes = [Change("replace", block, old.replace(*edit)) for edit in (one, two)]
    proposals = [services.propose(document, change) for change in changes]
    for proposal in proposals:
        services.accept(proposal)
    assert services.texts.get(document).text == TEXT.replace(*one).replace(*two)
    assert services.proposals.waiting() == []


@pytest.mark.parametrize(
    ("block", "one", "two", "current", "proposed"),
    [
        (2, "Our first paragraph.", "The best one.", "Our first paragraph.", "The best one."),
        (3, "- oat milk\n- bread", "- soy milk\n- bread", "- oat milk", "- soy milk"),
        (
            4,
            TEXT[TEXT.index("| Room") :].replace("10", "11"),
            TEXT[TEXT.index("| Room") :].replace("10", "12"),
            "| Blue | 11    |",
            "| Blue | 12    |",
        ),
    ],
    ids=["paragraph", "item", "row"],
)
def test_d0_3_3_the_same_unit_makes_the_second_out_of_date(
    services: Services, document: int, block: int, one: str, two: str, current: str, proposed: str
) -> None:
    first, second = (
        services.propose(document, Change("replace", block, new)) for new in (one, two)
    )
    after = services.accept(first)

    review = services.proposals.review(second)
    assert review.merged is None
    assert [(item.current, item.proposed) for item in review.conflicts] == [(current, proposed)]
    assert services.proposals.waiting()[0].is_out_of_date
    with pytest.raises(ProposalRefused) as error:
        services.proposals.accept(second, review.draft_revision)
    assert error.value.code == "proposal_out_of_date"
    assert services.texts.get(document) == after


def test_d0_3_4_accepting_creates_one_version_and_closes_the_comment(
    services: Services, document: int
) -> None:
    services.texts.save_draft(document, TEXT + "\nMore.\n", 1)
    comment, other = services.comment(document, 2), services.comment(document, 3)
    mine = services.propose(
        document, Change("replace", 2, "Short."), comment_id=comment, agent="Claude Code"
    )
    rival = services.propose(
        document, Change("delete", 2), comment_id=comment, agent="Another agent"
    )
    elsewhere = services.propose(document, Change("delete", 1), comment_id=other)
    services.texts.save_draft(document, TEXT + "\nMore and more.\n", 2)

    after = services.accept(mine)

    assert after.text == TEXT.replace("The first paragraph.", "Short.") + "\nMore and more.\n"
    versions = services.texts.versions(document)
    assert [(item.reason, item.author_name) for item in versions[:3]] == [
        ("accepted", "Claude Code"),
        ("before_acceptance", None),
        ("before_comment", None),
    ]
    assert (versions[0].proposal_id, versions[0].comment_text) == (mine, "Shorter.")
    assert after.current_version_id == versions[0].id

    item = services.item(document, comment)
    assert (item.status, item.close_reason) == ("closed", "accepted")
    assert [(p.id, p.state, p.reject_reason) for p in item.proposals] == [
        (mine, "accepted", None),
        (rival, "rejected", "another_accepted"),
    ]
    assert services.item(document, other).status == "ready"
    assert [waiting.id for waiting in services.proposals.waiting()] == [elsewhere]


@contextmanager
def failing_write(database: Database, number: int) -> Iterator[list[str]]:
    """The statement with this number that changes something fails."""
    statements: list[str] = []

    def fail(_c: object, _cursor: object, statement: str, *_rest: object) -> None:
        if statement.startswith(("INSERT", "UPDATE", "DELETE")):
            statements.append(statement)
            if len(statements) == number:
                raise RuntimeError("the disk is full")

    event.listen(database.engine, "before_cursor_execute", fail)
    try:
        yield statements
    finally:
        event.remove(database.engine, "before_cursor_execute", fail)


def rows(database: Database) -> dict[str, list[tuple]]:
    tables = ("document", "version", "comment", "proposal")
    with database.engine.connect() as connection:
        return {
            table: [tuple(row) for row in connection.exec_driver_sql(f"SELECT * FROM {table}")]
            for table in tables
        }


def test_d0_3_4_a_failure_at_any_step_changes_nothing(services: Services, document: int) -> None:
    comment, other = services.comment(document, 2), services.comment(document, 3)
    mine = services.propose(document, Change("insert_after", 1, "New."), comment_id=comment)
    services.propose(document, Change("delete", 2), comment_id=comment, agent="Another agent")
    services.texts.save_draft(document, TEXT + "\nMore.\n", 1)
    before = rows(services.database)
    sent: list[object] = []
    services.database.events.publish = sent.extend

    steps = 0
    while True:
        with failing_write(services.database, steps + 1) as statements:
            try:
                services.proposals.accept(mine, 2)
            except RuntimeError:
                steps += 1
                assert rows(services.database) == before, statements[-1]
                assert sent == []
                continue
        break

    # Two versions, the document, both proposals, both comments.
    assert steps >= 7
    after = rows(services.database)
    assert all(after[table] != before[table] for table in after)
    assert services.item(document, other).block_index == 4
    assert {item.name for item in sent} == {
        "document.changed",
        "comment.changed",
        "proposal.changed",
    }


def test_d0_3_5_a_text_that_changed_is_shown_first(services: Services, document: int) -> None:
    proposal = services.propose(document, Change("replace", 2, "Short."))
    seen = services.proposals.review(proposal)
    services.texts.save_draft(document, TEXT.replace("# Plan", "# Our plan"), 1)

    with pytest.raises(ProposalRefused) as error:
        services.proposals.accept(proposal, seen.draft_revision)
    assert error.value.code == "document_changed"
    current = error.value.current
    assert current == services.proposals.review(proposal)
    assert current.merged == TEXT.replace("# Plan", "# Our plan").replace(
        "The first paragraph.", "Short."
    )
    assert "Short." not in services.texts.get(document).text

    services.proposals.accept(proposal, current.draft_revision)
    assert services.texts.get(document).text == current.merged


def test_a_decision_is_made_once(services: Services, document: int) -> None:
    proposal = services.propose(document, Change("replace", 2, "Short."))
    after = services.accept(proposal)
    for decide in (services.accept, services.proposals.reject):
        with pytest.raises(ProposalRefused) as error:
            decide(proposal)
        assert (error.value.code, error.value.current.state) == ("proposal_decided", "accepted")
    assert services.texts.get(document) == after

    rejected = services.propose(document, Change("replace", 2, "Long."))
    services.proposals.reject(rejected)
    services.proposals.reject(rejected)
    with pytest.raises(ProposalRefused, match="proposal_decided"):
        services.accept(rejected)
    assert services.proposals.review(rejected).reject_reason == "by_user"


def test_a_rejected_proposal_leaves_the_comment_open(services: Services, document: int) -> None:
    comment = services.comment(document, 2)
    proposal = services.propose(document, Change("replace", 2, "Short."), comment_id=comment)
    services.proposals.reject(proposal)
    assert services.item(document, comment).state == "open"
    assert services.texts.get(document).text == TEXT


@pytest.mark.parametrize("text", ["Перший абзац.", "Перший абзац.\n\nІ ще один."])
def test_the_comments_stay_on_a_block_that_the_proposal_wrote_anew(
    services: Services, document: int, text: str
) -> None:
    comment, neighbour = services.comment(document, 2), services.comment(document, 2, "And?")
    proposal = services.propose(document, Change("replace", 2, text), comment_id=comment)
    # The text before the acceptance is another version, with another number for the block.
    services.texts.save_draft(document, TEXT.replace("# Plan", "# Plan\n\nNew."), 1)
    services.accept(proposal)
    item = services.item(document, comment)
    assert (item.block_index, item.block_text, item.close_reason) == (
        3,
        "Перший абзац.",
        "accepted",
    )
    other = services.item(document, neighbour)
    assert (other.block_index, other.block_text, other.state) == (3, "Перший абзац.", "open")
    services.comments.reopen(comment, None)
    assert services.item(document, comment).block_index == 3


def test_accepting_the_removal_of_the_block_closes_the_comment_as_accepted(
    services: Services, document: int
) -> None:
    comment, neighbour = services.comment(document, 2), services.comment(document, 2, "And?")
    services.accept(services.propose(document, Change("delete", 2), comment_id=comment))
    assert services.item(document, comment).close_reason == "accepted"
    assert services.item(document, neighbour).close_reason == "block_deleted"


def test_a_proposal_whose_change_was_typed_meanwhile(services: Services, document: int) -> None:
    comment = services.comment(document, 2)
    proposal = services.propose(document, Change("replace", 2, "Short."), comment_id=comment)
    services.texts.save_draft(document, TEXT.replace("The first paragraph.", "Short."), 1)
    after = services.accept(proposal)
    assert after.draft_revision == 2
    assert services.texts.versions(document)[0].reason == "before_acceptance"
    assert services.item(document, comment).close_reason == "accepted"


def test_a_proposal_must_change_something(services: Services, document: int) -> None:
    base = services.texts.get(document).current_version_id
    with pytest.raises(NoChange):
        services.propose(document, Change("replace", 2, "The first paragraph.\n"))
    services.texts.save_draft(document, TEXT.replace("The first paragraph.", "Short."), 1)
    with pytest.raises(NoChange):
        services.propose(document, Change("replace", 2, "Short."), base=base)
    assert services.proposals.waiting() == []


def test_a_proposal_needs_an_open_comment_of_its_document(
    services: Services, document: int
) -> None:
    comment = services.comment(document, 2)
    other = services.texts.create("Other", None, TEXT, "imported").id
    for wrong in (comment, 999):
        with pytest.raises(WrongComment):
            services.propose(other, Change("delete", 1), comment_id=wrong)
    services.comments.close(comment)
    with pytest.raises(CommentClosed):
        services.propose(document, Change("delete", 1), comment_id=comment)
