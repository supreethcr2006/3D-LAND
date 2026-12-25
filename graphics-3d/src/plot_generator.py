import json
import math
import os
import struct
import tempfile
from pathlib import Path

import numpy as np
import trimesh
if __package__:
    from .camera_utils import inspection_camera_views
else:
    from camera_utils import inspection_camera_views
from shapely.geometry import (
    LineString,
    MultiPoint,
    MultiPolygon,
    Point,
    Polygon,
)
from shapely.ops import split, triangulate, unary_union
from shapely.strtree import STRtree

SHARED_AREA_TYPES = {
    "parks": ("PARK", [70, 165, 80, 255]),
    "gardens": ("GARDEN", [120, 185, 75, 255]),
    "common_areas": ("COMMON_AREA", [90, 150, 210, 255]),
    "community_areas": ("COMMUNITY_AREA", [185, 115, 190, 255]),
    "shared_areas": ("SHARED_AREA", [205, 155, 75, 255]),
}

BUILDING_COLORS = [
    [180, 95, 70, 255],
    [75, 115, 185, 255],
    [195, 155, 65, 255],
    [145, 95, 165, 255],
    [70, 150, 145, 255],
]

PBR_MATERIAL_DEFAULTS = {
    "land": {"roughness": 0.95, "metallic": 0.0},
    "plot": {"roughness": 0.85, "metallic": 0.0},
    "road": {"roughness": 0.92, "metallic": 0.0},
    "building": {"roughness": 0.78, "metallic": 0.0},
    "roof": {"roughness": 0.72, "metallic": 0.0},
    "floor_slab": {"roughness": 0.88, "metallic": 0.0},
    "shared_area": {"roughness": 0.9, "metallic": 0.0},
    "terrain": {"roughness": 1.0, "metallic": 0.0},
}


def parse_render_materials(materials, base_directory=None):
    """Validate per-category rendering colours, PBR properties, and textures."""
    if materials is None:
        materials = {}
    if not isinstance(materials, dict):
        raise ValueError("render_materials must be an object")

    parsed = {}
    for category, settings in materials.items():
        if category not in PBR_MATERIAL_DEFAULTS:
            raise ValueError(
                f"Unsupported render material category: {category}"
            )
        if not isinstance(settings, dict):
            raise ValueError(
                f"render_materials.{category} must be an object"
            )

        material = dict(PBR_MATERIAL_DEFAULTS[category])
        color = settings.get("color")
        if color is not None:
            if (
                not isinstance(color, (list, tuple))
                or len(color) not in (3, 4)
                or any(
                    not isinstance(channel, (int, float))
                    or isinstance(channel, bool)
                    or not math.isfinite(channel)
                    or not 0 <= channel <= 255
                    for channel in color
                )
            ):
                raise ValueError(
                    f"render_materials.{category}.color must contain "
                    "3 or 4 channels from 0 to 255"
                )
            material["color"] = list(color) + (
                [255] if len(color) == 3 else []
            )

        for property_name in ("roughness", "metallic"):
            value = settings.get(property_name, material[property_name])
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(value)
                or not 0 <= value <= 1
            ):
                raise ValueError(
                    f"render_materials.{category}.{property_name} must be "
                    "finite and between 0 and 1"
                )
            material[property_name] = float(value)

        texture = settings.get("texture")
        if texture is not None:
            if not isinstance(texture, str) or not texture.strip():
                raise ValueError(
                    f"render_materials.{category}.texture must be a "
                    "non-empty path"
                )
            texture_path = Path(texture).expanduser()
            if not texture_path.is_absolute():
                texture_path = Path(base_directory or Path.cwd()) / texture_path
            try:
                texture_path = texture_path.resolve(strict=True)
            except OSError as error:
                raise ValueError(
                    f"Texture file for render_materials.{category} "
                    "does not exist: "
                    f"{texture_path}"
                ) from error
            if not texture_path.is_file():
                raise ValueError(
                    f"Texture file for render_materials.{category} is not a file: "
                    f"{texture_path}"
                )
            if texture_path.suffix.lower() not in {
                ".png",
                ".jpg",
                ".jpeg",
                ".webp",
            }:
                raise ValueError(
                    f"Unsupported texture format for "
                    f"render_materials.{category}: "
                    f"{texture_path.suffix}"
                )
            try:
                from PIL import Image
            except ImportError as error:
                raise RuntimeError(
                    "Image textures require Pillow; install "
                    "graphics-3d/requirements-textures.txt"
                ) from error
            try:
                with Image.open(texture_path) as image:
                    if image.format not in {"PNG", "JPEG", "WEBP"}:
                        raise ValueError(
                            f"Unsupported image data for render_materials."
                            f"{category}.texture"
                        )
                    image.verify()
                with Image.open(texture_path) as image:
                    image.load()
            except (OSError, ValueError) as error:
                raise ValueError(
                    f"Invalid texture image for render_materials.{category}: "
                    f"{texture_path}"
                ) from error
            material["texture"] = str(texture_path)

            uv_scale = settings.get("uv_scale", 1.0)
            if isinstance(uv_scale, (int, float)) and not isinstance(
                uv_scale, bool
            ):
                uv_scale = [uv_scale, uv_scale]
            if (
                not isinstance(uv_scale, (list, tuple))
                or len(uv_scale) != 2
                or any(
                    not isinstance(value, (int, float))
                    or isinstance(value, bool)
                    or not math.isfinite(value)
                    or value <= 0
                    for value in uv_scale
                )
            ):
                raise ValueError(
                    f"render_materials.{category}.uv_scale must be a positive "
                    "number or two positive numbers"
                )
            material["uv_scale"] = [float(value) for value in uv_scale]
        elif "uv_scale" in settings:
            raise ValueError(
                f"render_materials.{category}.uv_scale requires a texture"
            )

        unsupported = set(settings) - {
            "color",
            "roughness",
            "metallic",
            "texture",
            "uv_scale",
        }
        if unsupported:
            field_name = sorted(unsupported)[0]
            raise ValueError(
                f"Unsupported render material setting "
                f"render_materials.{category}.{field_name}"
            )
        parsed[category] = material

    return parsed


