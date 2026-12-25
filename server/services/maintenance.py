"""What happens without anyone's action: idle versions, the end of the trash's 30 days, backups."""

import asyncio
import logging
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

    async def run(self) -> None:
        while True:
            await run_in_threadpool(self.tick)
            await asyncio.sleep(EVERY)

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
        unfinished.unlink(missing_ok=True)
        self._database.copy_to(unfinished)
        unfinished.chmod(0o600)
        unfinished.rename(backup)
        for old in sorted(self._backup_dir.glob("clio-????-??-??.db"))[:-KEPT_BACKUPS]:
            old.unlink()
