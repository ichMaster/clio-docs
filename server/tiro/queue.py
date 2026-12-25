"""Runs Tiro for one comment after another, in the background (ARCHITECTURE.md §Agent queue)."""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Literal

from starlette.concurrency import run_in_threadpool

from server.events import Event, Events
from server.services.runs import RunError, Runs, RunTokens, Task

LIMIT = 300.0  # seconds for one comment (A12)
PAUSE = 5.0  # seconds after an error of the queue itself

log = logging.getLogger("clio.tiro")

ConnectionState = Literal["connected", "not_connected", "usage_limit"]


@dataclass(frozen=True)
class Job:
    """What the program of a run gets: the comment, and its own access to the MCP server."""

    document_id: int
    comment_id: int
    mcp_url: str
    token: str = field(repr=False)


class RunFailed(Exception):
    def __init__(self, error: RunError) -> None:
        super().__init__(error)
        self.error = error


# Answers a comment through the MCP server, or raises `RunFailed`. Tests put their own here.
Answer = Callable[[Job], Awaitable[None]]


class Connection:
    """Whether Claude answers, as far as the last run knows."""

    def __init__(self, events: Events, is_authorized: bool) -> None:
        self._events = events
        self.state: ConnectionState = "connected" if is_authorized else "not_connected"

    def learn(self, error: RunError | None) -> None:
        state: ConnectionState
        if error == "not_connected" or error == "usage_limit":
            state = error
        elif error is None or error == "too_many_turns":
            state = "connected"
        else:
            return  # says nothing about the authorization
        if state != self.state:
            self.state = state
            self._events.publish([Event("agent.status", {"state": state})])


class Queue:
    def __init__(
        self,
        runs: Runs,
        tokens: RunTokens,
        events: Events,
        connection: Connection,
        answer: Answer,
        mcp_url: str,
        limit: float = LIMIT,
    ) -> None:
        self._runs = runs
        self._tokens = tokens
        self._events = events
        self._connection = connection
        self._answer = answer
        self._mcp_url = mcp_url
        self._limit = limit
        self._is_stopping = False
        self._changed = asyncio.Event()

    @asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        """A run that is interrupted at the end starts again with the next start of the service."""
        loop = asyncio.get_running_loop()
        self._events.listen(lambda: _tell(loop, self._changed))
        worker = asyncio.create_task(self._work())
        try:
            yield
        finally:
            self.stop()
            await worker

    def stop(self) -> None:
        """Start nothing more and end the program that is running."""
        self._is_stopping = True
        self._changed.set()

    async def _work(self) -> None:
        while not self._is_stopping:
            self._changed.clear()
            try:
                task = await run_in_threadpool(self._runs.next)
                if task is None:
                    await self._changed.wait()
                else:
                    await self._run(task)
            except Exception as error:
                # The queue goes on whatever happens. Only the kind of the error is logged: its text
                # could repeat a part of a document.
                log.error("the queue failed: %s", type(error).__name__)
                await asyncio.sleep(PAUSE)

    async def _run(self, task: Task) -> None:
        token = self._tokens.create(task.run_id)
        job = Job(task.document_id, task.comment_id, self._mcp_url, token)
        program = asyncio.ensure_future(self._answer(job))
        try:
            is_in_time = await self._until_the_end(program, task.run_id)
        finally:
            self._tokens.remove(token)
            program.cancel()
            await asyncio.wait({program})
        if self._is_stopping:
            return  # `Runs.next` finds it after the start, whether it has answered or not
        error = "too_long" if not is_in_time else _error(program, task.run_id)
        if not program.cancelled():
            self._connection.learn(error)
        await run_in_threadpool(self._runs.finish, task.run_id, error)

    async def _until_the_end(self, program: asyncio.Future[None], run_id: int) -> bool:
        """Wait for the program, as long as its answer is wanted. False when the time is over."""
        loop = asyncio.get_running_loop()
        end = loop.time() + self._limit
        while not program.done() and not self._is_stopping:
            self._changed.clear()
            if not await run_in_threadpool(self._runs.is_running, run_id):
                return True
            change = asyncio.ensure_future(self._changed.wait())
            left = max(0.0, end - loop.time())
            await asyncio.wait({program, change}, timeout=left, return_when="FIRST_COMPLETED")
            change.cancel()
            if loop.time() >= end and not program.done():
                log.warning("run %s was stopped after %.0f seconds", run_id, self._limit)
                return False
        return True


def _error(program: asyncio.Future[None], run_id: int) -> RunError | None:
    if program.cancelled():
        return None
    error = program.exception()
    if error is None:
        return None
    if isinstance(error, RunFailed):
        log.warning("run %s failed: %s", run_id, error.error)
        return error.error
    log.error("run %s failed: %s", run_id, type(error).__name__)
    return "unavailable"


def _tell(loop: asyncio.AbstractEventLoop, event: asyncio.Event) -> None:
    """Can be called from any thread, also after the loop has ended."""
    if not loop.is_closed():
        loop.call_soon_threadsafe(event.set)
