
import argparse
from pathlib import Path

from coordinate_utils import load_land_data
from land_model import (
    create_3d_land,
    create_layout_scene,
    export_3d_land,
    export_3d_scene,
)


# Project directories
BASE_DIR = Path(__file__).resolve().parent.parent
SAMPLES_DIR = BASE_DIR / "samples"
OUTPUT_DIR = BASE_DIR / "output"

THICKNESS = 0.5


def generate_land_model(input_filename, output_filename=None):
    input_file = Path(input_filename)
    if not input_file.is_absolute():
        input_file = SAMPLES_DIR / input_file

    land = load_land_data(input_file)

    print("\nLANDGEN 3D - BASIC GRAPHICS MODULE")
    print("----------------------------------")

    print(f"Land ID: {land['land_id']}")
    print(f"Land Name: {land['name']}")
    has_layout = bool(land["plots"] or land["road"])
    polygon = land["layout_polygon"] if has_layout else land["polygon"]
    print(f"Area: {polygon.area} square metres")
    print(f"Perimeter: {polygon.length} metres")
    print(f"Boundary: {polygon.bounds}")

    # Check expected area and perimeter if provided
    if "expected_area" in land:
        assert abs(land["area"] - land["expected_area"]) < 0.001

    if "expected_perimeter" in land:
        assert abs(land["perimeter"] - land["expected_perimeter"]) < 0.001

    # Generate 3D model
    if has_layout:
        scene = create_layout_scene(
            polygon,
            land["plots"],
            land["road"],
            land["common_areas"],
            land["extrusion_height"],
            land["building_height"],
            land["setbacks"],
            land.get("road_network"),
        )
        mesh = None
    else:
        scene = None
        mesh = create_3d_land(
            land["polygon"],
            thickness=land["extrusion_height"] or THICKNESS,
        )

    print("\n3D model generated successfully.")

    # Export using a separate filename
    output_file = (
        Path(output_filename)
        if output_filename is not None
        else OUTPUT_DIR / f"{land['land_id'].lower()}_model.glb"
    )
    if scene is not None:
        export_3d_scene(scene, output_file)
    else:
        export_3d_land(mesh, output_file)

    if mesh is not None:
        print("\n3D model details:")
        print(f"Vertices: {len(mesh.vertices)}")
        print(f"Faces: {len(mesh.faces)}")
        print(f"Volume: {mesh.volume} cubic metres")

    print("\nMODEL GENERATION COMPLETED!")
    return output_file


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate a 3D land model.")
    parser.add_argument(
        "--input-json",
        default="backend_land.json",
        help="Land boundary JSON path (defaults to the sample directory).",
    )
    parser.add_argument(
        "--output-glb",
        help="Output GLB path (defaults to the output directory).",
    )
    arguments = parser.parse_args(argv)
    return generate_land_model(arguments.input_json, arguments.output_glb)


if __name__ == "__main__":
    main()
