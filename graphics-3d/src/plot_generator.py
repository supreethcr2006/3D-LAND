import json
import math
import struct
from pathlib import Path

import trimesh
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union


def load_layout_data(file_path):
    """Load and validate multi-plot layout JSON."""
    with open(file_path, "r", encoding="utf-8-sig") as file:
        data = json.load(file)

    if data.get("coordinate_system") != "local_meters":
        raise ValueError("Expected local_meters coordinates")

    if data.get("units") != "meters":
        raise ValueError("Expected meters as units")

    if not isinstance(data.get("plots"), list):
        raise ValueError("Plots must be provided as a list")

    if not isinstance(data.get("roads", []), list):
        raise ValueError("Roads must be provided as a list")

    for plot in data["plots"]:
        boundary = plot.get("boundary", plot.get("coordinates", []))
        if len(boundary) < 3:
            raise ValueError("Each plot must have at least 3 coordinates")

        polygon = Polygon(boundary)
        if not polygon.is_valid:
            polygon = polygon.buffer(0)
        if polygon.is_empty or polygon.area <= 0:
            raise ValueError(
                f"Invalid plot geometry: {plot.get('plot_id', plot.get('id'))}"
            )

        # Keep the Shapely geometry available to downstream processing/tests.
        plot["polygon"] = polygon

    for road in data.get("roads", []):
        height = road.get("height", road.get("width_height", 0.08))
        if height <= 0:
            raise ValueError("Road height must be positive")

        road_polygon = road.get("polygon")
        if road_polygon is None:
            boundary = road.get("boundary", road.get("coordinates"))
            if boundary is None:
                raise ValueError("Road geometry is missing")
            road_polygon = Polygon(boundary)

        if not road_polygon.is_valid:
            road_polygon = road_polygon.buffer(0)
        if road_polygon.is_empty or road_polygon.area <= 0:
            raise ValueError(
                f"Invalid road geometry: {road.get('road_id', road.get('id'))}"
            )
        road["polygon"] = road_polygon

    return data


def create_colored_mesh(polygon, height, color):
    """Create an extruded plot mesh with distinct top, bottom and side colors."""
    mesh = trimesh.creation.extrude_polygon(polygon, height)

    face_colors = []
    for normal in mesh.face_normals:
        if normal[2] > 0.5:
            face_colors.append(color)
        elif normal[2] < -0.5:
            face_colors.append([70, 70, 70, 255])
        else:
            face_colors.append([125, 85, 55, 255])

    mesh.visual.face_colors = face_colors
    mesh.metadata["material_type"] = "plot_surface"
    mesh.metadata["top_color"] = color
    mesh.metadata["side_color"] = [125, 85, 55, 255]
    mesh.metadata["units"] = "meters"
    return mesh


def create_plot_boundary(polygon, height):
    """Create a raised boundary around the exterior of a plot."""
    boundary_width = 0.12
    boundary_height = height + 0.08
    boundary_parts = []
    coordinates = list(polygon.exterior.coords)

    for i in range(len(coordinates) - 1):
        x1, y1 = coordinates[i]
        x2, y2 = coordinates[i + 1]
        length = math.hypot(x2 - x1, y2 - y1)

        if length == 0:
            continue

        angle = math.atan2(y2 - y1, x2 - x1)
        segment = trimesh.creation.box(
            extents=[length, boundary_width, boundary_height]
        )
        segment.apply_transform(
            trimesh.transformations.rotation_matrix(angle, [0, 0, 1])
        )
        segment.apply_translation(
            [
                (x1 + x2) / 2,
                (y1 + y2) / 2,
                boundary_height / 2,
            ]
        )
        segment.visual.face_colors = [45, 45, 45, 255]
        boundary_parts.append(segment)

    if not boundary_parts:
        return None

    boundary = trimesh.util.concatenate(boundary_parts)
    boundary.metadata["material_type"] = "plot_boundary"
    boundary.metadata["units"] = "meters"
    return boundary


def create_road_network(roads):
    """Merge intersecting roads into connected, watertight road networks."""
    if not roads:
        return []

    roads_by_height = {}

    for road in roads:
        height = road.get("height", road.get("width_height", 0.08))
        road_polygon = road.get("polygon")

        if road_polygon is None:
            coordinates = road.get("boundary", road.get("coordinates"))
            if coordinates is None:
                raise ValueError("Road geometry is missing")
            road_polygon = Polygon(coordinates)

        if not road_polygon.is_valid:
            road_polygon = road_polygon.buffer(0)
        if road_polygon.is_empty:
            continue

        road_id = road.get("road_id", road.get("id", "ROAD"))
        roads_by_height.setdefault(height, []).append((road_id, road_polygon))

    road_networks = []

    for height, road_items in roads_by_height.items():
        merged = unary_union([item[1] for item in road_items])

        if isinstance(merged, Polygon):
            components = [merged]
        elif isinstance(merged, MultiPolygon):
            components = list(merged.geoms)
        else:
            continue

        road_ids = [item[0] for item in road_items]
        road_name_prefix = "ROAD_NETWORK_" + "_".join(road_ids)

        for index, component in enumerate(components, start=1):
            if component.is_empty or component.area <= 0:
                continue

            mesh = trimesh.creation.extrude_polygon(component, height)
            face_colors = []

            for normal in mesh.face_normals:
                if normal[2] > 0.5:
                    face_colors.append([65, 65, 65, 255])
                elif normal[2] < -0.5:
                    face_colors.append([40, 40, 40, 255])
                else:
                    face_colors.append([95, 95, 95, 255])

            mesh.visual.face_colors = face_colors
            mesh.metadata["material_type"] = "asphalt"
            mesh.metadata["road_ids"] = road_ids
            mesh.metadata["connected_component"] = index
            mesh.metadata["units"] = "meters"

            road_networks.append(
                {
                    "name": f"{road_name_prefix}_{index}",
                    "mesh": mesh,
                }
            )

    return road_networks


