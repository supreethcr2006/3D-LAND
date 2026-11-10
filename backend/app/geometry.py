import math
from collections.abc import Sequence

from shapely.geometry import Polygon
from shapely.validation import explain_validity

from app.coordinate_conversion import convert_geographic_to_local


def validate_boundary(
    coordinates: Sequence[Sequence[float]],
) -> dict[str, float | list[float] | str | list[list[float]]]:

    try:
        points = list(coordinates)

        if len(points) < 4:
            raise ValueError(
                "A boundary must contain at least four coordinate pairs."
            )

        normalized_points = []

        for point in points:
            if len(point) != 2:
                raise ValueError(
                    "Each boundary coordinate must contain exactly two values."
                )

            x, y = float(point[0]), float(point[1])

            if not math.isfinite(x) or not math.isfinite(y):
                raise ValueError(
                    "Boundary coordinates must be finite numbers."
                )

            normalized_points.append((x, y))

        geographic_polygon = Polygon(normalized_points)

    except ValueError:
        raise
    except (IndexError, OverflowError, TypeError) as error:
        raise ValueError("Malformed boundary coordinates.") from error

    if geographic_polygon.is_empty:
        raise ValueError("Boundary polygon must not be empty.")

    if not geographic_polygon.is_valid:
        raise ValueError(
            f"Invalid boundary polygon: {explain_validity(geographic_polygon)}"
        )

    if geographic_polygon.area <= 0:
        raise ValueError("Boundary polygon must have positive area.")

    # Convert geographic coordinates into local metres.
    converted = convert_geographic_to_local(normalized_points)

    area = converted["area"]
    perimeter = converted["perimeter"]
    bounding_box = converted["bounds"]
    local_coordinates = converted["coordinates"]

    if not all(
        math.isfinite(value)
        for value in [area, perimeter, *bounding_box]
    ):
        raise ValueError("Boundary measurements must be finite numbers.")

    return {
    "area": area,
    "perimeter": perimeter,
    "bounding_box": bounding_box,
    "coordinate_system": "local_meters",
    "units": "meters",
    "local_coordinates": local_coordinates,
    "boundary": local_coordinates,
}
