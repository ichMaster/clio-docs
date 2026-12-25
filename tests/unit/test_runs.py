"""Which comments Tiro answers, and what it may still write (ARCHITECTURE.md §Agent queue)."""

import pytest

from server.models import AgentRun
from server.services.agent_tokens import TIRO
from server.services.changes import Change
from server.services.comments import CommentClosed
from server.services.proposals import ProposalRefused
from server.services.runs import MAX_STARTS, OtherComment, RunEnded, Task
from tests.conftest import FakeClock, Services

TEXT = "# Title\n\nThe first paragraph.\n\nThe second paragraph.\n"
SHORT = Change("replace", 2, "Short.")


@pytest.fixture
def document(services: Services) -> int:
    return services.texts.create("Plan", None, TEXT, "imported").id


def states(services: Services, comment_id: int) -> list[str]:
    with services.database.read() as session:
        runs = session.query(AgentRun).filter_by(comment_id=comment_id).order_by(AgentRun.id)
        return [run.state for run in runs]


def start(services: Services) -> Task:
    task = services.runs.next()
    assert task is not None
    return task


def propose(services: Services, task: Task, change: Change = SHORT) -> int:
    return services.propose(task.document_id, change, agent=TIRO, run_id=task.run_id)


def test_d0_4_9_who_starts_a_run(services: Services, document: int, clock: FakeClock) -> None:
    mine = services.comment(document, 2)
    version = services.texts.get(document).current_version_id
    agents = services.comments.create_by_agent("Agent", document, version, 2, "Too long.")
    assert states(services, mine) == states(services, agents) == ["queued"]

    task = start(services)
    tiros = services.comments.create_by_agent(TIRO, document, version, 3, "Hm.", task.run_id)
    services.comments.reply(mine, "Which one?", TIRO, task.run_id)
    services.runs.finish(task.run_id, None)
    clock.advance(minutes=1)
    services.comments.reply(mine, "The first.", "Agent")
    assert (states(services, mine), states(services, tiros)) == (["done"], [])
    assert services.item(document, tiros).status == "open"

    clock.advance(minutes=1)
    services.comments.reply(mine, "Both.")
    services.comments.reply(tiros, "Do it.")
    assert (states(services, mine), states(services, tiros)) == (["done", "queued"], ["queued"])


def test_the_oldest_comment_is_the_first(services: Services, document: int) -> None:
    first, second = services.comment(document, 3), services.comment(document, 2)
    assert services.item(document, first).status == "waiting"
    task = start(services)
    assert (task.document_id, task.comment_id) == (document, first)
    assert services.item(document, first).status == "working"
    services.comments.reply(first, "Yes.", TIRO, task.run_id)
    assert services.item(document, first).status == "replied"
    services.runs.finish(task.run_id, None)
    assert start(services).comment_id == second
    services.comments.close(second)
    assert services.runs.next() is None


def test_a_reply_makes_tiro_begin_again(services: Services, document: int) -> None:
    comment = services.comment(document, 2)
    services.comments.reply(comment, "And friendlier.")
    assert states(services, comment) == ["queued"]  # it reads the whole thread at its start
    task = start(services)
    services.comments.reply(comment, "No, shorter.")
    assert states(services, comment) == ["cancelled", "queued"]
    with pytest.raises(RunEnded):
        propose(services, task)

    task = start(services)
    propose(services, task)
    services.comments.reply(comment, "Still shorter.")
    assert states(services, comment) == ["cancelled", "done", "queued"]
    # The run has not heard of it yet. It must not change what was asked for in the meantime.
    services.runs.finish(task.run_id, "unavailable")
    assert states(services, comment) == ["cancelled", "done", "queued"]


@pytest.mark.parametrize("how", ["closed", "block deleted", "accepted", "trash"])
def test_an_answer_that_nobody_waits_for(services: Services, document: int, how: str) -> None:
    comment = services.comment(document, 2)
    other = services.propose(document, SHORT, comment_id=comment)
    task = start(services)
    assert services.runs.is_running(task.run_id)
    match how:
        case "closed":
            services.comments.close(comment)
        case "block deleted":
            services.texts.save_draft(document, "# Title\n\nThe second paragraph.\n", 1)
            services.texts.save_version(document, "saved")
        case "accepted":
            services.accept(other)
        case "trash":
            services.library.delete_document(document)
    assert not services.runs.is_running(task.run_id)
    if how != "trash":
        assert states(services, comment) == ["cancelled"]
        with pytest.raises(RunEnded):
            propose(services, task)
        with pytest.raises(RunEnded):
            services.comments.reply(comment, "Done.", TIRO, task.run_id)


def test_a_document_in_the_trash_gets_no_answers(services: Services, document: int) -> None:
    comment = services.comment(document, 2)
    services.library.delete_document(document)
    assert services.runs.next() is None
    assert states(services, comment) == ["cancelled"]


def test_a_run_answers_only_its_own_comment(services: Services, document: int) -> None:
    mine, other = services.comment(document, 2), services.comment(document, 3)
    task = start(services)
    with pytest.raises(OtherComment):
        services.comments.reply(other, "Hello.", TIRO, task.run_id)
    with pytest.raises(OtherComment):
        services.propose(document, SHORT, comment_id=other, agent=TIRO, run_id=task.run_id)
    propose(services, task)  # without the id of the comment
    assert [item.agent_name for item in services.item(document, mine).proposals] == [TIRO]


