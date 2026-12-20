"""Render top, isometric and side inspection views from a LANDGEN GLB."""

import argparse
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from camera_utils import inspection_camera_views


def parse_arguments():
    separator = sys.argv.index("--") if "--" in sys.argv else len(sys.argv)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_glb", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--resolution", type=int, default=1280)
    return parser.parse_args(sys.argv[separator + 1 :])


def get_mesh_bounds():
    mesh_objects = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    if not mesh_objects:
        raise ValueError("The imported GLB contains no mesh objects")

    corners = [
        obj.matrix_world @ Vector(corner)
        for obj in mesh_objects
        for corner in obj.bound_box
    ]
    return (
        tuple(min(point[axis] for point in corners) for axis in range(3)),
        tuple(max(point[axis] for point in corners) for axis in range(3)),
    )


def create_inspection_camera(name, view):
    camera_data = bpy.data.cameras.new(f"LANDGEN_CAMERA_{name}")
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = view["ortho_scale"]
    camera_object = bpy.data.objects.new(
        f"LANDGEN_CAMERA_{name}", camera_data
    )
    bpy.context.scene.collection.objects.link(camera_object)
    camera_object.location = view["position"]
    camera_object.rotation_euler = (
        Vector(view["target"]) - camera_object.location
    ).to_track_quat("-Z", "Y").to_euler()
    return camera_object


def configure_lighting(target, distance, diagonal):
    light_data = bpy.data.lights.new("LANDGEN_INSPECTION_LIGHT", "AREA")
    light_data.energy = max(diagonal * diagonal * 40, 1000)
    light_data.shape = "DISK"
    light_data.size = max(diagonal, 1)
    light_object = bpy.data.objects.new(
        "LANDGEN_INSPECTION_LIGHT", light_data
    )
    bpy.context.scene.collection.objects.link(light_object)
    light_object.location = (
        target[0] + distance * 0.6,
        target[1] - distance * 0.8,
        target[2] + distance,
    )
    light_object.rotation_euler = (
        Vector(target) - light_object.location
    ).to_track_quat("-Z", "Y").to_euler()


def main():
    args = parse_arguments()
    input_glb = args.input_glb.resolve()
    if not input_glb.is_file():
        raise FileNotFoundError(f"GLB input does not exist: {input_glb}")
    if args.resolution <= 0:
        raise ValueError("--resolution must be positive")
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.gltf(filepath=str(input_glb))

    bounds = get_mesh_bounds()
    views = inspection_camera_views(bounds, aspect_ratio=4 / 3)
    scene = bpy.context.scene
    scene.render.resolution_x = args.resolution
    scene.render.resolution_y = int(args.resolution * 3 / 4)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False

    target = views["isometric"]["target"]
    diagonal = views["isometric"]["distance"] / 2
    configure_lighting(target, views["isometric"]["distance"], diagonal)

    cameras = {}
    for view_name, view in views.items():
        camera = create_inspection_camera(view_name, view)
        cameras[view_name] = camera
        scene.camera = camera
        scene.render.filepath = str(output_dir / f"landgen_{view_name}.png")
        bpy.ops.render.render(write_still=True)

    scene.camera = cameras["isometric"]
    bpy.ops.wm.save_as_mainfile(
        filepath=str(output_dir / "landgen_inspection.blend")
    )


if __name__ == "__main__":
    main()
