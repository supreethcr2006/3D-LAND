import math

import numpy as np
import trimesh
from shapely.geometry import Polygon, shape
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals


LAND_COLOR = [174, 202, 151, 255]
ROAD_COLOR = [92, 98, 104, 255]
PLOT_COLOR = [224, 211, 181, 255]
PARK_COLOR = [100, 169, 111, 255]
SETBACK_COLOR = [190, 188, 177, 255]
BUILDING_COLOR = [190, 155, 109, 255]
BUILDING_FOOTPRINT_INSET_RATIO = 0.12
BUILDING_FOOTPRINT_MAX_INSET = 1.0
PLOT_BOUNDARY_COLOR = [101, 88, 68, 255]
PLOT_BOUNDARY_WIDTH = 0.15
BULK_LAYOUT_THRESHOLD = 256

SURFACE_OFFSETS = {
    "setback": 0.001,
    "plot": 0.002,
    "road": 0.003,
    "common": 0.004,
}
BUILDING_CLEARANCE = 0.001
PLOT_BOUNDARY_OFFSET = 0.0005


def _set_pbr_material(mesh, color, material_name: str):
    pbr_name = "LANDGEN_" + "_".join(str(channel) for channel in color)
    mesh.metadata["material_role"] = material_name
    mesh.visual = TextureVisuals(
        material=PBRMaterial(
            name=pbr_name,
            baseColorFactor=color,
            metallicFactor=0.0,
            roughnessFactor=0.85,
            doubleSided=True,
        )
    )
    return mesh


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
    export_mesh.export(output_path)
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
    land_coverage = land_polygon.buffer(1e-7)
    bulk_layout = len(plots) > BULK_LAYOUT_THRESHOLD
    boundary_meshes = []
    building_meshes = []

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
                building_mesh = create_colored_extrusion(
                    footprint_part,
                    building_height,
                    BUILDING_COLOR,
                    component_id,
                )
                building_mesh.apply_translation(
                    [
                        0,
                        0,
                        base_top
                        + SURFACE_OFFSETS["plot"]
                        + BUILDING_CLEARANCE,
                    ]
                )
                if bulk_layout:
                    building_meshes.append(building_mesh)
                else:
                    scene.add_geometry(
                        building_mesh,
                        geom_name=component_id,
                    )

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
    export_scene.export(output_path)
    print(f"3D layout exported: {output_path}")
