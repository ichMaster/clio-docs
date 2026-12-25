"""The commands of docs/BACKUP.md §Restore a backup, run as they are written there."""

import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def home(tmp_path: Path) -> Path:
    data = tmp_path / "clio-docs" / "data"
    (data / "backups").mkdir(parents=True)
    (data / "backups" / "clio-2027-01-20.db").write_text("the backup")
    (data / "clio.db").write_text("the newest library")
    (data / "clio.db-wal").write_text("its last changes")
    docker = tmp_path / "bin" / "docker"
    docker.parent.mkdir()
    docker.write_text("#!/bin/sh\n")
    docker.chmod(0o755)
    return tmp_path


def follow_the_guide(home: Path) -> None:
    guide = (ROOT / "docs" / "BACKUP.md").read_text(encoding="utf-8")
    chapter = guide.split("## Restore a backup")[1]
    commands = "\n".join(re.findall(r"```bash\n(.*?)```", chapter, re.DOTALL))
    assert "clio-2027-01-20.db" in commands
    environment = {"HOME": str(home), "PATH": f"{home}/bin:{os.environ['PATH']}"}
    # Without `set -e`: pasted commands go on after one that failed.
    subprocess.run(["bash", "-c", commands], env=environment, check=False)


def test_the_restored_library_is_the_backup(home: Path) -> None:
    follow_the_guide(home)
    data = home / "clio-docs" / "data"
    assert (data / "clio.db").read_text() == "the backup"
    assert not (data / "clio.db-wal").exists()


def test_a_second_restore_keeps_the_library_that_was_put_aside(home: Path) -> None:
    follow_the_guide(home)
    follow_the_guide(home)
    kept = {path.read_text() for path in (home / "clio-docs").glob("before-restore*/clio.db")}
    assert "the newest library" in kept
