"""The addresses of ACCESS.md §Library and §Text and versions."""

import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server.api.library import MAX_TEXT

SAMPLES = sorted((Path(__file__).parents[2] / "samples").glob("*.md"))


def create(client: TestClient, name: str, **fields: object) -> dict:
    response = client.post("/api/documents", json={"name": name, **fields})
    assert response.status_code == 201
    return response.json()


def folder(client: TestClient, name: str, parent_id: int | None = None) -> int:
    response = client.post("/api/folders", json={"name": name, "parent_id": parent_id})
    assert response.status_code == 201
    return response.json()["id"]


def test_the_tree_lists_folders_and_documents_without_text(signed_in: TestClient) -> None:
    notes = folder(signed_in, " Notes ")
    document = create(signed_in, "Plan", folder_id=notes, text="secret")
    assert signed_in.get("/api/tree").json() == {
        "folders": [{"id": notes, "name": "Notes", "parent_id": None}],
        "documents": [
            {
                "id": document["id"],
                "name": "Plan",
                "folder_id": notes,
                "version_created_at": "2027-01-01T12:00:00Z",
                "version_author": None,
                "open_comments": 0,
                "waiting_proposals": 0,
            }
        ],
    }


def test_a_document_has_its_draft_and_its_version(signed_in: TestClient) -> None:
    document = create(signed_in, "Plan")
    version = signed_in.get(f"/api/documents/{document['id']}/versions").json()[0]
    assert document == {
        "id": document["id"],
        "name": "Plan",
        "folder_id": None,
        "text": "",
        "draft_revision": 1,
        "current_version_id": version["id"],
    }
    assert signed_in.get(f"/api/documents/{document['id']}").json() == document


def test_a_change_of_the_name_does_not_move_the_item(signed_in: TestClient) -> None:
    outer, inner = folder(signed_in, "outer"), folder(signed_in, "inner")
    document = create(signed_in, "doc", folder_id=outer)["id"]
    assert signed_in.patch(f"/api/folders/{inner}", json={"parent_id": outer}).status_code == 204
    assert signed_in.patch(f"/api/folders/{inner}", json={"name": "in"}).status_code == 204
    assert signed_in.patch(f"/api/documents/{document}", json={"name": "d"}).status_code == 204
    tree = signed_in.get("/api/tree").json()
    assert {(item["name"], item["parent_id"]) for item in tree["folders"]} == {
        ("outer", None),
        ("in", outer),
    }
    assert [(item["name"], item["folder_id"]) for item in tree["documents"]] == [("d", outer)]

    assert signed_in.patch(f"/api/folders/{inner}", json={"parent_id": None}).status_code == 204
    assert (
        signed_in.patch(f"/api/documents/{document}", json={"folder_id": None}).status_code == 204
    )
    tree = signed_in.get("/api/tree").json()
    assert {item["parent_id"] for item in tree["folders"]} == {None}
    assert tree["documents"][0]["folder_id"] is None


def test_a_folder_into_itself_is_refused(signed_in: TestClient) -> None:
    outer = folder(signed_in, "outer")
    inner = folder(signed_in, "inner", outer)
    response = signed_in.patch(f"/api/folders/{outer}", json={"parent_id": inner})
    assert (response.status_code, response.json()) == (409, {"code": "folder_into_itself"})


@pytest.mark.parametrize("name", ["", "   ", "x" * 201, None, 5])
def test_a_name_is_needed(signed_in: TestClient, name: object) -> None:
    for address in ("/api/folders", "/api/documents"):
        assert signed_in.post(address, json={"name": name}).status_code == 422


@pytest.mark.parametrize("text", ["x" * (MAX_TEXT + 1), "\\ud800"], ids=["too long", "not text"])
def test_a_text_that_cannot_be_stored_is_refused(signed_in: TestClient, text: str) -> None:
    body = f'{{"name": "a", "text": "{text}"}}'
    headers = {"Content-Type": "application/json"}
    assert signed_in.post("/api/documents", content=body, headers=headers).status_code == 422
    assert signed_in.get("/api/tree").json()["documents"] == []


def test_missing_objects_answer_404(signed_in: TestClient) -> None:
    for method, address, body in (
        ("GET", "/api/documents/9", None),
        ("PATCH", "/api/documents/9", {"name": "x"}),
        ("DELETE", "/api/documents/9", None),
        ("PUT", "/api/documents/9/draft", {"text": "", "draft_revision": 1}),
        ("GET", "/api/documents/9/versions", None),
        ("POST", "/api/documents/9/versions", {"reason": "saved"}),
        ("POST", "/api/documents/9/restore", {"version_id": 1}),
        ("GET", "/api/documents/9/export", None),
        ("GET", "/api/versions/9", None),
        ("PATCH", "/api/folders/9", {"name": "x"}),
        ("DELETE", "/api/folders/9", None),
        ("POST", "/api/folders", {"name": "x", "parent_id": 9}),
        ("POST", "/api/documents", {"name": "x", "folder_id": 9}),
        ("POST", "/api/trash/folder/9/recover", {}),
        ("DELETE", "/api/trash/document/9", None),
    ):
        response = signed_in.request(method, address, json=body)
        assert (response.status_code, response.json()) == (404, {"code": "not_found"}), address