def parse_terrain(terrain_data, land_polygon):
    """Triangulate elevation samples and clip the terrain surface to the land."""
    if not isinstance(terrain_data, dict):
        raise ValueError("terrain must be an object")
    if land_polygon is None:
        raise ValueError("A land boundary is required when terrain is provided")

    elevation_points = terrain_data.get("elevation_points")
    if not isinstance(elevation_points, list) or len(elevation_points) < 3:
        raise ValueError("terrain.elevation_points must contain at least 3 points")

    points_by_xy = {}
    for point in elevation_points:
        if (
            not isinstance(point, (list, tuple))
            or len(point) != 3
            or any(
                not isinstance(value, (int, float)) or isinstance(value, bool)
                for value in point
            )
        ):
            raise ValueError(
                "Each terrain elevation point must contain finite x, y and z values"
            )
        try:
            x, y, z = map(float, point)
        except (OverflowError, ValueError) as error:
            raise ValueError(
                "Each terrain elevation point must contain finite x, y and z values"
            ) from error
        if not all(math.isfinite(value) for value in (x, y, z)):
            raise ValueError(
                "Each terrain elevation point must contain finite x, y and z values"
            )
        if (x, y) in points_by_xy:
            raise ValueError("Terrain elevation points must have unique x/y values")
        points_by_xy[(x, y)] = z

    sample_points = MultiPoint(list(points_by_xy))
    convex_hull = sample_points.convex_hull
    if convex_hull.geom_type != "Polygon" or convex_hull.area <= 0:
        raise ValueError("Terrain elevation points must span a two-dimensional area")
    if not convex_hull.buffer(1e-9).covers(land_polygon):
        raise ValueError(
            "Terrain elevation points must cover the land boundary"
        )

    terrain_vertices = []
    terrain_faces = []
    vertex_indices = {}
    elevation_triangles = []
    source_triangles = []

    def add_vertex(x, y, z):
        key = (round(float(x), 10), round(float(y), 10))
        if key not in vertex_indices:
            vertex_indices[key] = len(terrain_vertices)
            terrain_vertices.append((float(x), float(y), float(z)))
        elif not math.isclose(
            terrain_vertices[vertex_indices[key]][2],
            float(z),
            rel_tol=1e-9,
            abs_tol=1e-8,
        ):
            raise ValueError("Terrain samples produce inconsistent elevations")
        return vertex_indices[key]

    for source_triangle in triangulate(sample_points):
        source_coordinates = list(source_triangle.exterior.coords)[:3]
        source_xyz = [
            (x, y, points_by_xy[(x, y)]) for x, y in source_coordinates
        ]
        source_triangles.append(source_xyz)
        clipped = source_triangle.intersection(land_polygon)
        clipped_polygons = (
            [clipped]
            if isinstance(clipped, Polygon)
            else [
                part
                for part in getattr(clipped, "geoms", [])
                if isinstance(part, Polygon)
            ]
        )

        for clipped_polygon in clipped_polygons:
            for triangle in triangulate(clipped_polygon):
                if triangle.area <= 1e-12 or not clipped_polygon.covers(triangle):
                    continue

                xy = list(triangle.exterior.coords)[:3]
                x0, y0, z0 = source_xyz[0]
                x1, y1, z1 = source_xyz[1]
                x2, y2, z2 = source_xyz[2]
                denominator = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
                if abs(denominator) <= 1e-15:
                    continue

                xyz = []
                for x, y in xy:
                    weight0 = (
                        (y1 - y2) * (x - x2) + (x2 - x1) * (y - y2)
                    ) / denominator
                    weight1 = (
                        (y2 - y0) * (x - x2) + (x0 - x2) * (y - y2)
                    ) / denominator
                    weight2 = 1 - weight0 - weight1
                    z = weight0 * z0 + weight1 * z1 + weight2 * z2
                    xyz.append((x, y, z))

                if not triangle.exterior.is_ccw:
                    xyz[1], xyz[2] = xyz[2], xyz[1]
                face = [add_vertex(*point) for point in xyz]
                terrain_faces.append(face)
                elevation_triangles.append(xyz)

    if not terrain_faces:
        raise ValueError("Terrain samples do not produce a surface over the land")

    terrain_mesh = trimesh.Trimesh(
        vertices=terrain_vertices, faces=terrain_faces, process=False
    )
    projected_area = sum(
        abs(
            (triangle[1][0] - triangle[0][0])
            * (triangle[2][1] - triangle[0][1])
            - (triangle[1][1] - triangle[0][1])
            * (triangle[2][0] - triangle[0][0])
        )
        / 2
        for triangle in elevation_triangles
    )
    if not math.isclose(
        projected_area,
        land_polygon.area,
        rel_tol=1e-9,
        abs_tol=max(1e-10, land_polygon.area * 1e-10),
    ):
        raise ValueError(
            "Terrain triangulation does not fully cover the land boundary"
        )

    unique_edges, edge_counts = np.unique(
        terrain_mesh.edges_sorted, axis=0, return_counts=True
    )
    if (
        not terrain_mesh.is_winding_consistent
        or np.any(edge_counts > 2)
        or np.any(terrain_mesh.area_faces <= 0)
    ):
        raise ValueError("Terrain triangulation produced invalid or non-manifold geometry")
    bounds = land_polygon.bounds
    boundary_tolerance = max(
        1e-9,
        math.hypot(bounds[2] - bounds[0], bounds[3] - bounds[1]) * 1e-9,
    )
    land_boundary_line = land_polygon.boundary.buffer(boundary_tolerance)
    for edge, count in zip(unique_edges, edge_counts):
        if count == 1:
            edge_line = LineString(
                terrain_mesh.vertices[edge][:, :2].tolist()
            )
            if not land_boundary_line.covers(edge_line):
                raise ValueError(
                    "Terrain triangulation contains gaps inside the land boundary"
                )

    elevations = [point[2] for triangle in elevation_triangles for point in triangle]
    elevation_min = min(elevations)
    elevation_max = max(elevations)
    elevation_range = elevation_max - elevation_min
    face_colors = []
    for center in terrain_mesh.triangles_center:
        ratio = (
            (center[2] - elevation_min) / elevation_range
            if elevation_range > 0
            else 0
        )
        face_colors.append(
            [
                int(80 + 70 * ratio),
                int(145 - 25 * ratio),
                int(75 + 15 * ratio),
                255,
            ]
        )
    terrain_mesh.visual.face_colors = face_colors
    terrain_mesh.metadata["material_type"] = "terrain"
    terrain_mesh.metadata["units"] = "meters"
    terrain_mesh.metadata["elevation_min"] = elevation_min
    terrain_mesh.metadata["elevation_max"] = elevation_max

    source_triangle_index = STRtree(
        [Polygon([(x, y) for x, y, _ in triangle]) for triangle in source_triangles]
    )
    return {
        "mesh": terrain_mesh,
        "elevation_triangles": elevation_triangles,
        "source_triangles": source_triangles,
        "source_triangle_index": source_triangle_index,
        "elevation_cache": {},
        "elevation_min": elevation_min,
        "elevation_max": elevation_max,
    }


def terrain_elevation_at(terrain, x, y):
    """Interpolate terrain elevation using the spatially indexed Delaunay mesh."""
    cache_key = (round(float(x), 10), round(float(y), 10))
    cached_elevation = terrain["elevation_cache"].get(cache_key)
    if cached_elevation is not None:
        return cached_elevation

    candidates = terrain["source_triangle_index"].query(Point(float(x), float(y)))
    for candidate in sorted(map(int, candidates)):
        triangle = terrain["source_triangles"][candidate]
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = triangle
        denominator = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(denominator) <= 1e-15:
            continue
        weight0 = ((y1 - y2) * (x - x2) + (x2 - x1) * (y - y2)) / denominator
        weight1 = ((y2 - y0) * (x - x2) + (x0 - x2) * (y - y2)) / denominator
        weight2 = 1 - weight0 - weight1
        if min(weight0, weight1, weight2) >= -1e-9:
            elevation = weight0 * z0 + weight1 * z1 + weight2 * z2
            terrain["elevation_cache"][cache_key] = elevation
            return elevation
    raise ValueError(
        f"Terrain elevation data does not cover geometry vertex ({x}, {y})"
    )


def drape_mesh_to_terrain(mesh, terrain):
    """Offset mesh vertices by their sampled ground elevation."""
    vertices = mesh.vertices.copy()
    elevation_cache = {}
    for vertex in vertices:
        x, y = float(vertex[0]), float(vertex[1])
        key = (round(x, 10), round(y, 10))
        if key not in elevation_cache:
            elevation_cache[key] = terrain_elevation_at(terrain, x, y)
        vertex[2] += elevation_cache[key]
    mesh.vertices = vertices
    return mesh


def apply_render_texture(mesh, settings, category, image_cache):
    """Apply a repeating, watertight-compatible UV projection to one mesh."""
    from PIL import Image
    from trimesh.visual.material import PBRMaterial
    from trimesh.visual.texture import TextureVisuals

    texture_path = settings["texture"]
    image = image_cache.get(texture_path)
    if image is None:
        with Image.open(texture_path) as source_image:
            image = source_image.convert("RGBA")
        image_cache[texture_path] = image

    normals = np.asarray(mesh.face_normals, dtype=float)
    if len(normals) == 0:
        raise ValueError(f"Cannot texture a mesh without faces: {category}")

    sample_count = min(len(normals), 512)
    sample_indices = np.linspace(
        0, len(normals) - 1, num=sample_count, dtype=int
    )
    sampled_normals = normals[sample_indices]
    random = np.random.default_rng(2023)
    candidates = random.normal(size=(256, 3))
    candidates /= np.linalg.norm(candidates, axis=1)[:, None]
    candidate_scores = np.min(
        np.abs(sampled_normals @ candidates.T), axis=0
    )

    projection_direction = None
    for candidate_index in np.argsort(candidate_scores)[::-1]:
        candidate = candidates[candidate_index]
        if np.min(np.abs(normals @ candidate)) > 1e-7:
            projection_direction = candidate
            break
    if projection_direction is None:
        raise ValueError(
            f"Could not generate non-degenerate texture UVs for {category}"
        )

    reference_axis = np.array([1.0, 0.0, 0.0])
    if abs(np.dot(reference_axis, projection_direction)) > 0.9:
        reference_axis = np.array([0.0, 1.0, 0.0])
    u_axis = np.cross(projection_direction, reference_axis)
    u_axis /= np.linalg.norm(u_axis)
    v_axis = np.cross(projection_direction, u_axis)
    centered_vertices = mesh.vertices - mesh.vertices.mean(axis=0)
    uv_scale = np.asarray(settings["uv_scale"], dtype=float)
    uv = np.column_stack(
        (centered_vertices @ u_axis, centered_vertices @ v_axis)
    ) * uv_scale

    tint = np.asarray(
        settings.get("color", [255, 255, 255, 255]), dtype=np.uint8
    )
    visual = TextureVisuals(
        uv=uv,
        material=PBRMaterial(
            name=f"LANDGEN_TEXTURE_{category}",
            baseColorFactor=[255, 255, 255, 255],
            metallicFactor=float(settings["metallic"]),
            roughnessFactor=float(settings["roughness"]),
            baseColorTexture=image,
        ),
    )
    visual.vertex_attributes["color"] = np.tile(tint, (len(mesh.vertices), 1))
    mesh.visual = visual


