import pytest

from server.services.changes import Change
from server.services.comments import (
    BlockDeleted,
    CommentClosed,
    NoSuchBlock,
    Place,
    WrongVersion,
)
from server.services.errors import NotFound
from server.services.versions import DocumentChanged
from tests.conftest import FakeClock, Services

TEXT = "# Title\n\nThe first paragraph.\n\nThe second paragraph.\n"


@pytest.fixture
def document(services: Services) -> int:
    return services.texts.create("Plan", None, TEXT, "imported").id


def test_a_comment_makes_a_version_of_the_draft(services: Services, document: int) -> None:
    services.texts.save_draft(document, TEXT + "\nMore.\n", 1)
    comment = services.comment(document, 4, "Why?")
    assert [item.reason for item in services.texts.versions(document)] == [
        "before_comment",
        "imported",
    ]
    item = services.item(document, comment)
    assert (item.text, item.block_index, item.block_text) == ("Why?", 4, "More.")
    assert (item.state, item.status, item.author_type) == ("open", "waiting", "user")


def test_a_comment_needs_the_text_that_the_user_sees(services: Services, document: int) -> None:
    services.texts.save_draft(document, "Other text.\n", 1)
    with pytest.raises(DocumentChanged):
        services.comments.create(document, Place(1, 1, "# Title"), "Why?")
    with pytest.raises(NoSuchBlock):
        services.comments.create(document, Place(2, 1, "# Title"), "Why?")
    assert services.comments.list(document, "all").comments == []


def test_the_text_of_the_block_decides_when_the_numbers_differ(services: Services) -> None:
    document = services.texts.create("Plan", None, "a\n\nb\n\nc\n\nb\n", "imported").id
    for number, expected in ((1, 2), (2, 2), (3, 2), (4, 4), (9, 4)):
        comment = services.comments.create(document, Place(1, number, "b"), "Why?")
        assert services.item(document, comment).block_index == expected


def test_the_numbers_are_those_of_the_draft(services: Services, document: int) -> None:
    """The user has typed something that is not in a version yet."""
    comment = services.comment(document, 3)
    services.texts.save_draft(document, f"New.\n\n{TEXT}", 1)
    found = services.comments.list(document, "open")
    assert (found.draft_revision, found.comments[0].block_index) == (2, 4)

    services.texts.save_draft(document, "# Title\n", 2)
    assert services.item(document, comment).block_index is None
    assert services.item(document, comment).state == "open"  # until the next version


def test_comments_are_in_the_order_of_the_text(services: Services, document: int) -> None:
    comments = [services.comment(document, block) for block in (3, 1, 2, 1)]
    listed = services.comments.list(document, "open").comments
    assert [item.id for item in listed] == [comments[1], comments[3], comments[2], comments[0]]


def tiro_fails(services: Services) -> None:
    task = services.runs.next()
    assert task is not None
    services.runs.finish(task.run_id, "usage_limit")


def test_a_thread(services: Services, document: int, clock: FakeClock) -> None:
    comment = services.comment(document, 2)
    tiro_fails(services)
    clock.advance(minutes=1)
    services.comments.reply(comment, "Do you mean the first?", "Agent")
    item = services.item(document, comment)
    assert item.status == "replied"
    clock.advance(minutes=1)
    services.comments.reply(comment, "Yes.")
    item = services.item(document, comment)
    assert item.status == "waiting"
    assert [(reply.author_type, reply.author_name, reply.text) for reply in item.replies] == [
        ("agent", "Agent", "Do you mean the first?"),
        ("user", None, "Yes."),
    ]


def test_the_status_follows_the_proposals(
    services: Services, document: int, clock: FakeClock
) -> None:
    comment = services.comment(document, 2)
    tiro_fails(services)
    proposal = services.propose(document, Change("replace", 2, "Short."), comment_id=comment)
    assert services.item(document, comment).status == "ready"

    services.texts.save_draft(document, TEXT.replace("The first", "Another"), 1)
    assert services.item(document, comment).status == "out_of_date"
    other = services.propose(
        document, Change("replace", 2, "Shorter."), comment_id=comment, agent="Other"
    )
    # The proposal of another agent was made from the version before, so it is out of date too.
    assert services.item(document, comment).status == "out_of_date"
    base = services.comments.list_for_agent(document, "open").version_id
    services.propose(
        document, Change("replace", 2, "Best."), comment_id=comment, agent="Other", base=base
    )
    assert services.item(document, comment).status == "ready"
    states = [
        (item.agent_name, item.state, item.reject_reason, item.is_out_of_date)
        for item in services.item(document, comment).proposals
    ]
    assert states == [
        ("Agent", "pending", None, True),
        ("Other", "rejected", "replaced", False),
        ("Other", "pending", None, False),
    ]
    assert services.proposals.review(other).reject_reason == "replaced"

    clock.advance(minutes=1)
    services.proposals.reject(proposal)
    services.proposals.reject(services.item(document, comment).proposals[-1].id)
    assert services.item(document, comment).status == "rejected"
    clock.advance(minutes=1)
    services.comments.reply(comment, "Keep the first word.")
    assert services.item(document, comment).status == "waiting"


