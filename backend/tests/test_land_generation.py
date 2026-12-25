import json
import math
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import trimesh
from fastapi.testclient import TestClient
from shapely.geometry import Point, Polygon, shape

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
AUTOMATIC_RECTANGLE = [
    [0.0, 0.0],
    [60 / 111319.49, 0.0],
    [60 / 111319.49, 40 / 110574],
    [0.0, 40 / 110574],
    [0.0, 0.0],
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
    assert result["classification"]["features"]["area"] == pytest.approx(
        result["area"]
    )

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


def assert_generated_layout_matches_glb(response, artifact_directories):
    assert response.status_code == 200
    result = response.json()
    layout = result["layout"]
    samples_dir, output_dir = artifact_directories
    source_path = samples_dir / f"{result['land_id']}.json"
    model_path = output_dir / f"{result['land_id']}_model.glb"
    source = json.loads(source_path.read_text(encoding="utf-8"))
    scene = trimesh.load(model_path, force="scene")

    land = Polygon(result["local_coordinates"])
    phase3 = "LAND_BASE" in scene.geometry
    land_name = "LAND_BASE" if phase3 else "LAND"
    land_mesh = scene.geometry[land_name]
    assert source["coordinate_system"] == "local_meters"
    assert source["units"] == "meters"
    assert source["boundary"] == result["local_coordinates"]
    assert source["land_boundary"] == result["local_coordinates"]
    assert source["plots"] == layout["plots"]
    assert source["road"] == layout["road"]
    assert source["setbacks"] == layout["setbacks"]
    assert source["common_areas"] == layout["common_areas"]
    recommendation = layout["ml_recommendation"]
    if recommendation is not None:
        assert recommendation["predicted_orientation"] == layout["selected_orientation"]
    assert land_mesh.bounds[0, :2].tolist() == pytest.approx(
        [land.bounds[0], land.bounds[1]]
    )
    assert land_mesh.bounds[1, :2].tolist() == pytest.approx(
        [land.bounds[2], land.bounds[3]]
    )
    expected_land_z = [-0.05, 0] if phase3 else [0, layout["extrusion_height"]]
    assert land_mesh.bounds[:, 2].tolist() == pytest.approx(expected_land_z)

    plot_geometries = []
    for plot in layout["plots"]:
        polygon = Polygon(plot["boundary"])
        mesh = scene.geometry[plot["plot_id"]]
        assert land.covers(polygon)
        if phase3:
            assert mesh.metadata["area"] == pytest.approx(polygon.area)
            footprint = polygon.buffer(1e-5)
            assert all(
                footprint.covers(Point(x, y))
                for x, y in mesh.vertices[:, :2]
            )
        else:
            assert mesh.area == pytest.approx(polygon.area)
        assert (polygon.bounds[2] - polygon.bounds[0]) == pytest.approx(
            plot["width"]
        )
        assert (polygon.bounds[3] - polygon.bounds[1]) == pytest.approx(
            plot["length"]
        )
        assert mesh.bounds[0, :2].tolist() == pytest.approx(
            [polygon.bounds[0], polygon.bounds[1]]
        )
        assert mesh.bounds[1, :2].tolist() == pytest.approx(
            [polygon.bounds[2], polygon.bounds[3]]
        )
        if layout["building_height"] is not None:
            building_name = f'{plot["plot_id"]}_BUILDING'
            building_mesh = scene.geometry.get(building_name)
            if building_mesh is not None:
                building_base = layout["extrusion_height"] + 0.003
                assert building_mesh.bounds[0, :2].tolist() == pytest.approx(
                    [polygon.bounds[0], polygon.bounds[1]]
                )
                assert building_mesh.bounds[1, :2].tolist() == pytest.approx(
                    [polygon.bounds[2], polygon.bounds[3]]
                )
                assert building_mesh.bounds[:, 2].tolist() == pytest.approx(
                    [building_base, building_base + layout["building_height"]]
                )
            else:
                assert "BUILDING_MASSES" in scene.geometry
        plot_geometries.append(polygon)

    road = shape(layout["road"]["geometry"])
    setbacks = shape(layout["setbacks"]["geometry"])
    common_areas = [
        shape(common_area["geometry"]) for common_area in layout["common_areas"]
    ]
    land_tolerance = land.buffer(1e-7)
    assert land_tolerance.covers(road)
    assert land_tolerance.covers(setbacks)
    assert all(land_tolerance.covers(common_area) for common_area in common_areas)
    for first_index, first in enumerate(plot_geometries):
        assert first.intersection(road).area == pytest.approx(0, abs=1e-8)
        assert first.intersection(setbacks).area == pytest.approx(0, abs=1e-8)
        for common_area in common_areas:
            assert first.intersection(common_area).area == pytest.approx(0, abs=1e-8)
        for second in plot_geometries[first_index + 1 :]:
            assert first.intersection(second).area == pytest.approx(0, abs=1e-8)

    road_names = [
        name
        for name in scene.geometry
        if (
            name.startswith("ROAD_NETWORK_")
            if phase3
            else name == "ROAD_001" or name.startswith("ROAD_001_")
        )
    ]
    assert road_names
    road_meshes = [scene.geometry[name] for name in road_names]
    road_bounds = [
        min(mesh.bounds[0, axis] for mesh in road_meshes) for axis in (0, 1)
    ] + [
        max(mesh.bounds[1, axis] for mesh in road_meshes) for axis in (0, 1)
    ]
    # GLB positions are float32, so allow one coordinate ULP at this extent.
    assert road_bounds == pytest.approx(list(road.bounds), abs=6.2e-5)

    common_names = [
        name
        for name in scene.geometry
        if name == "PARK_001" or name.startswith("PARK_001_")
    ]
    if common_areas:
        assert common_names
    assert any(
        name == "SETBACK_ZONES"
        or name == "SETBACK"
        or name.startswith("SETBACK_")
        for name in scene.geometry
    )
    for name in (land_name, *road_names, *common_names):
        assert scene.geometry[name].visual.material.name
    if layout["building_height"] is not None:
        building_mesh = scene.geometry.get("BUILDING_MASSES")
        if building_mesh is not None:
            assert building_mesh.bounds[:, 2].tolist() == pytest.approx(
                [
                    layout["extrusion_height"] + 0.003,
                    layout["extrusion_height"]
                    + 0.003
                    + layout["building_height"],
                ]
            )

    downloaded_model = client.get(
        urlsplit(result["model_download_url"]).path
    )
    assert downloaded_model.status_code == 200
    assert downloaded_model.content.startswith(b"glTF")
    return result


def record_graphics_script(monkeypatch):
    scripts = []
    run = graphics_integration.subprocess.run

    def run_and_record(command, *args, **kwargs):
        scripts.append(Path(command[1]))
        return run(command, *args, **kwargs)

    monkeypatch.setattr(graphics_integration.subprocess, "run", run_and_record)
    return scripts


def test_rectangle_generates_local_boundary_and_downloadable_glb(
    artifact_directories, monkeypatch
):
    scripts = record_graphics_script(monkeypatch)
    response = client.post(
        "/api/v1/lands",
        json={"coordinates": RECTANGLE, "land_id": "Rectangular-Lot"},
    )

    result = assert_generated_model(response, artifact_directories)
    assert result["land_id"] == "rectangular-lot"
    assert result["model_download_url"].endswith(
        "/api/v1/lands/rectangular-lot/model"
    )
    assert scripts == [graphics_integration.GRAPHICS_SCRIPT]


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
    artifact_directories, monkeypatch
):
    scripts = record_graphics_script(monkeypatch)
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
    assert land_data["boundary"] == result["local_coordinates"]
    assert land_data["road"]["width"] == result["layout"]["road"]["width"]
    assert land_data["setbacks"]["distance"] == result["layout"]["setbacks"]["distance"]
    assert land_data["common_areas"] == result["layout"]["common_areas"]
    assert land_data["plots"] == result["layout"]["plots"]
    assert land_data["validation"]["is_valid"] is True

    model_path = output_dir / "layout-lot_model.glb"
    assert model_path.is_file()
    assert model_path.stat().st_size > 0
    scene = trimesh.load(model_path, force="scene")
    component_names = set(scene.geometry)
    assert {"LAND", "ROAD_001"} <= component_names
    assert any(name.startswith("PARK_001") for name in component_names)
    assert any(name.startswith("SETBACK") for name in component_names)
    assert {
        plot["plot_id"] for plot in result["layout"]["plots"]
    } <= component_names
    individual_buildings = {
        f'{plot["plot_id"]}_BUILDING'
        for plot in result["layout"]["plots"]
    }
    assert (
        individual_buildings <= component_names
        or "BUILDING_MASSES" in component_names
    )
    assert scripts == [graphics_integration.GRAPHICS_SCRIPT]


