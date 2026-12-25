"""What the deployment promises in ARCHITECTURE.md §Deployment and §Configuration and secrets."""

import ipaddress
import re
import subprocess
from pathlib import Path

import pytest
import yaml

from server.config import HOME_PORT

ROOT = Path(__file__).resolve().parent.parent.parent


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_the_port_is_open_only_on_the_server_itself() -> None:
    service = yaml.safe_load(read("deploy/compose.yaml"))["services"]["clio"]
    assert service["ports"] == ["127.0.0.1:${CLIO_PORT:-8220}:8220"]
    assert "network_mode" not in service


def test_d0_1_10_the_guide_publishes_the_home_port_only_in_the_home_network() -> None:
    example = re.search(r"```yaml\n(.*?)```", read("docs/DEPLOY.md"), re.S)
    assert example
    service = yaml.safe_load(example[1])["services"]["clio"]
    host, port, inside = service["ports"][0].split(":")
    assert ipaddress.ip_address(host).is_private
    assert service["environment"] == {"CLIO_HOME_URL": f"http://{host}:{port}"}
    # Another port than the one that trusts the headers of the reverse proxy.
    assert int(inside) == HOME_PORT != 8220


def test_the_image_never_comes_from_a_tag_nobody_chose() -> None:
    service = yaml.safe_load(read("deploy/compose.yaml"))["services"]["clio"]
    assert service["image"].startswith("ghcr.io/ichmaster/clio-docs:${CLIO_IMAGE_TAG:?")


def test_the_example_names_documented_variables_and_has_no_values() -> None:
    documented = set(
        re.findall(r"^\| `(C[A-Z_]+)` \|", read("specification/ARCHITECTURE.md"), re.M)
    )
    lines = re.findall(r"^(?:# )?([A-Z_]+)=(.*)$", read(".env.example"), re.M)
    assert {name for name, _ in lines} >= {"CLIO_PUBLIC_URL", "CLIO_PASSWORD_HASH"}
    assert {name for name, _ in lines} <= documented
    assert {value for _, value in lines} == {""}


@pytest.mark.parametrize("name", ["clio.env", ".env", "deploy/.server", ".data/clio.db"])
def test_private_files_cannot_be_committed(name: str) -> None:
    assert subprocess.run(["git", "check-ignore", "-q", name], cwd=ROOT).returncode == 0


def test_private_files_stay_out_of_the_image() -> None:
    lines = [line for line in read(".dockerignore").splitlines() if line and line[0] != "#"]
    assert lines[0] == "*"
    assert {line[1:] for line in lines if line.startswith("!")} == {
        "pyproject.toml",
        "uv.lock",
        "server",
        "web",
    }
    assert "**/.env*" in lines
