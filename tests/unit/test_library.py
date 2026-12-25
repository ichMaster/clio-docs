from collections.abc import Callable

import pytest

from server.database import Database
from server.services.errors import FolderIntoItself, NotFound
from server.services.library import Library
from server.services.texts import Texts
from tests.conftest import FakeClock


@pytest.fixture
def library(database: Database, clock: FakeClock) -> Library:
    return Library(database, clock)


@pytest.fixture
def texts(database: Database, clock: FakeClock) -> Texts:
    return Texts(database, clock)


@pytest.fixture
def new_document(texts: Texts) -> Callable[..., int]:
    def create(name: str, folder_id: int | None = None) -> int:
        return texts.create(name, folder_id, f"text of {name}", "created").id

    return create


NewDocument = Callable[..., int]


def names(library: Library) -> tuple[set[str], set[str]]:
    folders, documents = library.tree()
    return {folder.name for folder in folders}, {document.name for document in documents}


def in_trash(library: Library) -> list[str]:
    return [item.name for item in library.trash()]


def test_a_folder_hides_everything_inside_when_it_is_deleted(
    library: Library, texts: Texts, new_document: NewDocument
) -> None:
    outer = library.create_folder("outer", None).id
    inner = library.create_folder("inner", outer).id
    document = new_document("deep", inner)
    new_document("top")

    library.delete_folder(outer)

    assert names(library) == (set(), {"top"})
    assert in_trash(library) == ["outer"]
    assert library.trash()[0].documents == 1
    for change in (
        lambda: texts.get(document),
        lambda: texts.save_draft(document, "x", 1),
        lambda: library.rename_document(document, "x"),
        lambda: library.move_document(document, None),
        lambda: library.delete_document(document),
        lambda: library.rename_folder(inner, "x"),
        lambda: library.create_folder("x", inner),
        lambda: library.move_folder(inner, None),
        lambda: texts.create("x", inner, "", "created"),
    ):
        with pytest.raises(NotFound):
            change()


def test_d0_2_8_a_recovered_folder_has_its_documents_and_their_versions(
    library: Library, texts: Texts, new_document: NewDocument
) -> None:
    outer = library.create_folder("outer", None).id
    inner = library.create_folder("inner", outer).id
    document = new_document("deep", inner)
    texts.save_draft(document, "second", 1)
    texts.save_version(document, "saved")
    before = texts.versions(document)

    library.delete_folder(outer)
    library.recover("folder", outer)

    assert names(library) == ({"outer", "inner"}, {"deep"})
    assert texts.get(document).text == "second"
    assert texts.versions(document) == before
    assert len(before) == 2
    assert in_trash(library) == []


def test_d0_2_8_what_was_deleted_before_its_folder_stays_in_the_trash(
    library: Library, clock: FakeClock, new_document: NewDocument
) -> None:
    folder = library.create_folder("folder", None).id
    document = new_document("deleted first", folder)
    new_document("deleted with the folder", folder)
    library.delete_document(document)
    clock.advance(minutes=1)
    library.delete_folder(folder)

    assert in_trash(library) == ["folder", "deleted first"]
    library.recover("folder", folder)
    assert names(library) == ({"folder"}, {"deleted with the folder"})
    assert in_trash(library) == ["deleted first"]


@pytest.mark.parametrize("is_removed", [True, False])
def test_an_item_without_its_folder_returns_to_the_top_level(
    library: Library, new_document: NewDocument, is_removed: bool
) -> None:
    folder = library.create_folder("folder", None).id
    inner = library.create_folder("inner", folder).id
    document = new_document("document", folder)
    library.delete_document(document)
    library.delete_folder(inner)
    library.delete_folder(folder)
    if is_removed:
        library.remove("folder", folder)

    library.recover("document", document)
    library.recover("folder", inner)

    folders, documents = library.tree()
    assert [(item.name, item.parent_id) for item in folders] == [("inner", None)]
    assert [(item.name, item.folder_id) for item in documents] == [("document", None)]


def test_d0_2_8_items_are_removed_after_30_days(
    library: Library, texts: Texts, clock: FakeClock, new_document: NewDocument
) -> None:
    folder = library.create_folder("folder", None).id
    inside = new_document("inside", folder)
    library.delete_folder(folder)
    clock.advance(days=1)
    library.delete_document(new_document("a day later"))
    new_document("kept")

    clock.advance(days=28, hours=23)
    library.remove_expired()
    assert in_trash(library) == ["a day later", "folder"]

    clock.advance(hours=1)
    library.remove_expired()
    assert in_trash(library) == ["a day later"]
    with pytest.raises(NotFound):
        library.recover("folder", folder)
    with pytest.raises(NotFound):
        texts.versions(inside)

    clock.advance(days=1)
    library.remove_expired()
    assert in_trash(library) == []
    assert names(library) == (set(), {"kept"})


def test_removing_a_folder_keeps_the_items_with_days_of_their_own(
    library: Library, clock: FakeClock, new_document: NewDocument
) -> None:
    outer = library.create_folder("outer", None).id
    inner = library.create_folder("inner", outer).id
    deep = new_document("deep", inner)
    library.delete_folder(inner)
    library.delete_document(new_document("single", outer))
    library.delete_folder(outer)

    library.remove("folder", outer)

    assert sorted(in_trash(library)) == ["inner", "single"]
    library.recover("folder", inner)
    folders, documents = library.tree()
    assert [item.name for item in folders] == ["inner"]
    assert [item.id for item in documents] == [deep]


def test_the_trash_can_be_emptied(library: Library, new_document: NewDocument) -> None:
    folder = library.create_folder("folder", None).id
    library.delete_document(new_document("inside", folder))
    library.delete_folder(folder)
    new_document("kept")

    library.empty_trash()

    assert in_trash(library) == []
    assert names(library) == (set(), {"kept"})


def test_an_id_is_never_used_again(library: Library, new_document: NewDocument) -> None:
    document = new_document("first")
    library.delete_document(document)
    library.remove("document", document)
    assert new_document("second") != document


def test_a_folder_cannot_be_moved_into_itself(library: Library) -> None:
    outer = library.create_folder("outer", None).id
    inner = library.create_folder("inner", outer).id
    for place in (outer, inner):
        with pytest.raises(FolderIntoItself):
            library.move_folder(outer, place)
    library.move_folder(inner, None)
    library.move_folder(outer, inner)
    folders, _ = library.tree()
    assert {item.name: item.parent_id for item in folders} == {"inner": None, "outer": inner}


def test_the_trash_says_where_an_item_was(library: Library, new_document: NewDocument) -> None:
    folder = library.create_folder("Notes", None).id
    library.delete_document(new_document("inside", folder))
    library.delete_document(new_document("top"))
    assert {item.name: item.was_in for item in library.trash()} == {"inside": "Notes", "top": None}
