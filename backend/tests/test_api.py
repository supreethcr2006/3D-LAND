import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import graphics_integration
from app.main import app


client = TestClient(app)
RECTANGLE = [
    [0.0, 0.0],
    [60 / 111319.49, 0.0],
    [60 / 111319.49, 40 / 110574],
    [0.0, 40 / 110574],
    [0.0, 0.0],
]
RECTANGLE_CSV = "longitude,latitude\n" + "".join(
    f"{longitude},{latitude}\n" for longitude, latitude in RECTANGLE
)


@pytest.fixture
def artifact_directories(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    samples_dir = tmp_path / "samples"
    output_dir = tmp_path / "output"
    samples_dir.mkdir()
    output_dir.mkdir()
    monkeypatch.setattr(graphics_integration, "SAMPLES_DIR", samples_dir)
    monkeypatch.setattr(graphics_integration, "OUTPUT_DIR", output_dir)
    return samples_dir, output_dir


def assert_metric_response(result):
    assert result["area"] == pytest.approx(2400.0, rel=1e-4)
    assert result["perimeter"] == pytest.approx(200.0, rel=1e-4)
    assert result["bounding_box"] == pytest.approx([0.0, 0.0, 60.0, 40.0], abs=0.01)
    assert result["coordinate_system"] == "local_meters"
    assert result["units"] == "meters"
    assert result["local_coordinates"] == result["boundary"]


def test_root_identifies_backend():
    response = client.get("/")
    assert response.status_code == 200
    assert "3D LAND backend" in response.json()["message"]


def test_health_is_healthy():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_openapi_documents_boundary_routes_and_supported_metadata():
    response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert spec["info"]["title"] == "3D LAND Backend"
    assert "/api/v1/boundaries/validate" in spec["paths"]
    assert "/api/v1/boundaries/upload" in spec["paths"]
    schema = spec["components"]["schemas"]["BoundaryRequest"]
    assert {"coordinates", "coordinate_system", "crs"} <= set(schema["properties"])


def test_cors_allows_configured_development_origin():
    response = client.options(
        "/api/v1/boundaries/validate",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["access-control-allow-credentials"] == "true"


def test_cors_does_not_allow_unconfigured_origin():
    response = client.options(
        "/api/v1/boundaries/validate",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_valid_boundary_returns_metrics():
    response = client.post("/api/v1/boundaries/validate", json={"coordinates": RECTANGLE})
    assert response.status_code == 200
    assert_metric_response(response.json())


def test_valid_boundary_accepts_supported_crs_metadata():
    response = client.post(
        "/api/v1/boundaries/validate",
        json={
            "coordinates": RECTANGLE,
            "coordinate_system": "geographic",
            "crs": "EPSG:4326",
        },
    )
    assert response.status_code == 200


@pytest.mark.parametrize(
    "metadata",
    [
        {"coordinate_system": "projected", "crs": "EPSG:4326"},
        {"coordinate_system": "geographic", "crs": "EPSG:3857"},
    ],
)
def test_boundary_rejects_unsupported_crs_metadata(metadata):
    response = client.post(
        "/api/v1/boundaries/validate",
        json={"coordinates": RECTANGLE, **metadata},
    )
    assert response.status_code == 422


def test_unexpected_errors_do_not_expose_internal_details(monkeypatch):
    from app import main

    def fail_validation(_coordinates):
        raise RuntimeError("internal path: C:\\private\\backend")

    monkeypatch.setattr(main, "validate_boundary", fail_validation)
    isolated_client = TestClient(app, raise_server_exceptions=False)
    response = isolated_client.post(
        "/api/v1/boundaries/validate",
        json={"coordinates": RECTANGLE},
    )
    assert response.status_code == 500
    assert "internal path" not in response.text
    assert "C:\\private\\backend" not in response.text


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"coordinates": "not-a-polygon"},
        {"coordinates": [[0, 0], [1, 1]]},
        {"coordinates": [[0, 0], [1, 0, 0], [1, 1], [0, 0]]},
    ],
)
def test_malformed_boundary_requests_return_422(payload):
    response = client.post("/api/v1/boundaries/validate", json=payload)
    assert response.status_code == 422


