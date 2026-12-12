import json
import math
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import trimesh
from fastapi.testclient import TestClient

from app import graphics_integration
from app.main import app


client = TestClient(app)
RECTANGLE = [
    [-73.99, 40.75],
    [-73.98, 40.75],
    [-73.98, 40.76],
    [-73.99, 40.76],
    [-73.99, 40.75],
]
IRREGULAR = [
    [-73.99, 40.75],
    [-73.98, 40.75],
    [-73.979, 40.757],
    [-73.985, 40.765],
    [-73.992, 40.76],
    [-73.99, 40.75],
]
SELF_INTERSECTING = [
    [-73.99, 40.75],
    [-73.98, 40.76],
    [-73.99, 40.76],
    [-73.98, 40.75],
    [-73.99, 40.75],
]


@pytest.fixture
def artifact_directories(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    samples_dir = tmp_path / "samples"
    output_dir = tmp_path / "output"
    samples_dir.mkdir()
    output_dir.mkdir()
    monkeypatch.setattr(graphics_integration, "SAMPLES_DIR", samples_dir)
    monkeypatch.setattr(graphics_integration, "OUTPUT_DIR", output_dir)
    return samples_dir, output_dir


def assert_generated_model(response, artifact_directories):
    assert response.status_code == 200
    result = response.json()
    assert result["coordinate_system"] == "local_meters"
    assert result["units"] == "meters"
    assert result["area"] > 0
    assert result["perimeter"] > 0
    assert result["bounding_box"][0:2] == [0.0, 0.0]
    assert result["local_coordinates"] == result["boundary"]

    samples_dir, output_dir = artifact_directories
    land_id = result["land_id"]
    land_data = json.loads((samples_dir / f"{land_id}.json").read_text(encoding="utf-8"))
    assert land_data["coordinate_system"] == "local_meters"
    assert land_data["units"] == "meters"
    assert land_data["boundary"] == result["local_coordinates"]

    model_path = output_dir / f"{land_id}_model.glb"
    mesh = trimesh.load(model_path, force="mesh")
    assert isinstance(mesh, trimesh.Trimesh)
    assert mesh.is_watertight
    assert math.isclose(mesh.volume, result["area"] * 0.5, rel_tol=1e-6)

    download = client.get(urlsplit(result["model_download_url"]).path)
    assert download.status_code == 200
    assert download.headers["content-type"] == "model/gltf-binary"
    assert download.content.startswith(b"glTF")
    return result


def test_rectangle_generates_local_boundary_and_downloadable_glb(
    artifact_directories,
):
    response = client.post(
        "/api/v1/lands",
        json={"coordinates": RECTANGLE, "land_id": "Rectangular-Lot"},
    )

    result = assert_generated_model(response, artifact_directories)
    assert result["land_id"] == "rectangular-lot"
    assert result["model_download_url"].endswith(
        "/api/v1/lands/rectangular-lot/model"
    )


def test_irregular_boundary_generates_glb(artifact_directories):
    response = client.post(
        "/api/v1/lands",
        json={
            "coordinates": IRREGULAR,
            "land_id": "Irregular-Lot",
            "name": "Irregular Survey",
        },
    )

    result = assert_generated_model(response, artifact_directories)
    assert result["land_id"] == "irregular-lot"
    assert result["name"] == "Irregular Survey"


def test_csv_upload_generates_glb(artifact_directories):
    content = (
        "longitude,latitude\n"
        + "\n".join(f"{longitude},{latitude}" for longitude, latitude in RECTANGLE)
        + "\n"
    )
    response = client.post(
        "/api/v1/lands/upload",
        files={"file": ("boundary.csv", content)},
        data={"land_id": "Csv-Lot", "name": "Uploaded Survey"},
    )

    result = assert_generated_model(response, artifact_directories)
    assert result["land_id"] == "csv-lot"
    assert result["name"] == "Uploaded Survey"


def test_invalid_boundary_does_not_generate_artifacts(artifact_directories):
    response = client.post(
        "/api/v1/lands",
        json={"coordinates": SELF_INTERSECTING, "land_id": "invalid-lot"},
    )

    assert response.status_code == 422
    assert "Invalid boundary polygon" in response.json()["detail"]
    samples_dir, output_dir = artifact_directories
    assert list(samples_dir.iterdir()) == []
    assert list(output_dir.iterdir()) == []


def test_unsafe_land_id_is_rejected_without_writing_files(artifact_directories):
    response = client.post(
        "/api/v1/lands",
        json={"coordinates": RECTANGLE, "land_id": "..\\outside"},
    )

    assert response.status_code == 422
    samples_dir, output_dir = artifact_directories
    assert list(samples_dir.iterdir()) == []
    assert list(output_dir.iterdir()) == []


def test_duplicate_land_id_does_not_overwrite_existing_model(artifact_directories):
    first_response = client.post(
        "/api/v1/lands",
        json={"coordinates": RECTANGLE, "land_id": "duplicate-lot"},
    )
    assert first_response.status_code == 200
    _, output_dir = artifact_directories
    model_path = output_dir / "duplicate-lot_model.glb"
    original_model = model_path.read_bytes()

    second_response = client.post(
        "/api/v1/lands",
        json={"coordinates": IRREGULAR, "land_id": "DUPLICATE-LOT"},
    )

    assert second_response.status_code == 409
    assert model_path.read_bytes() == original_model


def test_layout_generation_returns_plots_road_setbacks_and_glb(
    artifact_directories,
):
    response = client.post(
        "/api/v1/lands",
        json={
            "coordinates": RECTANGLE,
            "land_id": "Layout-Lot",
            "name": "Layout Survey",
            "plot_width": 10,
            "plot_length": 12,
            "road_width": 4,
            "setback_distance": 1,
            "open_space_percentage": 10,
            "preferred_orientation": "normal",
            "extrusion_height": 0.5,
            "building_height": 3,
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["land_id"] == "layout-lot"
    assert result["layout"]["total_plots"] > 0
    assert len(result["layout"]["plots"]) == result["layout"]["total_plots"]
    assert result["layout"]["road"]["width"] == 4
    assert result["layout"]["setbacks"]["distance"] == 1
    assert result["layout"]["extrusion_height"] == 0.5
    assert result["layout"]["building_height"] == 3
    assert result["layout"]["recommendation"]["method"] == "rule_based"

    samples_dir, output_dir = artifact_directories
    land_data = json.loads(
        (samples_dir / "layout-lot.json").read_text(encoding="utf-8")
    )
    assert land_data["layout"] if "layout" in land_data else land_data["plots"]
    model_path = output_dir / "layout-lot_model.glb"
    assert model_path.is_file()
    assert model_path.stat().st_size > 0