def test_automatic_planning_route_uses_phase3_and_exports_reloadable_glb(
    artifact_directories, monkeypatch
):
    scripts = record_graphics_script(monkeypatch)
    response = client.post(
        "/api/v1/lands",
        json={
            "coordinates": AUTOMATIC_RECTANGLE,
            "land_id": "phase3-automatic",
            "planning_mode": "automatic",
            "min_plot_area": 25,
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["layout"]["plots"]
    assert scripts == [graphics_integration.PHASE3_GRAPHICS_SCRIPT]

    samples_dir, output_dir = artifact_directories
    source = json.loads(
        (samples_dir / "phase3-automatic.json").read_text(encoding="utf-8")
    )
    model_path = output_dir / "phase3-automatic_model.glb"
    assert source["plots"] == result["layout"]["plots"]
    assert model_path.is_file()
    assert model_path.stat().st_size > 0

    scene = trimesh.load(model_path, file_type="glb", force="scene")
    names = set(scene.geometry)
    assert "LAND_BASE" in names
    assert {plot["plot_id"] for plot in result["layout"]["plots"]} <= names
    assert any(name.startswith("ROAD_NETWORK_") for name in names)
    assert "PARK_001" in names

    downloaded = client.get(
        urlsplit(result["model_download_url"]).path
    )
    assert downloaded.status_code == 200
    assert downloaded.content.startswith(b"glTF")


def test_invalid_layout_is_rejected_without_falling_back_or_writing_files(
    artifact_directories,
):
    samples_dir, output_dir = artifact_directories
    boundary = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]
    boundary_result = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "local_coordinates": boundary,
    }
    invalid_layout = {
        "land_boundary": boundary,
        "plots": [
            {
                "plot_id": "PLOT_INVALID",
                "boundary": [[1, 1], [9, 9], [1, 9], [9, 1], [1, 1]],
                "width": 8,
                "length": 8,
                "area": 0,
                "perimeter": 32,
            }
        ],
    }

    with pytest.raises(ValueError, match="Generated layout JSON failed validation"):
        graphics_integration.generate_land_artifacts(
            boundary_result,
            "invalid-layout",
            "Invalid Layout",
            layout_payload=invalid_layout,
            samples_dir=samples_dir,
            output_dir=output_dir,
        )

    assert list(samples_dir.iterdir()) == []
    assert list(output_dir.iterdir()) == []


