
import json
from math import isfinite
from shapely.geometry import Polygon, box, mapping
from shapely.ops import unary_union


def _validated_land(boundary: list[tuple[float, float]]) -> Polygon:
    try:
        points = list(boundary)
    except TypeError as error:
        raise ValueError("Invalid land boundary: expected coordinate pairs.") from error

    if len(points) < 4:
        raise ValueError("Boundary must contain at least four points.")

    normalized_points = []
    for point in points:
        try:
            point_length = len(point)
        except TypeError as error:
            raise ValueError(
                "Invalid land boundary: each point must contain two numeric coordinates."
            ) from error
        if point_length != 2:
            raise ValueError(
                "Invalid land boundary: each point must contain two coordinates."
            )
        try:
            x, y = float(point[0]), float(point[1])
        except (IndexError, TypeError, ValueError, OverflowError) as error:
            raise ValueError(
                "Invalid land boundary: coordinates must be numeric."
            ) from error

        if not isfinite(x) or not isfinite(y):
            raise ValueError("Invalid land boundary: coordinates must be finite.")
        normalized_points.append((x, y))

    vertices = (
        normalized_points[:-1]
        if normalized_points[0] == normalized_points[-1]
        else normalized_points
    )
    if len(set(vertices)) != len(vertices):
        raise ValueError("Invalid land boundary: duplicate points are not allowed.")

    try:
        land = Polygon(normalized_points)
    except (TypeError, ValueError, IndexError, OverflowError) as error:
        raise ValueError("Invalid land boundary geometry.") from error

    if land.is_empty or not land.is_valid:
        raise ValueError("Invalid land boundary.")
    if land.area <= 0:
        raise ValueError("Land area must be greater than zero.")
    return land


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

    land = _validated_land(boundary)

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

    land = _validated_land(boundary)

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

    land = _validated_land(boundary)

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

    candidates = []
    for orientation, candidate in (("normal", normal), ("rotated", rotated)):
        validation = validate_subdivision(
            boundary,
            candidate["plots"],
            candidate["plot_width"],
            candidate["plot_length"],
        )
        total_plot_area = validation["total_plot_area"]
        unused_area = max(0.0, candidate["land_area"] - total_plot_area)
        utilization = (
            total_plot_area / candidate["land_area"] * 100
            if candidate["land_area"]
            else 0.0
        )
        score = (
            validation["is_valid"],
            candidate["total_plots"],
            utilization,
            -unused_area,
        )
        candidates.append((score, orientation, candidate, validation, utilization))

    _, orientation, best, validation, utilization = max(
        candidates, key=lambda item: item[0]
    )
    best["orientation"] = orientation
    best["total_plot_area"] = float(validation["total_plot_area"])
    best["unused_area"] = float(
        max(0.0, best["land_area"] - validation["total_plot_area"])
    )
    best["utilization_percentage"] = float(utilization)
    best["optimization_metrics"] = {
        "normal": {
            "total_plots": normal["total_plots"],
            "total_plot_area": float(
                validate_subdivision(
                    boundary, normal["plots"], normal["plot_width"], normal["plot_length"]
                )["total_plot_area"]
            ),
        },
        "rotated": {
            "total_plots": rotated["total_plots"],
            "total_plot_area": float(
                validate_subdivision(
                    boundary,
                    rotated["plots"],
                    rotated["plot_width"],
                    rotated["plot_length"],
                )["total_plot_area"]
            ),
        },
        "selected_orientation": orientation,
        "selected_layout_valid": validation["is_valid"],
        "selected_unused_area": best["unused_area"],
        "selected_utilization_percentage": best["utilization_percentage"],
    }
    return best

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

    land = _validated_land(boundary)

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


