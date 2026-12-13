import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import trimesh
from shapely.geometry import Polygon

GRAPHICS_DIR = Path(__file__).resolve().parents[1]
MAIN_SCRIPT = GRAPHICS_DIR / "src" / "main.py"
BOUNDARY = [[0, 0], [20, 0], [20, 10], [0, 10], [0, 0]]
sys.path.insert(0, str(GRAPHICS_DIR / "src"))

from main import generate_land_model
from land_model import create_3d_land, export_3d_land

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
    colors_before = mesh.visual.face_colors.copy()
    bounds_before = mesh.bounds.copy()

    export_3d_land(mesh, tmp_path / "land.glb")

    np.testing.assert_array_equal(mesh.vertices, vertices_before)
    np.testing.assert_array_equal(mesh.visual.face_colors, colors_before)
    np.testing.assert_array_equal(mesh.bounds, bounds_before)
