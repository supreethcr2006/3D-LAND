
from pathlib import Path

import pytest
import trimesh

from src.plot_generator import (
    load_layout_data,
    generate_3d_layout,
    export_layout,
    create_road_network,
)

BASE_DIR = Path(__file__).resolve().parent.parent

SAMPLE_FILE = BASE_DIR / "samples" / "multi_plot_layout.json"

IRREGULAR_SAMPLE_FILE = (
    BASE_DIR / "samples" / "irregular_multi_plot_layout.json"
)


def test_load_multiple_plots_and_roads():
    layout = load_layout_data(SAMPLE_FILE)

    assert len(layout["plots"]) == 4
    assert len(layout["roads"]) == 2


def test_plot_heights_and_areas():
    layout = load_layout_data(SAMPLE_FILE)

    expected_heights = [0.5, 0.7, 0.4, 0.6]

    for plot, expected_height in zip(
        layout["plots"], expected_heights
    ):
        assert plot["polygon"].area == 100
        assert plot["height"] == expected_height


def test_generate_nine_3d_objects():
    layout = load_layout_data(SAMPLE_FILE)
    scene = generate_3d_layout(layout)

    assert len(scene.geometry) == 9


def test_connected_road_network():
    layout = load_layout_data(SAMPLE_FILE)

    road_networks = create_road_network(
        layout["roads"]
    )

    assert len(road_networks) == 1

    assert (
        road_networks[0]["name"]
        == "ROAD_NETWORK_ROAD_001_ROAD_002_1"
    )

    assert road_networks[0]["mesh"].is_watertight


def test_export_glb(tmp_path):
    layout = load_layout_data(SAMPLE_FILE)
    scene = generate_3d_layout(layout)

    output_file = tmp_path / "test_layout.glb"

    export_layout(scene, output_file)

    assert output_file.exists()

    loaded_scene = trimesh.load(output_file)

    assert len(loaded_scene.geometry) == 9

    assert (
        "ROAD_NETWORK_ROAD_001_ROAD_002_1"
        in loaded_scene.geometry
    )


def test_irregular_plot_area_and_height():
    layout = load_layout_data(IRREGULAR_SAMPLE_FILE)

    plot = layout["plots"][0]

    assert plot["polygon"].area == 92
    assert plot["height"] == 0.5


def test_irregular_plot_3d_mesh():
    layout = load_layout_data(IRREGULAR_SAMPLE_FILE)

    scene = generate_3d_layout(layout)

    mesh = scene.geometry["PLOT_001"]

    assert len(mesh.vertices) == 10
    assert len(mesh.faces) == 16
    assert mesh.volume == pytest.approx(46.0)

def test_glb_preserves_plot_coordinates(tmp_path):
    layout = load_layout_data(SAMPLE_FILE)
    scene = generate_3d_layout(layout)

    output_file = tmp_path / "coordinate_test.glb"
    export_layout(scene, output_file)

    loaded_scene = trimesh.load(output_file)

    plot = loaded_scene.geometry["PLOT_001"]

    assert plot.bounds[0][0] == pytest.approx(0)
    assert plot.bounds[0][1] == pytest.approx(0)
    assert plot.bounds[1][0] == pytest.approx(10)
    assert plot.bounds[1][1] == pytest.approx(10)


def test_glb_preserves_multiple_face_colors(tmp_path):
    layout = load_layout_data(SAMPLE_FILE)
    scene = generate_3d_layout(layout)

    output_file = tmp_path / "material_test.glb"
    export_layout(scene, output_file)

    loaded_scene = trimesh.load(output_file)

    plot = loaded_scene.geometry["PLOT_001"]
    road = loaded_scene.geometry[
        "ROAD_NETWORK_ROAD_001_ROAD_002_1"
    ]

    assert len(set(map(tuple, plot.visual.face_colors.tolist()))) > 1
    assert len(set(map(tuple, road.visual.face_colors.tolist()))) > 1

def test_intersecting_roads_with_different_colors_merge():
    from shapely.geometry import box

    roads = [
        {
            "road_id": "ROAD_A",
            "width_height": 0.08,
            "color": [100, 100, 100, 255],
            "polygon": box(0, 4, 10, 6),
        },
        {
            "road_id": "ROAD_B",
            "width_height": 0.08,
            "color": [150, 150, 150, 255],
            "polygon": box(4, 0, 6, 10),
        },
    ]

    road_networks = create_road_network(roads)

    assert len(road_networks) == 1

    road_mesh = road_networks[0]["mesh"]

    assert road_mesh.is_watertight
    assert road_mesh.volume == pytest.approx(0.08 * 36)
    assert set(road_mesh.metadata["road_ids"]) == {
        "ROAD_A",
        "ROAD_B",
    }

def test_large_layout_generates_nineteen_objects():
    large_file = BASE_DIR / "samples" / "large_multi_plot_layout.json"
    layout = load_layout_data(large_file)

    assert len(layout["plots"]) == 9
    assert len(layout["roads"]) == 4

    scene = generate_3d_layout(layout)

    assert len(scene.geometry) == 19

    road_names = [
        name for name in scene.geometry
        if name.startswith("ROAD_NETWORK_")
    ]

    assert len(road_names) == 1


def test_large_layout_glb_export_preserves_objects(tmp_path):
    large_file = BASE_DIR / "samples" / "large_multi_plot_layout.json"

    layout = load_layout_data(large_file)
    scene = generate_3d_layout(layout)

    output_file = tmp_path / "large_layout.glb"
    export_layout(scene, output_file)

    loaded_scene = trimesh.load(output_file)

    assert output_file.exists()
    assert len(loaded_scene.geometry) == 19
    assert "PLOT_001" in loaded_scene.geometry

    road_names = [
        name for name in loaded_scene.geometry
        if name.startswith("ROAD_NETWORK_")
    ]

    assert len(road_names) == 1

def test_backend_json_loads_all_geometry():
    backend_file = BASE_DIR / "samples" / "backend_land.json"
    layout = load_layout_data(backend_file)

    assert len(layout["plots"]) == 4
    assert len(layout["roads"]) == 1
    assert layout["land_polygon"].area == pytest.approx(144)
    assert layout["roads"][0]["polygon"].area == pytest.approx(24)
    assert layout["setbacks"]["polygon"].area == pytest.approx(40)
    assert layout["buildable_polygon"].area == pytest.approx(80)


def test_backend_layout_glb_export_preserves_all_objects(tmp_path):
    backend_file = BASE_DIR / "samples" / "backend_land.json"
    layout = load_layout_data(backend_file)
    scene = generate_3d_layout(layout)

    assert len(scene.geometry) == 12

    output_file = tmp_path / "backend_land.glb"
    export_layout(scene, output_file)

    loaded_scene = trimesh.load(output_file, force="scene")

    assert output_file.exists()
    assert len(loaded_scene.geometry) == 12
    assert "LAND_BASE" in loaded_scene.geometry
    assert "SETBACK_ZONES" in loaded_scene.geometry
    assert "BUILDABLE_AREAS" in loaded_scene.geometry
    assert "ROAD_NETWORK_ROAD_BACKEND_1" in loaded_scene.geometry
