from pathlib import Path

import pytest

from tools.check_criteria import ids_in_ci, ids_in_python, ids_in_web, problems


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    for directory in ("specification", "tests/unit", "web/tests", "web/e2e", ".github/workflows"):
        (tmp_path / directory).mkdir(parents=True)
    return tmp_path


def write_roadmap(repository: Path, *items: str) -> None:
    (repository / "specification" / "ROADMAP.md").write_text("\n".join(items) + "\n")


def test_d0_1_8_a_ticked_item_without_a_test_is_a_problem(repository: Path) -> None:
    write_roadmap(repository, "- [x] D0.1.1 Something works.", "- [ ] D0.1.2 Not ready yet.")
    assert problems(repository) == ["D0.1.1 is ticked but has no test or CI step with its id"]


def test_a_test_with_the_id_satisfies_the_item(repository: Path) -> None:
    write_roadmap(repository, "- [x] D0.1.1 Something works.")
    (repository / "tests/unit/test_a.py").write_text("def test_d0_1_1_works(): ...\n")
    assert problems(repository) == []


def test_marked_items_and_the_trial_need_no_test(repository: Path) -> None:
    write_roadmap(
        repository,
        "- [x] D0.1.9 **Manual (owner):** the service opens.",
        "- [x] D0.4.1 **Live** Tiro answers.",
        "- [x] D0.7.1 The trial lasted two weeks.",
    )
    assert problems(repository) == []


def test_an_id_that_the_roadmap_does_not_have_is_a_problem(repository: Path) -> None:
    write_roadmap(repository, "- [ ] D0.1.1 Something works.")
    (repository / "tests/unit/test_a.py").write_text("def test_d0_9_9_typo(): ...\n")
    assert problems(repository) == ["D0.9.9 is named in a test but is not in the ROADMAP"]


def test_a_roadmap_without_items_is_a_problem(repository: Path) -> None:
    write_roadmap(repository, "# Roadmap")
    assert problems(repository) == ["no DoD items found in specification/ROADMAP.md"]


def test_ids_are_read_whole_and_skipped_tests_do_not_count() -> None:
    source = """
import pytest
def test_d0_2_10_long(): ...
async def test_d0_2_3_and_d0_2_4_together(): ...
def helper_d0_2_5(): ...
@pytest.mark.skip(reason="later")
def test_d0_2_6_skipped(): ...
"""
    assert ids_in_python(source) == {"D0.2.10", "D0.2.3", "D0.2.4"}


def test_ids_in_titles_of_interface_tests() -> None:
    source = """
test('D0.1.3 opens the library', async () => {});
test(
  "D0.1.6 texts are in English", () => {});
test.skip('D0.1.4 skipped', () => {});
// D0.1.5 in a comment
"""
    assert ids_in_web(source) == {"D0.1.3", "D0.1.6"}


def test_ids_in_names_of_ci_steps() -> None:
    assert ids_in_ci("      - name: D0.1.7 Run the gates\n        run: echo D0.1.8\n") == {"D0.1.7"}