def load_layout_data(file_path):
    """Load and validate existing and backend-generated layout JSON."""
    with open(file_path, "r", encoding="utf-8-sig") as file:
        data = json.load(file)

    if data.get("coordinate_system") != "local_meters":
        raise ValueError("Expected local_meters coordinates")
    if data.get("units") != "meters":
        raise ValueError("Expected meters as units")
    if not isinstance(data.get("plots"), list):
        raise ValueError("Plots must be provided as a list")
    data["render_materials"] = parse_render_materials(
        data.get("render_materials"),
        base_directory=Path(file_path).resolve().parent,
    )

    for plot in data["plots"]:
        boundary = plot.get("boundary", plot.get("coordinates", []))
        if len(boundary) < 3:
            raise ValueError("Each plot must have at least 3 coordinates")
        polygon = Polygon(boundary)
        if polygon.is_empty or not polygon.is_valid or polygon.area <= 0:
            raise ValueError(f"Invalid plot geometry: {plot.get('plot_id')}")
        plot["polygon"] = polygon

    def parse_geometry(geometry, field_name):
        if not isinstance(geometry, dict):
            raise ValueError(f"{field_name} must be a GeoJSON geometry")

        geometry_type = geometry.get("type")
        coordinates = geometry.get("coordinates", [])

        if geometry_type == "Polygon":
            result = Polygon(coordinates[0], coordinates[1:])
        elif geometry_type == "MultiPolygon":
            result = MultiPolygon([
                Polygon(poly[0], poly[1:])
                for poly in coordinates
            ])
        else:
            raise ValueError(f"Unsupported geometry type: {field_name}")

        if result.is_empty or not result.is_valid or result.area <= 0:
            raise ValueError(f"Invalid geometry: {field_name}")
        return result

    roads = data.get("roads", [])
    if not isinstance(roads, list):
        raise ValueError("Roads must be provided as a list")

    backend_road = data.get("road")
    if backend_road:
        road_geometry = parse_geometry(
            backend_road.get("geometry"), "road.geometry"
        )
        roads.append({
            "road_id": "ROAD_BACKEND",
            "width_height": 0.08,
            "polygon": road_geometry,
        })

    for road in roads:
        height = road.get("height", road.get("width_height", 0.08))
        if (
            not isinstance(height, (int, float))
            or isinstance(height, bool)
            or not math.isfinite(height)
            or height <= 0
        ):
            raise ValueError("Road height must be positive and finite")

        elevation = road.get("elevation", road.get("base_elevation", 0.0))
        if (
            not isinstance(elevation, (int, float))
            or isinstance(elevation, bool)
            or not math.isfinite(elevation)
        ):
            raise ValueError("Road elevation must be finite")

        road_polygon = road.get("polygon")
        centerline = road.get("centerline")
        if road_polygon is None and centerline is not None:
            width = road.get("width")
            if (
                not isinstance(width, (int, float))
                or isinstance(width, bool)
                or not math.isfinite(width)
                or width <= 0
            ):
                raise ValueError(
                    f"Road {road.get('road_id', road.get('id', 'ROAD'))} "
                    "width must be positive and finite for a centerline"
                )
            try:
                road_line = LineString(centerline)
            except (TypeError, ValueError) as error:
                raise ValueError("Road centerline geometry is invalid") from error
            if road_line.is_empty or not road_line.is_valid or road_line.length <= 0:
                raise ValueError("Road centerline geometry is invalid")
            road_polygon = road_line.buffer(
                width / 2, cap_style="square", join_style="round"
            )
            road["width"] = width
        elif road_polygon is None:
            boundary = road.get("boundary", road.get("coordinates"))
            if boundary is None:
                raise ValueError("Road geometry is missing")
            road_polygon = Polygon(boundary)

        if road_polygon.is_empty or not road_polygon.is_valid or road_polygon.area <= 0:
            raise ValueError("Invalid road geometry")

        road["polygon"] = road_polygon
        road["height"] = height
        road["elevation"] = elevation

    data["roads"] = roads

    setbacks = data.get("setbacks", {})
    if setbacks.get("geometry"):
        setbacks["polygon"] = parse_geometry(
            setbacks["geometry"], "setbacks.geometry"
        )
    if setbacks.get("full_setback_zone_geometry"):
        setbacks["full_polygon"] = parse_geometry(
            setbacks["full_setback_zone_geometry"],
            "setbacks.full_setback_zone_geometry"
        )

    if data.get("buildable_geometry"):
        data["buildable_polygon"] = parse_geometry(
            data["buildable_geometry"], "buildable_geometry"
        )

    land_boundary = data.get("land_boundary", data.get("boundary"))
    if land_boundary:
        land_polygon = Polygon(land_boundary)
        if land_polygon.is_empty or not land_polygon.is_valid or land_polygon.area <= 0:
            raise ValueError("Invalid land boundary")
        data["land_polygon"] = land_polygon

    if data.get("terrain") is not None:
        data["terrain"] = parse_terrain(
            data["terrain"], data.get("land_polygon")
        )

    data["shared_areas"] = parse_shared_areas(data)
    data["buildings"] = parse_buildings(data)
    validate_shared_area_overlaps(data)

    return data


def parse_shared_areas(data):
    """Parse park, garden and shared-facility polygon records."""
    records = []
    counters = {}
    type_aliases = {
        "park": "parks",
        "garden": "gardens",
        "common": "common_areas",
        "common_area": "common_areas",
        "community": "community_areas",
        "community_area": "community_areas",
        "shared": "shared_areas",
        "shared_area": "shared_areas",
        "facility": "shared_areas",
    }

    for collection, (prefix, default_color) in SHARED_AREA_TYPES.items():
        items = data.get(collection, [])
        if not isinstance(items, list):
            raise ValueError(f"{collection} must be provided as a list")
        for item in items:
            records.append((collection, prefix, default_color, item))

    generic_areas = data.get("areas", [])
    if not isinstance(generic_areas, list):
        raise ValueError("areas must be provided as a list")
    for item in generic_areas:
        if not isinstance(item, dict):
            raise ValueError("Each areas entry must be an object")
        area_type = str(
            item.get("area_type", item.get("type", item.get("category", "")))
        ).strip().lower().replace(" ", "_")
        collection = type_aliases.get(area_type)
        if collection not in SHARED_AREA_TYPES:
            raise ValueError(f"Unsupported shared area type: {area_type or 'missing'}")
        prefix, default_color = SHARED_AREA_TYPES[collection]
        records.append((collection, prefix, default_color, item))

    parsed_areas = []
    mesh_names = set()
    for collection, prefix, default_color, item in records:
        if not isinstance(item, dict):
            raise ValueError(f"Each {collection} entry must be an object")

        area_geometry = item.get("geometry")
        try:
            if area_geometry is not None:
                if not isinstance(area_geometry, dict):
                    raise ValueError
                geometry_type = area_geometry.get("type")
                coordinates = area_geometry.get("coordinates", [])
                if geometry_type == "Polygon" and coordinates:
                    polygon = Polygon(coordinates[0], coordinates[1:])
                elif geometry_type == "MultiPolygon" and coordinates:
                    polygon = MultiPolygon(
                        [
                            Polygon(component[0], component[1:])
                            for component in coordinates
                        ]
                    )
                else:
                    raise ValueError
            else:
                boundary = item.get("boundary", item.get("coordinates"))
                if boundary is None:
                    raise ValueError
                polygon = Polygon(boundary)
        except (IndexError, TypeError, ValueError) as error:
            raise ValueError(f"Invalid {collection} geometry") from error

        if polygon.is_empty or not polygon.is_valid or polygon.area <= 0:
            raise ValueError(f"Invalid {collection} geometry")

        counters[prefix] = counters.get(prefix, 0) + 1
        area_id = item.get(
            "area_id", item.get("common_area_id", item.get("id"))
        )
        mesh_name = str(area_id) if area_id is not None else (
            f"{prefix}_{counters[prefix]:03d}"
        )
        if not mesh_name or mesh_name in mesh_names:
            raise ValueError(f"Shared area mesh names must be unique: {mesh_name}")
        mesh_names.add(mesh_name)

        color = item.get("color", default_color)
        if (
            not isinstance(color, (list, tuple))
            or len(color) not in (3, 4)
            or any(
                not isinstance(channel, (int, float))
                or isinstance(channel, bool)
                or not 0 <= channel <= 255
                for channel in color
            )
        ):
            raise ValueError(f"Invalid color for {mesh_name}")
        color = list(color) + ([255] if len(color) == 3 else [])

        record = dict(item)
        record.update(
            {
                "area_type": prefix,
                "mesh_name": mesh_name,
                "polygon": polygon,
                "color": color,
            }
        )
        parsed_areas.append(record)

    return parsed_areas


