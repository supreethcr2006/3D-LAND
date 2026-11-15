
from math import isfinite
from shapely.geometry import Polygon, box
from shapely.ops import unary_union


def subdivide_rectangular_land(
    boundary: list[tuple[float, float]],
    plot_width: float,
    plot_length: float,
) -> dict:
    """
    Divide an axis-aligned rectangular land boundary
    into complete rectangular plots.

    Coordinates and dimensions must be in metres.
    """

    # Validate requested plot dimensions
    if not isfinite(plot_width) or not isfinite(plot_length):
        raise ValueError("Plot dimensions must be finite numbers.")

    if plot_width <= 0 or plot_length <= 0:
        raise ValueError("Plot dimensions must be greater than zero.")

    # Validate land boundary
    if len(boundary) < 4:
        raise ValueError("Boundary must contain at least four points.")

    land = Polygon(boundary)

    if land.is_empty or not land.is_valid:
        raise ValueError("Invalid land boundary.")

    if land.area <= 0:
        raise ValueError("Land area must be greater than zero.")

    # This first algorithm supports axis-aligned rectangles only
    min_x, min_y, max_x, max_y = land.bounds
    bounding_rectangle = box(min_x, min_y, max_x, max_y)

    if not land.equals(bounding_rectangle):
        raise ValueError(
            "This algorithm currently supports axis-aligned "
            "rectangular land only."
        )

    land_width = max_x - min_x
    land_length = max_y - min_y

    # Calculate how many complete plots fit
    columns = int(land_width // plot_width)
    rows = int(land_length // plot_length)

    plots = []
    plot_polygons = []

    for row in range(rows):
        for column in range(columns):

            x1 = min_x + column * plot_width
            y1 = min_y + row * plot_length

            x2 = x1 + plot_width
            y2 = y1 + plot_length

            plot = box(x1, y1, x2, y2)

            plot_id = f"PLOT_{len(plots) + 1:03d}"

            coordinates = [
                [float(x), float(y)]
                for x, y in list(plot.exterior.coords)[:-1]
            ]

            plots.append({
                "plot_id": plot_id,
                "width": float(plot_width),
                "length": float(plot_length),
                "area": float(plot.area),
                "perimeter": float(plot.length),
                "boundary": coordinates,
            })

            plot_polygons.append(plot)

    # Calculate remaining unused land
    if plot_polygons:
        occupied_area = unary_union(plot_polygons)
        remaining_geometry = land.difference(occupied_area)
        remaining_area = float(remaining_geometry.area)
    else:
        remaining_area = float(land.area)

    return {
        "land_area": float(land.area),
        "land_width": float(land_width),
        "land_length": float(land_length),
        "plot_width": float(plot_width),
        "plot_length": float(plot_length),
        "total_plots": len(plots),
        "plots": plots,
        "remaining_area": remaining_area,
    }

def subdivide_irregular_land(
    boundary: list[tuple[float, float]],
    plot_width: float,
    plot_length: float,
) -> dict:
    """
    Divide irregular land into complete rectangular plots.

    Only plots fully contained inside the land boundary
    will be generated. Coordinates and dimensions are in metres.
    """

    # Validate plot dimensions
    if not isfinite(plot_width) or not isfinite(plot_length):
        raise ValueError("Plot dimensions must be finite numbers.")

    if plot_width <= 0 or plot_length <= 0:
        raise ValueError("Plot dimensions must be greater than zero.")

    # Validate boundary
    if len(boundary) < 4:
        raise ValueError("Boundary must contain at least four points.")

    land = Polygon(boundary)

    if land.is_empty or not land.is_valid:
        raise ValueError("Invalid land boundary.")

    if land.area <= 0:
        raise ValueError("Land area must be greater than zero.")

    # Get land bounding box
    min_x, min_y, max_x, max_y = land.bounds

    land_width = max_x - min_x
    land_length = max_y - min_y

    plots = []
    plot_polygons = []

    # Generate candidate rectangular plots
    columns = int((land_width + 1e-9) // plot_width)
    rows = int((land_length + 1e-9) // plot_length)

    for row in range(rows):
        for column in range(columns):

            x1 = min_x + column * plot_width
            y1 = min_y + row * plot_length

            x2 = x1 + plot_width
            y2 = y1 + plot_length

            candidate_plot = box(x1, y1, x2, y2)

            # Accept only complete plots inside the land
            if land.covers(candidate_plot):

                plot_id = f"PLOT_{len(plots) + 1:03d}"

                coordinates = [
                    [float(x), float(y)]
                    for x, y in list(candidate_plot.exterior.coords)[:-1]
                ]

                plots.append({
                    "plot_id": plot_id,
                    "width": float(plot_width),
                    "length": float(plot_length),
                    "area": float(candidate_plot.area),
                    "perimeter": float(candidate_plot.length),
                    "boundary": coordinates,
                })

                plot_polygons.append(candidate_plot)

    # Calculate remaining land area
    if plot_polygons:
        occupied_area = unary_union(plot_polygons)
        remaining_geometry = land.difference(occupied_area)
        remaining_area = float(remaining_geometry.area)
    else:
        remaining_area = float(land.area)

    return {
        "land_area": float(land.area),
        "land_width": float(land_width),
        "land_length": float(land_length),
        "plot_width": float(plot_width),
        "plot_length": float(plot_length),
        "total_plots": len(plots),
        "plots": plots,
        "remaining_area": remaining_area,
    }

def validate_subdivision(
    boundary: list[tuple[float, float]],
    plots: list[dict],
    expected_width: float,
    expected_length: float,
) -> dict:
    """
    Validate generated plots against the original land boundary.
    Checks containment, dimensions, unique IDs and overlaps.
    """

    if not isfinite(expected_width) or not isfinite(expected_length):
        raise ValueError("Expected dimensions must be finite.")

    if expected_width <= 0 or expected_length <= 0:
        raise ValueError("Expected dimensions must be greater than zero.")

    land = Polygon(boundary)

    if land.is_empty or not land.is_valid or land.area <= 0:
        raise ValueError("Invalid land boundary.")

    plot_polygons = []
    plot_ids = []
    errors = []

    for plot_data in plots:
        plot_id = plot_data.get("plot_id")

        if not plot_id:
            errors.append("A plot is missing its ID.")
            continue

        if plot_id in plot_ids:
            errors.append(f"Duplicate plot ID: {plot_id}")
            continue

        plot_ids.append(plot_id)

        try:
            plot = Polygon(plot_data["boundary"])
        except (KeyError, TypeError, ValueError):
            errors.append(f"{plot_id}: Invalid boundary data.")
            continue

        if plot.is_empty or not plot.is_valid or plot.area <= 0:
            errors.append(f"{plot_id}: Invalid plot geometry.")
            continue

        if not land.covers(plot):
            errors.append(f"{plot_id}: Plot extends outside the land.")

        if abs(plot_data.get("width", 0) - expected_width) > 1e-6:
            errors.append(f"{plot_id}: Incorrect width.")

        if abs(plot_data.get("length", 0) - expected_length) > 1e-6:
            errors.append(f"{plot_id}: Incorrect length.")

        plot_polygons.append((plot_id, plot))

    # Detect overlapping plot interiors
    for i in range(len(plot_polygons)):
        for j in range(i + 1, len(plot_polygons)):
            id_a, plot_a = plot_polygons[i]
            id_b, plot_b = plot_polygons[j]

            if plot_a.intersection(plot_b).area > 1e-8:
                errors.append(f"{id_a} overlaps {id_b}.")

    total_plot_area = sum(plot.area for _, plot in plot_polygons)

    if total_plot_area > land.area + 1e-6:
        errors.append("Total plot area exceeds land area.")

    return {
        "is_valid": len(errors) == 0,
        "total_plots_checked": len(plot_polygons),
        "total_plot_area": float(total_plot_area),
        "land_area": float(land.area),
        "errors": errors,
    }

def subdivide_land_optimized(
    boundary: list[tuple[float, float]],
    plot_width: float,
    plot_length: float,
) -> dict:
    """
    Compare normal and rotated plot orientations.
    Select the orientation that generates more complete plots.
    """

    normal = subdivide_irregular_land(
        boundary, plot_width, plot_length
    )

    rotated = subdivide_irregular_land(
        boundary, plot_length, plot_width
    )

    if rotated["total_plots"] > normal["total_plots"]:
        best = rotated
        orientation = "rotated"
    else:
        best = normal
        orientation = "normal"

    land_area = best["land_area"]

    utilization = (
        (land_area - best["remaining_area"]) / land_area * 100
        if land_area > 0 else 0
    )

    best["orientation"] = orientation
    best["utilization_percentage"] = float(utilization)

    return best

def plan_roads_and_setbacks(
    boundary: list[tuple[float, float]],
    road_width: float,
    setback_distance: float,
) -> dict:
    """
    Calculate an internal road corridor and buildable land
    after applying a setback from the land boundary.

    The road is a horizontal strip through the centre of
    the land's bounding box. This is an initial layout model.
    """

    if not isfinite(road_width) or not isfinite(setback_distance):
        raise ValueError("Road width and setback must be finite.")

    if road_width <= 0:
        raise ValueError("Road width must be greater than zero.")

    if setback_distance < 0:
        raise ValueError("Setback cannot be negative.")

    land = Polygon(boundary)

    if land.is_empty or not land.is_valid or land.area <= 0:
        raise ValueError("Invalid land boundary.")

    min_x, min_y, max_x, max_y = land.bounds

    # Apply setback inside the original land boundary
    buildable_land = land.buffer(-setback_distance)

    if buildable_land.is_empty:
        raise ValueError("Setback leaves no buildable land.")

    # Create a horizontal road through the bounding-box centre
    centre_y = (min_y + max_y) / 2

    road = box(
        min_x,
        centre_y - road_width / 2,
        max_x,
        centre_y + road_width / 2,
    ).intersection(land)

    road_area = float(road.area)

    # Remove road area from buildable land
    available_land = buildable_land.difference(road)

    return {
        "land_area": float(land.area),
        "road_width": float(road_width),
        "road_area": road_area,
        "setback_distance": float(setback_distance),
        "buildable_area": float(buildable_land.area),
        "available_plot_area": float(available_land.area),
        "road_geometry": road,
        "available_geometry": available_land,
    }

def plan_roads_and_setbacks(
    boundary: list[tuple[float, float]],
    road_width: float,
    setback_distance: float,
) -> dict:
    """Calculate a basic internal road and setback layout."""

    if not isfinite(road_width) or not isfinite(setback_distance):
        raise ValueError("Road width and setback must be finite.")

    if road_width <= 0:
        raise ValueError("Road width must be greater than zero.")

    if setback_distance < 0:
        raise ValueError("Setback cannot be negative.")

    if len(boundary) < 4:
        raise ValueError("Boundary must contain at least four points.")

    land = Polygon(boundary)

    if land.is_empty or not land.is_valid or land.area <= 0:
        raise ValueError("Invalid land boundary.")

    min_x, min_y, max_x, max_y = land.bounds

    # Apply setback inside the land boundary
    buildable_land = land.buffer(-setback_distance)

    if buildable_land.is_empty:
        raise ValueError("Setback leaves no buildable land.")

    # Create a horizontal road through the land centre
    centre_y = (min_y + max_y) / 2

    road = box(
        min_x,
        centre_y - road_width / 2,
        max_x,
        centre_y + road_width / 2,
    ).intersection(land)

    # Remove road from the buildable area
    available_land = buildable_land.difference(road)

    return {
        "land_area": float(land.area),
        "road_width": float(road_width),
        "road_area": float(road.area),
        "setback_distance": float(setback_distance),
        "buildable_area": float(buildable_land.area),
        "available_plot_area": float(available_land.area),
        "road_geometry": road,
        "available_geometry": available_land,
    }