def test_invalid_self_intersecting_polygon_returns_422():
    coordinates = [[0, 0], [2, 2], [0, 2], [2, 0], [0, 0]]
    response = client.post("/api/v1/boundaries/validate", json={"coordinates": coordinates})
    assert response.status_code == 422
    assert "Invalid boundary polygon" in response.json()["detail"]


def test_zero_area_polygon_returns_422():
    coordinates = [[0, 0], [1, 1], [2, 2], [0, 0]]
    response = client.post("/api/v1/boundaries/validate", json={"coordinates": coordinates})
    assert response.status_code == 422


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_coordinates_return_422(value):
    coordinates = [[0, 0], [value, 0], [1, 1], [0, 0]]
    payload = json.dumps({"coordinates": coordinates}, allow_nan=True)
    response = client.post("/api/v1/boundaries/validate", content=payload)
    assert response.status_code == 422


@pytest.mark.parametrize(
    "coordinates",
    [
        [[181, 0], [1, 0], [1, 1], [181, 0]],
        [[0, 91], [1, 0], [1, 1], [0, 91]],
    ],
)
def test_out_of_range_geographic_coordinates_return_422(coordinates):
    response = client.post("/api/v1/boundaries/validate", json={"coordinates": coordinates})
    assert response.status_code == 422
    assert "EPSG:4326" in response.json()["detail"][0]["msg"]


def test_upload_valid_csv_with_header_returns_boundary_metrics():
    response = client.post(
        "/api/v1/boundaries/upload",
        files={"file": ("boundary.csv", RECTANGLE_CSV)},
    )
    assert response.status_code == 200
    assert_metric_response(response.json())


def test_upload_valid_csv_without_header_returns_boundary_metrics():
    response = client.post(
        "/api/v1/boundaries/upload",
        files={"file": ("boundary.csv", RECTANGLE_CSV.removeprefix("longitude,latitude\n"))},
    )
    assert response.status_code == 200


def test_upload_rejects_empty_file():
    response = client.post("/api/v1/boundaries/upload", files={"file": ("boundary.csv", b"")})
    assert response.status_code == 400


def test_upload_rejects_whitespace_only_file():
    response = client.post(
        "/api/v1/boundaries/upload",
        files={"file": ("boundary.csv", " \t\r\n")},
    )
    assert response.status_code == 400


def test_upload_rejects_unsupported_file_type():
    response = client.post(
        "/api/v1/boundaries/upload",
        files={"file": ("boundary.geojson", '{"coordinates": []}')},
    )
    assert response.status_code == 415


@pytest.mark.parametrize(
    "content",
    [
        "longitude,latitude\n0,0\n1\n",
        "longitude,latitude\nzero,0\n1,1\n",
        "not,csv,coordinates\n",
    ],
)
def test_upload_rejects_malformed_csv(content):
    response = client.post(
        "/api/v1/boundaries/upload",
        files={"file": ("boundary.csv", content)},
    )
    assert response.status_code == 422


def test_upload_rejects_invalid_polygon_geometry():
    response = client.post(
        "/api/v1/boundaries/upload",
        files={"file": ("boundary.csv", "0,0\n2,2\n0,2\n2,0\n0,0\n")},
    )
    assert response.status_code == 422
    assert "Invalid boundary polygon" in response.json()["detail"]


def test_upload_rejects_files_over_configured_size_limit(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "MAX_UPLOAD_SIZE_BYTES", 8)
    response = client.post(
        "/api/v1/boundaries/upload",
        files={"file": ("boundary.csv", "0,0\n60,0\n60,40\n0,40\n0,0\n")},
    )
    assert response.status_code == 413


def test_planning_rule_sets_are_discoverable():
    response = client.get("/api/v1/planning/rule-sets")
    assert response.status_code == 200
    assert "structural" in response.json()["rule_sets"]