def test_phase3_adapter_exports_supplied_building_and_terrain(artifact_directories):
    samples_dir, output_dir = artifact_directories
    boundary = [[0, 0], [20, 0], [20, 20], [0, 20], [0, 0]]
    layout_payload = {
        "land_boundary": boundary,
        "plots": [
            {
                "plot_id": "PLOT_001",
                "width": 18,
                "length": 18,
                "area": 324,
                "perimeter": 72,
                "height": 0.5,
                "boundary": [[1, 1], [19, 1], [19, 19], [1, 19], [1, 1]],
            }
        ],
        "buildings": [
            {
                "building_id": "BUILDING_001",
                "plot_id": "PLOT_001",
                "boundary": [[3, 3], [9, 3], [9, 9], [3, 9], [3, 3]],
                "floor_count": 2,
                "floor_height": 3,
            }
        ],
        "terrain": {
            "elevation_points": [
                [0, 0, 0],
                [20, 0, 1],
                [20, 20, 2],
                [0, 20, 1],
                [10, 10, 1.25],
            ]
        },
    }

    land_id = graphics_integration.generate_land_artifacts(
        {
            "coordinate_system": "local_meters",
            "units": "meters",
            "local_coordinates": boundary,
        },
        "phase3-building-terrain",
        "Building and terrain",
        layout_payload=layout_payload,
        samples_dir=samples_dir,
        output_dir=output_dir,
    )

    source = json.loads(
        (samples_dir / f"{land_id}.json").read_text(encoding="utf-8")
    )
    model_path = output_dir / f"{land_id}_model.glb"
    scene = trimesh.load(model_path, file_type="glb", force="scene")
    assert source["buildings"] == layout_payload["buildings"]
    assert source["terrain"] == layout_payload["terrain"]
    assert "LAND_TERRAIN" in scene.geometry
    assert "BUILDING_001" in scene.geometry
    assert "BUILDING_001_ROOF" in scene.geometry
    assert any(
        name.startswith("BUILDING_001_FLOOR_") for name in scene.geometry
    )


