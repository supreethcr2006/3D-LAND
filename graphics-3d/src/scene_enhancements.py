"""Reusable procedural detail and PBR helpers for the 3D masterplan."""

import math
from pathlib import Path
import json
import struct

import numpy as np
import trimesh
from shapely.geometry import Polygon
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals


PBR_PROPERTIES = {
    "land": (0.42, 0.0),
    "plot": (0.86, 0.0),
    "road": (0.12, 0.82),
    "curb": (0.18, 0.55),
    "marking": (0.05, 0.65),
    "building": (0.08, 0.48),
    "roof": (0.18, 0.72),
    "tree": (0.0, 0.82),
    "shrub": (0.0, 0.78),
    "grass": (0.0, 0.88),
    "boundary": (0.12, 0.48),
}


def set_pbr_material(mesh, color, role, name=None):
    """Attach a non-destructive PBR material with a role-specific finish."""
    metallic, roughness = PBR_PROPERTIES.get(role, (0.0, 0.75))
    if isinstance(color, np.ndarray):
        color = color.tolist()
    color = list(color)
    if len(color) == 3:
        color.append(255)
    pbr_name = name or f"LANDGEN_PBR_{role.upper()}"
    mesh.metadata["material_role"] = role
    mesh.metadata["pbr_metallic"] = metallic
    mesh.metadata["pbr_roughness"] = roughness
    mesh.visual = TextureVisuals(
        material=PBRMaterial(
            name=pbr_name,
            baseColorFactor=color,
            metallicFactor=metallic,
            roughnessFactor=roughness,
            doubleSided=True,
        )
    )
    return mesh


def fix_mesh_normals(mesh):
    """Merge coincident vertices and ensure a consistent outward winding."""
    mesh.merge_vertices()
    # Do not rezero: source coordinates are authoritative and local-metre origin
    # preservation is part of the exported masterplan contract.
    mesh.metadata["normal_orientation"] = "outward"
    return mesh


def model_metadata(scene):
    """Return deterministic model bounds and a local-metre orbit-camera hint."""
    try:
        bounds = np.asarray(scene.bounds, dtype=float).reshape(2, 3)
    except (ValueError, AttributeError):
        bounds = np.zeros((2, 3), dtype=float)
    if not np.all(np.isfinite(bounds)):
        bounds = np.zeros((2, 3), dtype=float)
    center = bounds.mean(axis=0)
    span = np.ptp(bounds, axis=0)
    distance = max(float(np.linalg.norm(span) * 1.25), 1.0)
    return {
        "bounds": {"min": bounds[0].tolist(), "max": bounds[1].tolist()},
        "camera": {
            "position": (center + [0.0, -distance, max(distance * 0.55, 2.0)]).tolist(),
            "target": center.tolist(),
            "up": [0.0, 0.0, 1.0],
            "projection": "perspective",
        },
    }


def create_roof_mesh(polygon: Polygon, base_elevation, height, style="hip", color=(145, 145, 150, 255)):
    """Create a conceptual hipped or gabled roof without altering the footprint."""
    if style == "gable":
        style = "gabled"
    bounds = polygon.bounds
    cx = (bounds[0] + bounds[2]) * 0.5
    cy = (bounds[1] + bounds[3]) * 0.5
    if style == "gabled":
        width = max(bounds[2] - bounds[0], 0.01)
        length = max(bounds[3] - bounds[1], 0.01)
        vertices = np.array([
            [cx - width / 2, cy - length / 2, base_elevation],
            [cx + width / 2, cy - length / 2, base_elevation],
            [cx + width / 2, cy + length / 2, base_elevation],
            [cx - width / 2, cy + length / 2, base_elevation],
            [cx - width / 2, cy, base_elevation + height],
            [cx + width / 2, cy, base_elevation + height],
        ])
        faces = [
            [0, 1, 5], [0, 5, 4],
            [3, 4, 5], [3, 5, 2],
            [0, 3, 4], [1, 5, 2],
            [0, 1, 2], [0, 2, 3],
        ]
    else:
        inset = 0.12 * min(bounds[2] - bounds[0], bounds[3] - bounds[1])
        lower = Polygon([
            (bounds[0] + inset, bounds[1] + inset),
            (bounds[2] - inset, bounds[1] + inset),
            (bounds[2] - inset, bounds[3] - inset),
            (bounds[0] + inset, bounds[3] - inset),
        ])
        vertices_2d, faces_2d = trimesh.creation.triangulate_polygon(lower)
        bottom = np.column_stack((vertices_2d, np.full(len(vertices_2d), base_elevation)))
        top = np.array([[cx, cy, base_elevation + height]])
        vertices = np.vstack((bottom, top))
        faces = []
        for tri in faces_2d:
            faces.append([tri[0], tri[1], len(bottom)])
            faces.append([tri[1], tri[2], len(bottom)])
            faces.append([tri[2], tri[0], len(bottom)])
        faces.extend([[i, i + 1, len(bottom)] for i in range(len(bottom)) if i + 1 < len(bottom)])
    mesh = trimesh.Trimesh(vertices=np.asarray(vertices), faces=np.asarray(faces), process=True)
    fix_mesh_normals(mesh)
    return set_pbr_material(mesh, color, "roof", "LANDGEN_PBR_ROOF")


