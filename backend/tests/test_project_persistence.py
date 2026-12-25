from datetime import datetime, timedelta, timezone
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import AuthenticatedUser, get_optional_current_user, verify_access_token
from app.config import get_persistence_settings
from app.database import apply_authenticated_database_context, get_engine
from app.geometry import validate_boundary
from app.main import app
from app.models import Base, PlanningPreferences, Project, ProjectAsset
from app.project_persistence import _save_boundary, _save_preferences
from app.schemas import LandGenerationRequest
from app.storage import StorageOperationError, SupabaseStorage


@pytest.fixture
def authenticated_client(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'projects.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    Base.metadata.create_all(get_engine(database_url))
    user = AuthenticatedUser(
        id=uuid4(),
        email="owner@example.test",
        full_name="Project Owner",
        metadata={"role": "planner"},
        claims={},
    )
    app.dependency_overrides[get_optional_current_user] = lambda: user
    with TestClient(app) as client:
        yield client, user
    app.dependency_overrides.pop(get_optional_current_user, None)


def test_project_crud_is_scoped_to_authenticated_owner(authenticated_client):
    client, user = authenticated_client
    created = client.post(
        "/api/v1/projects",
        json={"name": "  Meadow plan  ", "location": "North district"},
    )

    assert created.status_code == 201
    project = created.json()
    assert project["name"] == "Meadow plan"
    assert project["status"] == "draft"

    listed = client.get("/api/v1/projects")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["projects"]] == [project["id"]]

    updated = client.patch(
        f"/api/v1/projects/{project['id']}",
        json={"description": "First saved version"},
    )
    assert updated.status_code == 200
    assert updated.json()["description"] == "First saved version"

    null_name = client.patch(
        f"/api/v1/projects/{project['id']}",
        json={"name": None},
    )
    assert null_name.status_code == 422

    another_user = AuthenticatedUser(
        id=uuid4(),
        email="another@example.test",
        full_name=None,
        metadata={},
        claims={},
    )
    app.dependency_overrides[get_optional_current_user] = lambda: another_user
    try:
        assert client.get(f"/api/v1/projects/{project['id']}").status_code == 404
        assert client.get("/api/v1/projects").json()["projects"] == []
    finally:
        app.dependency_overrides[get_optional_current_user] = lambda: user


def test_project_routes_require_authentication():
    with TestClient(app) as client:
        response = client.get("/api/v1/projects")

    assert response.status_code == 401


def test_project_boundary_restores_reversible_projection_metadata(
    authenticated_client,
):
    client, _ = authenticated_client
    created = client.post("/api/v1/projects", json={"name": "Boundary project"})
    assert created.status_code == 201
    project_id = UUID(created.json()["id"])
    original_coordinates = [
        [-0.001, 0.0],
        [0.001, 0.0],
        [0.001, 0.001],
        [-0.001, 0.001],
        [-0.001, 0.0],
    ]
    boundary = validate_boundary(original_coordinates)
    database_url = os.environ["DATABASE_URL"]
    with Session(get_engine(database_url)) as session:
        _save_boundary(
            session,
            project_id,
            original_coordinates,
            boundary["local_coordinates"],
            boundary["area"],
            boundary["perimeter"],
            boundary["projection_metadata"],
            "manual",
        )
        session.commit()

    restored = client.get(f"/api/v1/projects/{project_id}")

    assert restored.status_code == 200
    assert (
        restored.json()["boundary"]["projection_metadata"]
        == boundary["projection_metadata"]
    )


