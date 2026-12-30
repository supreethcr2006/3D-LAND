import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import trimesh
import pytest
from shapely.geometry import LineString, Polygon, box, mapping
from shapely.ops import unary_union

GRAPHICS_DIR = Path(__file__).resolve().parents[1]
MAIN_SCRIPT = GRAPHICS_DIR / "src" / "main.py"
BOUNDARY = [[0, 0], [20, 0], [20, 10], [0, 10], [0, 0]]
sys.path.insert(0, str(GRAPHICS_DIR / "src"))

from coordinate_utils import load_land_data
from land_model import (
    PLOT_BOUNDARY_COLOR,
    create_layout_scene,
    create_surface_mesh,
    geometry_from_mapping,
)
from main import generate_land_model
from land_model import create_3d_land, export_3d_land, export_3d_scene
import main as main_module

IRREGULAR_BOUNDARY = [
    [0, 0],
    [20, 0],
    [18, 12],
    [10, 16],
    [0, 10],
    [0, 0],
]


def write_land_json(path: Path, boundary=BOUNDARY) -> None:
    path.write_text(
        json.dumps(
            {
                "land_id": "LAND_TEST",
                "name": "Test Land",
                "coordinate_system": "local_meters",
                "units": "meters",
                "boundary": boundary,
            }
        ),
        encoding="utf-8",
    )


def assert_valid_glb(path: Path) -> None:
    mesh = trimesh.load(path, force="mesh")
    assert isinstance(mesh, trimesh.Trimesh)
    assert mesh.is_watertight
    assert mesh.volume == pytest.approx(100)


def test_generate_land_model_accepts_explicit_paths(tmp_path: Path) -> None:
    input_path = tmp_path / "land.json"
    output_path = tmp_path / "land.glb"
    write_land_json(input_path)

    generated_path = generate_land_model(input_path, output_path)

    assert generated_path == output_path
    assert_valid_glb(output_path)
    mesh = trimesh.load(output_path, force="mesh")
    rotation = trimesh.transformations.rotation_matrix(
        math.radians(90), [1, 0, 0]
    )
    mesh.apply_transform(rotation)
    np.testing.assert_allclose(
        mesh.bounds,
        [[0.0, 0.0, 0.0], [20.0, 10.0, 0.5]],
        atol=1e-12,
    )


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


def test_cli_defaults_to_backend_sample_and_output_directory(
    tmp_path: Path, monkeypatch
) -> None:
    samples_dir = tmp_path / "samples"
    output_dir = tmp_path / "output"
    samples_dir.mkdir()
    output_dir.mkdir()
    write_land_json(samples_dir / "backend_land.json")
    monkeypatch.setattr(main_module, "SAMPLES_DIR", samples_dir)
    monkeypatch.setattr(main_module, "OUTPUT_DIR", output_dir)

    generated_path = main_module.main([])

    assert generated_path == output_dir / "land_test_model.glb"
    assert_valid_glb(generated_path)


def test_backend_sample_preserves_precise_and_layout_boundaries(
    tmp_path: Path, monkeypatch
) -> None:
    sample_path = GRAPHICS_DIR / "samples" / "backend_land.json"
    land = load_land_data(sample_path)
    assert land["polygon"].bounds[2] == pytest.approx(10.8528, abs=1e-4)
    assert land["layout_polygon"].bounds == (0.0, 0.0, 12.0, 12.0)
    assert land["layout_polygon"].area == pytest.approx(144.0)

    original_create_layout_scene = main_module.create_layout_scene
    captured = {}

    def capture_layout_polygon(polygon, *args, **kwargs):
        captured["polygon"] = polygon
        return original_create_layout_scene(polygon, *args, **kwargs)

    monkeypatch.setattr(
        main_module, "create_layout_scene", capture_layout_polygon
    )
    output_path = tmp_path / "backend_layout.glb"

    generated_path = generate_land_model(sample_path, output_path)

    assert generated_path == output_path
    assert captured["polygon"].bounds == (0.0, 0.0, 12.0, 12.0)
    scene = trimesh.load(output_path, force="scene")
    assert {"LAND", "PLOT_001", "ROAD_001"} <= set(scene.geometry)