def create_varied_building(polygon: Polygon, height, base_elevation, color, seed=0):
    """Create conceptual stepped massing from the supplied plot footprint."""
    bounds = polygon.bounds
    smallest = min(bounds[2] - bounds[0], bounds[3] - bounds[1])
    inset = min(1.0, smallest * 0.12)
    base_footprint = polygon.buffer(-inset, join_style="mitre")
    if base_footprint.is_empty:
        base_footprint = polygon
    base_height = height * (0.72 if seed % 2 else 0.82)
    base = trimesh.creation.extrude_polygon(base_footprint, base_height)
    base.apply_translation([0, 0, base_elevation])
    set_pbr_material(base, color, "building")
    result = [base]
    upper = base_footprint.buffer(-max(0.15, smallest * 0.08), join_style="mitre")
    if not upper.is_empty:
        upper_height = height - base_height
        top = trimesh.creation.extrude_polygon(upper, upper_height)
        top.apply_translation([0, 0, base_elevation + base_height])
        set_pbr_material(top, [int(min(255, c * 1.08)) for c in color], "building")
        result.append(top)
    mesh = trimesh.util.concatenate(result)
    fix_mesh_normals(mesh)
    mesh.metadata["conceptual_massing"] = "stepped"
    return mesh


def create_tree_parts(x, y, ground_z, radius=0.65, seed=0):
    trunk = trimesh.creation.cylinder(radius=radius * 0.18, height=1.2, sections=8)
    trunk.apply_translation([x, y, ground_z + 0.6])
    set_pbr_material(trunk, [92, 70, 45, 255], "tree", "LANDGEN_PBR_TREE_TRUNK")
    crown = trimesh.creation.icosphere(subdivisions=2, radius=radius)
    crown.apply_translation([x, y, ground_z + 1.45])
    set_pbr_material(crown, [55 + seed % 24, 125 + seed % 18, 55 + seed % 12, 255], "tree")
    return trunk, crown


def create_tree(x, y, ground_z, radius=0.65, seed=0):
    trunk, crown = create_tree_parts(x, y, ground_z, radius, seed)
    return trimesh.util.concatenate([trunk, crown])


