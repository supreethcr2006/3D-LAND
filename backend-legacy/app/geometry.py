from typing import Any

from shapely import is_valid_reason
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry


def validate_polygon(geometry: dict[str, Any]) -> dict[str, Any]:
    """Validate a GeoJSON Polygon in local metre coordinates and measure it."""
    if geometry.get("type") != "Polygon":
        raise ValueError("Geometry type must be 'Polygon'.")

    try:
        polygon: BaseGeometry = shape(geometry)
    except (TypeError, ValueError, KeyError) as exc:
        raise ValueError(f"Invalid polygon geometry: {exc}") from exc

    if polygon.is_empty:
        raise ValueError("Polygon geometry must not be empty.")
    if not polygon.is_valid:
        raise ValueError(f"Invalid polygon geometry: {is_valid_reason(polygon)}")
    if polygon.area <= 0:
        raise ValueError("Polygon must enclose a positive area.")

    min_x, min_y, max_x, max_y = polygon.bounds
    return {
        "valid": True,
        "area_sqm": float(polygon.area),
        "perimeter_m": float(polygon.length),
        "bounding_box": [float(min_x), float(min_y), float(max_x), float(max_y)],
    }