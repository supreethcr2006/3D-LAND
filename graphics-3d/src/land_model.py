import math

import numpy as np
import trimesh
from shapely.geometry import Polygon, box, shape
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals
from scene_enhancements import (
    add_glb_metadata,
    create_roof_mesh,
    create_road_details,
    create_tree_parts,
    create_varied_building,
    fix_mesh_normals,
    model_metadata,
    set_pbr_material,
)


LAND_COLOR = [174, 202, 151, 255]
ROAD_COLOR = [92, 98, 104, 255]
PLOT_COLOR = [224, 211, 181, 255]
PARK_COLOR = [100, 169, 111, 255]
SETBACK_COLOR = [190, 188, 177, 255]
BUILDING_COLOR = [190, 155, 109, 255]
ROOF_COLOR = [126, 110, 93, 255]
BUILDING_FOOTPRINT_INSET_RATIO = 0.12
BUILDING_FOOTPRINT_MAX_INSET = 1.0
PLOT_BOUNDARY_COLOR = [101, 88, 68, 255]
PLOT_BOUNDARY_WIDTH = 0.15
BULK_LAYOUT_THRESHOLD = 16

SURFACE_OFFSETS = {
    "setback": 0.001,
    "plot": 0.002,
    "road": 0.003,
    "common": 0.004,
}
BUILDING_CLEARANCE = 0.001
PLOT_BOUNDARY_OFFSET = 0.0005


def _set_pbr_material(mesh, color, material_name: str):
    role = (
        "road" if "ROAD" in material_name.upper()
        else "boundary" if "BOUNDARY" in material_name.upper()
        else "building" if "BUILDING" in material_name.upper()
        else "grass" if "PARK" in material_name.upper() or "COMMON" in material_name.upper()
        else "plot" if "PLOT" in material_name.upper()
        else "land"
    )
    pbr_name = "LANDGEN_PBR_" + material_name.upper()
    return set_pbr_material(mesh, color, role, pbr_name)


def create_3d_land(polygon: Polygon, thickness=0.5):
    """
    Generate a solid 3D land parcel from a 2D polygon.
    """

    if polygon.is_empty or not polygon.is_valid:
        raise ValueError("Invalid land boundary.")

    if not np.isfinite(thickness) or thickness <= 0:
        raise ValueError("Thickness must be positive.")

    mesh = trimesh.creation.extrude_polygon(
        polygon,
        height=thickness
    )
    return _set_pbr_material(mesh, LAND_COLOR, "Land")


def export_3d_land(mesh, output_path):
    export_mesh = mesh.copy()
    rotation = trimesh.transformations.rotation_matrix(
        math.radians(-90), [1, 0, 0]
    )
    export_mesh.apply_transform(rotation)
    bounds = np.asarray(export_mesh.bounds, dtype=float)
    center = bounds.mean(axis=0)
    span = np.ptp(bounds, axis=0)
    distance = max(float(np.linalg.norm(span) * 1.25), 1.0)
    metadata = {
        "bounds": {"min": bounds[0].tolist(), "max": bounds[1].tolist()},
        "camera": {
            "position": (center + [0.0, -distance, max(distance * 0.55, 2.0)]).tolist(),
            "target": center.tolist(),
            "up": [0.0, 0.0, 1.0],
            "projection": "perspective",
        },
    }
    export_mesh.export(output_path)
    add_glb_metadata(output_path, metadata)
    print(f"3D land model exported: {output_path}")


def create_colored_extrusion(polygon: Polygon, height: float, color, component_id: str):
    if polygon.is_empty or not polygon.is_valid:
        raise ValueError(f"{component_id} has invalid polygon geometry.")
    if not np.isfinite(height) or height <= 0:
        raise ValueError("Extrusion height must be a positive finite number.")
    mesh = trimesh.creation.extrude_polygon(polygon, height=height)
    mesh.metadata = {"component_id": component_id}
    return _set_pbr_material(mesh, color, component_id)


