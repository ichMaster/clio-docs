"""The editor finds the same blocks: web/tests/samples.test.ts reads the same files."""

import json
from pathlib import Path

import pytest

from server.services.blocks import blocks_of

SAMPLES = Path(__file__).parents[2] / "samples"
EXPECTED = SAMPLES / "blocks.json"
FILES = sorted(path.name for path in SAMPLES.glob("*.md"))


def found(name: str) -> list[list[str | int]]:
    text = (SAMPLES / name).read_bytes().decode()
    return [[block.kind, block.first_line, block.last_line] for block in blocks_of(text)]


@pytest.mark.parametrize("name", FILES)
def test_d0_2_2_the_server_finds_the_blocks_of_every_sample(name: str) -> None:
    assert found(name) == json.loads(EXPECTED.read_text())[name]


def test_d0_2_2_every_sample_has_its_blocks_recorded() -> None:
    assert sorted(json.loads(EXPECTED.read_text())) == FILES


if __name__ == "__main__":
    lines = [f"  {json.dumps(name)}: {json.dumps(found(name))}" for name in FILES]
    EXPECTED.write_text("{\n" + ",\n".join(lines) + "\n}\n")
