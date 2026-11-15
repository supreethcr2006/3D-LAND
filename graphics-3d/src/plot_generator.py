
import json
from pathlib import Path
import math

import trimesh
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union
from shapely.validation import explain_validity


def load_layout_data(file_path):
    """Load multiple plots and road polygons from JSON."""

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    with open(file_path, "r", encoding="utf-8-sig") as file:
        data = json.load(file)

    if data.get("coordinate_system") != "local_meters":
        raise ValueError("Expected local_meters coordinates.")

    if data.get("units") != "meters":
        raise ValueError("Expected meters as units.")

    plots = data.get("plots")

    if not isinstance(plots, list) or not plots:
        raise ValueError("At least one plot is required.")

    def validate_polygon(boundary, name):
        if not isinstance(boundary, list) or len(boundary) < 4:
            raise ValueError(f"Invalid boundary for {name}")

        polygon = Polygon(boundary)

        if polygon.is_empty or not polygon.is_valid:
            raise ValueError(
                f"Invalid polygon {name}: "
                f"{explain_validity(polygon)}"
            )

        if polygon.area <= 0:
            raise ValueError(f"Polygon {name} has zero area.")

        return polygon

    validated_plots = []

    for plot in plots:
        polygon = validate_polygon(
            plot.get("boundary", []),
            plot.get("plot_id", "UNKNOWN")
        )

        validated_plots.append({
            "plot_id": plot.get("plot_id", "UNKNOWN"),
            "name": plot.get("name", "Land Plot"),
            "polygon": polygon,
            "height": float(plot.get("height", 0.4)),
            "color": plot.get("color", [65, 150, 75, 255])
        })

    validated_roads = []

    for road in data.get("roads", []):
        polygon = validate_polygon(
            road.get("boundary", []),
            road.get("road_id", "ROAD")
        )

        height = float(road.get("height", 0.08))

        if height <= 0:
            raise ValueError(
                f"Road {road.get('road_id', 'ROAD')} "
                "must have a positive height."
            )

        validated_roads.append({
            "road_id": road.get("road_id", "ROAD"),
            "polygon": polygon,
            "width_height": height,
            "color": road.get("color", [100, 100, 100, 255])
        })

    return {
        "layout_id": data.get("layout_id", "LAYOUT_001"),
        "plots": validated_plots,
        "roads": validated_roads
    }



def create_colored_mesh(polygon, height, color):
    """Create a 3D plot mesh with improved surface materials."""

    if height <= 0:
        raise ValueError("Extrusion height must be positive.")

    mesh = trimesh.creation.extrude_polygon(
        polygon,
        height=height
    )

    face_colors = []

    top_color = color
    bottom_color = [75, 75, 75, 255]
    side_color = [145, 115, 85, 255]

    for normal in mesh.face_normals:
        if normal[2] > 0.9:
            face_colors.append(top_color)
        elif normal[2] < -0.9:
            face_colors.append(bottom_color)
        else:
            face_colors.append(side_color)

    mesh.visual.face_colors = face_colors

    mesh.metadata["material_type"] = "plot_surface"
    mesh.metadata["top_color"] = top_color
    mesh.metadata["side_color"] = side_color

    return mesh


def create_plot_boundary(polygon, height):
    """Create raised boundary lines around a plot."""

    line_width = 0.04
    line_height = 0.03

    boundary_color = [35, 35, 35, 255]

    boundary_meshes = []

    coordinates = list(polygon.exterior.coords)

    for i in range(len(coordinates) - 1):

        x1, y1 = coordinates[i]
        x2, y2 = coordinates[i + 1]

        dx = x2 - x1
        dy = y2 - y1

        length = math.sqrt(dx ** 2 + dy ** 2)

        if length == 0:
            continue

        angle = math.atan2(dy, dx)

        edge_mesh = trimesh.creation.box(
            extents=[
                length + line_width,
                line_width,
                line_height
            ]
        )

        rotation = trimesh.transformations.rotation_matrix(
            angle,
            [0, 0, 1]
        )

        translation = trimesh.transformations.translation_matrix([
            (x1 + x2) / 2,
            (y1 + y2) / 2,
            height + line_height / 2
        ])

        transform = translation @ rotation

        edge_mesh.apply_transform(transform)

        edge_mesh.visual.face_colors = boundary_color

        boundary_meshes.append(edge_mesh)

    if not boundary_meshes:
        raise ValueError("Could not create plot boundary.")

    return trimesh.util.concatenate(boundary_meshes)




