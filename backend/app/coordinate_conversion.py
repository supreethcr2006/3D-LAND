
import math
from collections.abc import Sequence

from pyproj import CRS, Transformer
from shapely.geometry import Polygon
from shapely.validation import explain_validity


def convert_geographic_to_local(
    coordinates: Sequence[Sequence[float]],
) -> dict:
    """
    Convert EPSG:4326 longitude/latitude coordinates
    into local metre-based coordinates.

    Uses a local Azimuthal Equidistant projection
    centred on the land parcel.
    """

    points = []
    try:
        for point in coordinates:
            if len(point) != 2:
                raise ValueError("Each boundary coordinate must contain two values.")
            points.append((float(point[0]), float(point[1])))
    except (IndexError, OverflowError, TypeError, ValueError) as error:
        raise ValueError("Malformed boundary coordinates.") from error

    if len(points) < 4:
        raise ValueError("At least four boundary coordinates are required.")
    if any(not math.isfinite(value) for point in points for value in point):
        raise ValueError("Boundary coordinates must be finite numbers.")
    if any(not -180 <= longitude <= 180 for longitude, _ in points):
        raise ValueError("Longitude values must be between -180 and 180.")
    if any(not -90 <= latitude <= 90 for _, latitude in points):
        raise ValueError("Latitude values must be between -90 and 90.")
    if points[0] != points[-1]:
        raise ValueError("Boundary polygon ring must be closed.")
    if len(set(points[:-1])) < 3:
        raise ValueError("Boundary polygon must have at least three unique vertices.")
    if any(first == second for first, second in zip(points, points[1:])):
        raise ValueError(
            "Boundary polygon must not contain duplicate consecutive vertices."
        )
    longitudes = [longitude for longitude, _ in points]
    if max(longitudes) - min(longitudes) > 180:
        raise ValueError("Boundaries crossing the antimeridian are not supported.")

    geographic_polygon = Polygon(points)
    if geographic_polygon.is_empty or not geographic_polygon.is_valid:
        raise ValueError(
            f"Invalid boundary polygon: {explain_validity(geographic_polygon)}"
        )
    if geographic_polygon.area <= 0:
        raise ValueError("Boundary polygon must have positive area.")

    center_lon = float(geographic_polygon.centroid.x)
    center_lat = float(geographic_polygon.centroid.y)

    # Create a local projected coordinate system in metres.
    local_crs = CRS.from_proj4(
        f"+proj=aeqd +lat_0={center_lat} "
        f"+lon_0={center_lon} +datum=WGS84 +units=m +no_defs"
    )

    transformer = Transformer.from_crs(
        "EPSG:4326",
        local_crs,
        always_xy=True,
    )

    # Convert longitude/latitude into local X/Y metres.
    projected_coordinates = [
        transformer.transform(lon, lat)
        for lon, lat in points
    ]
    if any(
        not math.isfinite(value)
        for point in projected_coordinates
        for value in point
    ):
        raise ValueError("Converted boundary coordinates must be finite.")

    polygon = Polygon(projected_coordinates)

    if polygon.is_empty or not polygon.is_valid or polygon.area <= 0:
        raise ValueError("Converted land boundary is invalid.")

    # Shift coordinates so the minimum X and Y start at zero.
    min_x, min_y, max_x, max_y = polygon.bounds

    shifted_coordinates = [
        (x - min_x, y - min_y)
        for x, y in projected_coordinates
    ]

    local_polygon = Polygon(shifted_coordinates)
    if (
        local_polygon.is_empty
        or not local_polygon.is_valid
        or local_polygon.area <= 0
    ):
        raise ValueError("Translated local boundary is invalid.")

    return {
        "coordinate_system": "local_meters",
        "units": "meters",
        "coordinates": [
            [float(x), float(y)]
            for x, y in shifted_coordinates
        ],
        "area": float(local_polygon.area),
        "perimeter": float(local_polygon.length),
        "bounds": [
            float(value) for value in local_polygon.bounds
        ],
        "projection_metadata": {
            "method": "Azimuthal Equidistant",
            "source_crs": "EPSG:4326",
            "destination_crs": local_crs.to_string(),
            "center_longitude": center_lon,
            "center_latitude": center_lat,
            "local_units": "meters",
            "origin_translation": "minimum projected X and Y shifted to zero",
            "translation_offset_meters": [float(min_x), float(min_y)],
        },
    }