def validate_shared_area_overlaps(layout_data):
    """Reject shared areas that overlap plots, roads, each other or land edges."""
    areas = layout_data["shared_areas"]
    land = layout_data.get("land_polygon")
    occupied = [
        (plot.get("plot_id", plot.get("id", "plot")), plot["polygon"])
        for plot in layout_data["plots"]
    ]
    occupied.extend(
        (road.get("road_id", road.get("id", "road")), road["polygon"])
        for road in layout_data.get("roads", [])
    )

    for index, area in enumerate(areas):
        name = area["mesh_name"]
        polygon = area["polygon"]
        if land is not None and not land.covers(polygon):
            raise ValueError(f"Shared area {name} extends outside the land boundary")

        for other_name, other_polygon in occupied:
            if polygon.intersection(other_polygon).area > 1e-8:
                raise ValueError(f"Shared area {name} overlaps {other_name}")
        for previous in areas[:index]:
            if polygon.intersection(previous["polygon"]).area > 1e-8:
                raise ValueError(
                    f"Shared area {name} overlaps {previous['mesh_name']}"
                )


def parse_buildings(data):
    """Parse buildings and validate footprints against their site geometry."""
    records = data.get("buildings", [])
    if not isinstance(records, list):
        raise ValueError("Buildings must be provided as a list")
    if records and data.get("land_polygon") is None:
        raise ValueError("A land boundary is required when buildings are provided")

    plots_by_id = {}
    for plot in data["plots"]:
        plot_id = plot.get("plot_id", plot.get("id"))
        if plot_id is not None:
            plots_by_id.setdefault(str(plot_id), []).append(plot)

    buildings = []
    building_names = set()
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError("Each building entry must be an object")

        building_id = record.get("building_id")
        if not isinstance(building_id, str) or not building_id.strip():
            raise ValueError("Each building must have a non-empty building_id")
        if building_id in building_names:
            raise ValueError(f"Building mesh names must be unique: {building_id}")
        building_names.add(building_id)

        plot_id = record.get("plot_id")
        if plot_id is None:
            raise ValueError(f"Building {building_id} must specify a plot_id")
        matching_plots = plots_by_id.get(str(plot_id), [])
        if len(matching_plots) != 1:
            raise ValueError(
                f"Building {building_id} must reference exactly one existing plot"
            )
        assigned_plot = matching_plots[0]

        geometry = record.get("geometry")
        if geometry is None:
            geometry = record.get("polygon")

        try:
            if isinstance(geometry, dict):
                geometry_type = geometry.get("type")
                coordinates = geometry.get("coordinates", [])
                if geometry_type == "Polygon" and coordinates:
                    polygon = Polygon(coordinates[0], coordinates[1:])
                elif geometry_type == "MultiPolygon" and coordinates:
                    polygon = MultiPolygon(
                        [
                            Polygon(component[0], component[1:])
                            for component in coordinates
                        ]
                    )
                else:
                    raise ValueError
            else:
                boundary = record.get("boundary", geometry)
                if boundary is None:
                    raise ValueError
                polygon = Polygon(boundary)
        except (IndexError, TypeError, ValueError) as error:
            raise ValueError(f"Invalid building geometry: {building_id}") from error

        if polygon.is_empty or not polygon.is_valid or polygon.area <= 0:
            raise ValueError(f"Invalid building geometry: {building_id}")

        def is_finite_number(value):
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                return False
            try:
                return math.isfinite(value)
            except OverflowError:
                return False

        has_floor_config = "floor_count" in record or "floor_height" in record
        height = record.get("height")
        if "height" in record and (
            not is_finite_number(height) or height <= 0
        ):
            raise ValueError(
                f"Building {building_id} height must be positive and finite"
            )
        if not has_floor_config and height is None:
            raise ValueError(
                f"Building {building_id} height must be positive and finite"
            )

        floor_count = None
        floor_height = None
        if has_floor_config:
            if "floor_count" in record:
                floor_count = record["floor_count"]
                if (
                    not is_finite_number(floor_count)
                    or floor_count <= 0
                    or not float(floor_count).is_integer()
                ):
                    raise ValueError(
                        f"Building {building_id} floor_count must be a "
                        "positive finite integer"
                    )
                floor_count = int(floor_count)

            if "floor_height" in record:
                floor_height = record["floor_height"]
                if not is_finite_number(floor_height) or floor_height <= 0:
                    raise ValueError(
                        f"Building {building_id} floor_height must be "
                        "positive and finite"
                    )

            if floor_count is None:
                if floor_height is None or height is None:
                    raise ValueError(
                        f"Building {building_id} requires floor_count or "
                        "both floor_height and height"
                    )
                inferred_count = height / floor_height
                if not math.isfinite(inferred_count):
                    raise ValueError(
                        f"Building {building_id} height must be an integer "
                        "multiple of floor_height"
                    )
                nearest_count = round(inferred_count)
                if nearest_count <= 0 or not math.isclose(
                    inferred_count, nearest_count, rel_tol=1e-9, abs_tol=1e-9
                ):
                    raise ValueError(
                        f"Building {building_id} height must be an integer "
                        "multiple of floor_height"
                    )
                floor_count = nearest_count

            if floor_height is None:
                if height is None:
                    raise ValueError(
                        f"Building {building_id} requires floor_height or "
                        "total height"
                    )
                floor_height = height / floor_count

            calculated_height = floor_count * floor_height
            if not math.isfinite(calculated_height):
                raise ValueError(
                    f"Building {building_id} calculated height must be "
                    "positive and finite"
                )
            if height is None:
                height = calculated_height
            elif not math.isclose(
                height, calculated_height, rel_tol=1e-9, abs_tol=1e-9
            ):
                raise ValueError(
                    f"Building {building_id} height must equal "
                    "floor_count multiplied by floor_height"
                )

        plot_height = assigned_plot.get("height", 0.5)
        if (
            not isinstance(plot_height, (int, float))
            or isinstance(plot_height, bool)
            or not math.isfinite(plot_height)
            or plot_height <= 0
        ):
            raise ValueError(
                f"Assigned plot {plot_id} height must be positive and finite"
            )

        base_elevation = record.get("base_elevation", plot_height)
        if (
            not isinstance(base_elevation, (int, float))
            or isinstance(base_elevation, bool)
            or not math.isfinite(base_elevation)
        ):
            raise ValueError(
                f"Building {building_id} base_elevation must be finite"
            )
        if base_elevation < plot_height:
            raise ValueError(
                f"Building {building_id} base_elevation cannot be lower than "
                f"assigned plot {plot_id} height ({plot_height})"
            )

        color = record.get("color", BUILDING_COLORS[index % len(BUILDING_COLORS)])
        if (
            not isinstance(color, (list, tuple))
            or len(color) not in (3, 4)
            or any(
                not isinstance(channel, (int, float))
                or isinstance(channel, bool)
                or not math.isfinite(channel)
                or not 0 <= channel <= 255
                for channel in color
            )
        ):
            raise ValueError(f"Invalid color for building {building_id}")
        color = list(color) + ([255] if len(color) == 3 else [])

        if not assigned_plot["polygon"].covers(polygon):
            raise ValueError(
                f"Building {building_id} extends outside assigned plot {plot_id}"
            )
        buildable_polygon = data.get("buildable_polygon")
        if buildable_polygon is not None:
            applicable_buildable_area = assigned_plot["polygon"].intersection(
                buildable_polygon
            )
            if not applicable_buildable_area.covers(polygon):
                raise ValueError(
                    f"Building {building_id} extends outside the buildable "
                    f"area for assigned plot {plot_id}"
                )
        if not data["land_polygon"].covers(polygon):
            raise ValueError(
                f"Building {building_id} extends outside the land boundary"
            )

        building = dict(record)
        building.update(
            {
                "building_id": building_id,
                "plot_id": str(plot_id),
                "polygon": polygon,
                "height": height,
                "base_elevation": base_elevation,
                "color": color,
            }
        )
        if has_floor_config:
            building["floor_count"] = floor_count
            building["floor_height"] = floor_height

        roof_type = record.get("roof_type", "flat")
        if not isinstance(roof_type, str) or roof_type.strip().lower() not in {
            "flat",
            "gable",
            "hip",
        }:
            raise ValueError(
                f"Building {building_id} roof_type must be flat, gable or hip"
            )
        roof_type = roof_type.strip().lower()
        roof_height = record.get(
            "roof_height", 0.15 if roof_type == "flat" else 0.8
        )
        if not is_finite_number(roof_height) or roof_height <= 0:
            raise ValueError(
                f"Building {building_id} roof_height must be positive and finite"
            )
        roof_color = record.get("roof_color", [125, 100, 75, 255])
        if (
            not isinstance(roof_color, (list, tuple))
            or len(roof_color) not in (3, 4)
            or any(
                not is_finite_number(channel) or not 0 <= channel <= 255
                for channel in roof_color
            )
        ):
            raise ValueError(f"Invalid roof color for building {building_id}")
        roof_color = list(roof_color) + (
            [255] if len(roof_color) == 3 else []
        )
        building["roof_type"] = roof_type
        building["roof_height"] = roof_height
        building["roof_color"] = roof_color
        buildings.append(building)

    validate_building_overlaps(data, buildings)
    return buildings