def subdivide_land_with_roads_and_setbacks(
    boundary: list[tuple[float, float]],
    plot_width: float,
    plot_length: float,
    road_width: float,
    setback_distance: float,
    open_space_percentage: float = 0.0,
    preferred_orientation: str = "auto",
) -> dict:
    """Generate non-overlapping rectangular plots in the available land."""
    plot_width, plot_length = _validated_dimensions(plot_width, plot_length)

    land = _validated_land(boundary)
    layout = plan_roads_and_setbacks(boundary, road_width, setback_distance)
    available_geometry = layout["available_geometry"]

    if not isfinite(open_space_percentage):
        raise ValueError("Open-space percentage must be finite.")
    if open_space_percentage < 0 or open_space_percentage > 100:
        raise ValueError("Open-space percentage must be between 0 and 100.")
    if preferred_orientation not in {"auto", "normal", "rotated"}:
        raise ValueError("Preferred orientation must be auto, normal, or rotated.")

    park_geometry = Polygon()
    park_area = 0.0
    if open_space_percentage > 0 and not available_geometry.is_empty:
        target_park_area = available_geometry.area * open_space_percentage / 100.0
        min_x, min_y, max_x, max_y = available_geometry.bounds
        height = max_y - min_y
        if height > 0:
            reserve_width = min(max_x - min_x, target_park_area / height)
            park_candidate = box(
                min_x,
                min_y,
                min_x + reserve_width,
                max_y,
            ).intersection(available_geometry)
            if not park_candidate.is_empty:
                park_geometry = park_candidate
                park_area = float(park_candidate.area)

        available = available_geometry.difference(park_geometry)
    else:
        available = available_geometry

    def generate_plots(width: float, length: float) -> list[tuple[Polygon, dict]]:
        if available.is_empty:
            return []

        min_x, min_y, max_x, max_y = available.bounds
        columns = int((max_x - min_x + 1e-9) // width)
        rows = int((max_y - min_y + 1e-9) // length)
        plots = []

        for row in range(rows):
            for column in range(columns):
                x1 = min_x + column * width
                y1 = min_y + row * length
                candidate = box(x1, y1, x1 + width, y1 + length)
                if not available.covers(candidate):
                    continue

                plot_id = f"PLOT_{len(plots) + 1:03d}"
                coordinates = [
                    [float(x), float(y)]
                    for x, y in list(candidate.exterior.coords)[:-1]
                ]
                plots.append(
                    (
                        candidate,
                        {
                            "plot_id": plot_id,
                            "width": float(width),
                            "length": float(length),
                            "area": float(candidate.area),
                            "perimeter": float(candidate.length),
                            "boundary": coordinates,
                        },
                    )
                )
        return plots

    normal_plots = generate_plots(plot_width, plot_length)
    rotated_plots = generate_plots(plot_length, plot_width)
    if preferred_orientation == "normal":
        selected_plots = normal_plots
        orientation = "normal"
        selected_width, selected_length = plot_width, plot_length
    elif preferred_orientation == "rotated":
        selected_plots = rotated_plots
        orientation = "rotated"
        selected_width, selected_length = plot_length, plot_width
    elif len(rotated_plots) > len(normal_plots):
        selected_plots = rotated_plots
        orientation = "rotated"
        selected_width, selected_length = plot_length, plot_width
    else:
        selected_plots = normal_plots
        orientation = "normal"
        selected_width, selected_length = plot_width, plot_length

    plot_geometries = [geometry for geometry, _ in selected_plots]
    plots = [plot for _, plot in selected_plots]
    occupied_area = (
        float(unary_union(plot_geometries).area) if plot_geometries else 0.0
    )
    normal_area = float(sum(geometry.area for geometry, _ in normal_plots))
    rotated_area = float(sum(geometry.area for geometry, _ in rotated_plots))
    setback_only = land.difference(land.buffer(-setback_distance)).difference(
        layout["road_geometry"]
    )
    total_plot_area = float(sum(plot.area for plot in plot_geometries))
    unused_area = float(available.area - occupied_area)

    return {
        "land_area": float(land.area),
        "road_width": float(road_width),
        "road_area": layout["road_area"],
        "setback_distance": float(setback_distance),
        "setback_only_area": float(setback_only.area),
        "open_space_percentage": float(open_space_percentage),
        "park_area": park_area,
        "park_geometry": park_geometry,
        "setback_buildable_area": layout["buildable_area"],
        "buildable_area": float(available.area),
        "available_plot_area": float(available.area),
        "total_plots": len(plots),
        "total_plot_area": total_plot_area,
        "unused_area": unused_area,
        "remaining_area": unused_area,
        "utilization_percentage": (
            float(total_plot_area / land.area * 100) if land.area else 0.0
        ),
        "buildable_utilization_percentage": (
            float(total_plot_area / available.area * 100)
            if available.area
            else 0.0
        ),
        "plot_width": float(selected_width),
        "plot_length": float(selected_length),
        "requested_plot_width": float(plot_width),
        "requested_plot_length": float(plot_length),
        "orientation": orientation,
        "optimization_metrics": {
            "normal_plot_count": len(normal_plots),
            "rotated_plot_count": len(rotated_plots),
            "normal_plot_area": normal_area,
            "rotated_plot_area": rotated_area,
            "normal_unused_buildable_area": float(available.area - normal_area),
            "rotated_unused_buildable_area": float(available.area - rotated_area),
            "normal_land_utilization_percentage": (
                float(normal_area / land.area * 100) if land.area else 0.0
            ),
            "rotated_land_utilization_percentage": (
                float(rotated_area / land.area * 100) if land.area else 0.0
            ),
            "selected_orientation": orientation,
            "selected_plot_count": len(plots),
            "selected_total_plot_area": total_plot_area,
            "selected_unused_area": unused_area,
            "selected_utilization_percentage": (
                float(total_plot_area / land.area * 100) if land.area else 0.0
            ),
            "selected_layout_valid": True,
            "selection_scope": "normal_or_90_degree_rotation",
        },
        "plots": plots,
        "road_geometry": layout["road_geometry"],
        "available_geometry": available,
    }


def _validated_dimensions(width: float, length: float) -> tuple[float, float]:
    try:
        width = float(width)
        length = float(length)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("Plot dimensions must be finite numbers.") from error
    if not isfinite(width) or not isfinite(length):
        raise ValueError("Plot dimensions must be finite numbers.")
    if width <= 0 or length <= 0:
        raise ValueError("Plot dimensions must be greater than zero.")
    return width, length


def _geometry_to_json(geometry) -> dict:
    """Convert a Shapely geometry to JSON-compatible GeoJSON coordinates."""
    geometry_mapping = mapping(geometry)

    def to_lists(value):
        if isinstance(value, (tuple, list)):
            return [to_lists(item) for item in value]
        return float(value)

    if geometry_mapping["type"] == "GeometryCollection":
        return {
            "type": "GeometryCollection",
            "geometries": [
                _geometry_to_json(item) for item in geometry.geoms
            ],
        }
    return {
        "type": geometry_mapping["type"],
        "coordinates": to_lists(geometry_mapping["coordinates"]),
    }


def regenerate_land_layout(
    boundary: list[tuple[float, float]],
    plot_width: float,
    plot_length: float,
    road_width: float,
    setback_distance: float,
    land_id: str | None = None,
    open_space_percentage: float = 0.0,
    preferred_orientation: str = "auto",
    extrusion_height: float = 0.5,
    building_height: float | None = None,
) -> dict:
    """Regenerate and validate a complete layout from the original boundary."""
    plot_width, plot_length = _validated_dimensions(plot_width, plot_length)
    if not isfinite(extrusion_height) or extrusion_height <= 0:
        raise ValueError("Extrusion height must be a positive finite number.")
    if building_height is not None and (
        not isfinite(building_height) or building_height <= 0
    ):
        raise ValueError("Building height must be a positive finite number.")
    land = _validated_land(boundary)
    layout = subdivide_land_with_roads_and_setbacks(
        boundary,
        plot_width,
        plot_length,
        road_width,
        setback_distance,
        open_space_percentage,
        preferred_orientation,
    )

    validation_errors = []
    seen_ids = set()
    polygons = []
    available = layout["available_geometry"]
    road = layout["road_geometry"]

    for plot_data in layout["plots"]:
        plot_id = plot_data["plot_id"]
        if plot_id in seen_ids:
            validation_errors.append(f"Duplicate plot ID: {plot_id}")
        seen_ids.add(plot_id)
        plot = Polygon(plot_data["boundary"])
        if plot.is_empty or not plot.is_valid or plot.area <= 0:
            validation_errors.append(f"{plot_id}: Invalid plot geometry.")
            continue
        if not available.covers(plot):
            validation_errors.append(
                f"{plot_id}: Plot extends outside the available geometry."
            )
        if plot.intersection(road).area > 1e-8:
            validation_errors.append(f"{plot_id}: Plot overlaps the road.")
        if abs(plot.area - plot_data["area"]) > 1e-8:
            validation_errors.append(f"{plot_id}: Incorrect reported area.")
        if abs(plot.length - plot_data["perimeter"]) > 1e-8:
            validation_errors.append(f"{plot_id}: Incorrect reported perimeter.")
        bounds = plot.bounds
        if (
            abs((bounds[2] - bounds[0]) - plot_data["width"]) > 1e-8
            or abs((bounds[3] - bounds[1]) - plot_data["length"]) > 1e-8
        ):
            validation_errors.append(f"{plot_id}: Incorrect reported dimensions.")
        polygons.append((plot_id, plot))

    for index, (first_id, first) in enumerate(polygons):
        for second_id, second in polygons[index + 1 :]:
            if first.intersection(second).area > 1e-8:
                validation_errors.append(f"{first_id} overlaps {second_id}.")

    if abs(layout["land_area"] - land.area) > 1e-8:
        validation_errors.append("Reported land area does not match the boundary.")

    layout["land_id"] = land_id
    layout["extrusion_height"] = float(extrusion_height)
    layout["building_height"] = (
        float(building_height) if building_height is not None else None
    )
    layout["recommendation"] = {
        "method": "rule_based",
        "orientation": layout["orientation"],
        "score": float(layout["utilization_percentage"]),
        "reason": "Selected the orientation with the higher plot count and valid geometry.",
    }
    layout["validation"] = {
        "is_valid": not validation_errors,
        "total_plots_checked": len(polygons),
        "errors": validation_errors,
    }
    if validation_errors:
        raise RuntimeError(
            "Generated land layout failed validation: "
            + "; ".join(validation_errors)
        )
    return layout


def export_land_layout_json(
    boundary: list[tuple[float, float]],
    layout: dict,
    land_id: str | None = None,
) -> str:
    """Serialize a road-aware layout in a graphics-consumable JSON contract."""
    land = _validated_land(boundary)
    road = layout["road_geometry"]
    available = layout["available_geometry"]
    setback_zone = land.difference(land.buffer(-layout["setback_distance"]))
    setback_only = setback_zone.difference(road)
    land_boundary = [
        [float(x), float(y)] for x, y in land.exterior.coords
    ]

    payload = {
        "schema_version": "1.0",
        "land_id": land_id or layout.get("land_id") or "UNKNOWN",
        "coordinate_system": "local_meters",
        "coordinate_order": "x_y",
        "units": "meters",
        "land_boundary": land_boundary,
        "boundary": land_boundary,
        "land_area": float(land.area),
        "perimeter": float(land.length),
        "road": {
            "width": float(layout["road_width"]),
            "area": float(road.area),
            "geometry": _geometry_to_json(road),
        },
        "setbacks": {
            "distance": float(layout["setback_distance"]),
            "area": float(setback_only.area),
            "geometry": _geometry_to_json(setback_only),
            "full_setback_zone_geometry": _geometry_to_json(setback_zone),
        },
        "common_areas": [
            {
                "common_area_id": "PARK_001",
                "type": "park",
                "area": float(layout["park_area"]),
                "geometry": _geometry_to_json(layout["park_geometry"]),
            }
        ] if layout["park_area"] > 0 else [],
        "total_common_area": float(layout["park_area"]),
        "buildable_area": float(available.area),
        "buildable_geometry": _geometry_to_json(available),
        "extrusion_height": float(layout["extrusion_height"]),
        "building_height": layout["building_height"],
        "plots": [
            {
                "plot_id": plot["plot_id"],
                "width": float(plot["width"]),
                "length": float(plot["length"]),
                "area": float(plot["area"]),
                "perimeter": float(plot["perimeter"]),
                "boundary": [
                    [float(x), float(y)] for x, y in plot["boundary"]
                ],
            }
            for plot in layout["plots"]
        ],
        "total_plots": int(layout["total_plots"]),
        "total_plot_area": float(layout["total_plot_area"]),
        "unused_area": float(layout["unused_area"]),
        "utilization_percentage": float(layout["utilization_percentage"]),
        "buildable_utilization_percentage": float(
            layout["buildable_utilization_percentage"]
        ),
        "selected_orientation": layout["orientation"],
        "optimization_metrics": layout["optimization_metrics"],
        "recommendation": layout["recommendation"],
        "validation": layout["validation"],
        "area_accounting": (
            "land_area = road_area + setback_only_area + total_common_area + buildable_area; "
            "buildable_area = total_plot_area + unused_area"
        ),
    }
    return json.dumps(payload, allow_nan=False, separators=(",", ":"))
