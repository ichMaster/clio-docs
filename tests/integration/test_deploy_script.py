"""deploy/deploy.sh against a stand-in for the server: `ssh` runs the commands in a local folder."""

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT = ROOT / "deploy" / "deploy.sh"

COMMANDS = {
    "ssh": 'shift; cd "$SERVER_HOME" && HOME="$SERVER_HOME" exec bash -c "$*"',
    "scp": 'cp "$2" "$SERVER_HOME/${3#*:}"',
    "docker": """[ "$1" != version ] || { echo "${DOCKER_VERSION:-28.0.0}"; exit; }
echo "${CLIO_IMAGE_TAG:-$(sed -n 's/^CLIO_IMAGE_TAG=//p' .env)} $*" >> "$LOG"
case "$*" in
  *pull\\ --quiet) exit "${PULL_FAILS:-0}" ;;
  compose\\ up*) exit "${UP_FAILS:-0}" ;;
  images*) printf '%s\\n' ${IMAGES:-v0.1.0 sha-1111111 sha-2222222} '<none>' ;;
esac""",
    "curl": """[ -n "${SICK:-}" ] || printf '{"status":"ok"}'""",
    "sleep": "true",
    "seq": "echo 1 2 3",  # the tries of /health; 60 of them start too many programs for a test
}


class Server:
    def __init__(self, folder: Path) -> None:
        self.home = folder / "home"
        self.home.mkdir()
        self.log = folder / "docker.log"
        self.log.touch()
        self._bin = folder / "bin"
        self._bin.mkdir()
        for name, script in COMMANDS.items():
            (self._bin / name).write_text(f"#!/usr/bin/env bash\n{script}\n")
            (self._bin / name).chmod(0o755)

    @property
    def folder(self) -> Path:
        return self.home / "clio-docs"

    def prepare(self, running: str = "sha-1111111") -> None:
        (self.folder / "data").mkdir(parents=True)
        (self.folder / "clio.env").write_text("CLIO_PASSWORD_HASH=private\n")
        (self.folder / ".env").write_text(f"CLIO_IMAGE_TAG={running}\n")
        (self.folder / "working-tags").write_text(f"{running}\n")
        (self.folder / "compose.yaml").write_text("old")

    def deploy(self, *arguments: str, **environment: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [SCRIPT, *arguments],
            env={
                "PATH": f"{self._bin}:{os.environ['PATH']}",
                "SERVER_HOME": str(self.home),
                "LOG": str(self.log),
                "CLIO_SERVER": "server",
                **environment,
            },
            capture_output=True,
            text=True,
        )

    @property
    def removed_images(self) -> list[str]:
        calls = self.log.read_text().splitlines()
        return [call.rpartition(":")[2] for call in calls if " rmi " in call]

    @property
    def tag(self) -> str:
        return (self.folder / ".env").read_text().strip().removeprefix("CLIO_IMAGE_TAG=")

    @property
    def compose(self) -> str:
        return (self.folder / "compose.yaml").read_text()


@pytest.fixture
def server(tmp_path: Path) -> Server:
    return Server(tmp_path)


def test_the_new_image_is_pulled_first_and_then_started(server: Server) -> None:
    server.prepare()
    result = server.deploy("v0.1.0")
    assert result.returncode == 0, result.stderr
    assert "OK: v0.1.0 runs" in result.stdout
    assert "private" not in result.stdout + result.stderr
    assert server.tag == "v0.1.0"
    assert server.compose == (ROOT / "deploy" / "compose.yaml").read_text()
    calls = server.log.read_text().splitlines()
    assert calls[0] == "v0.1.0 compose -f compose.yaml.new pull --quiet"
    assert calls[1] == "v0.1.0 compose up --detach --quiet-pull"
    # The new image and the previous one stay.
    assert [call for call in calls if " rmi " in call] == [
        "v0.1.0 rmi ghcr.io/ichmaster/clio-docs:sha-2222222"
    ]


def test_without_a_tag_the_current_commit_is_deployed(server: Server) -> None:
    server.prepare()
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    assert server.deploy().returncode == 0
    assert server.tag == f"sha-{head[:7]}"