def validate_building_overlaps(layout_data, buildings):
    """Reject buildings overlapping other plots, roads, shared areas or buildings."""
    setbacks = layout_data.get("setbacks", {})
    setback_regions = [
        setbacks[key]
        for key in ("polygon", "full_polygon")
        if setbacks.get(key) is not None
    ]
    prohibited_setbacks = (
        unary_union(setback_regions) if setback_regions else None
    )

    for index, building in enumerate(buildings):
        name = building["building_id"]
        polygon = building["polygon"]

        if (
            prohibited_setbacks is not None
            and polygon.intersection(prohibited_setbacks).area > 1e-8
        ):
            raise ValueError(
                f"Building {name} intersects a prohibited setback area"
            )

        for plot in layout_data["plots"]:
            plot_id = str(plot.get("plot_id", plot.get("id", "")))
            if plot_id != building["plot_id"] and polygon.intersection(
                plot["polygon"]
            ).area > 0:
                raise ValueError(f"Building {name} overlaps plot {plot_id}")

        for road in layout_data.get("roads", []):
            road_id = road.get("road_id", road.get("id", "road"))
            if polygon.intersection(road["polygon"]).area > 0:
                raise ValueError(f"Building {name} overlaps road {road_id}")

        for area in layout_data.get("shared_areas", []):
            if polygon.intersection(area["polygon"]).area > 0:
                raise ValueError(
                    f"Building {name} overlaps shared area {area['mesh_name']}"
                )

        for previous in buildings[:index]:
            if polygon.intersection(previous["polygon"]).area > 0:
                raise ValueError(
                    f"Building {name} overlaps building "
                    f"{previous['building_id']}"
                )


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


def optimize_mesh(mesh):
    """Remove exact duplicate vertices/faces and zero-area faces in place."""
    if not isinstance(mesh, trimesh.Trimesh):
        raise TypeError("Mesh optimization requires a Trimesh object")
    if mesh.is_empty:
        return mesh
    if not np.all(np.isfinite(mesh.vertices)):
        raise ValueError("Mesh vertices must be finite")

    was_watertight = mesh.is_watertight
    vertex_keys = np.asarray(mesh.vertices)
    if mesh.visual.kind == "vertex":
        vertex_keys = np.column_stack(
            (vertex_keys, np.asarray(mesh.visual.vertex_colors))
        )
    _, first_indices, inverse = np.unique(
        vertex_keys, axis=0, return_index=True, return_inverse=True
    )
    if len(first_indices) != len(mesh.vertices):
        vertex_order = np.argsort(first_indices)
        keep_vertices = np.zeros(len(mesh.vertices), dtype=bool)
        keep_vertices[first_indices] = True
        remap = np.empty(len(vertex_order), dtype=np.int64)
        remap[vertex_order] = np.arange(len(vertex_order))
        mesh.update_vertices(keep_vertices, inverse=remap[inverse])

    if len(mesh.faces):
        unique_faces = mesh.unique_faces()
        mesh.update_faces(unique_faces)
        mesh.update_faces(
            np.isfinite(mesh.area_faces) & (mesh.area_faces > 0)
        )
        mesh.remove_unreferenced_vertices()

    if was_watertight and not mesh.is_watertight:
        raise ValueError("Mesh optimization did not preserve watertightness")
    return mesh


def create_building_mesh(building):
    """Extrude a building footprint and retain its per-building styling."""
    polygon = building["polygon"]
    components = (
        [polygon] if isinstance(polygon, Polygon) else list(polygon.geoms)
    )
    meshes = []
    color = building["color"]

    for component in components:
        floor_count = building.get("floor_count", 1)
        if floor_count == 1:
            mesh = trimesh.creation.extrude_polygon(component, building["height"])
            mesh.apply_translation([0, 0, building["base_elevation"]])
            face_colors = []
            for normal in mesh.face_normals:
                if normal[2] > 0.5:
                    face_colors.append(color)
                elif normal[2] < -0.5:
                    face_colors.append([55, 55, 60, 255])
                else:
                    face_colors.append(
                        [int(channel * 0.75) for channel in color[:3]]
                        + [color[3]]
                    )
            mesh.visual.face_colors = face_colors
            meshes.append(mesh)
            continue

        for floor_index in range(floor_count):
            mesh = trimesh.creation.extrude_polygon(
                component, building["floor_height"]
            )
            normals = mesh.face_normals
            keep_faces = (
                (normals[:, 2] > 0.5) & (floor_index == floor_count - 1)
            ) | ((normals[:, 2] < -0.5) & (floor_index == 0)) | (
                abs(normals[:, 2]) <= 0.5
            )
            mesh.update_faces(keep_faces)
            mesh.remove_unreferenced_vertices()
            mesh.apply_translation(
                [
                    0,
                    0,
                    building["base_elevation"]
                    + floor_index * building["floor_height"],
                ]
            )
            side_color = [
                int(channel * 0.62)
                if floor_index % 2 == 0
                else int(channel * 0.62 + 255 * 0.35)
                for channel in color[:3]
            ] + [color[3]]
            face_colors = []
            for normal in mesh.face_normals:
                if normal[2] > 0.5:
                    face_colors.append(color)
                elif normal[2] < -0.5:
                    face_colors.append([55, 55, 60, 255])
                else:
                    face_colors.append(side_color)
            mesh.visual.face_colors = face_colors
            meshes.append(mesh)

    result = trimesh.util.concatenate(meshes)
    if building.get("floor_count", 1) > 1:
        result.merge_vertices()
        result.remove_unreferenced_vertices()
    result.metadata["material_type"] = "building"
    result.metadata["building_id"] = building["building_id"]
    result.metadata["plot_id"] = building["plot_id"]
    result.metadata["height"] = building["height"]
    result.metadata["base_elevation"] = building["base_elevation"]
    result.metadata["top_color"] = color
    result.metadata["units"] = "meters"
    result.metadata["roof_type"] = building.get("roof_type", "flat")
    bounds = polygon.bounds
    result.metadata["footprint_bounds"] = [
        float(value) for value in bounds
    ]
    result.metadata["footprint_dimensions"] = [
        float(bounds[2] - bounds[0]),
        float(bounds[3] - bounds[1]),
    ]
    if "floor_count" in building:
        result.metadata["floor_count"] = building["floor_count"]
        result.metadata["floor_height"] = building["floor_height"]
    return result


def create_building_floor_slabs(building):
    """Create one inset slab mesh at each internal multi-floor elevation."""
    floor_count = building.get("floor_count", 1)
    if floor_count <= 1:
        return []

    polygon = building["polygon"]
    components = (
        [polygon] if isinstance(polygon, Polygon) else list(polygon.geoms)
    )
    floor_height = building["floor_height"]
    slab_thickness = min(0.12, floor_height * 0.1)
    slab_color = [145, 150, 155, 255]
    slabs = []

    for floor_index in range(1, floor_count):
        elevation = (
            building["base_elevation"] + floor_index * floor_height
        )
        component_meshes = []

        for component in components:
            edge_clearance = min(0.01, component.minimum_clearance * 0.25)
            inset_footprint = component.buffer(-edge_clearance).intersection(
                component
            )
            slab_components = (
                [inset_footprint]
                if isinstance(inset_footprint, Polygon)
                else [
                    part
                    for part in inset_footprint.geoms
                    if isinstance(part, Polygon)
                ]
            )
            slab_components = [
                part
                for part in slab_components
                if not part.is_empty and part.area > 0
            ]
            if not slab_components:
                raise ValueError(
                    f"Unable to create floor slab for building "
                    f"{building['building_id']}"
                )

            for slab_component in slab_components:
                mesh = trimesh.creation.extrude_polygon(
                    slab_component, slab_thickness
                )
                mesh.apply_translation([0, 0, elevation - slab_thickness])
                mesh.visual.face_colors = slab_color
                component_meshes.append(mesh)

        slab = trimesh.util.concatenate(component_meshes)
        slab.merge_vertices()
        slab.remove_unreferenced_vertices()
        slab.metadata["material_type"] = "building_floor_slab"
        slab.metadata["building_id"] = building["building_id"]
        slab.metadata["plot_id"] = building["plot_id"]
        slab.metadata["floor_number"] = floor_index + 1
        slab.metadata["elevation"] = elevation
        slab.metadata["thickness"] = slab_thickness
        slab.metadata["units"] = "meters"
        slab_name = (
            f"{building['building_id']}_FLOOR_{floor_index + 1:02d}_SLAB"
        )
        slabs.append((slab_name, slab))

    return slabs


