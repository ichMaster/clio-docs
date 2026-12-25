from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text

from server.database import Database
from server.models import Base


def test_the_migrations_make_the_tables_of_the_models(database: Database) -> None:
    with database.engine.connect() as connection:
        context = MigrationContext.configure(connection)
        assert compare_metadata(context, Base.metadata) == []


def test_the_migrations_can_run_again(tmp_path: Path) -> None:
    for _ in range(2):
        database = Database(tmp_path / "clio.db")
        database.migrate()
        database.close()


def test_wal_and_foreign_keys_are_on_in_every_connection(database: Database) -> None:
    with database.engine.connect() as first, database.engine.connect() as second:
        for connection in (first, second):
            assert connection.scalar(text("PRAGMA journal_mode")) == "wal"
            assert connection.scalar(text("PRAGMA foreign_keys")) == 1


def test_a_failed_transaction_leaves_nothing(database: Database) -> None:
    insert = text(
        "INSERT INTO user_session (token_hash, device_name, created_at, last_used_at) "
        "VALUES ('a', 'b', '2027-01-01', '2027-01-01')"
    )
    try:
        with database.write() as db:
            db.execute(insert)
            raise RuntimeError("stop")
    except RuntimeError:
        pass
    with database.read() as db:
        assert db.scalar(text("SELECT count(*) FROM user_session")) == 0