def _conceptual_building_footprint(plot_polygon: Polygon):
    bounds = plot_polygon.bounds
    smallest_dimension = min(bounds[2] - bounds[0], bounds[3] - bounds[1])
    inset = min(
        BUILDING_FOOTPRINT_MAX_INSET,
        smallest_dimension * BUILDING_FOOTPRINT_INSET_RATIO,
    )
    return plot_polygon.buffer(-inset, join_style="mitre")


def geometry_from_mapping(geometry_mapping):
    if not geometry_mapping:
        return Polygon()
    geometry = shape(geometry_mapping)
    if not geometry.is_valid:
        raise ValueError("Layout component contains invalid geometry.")
    return geometry


def iter_polygon_parts(geometry):
    if geometry.geom_type == "Polygon":
        return [geometry]
    if hasattr(geometry, "geoms"):
        return [
            polygon
            for item in geometry.geoms
            for polygon in iter_polygon_parts(item)
        ]
    return []


def create_surface_mesh(
    polygon: Polygon,
    height: float,
    color: list[int],
    component_id: str,
):
    if polygon.is_empty or not polygon.is_valid:
        raise ValueError(f"{component_id} has invalid polygon geometry.")
    if not np.isfinite(height):
        raise ValueError(f"{component_id} surface height must be finite.")

    vertices_2d, faces = trimesh.creation.triangulate_polygon(
        polygon,
        engine="earcut",
    )
    vertices_3d = np.column_stack(
        (vertices_2d, np.full(len(vertices_2d), height))
    )
    mesh = trimesh.Trimesh(
        vertices=vertices_3d,
        faces=faces,
        process=False,
    )
    mesh.update_faces(mesh.area_faces > 1e-12)
    mesh.remove_unreferenced_vertices()
    if not len(mesh.faces):
        raise ValueError(f"{component_id} triangulation produced no valid faces.")
    if np.any(mesh.face_normals[:, 2] < -1e-12):
        if np.any(mesh.face_normals[:, 2] > 1e-12):
            raise ValueError(f"{component_id} triangulation has inconsistent normals.")
        mesh.invert()
    fix_mesh_normals(mesh)

    mesh.metadata = {"component_id": component_id}
    return _set_pbr_material(mesh, color, component_id)


def _validate_component_within_land(
    geometry,
    land_polygon: Polygon,
    component_id: str,
    land_coverage=None,
):
    if not geometry.is_valid:
        raise ValueError(f"{component_id} has invalid geometry.")
    if land_coverage is None:
        land_coverage = land_polygon.buffer(1e-7)
    if not geometry.is_empty and not land_coverage.covers(geometry):
        raise ValueError(f"{component_id} extends outside the land boundary.")


def _add_surface_geometry(
    scene: trimesh.Scene,
    geometry,
    land_polygon: Polygon,
    component_prefix: str,
    component_id: str,
    color: list[int],
    height: float,
    land_coverage=None,
):
    _validate_component_within_land(
        geometry,
        land_polygon,
        component_id,
        land_coverage,
    )
    clipped_geometry = (
        geometry
        if land_polygon.covers(geometry)
        else geometry.intersection(land_polygon)
    )
    polygons = iter_polygon_parts(clipped_geometry)
    for index, polygon in enumerate(polygons, start=1):
        name = (
            component_prefix
            if len(polygons) == 1
            else f"{component_prefix}_{index:03d}"
        )
        surface = create_surface_mesh(polygon, height, color, name)
        scene.add_geometry(surface, geom_name=name)