def create_building_roof_mesh(building):
    """Create a roof mesh above the building, following each footprint."""
    roof_type = building["roof_type"]
    roof_base = building["base_elevation"] + building["height"]
    roof_height = building["roof_height"]
    roof_color = building["roof_color"]
    polygon = building["polygon"]
    components = (
        [polygon] if isinstance(polygon, Polygon) else list(polygon.geoms)
    )
    meshes = []

    if roof_type == "flat":
        for component in components:
            mesh = trimesh.creation.extrude_polygon(component, roof_height)
            normals = mesh.face_normals
            keep_faces = (normals[:, 2] > 0.5) | (abs(normals[:, 2]) <= 0.5)
            mesh.update_faces(keep_faces)
            mesh.remove_unreferenced_vertices()
            mesh.apply_translation([0, 0, roof_base])
            mesh.visual.face_colors = roof_color
            meshes.append(mesh)
    else:
        roof_vertices = []
        roof_faces = []
        vertex_indices = {}

        def add_triangle(points, desired_normal=None):
            points = [tuple(float(value) for value in point) for point in points]
            first, second, third = points
            vector_a = [second[index] - first[index] for index in range(3)]
            vector_b = [third[index] - first[index] for index in range(3)]
            normal = [
                vector_a[1] * vector_b[2] - vector_a[2] * vector_b[1],
                vector_a[2] * vector_b[0] - vector_a[0] * vector_b[2],
                vector_a[0] * vector_b[1] - vector_a[1] * vector_b[0],
            ]
            if desired_normal is None:
                reverse = normal[2] < 0
            else:
                reverse = sum(
                    normal[index] * desired_normal[index] for index in range(3)
                ) < 0
            if reverse:
                points[1], points[2] = points[2], points[1]

            face = []
            for point in points:
                key = tuple(round(value, 12) for value in point)
                if key not in vertex_indices:
                    vertex_indices[key] = len(roof_vertices)
                    roof_vertices.append(point)
                face.append(vertex_indices[key])
            roof_faces.append(face)

        for component in components:
            if component.interiors or not component.equals(component.convex_hull):
                raise ValueError(
                    f"{roof_type} roofs require convex footprints without holes"
                )

            rectangle = component.minimum_rotated_rectangle
            rectangle_points = list(rectangle.exterior.coords)
            rectangle_edges = [
                (
                    rectangle_points[index],
                    rectangle_points[index + 1],
                )
                for index in range(len(rectangle_points) - 1)
            ]
            start, end = max(
                rectangle_edges,
                key=lambda edge: Point(edge[0]).distance(Point(edge[1])),
            )
            axis_length = Point(start).distance(Point(end))
            axis_x = (end[0] - start[0]) / axis_length
            axis_y = (end[1] - start[1]) / axis_length
            perpendicular = [-axis_y, axis_x]
            center = component.centroid
            extent = max(component.bounds[2] - component.bounds[0],
                         component.bounds[3] - component.bounds[1]) * 4 + 1
            ridge_line = LineString(
                [
                    (center.x - axis_x * extent, center.y - axis_y * extent),
                    (center.x + axis_x * extent, center.y + axis_y * extent),
                ]
            )
            ridge_section = component.intersection(ridge_line)
            ridge_segments = (
                [ridge_section]
                if isinstance(ridge_section, LineString)
                else [
                    part
                    for part in getattr(ridge_section, "geoms", [])
                    if isinstance(part, LineString)
                ]
            )
            if not ridge_segments:
                raise ValueError(
                    f"Unable to position {roof_type} roof for "
                    f"building {building['building_id']}"
                )
            ridge_segment = max(ridge_segments, key=lambda line: line.length)
            ridge_points = [
                tuple(ridge_segment.coords[0]),
                tuple(ridge_segment.coords[-1]),
            ]
            ridge_points.sort(
                key=lambda point: (
                    (point[0] - center.x) * axis_x
                    + (point[1] - center.y) * axis_y
                )
            )

            roof_halves = [
                part
                for part in split(component, ridge_line).geoms
                if isinstance(part, Polygon) and part.area > 0
            ]
            if len(roof_halves) != 2:
                raise ValueError(
                    f"Unable to divide footprint for {roof_type} roof on "
                    f"building {building['building_id']}"
                )

            tolerance = max(component.bounds[2] - component.bounds[0],
                            component.bounds[3] - component.bounds[1]) * 1e-9
            for half in roof_halves:
                for triangle in triangulate(half):
                    if not half.covers(triangle):
                        continue
                    triangle_points = list(triangle.exterior.coords)[:-1]
                    elevated_points = []
                    for x, y in triangle_points:
                        z = (
                            roof_base + roof_height
                            if ridge_line.distance(Point(x, y)) <= tolerance
                            else roof_base
                        )
                        elevated_points.append((x, y, z))
                    add_triangle(elevated_points)

            if roof_type == "gable":
                for ridge_point in ridge_points:
                    cross_line = LineString(
                        [
                            (
                                ridge_point[0] - perpendicular[0] * extent,
                                ridge_point[1] - perpendicular[1] * extent,
                            ),
                            (
                                ridge_point[0] + perpendicular[0] * extent,
                                ridge_point[1] + perpendicular[1] * extent,
                            ),
                        ]
                    )
                    section = component.intersection(cross_line)
                    section_lines = (
                        [section]
                        if isinstance(section, LineString)
                        else [
                            part
                            for part in getattr(section, "geoms", [])
                            if isinstance(part, LineString)
                        ]
                    )
                    section_lines = [
                        line
                        for line in section_lines
                        if line.distance(Point(ridge_point)) <= tolerance
                    ]
                    if not section_lines:
                        raise ValueError(
                            f"Unable to create gable end for "
                            f"building {building['building_id']}"
                        )
                    gable_section = max(
                        section_lines, key=lambda line: line.length
                    )
                    if not component.boundary.buffer(tolerance).covers(
                        gable_section
                    ):
                        raise ValueError(
                            f"Gable roof ridge ends must align with the "
                            f"footprint boundary for building "
                            f"{building['building_id']}"
                        )
                    section_points = list(gable_section.coords)
                    projected_position = (
                        (ridge_point[0] - center.x) * axis_x
                        + (ridge_point[1] - center.y) * axis_y
                    )
                    outward = (
                        axis_x if projected_position > 0 else -axis_x,
                        axis_y if projected_position > 0 else -axis_y,
                        0,
                    )
                    add_triangle(
                        [
                            (section_points[0][0], section_points[0][1], roof_base),
                            (
                                ridge_point[0],
                                ridge_point[1],
                                roof_base + roof_height,
                            ),
                            (section_points[-1][0], section_points[-1][1], roof_base),
                        ],
                        desired_normal=outward,
                    )

        roof_mesh = trimesh.Trimesh(
            vertices=roof_vertices, faces=roof_faces, process=False
        )
        roof_mesh.merge_vertices()
        roof_mesh.remove_unreferenced_vertices()
        roof_mesh.visual.face_colors = roof_color
        meshes.append(roof_mesh)

    result = trimesh.util.concatenate(meshes)
    result.metadata["material_type"] = "building_roof"
    result.metadata["building_id"] = building["building_id"]
    result.metadata["plot_id"] = building["plot_id"]
    result.metadata["roof_type"] = roof_type
    result.metadata["roof_height"] = roof_height
    result.metadata["roof_color"] = roof_color
    result.metadata["base_elevation"] = roof_base
    result.metadata["units"] = "meters"
    return result


