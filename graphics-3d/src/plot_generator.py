
import json
from pathlib import Path
import math

import trimesh
from shapely.geometry import Polygon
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

        validated_roads.append({
            "road_id": road.get("road_id", "ROAD"),
            "polygon": polygon,
            "width_height": float(road.get("height", 0.08)),
            "color": road.get("color", [100, 100, 100, 255])
        })

    return {
        "layout_id": data.get("layout_id", "LAYOUT_001"),
        "plots": validated_plots,
        "roads": validated_roads
    }


def create_colored_mesh(polygon, height, color):
    """Extrude a polygon without changing its XY position."""

    if height <= 0:
        raise ValueError("Extrusion height must be positive.")

    mesh = trimesh.creation.extrude_polygon(
        polygon,
        height=height
    )

    face_colors = []

    for normal in mesh.face_normals:
        if normal[2] > 0.9:
            face_colors.append(color)
        elif normal[2] < -0.9:
            face_colors.append([90, 90, 90, 255])
        else:
            face_colors.append([120, 100, 75, 255])

    mesh.visual.face_colors = face_colors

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

    # Generate roads
    for road in layout_data["roads"]:

        mesh = create_colored_mesh(
            road["polygon"],
            road["width_height"],
            road["color"]
        )

        scene.add_geometry(
            mesh,
            geom_name=road["road_id"]
        )

        print(f"Generated {road['road_id']}")

    return scene


def export_layout(scene, output_file):
    """Export the complete 3D layout to GLB."""

    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    scene.export(output_file, file_type="glb")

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
