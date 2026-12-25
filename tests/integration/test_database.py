from pathlib import Path

import pytest
from alembic import command, op
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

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


def test_the_devices_stay_signed_in_after_the_change_of_their_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = Database(tmp_path / "clio.db")
    upgrade = command.upgrade
    with monkeypatch.context() as before:
        before.setattr(command, "upgrade", lambda config, _: upgrade(config, "0003"))
        database.migrate()
    device = (7, "hash", "Phone", "2027-01-01 12:00:00.000000", "2027-01-02 12:00:00.000000")
    with database.write() as db:
        db.execute(text(f"INSERT INTO user_session VALUES {device}"))
    database.migrate()
    with database.read() as db:
        assert db.execute(text("SELECT * FROM user_session")).one() == device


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


def test_a_migration_that_makes_a_table_anew_keeps_the_rows_that_refer_to_it(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    with database.write() as db:
        db.execute(text("INSERT INTO folder (id, name) VALUES (1, 'folder')"))
        db.execute(
            text(
                "INSERT INTO document (name, folder_id, draft_text, draft_revision) "
                "VALUES ('document', 1, '', 1)"
            )
        )

    def upgrade(_config: object, _revision: str) -> None:
        with (
            _config.attributes["connection"].begin_nested(),
            op.Operations.context(
                MigrationContext.configure(_config.attributes["connection"])
            ) as operations,
            operations.batch_alter_table("folder", recreate="always"),
        ):
            pass

    monkeypatch.setattr(command, "upgrade", upgrade)
    database.migrate()

    with database.read() as db:
        assert db.scalar(text("SELECT count(*) FROM document")) == 1
        assert db.scalar(text("PRAGMA foreign_keys")) == 1


def test_a_migration_that_leaves_broken_references_changes_nothing(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    def upgrade(config: object, _revision: str) -> None:
        config.attributes["connection"].exec_driver_sql(
            "INSERT INTO document (name, folder_id, draft_text, draft_revision) "
            "VALUES ('document', 7, '', 1)"
        )

    monkeypatch.setattr(command, "upgrade", upgrade)
    with pytest.raises(RuntimeError, match="document"):
        database.migrate()
    with database.read() as db:
        assert db.scalar(text("SELECT count(*) FROM document")) == 0


def test_an_error_does_not_repeat_the_text_of_a_document(database: Database) -> None:
    with pytest.raises(SQLAlchemyError) as error, database.write() as db:
        db.execute(text("INSERT INTO nowhere VALUES (:text)"), {"text": "a private text"})
    assert "a private text" not in str(error.value)
