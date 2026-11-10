
from pyproj import CRS, Transformer
from shapely.geometry import Polygon


def convert_geographic_to_local(
    coordinates: list[tuple[float, float]],
) -> dict:
    """
    Convert EPSG:4326 longitude/latitude coordinates
    into local metre-based coordinates.

    Uses a local Azimuthal Equidistant projection
    centred on the land parcel.
    """

    if len(coordinates) < 4:
        raise ValueError("At least four boundary coordinates are required.")

    # Calculate the approximate centre of the land parcel.
    longitudes = [point[0] for point in coordinates]
    latitudes = [point[1] for point in coordinates]

    center_lon = sum(longitudes) / len(longitudes)
    center_lat = sum(latitudes) / len(latitudes)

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
    local_coordinates = [
        transformer.transform(lon, lat)
        for lon, lat in coordinates
    ]

    polygon = Polygon(local_coordinates)

    if polygon.is_empty or not polygon.is_valid or polygon.area <= 0:
        raise ValueError("Converted land boundary is invalid.")

    # Shift coordinates so the minimum X and Y start at zero.
    min_x, min_y, max_x, max_y = polygon.bounds

    shifted_coordinates = [
        (x - min_x, y - min_y)
        for x, y in local_coordinates
    ]

    local_polygon = Polygon(shifted_coordinates)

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
    }