def test_planning_preferences_persist_mode_and_objective(authenticated_client):
    client, _ = authenticated_client
    created = client.post("/api/v1/projects", json={"name": "Planning project"})
    assert created.status_code == 201
    project_id = UUID(created.json()["id"])
    coordinates = [
        [0.0, 0.0],
        [0.001, 0.0],
        [0.001, 0.001],
        [0.0, 0.001],
    ]
    request = LandGenerationRequest(
        coordinates=coordinates,
        planning_mode="automatic",
        optimization_objective="green_development",
    )
    database_url = os.environ["DATABASE_URL"]
    with Session(get_engine(database_url)) as session:
        project = session.get(Project, project_id)
        assert project is not None
        _save_preferences(session, project, request)
        session.commit()
        preferences = session.scalar(
            select(PlanningPreferences).where(
                PlanningPreferences.project_id == project_id
            )
        )

    assert preferences is not None
    assert preferences.planning_mode == "automatic"
    assert preferences.planning_constraints["optimization_objective"] == (
        "green_development"
    )


def test_storage_bucket_uses_configured_name_and_expected_default(monkeypatch):
    monkeypatch.setenv("SUPABASE_STORAGE_BUCKET", "3D LAND")
    assert get_persistence_settings().supabase_storage_bucket == "3D LAND"

    monkeypatch.delenv("SUPABASE_STORAGE_BUCKET")
    assert get_persistence_settings().supabase_storage_bucket == "3D LAND"


def test_project_asset_rls_policy_does_not_hardcode_storage_bucket(monkeypatch):
    migration_path = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "versions"
        / "0001_persistent_projects.py"
    )
    spec = importlib.util.spec_from_file_location(
        "persistent_projects_migration_test", migration_path
    )
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    policies = {}
    monkeypatch.setattr(
        migration,
        "op",
        SimpleNamespace(execute=lambda _statement: None),
    )
    monkeypatch.setattr(
        migration,
        "_create_owner_policies",
        lambda table, condition: policies.__setitem__(table, condition),
    )

    migration._enable_owner_rls()

    asset_policy = policies["project_assets"]
    assert "project_assets.bucket =" not in asset_policy
    assert "project_assets.object_path ~" in asset_policy
    assert "project_assets.file_type = 'glb'" in asset_policy
    assert "project_assets.file_type = 'survey_csv'" in asset_policy


def test_authenticated_database_context_sets_owner_claims_and_backend_marker(
    monkeypatch,
):
    calls = []
    listeners = []
    monkeypatch.setattr(
        "app.database.event.listen",
        lambda session, event_name, listener: listeners.append(listener),
    )

    class SessionStub:
        bind = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))

        def execute(self, statement, params=None):
            calls.append((str(statement), params))

    user_id = uuid4()
    original_claims = {"sub": "ignored", "role": "anon", "aud": "authenticated"}
    apply_authenticated_database_context(SessionStub(), user_id, original_claims)

    assert calls[0][0] == "SET LOCAL ROLE authenticated"
    assert "set_config('app.vinyasa_backend', 'true', true)" in calls[1][0]
    assert calls[1][1]["user_id"] == str(user_id)
    assert json.loads(calls[1][1]["claims"]) == {
        "sub": str(user_id),
        "role": "authenticated",
        "aud": "authenticated",
    }
    assert original_claims["sub"] == "ignored"

    class ConnectionStub:
        def execute(self, statement, params=None):
            calls.append((str(statement), params))

    listeners[0](SessionStub(), object(), ConnectionStub())

    assert calls[2][0] == "SET LOCAL ROLE authenticated"
    assert "set_config('app.vinyasa_backend', 'true', true)" in calls[3][0]
    assert calls[3][1]["user_id"] == str(user_id)


def test_authenticated_database_context_skips_sqlite():
    calls = []

    class SessionStub:
        bind = SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))

        def execute(self, statement, params=None):
            calls.append((statement, params))

    apply_authenticated_database_context(SessionStub(), uuid4(), {})

    assert calls == []