def create_layout_scene(
    land_polygon: Polygon,
    plots: list,
    road: dict | None,
    common_areas: list,
    extrusion_height: float = 0.5,
    building_height: float | None = None,
    setbacks: dict | None = None,
    road_network: dict | None = None,
):
    if land_polygon.is_empty or not land_polygon.is_valid:
        raise ValueError("Invalid land boundary.")
    if not np.isfinite(extrusion_height) or extrusion_height <= 0:
        raise ValueError("Extrusion height must be a positive finite number.")
    if building_height is not None and (
        not np.isfinite(building_height) or building_height <= 0
    ):
        raise ValueError("Building height must be a positive finite number.")

    scene = trimesh.Scene()
    if isinstance(road_network, dict):
        scene.metadata["road_network"] = {
            "configuration": road_network.get("configuration"),
            "entrance": road_network.get("entrance"),
            "connected": road_network.get("connected"),
            "road_types": sorted(
                {
                    str(segment.get("road_type"))
                    for segment in road_network.get("segments", [])
                    if isinstance(segment, dict)
                }
            ),
        }
    land_coverage = land_polygon.buffer(1e-7)
    bulk_layout = len(plots) > BULK_LAYOUT_THRESHOLD
    boundary_meshes = []
    building_meshes = []
    roof_meshes = []

    land_mesh = create_colored_extrusion(
        land_polygon,
        extrusion_height,
        LAND_COLOR,
        "LAND",
    )
    if land_mesh is not None:
        scene.add_geometry(land_mesh, geom_name="LAND")

    base_top = float(extrusion_height)
    for plot in plots:
        boundary = plot.get("boundary", [])
        if len(boundary) < 3:
            raise ValueError(f"{plot.get('plot_id', 'Plot')} has an invalid boundary.")
        plot_polygon = Polygon([(float(x), float(y)) for x, y in boundary])
        plot_id = str(plot.get("plot_id", ""))
        if not plot_id:
            raise ValueError("Every plot must have a plot_id.")
        _validate_component_within_land(
            plot_polygon,
            land_polygon,
            plot_id,
            land_coverage,
        )
        _add_surface_geometry(
            scene,
            plot_polygon,
            land_polygon,
            plot_id,
            plot_id,
            PLOT_COLOR,
            base_top + SURFACE_OFFSETS["plot"],
            land_coverage,
        )

        plot_boundary = (
            plot_polygon.boundary
            .buffer(PLOT_BOUNDARY_WIDTH / 2, join_style="mitre")
            .intersection(plot_polygon)
        )
        boundary_height = (
            base_top
            + SURFACE_OFFSETS["plot"]
            + PLOT_BOUNDARY_OFFSET
        )
        if bulk_layout:
            clipped_boundary = plot_boundary.intersection(land_polygon)
            for polygon in iter_polygon_parts(clipped_boundary):
                boundary_meshes.append(
                    create_surface_mesh(
                        polygon,
                        boundary_height,
                        PLOT_BOUNDARY_COLOR,
                        "PLOT_BOUNDARIES",
                    )
                )
        else:
            _add_surface_geometry(
                scene,
                plot_boundary,
                land_polygon,
                f"{plot_id}_BOUNDARY",
                f"{plot_id} boundary",
                PLOT_BOUNDARY_COLOR,
                boundary_height,
                land_coverage,
            )

        if building_height is not None:
            footprint = _conceptual_building_footprint(plot_polygon)
            footprint_parts = iter_polygon_parts(footprint)
            for part_index, footprint_part in enumerate(footprint_parts, start=1):
                component_id = f"{plot_id}_BUILDING"
                if len(footprint_parts) > 1:
                    component_id = f"{component_id}_{part_index:03d}"
                footprint_bounds = footprint_part.bounds
                roofable = footprint_part.equals(box(*footprint_bounds))
                roof_height = building_height * 0.15 if roofable else 0.0
                structure_height = building_height - roof_height
                building_base = (
                    base_top
                    + SURFACE_OFFSETS["plot"]
                    + BUILDING_CLEARANCE
                )
                if bulk_layout:
                    building_mesh = create_colored_extrusion(
                        footprint_part,
                        structure_height,
                        BUILDING_COLOR,
                        component_id,
                    )
                else:
                    building_mesh = create_varied_building(
                        plot_polygon,
                        structure_height,
                        building_base,
                        BUILDING_COLOR,
                        seed=len(building_meshes) + part_index,
                    )
                    building_mesh.metadata["component_id"] = component_id
                if bulk_layout:
                    building_mesh.apply_translation(
                        [0, 0, building_base]
                    )
                    building_meshes.append(building_mesh)
                else:
                    scene.add_geometry(
                        building_mesh,
                        geom_name=component_id,
                    )
                if roofable:
                    roof = create_roof_mesh(
                        footprint_part,
                        building_base + structure_height,
                        roof_height,
                        style=(
                            "gabled"
                            if (
                                len(scene.geometry)
                                + len(building_meshes)
                                + part_index
                            ) % 2
                            == 0
                            else "hip"
                        ),
                        color=ROOF_COLOR,
                    )
                    roof_id = f"{component_id}_ROOF"
                    roof.metadata["component_id"] = roof_id
                    if bulk_layout:
                        roof_meshes.append(roof)
                    else:
                        scene.add_geometry(roof, geom_name=roof_id)

    if boundary_meshes:
        boundary_mesh = trimesh.util.concatenate(boundary_meshes)
        boundary_mesh.metadata = {"component_id": "PLOT_BOUNDARIES"}
        _set_pbr_material(
            boundary_mesh,
            PLOT_BOUNDARY_COLOR,
            "PLOT_BOUNDARIES",
        )
        scene.add_geometry(boundary_mesh, geom_name="PLOT_BOUNDARIES")

    if building_meshes:
        building_mesh = trimesh.util.concatenate(building_meshes)
        building_mesh.metadata = {"component_id": "BUILDING_MASSES"}
        _set_pbr_material(
            building_mesh,
            BUILDING_COLOR,
            "BUILDING_MASSES",
        )
        scene.add_geometry(building_mesh, geom_name="BUILDING_MASSES")

    if roof_meshes:
        roof_mesh = trimesh.util.concatenate(roof_meshes)
        roof_mesh.metadata = {"component_id": "BUILDING_ROOFS"}
        set_pbr_material(
            roof_mesh,
            ROOF_COLOR,
            "roof",
            "LANDGEN_PBR_BUILDING_ROOFS",
        )
        scene.add_geometry(roof_mesh, geom_name="BUILDING_ROOFS")

    if road:
        road_geometry = geometry_from_mapping(road.get("geometry"))
        _add_surface_geometry(
            scene,
            road_geometry,
            land_polygon,
            "ROAD_001",
            "Road",
            ROAD_COLOR,
            base_top + SURFACE_OFFSETS["road"],
            land_coverage,
        )

    for common_area in common_areas:
        common_geometry = geometry_from_mapping(common_area.get("geometry"))
        common_id = common_area.get("common_area_id", "COMMON_AREA")
        _add_surface_geometry(
            scene,
            common_geometry,
            land_polygon,
            str(common_id),
            str(common_id),
            PARK_COLOR,
            base_top + SURFACE_OFFSETS["common"],
            land_coverage,
        )

    if setbacks:
        setback_geometry = geometry_from_mapping(setbacks.get("geometry"))
        _add_surface_geometry(
            scene,
            setback_geometry,
            land_polygon,
            "SETBACK",
            "Setback",
            SETBACK_COLOR,
            base_top + SURFACE_OFFSETS["setback"],
            land_coverage,
        )

    if road:
        road_geometry = geometry_from_mapping(road.get("geometry"))
        if not road_geometry.is_empty and (
            not bulk_layout or road_network is not None
        ):
            centerlines = []
            if isinstance(road_network, dict):
                centerlines = [
                    {
                        "geometry": geometry_from_mapping(
                            segment.get("centerline")
                        ),
                        "road_type": segment.get("road_type"),
                    }
                    for segment in road_network.get("segments", [])
                    if isinstance(segment, dict)
                    and isinstance(segment.get("centerline"), dict)
                ]
            curb, markings = create_road_details(
                road_geometry,
                0.08,
                z_offset=base_top + SURFACE_OFFSETS["road"],
                centerlines=centerlines,
            )
            if curb is not None:
                curb.metadata["component_id"] = "ROAD_CURBS"
                scene.add_geometry(curb, geom_name="ROAD_CURBS")
            if markings is not None:
                markings.metadata["component_id"] = "ROAD_MARKINGS"
                scene.add_geometry(markings, geom_name="ROAD_MARKINGS")

    tree_trunks = []
    tree_crowns = []
    for common_area in common_areas:
        common_geometry = geometry_from_mapping(common_area.get("geometry"))
        if common_geometry.is_empty:
            continue
        area_type = str(
            common_area.get("type", common_area.get("common_area_id", ""))
        ).lower()
        if "park" in area_type or "garden" in area_type:
            bounds = common_geometry.bounds
            spacing = max(2.5, math.sqrt(common_geometry.area / 72.0))
            x = bounds[0] + spacing / 2
            seed = 0
            while x < bounds[2] - spacing / 2:
                y = bounds[1] + spacing / 2
                while y < bounds[3] - spacing / 2:
                    point = shape({"type": "Point", "coordinates": [x, y]})
                    if common_geometry.covers(point):
                        trunk, crown = create_tree_parts(
                            x,
                            y,
                            base_top + SURFACE_OFFSETS["common"],
                            seed=seed,
                        )
                        trunk.metadata["component_id"] = "PROCEDURAL_TREE_TRUNKS"
                        crown.metadata["component_id"] = "PROCEDURAL_TREES"
                        tree_trunks.append(trunk)
                        tree_crowns.append(crown)
                        seed += 1
                    y += spacing
                x += spacing

    if tree_trunks:
        trunk_mesh = trimesh.util.concatenate(tree_trunks)
        trunk_mesh.metadata = {"component_id": "PROCEDURAL_TREE_TRUNKS"}
        set_pbr_material(
            trunk_mesh,
            [92, 70, 45, 255],
            "tree",
            "LANDGEN_PBR_TREE_TRUNKS",
        )
        scene.add_geometry(trunk_mesh, geom_name="PROCEDURAL_TREE_TRUNKS")
    if tree_crowns:
        crown_mesh = trimesh.util.concatenate(tree_crowns)
        crown_mesh.metadata = {"component_id": "PROCEDURAL_TREES"}
        set_pbr_material(
            crown_mesh,
            [64, 135, 68, 255],
            "tree",
            "LANDGEN_PBR_TREE_CROWNS",
        )
        scene.add_geometry(crown_mesh, geom_name="PROCEDURAL_TREES")

    metadata = model_metadata(scene)
    scene.metadata["model_bounds"] = metadata["bounds"]
    scene.metadata["camera"] = metadata["camera"]
    return scene


def export_3d_scene(scene, output_path):
    export_scene = scene.copy()
    graph = export_scene.graph
    transforms = graph.transforms
    # Batch cache invalidation avoids re-hashing large layout graphs per node.
    for child in transforms.children[graph.base_frame]:
        edge = transforms.edge_data[(graph.base_frame, child)]
        matrix = edge["matrix"]
        edge["matrix"] = np.stack(
            (matrix[0], matrix[2], -matrix[1], matrix[3])
        )
    transforms._hash = None
    transforms._cache.clear()
    graph._cache.clear()
    metadata = model_metadata(export_scene)
    export_scene.metadata["model_bounds"] = metadata["bounds"]
    export_scene.metadata["camera"] = metadata["camera"]
    export_scene.export(output_path)
    add_glb_metadata(output_path, metadata)
    print(f"3D layout exported: {output_path}")
