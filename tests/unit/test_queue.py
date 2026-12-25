"""The queue: one run after another, its limit, and the end of the service."""

import asyncio
from collections.abc import Awaitable, Callable

import pytest

from server.events import Event
from server.services.agent_tokens import TIRO
from server.services.runs import RunTokens
from server.tiro.queue import LIMIT, Answer, Connection, Job, Queue, RunFailed
from tests.conftest import Services

TEXT = "# Title\n\nThe first paragraph.\n\nThe second paragraph.\n"
WAIT = 10.0  # seconds, for a computer that is busy


@pytest.fixture
def document(services: Services) -> int:
    return services.texts.create("Plan", None, TEXT, "imported").id


class Tiro:
    """A queue on the database of the test, and what its program was asked to do."""

    def __init__(self, services: Services, answer: Answer, limit: float = LIMIT) -> None:
        self._services = services
        self._answer = answer
        self.jobs: list[Job] = []
        self.stopped = 0
        self.tokens = RunTokens()
        self.connection = Connection(services.database.events, is_authorized=True)
        self.queue = Queue(
            services.runs,
            self.tokens,
            services.database.events,
            self.connection,
            self._run,
            "http://127.0.0.1:1/mcp",
            limit,
        )

    async def _run(self, job: Job) -> None:
        self.jobs.append(job)
        try:
            await self._answer(job)
        except asyncio.CancelledError:
            self.stopped += 1
            raise

    def reply(self, job: Job, text: str = "Done.") -> int:
        run_id = self.tokens.run(job.token)
        return self._services.comments.reply(job.comment_id, text, TIRO, run_id)

    def until(self, *steps: Callable[[], object]) -> None:
        """Run the queue. Each step is made as soon as the one before it is true."""

        async def work() -> None:
            async with self.queue.running():
                for step in steps:
                    async with asyncio.timeout(WAIT):
                        while not await asyncio.to_thread(step):
                            await asyncio.sleep(0.005)

        asyncio.run(work())


async def nothing(_job: Job) -> None:
    return


async def for_ever(_job: Job) -> None:
    await asyncio.Event().wait()


def fails(error: Exception) -> Callable[[Job], Awaitable[None]]:
    async def answer(_job: Job) -> None:
        raise error

    return answer


def test_comments_are_answered_one_after_another(services: Services, document: int) -> None:
    running = 0

    async def answer(job: Job) -> None:
        nonlocal running
        running += 1
        assert running == 1
        await asyncio.sleep(0.02)
        tiro.reply(job)
        running -= 1

    tiro = Tiro(services, answer)
    first = services.comment(document, 2)
    second = []

    def all_replied() -> bool:
        comments = services.comments.list(document, "all").comments
        return [item.status for item in comments] == ["replied", "replied"]

    tiro.until(lambda: second.append(services.comment(document, 3)) or True, all_replied)
    assert [job.comment_id for job in tiro.jobs] == [first, *second]


def test_d0_4_5_a_run_that_takes_too_long_is_stopped(services: Services, document: int) -> None:
    tiro = Tiro(services, for_ever, limit=0.05)
    comment = services.comment(document, 2)
    tiro.until(lambda: services.item(document, comment).status == "failed")
    assert services.item(document, comment).failure == "too_long"
    assert tiro.stopped == 1
    assert tiro.connection.state == "connected"
    services.comments.retry(comment)
    tiro = Tiro(services, nothing)
    tiro.until(lambda: services.item(document, comment).failure == "no_answer")


@pytest.mark.parametrize("change", ["close", "reply"])
def test_a_program_is_stopped_when_nobody_waits_for_it(
    services: Services, document: int, change: str
) -> None:
    tiro = Tiro(services, for_ever)
    comment = services.comment(document, 2)

    def act() -> bool:
        if change == "close":
            services.comments.close(comment)
        else:
            services.comments.reply(comment, "Something else.")
        return True

    tiro.until(lambda: len(tiro.jobs) == 1, act, lambda: tiro.stopped == 1)
    if change == "reply":
        assert services.item(document, comment).status in ("waiting", "working")


def test_d0_4_7_the_token_of_a_run_ends_with_it(services: Services, document: int) -> None:
    tiro = Tiro(services, nothing)
    comment = services.comment(document, 2)
    tiro.until(lambda: services.item(document, comment).status == "failed")
    (job,) = tiro.jobs
    assert tiro.tokens.run(job.token) is None
    assert job.token not in repr(job)


def test_d0_4_4_a_run_that_the_end_of_the_service_interrupts(
    services: Services, document: int
) -> None:
    comment = services.comment(document, 2)
    tiro = Tiro(services, for_ever)
    tiro.until(lambda: len(tiro.jobs) == 1)
    assert (tiro.stopped, services.item(document, comment).status) == (1, "working")

    async def answer_and_go_on(job: Job) -> None:
        after.reply(job)
        await asyncio.Event().wait()

    after = Tiro(services, answer_and_go_on)
    after.until(lambda: services.item(document, comment).status == "replied")
    last = Tiro(services, nothing)
    other = services.comment(document, 3)
    last.until(lambda: services.item(document, other).status == "failed")
    assert [job.comment_id for job in last.jobs] == [other]
    assert len(services.item(document, comment).replies) == 1


def test_the_queue_goes_on_after_errors(
    services: Services, document: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("server.tiro.queue.PAUSE", 0.01)
    find = services.runs.next
    problems = [OSError("the disk is full")]
    monkeypatch.setattr(services.runs, "next", lambda: fail() if problems else find())

    def fail() -> None:
        raise problems.pop()

    comment = services.comment(document, 2)
    tiro = Tiro(services, fails(ValueError("a sentence of the document")))
    tiro.until(lambda: services.item(document, comment).status == "failed")
    assert services.item(document, comment).failure == "unavailable"


def test_d0_4_6_the_connection_follows_the_runs(
    services: Services, document: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[Event] = []
    monkeypatch.setattr(services.database.events, "publish", sent.extend)
    connection = Connection(services.database.events, is_authorized=False)
    assert connection.state == "not_connected"
    for error in ("not_connected", None, None, "too_long", "usage_limit", "too_many_turns"):
        connection.learn(error)
    connection.learn(RunFailed("not_connected").error)
    assert [event.name for event in sent] == ["agent.status"] * 4
    states = ["connected", "usage_limit", "connected", "not_connected"]
    assert [event.data for event in sent] == [{"state": state} for state in states]