def test_project_asset_listing_and_download_enforce_project_ownership(
    authenticated_client, monkeypatch
):
    client, user = authenticated_client
    created = client.post("/api/v1/projects", json={"name": "Survey project"})
    project_id = created.json()["id"]
    asset = ProjectAsset(
        project_id=UUID(project_id),
        file_type="survey_csv",
        file_name="survey.csv",
        bucket="3D LAND",
        object_path=f"{user.id}/{project_id}/uploads/survey.csv",
        file_size=8,
        content_type="text/csv",
        generation_status="completed",
    )
    with Session(get_engine(os.environ["DATABASE_URL"])) as session:
        session.add(asset)
        session.commit()
        asset_id = str(asset.id)

    downloads = []

    def fake_download(self, object_path):
        downloads.append(object_path)
        return b"csv-data", "text/csv"

    monkeypatch.setattr(SupabaseStorage, "download", fake_download)

    listed = client.get(f"/api/v1/projects/{project_id}/assets")
    assert listed.status_code == 200
    assert listed.json()["assets"][0]["id"] == asset_id
    assert "object_path" not in listed.json()["assets"][0]

    downloaded = client.get(
        f"/api/v1/projects/{project_id}/assets/{asset_id}/download"
    )
    assert downloaded.status_code == 200
    assert downloaded.content == b"csv-data"
    assert downloaded.headers["content-type"] == "text/csv; charset=utf-8"
    assert downloads == [asset.object_path]

    another_user = AuthenticatedUser(
        id=uuid4(),
        email="another@example.test",
        full_name=None,
        metadata={},
        claims={},
    )
    app.dependency_overrides[get_optional_current_user] = lambda: another_user
    try:
        assert client.get(f"/api/v1/projects/{project_id}/assets").status_code == 404
        assert (
            client.get(
                f"/api/v1/projects/{project_id}/assets/{asset_id}/download"
            ).status_code
            == 404
        )
        assert downloads == [asset.object_path]
    finally:
        app.dependency_overrides.pop(get_optional_current_user, None)


def test_supabase_access_token_checks_issuer_audience_and_expiry(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    secret = "test-only-signing-secret-with-32-bytes"
    monkeypatch.setenv("SUPABASE_JWT_SECRET", secret)
    user_id = uuid4()
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user_id),
        "aud": "authenticated",
        "iss": "https://example.supabase.co/auth/v1",
        "exp": now + timedelta(minutes=5),
        "iat": now,
        "email": "planner@example.test",
        "user_metadata": {"full_name": "Planner"},
    }

    token = jwt.encode(claims, secret, algorithm="HS256")
    user = verify_access_token(token)
    assert user.id == user_id
    assert user.email == "planner@example.test"
    assert user.full_name == "Planner"

    expired = jwt.encode(
        {**claims, "exp": now - timedelta(minutes=1)},
        secret,
        algorithm="HS256",
    )
    with pytest.raises(ValueError, match="invalid or expired"):
        verify_access_token(expired)


def test_storage_uses_private_service_credentials_and_encodes_object_paths(
    monkeypatch,
):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role")
    monkeypatch.setenv("SUPABASE_STORAGE_BUCKET", "3D LAND")
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "GET":
            return httpx.Response(
                200,
                content=b"model-bytes",
                headers={"content-type": "model/gltf-binary"},
            )
        return httpx.Response(200)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        storage = SupabaseStorage(client)
        storage.upload("user/project/layout 1.glb", b"model", "model/gltf-binary")
        content, content_type = storage.download("user/project/layout 1.glb")
        storage.delete(["user/project/layout 1.glb"])

    assert content == b"model-bytes"
    assert content_type == "model/gltf-binary"
    assert requests[0].url.raw_path == (
        b"/storage/v1/object/3D%20LAND/user/project/layout%201.glb"
    )
    assert requests[2].url.raw_path == b"/storage/v1/object/3D%20LAND"
    assert requests[0].headers["authorization"] == "Bearer test-service-role"
    assert requests[2].method == "DELETE"


def test_storage_reports_remote_failures(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role")
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(500))
    )
    with pytest.raises(StorageOperationError, match="HTTP 500"):
        SupabaseStorage(client).upload("layout.glb", b"model", "model/gltf-binary")
    client.close()