def test_d0_4_4_an_interrupted_run_answers_once(services: Services, document: int) -> None:
    comment = services.comment(document, 2)
    first = start(services)
    # The service was restarted before the answer: the same run begins again.
    assert start(services) == first
    propose(services, first)
    # And after it: there is nothing left to do.
    assert services.runs.next() is None
    assert states(services, comment) == ["done"]
    assert len(services.item(document, comment).proposals) == 1


def test_a_run_that_stops_the_service_is_given_up(services: Services, document: int) -> None:
    comment, next_one = services.comment(document, 2), services.comment(document, 3)
    for _ in range(MAX_STARTS):
        assert start(services).comment_id == comment
    assert start(services).comment_id == next_one
    item = services.item(document, comment)
    assert (item.status, item.failure) == ("failed", "interrupted")


def test_d0_4_5_try_again_after_a_failure(
    services: Services, document: int, clock: FakeClock
) -> None:
    comment = services.comment(document, 2)
    task = start(services)
    services.comments.retry(comment)  # it is still working
    assert states(services, comment) == ["running"]
    services.runs.finish(task.run_id, "too_long")
    item = services.item(document, comment)
    assert (item.status, item.failure) == ("failed", "too_long")

    clock.advance(minutes=1)
    services.comments.retry(comment)
    services.comments.retry(comment)  # a double click
    item = services.item(document, comment)
    assert (item.status, item.failure) == ("waiting", None)
    assert states(services, comment) == ["failed", "queued"]
    services.comments.close(comment)
    with pytest.raises(CommentClosed):
        services.comments.retry(comment)


def test_a_run_without_an_answer_has_failed(services: Services, document: int) -> None:
    comment = services.comment(document, 2)
    services.runs.finish(start(services).run_id, None)
    assert services.item(document, comment).failure == "no_answer"
    # The answer counts more than what happened after it.
    services.comments.retry(comment)
    task = start(services)
    propose(services, task)
    services.runs.finish(task.run_id, "too_long")
    item = services.item(document, comment)
    assert (item.status, item.failure) == ("ready", None)


def test_d0_4_8_tiro_and_another_agent_answer(
    services: Services, document: int, clock: FakeClock
) -> None:
    comment = services.comment(document, 2)
    task = start(services)
    clock.advance(minutes=1)
    other = services.propose(document, SHORT, comment_id=comment, agent="Agent")
    assert services.item(document, comment).status == "ready"  # while Tiro is still working
    tiros = propose(services, task, Change("replace", 2, "Shorter."))
    assert [item.state for item in services.item(document, comment).proposals] == ["pending"] * 2
    services.accept(tiros)
    item = services.item(document, comment)
    assert [(p.id, p.state, p.reject_reason) for p in item.proposals] == [
        (other, "rejected", "another_accepted"),
        (tiros, "accepted", None),
    ]
    assert states(services, comment) == ["done"]


def test_the_status_follows_what_happened_last(
    services: Services, document: int, clock: FakeClock
) -> None:
    def status() -> str:
        clock.advance(minutes=1)
        return services.item(document, comment).status

    comment = services.comment(document, 2)
    first = services.propose(document, SHORT, comment_id=comment, agent="Agent")
    clock.advance(minutes=1)
    services.comments.reply(comment, "Not so short.")
    assert status() == "waiting"  # the older proposal does not answer this
    task = start(services)
    assert status() == "working"
    services.proposals.reject(first)
    assert status() == "working"  # an answer is still to come
    services.comments.reply(comment, "I looked too.", "Agent")
    assert status() == "working"
    other = services.propose(document, SHORT, comment_id=comment, agent="Agent")
    assert status() == "ready"  # there is something to decide
    services.proposals.reject(other)
    services.runs.finish(task.run_id, "usage_limit")
    assert status() == "failed"
    services.comments.reply(comment, "Like this?", "Agent")
    assert status() == "replied"
    assert services.item(document, comment).failure == "usage_limit"  # it can still try again
    services.comments.close(comment)
    assert status() == "closed"
    services.comments.reopen(comment, None)
    assert states(services, comment) == ["failed"]  # reopening asks nobody


def test_d0_3_3_a_new_proposal_instead_of_one_that_is_out_of_date(
    services: Services, document: int
) -> None:
    comment = services.comment(document, 2)
    task = start(services)
    proposal = propose(services, task)
    services.runs.finish(task.run_id, None)

    def refusal(proposal: int) -> str:
        with pytest.raises(ProposalRefused) as refused:
            services.proposals.redo(proposal)
        return refused.value.code

    assert refusal(proposal) == "document_changed"  # it can be accepted
    alone = services.propose(document, SHORT)
    services.texts.save_draft(document, TEXT.replace("The first", "Another"), 1)
    assert services.item(document, comment).status == "out_of_date"
    assert refusal(alone) == "proposal_without_comment"
    services.proposals.redo(proposal)
    item = services.item(document, comment)
    assert (item.status, item.proposals[0].reject_reason) == ("waiting", "out_of_date")
    assert refusal(proposal) == "proposal_decided"


def test_runs_are_removed_with_their_document(
    services: Services, document: int, clock: FakeClock
) -> None:
    services.comment(document, 2)
    task = start(services)
    propose(services, task)
    services.comments.reply(task.comment_id, "Done.", TIRO, task.run_id)
    services.library.delete_document(document)
    clock.advance(days=31)
    services.library.remove_expired()
    assert states(services, task.comment_id) == []