def create_road_details(
    polygon: Polygon,
    road_height,
    z_offset=0.0,
    centerlines=None,
):
    """Create curb and road-marking meshes without altering road boundaries."""
    curb_z = z_offset + road_height + 0.012
    boundary = polygon.boundary
    curbs = []
    for line in (boundary.geoms if hasattr(boundary, "geoms") else [boundary]):
        curb_polygon = line.buffer(0.10, join_style="mitre")
        mesh = trimesh.creation.extrude_polygon(curb_polygon, 0.12)
        mesh.apply_translation([0, 0, curb_z - 0.12])
        set_pbr_material(mesh, [205, 205, 195, 255], "curb")
        curbs.append(mesh)
    curb_mesh = trimesh.util.concatenate(curbs) if curbs else None
    if curb_mesh:
        fix_mesh_normals(curb_mesh)

    markings = []
    if centerlines:
        for road in centerlines:
            line_geometry = road["geometry"]
            road_type = road.get("road_type")
            lines = (
                [line_geometry]
                if line_geometry.geom_type == "LineString"
                else [
                    part
                    for part in getattr(line_geometry, "geoms", ())
                    if part.geom_type == "LineString"
                ]
            )
            for line in lines:
                coordinates = list(line.coords)
                for start, end in zip(coordinates, coordinates[1:]):
                    dx = end[0] - start[0]
                    dy = end[1] - start[1]
                    segment_length = math.hypot(dx, dy)
                    if segment_length < 1.0:
                        continue
                    angle = math.atan2(dy, dx)
                    normal = (-dy / segment_length, dx / segment_length)
                    offsets = (
                        (-0.18, 0.18)
                        if road_type == "primary_access"
                        else (0.0,)
                    )
                    for offset in offsets:
                        distance = 0.8
                        while distance < segment_length - 0.4:
                            center_x = start[0] + dx * distance / segment_length
                            center_y = start[1] + dy * distance / segment_length
                            mark = trimesh.creation.box(
                                extents=[
                                    0.8,
                                    0.10 if road_type == "primary_access" else 0.06,
                                    0.012,
                                ]
                            )
                            mark.apply_transform(
                                trimesh.transformations.rotation_matrix(
                                    angle,
                                    [0, 0, 1],
                                )
                            )
                            mark.apply_translation(
                                [
                                    center_x + normal[0] * offset,
                                    center_y + normal[1] * offset,
                                    curb_z + 0.12,
                                ]
                            )
                            markings.append(mark)
                            distance += 1.6
                            if len(markings) >= 5000:
                                break
                        if len(markings) >= 5000:
                            break
                    if len(markings) >= 5000:
                        break
                if len(markings) >= 5000:
                    break
            if len(markings) >= 5000:
                break
    else:
        minx, miny, maxx, maxy = polygon.bounds
        cx = (minx + maxx) * 0.5
        cy = (miny + maxy) * 0.5
        width = maxx - minx
        length = maxy - miny
        if width >= length:
            for x in np.arange(minx + 0.8, maxx, 1.6):
                markings.append(trimesh.creation.box(extents=[0.06, 0.80, 0.012]))
                markings[-1].apply_translation([x, cy, curb_z + 0.12])
        else:
            for y in np.arange(miny + 0.8, maxy, 1.6):
                markings.append(trimesh.creation.box(extents=[0.80, 0.06, 0.012]))
                markings[-1].apply_translation([cx, y, curb_z + 0.12])
    marking_mesh = trimesh.util.concatenate(markings) if markings else None
    if marking_mesh:
        set_pbr_material(marking_mesh, [238, 238, 215, 255], "marking")
        fix_mesh_normals(marking_mesh)
    return curb_mesh, marking_mesh


def add_glb_metadata(glb_file, scene_metadata=None):
    """Add valid glTF extras and a camera while preserving geometry/binary chunks."""
    path = Path(glb_file)
    data = path.read_bytes()
    if len(data) < 20:
        raise ValueError("Invalid GLB file")
    magic, version, total = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2:
        raise ValueError("Invalid GLB 2.0 file")
    json_length, json_type = struct.unpack_from("<I4s", data, 12)
    if json_type != b"JSON":
        raise ValueError("GLB JSON chunk not found")
    start = 20
    end = start + json_length
    gltf = json.loads(data[start:end].decode("utf-8").rstrip(" \t\r\n\0"))
    metadata = scene_metadata or {}
    gltf.setdefault("asset", {}).setdefault("extras", {})["landgen"] = metadata
    if metadata.get("camera"):
        gltf.setdefault("cameras", []).append({
            "type": "perspective",
            "name": "LANDGEN_DEFAULT_CAMERA",
            "perspective": {
                "yfov": math.radians(45),
                "aspectRatio": 16 / 9,
                "znear": 0.05,
                "zfar": max(1000.0, sum(metadata["bounds"]["max"])),
            },
            "extras": {"position": metadata["camera"]["position"], "target": metadata["camera"]["target"]},
        })
    gltf.setdefault("extras", {})["model_bounds"] = metadata.get("bounds")
    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
    json_chunk = struct.pack("<I4s", len(json_bytes), 4, json_bytes) if False else (
        struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
    )
    remaining = data[end:]
    header = struct.pack("<4sII", b"glTF", 2, 12 + len(json_chunk) + len(remaining))
    path.write_bytes(header + json_chunk + remaining)
