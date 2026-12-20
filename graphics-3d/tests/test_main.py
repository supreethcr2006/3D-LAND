import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import trimesh
import pytest
from shapely.geometry import Polygon

GRAPHICS_DIR = Path(__file__).resolve().parents[1]
MAIN_SCRIPT = GRAPHICS_DIR / "src" / "main.py"
BOUNDARY = [[0, 0], [20, 0], [20, 10], [0, 10], [0, 0]]
sys.path.insert(0, str(GRAPHICS_DIR / "src"))

from land_model import (
    PLOT_BOUNDARY_COLOR,
    create_layout_scene,
    create_surface_mesh,
    geometry_from_mapping,
)
from main import generate_land_model


def write_land_json(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "land_id": "LAND_TEST",
                "name": "Test Land",
                "coordinate_system": "local_meters",
                "units": "meters",
                "boundary": BOUNDARY,
            }
        ),
        encoding="utf-8",
    )


def assert_valid_glb(path: Path) -> None:
    mesh = trimesh.load(path, force="mesh")
    assert isinstance(mesh, trimesh.Trimesh)
    assert mesh.is_watertight
    assert mesh.volume == 100


def test_generate_land_model_accepts_explicit_paths(tmp_path: Path) -> None:
    input_path = tmp_path / "land.json"
    output_path = tmp_path / "land.glb"
    write_land_json(input_path)

    generated_path = generate_land_model(input_path, output_path)

    assert generated_path == output_path
    assert_valid_glb(output_path)
    mesh = trimesh.load(output_path, force="mesh")
    assert mesh.bounds.tolist() == [[0.0, 0.0, 0.0], [20.0, 10.0, 0.5]]


def test_command_line_accepts_explicit_paths(tmp_path: Path) -> None:
    input_path = tmp_path / "land.json"
    output_path = tmp_path / "land.glb"
    write_land_json(input_path)

    subprocess.run(
        [
            sys.executable,
            str(MAIN_SCRIPT),
            "--input-json",
            str(input_path),
            "--output-glb",
            str(output_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    assert_valid_glb(output_path)


def test_layout_scene_exports_plots_road_and_common_area(tmp_path: Path) -> None:
    input_path = tmp_path / "layout.json"
    output_path = tmp_path / "layout.glb"
    input_path.write_text(
        json.dumps(
            {
                "land_id": "LAYOUT_TEST",
                "name": "Layout Test",
                "coordinate_system": "local_meters",
                "units": "meters",
                "boundary": BOUNDARY,
                "extrusion_height": 0.5,
                "building_height": 3,
                "road": {
                    "width": 2,
                    "area": 8,
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[0, 4], [20, 4], [20, 6], [0, 6], [0, 4]]],
                    },
                },
                "common_areas": [
                    {
                        "common_area_id": "PARK_001",
                        "type": "park",
                        "area": 4,
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[0, 0], [4, 0], [4, 2], [0, 2], [0, 0]]],
                        },
                    }
                ],
                "setbacks": {
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [[10, 0], [12, 0], [12, 2], [10, 2], [10, 0]]
                        ],
                    }
                },
                "plots": [
                    {
                        "plot_id": "PLOT_001",
                        "width": 4,
                        "length": 4,
                        "area": 16,
                        "perimeter": 16,
                        "boundary": [[4, 0], [8, 0], [8, 4], [4, 4]],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    generated_path = generate_land_model(input_path, output_path)

    assert generated_path == output_path
    assert output_path.is_file()
    assert output_path.stat().st_size > 0

    scene = trimesh.load(output_path, force="scene")
    assert {
        "LAND",
        "PLOT_001",
        "PLOT_001_BOUNDARY",
        "PLOT_001_BUILDING",
        "ROAD_001",
        "PARK_001",
        "SETBACK",
    } <= set(scene.geometry)

    land_mesh = scene.geometry["LAND"]
    plot_mesh = scene.geometry["PLOT_001"]
    plot_boundary_mesh = scene.geometry["PLOT_001_BOUNDARY"]
    road_mesh = scene.geometry["ROAD_001"]
    park_mesh = scene.geometry["PARK_001"]
    setback_mesh = scene.geometry["SETBACK"]

    assert land_mesh.bounds[1, 2] == 0.5
    for surface in (plot_mesh, road_mesh, park_mesh, setback_mesh):
        assert surface.bounds[0, 2] == surface.bounds[1, 2]
        assert surface.bounds[0, 2] > land_mesh.bounds[1, 2]
    assert plot_mesh.bounds[0, :2].tolist() == [4.0, 0.0]
    assert plot_mesh.bounds[1, :2].tolist() == [8.0, 4.0]
    assert plot_mesh.area == 16
    assert plot_boundary_mesh.area > 0
    assert plot_boundary_mesh.bounds[0, 2] > plot_mesh.bounds[0, 2]
    assert plot_boundary_mesh.visual.material.baseColorFactor.tolist() == PLOT_BOUNDARY_COLOR
    assert road_mesh.bounds[1, 1] - road_mesh.bounds[0, 1] == 2.0
    assert len({
        tuple(mesh.visual.material.baseColorFactor)
        for mesh in (land_mesh, plot_mesh, road_mesh, park_mesh, setback_mesh)
    }) == 5
    assert all(mesh.visual.material.name for mesh in (
        land_mesh,
        plot_mesh,
        road_mesh,
        park_mesh,
        setback_mesh,
    ))


def test_surface_triangulation_preserves_polygon_holes() -> None:
    donut_mapping = {
        "type": "Polygon",
        "coordinates": [
            [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
            [[2, 2], [2, 8], [8, 8], [8, 2], [2, 2]],
        ],
    }

    donut = geometry_from_mapping(donut_mapping)
    surface = create_surface_mesh(donut, 1.0, [190, 188, 177, 255], "DONUT")

    assert donut.area == 64
    assert surface.area == 64
    assert surface.bounds[:, 2].tolist() == [1.0, 1.0]


def test_surface_triangulation_discards_degenerate_faces(monkeypatch) -> None:
    def triangulate_with_degenerate_face(polygon, engine):
        vertices = np.array([[0, 0], [1, 0], [2, 0], [0, 1]], dtype=float)
        faces = np.array([[0, 1, 2], [0, 1, 3]], dtype=int)
        return vertices, faces

    monkeypatch.setattr(
        "trimesh.creation.triangulate_polygon",
        triangulate_with_degenerate_face,
    )
    surface = create_surface_mesh(
        Polygon([(0, 0), (2, 0), (0, 1)]),
        1.0,
        [190, 188, 177, 255],
        "DEGENERATE_TEST",
    )

    assert len(surface.faces) == 1
    assert np.all(surface.area_faces > 1e-12)


def test_layout_scene_rejects_components_outside_land() -> None:
    land = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])
    outside_plot = {
        "plot_id": "PLOT_OUTSIDE",
        "boundary": [[8, 8], [12, 8], [12, 12], [8, 12]],
    }

    with pytest.raises(ValueError, match="outside the land boundary"):
        create_layout_scene(land, [outside_plot], None, [])


def test_layout_scene_clips_tolerated_component_overhang() -> None:
    land = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])
    road = {
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[-5e-8, 4], [10, 4], [10, 6], [-5e-8, 6], [-5e-8, 4]]],
        }
    }

    scene = create_layout_scene(land, [], road, [])

    assert scene.geometry["ROAD_001"].bounds[0, 0] == 0
