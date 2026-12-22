"""Generate representative layout JSON samples through the real backend API."""

from __future__ import annotations

import json
import shutil
import sys
import uuid
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = REPOSITORY_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))
sys.path.insert(0, str(REPOSITORY_ROOT / "ml" / "src"))

from fastapi.testclient import TestClient

from app.main import app


SAMPLE_DIRECTORY = BACKEND_ROOT / "sample_data"
GRAPHICS_SAMPLE_DIRECTORY = REPOSITORY_ROOT / "graphics-3d" / "samples"


REGULAR_BOUNDARY = [
    [0.0, 0.0],
    [60 / 111319.49, 0.0],
    [60 / 111319.49, 40 / 110574.0],
    [0.0, 40 / 110574.0],
    [0.0, 0.0],
]
IRREGULAR_BOUNDARY = [
    [0.0, 0.0],
    [60 / 111319.49, 0.0],
    [60 / 111319.49, 26 / 110574.0],
    [38 / 111319.49, 36 / 110574.0],
    [0.0, 32 / 110574.0],
    [0.0, 0.0],
]


def generate() -> list[dict[str, str]]:
    SAMPLE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    client = TestClient(app)
    scenarios = [
        {
            "land_id": "supreeth-regular-layout",
            "name": "Supreeth Regular Layout",
            "coordinates": REGULAR_BOUNDARY,
            "plot_width": 10.0,
            "plot_length": 12.0,
            "road_width": 4.0,
            "setback_distance": 1.0,
            "open_space_percentage": 10.0,
            "preferred_orientation": "normal",
            "extrusion_height": 0.5,
            "building_height": 3.0,
        },
        {
            "land_id": "supreeth-irregular-layout",
            "name": "Supreeth Irregular Layout",
            "coordinates": IRREGULAR_BOUNDARY,
            "plot_width": 8.0,
            "plot_length": 11.0,
            "road_width": 4.0,
            "setback_distance": 1.0,
            "open_space_percentage": 8.0,
            "preferred_orientation": "rotated",
            "extrusion_height": 0.5,
            "building_height": 2.5,
        },
        {
            "land_id": "supreeth-common-area-layout",
            "name": "Supreeth Common Area Layout",
            "coordinates": REGULAR_BOUNDARY,
            "plot_width": 8.0,
            "plot_length": 10.0,
            "road_width": 5.0,
            "setback_distance": 1.5,
            "open_space_percentage": 20.0,
            "preferred_orientation": "auto",
            "extrusion_height": 0.6,
            "building_height": 4.0,
        },
    ]

    generated = []
    for scenario in scenarios:
        base_land_id = scenario["land_id"]
        land_id = base_land_id
        while (
            (GRAPHICS_SAMPLE_DIRECTORY / f"{land_id}.json").exists()
            or (
                REPOSITORY_ROOT
                / "graphics-3d"
                / "output"
                / f"{land_id}_model.glb"
            ).exists()
        ):
            land_id = f"{base_land_id}-{uuid.uuid4().hex[:8]}"
        scenario = {**scenario, "land_id": land_id}
        response = client.post("/api/v1/lands", json=scenario)
        if response.status_code != 200:
            raise RuntimeError(
                f"{scenario['land_id']} generation failed "
                f"{response.status_code}: {response.text}"
            )
        result = response.json()
        land_id = result["land_id"]
        graphics_json = GRAPHICS_SAMPLE_DIRECTORY / f"{land_id}.json"
        if not graphics_json.is_file():
            raise RuntimeError(
                f"Backend did not create graphics JSON: {graphics_json}"
            )
        document = json.loads(graphics_json.read_text(encoding="utf-8"))
        sample_json = SAMPLE_DIRECTORY / f"{land_id}.json"
        shutil.copyfile(graphics_json, sample_json)
        generated.append(
            {
                "land_id": land_id,
                "json": str(sample_json),
                "glb": str(
                    REPOSITORY_ROOT
                    / "graphics-3d"
                    / "output"
                    / f"{land_id}_model.glb"
                ),
                "total_plots": str(document.get("total_plots", 0)),
            }
        )
    return generated


if __name__ == "__main__":
    print(json.dumps(generate(), indent=2))