def test_preview_recommendation_geometry_is_the_layout_exported_to_glb(
    artifact_directories,
):
    request = {
        "coordinates": RECTANGLE,
        "land_id": "recommendation-exact",
        "plot_width": 8,
        "plot_length": 11,
        "road_width": 4,
        "setback_distance": 1,
        "open_space_percentage": 12,
        "requested_plot_count": 4,
        "preferred_orientation": "auto",
        "building_height": 2.5,
    }

    preview = client.post("/api/v1/lands/recommendations", json=request)
    generated = client.post("/api/v1/lands", json=request)
    result = assert_generated_layout_matches_glb(generated, artifact_directories)

    assert preview.status_code == 200
    preview_layout = preview.json()["layout"]
    generated_layout = result["layout"]
    assert preview_layout["selected_orientation"] == generated_layout["selected_orientation"]
    assert preview_layout["plots"] == generated_layout["plots"]
    assert preview_layout["road"] == generated_layout["road"]
    assert preview_layout["setbacks"] == generated_layout["setbacks"]
    assert preview_layout["common_areas"] == generated_layout["common_areas"]
    assert preview_layout["ml_recommendation"]["predicted_orientation"] == (
        generated_layout["selected_orientation"]
    )


@pytest.mark.parametrize(
    ("coordinates", "land_id"),
    [
        (
            [
                [0.0, 0.0],
                [0.00054, 0.0],
                [0.00054, 0.00036],
                [0.0, 0.00036],
                [0.0, 0.0],
            ],
            "regular-e2e",
        ),
        (
            [
                [0.0, 0.0],
                [0.00054, 0.0],
                [0.00054, 0.00030],
                [0.00034, 0.00040],
                [0.0, 0.00036],
                [0.0, 0.0],
            ],
            "irregular-e2e",
        ),
    ],
)
def test_generated_regular_and_irregular_layouts_reach_glb_without_geometry_loss(
    artifact_directories,
    coordinates,
    land_id,
):
    response = client.post(
        "/api/v1/lands",
        json={
            "coordinates": coordinates,
            "land_id": land_id,
            "plot_width": 4,
            "plot_length": 6,
            "road_width": 4,
            "setback_distance": 1,
            "open_space_percentage": 15,
            "requested_plot_count": 3,
            "land_type": "residential",
            "government_rule_set": "structural",
            "planning_area": "unknown",
            "building_height": 2,
        },
    )

    result = assert_generated_layout_matches_glb(response, artifact_directories)
    assert result["layout"]["total_plots"] <= 3
    assert result["layout"]["road"]["width"] == 4
    assert result["layout"]["setbacks"]["distance"] == 1
    assert result["layout"]["common_areas"]
    assert result["layout"]["building_height"] == 2


def test_regenerated_layout_repeats_backend_and_glb_pipeline(artifact_directories):
    boundary = [
        [0.0, 0.0],
        [0.00054, 0.0],
        [0.00054, 0.00036],
        [0.0, 0.00036],
        [0.0, 0.0],
    ]
    initial = client.post(
        "/api/v1/lands",
        json={
            "coordinates": boundary,
            "land_id": "regeneration-initial",
            "plot_width": 5,
            "plot_length": 7,
            "road_width": 4,
            "setback_distance": 1,
            "open_space_percentage": 10,
            "requested_plot_count": 4,
        },
    )
    initial_result = assert_generated_layout_matches_glb(
        initial, artifact_directories
    )
    regenerated = client.post(
        "/api/v1/lands",
        json={
            "coordinates": boundary,
            "land_id": "regeneration-updated",
            "plot_width": 6,
            "plot_length": 8,
            "road_width": 5,
            "setback_distance": 2,
            "open_space_percentage": 20,
            "requested_plot_count": 2,
            "preferred_orientation": "rotated",
        },
    )
    regenerated_result = assert_generated_layout_matches_glb(
        regenerated, artifact_directories
    )

    assert initial_result["land_id"] == "regeneration-initial"
    assert regenerated_result["land_id"] == "regeneration-updated"
    assert regenerated_result["layout"]["selected_orientation"] == "rotated"
    assert all(
        (plot["width"], plot["length"]) == (8, 6)
        for plot in regenerated_result["layout"]["plots"]
    )
    assert regenerated_result["layout"]["road"]["width"] == 5
    assert regenerated_result["layout"]["setbacks"]["distance"] == 2
    assert regenerated_result["layout"]["requested_open_space_percentage"] == 20
    assert regenerated_result["layout"]["total_plots"] <= 2