def create_road_network(roads):
    """Merge intersecting roads at the same elevation into connected networks."""

    if not roads:
        return []

    asphalt_color = [65, 65, 65, 255]
    road_edge_color = [95, 95, 95, 255]

    # Group roads by elevation.
    # Different input colors should not prevent road connections.
    road_groups = {}

    for road in roads:
        height = road["width_height"]
        road_groups.setdefault(height, []).append(road)

    road_networks = []

    for height, group in road_groups.items():

        # Collect valid road polygons.
        road_polygons = []

        for road in group:
            polygon = road["polygon"]

            if not polygon.is_valid:
                polygon = polygon.buffer(0)

            if not polygon.is_empty:
                road_polygons.append(polygon)

        if not road_polygons:
            continue

        # Merge intersecting and touching road polygons.
        merged_polygon = unary_union(road_polygons)

        # Separate disconnected road components.
        if isinstance(merged_polygon, Polygon):
            polygons = [merged_polygon]

        elif isinstance(merged_polygon, MultiPolygon):
            polygons = list(merged_polygon.geoms)

        else:
            continue

        road_names = "_".join(
            road["road_id"] for road in group
        )

        for index, polygon in enumerate(polygons, start=1):

            mesh = create_colored_mesh(
                polygon,
                height,
                asphalt_color
            )

            # Apply lighter color to vertical road edges.
            face_colors = mesh.visual.face_colors.copy()

            for face_index, normal in enumerate(mesh.face_normals):
                if abs(normal[2]) < 0.9:
                    face_colors[face_index] = road_edge_color

            mesh.visual.face_colors = face_colors

            mesh.metadata["material_type"] = "asphalt"
            mesh.metadata["road_ids"] = [
                road["road_id"] for road in group
            ]
            mesh.metadata["connected_component"] = index

            road_networks.append({
                "name": f"ROAD_NETWORK_{road_names}_{index}",
                "mesh": mesh
            })

    return road_networks




def generate_3d_layout(layout_data):
    """Generate a complete 3D layout containing plots and roads."""

    scene = trimesh.Scene()

    # Generate individual plots and their boundaries
    for plot in layout_data["plots"]:

        mesh = create_colored_mesh(
            plot["polygon"],
            plot["height"],
            plot["color"]
        )

        scene.add_geometry(
            mesh,
            geom_name=plot["plot_id"]
        )

        # Generate visible boundary lines
        boundary_mesh = create_plot_boundary(
            plot["polygon"],
            plot["height"]
        )

        scene.add_geometry(
            boundary_mesh,
            geom_name=f"{plot['plot_id']}_BOUNDARY"
        )

        print(
            f"Generated {plot['plot_id']} - "
            f"Area: {plot['polygon'].area} m2"
        )

        print(f"Generated boundary for {plot['plot_id']}")

    # Generate connected road networks
    road_networks = create_road_network(
        layout_data["roads"]
    )

    for road_network in road_networks:

        scene.add_geometry(
            road_network["mesh"],
            geom_name=road_network["name"]
        )

        print(
            f"Generated {road_network['name']}"
        )

    return scene



def export_layout(scene, output_file):
    """Export the complete 3D layout to GLB using Y-up coordinates."""

    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    # Copy the scene so the original Python geometry remains unchanged.
    export_scene = scene.copy()

    # Convert Z-up coordinates to glTF Y-up coordinates.
    rotation = trimesh.transformations.rotation_matrix(
        math.radians(-90),
        [1, 0, 0]
    )

    export_scene.apply_transform(rotation)

    export_scene.export(output_file, file_type="glb")

    print(f"\n3D layout exported successfully: {output_file}")


def generate_layout(input_file, output_file):
    """Complete layout generation workflow."""

    layout = load_layout_data(input_file)

    print("\nLANDGEN 3D - MULTI-PLOT GENERATION")
    print("----------------------------------")

    print(f"Layout ID: {layout['layout_id']}")
    print(f"Total plots: {len(layout['plots'])}")
    print(f"Total roads: {len(layout['roads'])}")

    scene = generate_3d_layout(layout)

    export_layout(scene, output_file)

    print("\nMULTI-PLOT GENERATION COMPLETED!")

    return scene