def create_plot_boundary(polygon, height):
    """Create a thin outline on top of the plot surface."""
    boundary_width = 0.04
    boundary_height = 0.03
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
                height + (boundary_height / 2),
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
    """Merge same-elevation road intersections into watertight networks."""
    if not roads:
        return []

    roads_by_elevation = {}

    for road in roads:
        height = road.get("height", road.get("width_height", 0.08))
        elevation = road.get("elevation", road.get("base_elevation", 0.0))
        road_polygon = road.get("polygon")

        if road_polygon is None:
            centerline = road.get("centerline")
            if centerline is not None:
                width = road.get("width")
                if (
                    not isinstance(width, (int, float))
                    or isinstance(width, bool)
                    or not math.isfinite(width)
                    or width <= 0
                ):
                    raise ValueError(
                        "Road width must be positive and finite for a centerline"
                    )
                try:
                    road_line = LineString(centerline)
                except (TypeError, ValueError) as error:
                    raise ValueError(
                        "Road centerline geometry is invalid"
                    ) from error
                if (
                    road_line.is_empty
                    or not road_line.is_valid
                    or road_line.length <= 0
                ):
                    raise ValueError("Road centerline geometry is invalid")
                road_polygon = road_line.buffer(
                    width / 2, cap_style="square", join_style="round"
                )
            else:
                coordinates = road.get("boundary", road.get("coordinates"))
                if coordinates is None:
                    raise ValueError("Road geometry is missing")
                road_polygon = Polygon(coordinates)

        if road_polygon is None:
            raise ValueError("Road geometry is missing")

        if (
            not isinstance(height, (int, float))
            or isinstance(height, bool)
            or not math.isfinite(height)
            or height <= 0
        ):
            raise ValueError("Road height must be positive and finite")
        if (
            not isinstance(elevation, (int, float))
            or isinstance(elevation, bool)
            or not math.isfinite(elevation)
        ):
            raise ValueError("Road elevation must be finite")

        if (
            road_polygon.is_empty
            or not road_polygon.is_valid
            or road_polygon.area <= 0
        ):
            raise ValueError(
                f"Invalid road geometry: "
                f"{road.get('road_id', road.get('id', 'ROAD'))}"
            )

        road_id = road.get("road_id", road.get("id", "ROAD"))
        roads_by_elevation.setdefault(elevation, []).append(
            (road_id, road_polygon, height)
        )

    road_networks = []

    for elevation, road_items in roads_by_elevation.items():
        merged = unary_union([item[1] for item in road_items])

        if isinstance(merged, Polygon):
            components = [merged]
        elif isinstance(merged, MultiPolygon):
            components = list(merged.geoms)
        else:
            continue

        road_name_prefix = "ROAD_NETWORK_" + "_".join(
            str(item[0]) for item in road_items
        )

        for index, component in enumerate(components, start=1):
            if component.is_empty or component.area <= 0:
                continue

            connected_roads = [
                item for item in road_items if component.intersects(item[1])
            ]
            height = max(item[2] for item in connected_roads)
            road_ids = [item[0] for item in connected_roads]
            mesh = trimesh.creation.extrude_polygon(component, height)
            mesh.apply_translation([0, 0, elevation])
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
            mesh.metadata["elevation"] = elevation
            mesh.metadata["height"] = height
            mesh.metadata["units"] = "meters"

            road_networks.append(
                {
                    "name": f"{road_name_prefix}_{index}",
                    "mesh": mesh,
                }
            )

    return road_networks



def generate_3d_layout(layout_data):
    """Generate plots, roads, shared areas, land base and planning zones."""
    scene = trimesh.Scene()

    optimization_fields = [
        "requested_plot_width",
        "requested_plot_length",
        "selected_plot_width",
        "selected_plot_length",
        "selected_orientation",
        "optimization_metrics",
        "selection_scope",
    ]

    optimization_metadata = {
        key: layout_data[key]
        for key in optimization_fields
        if key in layout_data
    }

    if optimization_metadata:
        scene.metadata["optimization"] = optimization_metadata

    def create_region_mesh(geometry, height, color, z_offset):

        if isinstance(geometry, Polygon):
            components = [geometry]
        else:
            components = list(geometry.geoms)

        meshes = []
        for polygon in components:
            if polygon.is_empty or polygon.area <= 0:
                continue

            mesh = trimesh.creation.extrude_polygon(polygon, height)
            mesh.apply_translation([0, 0, z_offset])
            mesh.visual.face_colors = color
            meshes.append(mesh)

        if not meshes:
            return None

        result = trimesh.util.concatenate(meshes)
        result.metadata["units"] = "meters"
        return result

    # Land base.
    land = layout_data.get("land_polygon")
    if land is not None:
        terrain = layout_data.get("terrain")
        if terrain is not None:
            scene.add_geometry(terrain["mesh"], geom_name="LAND_TERRAIN")
        else:
            mesh = create_region_mesh(
                land, 0.05, [90, 95, 100, 255], -0.05
            )
            if mesh is not None:
                mesh.metadata["material_type"] = "land"
                scene.add_geometry(mesh, geom_name="LAND_BASE")

    # Setback zones.
    setbacks = layout_data.get("setbacks", {}).get("polygon")
    if setbacks is not None:
        mesh = create_region_mesh(
            setbacks, 0.025, [230, 145, 45, 255], 0.001
        )
        if mesh is not None:
            mesh.metadata["material_type"] = "land"
            scene.add_geometry(mesh, geom_name="SETBACK_ZONES")

    # Buildable areas.
    buildable = layout_data.get("buildable_polygon")
    if buildable is not None:
        mesh = create_region_mesh(
            buildable, 0.01, [100, 175, 220, 255], 0.002
        )
        if mesh is not None:
            mesh.metadata["material_type"] = "land"
            scene.add_geometry(mesh, geom_name="BUILDABLE_AREAS")

    road_networks = create_road_network(layout_data.get("roads", []))
    reserved_names = set(scene.geometry)
    for plot in layout_data["plots"]:
        plot_id = plot.get("plot_id", plot.get("id"))
        if plot_id is not None:
            reserved_names.add(str(plot_id))
            reserved_names.add(f"{plot_id}_BOUNDARY")
    reserved_names.update(road["name"] for road in road_networks)

    # Parks, gardens and other shared facilities.
    for area in layout_data.get("shared_areas", []):
        components = (
            [area["polygon"]]
            if isinstance(area["polygon"], Polygon)
            else list(area["polygon"].geoms)
        )
        meshes = []
        ground_elevation = area.get("ground_elevation", 0.0)
        height = area.get("height", 0.04)
        if (
            not isinstance(height, (int, float))
            or isinstance(height, bool)
            or not math.isfinite(height)
            or height <= 0
        ):
            raise ValueError(f"Shared area {area['mesh_name']} height must be positive")
        if (
            not isinstance(ground_elevation, (int, float))
            or not math.isfinite(ground_elevation)
        ):
            raise ValueError(
                f"Shared area {area['mesh_name']} ground elevation must be finite"
            )

        for component in components:
            mesh = trimesh.creation.extrude_polygon(component, height)
            mesh.apply_translation([0, 0, ground_elevation])
            face_colors = []
            for normal in mesh.face_normals:
                if normal[2] > 0.5:
                    face_colors.append(area["color"])
                elif normal[2] < -0.5:
                    face_colors.append([65, 65, 65, 255])
                else:
                    face_colors.append(
                        [int(channel * 0.75) for channel in area["color"][:3]]
                        + [area["color"][3]]
                    )
            mesh.visual.face_colors = face_colors
            meshes.append(mesh)

        area_mesh = trimesh.util.concatenate(meshes)
        area_mesh.metadata["material_type"] = area["area_type"].lower()
        area_mesh.metadata["units"] = "meters"
        area_mesh.metadata["area_id"] = area["mesh_name"]
        if area["mesh_name"] in reserved_names:
            raise ValueError(f"Duplicate scene geometry name: {area['mesh_name']}")
        scene.add_geometry(area_mesh, geom_name=area["mesh_name"])
        reserved_names.add(area["mesh_name"])

    # Buildings remain individual meshes positioned in their plot footprints.
    for building in layout_data.get("buildings", []):
        building_id = building["building_id"]
        if building_id in reserved_names:
            raise ValueError(f"Duplicate scene geometry name: {building_id}")
        mesh = create_building_mesh(building)
        scene.add_geometry(mesh, geom_name=building_id)
        reserved_names.add(building_id)
        for slab_name, slab in create_building_floor_slabs(building):
            if slab_name in reserved_names:
                raise ValueError(f"Duplicate scene geometry name: {slab_name}")
            scene.add_geometry(slab, geom_name=slab_name)
            reserved_names.add(slab_name)
        roof_name = f"{building_id}_ROOF"
        if roof_name in reserved_names:
            raise ValueError(f"Duplicate scene geometry name: {roof_name}")
        roof_mesh = create_building_roof_mesh(building)
        scene.add_geometry(roof_mesh, geom_name=roof_name)
        reserved_names.add(roof_name)

    # Individual plots and their boundaries.
    for plot in layout_data["plots"]:
        plot_id = plot.get("plot_id", plot.get("id"))
        polygon = plot.get("polygon")

        if polygon is None:
            coordinates = plot.get("boundary", plot.get("coordinates"))
            polygon = Polygon(coordinates)

        if polygon.is_empty or not polygon.is_valid or polygon.area <= 0:
            raise ValueError(f"Invalid plot geometry: {plot_id}")

        height = plot.get("height", 0.5)
        color = plot.get("color", [65, 150, 75, 255])

        mesh = create_colored_mesh(polygon, height, color)
        mesh.metadata.update(
            {
                "plot_id": plot_id,
                "area": float(polygon.area),
                "height": float(height),
                "boundary": [
                    [float(x), float(y)] for x, y in polygon.exterior.coords
                ],
            }
        )
        scene.add_geometry(mesh, geom_name=plot_id)

        boundary = create_plot_boundary(polygon, height)
        if boundary is not None:
            scene.add_geometry(boundary, geom_name=f"{plot_id}_BOUNDARY")

    # Connected road networks.
    for road_network in road_networks:
        scene.add_geometry(
            road_network["mesh"],
            geom_name=road_network["name"],
        )

    material_settings = layout_data.get("render_materials", {})
    scene.metadata["render_materials"] = material_settings
    for geometry_name, mesh in scene.geometry.items():
        optimize_mesh(mesh)
        material_type = mesh.metadata.get("material_type")
        if material_type == "terrain":
            category = "terrain"
        elif material_type == "land":
            category = "land"
        elif material_type == "plot_surface":
            category = "plot"
        elif material_type == "plot_boundary":
            category = "plot"
        elif material_type == "asphalt":
            category = "road"
        elif material_type == "building":
            category = "building"
        elif material_type == "building_floor_slab":
            category = "floor_slab"
        elif material_type == "building_roof":
            category = "roof"
        elif material_type in {
            "park",
            "garden",
            "common_area",
            "community_area",
            "shared_area",
        }:
            category = "shared_area"
        else:
            continue

        mesh.metadata["material_category"] = category
        configured_material = material_settings.get(category, {})
        if "color" in configured_material:
            mesh.visual.face_colors = configured_material["color"]

    terrain = layout_data.get("terrain")
    if terrain is not None:
        for geometry_name, mesh in scene.geometry.items():
            if geometry_name != "LAND_TERRAIN":
                drape_mesh_to_terrain(mesh, terrain)

    texture_image_cache = {}
    for mesh in scene.geometry.values():
        category = mesh.metadata.get("material_category")
        settings = material_settings.get(category, {})
        if settings.get("texture"):
            apply_render_texture(mesh, settings, category, texture_image_cache)

    return scene


