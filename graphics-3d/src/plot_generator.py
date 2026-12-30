import json
import math
import struct
from pathlib import Path

import trimesh
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union
from scene_enhancements import (
    add_glb_metadata,
    create_roof_mesh,
    fix_mesh_normals,
    model_metadata,
    set_pbr_material,
)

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
        if height <= 0:
            raise ValueError("Road height must be positive")

        road_polygon = road.get("polygon")
        if road_polygon is None:
            boundary = road.get("boundary", road.get("coordinates"))
            if boundary is None:
                raise ValueError("Road geometry is missing")
            road_polygon = Polygon(boundary)

        if road_polygon.is_empty or not road_polygon.is_valid or road_polygon.area <= 0:
            raise ValueError("Invalid road geometry")

        road["polygon"] = road_polygon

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
        area_id = item.get("area_id", item.get("id"))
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

        height = record.get("height")
        if (
            not isinstance(height, (int, float))
            or isinstance(height, bool)
            or not math.isfinite(height)
            or height <= 0
        ):
            raise ValueError(
                f"Building {building_id} height must be positive and finite"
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
        buildings.append(building)

    validate_building_overlaps(data, buildings)
    return buildings


def validate_building_overlaps(layout_data, buildings):
    """Reject buildings overlapping other plots, roads, shared areas or buildings."""
    for index, building in enumerate(buildings):
        name = building["building_id"]
        polygon = building["polygon"]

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
    mesh.metadata["pbr_metallic"] = 0.0
    mesh.metadata["pbr_roughness"] = 0.86
    fix_mesh_normals(mesh)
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
                    [int(channel * 0.75) for channel in color[:3]] + [color[3]]
                )
        mesh.visual.face_colors = face_colors
        meshes.append(mesh)

    result = trimesh.util.concatenate(meshes)
    result.metadata["material_type"] = "building"
    result.metadata["building_id"] = building["building_id"]
    result.metadata["plot_id"] = building["plot_id"]
    result.metadata["height"] = building["height"]
    result.metadata["base_elevation"] = building["base_elevation"]
    result.metadata["top_color"] = color
    result.metadata["units"] = "meters"
    fix_mesh_normals(result)
    result.metadata["pbr_metallic"] = 0.08
    result.metadata["pbr_roughness"] = 0.48
    roof_type = building.get("roof_type")
    if roof_type in ("hip", "hipped", "gable", "gabled"):
        roof_height = building.get("roof_height", max(building["height"] * 0.12, 0.3))
        roof = create_roof_mesh(
            polygon,
            building["base_elevation"] + building["height"],
            roof_height,
            style=roof_type,
            color=(145, 145, 150, 255),
        )
        roof.metadata["component_id"] = f"{building['building_id']}_ROOF"
        meshes.append(roof)
        result = trimesh.util.concatenate(meshes)
        fix_mesh_normals(result)
        result.metadata["material_type"] = "building"
        result.metadata["building_id"] = building["building_id"]
        result.metadata["plot_id"] = building["plot_id"]
        result.metadata["height"] = building["height"] + roof_height
        result.metadata["base_elevation"] = building["base_elevation"]
        result.metadata["top_color"] = color
        result.metadata["units"] = "meters"
        result.metadata["pbr_metallic"] = 0.08
        result.metadata["pbr_roughness"] = 0.48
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
    boundary.metadata["pbr_metallic"] = 0.12
    boundary.metadata["pbr_roughness"] = 0.48
    fix_mesh_normals(boundary)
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
            raise ValueError(
                f"Invalid road geometry: {road.get('road_id', road.get('id', 'ROAD'))}"
            )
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
            mesh.metadata["pbr_metallic"] = 0.12
            mesh.metadata["pbr_roughness"] = 0.82
            fix_mesh_normals(mesh)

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
            fix_mesh_normals(mesh)
            mesh.metadata["pbr_metallic"] = 0.0
            mesh.metadata["pbr_roughness"] = 0.75
            meshes.append(mesh)

        if not meshes:
            return None

        result = trimesh.util.concatenate(meshes)
        result.metadata["units"] = "meters"
        return result

    # Land base.
    land = layout_data.get("land_polygon")
    if land is not None:
        mesh = create_region_mesh(
            land, 0.05, [90, 95, 100, 255], -0.05
        )
        if mesh is not None:
            scene.add_geometry(mesh, geom_name="LAND_BASE")

    # Setback zones.
    setbacks = layout_data.get("setbacks", {}).get("polygon")
    if setbacks is not None:
        mesh = create_region_mesh(
            setbacks, 0.025, [230, 145, 45, 255], 0.001
        )
        if mesh is not None:
            scene.add_geometry(mesh, geom_name="SETBACK_ZONES")

    # Buildable areas.
    buildable = layout_data.get("buildable_polygon")
    if buildable is not None:
        mesh = create_region_mesh(
            buildable, 0.01, [100, 175, 220, 255], 0.002
        )
        if mesh is not None:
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
        area_mesh.metadata["pbr_metallic"] = 0.0
        area_mesh.metadata["pbr_roughness"] = 0.88 if "PARK" in area["area_type"].upper() or "GARDEN" in area["area_type"].upper() else 0.72
        fix_mesh_normals(area_mesh)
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

    metadata = model_metadata(scene)
    scene.metadata["model_bounds"] = metadata["bounds"]
    scene.metadata["camera"] = metadata["camera"]
    return scene

def add_glb_pbr_material(glb_file):
    """Add realistic PBR materials while retaining per-face vertex colors."""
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

    material_specs = [
        ("LANDGEN_PBR_BOUNDARY", 0.12, 0.48, "_BOUNDARY"),
    ]
    materials = gltf.setdefault("materials", [])
    material_indexes = {}
    for name, metallic, roughness, _ in material_specs:
        index = len(materials)
        material_indexes[name] = index
        materials.append({
            "name": name,
            "pbrMetallicRoughness": {
                "baseColorFactor": [1.0, 1.0, 1.0, 1.0],
                "metallicFactor": metallic,
                "roughnessFactor": roughness,
            },
        })

    for gltf_mesh in gltf.get("meshes", []):
        mesh_name = str(gltf_mesh.get("name", "")).upper()
        selected = None
        for name, _, _, marker in material_specs:
            markers = marker if isinstance(marker, tuple) else (marker,)
            if any(token in mesh_name for token in markers):
                selected = material_indexes[name]
                break
        if selected is not None:
            for primitive in gltf_mesh.get("primitives", []):
                primitive["material"] = selected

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
    metadata = model_metadata(export_scene)
    export_scene.metadata["model_bounds"] = metadata["bounds"]
    export_scene.metadata["camera"] = metadata["camera"]
    export_scene.export(output_file, file_type="glb")

    add_glb_pbr_material(output_file)
    add_glb_metadata(output_file, metadata)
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
