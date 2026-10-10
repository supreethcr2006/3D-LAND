import math
from collections.abc import Sequence

from shapely.geometry import Polygon
from shapely.validation import explain_validity


def validate_boundary(coordinates: Sequence[Sequence[float]]) -> dict[str, float | list[float]]:
    try:
        points = list(coordinates)
        if len(points) < 4:
            raise ValueError("A boundary must contain at least four coordinate pairs.")

        normalized_points = []
        for point in points:
            if len(point) != 2:
                raise ValueError("Each boundary coordinate must contain exactly two values.")
            x, y = float(point[0]), float(point[1])
            if not math.isfinite(x) or not math.isfinite(y):
                raise ValueError("Boundary coordinates must be finite numbers.")
            normalized_points.append((x, y))
        polygon = Polygon(normalized_points)
    except ValueError:
        raise
    except (IndexError, OverflowError, TypeError) as error:
        raise ValueError("Malformed boundary coordinates.") from error

    if polygon.is_empty:
        raise ValueError("Boundary polygon must not be empty.")
    if not polygon.is_valid:
        raise ValueError(f"Invalid boundary polygon: {explain_validity(polygon)}")
    if polygon.area <= 0:
        raise ValueError("Boundary polygon must have positive area.")

    area = float(polygon.area)
    perimeter = float(polygon.length)
    bounding_box = [float(value) for value in polygon.bounds]
    if not all(math.isfinite(value) for value in [area, perimeter, *bounding_box]):
        raise ValueError("Boundary measurements must be finite numbers.")

    return {
        "area": area,
        "perimeter": perimeter,
        "bounding_box": bounding_box,
    }