def test_generate_land_model_rejects_invalid_boundary(tmp_path: Path) -> None:
    input_path = tmp_path / "invalid.json"
    input_path.write_text(
        json.dumps(
            {
                "land_id": "INVALID",
                "name": "Invalid Land",
                "coordinate_system": "local_meters",
                "units": "meters",
                "boundary": [[0, 0], [2, 2], [0, 2], [2, 0]],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Invalid land boundary"):
        generate_land_model(input_path, tmp_path / "invalid.glb")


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
                        "area": 16,
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]],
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
        "PLOT_001_BUILDING_ROOF",
        "ROAD_001",
        "PARK_001",
        "SETBACK",
        "PROCEDURAL_TREES",
        "PROCEDURAL_TREE_TRUNKS",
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
    building_mesh = scene.geometry["PLOT_001_BUILDING"]
    assert building_mesh.bounds[0, :2] == pytest.approx([4.48, 0.48])
    assert building_mesh.bounds[1, :2] == pytest.approx([7.52, 3.52])
    assert building_mesh.volume < plot_mesh.area * 3
    roof_mesh = scene.geometry["PLOT_001_BUILDING_ROOF"]
    assert roof_mesh.bounds[1, 2] > building_mesh.bounds[1, 2]
    assert roof_mesh.visual.material.name == "LANDGEN_PBR_ROOF"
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
    assert scene.geometry["PROCEDURAL_TREES"].visual.material.name == (
        "LANDGEN_PBR_TREE_CROWNS"
    )
    assert scene.geometry["PROCEDURAL_TREE_TRUNKS"].visual.material.name == (
        "LANDGEN_PBR_TREE_TRUNKS"
    )


def test_bulk_layouts_preserve_plots_and_batch_boundaries_and_buildings() -> None:
    plots = []
    for index in range(257):
        x = float(index % 20)
        y = float(index // 20)
        plots.append(
            {
                "plot_id": f"PLOT_{index:03d}",
                "boundary": [
                    [x, y],
                    [x + 0.8, y],
                    [x + 0.8, y + 0.8],
                    [x, y + 0.8],
                ],
            }
        )

    scene = create_layout_scene(
        Polygon([(0, 0), (20, 0), (20, 13), (0, 13)]),
        plots,
        None,
        [],
        building_height=3,
    )

    assert {plot["plot_id"] for plot in plots} <= set(scene.geometry)
    assert "PLOT_BOUNDARIES" in scene.geometry
    assert "BUILDING_MASSES" in scene.geometry
    assert scene.geometry["PLOT_BOUNDARIES"].area == pytest.approx(257 * 0.2175)
    inset_dimension = 0.8 - (2 * 0.8 * 0.12)
    assert scene.geometry["BUILDING_MASSES"].volume == pytest.approx(
        257 * inset_dimension**2 * 2.55
    )
    assert "BUILDING_ROOFS" in scene.geometry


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


@pytest.mark.parametrize(
    ("boundary", "expected_max"),
    [
        (BOUNDARY, [20.0, 10.0, 0.5]),
        (IRREGULAR_BOUNDARY, [20.0, 16.0, 0.5]),
    ],
    ids=["rectangular", "irregular"],
)
def test_single_land_glb_import_has_horizontal_footprint_and_vertical_thickness(
    tmp_path: Path, boundary, expected_max
) -> None:
    input_path = tmp_path / "land.json"
    output_path = tmp_path / "land.glb"
    write_land_json(input_path, boundary)

    generate_land_model(input_path, output_path)

    mesh = trimesh.load(output_path, force="mesh")
    blender_axis_rotation = trimesh.transformations.rotation_matrix(
        math.radians(90), [1, 0, 0]
    )
    mesh.apply_transform(blender_axis_rotation)

    assert mesh.bounds[0].tolist() == pytest.approx([0.0, 0.0, 0.0])
    assert mesh.bounds[1].tolist() == pytest.approx(expected_max)


def test_export_3d_land_does_not_mutate_source_mesh(tmp_path: Path) -> None:
    mesh = create_3d_land(Polygon(BOUNDARY))
    vertices_before = mesh.vertices.copy()
    material_before = mesh.visual.material.baseColorFactor.copy()
    bounds_before = mesh.bounds.copy()

    export_3d_land(mesh, tmp_path / "land.glb")

    np.testing.assert_array_equal(mesh.vertices, vertices_before)
    np.testing.assert_array_equal(
        mesh.visual.material.baseColorFactor,
        material_before,
    )
    np.testing.assert_array_equal(mesh.bounds, bounds_before)


def test_layout_scene_adds_context_meshes_camera_and_pbr_metadata() -> None:
    land = Polygon([(0, 0), (12, 0), (12, 12), (0, 12)])
    road = {
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[0, 5], [12, 5], [12, 7], [0, 7], [0, 5]]],
        }
    }
    common = [{
        "common_area_id": "PARK_001",
        "type": "park",
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[1, 7], [5, 7], [5, 11], [1, 11], [1, 7]]],
        },
    }]

    scene = create_layout_scene(land, [], road, common)

    assert {
        "ROAD_CURBS",
        "ROAD_MARKINGS",
        "PROCEDURAL_TREES",
        "PROCEDURAL_TREE_TRUNKS",
    } <= set(scene.geometry)
    assert scene.metadata["model_bounds"]["min"]
    assert scene.metadata["camera"]["target"]
    assert scene.geometry["ROAD_CURBS"].metadata["pbr_roughness"] == 0.55
    assert not np.array_equal(
        scene.geometry["PROCEDURAL_TREES"].visual.material.baseColorFactor,
        scene.geometry["PROCEDURAL_TREE_TRUNKS"].visual.material.baseColorFactor,
    )