def test_a_dry_run_changes_nothing(server: Server) -> None:
    first = server.deploy("--dry-run", "v0.1.0")
    assert first.returncode == 0 and "first deployment" in first.stdout
    assert not server.folder.exists()
    server.prepare()
    result = server.deploy("--dry-run", "v0.1.0")
    assert result.returncode == 0
    assert "now running: sha-1111111" in result.stdout
    assert (server.tag, server.compose, server.log.read_text()) == ("sha-1111111", "old", "")


def test_an_image_that_cannot_be_pulled_leaves_the_service_alone(server: Server) -> None:
    server.prepare()
    assert server.deploy("v0.1.0", PULL_FAILS="1").returncode != 0
    assert (server.tag, server.compose) == ("sha-1111111", "old")
    assert "up" not in server.log.read_text().split()


def test_a_service_that_does_not_answer_is_a_failure(server: Server) -> None:
    server.prepare()
    result = server.deploy("v0.1.0", SICK="yes")
    assert result.returncode == 1
    assert "/health does not answer" in result.stderr
    assert "to go back: deploy/deploy.sh sha-1111111" in result.stderr
    assert "logs" in server.log.read_text()
    assert "rmi" not in server.log.read_text()


def test_a_container_that_does_not_start_is_a_failure(server: Server) -> None:
    server.prepare()
    result = server.deploy("v0.1.0", UP_FAILS="1")
    assert result.returncode == 1
    assert "FAILED: the container does not start" in result.stderr
    assert "to go back: deploy/deploy.sh sha-1111111" in result.stderr
    assert (server.folder / "working-tags").read_text() == "sha-1111111\n"
    assert "rmi" not in server.log.read_text()


@pytest.mark.parametrize("version", ["27.5.1", "9.0.0"])
def test_d0_1_10_an_old_docker_would_open_the_port_of_the_proxy(
    server: Server, version: str
) -> None:
    server.prepare()
    result = server.deploy("v0.1.0", DOCKER_VERSION=version)
    assert result.returncode == 1
    assert f"Docker {version} is too old" in result.stderr
    assert (server.tag, server.compose, server.log.read_text()) == ("sha-1111111", "old", "")


def test_without_its_configuration_nothing_is_started(server: Server) -> None:
    result = server.deploy("v0.1.0")
    assert result.returncode == 1
    assert "clio.env is missing" in result.stderr
    assert server.log.read_text() == ""


@pytest.mark.parametrize("tag", ["latest", "main", "v0.1", "sha-12345", "v0.1.0; reboot"])
def test_only_exact_tags_are_accepted(server: Server, tag: str) -> None:
    server.prepare()
    assert server.deploy(tag).returncode == 1
    assert server.tag == "sha-1111111"


@pytest.mark.parametrize(
    "arguments", [("v0.1.0", "--dry-run"), ("v0.1.0", "v0.2.0"), ("--dryrun", "v0.1.0")]
)
def test_an_argument_is_never_ignored(server: Server, arguments: tuple[str, ...]) -> None:
    server.prepare()
    server.deploy(*arguments)
    assert (server.tag, server.compose, server.log.read_text()) == ("sha-1111111", "old", "")


def test_a_failed_version_is_never_the_one_to_go_back_to(server: Server) -> None:
    server.prepare(running="sha-aaaaaaa")
    for _ in range(2):
        result = server.deploy("sha-bbbbbbb", SICK="yes")
        assert "to go back: deploy/deploy.sh sha-aaaaaaa" in result.stderr


def test_the_last_working_image_is_kept_after_a_failed_version(server: Server) -> None:
    server.prepare(running="sha-aaaaaaa")
    server.deploy("sha-bbbbbbb", SICK="yes")
    images = "sha-ccccccc sha-bbbbbbb sha-aaaaaaa"
    assert server.deploy("sha-ccccccc", IMAGES=images).returncode == 0
    assert server.removed_images == ["sha-bbbbbbb"]


def test_deploying_the_same_version_again_keeps_the_previous_image(server: Server) -> None:
    server.prepare(running="sha-aaaaaaa")
    images = "sha-bbbbbbb sha-aaaaaaa"
    for _ in range(2):
        assert server.deploy("sha-bbbbbbb", IMAGES=images).returncode == 0
    assert server.removed_images == []