def test_d0_2_5_an_out_of_date_revision_gets_409_with_the_current_state(
    signed_in: TestClient,
) -> None:
    document = create(signed_in, "Plan", text="one")
    address = f"/api/documents/{document['id']}"
    saved = signed_in.put(f"{address}/draft", json={"text": "two", "draft_revision": 1})
    assert saved.json() == {
        "draft_revision": 2,
        "current_version_id": document["current_version_id"],
    }

    old = {"text": "three", "draft_revision": 1}
    for response in (
        signed_in.put(f"{address}/draft", json=old),
        signed_in.post(f"{address}/versions", json={"reason": "saved", "draft": old}),
    ):
        assert response.status_code == 409
        assert response.json() == {
            "code": "document_changed",
            "document": {**document, "text": "two", "draft_revision": 2},
        }
    assert signed_in.get(address).json()["text"] == "two"


def test_the_last_request_of_a_page_follows_one_without_an_answer(signed_in: TestClient) -> None:
    address = f"/api/documents/{create(signed_in, 'Plan', text='one')['id']}"
    signed_in.put(f"{address}/draft", json={"text": "two", "draft_revision": 1})
    draft = {"text": "three", "draft_revision": 1, "previous_text": "not two"}
    refused = signed_in.post(f"{address}/versions", json={"reason": "left", "draft": draft})
    assert (refused.status_code, refused.json()["code"]) == (409, "document_changed")
    draft["previous_text"] = "two"
    saved = signed_in.post(f"{address}/versions", json={"reason": "left", "draft": draft})
    assert saved.json()["draft_revision"] == 3
    assert signed_in.get(address).json()["text"] == "three"


def test_the_version_record(signed_in: TestClient) -> None:
    document = create(signed_in, "Plan", text="one")
    address = f"/api/documents/{document['id']}"
    draft = {"text": "two", "draft_revision": 1}
    signed_in.post(f"{address}/versions", json={"reason": "saved", "draft": draft})
    first, second = document["current_version_id"], document["current_version_id"] + 1
    restored = signed_in.post(f"{address}/restore", json={"version_id": first}).json()
    assert (restored["text"], restored["draft_revision"]) == ("one", 3)

    common = {
        "author_type": "user",
        "author_name": None,
        "created_at": "2027-01-01T12:00:00Z",
        "proposal_id": None,
        "comment_text": None,
    }
    versions = [
        {"id": second + 1, "number": 3, "reason": "restored", "restored_number": 1, **common},
        {"id": second, "number": 2, "reason": "saved", "restored_number": None, **common},
        {"id": first, "number": 1, "reason": "imported", "restored_number": None, **common},
    ]
    assert signed_in.get(f"{address}/versions").json() == versions
    assert signed_in.get(f"/api/versions/{second}").json() == {
        **versions[1],
        "document_id": document["id"],
        "text": "two",
    }


@pytest.mark.parametrize("path", SAMPLES, ids=lambda path: path.name)
def test_d0_2_3_an_exported_file_is_identical_to_the_imported_one(
    signed_in: TestClient, path: Path
) -> None:
    document = create(signed_in, path.stem, text=path.read_bytes().decode())
    response = signed_in.get(f"/api/documents/{document['id']}/export")
    assert response.content == path.read_bytes()
    assert response.headers["content-disposition"] == (f"attachment; filename*=UTF-8''{path.name}")


def test_d0_2_3_the_archive_has_the_folders_and_the_same_files(signed_in: TestClient) -> None:
    notes = folder(signed_in, "Нотатки")
    deep = folder(signed_in, "a/b", notes)
    folder(signed_in, "empty")
    deleted = folder(signed_in, "deleted")
    create(signed_in, "gone", folder_id=deleted, text="gone")
    signed_in.delete(f"/api/folders/{deleted}")
    create(signed_in, "top", text="\ufeffodd\r\n")
    create(signed_in, "Same", folder_id=notes, text="1")
    create(signed_in, "same", folder_id=notes, text="2")
    create(signed_in, "../up", folder_id=deep, text="3")

    response = signed_in.get("/api/export")
    assert "clio-docs-2027-01-01.zip" in response.headers["content-disposition"]
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    assert {name: archive.read(name).decode() for name in archive.namelist()} == {
        "Нотатки/": "",
        "Нотатки/a_b/": "",
        "empty/": "",
        "top.md": "\ufeffodd\r\n",
        "Нотатки/Same.md": "1",
        "Нотатки/same (2).md": "2",
        "Нотатки/a_b/_up.md": "3",
    }


def test_the_trash(signed_in: TestClient) -> None:
    notes = folder(signed_in, "Notes")
    document = create(signed_in, "Plan", folder_id=notes)["id"]
    signed_in.delete(f"/api/documents/{document}")
    assert signed_in.get("/api/trash").json() == [
        {
            "kind": "document",
            "id": document,
            "name": "Plan",
            "was_in": "Notes",
            "documents": 0,
            "deleted_at": "2027-01-01T12:00:00Z",
            "removed_at": "2027-01-31T12:00:00Z",
        }
    ]
    assert signed_in.get(f"/api/documents/{document}").status_code == 404
    assert signed_in.post(f"/api/trash/document/{document}/recover").status_code == 204
    assert signed_in.get(f"/api/documents/{document}").status_code == 200

    signed_in.delete(f"/api/folders/{notes}")
    assert signed_in.delete(f"/api/trash/folder/{notes}").status_code == 204
    assert signed_in.get("/api/trash").json() == []
    signed_in.delete(f"/api/documents/{create(signed_in, 'x')['id']}")
    assert signed_in.delete("/api/trash").status_code == 204
    assert signed_in.get("/api/trash").json() == []
