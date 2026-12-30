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
    assert "VINYASA backend" in response.json()["message"]


def test_health_is_healthy():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_readiness_checks_local_file_storage():
    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "storage": "available",
        "database": "not_required",
    }


def test_openapi_documents_boundary_routes_and_supported_metadata():
    response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert spec["info"]["title"] == "VINYASA Backend"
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


def test_land_classification_endpoint_returns_geometric_shape_features():
    response = client.post(
        "/api/v1/lands/classify",
        json={
            "coordinates": RECTANGLE,
            "small_area_max": 3000,
            "large_area_min": 5000,
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert "rectangular" in result["classifications"]
    assert "small_area" in result["classifications"]
    assert result["features"]["area"] == pytest.approx(2400, rel=1e-4)
    assert result["features"]["boundary_vertex_count"] == 4
    assert result["explanations"]["rectangular"]


def test_land_classification_endpoint_rejects_overlapping_area_thresholds():
    response = client.post(
        "/api/v1/lands/classify",
        json={
            "coordinates": RECTANGLE,
            "small_area_max": 3000,
            "large_area_min": 2000,
        },
    )

    assert response.status_code == 422


def test_recommendation_endpoint_returns_layout_and_both_alternatives():
    response = client.post(
        "/api/v1/lands/recommendations",
        json={
            "coordinates": RECTANGLE,
            "plot_width": 5,
            "plot_length": 5,
            "road_width": 4,
            "setback_distance": 1,
            "minimum_plot_count": 1,
            "planning_constraints": {
                "minimum_plot_area": 20,
                "require_connected_roads": True,
            },
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert {"normal", "rotated"} == set(result["alternatives"])
    assert result["layout"]["plots"]
    assert result["validation"]["is_valid"] is True
    assert result["recommendation"]["orientation"] in {"normal", "rotated"}


def test_recommendation_endpoint_honors_professional_road_network_preference():
    response = client.post(
        "/api/v1/lands/recommendations",
        json={
            "coordinates": RECTANGLE,
            "plot_width": 5,
            "plot_length": 5,
            "road_width": 4,
            "setback_distance": 1,
            "road_network_preference": "grid",
        },
    )

    assert response.status_code == 200, response.text
    road_network = response.json()["layout"]["road_network"]
    assert road_network["preference"] == "grid"
    assert road_network["configuration"] == "grid"


def test_recommendation_endpoint_rejects_impossible_minimum_plot_count():
    response = client.post(
        "/api/v1/lands/recommendations",
        json={
            "coordinates": RECTANGLE,
            "plot_width": 100,
            "plot_length": 100,
            "road_width": 4,
            "setback_distance": 1,
            "minimum_plot_count": 1,
        },
    )

    assert response.status_code == 422


def test_recommendation_endpoint_rejects_when_no_plot_fits_without_count_rule():
    response = client.post(
        "/api/v1/lands/recommendations",
        json={
            "coordinates": RECTANGLE,
            "plot_width": 100,
            "plot_length": 100,
            "road_width": 4,
            "setback_distance": 1,
        },
    )

    assert response.status_code == 422
    assert "No plots" in response.json()["detail"]


def test_plot_area_constraints_use_automatic_planning_when_dimensions_are_omitted(
    artifact_directories,
):
    response = client.post(
        "/api/v1/lands",
        json={
            "coordinates": RECTANGLE,
            "min_plot_area": 25,
            "planning_mode": "automatic",
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["layout"]["plots"]
    assert result["layout"]["automatic_planning"]["candidate_count"] > 0
    assert result["layout"]["automatic_planning"]["alternatives"]
    assert all(
        alternative["layout"]["plots"]
        for alternative in result["layout"]["automatic_planning"]["alternatives"]
    )
    samples_dir, output_dir = artifact_directories
    assert len(list(samples_dir.glob("*.json"))) == 1
    assert len(list(output_dir.glob("*_model.glb"))) == 1


def test_automatic_recommendations_work_without_manual_dimensions():
    response = client.post(
        "/api/v1/lands/recommendations",
        json={
            "coordinates": RECTANGLE,
            "name": "Automatic parcel",
            "planning_mode": "automatic",
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["layout"]["plots"]
    assert result["automatic_planning"]["selected_candidate_id"]
    assert result["candidate_alternatives"]
    assert result["recommendation"]["optimization_objective"] == (
        "balanced_development"
    )


def test_csv_upload_uses_automatic_planning_and_objective_without_dimensions(
    artifact_directories,
):
    response = client.post(
        "/api/v1/lands/upload",
        files={"file": ("boundary.csv", RECTANGLE_CSV)},
        data={
            "planning_mode": "automatic",
            "optimization_objective": "green_development",
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["layout"]["plots"]
    assert result["layout"]["optimization_objective"] == "green_development"
    assert (
        result["layout"]["automatic_planning"]["optimization_objective"]
        == "green_development"
    )
    samples_dir, output_dir = artifact_directories
    assert len(list(samples_dir.glob("*.json"))) == 1
    assert len(list(output_dir.glob("*_model.glb"))) == 1


def test_professional_mode_requires_manual_plot_dimensions():
    response = client.post(
        "/api/v1/lands",
        json={
            "coordinates": RECTANGLE,
            "planning_mode": "professional",
        },
    )

    assert response.status_code == 422
    assert "Professional planning requires" in response.json()["detail"]


def test_boundary_only_mode_preserves_single_land_generation(artifact_directories):
    response = client.post(
        "/api/v1/lands",
        json={
            "coordinates": RECTANGLE,
            "planning_mode": "boundary_only",
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["layout"] is None
    samples_dir, output_dir = artifact_directories
    assert len(list(samples_dir.glob("*.json"))) == 1
    assert len(list(output_dir.glob("*_model.glb"))) == 1


def test_boundary_only_mode_rejects_plot_dimensions():
    response = client.post(
        "/api/v1/lands",
        json={
            "coordinates": RECTANGLE,
            "planning_mode": "boundary_only",
            "plot_width": 8,
            "plot_length": 12,
        },
    )

    assert response.status_code == 422
    assert "cannot include plot dimensions" in response.json()["detail"]


def test_boundary_only_mode_rejects_layout_recommendations():
    response = client.post(
        "/api/v1/lands/recommendations",
        json={
            "coordinates": RECTANGLE,
            "planning_mode": "boundary_only",
            "plot_width": 8,
            "plot_length": 12,
        },
    )

    assert response.status_code == 422
    assert "does not produce layout recommendations" in response.json()["detail"]


def test_plot_area_constraint_range_is_validated():
    response = client.post(
        "/api/v1/lands",
        json={
            "coordinates": RECTANGLE,
            "plot_width": 5,
            "plot_length": 5,
            "min_plot_area": 30,
            "max_plot_area": 20,
        },
    )

    assert response.status_code == 422
    assert "min_plot_area must not exceed max_plot_area" in response.text


def test_csv_generation_accepts_the_same_planning_constraints_as_json(
    artifact_directories,
):
    response = client.post(
        "/api/v1/lands/upload",
        files={"file": ("boundary.csv", RECTANGLE_CSV)},
        data={
            "land_id": "csv-planned-lot",
            "plot_width": 5,
            "plot_length": 5,
            "min_plot_area": 20,
            "planning_constraints": json.dumps(
                {
                    "minimum_plot_count": 1,
                    "minimum_plot_area": 20,
                    "require_road_access": True,
                }
            ),
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["layout"]["plots"]
    assert result["layout"]["planning_constraint_validation"]["is_valid"] is True


def test_csv_generation_rejects_malformed_planning_constraints(
    artifact_directories,
):
    response = client.post(
        "/api/v1/lands/upload",
        files={"file": ("boundary.csv", RECTANGLE_CSV)},
        data={
            "land_id": "csv-invalid-constraints",
            "plot_width": 5,
            "plot_length": 5,
            "planning_constraints": "{invalid",
        },
    )

    assert response.status_code == 422
    assert "valid JSON object" in response.json()["detail"]
    samples_dir, output_dir = artifact_directories
    assert list(samples_dir.iterdir()) == []
    assert list(output_dir.iterdir()) == []


def test_layout_comparison_endpoint_does_not_recommend_invalid_geometry():
    boundary = [[0, 0], [20, 0], [20, 10], [0, 10], [0, 0]]
    road = {
        "width": 2,
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[0, 4], [20, 4], [20, 6], [0, 6], [0, 4]]],
        },
    }

    def plot(plot_id, y1, y2):
        return {
            "plot_id": plot_id,
            "width": 4,
            "length": 3,
            "area": 12,
            "boundary": [[1, y1], [5, y1], [5, y2], [1, y2]],
        }

    response = client.post(
        "/api/v1/lands/compare-layouts",
        json={
            "land_boundary": boundary,
            "layouts": [
                {"layout_id": "invalid", "road": road, "plots": [plot("P1", 4, 7)]},
                {"layout_id": "valid", "road": road, "plots": [plot("P1", 1, 4)]},
            ],
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["recommended_layout_id"] == "valid"
    assert result["alternatives"][0]["is_valid"] is False


def test_planning_validation_endpoint_returns_exact_constraint_violation():
    response = client.post(
        "/api/v1/planning/validate-layout",
        json={
            "land_boundary": [[0, 0], [20, 0], [20, 10], [0, 10], [0, 0]],
            "layout": {
                "layout_id": "CHECK",
                "road": {
                    "width": 2,
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [[0, 4], [20, 4], [20, 6], [0, 6], [0, 4]]
                        ],
                    },
                },
                "plots": [
                    {
                        "plot_id": "P1",
                        "width": 4,
                        "length": 3,
                        "area": 12,
                        "boundary": [[1, 1], [5, 1], [5, 4], [1, 4]],
                    }
                ],
            },
            "planning_constraints": {"minimum_plot_count": 2},
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["is_valid"] is False
    assert any("minimum_plot_count" in error for error in result["errors"])


def test_generated_layout_json_validation_endpoint_rejects_metadata():
    response = client.post(
        "/api/v1/layouts/validate-json",
        json={
            "coordinate_system": "EPSG:4326",
            "units": "meters",
            "boundary": [[0, 0], [20, 0], [20, 10], [0, 10]],
        },
    )

    assert response.status_code == 422
    assert "local_meters" in response.json()["detail"]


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
    assert (
        layout["ml_recommendation"]["model_status"]
        == "trained_on_synthetic_geometry_objective_labels"
    )
    assert layout["ml_recommendation"]["training_status"] == (
        "synthetic_geometry_training_only"
    )
    assert layout["ml_recommendation"]["rotated_probability"] is not None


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