def test_layout_scene_renders_the_supplied_connected_road_network(
    tmp_path: Path,
) -> None:
    land = Polygon([(0, 0), (20, 0), (20, 12), (0, 12)])
    road_geometry = unary_union([box(0, 5, 20, 7), box(9, 0, 11, 12)])
    road_network = {
        "configuration": "grid",
        "connected": True,
        "entrance": {
            "coordinates": [0, 6],
            "status": "proposed",
            "external_public_road_verified": False,
        },
        "segments": [
            {
                "road_type": "primary_access",
                "centerline": mapping(LineString([(0, 6), (20, 6)])),
            },
            {
                "road_type": "secondary",
                "centerline": mapping(LineString([(10, 0), (10, 12)])),
            },
        ],
    }

    scene = create_layout_scene(
        land,
        [],
        {"geometry": mapping(road_geometry)},
        [],
        road_network=road_network,
    )

    road_mesh = scene.geometry["ROAD_001"]
    np.testing.assert_allclose(
        road_mesh.bounds[:, :2],
        [[0, 0], [20, 12]],
        atol=1e-8,
    )
    assert {"ROAD_CURBS", "ROAD_MARKINGS"} <= set(scene.geometry)
    assert scene.metadata["road_network"]["configuration"] == "grid"
    assert scene.metadata["road_network"]["connected"] is True
    assert scene.metadata["road_network"]["road_types"] == [
        "primary_access",
        "secondary",
    ]
    output_path = tmp_path / "connected-road-network.glb"
    export_3d_scene(scene, output_path)
    exported_scene = trimesh.load(output_path, force="scene")
    assert {"ROAD_001", "ROAD_CURBS", "ROAD_MARKINGS"} <= set(
        exported_scene.geometry
    )


def test_conceptual_building_has_stepped_massing_and_roofs(tmp_path: Path) -> None:
    land = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])
    scene = create_layout_scene(
        land,
        [{"plot_id": "PLOT_001", "boundary": [[2, 2], [8, 2], [8, 8], [2, 8]]}],
        None,
        [],
        building_height=6,
    )
    building = scene.geometry["PLOT_001_BUILDING"]

    assert building.metadata["conceptual_massing"] == "stepped"
    assert building.metadata["normal_orientation"] == "outward"
    assert building.bounds[1, 2] == pytest.approx(5.603)
    assert scene.geometry["PLOT_001_BUILDING_ROOF"].bounds[1, 2] == pytest.approx(6.503)


def test_large_layout_adds_trees_to_park_geometry() -> None:
    plots = [
        {
            "plot_id": f"PLOT_{index:03d}",
            "boundary": [
                [float(index * 2), 0.0],
                [float(index * 2 + 1), 0.0],
                [float(index * 2 + 1), 1.0],
                [float(index * 2), 1.0],
            ],
        }
        for index in range(17)
    ]
    park = {
        "common_area_id": "PARK_001",
        "type": "park",
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[0, 10], [50, 10], [50, 50], [0, 50], [0, 10]]],
        },
    }

    scene = create_layout_scene(
        Polygon([(0, 0), (60, 0), (60, 60), (0, 60)]),
        plots,
        None,
        [park],
    )

    assert "PROCEDURAL_TREES" in scene.geometry
    assert len(scene.geometry["PROCEDURAL_TREES"].vertices) > 0
