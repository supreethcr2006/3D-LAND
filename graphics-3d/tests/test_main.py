import json
import subprocess
import sys
from pathlib import Path

import trimesh

GRAPHICS_DIR = Path(__file__).resolve().parents[1]
MAIN_SCRIPT = GRAPHICS_DIR / "src" / "main.py"
BOUNDARY = [[0, 0], [20, 0], [20, 10], [0, 10], [0, 0]]
sys.path.insert(0, str(GRAPHICS_DIR / "src"))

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