def test_layout_accepts_plot_count_land_type_and_rule_fields(
    artifact_directories,
):
    response = client.post(
        "/api/v1/lands",
        json={
            "coordinates": RECTANGLE,
            "land_id": "Planning-Test",
            "plot_width": 10,
            "plot_length": 12,
            "road_width": 4,
            "setback_distance": 1,
            "open_space_percentage": 10,
            "requested_plot_count": 2,
            "land_type": "residential",
            "government_rule_set": "karnataka_2025_outside_lpa",
            "planning_area": "bengaluru_bda_declared_lpa",
        },
    )
    assert response.status_code == 200
    layout = response.json()["layout"]
    assert layout["requested_plot_count"] == 2
    assert layout["total_plots"] <= 2
    assert layout["land_type"] == "residential"
    assert layout["government_rule_set"] == "karnataka_2025_outside_lpa"
    assert layout["planning_area"] == "bengaluru_bda_declared_lpa"
    assert layout["government_rule_validation"]["is_valid"] is True
    assert (
        layout["government_rule_validation"]["mandatory_rules_applied"]
        is False
    )
    assert layout["ml_recommendation"]["model_status"] == "utility_ranker"
    assert layout["ml_recommendation"]["training_status"] == (
        "not_trained_no_reviewed_labels"
    )
    assert layout["ml_recommendation"]["rotated_probability"] is None


def test_api_rejects_generation_when_no_candidate_passes_planning_rules(
    artifact_directories,
    monkeypatch,
):
    from app import subdivision

    def reject_every_candidate(_layout, _rule_set, _land_type, _planning_area):
        return {"is_valid": False, "errors": ["not applicable"]}

    monkeypatch.setattr(
        subdivision, "validate_layout_against_rules", reject_every_candidate
    )
    response = client.post(
        "/api/v1/lands",
        json={
            "coordinates": RECTANGLE,
            "land_id": "No-Valid-Candidate",
            "plot_width": 10,
            "plot_length": 12,
            "road_width": 4,
            "setback_distance": 1,
        },
    )

    assert response.status_code == 422
    assert "No independently validated layout candidate" in response.json()["detail"]
    samples_dir, output_dir = artifact_directories
    assert list(samples_dir.iterdir()) == []
    assert list(output_dir.iterdir()) == []


def test_generated_layout_can_be_retrieved_and_listed(
    artifact_directories,
):
    create = client.post(
        "/api/v1/lands",
        json={
            "coordinates": RECTANGLE,
            "land_id": "Retrieve-Test",
            "plot_width": 10,
            "plot_length": 12,
        },
    )
    assert create.status_code == 200

    listed = client.get("/api/v1/lands")
    assert listed.status_code == 200
    ids = {land["land_id"] for land in listed.json()["lands"]}
    assert "retrieve-test" in ids

    fetched = client.get("/api/v1/lands/retrieve-test")
    assert fetched.status_code == 200
    assert fetched.json()["land_id"] == "retrieve-test"


def test_generated_id_matches_persisted_layout_and_model(artifact_directories):
    samples_dir, output_dir = artifact_directories
    response = client.post(
        "/api/v1/lands",
        json={
            "coordinates": RECTANGLE,
            "plot_width": 10,
            "plot_length": 12,
            "road_width": 4,
            "setback_distance": 1,
        },
    )

    assert response.status_code == 200
    result = response.json()
    land_id = result["land_id"]
    assert result["layout"]["land_id"] == land_id

    sample = json.loads((samples_dir / f"{land_id}.json").read_text())
    assert sample["land_id"] == land_id

    fetched = client.get(f"/api/v1/lands/{land_id}")
    assert fetched.status_code == 200
    assert fetched.json()["land_id"] == land_id

    model = client.get(f"/api/v1/lands/{land_id}/model")
    assert model.status_code == 200
    assert model.content[:4] == b"glTF"
    assert (output_dir / f"{land_id}_model.glb").is_file()