def generate_3d_layout(layout_data):
    """Generate plots, plot boundaries and connected road networks."""
    scene = trimesh.Scene()

    for plot in layout_data["plots"]:
        plot_id = plot.get("plot_id", plot.get("id"))
        polygon = plot.get("polygon")

        if polygon is None:
            coordinates = plot.get("boundary", plot.get("coordinates"))
            polygon = Polygon(coordinates)
            if not polygon.is_valid:
                polygon = polygon.buffer(0)

        if polygon.is_empty or polygon.area <= 0:
            raise ValueError(f"Invalid plot geometry: {plot_id}")

        height = plot.get("height", 0.5)
        color = plot.get("color", [65, 150, 75, 255])

        mesh = create_colored_mesh(polygon, height, color)
        scene.add_geometry(mesh, geom_name=plot_id)

        boundary = create_plot_boundary(polygon, height)
        if boundary is not None:
            scene.add_geometry(boundary, geom_name=f"{plot_id}_BOUNDARY")

    road_networks = create_road_network(layout_data.get("roads", []))
    for road_network in road_networks:
        scene.add_geometry(
            road_network["mesh"],
            geom_name=road_network["name"],
        )

    return scene


def add_glb_pbr_material(glb_file):
    """Add a neutral PBR material to boundary meshes only.

    Plot and road primitives are deliberately left without a glTF material
    assignment so Trimesh can reload their per-face colors as ColorVisuals.
    """
    glb_file = Path(glb_file)
    data = glb_file.read_bytes()

    magic, version, _ = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2:
        raise ValueError("Invalid GLB 2.0 file")

    json_length, json_type = struct.unpack_from("<I4s", data, 12)
    if json_type != b"JSON":
        raise ValueError("GLB JSON chunk not found")

    json_start = 20
    json_end = json_start + json_length
    gltf = json.loads(
        data[json_start:json_end]
        .decode("utf-8")
        .rstrip(" \t\r\n\0")
    )

    materials = gltf.setdefault("materials", [])
    material_index = len(materials)
    materials.append(
        {
            "name": "LANDGEN_PBR_Boundary",
            "pbrMetallicRoughness": {
                "baseColorFactor": [1.0, 1.0, 1.0, 1.0],
                "metallicFactor": 0.0,
                "roughnessFactor": 0.85,
            },
        }
    )

    # Trimesh exports geometry names into the glTF mesh "name" property.
    for gltf_mesh in gltf.get("meshes", []):
        mesh_name = gltf_mesh.get("name", "")
        if "_BOUNDARY" not in mesh_name:
            continue
        for primitive in gltf_mesh.get("primitives", []):
            primitive["material"] = material_index

    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)

    json_chunk = struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
    remaining_chunks = data[json_end:]
    total_length = 12 + len(json_chunk) + len(remaining_chunks)
    header = struct.pack("<4sII", b"glTF", 2, total_length)

    glb_file.write_bytes(header + json_chunk + remaining_chunks)


def export_layout(scene, output_file):
    """Export the complete 3D layout to GLB using Y-up coordinates."""
    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    export_scene = scene.copy()
    rotation = trimesh.transformations.rotation_matrix(
        math.radians(-90), [1, 0, 0]
    )
    export_scene.apply_transform(rotation)
    export_scene.export(output_file, file_type="glb")

    add_glb_pbr_material(output_file)
    print(f"\n3D layout exported successfully: {output_file}")


def generate_layout(input_file, output_file):
    """Load, generate and export a complete 3D layout."""
    print("\nLANDGEN 3D - MULTI-PLOT GENERATION")
    print("----------------------------------")

    layout_data = load_layout_data(input_file)
    print(f"Layout ID: {layout_data.get('layout_id', 'UNKNOWN')}")
    print(f"Total plots: {len(layout_data['plots'])}")
    print(f"Total roads: {len(layout_data.get('roads', []))}")

    for plot in layout_data["plots"]:
        plot_id = plot.get("plot_id", plot.get("id"))
        polygon = plot["polygon"]
        print(f"Generated {plot_id} - Area: {polygon.area:.1f} m2")
        print(f"Generated boundary for {plot_id}")

    scene = generate_3d_layout(layout_data)
    print(f"Total 3D objects: {len(scene.geometry)}")
    export_layout(scene, output_file)
    return scene
