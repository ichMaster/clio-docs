import pytest

from server.database import Database
from server.services.errors import NotFound
from server.services.library import Library
from server.services.texts import DocumentChanged, Texts
from tests.conftest import FakeClock


@pytest.fixture
def texts(database: Database, clock: FakeClock) -> Texts:
    return Texts(database, clock)


@pytest.fixture
def document(texts: Texts) -> int:
    return texts.create("name", None, "one", "imported").id


def history(texts: Texts, document: int) -> list[tuple[int, str, str]]:
    """The versions, the first one first."""
    items = reversed(texts.versions(document))
    return [(item.number, item.reason, texts.version(item.id).text) for item in items]


def test_a_new_document_has_its_first_version(texts: Texts, document: int) -> None:
    assert history(texts, document) == [(1, "imported", "one")]
    assert texts.get(document).current_version_id == texts.versions(document)[0].id


def test_autosave_creates_no_version(texts: Texts, document: int) -> None:
    saved = texts.save_draft(document, "two", 1)
    assert (saved.text, saved.draft_revision) == ("two", 2)
    assert history(texts, document) == [(1, "imported", "one")]


def test_d0_2_5_an_older_text_does_not_overwrite_a_newer_one(texts: Texts, document: int) -> None:
    texts.save_draft(document, "from the phone", 1)

    with pytest.raises(DocumentChanged) as error:
        texts.save_draft(document, "from the computer", 1)
    assert error.value.current.text == "from the phone"
    assert error.value.current.draft_revision == 2
    with pytest.raises(DocumentChanged):
        texts.save_version(document, "saved", "from the computer", 1)

    assert texts.get(document).text == "from the phone"
    assert len(texts.versions(document)) == 1


def test_a_repeated_request_with_the_same_text_is_no_conflict(texts: Texts, document: int) -> None:
    texts.save_draft(document, "two", 1)
    assert texts.save_draft(document, "two", 1).draft_revision == 2


@pytest.mark.parametrize("reason", ["saved", "left"])
def test_d0_2_6_saving_and_leaving_create_one_version(
    texts: Texts, document: int, reason: str
) -> None:
    texts.save_draft(document, "two", 1)
    texts.save_version(document, reason)
    texts.save_version(document, reason)
    assert history(texts, document) == [(1, "imported", "one"), (2, reason, "two")]


def test_d0_2_6_five_minutes_without_typing_create_one_version(
    texts: Texts, document: int, clock: FakeClock
) -> None:
    texts.save_draft(document, "two", 1)
    clock.advance(minutes=4)
    texts.save_draft(document, "three", 2)
    clock.advance(minutes=4, seconds=59)
    texts.save_idle_drafts()
    assert len(texts.versions(document)) == 1

    clock.advance(seconds=1)
    texts.save_idle_drafts()
    assert history(texts, document) == [(1, "imported", "one"), (2, "idle", "three")]

    clock.advance(hours=1)
    texts.save_idle_drafts()
    assert len(texts.versions(document)) == 2


def test_d0_2_6_without_changes_no_version_is_created(
    texts: Texts, document: int, clock: FakeClock
) -> None:
    texts.save_version(document, "saved")
    texts.save_draft(document, "two", 1)
    texts.save_draft(document, "one", 2)
    clock.advance(minutes=5)
    texts.save_idle_drafts()
    assert len(texts.versions(document)) == 1


def test_a_version_can_take_the_text_that_was_not_saved_yet(texts: Texts, document: int) -> None:
    saved = texts.save_version(document, "left", "two", 1)
    assert saved.draft_revision == 2
    assert history(texts, document) == [(1, "imported", "one"), (2, "left", "two")]


def test_d0_2_7_restoring_adds_a_version_and_keeps_the_others(texts: Texts, document: int) -> None:
    first = texts.get(document).current_version_id
    texts.save_version(document, "saved", "two", 1)
    texts.save_draft(document, "not in the history yet", 2)

    restored = texts.restore(document, first)

    assert restored.text == "one"
    assert restored.draft_revision == 4
    assert history(texts, document) == [
        (1, "imported", "one"),
        (2, "saved", "two"),
        (3, "before_restore", "not in the history yet"),
        (4, "restored", "one"),
    ]
    assert texts.versions(document)[0].restored_number == 1
    with pytest.raises(DocumentChanged):
        texts.save_draft(document, "from an editor with the old text", 3)


def test_a_version_of_another_document_cannot_be_restored(texts: Texts, document: int) -> None:
    other = texts.create("other", None, "other", "created")
    with pytest.raises(NotFound):
        texts.restore(document, other.current_version_id)
    assert texts.get(document).text == "one"


def test_the_versions_of_a_deleted_document_are_hidden(
    texts: Texts, document: int, database: Database, clock: FakeClock
) -> None:
    version = texts.get(document).current_version_id
    Library(database, clock).delete_document(document)
    for read in (lambda: texts.versions(document), lambda: texts.version(version)):
        with pytest.raises(NotFound):
            read()


def test_d0_2_5_a_last_request_follows_one_whose_answer_never_came(
    texts: Texts, document: int
) -> None:
    texts.save_draft(document, "two", 1)
    saved = texts.save_version(document, "left", "three", 1, previous_text="two")
    assert (saved.text, saved.draft_revision) == ("three", 3)

    texts.save_draft(document, "from the phone", 3)
    with pytest.raises(DocumentChanged):
        texts.save_version(document, "left", "five", 3, previous_text="four")
    assert texts.get(document).text == "from the phone"
