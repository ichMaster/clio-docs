"""What changed, for the browsers that are open (ARCHITECTURE.md §Live updates).

An event has a name and ids, never a text. It is announced inside the transaction that makes the
change, and sent when that transaction is committed.
"""

import asyncio
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy.orm import Session

EventName = Literal[
    "tree.changed", "document.changed", "comment.changed", "proposal.changed", "agent.status"
]

# A browser that takes nothing for so long starts again: it reads everything after a reconnect.
LONGEST_QUEUE = 1_000


@dataclass(frozen=True)
class Event:
    name: EventName
    data: dict[str, int | str] = field(default_factory=dict)


def announce(session: Session, name: EventName, **data: int) -> None:
    waiting = session.info.setdefault("events", [])
    event = Event(name, data)
    if event not in waiting:
        waiting.append(event)


def announced(session: Session) -> list[Event]:
    return session.info.pop("events", [])


class Subscription:
    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._queue: asyncio.Queue[Event | None] = asyncio.Queue()

    async def next(self) -> Event | None:
        """The next event, or `None` when there will be no more."""
        return await self._queue.get()

    def put(self, event: Event | None) -> None:
        """Can be called from any thread."""
        with suppress(RuntimeError):  # the loop of a stopped service
            self._loop.call_soon_threadsafe(self._add, event)

    def _add(self, event: Event | None) -> None:
        self._queue.put_nowait(event if self._queue.qsize() < LONGEST_QUEUE else None)


class Events:
    def __init__(self) -> None:
        self._subscriptions: set[Subscription] = set()
        self._listeners: list[Callable[[], None]] = []
        self._is_closed = False

    def listen(self, listener: Callable[[], None]) -> None:
        """Call this after every change, from the thread that has made it."""
        self._listeners.append(listener)

    @contextmanager
    def subscribe(self) -> Iterator[Subscription]:
        subscription = Subscription(asyncio.get_running_loop())
        self._subscriptions.add(subscription)
        if self._is_closed:
            subscription.put(None)
        try:
            yield subscription
        finally:
            self._subscriptions.discard(subscription)

    def publish(self, events: list[Event]) -> None:
        for subscription in list(self._subscriptions):
            for event in events:
                subscription.put(event)
        if events:
            for listener in self._listeners:
                listener()

    def close(self) -> None:
        """End all streams. A service that is stopping would otherwise wait for them."""
        self._is_closed = True
        for subscription in list(self._subscriptions):
            subscription.put(None)
