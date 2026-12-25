"""The event stream: `GET /api/events` (ACCESS.md §Events)."""

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from server.events import Events
from server.services.sessions import Sessions

# Without an event, something is sent this often: it finds a connection that is gone, and keeps a
# proxy from closing one that is only quiet.
HEARTBEAT = 15.0  # seconds
RECONNECT_AFTER = 1_000  # milliseconds


def events_router(events: Events, sessions: Sessions) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/events")
    async def stream(request: Request) -> StreamingResponse:
        # A proxy must pass every event on at once.
        headers = {"X-Accel-Buffering": "no"}
        changes = _changes(events, sessions, request.state.session_id)
        return StreamingResponse(changes, media_type="text/event-stream", headers=headers)

    return router


async def _changes(events: Events, sessions: Sessions, session_id: int) -> AsyncIterator[str]:
    with events.subscribe() as subscription:
        # From here on nothing is missed, so the browser reads the current state once more.
        yield f"retry: {RECONNECT_AFTER}\nevent: ready\ndata: {{}}\n\n"
        while True:
            try:
                event = await asyncio.wait_for(subscription.next(), HEARTBEAT)
            except TimeoutError:
                message = ":\n\n"
            else:
                if event is None:
                    return
                message = f"event: {event.name}\ndata: {json.dumps(event.data)}\n\n"
            # An ended session gets nothing more, although its stream was opened before.
            if not await run_in_threadpool(sessions.is_valid, session_id):
                return
            yield message
