
from pathlib import Path
import pytest
import trimesh

from src.plot_generator import (
    load_layout_data,
    generate_3d_layout,
    export_layout,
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


def test_generate_ten_3d_objects():
    layout = load_layout_data(SAMPLE_FILE)
    scene = generate_3d_layout(layout)

    assert len(scene.geometry) == 10

def test_export_glb(tmp_path):
    layout = load_layout_data(SAMPLE_FILE)
    scene = generate_3d_layout(layout)

    output_file = tmp_path / "test_layout.glb"
    export_layout(scene, output_file)

    assert output_file.exists()

    loaded_scene = trimesh.load(output_file)

    assert len(loaded_scene.geometry) == 10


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
