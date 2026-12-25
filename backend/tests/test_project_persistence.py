from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.auth import session_store
from app.file_persistence import FileProjectRepository, repository
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    data_dir = tmp_path / "private-data"
    monkeypatch.setattr(repository, "data_dir", data_dir)
    monkeypatch.setattr(repository, "projects_dir", data_dir / "projects")
    monkeypatch.setattr(repository, "locks_dir", data_dir / "locks")
    monkeypatch.setattr(session_store, "data_dir", data_dir)
    monkeypatch.setattr(session_store, "sessions_dir", data_dir / "sessions")
    monkeypatch.setattr(session_store, "locks_dir", data_dir / "locks")
    monkeypatch.setattr(
        session_store, "secret_path", data_dir / "session-signing.key"
    )
    with TestClient(app) as test_client:
        yield test_client


def _guest(client: TestClient) -> tuple[str, str]:
    response = client.post("/api/v1/auth/guest", json={})
    assert response.status_code == 201
    session = response.json()
    return session["access_token"], session["user"]["id"]


def test_guest_sessions_refresh_and_reject_reused_refresh_token(client):
    response = client.post("/api/v1/auth/guest", json={})
    assert response.status_code == 201
    initial = response.json()
    assert initial["user"]["is_guest"] is True
    assert initial["user"]["is_anonymous"] is True

    refreshed = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": initial["refresh_token"]},
    )
    assert refreshed.status_code == 200
    next_session = refreshed.json()
    assert next_session["user"]["id"] == initial["user"]["id"]
    assert next_session["refresh_token"] != initial["refresh_token"]

    replay = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": initial["refresh_token"]},
    )
    assert replay.status_code == 401


def test_project_crud_persists_to_disk_and_is_owner_scoped(client, tmp_path):
    owner_token, owner_id = _guest(client)
    headers = {"Authorization": f"Bearer {owner_token}"}
    created = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "  Meadow plan  ", "location": "North district"},
    )
    assert created.status_code == 201
    project = created.json()
    assert project["name"] == "Meadow plan"
    assert project["status"] == "draft"

    updated = client.patch(
        f"/api/v1/projects/{project['id']}",
        headers=headers,
        json={"description": "First saved version", "location": "South district"},
    )
    assert updated.status_code == 200
    assert updated.json()["description"] == "First saved version"
    assert updated.json()["location"] == "South district"

    listed = client.get("/api/v1/projects", headers=headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["projects"]] == [project["id"]]

    second_token, _ = _guest(client)
    other_headers = {"Authorization": f"Bearer {second_token}"}
    assert client.get(
        f"/api/v1/projects/{project['id']}", headers=other_headers
    ).status_code == 404
    assert client.get("/api/v1/projects", headers=other_headers).json()[
        "projects"
    ] == []

    reopened = FileProjectRepository(tmp_path / "private-data")
    assert reopened.get_project(owner_id, project["id"])["project"]["name"] == (
        "Meadow plan"
    )
    assert reopened.get_project(owner_id, project["id"])["project"][
        "description"
    ] == "First saved version"


def test_project_routes_require_a_valid_guest_token(client):
    project_list = client.get("/api/v1/projects")
    assert project_list.status_code == 401
    invalid_token = client.get(
        "/api/v1/projects",
        headers={"Authorization": "Bearer not-a-valid-token"},
    )
    assert invalid_token.status_code == 401


def test_logout_revokes_the_guest_access_token(client):
    access_token, _ = _guest(client)
    headers = {"Authorization": f"Bearer {access_token}"}

    logged_out = client.post("/api/v1/auth/logout", headers=headers)

    assert logged_out.status_code == 204
    assert client.get("/api/v1/projects", headers=headers).status_code == 401


def test_glb_assets_are_private_to_the_owning_guest(client):
    access_token, owner_id = _guest(client)
    headers = {"Authorization": f"Bearer {access_token}"}
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Survey project"},
    ).json()
    project_id = UUID(project["id"])
    revision = repository.start_revision(
        owner_id,
        project_id,
        name="Initial layout",
        input_method="manual",
        boundary={"area": 100.0, "original_coordinates": []},
        analysis={},
        preferences={},
    )
    revision_id = UUID(revision["id"])
    repository.complete_revision(
        owner_id,
        project_id,
        revision_id,
        result={
            "name": "Initial layout",
            "area": 100.0,
            "layout": {
                "plots": [{"id": "plot-1"}],
                "road": {"area": 10.0},
                "common_areas": [],
                "buildable_area": 90.0,
            },
        },
        model_bytes=b"real-glb-test-payload",
        model_file_name="layout.glb",
        survey_csv=None,
        analysis={},
        preferences={},
    )

    downloaded = client.get(
        f"/api/v1/projects/{project_id}/layouts/{revision_id}/model",
        headers=headers,
    )
    assert downloaded.status_code == 200
    assert downloaded.content == b"real-glb-test-payload"
    assert downloaded.headers["content-type"] == "model/gltf-binary"

    second_token, _ = _guest(client)
    denied = client.get(
        f"/api/v1/projects/{project_id}/layouts/{revision_id}/model",
        headers={"Authorization": f"Bearer {second_token}"},
    )
    assert denied.status_code == 404


def test_project_updates_during_generation_apply_all_fields_without_losing_status(
    client,
):
    access_token, owner_id = _guest(client)
    headers = {"Authorization": f"Bearer {access_token}"}
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Before generation"},
    ).json()
    revision = repository.start_revision(
        owner_id,
        project["id"],
        name="Before generation",
        input_method="manual",
        boundary={"area": 100.0},
        analysis={},
        preferences={},
    )

    updated = client.patch(
        f"/api/v1/projects/{project['id']}",
        headers=headers,
        json={"name": "Renamed during generation", "description": "Saved note"},
    )

    assert updated.status_code == 200
    assert updated.json()["name"] == "Renamed during generation"
    assert updated.json()["description"] == "Saved note"
    assert updated.json()["status"] == "generating"
    repository.fail_revision(
        owner_id, project["id"], revision["id"], RuntimeError("test cleanup")
    )


def test_failed_new_revision_preserves_last_completed_layout(client):
    access_token, owner_id = _guest(client)
    headers = {"Authorization": f"Bearer {access_token}"}
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Revision history"},
    ).json()
    first_boundary = {"area": 100.0, "source": "first"}
    first = repository.start_revision(
        owner_id,
        project["id"],
        name="First layout",
        input_method="manual",
        boundary=first_boundary,
        analysis={"revision": 1},
        preferences={"plot_width": 10},
    )
    repository.complete_revision(
        owner_id,
        project["id"],
        first["id"],
        result={
            "name": "First layout",
            "area": 100.0,
            "layout": {"plots": [], "common_areas": [], "buildable_area": 90.0},
        },
        model_bytes=b"first-model",
        model_file_name="first.glb",
        survey_csv=None,
        analysis={"revision": 1},
        preferences={"plot_width": 10},
    )
    second = repository.start_revision(
        owner_id,
        project["id"],
        name="Failed second layout",
        input_method="csv",
        boundary={"area": 200.0, "source": "second"},
        analysis={"revision": 2},
        preferences={"plot_width": 15},
    )
    repository.fail_revision(
        owner_id, project["id"], second["id"], RuntimeError("generation failed")
    )

    saved = client.get(
        f"/api/v1/projects/{project['id']}", headers=headers
    ).json()

    assert saved["boundary"] == first_boundary
    assert saved["latest_layout"]["id"] == first["id"]
    assert saved["latest_layout"]["status"] == "completed"