def get_scene_inspection_views(scene, margin=1.15, aspect_ratio=4 / 3):
    """Return top, isometric and side orthographic framing for a generated scene."""
    bounds = scene.bounds
    if bounds is None:
        raise ValueError("Cannot frame an empty scene")
    return inspection_camera_views(bounds, margin=margin, aspect_ratio=aspect_ratio)


def add_glb_pbr_material(glb_file, mesh_categories=None, render_materials=None):
    """Assign deterministic category PBR materials while retaining vertex colors."""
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
    render_materials = render_materials or {}
    mesh_categories = mesh_categories or {}
    material_indices = {}

    for gltf_mesh in gltf.get("meshes", []):
        mesh_name = gltf_mesh.get("name", "")
        category = mesh_categories.get(mesh_name)
        extras = gltf_mesh.setdefault("extras", {})
        material_type = extras.get("material_type")
        inspection = None
        if material_type == "plot_surface":
            inspection = {
                "kind": "plot",
                "id": extras.get("plot_id", mesh_name),
                "area_m2": extras.get("area"),
                "height_m": extras.get("height"),
                "boundary": extras.get("boundary"),
            }
        elif material_type == "building":
            inspection = {
                "kind": "building",
                "id": extras.get("building_id", mesh_name),
                "plot_id": extras.get("plot_id"),
                "height_m": extras.get("height"),
                "base_elevation_m": extras.get("base_elevation"),
                "floor_count": extras.get("floor_count"),
                "floor_height_m": extras.get("floor_height"),
                "roof_type": extras.get("roof_type"),
                "footprint_dimensions_m": extras.get(
                    "footprint_dimensions"
                ),
            }
        elif material_type == "asphalt":
            inspection = {
                "kind": "road",
                "ids": extras.get("road_ids", []),
                "elevation_m": extras.get("elevation"),
                "height_m": extras.get("height"),
            }
        elif material_type in {
            "park",
            "garden",
            "common_area",
            "community_area",
            "shared_area",
        }:
            inspection = {
                "kind": "shared_area",
                "id": extras.get("area_id", mesh_name),
                "category": material_type,
            }
        if inspection is not None:
            gltf_mesh["extras"]["landgenInspection"] = {
                key: value
                for key, value in inspection.items()
                if value is not None
            }
        if category is None and "_BOUNDARY" in mesh_name:
            category = "plot"
        if category not in PBR_MATERIAL_DEFAULTS:
            continue

        if category not in material_indices:
            settings = dict(PBR_MATERIAL_DEFAULTS[category])
            settings.update(render_materials.get(category, {}))
            base_color_texture = None
            if settings.get("texture"):
                for primitive in gltf_mesh.get("primitives", []):
                    source_index = primitive.get("material")
                    if source_index is None or source_index >= len(materials):
                        continue
                    source_material = materials[source_index]
                    source_pbr = source_material.get(
                        "pbrMetallicRoughness", {}
                    )
                    base_color_texture = source_pbr.get("baseColorTexture")
                    if base_color_texture is not None:
                        break
                if base_color_texture is None:
                    raise ValueError(
                        f"Texture coordinates or image missing for "
                        f"material category {category}"
                    )

            pbr_material = {
                "baseColorFactor": [1.0, 1.0, 1.0, 1.0],
                "metallicFactor": settings["metallic"],
                "roughnessFactor": settings["roughness"],
            }
            if base_color_texture is not None:
                pbr_material["baseColorTexture"] = base_color_texture
            material_indices[category] = len(materials)
            materials.append(
                {
                    "name": f"LANDGEN_PBR_{category}",
                    "pbrMetallicRoughness": pbr_material,
                    "extras": {
                        "materialCategory": category,
                        **(
                            {"configuredColor": settings["color"]}
                            if "color" in settings
                            else {}
                        ),
                    },
                }
            )

        material_index = material_indices[category]
        for primitive in gltf_mesh.get("primitives", []):
            primitive["material"] = material_index
        gltf_mesh.setdefault("extras", {})["materialCategory"] = category

    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)

    json_chunk = struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
    remaining_chunks = data[json_end:]
    total_length = 12 + len(json_chunk) + len(remaining_chunks)
    header = struct.pack("<4sII", b"glTF", 2, total_length)

    glb_file.write_bytes(header + json_chunk + remaining_chunks)


def export_layout(scene, output_file):
    """Export the complete 3D layout to GLB using Y-up coordinates."""
    if not isinstance(scene, trimesh.Scene):
        raise TypeError("GLB export requires a Trimesh Scene")

    output_file = Path(output_file)
    try:
        output_file.parent.mkdir(parents=True, exist_ok=True)
        file_descriptor, temporary_path = tempfile.mkstemp(
            prefix=f".{output_file.stem}.",
            suffix=".glb",
            dir=str(output_file.parent),
        )
        os.close(file_descriptor)
    except OSError as error:
        raise OSError(
            f"Cannot prepare GLB output path {output_file}: {error}"
        ) from error

    try:
        staged_file = Path(temporary_path)
        export_scene = scene.copy()
        rotation = trimesh.transformations.rotation_matrix(
            math.radians(-90), [1, 0, 0]
        )
        export_scene.apply_transform(rotation)
        export_scene.export(
            staged_file, file_type="glb", include_normals=True
        )

        mesh_categories = {
            name: mesh.metadata["material_category"]
            for name, mesh in scene.geometry.items()
            if "material_category" in mesh.metadata
        }
        add_glb_pbr_material(
            staged_file,
            mesh_categories=mesh_categories,
            render_materials=scene.metadata.get("render_materials", {}),
        )

        reloaded_scene = trimesh.load(staged_file, force="scene")
        expected_names = set(scene.geometry)
        actual_names = set(reloaded_scene.geometry)
        if actual_names != expected_names:
            missing = sorted(expected_names - actual_names)
            unexpected = sorted(actual_names - expected_names)
            raise ValueError(
                f"GLB object mismatch; missing={missing}, "
                f"unexpected={unexpected}"
            )
        if expected_names and not np.allclose(
            reloaded_scene.bounds,
            export_scene.bounds,
            rtol=1e-6,
            atol=1e-5,
        ):
            raise ValueError(
                "GLB reload changed the scene dimensions or placement"
            )
        for name in expected_names:
            actual_transform, actual_geometry = reloaded_scene.graph.get(name)
            actual_vertices = trimesh.transform_points(
                reloaded_scene.geometry[actual_geometry].vertices,
                actual_transform,
            )
            actual_bounds = np.vstack(
                (actual_vertices.min(axis=0), actual_vertices.max(axis=0))
            )
            expected_transform, expected_geometry = export_scene.graph.get(name)
            expected_vertices = trimesh.transform_points(
                export_scene.geometry[expected_geometry].vertices,
                expected_transform,
            )
            expected_bounds = np.vstack(
                (expected_vertices.min(axis=0), expected_vertices.max(axis=0))
            )
            if not np.allclose(
                actual_bounds,
                expected_bounds,
                rtol=1e-6,
                atol=1e-5,
            ):
                raise ValueError(
                    f"GLB reload changed dimensions or placement for {name}"
                )

        os.replace(staged_file, output_file)
    except Exception as error:
        raise RuntimeError(
            f"Failed to export GLB to {output_file}: {error}"
        ) from error
    finally:
        if os.path.exists(temporary_path):
            os.unlink(temporary_path)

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
