
import json
from pathlib import Path

from shapely.geometry import Polygon
from shapely.validation import explain_validity


def load_land_data(file_path):
    """
    Load land boundary data from a JSON file.
    """

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(
            f"Land data file not found: {file_path}"
        )

    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    if data.get("coordinate_system") != "local_meters":
        raise ValueError(
            "Expected coordinate_system: local_meters"
        )

    if data.get("units") != "meters":
        raise ValueError("Land coordinates must use meters.")

    boundary = data.get("boundary")

    if not isinstance(boundary, list) or len(boundary) < 4:
        raise ValueError("Boundary must contain at least 4 points.")

    try:
        points = [
            (float(point[0]), float(point[1]))
            for point in boundary
        ]
    except (TypeError, ValueError, IndexError):
        raise ValueError("Invalid boundary coordinate format.")

    polygon = Polygon(points)

    if polygon.is_empty:
        raise ValueError("Land boundary is empty.")

    if not polygon.is_valid:
        raise ValueError(
            f"Invalid land boundary: {explain_validity(polygon)}"
        )

    if polygon.area <= 0:
        raise ValueError("Land area must be greater than zero.")

    layout_polygon = polygon
    layout_boundary = data.get("land_boundary")
    if layout_boundary is not None:
        if not isinstance(layout_boundary, list) or len(layout_boundary) < 4:
            raise ValueError("Land boundary must contain at least 4 points.")
        try:
            layout_points = [
                (float(point[0]), float(point[1]))
                for point in layout_boundary
            ]
        except (TypeError, ValueError, IndexError):
            raise ValueError("Invalid land boundary coordinate format.")

        layout_polygon = Polygon(layout_points)
        if layout_polygon.is_empty or not layout_polygon.is_valid:
            raise ValueError("Invalid land boundary.")
        if layout_polygon.area <= 0:
            raise ValueError("Land area must be greater than zero.")

    return {
        "land_id": data.get("land_id", "UNKNOWN"),
        "name": data.get("name", "Land Parcel"),
        "coordinates": points,
        "polygon": polygon,
        "layout_polygon": layout_polygon,
        "area": polygon.area,
        "perimeter": polygon.length,
        "bounds": polygon.bounds,
        "plots": data.get("plots", []),
        "road": data.get("road"),
        "road_network": data.get("road_network"),
        "common_areas": data.get("common_areas", []),
        "setbacks": data.get("setbacks"),
        "extrusion_height": data.get("extrusion_height", 0.5),
        "building_height": data.get("building_height"),
    }