def test_closing_rejects_the_proposals(services: Services, document: int) -> None:
    comment = services.comment(document, 2)
    services.propose(document, Change("replace", 2, "Short."), comment_id=comment)
    services.comments.close(comment)
    services.comments.close(comment)
    item = services.item(document, comment)
    assert (item.status, item.close_reason) == ("closed", "by_user")
    assert [proposal.reject_reason for proposal in item.proposals] == ["comment_closed"]
    assert services.comments.list(document, "open").comments == []
    assert len(services.comments.list(document, "closed").comments) == 1
    with pytest.raises(CommentClosed):
        services.comments.reply(comment, "One more thing.")


def test_a_deleted_block_rejects_the_proposals_of_its_comment(
    services: Services, document: int
) -> None:
    comment = services.comment(document, 2)
    proposal = services.propose(document, Change("replace", 2, "Short."), comment_id=comment)
    services.texts.save_version(document, "saved", "# Title\n", 1)
    assert services.item(document, comment).close_reason == "block_deleted"
    assert services.proposals.review(proposal).reject_reason == "comment_closed"


def test_a_reopened_comment_finds_its_block(services: Services, document: int) -> None:
    comment = services.comment(document, 2)
    services.comments.close(comment)
    services.texts.save_draft(document, f"New.\n\n{TEXT}", 1)
    services.comments.reopen(comment, None)
    services.comments.reopen(comment, None)
    item = services.item(document, comment)
    assert (item.state, item.close_reason, item.block_index) == ("open", None, 3)
    # From now on it moves again.
    services.texts.save_version(document, "saved", f"Newer.\n\nNew.\n\n{TEXT}", 2)
    assert services.item(document, comment).block_index == 4


def test_a_comment_without_its_block_is_reopened_on_another(
    services: Services, document: int
) -> None:
    comment = services.comment(document, 2)
    services.texts.save_version(document, "saved", "# Title\n\nSomething else.\n", 1)
    assert services.item(document, comment).block_index is None
    with pytest.raises(BlockDeleted):
        services.comments.reopen(comment, None)
    assert services.item(document, comment).state == "closed"
    services.comments.reopen(comment, Place(2, 1, "# Title"))
    item = services.item(document, comment)
    assert (item.state, item.block_index, item.block_text) == ("open", 1, "# Title")


def test_a_comment_whose_block_came_back(services: Services, document: int) -> None:
    first = services.texts.get(document).current_version_id
    comment = services.comment(document, 2)
    services.texts.save_version(document, "saved", "# Title\n", 1)
    services.texts.restore(document, first)
    assert services.item(document, comment).block_index == 2
    services.comments.reopen(comment, None)
    assert services.item(document, comment).state == "open"


def test_an_agent_comments_on_what_it_has_read(services: Services, document: int) -> None:
    version = services.texts.read(document)[0].current_version_id
    services.texts.save_draft(document, f"New.\n\n{TEXT.replace('The second paragraph.', '')}", 1)
    comment = services.comments.create_by_agent("Agent", document, version, 2, "Unclear.")
    item = services.item(document, comment)
    assert (item.block_index, item.author_name) == (3, "Agent")

    with pytest.raises(BlockDeleted):
        services.comments.create_by_agent("Agent", document, version, 3, "Unclear.")
    with pytest.raises(NoSuchBlock) as error:
        services.comments.create_by_agent("Agent", document, version, 4, "Unclear.")
    assert error.value.blocks == 3
    other = services.texts.create("Other", None, "", "created")
    for wrong in (other.current_version_id, 999):
        with pytest.raises(WrongVersion):
            services.comments.create_by_agent("Agent", document, wrong, 1, "Unclear.")


def test_an_agent_reads_a_version_that_stays(services: Services, document: int) -> None:
    text = "---\na: 1\n---\n\n[x]: https://example.com\nText\n"
    services.texts.save_draft(document, text, 1)
    read, blocks = services.texts.read(document)
    assert services.texts.version(read.current_version_id).text == text
    assert services.texts.versions(document)[0].reason == "before_reading"
    assert blocks == [(1, "---\na: 1\n---"), (None, "[x]: https://example.com"), (2, "Text")]
    services.texts.read(document)
    assert len(services.texts.versions(document)) == 2


def test_the_trash_hides_comments_and_proposals(services: Services, document: int) -> None:
    comment = services.comment(document, 2)
    proposal = services.propose(document, Change("replace", 2, "Short."), comment_id=comment)
    folder = services.library.create_folder("Notes", None).id
    services.library.move_document(document, folder)
    services.library.delete_folder(folder)
    for hidden in (
        lambda: services.comments.list(document, "open"),
        lambda: services.comments.reply(comment, "Hello?"),
        lambda: services.comments.close(comment),
        lambda: services.comments.reopen(comment, None),
        lambda: services.proposals.review(proposal),
        lambda: services.proposals.accept(proposal, 1),
        lambda: services.proposals.reject(proposal),
    ):
        with pytest.raises(NotFound):
            hidden()
    assert services.proposals.waiting() == []
    services.library.recover("folder", folder)
    assert [item.id for item in services.proposals.waiting()] == [proposal]


def test_removing_a_document_removes_its_comments(services: Services, document: int) -> None:
    comment = services.comment(document, 2)
    services.propose(document, Change("replace", 2, "Short."), comment_id=comment)
    services.comments.reply(comment, "Hello?")
    services.library.delete_document(document)
    services.library.empty_trash()
    with services.database.engine.connect() as connection:
        for table in ("document", "version", "comment", "comment_reply", "proposal"):
            assert connection.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar() == 0
