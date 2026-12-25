"""What happens without anyone's action: idle versions, the end of the trash's 30 days, backups."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta
from pathlib import Path

from starlette.concurrency import run_in_threadpool

from server.clock import Clock
from server.database import Database
from server.services.library import Library
from server.services.texts import Texts

KEPT_BACKUPS = 14
EVERY = 30.0  # seconds
RETRY_AFTER = timedelta(hours=1)

log = logging.getLogger("clio.maintenance")


class Maintenance:
    def __init__(
        self, database: Database, library: Library, texts: Texts, backup_dir: Path, clock: Clock
    ) -> None:
        self._database = database
        self._library = library
        self._texts = texts
        self._backup_dir = backup_dir
        self._clock = clock
        self._wait_until: datetime | None = None  # after a failed backup

    @asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        """Work in the background. At the end a step that has begun is finished first.

        Cancelling the task would not do that: its thread would go on with a closed database.
        """
        stop = asyncio.Event()

        async def work() -> None:
            while not stop.is_set():
                await run_in_threadpool(self.tick)
                with suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), EVERY)

        task = asyncio.create_task(work())
        try:
            yield
        finally:
            stop.set()
            await task

    def tick(self) -> None:
        for work in (self._texts.save_idle_drafts, self._daily_work):
            try:
                work()
            except Exception as error:
                # Only the kind of the error: its text could repeat a part of a document.
                log.error("%s failed: %s", work.__name__, type(error).__name__)

    def _daily_work(self) -> None:
        now = self._clock()
        backup = self._backup_dir / f"clio-{now:%Y-%m-%d}.db"
        is_waiting = self._wait_until is not None and now < self._wait_until
        if is_waiting or backup.exists():
            return
        # The file of the day also says that the work of the day is done, after a restart as well.
        self._library.remove_expired()
        try:
            self._write(backup)
            self._wait_until = None
        except Exception as error:
            self._wait_until = now + RETRY_AFTER
            log.error("no backup in CLIO_BACKUP_DIR: %s", type(error).__name__)

    def _write(self, backup: Path) -> None:
        self._backup_dir.mkdir(parents=True, exist_ok=True)
        # A copy that was interrupted must not look like a backup.
        unfinished = backup.with_suffix(".unfinished")
        self._remove_unfinished()  # of a service that was killed
        try:
            unfinished.touch(0o600)  # SQLite writes into an empty file and keeps its permissions
            self._database.copy_to(unfinished)
            unfinished.rename(backup)
        finally:
            # On a full disk the space is needed for the library itself.
            self._remove_unfinished()
        for old in sorted(self._backup_dir.glob("clio-????-??-??.db"))[:-KEPT_BACKUPS]:
            old.unlink()

    def _remove_unfinished(self) -> None:
        for file in self._backup_dir.glob("clio-*.unfinished*"):  # with the journal of SQLite
            file.unlink()
