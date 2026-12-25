import logging
import shutil
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server.app import create_app
from server.config import Settings
from server.database import Database
from server.services.library import Library
from server.services.maintenance import Maintenance
from server.services.texts import Texts
from tests.conftest import PASSWORD_HASH, PUBLIC_URL, FakeClock


class Service:
    def __init__(self, database: Database, backup_dir: Path, clock: FakeClock) -> None:
        self.library = Library(database, clock)
        self.texts = Texts(database, clock)
        self.daily = Maintenance(database, self.library, self.texts, backup_dir, clock)


@pytest.fixture
def backup_dir(tmp_path: Path) -> Path:
    return tmp_path / "another disk" / "backups"


@pytest.fixture
def service(database: Database, backup_dir: Path, clock: FakeClock) -> Service:
    return Service(database, backup_dir, clock)


def test_d0_2_9_a_backup_is_written_every_day_and_14_are_kept(
    service: Service, backup_dir: Path, clock: FakeClock
) -> None:
    for _ in range(20 * 24):
        service.daily.tick()
        clock.advance(hours=1)

    files = sorted(path.name for path in backup_dir.iterdir())
    # The clock starts on 2027-01-01 at noon.
    assert files == [f"clio-2027-01-{day:02}.db" for day in range(8, 22)]


def test_d0_2_9_a_service_started_from_a_backup_shows_the_same_documents(
    service: Service, backup_dir: Path, tmp_path: Path, web_dir: Path, clock: FakeClock
) -> None:
    folder = service.library.create_folder("Folder", None).id
    document = service.texts.create("Notes", folder, "# Нотатки\r\n", "imported").id
    service.texts.save_draft(document, "a draft", 1)
    service.daily.tick()

    data_dir = tmp_path / "restored"
    data_dir.mkdir()
    (backup,) = backup_dir.iterdir()
    assert backup.stat().st_mode & 0o777 == 0o600
    shutil.copy(backup, data_dir / "clio.db")
    create_app(Settings(PUBLIC_URL, data_dir, PASSWORD_HASH, backup_dir), web_dir, clock)
    database = Database(data_dir / "clio.db")
    restored = Service(database, backup_dir, clock)
    assert restored.library.tree() == service.library.tree()
    assert restored.texts.get(document) == service.texts.get(document)
    assert restored.texts.versions(document) == service.texts.versions(document)
    database.close()


def test_the_daily_work_removes_expired_items(service: Service, clock: FakeClock) -> None:
    service.library.delete_document(service.texts.create("old", None, "", "created").id)
    clock.advance(days=30)
    service.daily.tick()
    assert service.library.trash() == []


def test_a_failed_backup_is_tried_again_and_reported_without_any_text(
    service: Service, backup_dir: Path, clock: FakeClock, caplog: pytest.LogCaptureFixture
) -> None:
    backup_dir.parent.write_text("a file where the folder should be")
    service.texts.create("private name", None, "private text", "created")
    with caplog.at_level(logging.ERROR):
        service.daily.tick()
        service.daily.tick()
    assert len(caplog.records) == 1
    assert "private" not in caplog.text

    backup_dir.parent.unlink()
    clock.advance(hours=1)
    service.daily.tick()
    assert [path.name for path in backup_dir.iterdir()] == ["clio-2027-01-01.db"]


def test_an_interrupted_backup_is_not_taken_for_a_backup(
    service: Service, backup_dir: Path
) -> None:
    backup_dir.mkdir(parents=True)
    (backup_dir / "clio-2027-01-01.unfinished").write_text("half a file")
    service.daily.tick()
    assert [path.name for path in backup_dir.iterdir()] == ["clio-2027-01-01.db"]


def test_a_backup_that_cannot_be_written_leaves_nothing_on_the_disk(
    service: Service, database: Database, backup_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full_disk(path: Path) -> None:
        path.write_text("a part of the library")
        path.with_name(f"{path.name}-journal").write_text("a part of the library")
        raise OSError("no space left on device")

    monkeypatch.setattr(database, "copy_to", full_disk)
    service.daily.tick()
    assert list(backup_dir.iterdir()) == []


def test_what_a_stopped_service_left_is_removed_on_another_day(
    service: Service, backup_dir: Path
) -> None:
    backup_dir.mkdir(parents=True)
    for name in ("clio-2026-12-31.unfinished", "clio-2026-12-31.unfinished-journal"):
        (backup_dir / name).write_text("half a file")
    service.daily.tick()
    assert [path.name for path in backup_dir.iterdir()] == ["clio-2027-01-01.db"]


def test_nobody_else_can_read_a_backup_while_it_is_written(
    service: Service, database: Database, backup_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    modes: list[int] = []
    copy_to = database.copy_to

    def watched(path: Path) -> None:
        modes.append(path.stat().st_mode & 0o777)
        copy_to(path)
        modes.append(path.stat().st_mode & 0o777)

    monkeypatch.setattr(database, "copy_to", watched)
    service.daily.tick()
    assert modes == [0o600, 0o600]


def test_the_service_finishes_a_step_that_has_begun_before_it_stops(
    settings: Settings, web_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    steps = []

    def tick(_self: Maintenance) -> None:
        steps.append("begun")
        time.sleep(0.3)
        steps.append("finished")

    monkeypatch.setattr(Maintenance, "tick", tick)
    with TestClient(create_app(settings, web_dir)):
        while not steps:
            time.sleep(0.01)
    assert steps == ["begun", "finished"]
