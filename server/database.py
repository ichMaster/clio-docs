"""The SQLite file: its settings, transactions and migrations."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Connection, create_engine, event
from sqlalchemy.orm import Session

from server.events import Events, announced

MIGRATIONS = Path(__file__).resolve().parent / "migrations"


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        # An error would otherwise repeat the parameters of its statement: the text of a document.
        self.engine = create_engine(URL.create("sqlite", database=str(path)), hide_parameters=True)
        event.listen(self.engine, "connect", _configure)
        event.listen(self.engine, "begin", _begin)
        self._writer = self.engine.execution_options(begin="BEGIN IMMEDIATE")
        self.events = Events()

    @contextmanager
    def read(self) -> Iterator[Session]:
        with Session(self.engine) as session:
            yield session

    @contextmanager
    def write(self) -> Iterator[Session]:
        """One transaction. It takes the write lock at the start, so what it reads stays current.

        What was announced in it is sent to the open browsers after the commit.
        """
        with Session(self._writer) as session:
            with session.begin():
                yield session
            self.events.publish(announced(session))

    def migrate(self) -> None:
        """Bring the tables up to date, in one transaction.

        To change a table, a migration makes a new one and drops the old. With foreign keys on, that
        would delete every row that refers to it, so they are checked afterwards instead.
        """
        config = Config()
        config.set_main_option("script_location", str(MIGRATIONS))
        connection = self._writer.connect()
        try:
            _driver(connection).execute("PRAGMA foreign_keys = OFF").close()
            with connection.begin():
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
                broken = connection.exec_driver_sql("PRAGMA foreign_key_check").first()
                if broken is not None:
                    raise RuntimeError(f"a migration left rows of {broken[0]} without their parent")
        finally:
            # The connection goes back to the pool with foreign keys on again.
            _driver(connection).execute("PRAGMA foreign_keys = ON").close()
            connection.close()

    def copy_to(self, path: Path) -> None:
        """Write a complete copy while the service keeps running."""
        connection = self.engine.raw_connection()
        try:
            connection.execute("VACUUM INTO ?", (str(path),)).close()
        finally:
            connection.close()

    def close(self) -> None:
        self.engine.dispose()


def _driver(connection: Connection) -> Any:
    return connection.connection.driver_connection


def _configure(connection: Any, _record: Any) -> None:
    # The driver must not start transactions itself: `_begin` does it, also for reads and for DDL.
    connection.isolation_level = None
    for pragma in ("busy_timeout = 5000", "journal_mode = WAL", "foreign_keys = ON"):
        connection.execute(f"PRAGMA {pragma}").close()


def _begin(connection: Connection) -> None:
    connection.exec_driver_sql(connection.get_execution_options().get("begin", "BEGIN"))
