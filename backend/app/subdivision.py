
import json
from collections.abc import Sequence
from math import isfinite
from shapely.geometry import LineString, Polygon, box, mapping, shape
from shapely.ops import unary_union

from landgen_ml.recommendation import (
    recommend_orientation,
    score_candidate,
)
from app.planning_rules import (
    validate_configurable_constraints,
    validate_layout_against_rules,
)
from shapely.strtree import STRtree
from app.layout_json import validate_layout_json
from app.road_network import build_road_network, road_network_preferences


def _validated_land(
    boundary: Sequence[tuple[float | int, float | int]],
) -> Polygon:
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
    if not isfinite(land.area) or land.area <= 0:
        raise ValueError("Land area must be a finite positive number.")
    if not isfinite(land.length) or land.length <= 0:
        raise ValueError("Land perimeter must be a finite positive number.")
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

    expected_width, expected_length = _validated_dimensions(
        expected_width, expected_length
    )

    land = _validated_land(boundary)

    plot_polygons = []
    plot_ids = set()
    errors = []

    for plot_data in plots:
        if not isinstance(plot_data, dict):
            errors.append("A plot must be an object.")
            continue

        plot_id = plot_data.get("plot_id")

        if not plot_id:
            errors.append("A plot is missing its ID.")
            continue

        if plot_id in plot_ids:
            errors.append(f"Duplicate plot ID: {plot_id}")
            continue

        plot_ids.add(plot_id)

        try:
            plot = _validated_land(plot_data["boundary"])
        except (KeyError, TypeError, ValueError, OverflowError):
            errors.append(f"{plot_id}: Invalid boundary data.")
            continue

        if not land.covers(plot):
            errors.append(f"{plot_id}: Plot extends outside the land.")

        min_x, min_y, max_x, max_y = plot.bounds
        try:
            width = float(plot_data["width"])
            if not isfinite(width):
                raise ValueError
        except (KeyError, TypeError, ValueError, OverflowError):
            errors.append(f"{plot_id}: Missing or invalid width.")
        else:
            if (
                abs(width - expected_width) > 1e-6
                or abs(max_x - min_x - width) > 1e-6
                or abs(plot.area - expected_width * expected_length) > 1e-6
            ):
                errors.append(f"{plot_id}: Incorrect width.")

        try:
            length = float(plot_data["length"])
            if not isfinite(length):
                raise ValueError
        except (KeyError, TypeError, ValueError, OverflowError):
            errors.append(f"{plot_id}: Missing or invalid length.")
        else:
            if abs(length - expected_length) > 1e-6 or abs(
                max_y - min_y - length
            ) > 1e-6:
                errors.append(f"{plot_id}: Incorrect length.")

        try:
            reported_area = float(plot_data["area"])
            if not isfinite(reported_area):
                raise ValueError
        except (KeyError, TypeError, ValueError, OverflowError):
            errors.append(f"{plot_id}: Missing or invalid reported area.")
        else:
            if abs(reported_area - plot.area) > 1e-6:
                errors.append(f"{plot_id}: Incorrect reported area.")

        try:
            reported_perimeter = float(plot_data["perimeter"])
            if not isfinite(reported_perimeter):
                raise ValueError
        except (KeyError, TypeError, ValueError, OverflowError):
            errors.append(f"{plot_id}: Missing or invalid reported perimeter.")
        else:
            if abs(reported_perimeter - plot.length) > 1e-6:
                errors.append(f"{plot_id}: Incorrect reported perimeter.")

        if (
            abs(plot.area - expected_width * expected_length) > 1e-6
            or abs(
                plot.length - 2 * (expected_width + expected_length)
            ) > 1e-6
        ):
            errors.append(
                f"{plot_id}: Plot geometry does not match the expected dimensions."
            )

        plot_polygons.append((plot_id, plot))

    # Detect overlapping plot interiors
    if plot_polygons:
        tree = STRtree([polygon for _, polygon in plot_polygons])
        for i, (id_a, plot_a) in enumerate(plot_polygons):
            for match in tree.query(plot_a):
                j = int(match)
                if j <= i:
                    continue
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
    *,
    plot_width: float | None = None,
    plot_length: float | None = None,
    road_network_preference: str = "spine",
) -> dict:
    """Calculate a connected proposed road network and setback layout."""

    if not isfinite(road_width) or not isfinite(setback_distance):
        raise ValueError("Road width and setback must be finite.")

    if road_width <= 0:
        raise ValueError("Road width must be greater than zero.")

    if setback_distance < 0:
        raise ValueError("Setback cannot be negative.")

    land = _validated_land(boundary)

    buildable_land = land.buffer(-setback_distance)

    if buildable_land.is_empty:
        raise ValueError("Setback leaves no buildable land.")

    min_x, min_y, max_x, max_y = land.bounds
    short_extent = min(max_x - min_x, max_y - min_y)
    resolved_plot_width = plot_width or max(road_width, short_extent / 4)
    resolved_plot_length = plot_length or max(road_width, short_extent / 4)
    road_network = build_road_network(
        land,
        road_width,
        setback_distance,
        resolved_plot_width,
        resolved_plot_length,
        road_network_preference,
    )
    road = road_network["geometry"]

    available_land = buildable_land.difference(road)

    return {
        "land_area": float(land.area),
        "road_width": float(road_width),
        "road_area": float(road.area),
        "setback_distance": float(setback_distance),
        "buildable_area": float(buildable_land.area),
        "available_plot_area": float(available_land.area),
        "road_geometry": road,
        "road_network": road_network,
        "available_geometry": available_land,
    }


def _subdivide_single_road_network(
    boundary: Sequence[tuple[float | int, float | int]],
    plot_width: float,
    plot_length: float,
    road_width: float,
    setback_distance: float,
    open_space_percentage: float = 0.0,
    preferred_orientation: str = "auto",
    requested_plot_count: int | None = None,
    land_type: str | None = None,
    government_rule_set: str | None = None,
    planning_area: str | None = None,
    minimum_plot_count: int | None = None,
    maximum_plot_count: int | None = None,
    planning_constraints: dict | None = None,
    optimization_objective: str = "balanced_development",
    road_network_preference: str = "spine",
    candidate_limit: int | None = None,
) -> dict:
    """Generate one validated topology of non-overlapping accessible plots."""
    plot_width, plot_length = _validated_dimensions(plot_width, plot_length)

    land = _validated_land(boundary)
    layout = plan_roads_and_setbacks(
        boundary,
        road_width,
        setback_distance,
        plot_width=plot_width,
        plot_length=plot_length,
        road_network_preference=road_network_preference,
    )
    available_geometry = layout["available_geometry"]

    if not isfinite(open_space_percentage):
        raise ValueError("Open-space percentage must be finite.")
    if open_space_percentage < 0 or open_space_percentage > 100:
        raise ValueError("Open-space percentage must be between 0 and 100.")
    if preferred_orientation not in {"auto", "normal", "rotated"}:
        raise ValueError("Preferred orientation must be auto, normal, or rotated.")
    if optimization_objective not in {
        "balanced_development",
        "maximum_utilization",
        "green_development",
        "premium_residential",
    }:
        raise ValueError("Unsupported planning optimization objective.")
    for name, count in (
        ("minimum_plot_count", minimum_plot_count),
        ("maximum_plot_count", maximum_plot_count),
        ("requested_plot_count", requested_plot_count),
    ):
        if count is not None and (
            not isinstance(count, int) or isinstance(count, bool) or count < 1
        ):
            raise ValueError(f"{name} must be a positive integer.")
    if (
        minimum_plot_count is not None
        and maximum_plot_count is not None
        and minimum_plot_count > maximum_plot_count
    ):
        raise ValueError("minimum_plot_count must not exceed maximum_plot_count.")
    if planning_constraints is not None and not isinstance(planning_constraints, dict):
        raise ValueError("Planning constraints must be an object.")
    if planning_constraints:
        configured_minimum = planning_constraints.get("minimum_plot_count")
        configured_maximum = planning_constraints.get("maximum_plot_count")
        for name, count in (
            ("minimum_plot_count", configured_minimum),
            ("maximum_plot_count", configured_maximum),
        ):
            if count is not None and (
                not isinstance(count, int) or isinstance(count, bool) or count < 1
            ):
                raise ValueError(f"{name} must be a positive integer.")
        if (
            configured_minimum is not None
            and configured_maximum is not None
            and configured_minimum > configured_maximum
        ):
            raise ValueError(
                "minimum_plot_count must not exceed maximum_plot_count."
            )
        if configured_minimum is not None:
            minimum_plot_count = max(
                minimum_plot_count or configured_minimum,
                configured_minimum,
            )
        if configured_maximum is not None:
            maximum_plot_count = min(
                maximum_plot_count or configured_maximum,
                configured_maximum,
            )
        if (
            minimum_plot_count is not None
            and maximum_plot_count is not None
            and minimum_plot_count > maximum_plot_count
        ):
            raise ValueError(
                "minimum_plot_count must not exceed maximum_plot_count."
            )

    park_geometry = Polygon()
    park_area = 0.0
    if open_space_percentage > 0 and not available_geometry.is_empty:
        target_park_area = available_geometry.area * open_space_percentage / 100.0
        min_x, min_y, max_x, max_y = available_geometry.bounds
        if open_space_percentage == 100:
            park_geometry = available_geometry
        else:
            low_x, high_x = min_x, max_x
            for _ in range(64):
                mid_x = (low_x + high_x) / 2
                park_candidate = box(
                    min_x, min_y, mid_x, max_y
                ).intersection(available_geometry)
                if park_candidate.area < target_park_area:
                    low_x = mid_x
                else:
                    high_x = mid_x
            park_geometry = box(
                min_x, min_y, high_x, max_y
            ).intersection(available_geometry)
        park_area = float(park_geometry.area)

        available = available_geometry.difference(park_geometry)
    else:
        available = available_geometry

    def generate_plots(width: float, length: float) -> list[tuple[Polygon, dict]]:
        if available.is_empty:
            return []

        min_x, min_y, max_x, max_y = available.bounds
        road_geometry = layout["road_geometry"]
        if road_geometry.is_empty:
            return []
        road_boundary = road_geometry.boundary
        tolerance = float(
            (planning_constraints or {}).get("road_access_tolerance", 1e-6)
        )
        road_parts = [
            polygon
            for segment in layout["road_network"]["segments"]
            for polygon in (
                list(segment["geometry"].geoms)
                if hasattr(segment["geometry"], "geoms")
                else [segment["geometry"]]
            )
            if not polygon.is_empty
        ]

        def free_intervals(low, high, blocked):
            intervals = []
            cursor = low
            for start, end in sorted(blocked):
                start = max(start, low)
                end = min(end, high)
                if end <= cursor + 1e-8:
                    continue
                if start > cursor + 1e-8:
                    intervals.append((cursor, start))
                cursor = max(cursor, end)
            if cursor < high - 1e-8:
                intervals.append((cursor, high))
            return intervals

        def tiled_positions(low, high, size):
            if high - low < size - 1e-8:
                return []
            values = set()
            position = low
            while position + size <= high + 1e-8:
                values.add(position)
                position += size
            position = high - size
            while position >= low - 1e-8:
                values.add(position)
                position -= size
            return sorted(values)

        def blocked_ranges(geometry, axis):
            if geometry.is_empty:
                return []
            parts = (
                list(geometry.geoms)
                if hasattr(geometry, "geoms")
                else [geometry]
            )
            return [
                (part.bounds[axis], part.bounds[axis + 2])
                for part in parts
                if not part.is_empty and part.area > 1e-8
            ]

        accessible_candidates = {}
        for road_part in road_parts:
            road_min_x, road_min_y, road_max_x, road_max_y = road_part.bounds
            road_is_horizontal = (
                road_max_x - road_min_x >= road_max_y - road_min_y
            )
            if road_is_horizontal:
                adjacent_rows = (
                    road_min_y - length,
                    road_max_y,
                )
                for y1 in adjacent_rows:
                    if (
                        y1 < min_y - tolerance
                        or y1 + length > max_y + tolerance
                    ):
                        continue
                    strip = box(
                        min_x,
                        y1 + 1e-8,
                        max_x,
                        y1 + length - 1e-8,
                    )
                    blocked = blocked_ranges(
                        road_geometry.intersection(strip), 0
                    )
                    for left, right in free_intervals(
                        max(min_x, road_min_x),
                        min(max_x, road_max_x),
                        blocked,
                    ):
                        candidate_positions = (
                            (x1, y1)
                            for x1 in tiled_positions(left, right, width)
                        )
                        for x1, y1 in candidate_positions:
                            candidate = box(x1, y1, x1 + width, y1 + length)
                            frontage = candidate.boundary.intersection(road_boundary).length
                            if available.covers(candidate) and frontage > tolerance:
                                accessible_candidates[candidate.bounds] = candidate
                                if (
                                    candidate_limit is not None
                                    and len(accessible_candidates) >= candidate_limit
                                ):
                                    break
                        if (
                            candidate_limit is not None
                            and len(accessible_candidates) >= candidate_limit
                        ):
                            break
                if (
                    candidate_limit is not None
                    and len(accessible_candidates) >= candidate_limit
                ):
                    break
            else:
                adjacent_columns = (
                    road_min_x - width,
                    road_max_x,
                )
                for x1 in adjacent_columns:
                    if (
                        x1 < min_x - tolerance
                        or x1 + width > max_x + tolerance
                    ):
                        continue
                    strip = box(
                        x1 + 1e-8,
                        min_y,
                        x1 + width - 1e-8,
                        max_y,
                    )
                    blocked = blocked_ranges(
                        road_geometry.intersection(strip), 1
                    )
                    for low, high in free_intervals(
                        max(min_y, road_min_y),
                        min(max_y, road_max_y),
                        blocked,
                    ):
                        for y1 in tiled_positions(low, high, length):
                            candidate = box(x1, y1, x1 + width, y1 + length)
                            frontage = candidate.boundary.intersection(road_boundary).length
                            if available.covers(candidate) and frontage > tolerance:
                                accessible_candidates[candidate.bounds] = candidate
                                if (
                                    candidate_limit is not None
                                    and len(accessible_candidates) >= candidate_limit
                                ):
                                    break
                        if (
                            candidate_limit is not None
                            and len(accessible_candidates) >= candidate_limit
                        ):
                            break
                if (
                    candidate_limit is not None
                    and len(accessible_candidates) >= candidate_limit
                ):
                    break

        candidates = sorted(
            accessible_candidates.values(),
            key=lambda polygon: (polygon.bounds[1], polygon.bounds[0]),
        )
        candidate_tree = STRtree(candidates)
        accepted = set()
        plots = []
        for candidate_index, candidate in enumerate(candidates):
            overlapping_indices = candidate_tree.query(candidate)
            if any(
                int(existing_index) in accepted
                and candidate.intersection(candidates[int(existing_index)]).area
                > 1e-8
                for existing_index in overlapping_indices
            ):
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
            accepted.add(candidate_index)
        return plots

    normal_plots = generate_plots(plot_width, plot_length)
    rotated_plots = generate_plots(plot_length, plot_width)
    generated_plot_counts = {
        "normal": len(normal_plots),
        "rotated": len(rotated_plots),
    }
    plot_count_caps = [
        count
        for count in (requested_plot_count, maximum_plot_count)
        if count is not None
    ]
    if plot_count_caps:
        plot_count_cap = min(plot_count_caps)
        normal_plots = normal_plots[:plot_count_cap]
        rotated_plots = rotated_plots[:plot_count_cap]
    setback_only = land.difference(land.buffer(-setback_distance)).difference(
        layout["road_geometry"]
    )

    def candidate_metrics(candidate_plots, width, length):
        candidate_data = [plot for _, plot in candidate_plots]
        validation = _validate_layout_geometry(
            land,
            candidate_data,
            width,
            length,
            available,
            layout["road_geometry"],
            setback_only,
            park_geometry,
        )
        total_plot_area = validation["total_plot_area"]
        unused_area = max(0.0, float(available.area) - total_plot_area)
        utilization = (
            total_plot_area / float(available.area) * 100
            if available.area
            else 0.0
        )
        occupied_geometry = (
            unary_union([geometry for geometry, _ in candidate_plots])
            if candidate_plots
            else Polygon()
        )
        residual_geometry = available.difference(occupied_geometry)
        residual_parts = (
            list(residual_geometry.geoms)
            if hasattr(residual_geometry, "geoms")
            else [residual_geometry]
        )
        residual_areas = [
            float(part.area) for part in residual_parts if part.area > 1e-8
        ]
        boundary_fit = (
            max(residual_areas) / sum(residual_areas)
            if residual_areas
            else 1.0 if candidate_plots else 0.0
        )
        layout_compactness = (
            float(occupied_geometry.area / occupied_geometry.convex_hull.area)
            if candidate_plots and occupied_geometry.convex_hull.area
            else 0.0
        )
        achieved_open_space = (
            float(park_geometry.area / available_geometry.area * 100)
            if available_geometry.area
            else 0.0
        )
        rule_validation = validate_layout_against_rules(
            {
                "plots": candidate_data,
                "road_width": road_width,
                "setback_distance": setback_distance,
                "achieved_open_space_percentage": achieved_open_space,
            },
            government_rule_set,
            land_type,
            planning_area,
        )
        planning_validation = validate_configurable_constraints(
            {
                "plots": candidate_data,
                "road_width": road_width,
                "setback_distance": setback_distance,
                "buildable_area": available.area,
                "achieved_open_space_percentage": achieved_open_space,
                "land_geometry": land,
                "road_geometry": layout["road_geometry"],
                "road_network": layout["road_network"],
            },
            planning_constraints,
        )
        if minimum_plot_count is not None and len(candidate_data) < minimum_plot_count:
            message = (
                f"Layout has {len(candidate_data)} plots; minimum_plot_count "
                f"is {minimum_plot_count}."
            )
            suggestion = "Reduce plot dimensions or relax minimum_plot_count."
            planning_validation["errors"].append(message)
            planning_validation["suggestions"].append(suggestion)
            planning_validation["rule_results"].append(
                {
                    "rule": "minimum_plot_count",
                    "status": "failed",
                    "message": message,
                    "suggestion": suggestion,
                }
            )
            planning_validation["is_valid"] = False
        errors = [
            *validation["errors"],
            *rule_validation["errors"],
            *planning_validation["errors"],
        ]
        return {
            "total_plots": len(candidate_data),
            "total_plot_area": total_plot_area,
            "unused_area": unused_area,
            "buildable_utilization_percentage": float(utilization),
            "land_area": float(land.area),
            "available_area": float(available.area),
            "road_area": float(layout["road_area"]),
            "road_accessibility_percentage": (
                validation["road_accessible_plots"] / len(candidate_data) * 100
                if candidate_data
                else 0.0
            ),
            "achieved_open_space_percentage": achieved_open_space,
            "requested_open_space_percentage": float(open_space_percentage),
            "requested_plot_count": requested_plot_count,
            "minimum_plot_count": minimum_plot_count,
            "maximum_plot_count": maximum_plot_count,
            "plot_width": float(width),
            "plot_length": float(length),
            "requested_plot_width": float(plot_width),
            "requested_plot_length": float(plot_length),
            "boundary_fit": float(boundary_fit),
            "layout_compactness": float(layout_compactness),
            "is_valid": not errors,
            "errors": errors,
            "government_rule_validation": rule_validation,
            "planning_constraint_validation": planning_validation,
        }

    normal_metrics = candidate_metrics(normal_plots, plot_width, plot_length)
    rotated_metrics = candidate_metrics(rotated_plots, plot_length, plot_width)
    candidates = {
        "normal": (normal_plots, plot_width, plot_length, normal_metrics),
        "rotated": (rotated_plots, plot_length, plot_width, rotated_metrics),
    }

    ml_recommendation = None
    if preferred_orientation == "auto":
        candidate_metrics_by_orientation = {
            name: candidates[name][3]
            for name in ("normal", "rotated")
        }
        if (
            minimum_plot_count is not None
            or maximum_plot_count is not None
            or planning_constraints
        ) and not any(
            candidate["is_valid"]
            for candidate in candidate_metrics_by_orientation.values()
        ):
            violations = sorted(
                {
                    error
                    for candidate in candidate_metrics_by_orientation.values()
                    for error in candidate["errors"]
                }
            )
            raise ValueError(
                "No feasible layout satisfies the configured plot-count or "
                "planning constraints: No independently validated layout "
                "candidate remains: "
                + "; ".join(violations)
            )
        ml_recommendation = (
            recommend_orientation(candidate_metrics_by_orientation)
            if optimization_objective == "balanced_development"
            else recommend_orientation(
                candidate_metrics_by_orientation,
                optimization_objective=optimization_objective,
            )
        )
        orientation = ml_recommendation["predicted_orientation"]
    else:
        orientation = preferred_orientation

    selected_plots, selected_width, selected_length, selected_metrics = (
        candidates[orientation]
    )
    if not selected_metrics["is_valid"]:
        raise ValueError(
            f"The {orientation} plot layout is invalid: "
            + "; ".join(selected_metrics["errors"])
        )

    plot_geometries = [geometry for geometry, _ in selected_plots]
    plots = [plot for _, plot in selected_plots]
    occupied_area = (
        float(unary_union(plot_geometries).area) if plot_geometries else 0.0
    )
    normal_area = float(sum(geometry.area for geometry, _ in normal_plots))
    rotated_area = float(sum(geometry.area for geometry, _ in rotated_plots))
    total_plot_area = float(sum(plot.area for plot in plot_geometries))
    unused_area = float(available.area - occupied_area)
    achieved_open_space_percentage = (
        park_area / float(available_geometry.area) * 100
        if available_geometry.area
        else 0.0
    )
    warnings = []
    if not plots:
        warnings.append(
            "No plots of the requested dimensions fit the land after road, "
            "setback, and common-area reservations."
        )
    if achieved_open_space_percentage + 1e-6 < open_space_percentage:
        warnings.append(
            f"Requested {open_space_percentage:g}% open space, but only "
            f"{achieved_open_space_percentage:g}% could be reserved."
        )
    if generated_plot_counts[orientation] > len(plots):
        warnings.append(
            f"Requested {requested_plot_count} plots; generated layout "
            f"was limited to the first {requested_plot_count} of "
            f"{generated_plot_counts[orientation]} available complete plots."
        )

    return {
        "land_area": float(land.area),
        "road_width": float(road_width),
        "road_area": layout["road_area"],
        "setback_distance": float(setback_distance),
        "setback_only_area": float(setback_only.area),
        "open_space_percentage": float(open_space_percentage),
        "requested_open_space_percentage": float(open_space_percentage),
        "achieved_open_space_percentage": float(achieved_open_space_percentage),
        "open_space_base_area": float(available_geometry.area),
        "warnings": warnings,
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
            "normal_buildable_utilization_percentage": normal_metrics[
                "buildable_utilization_percentage"
            ],
            "rotated_buildable_utilization_percentage": rotated_metrics[
                "buildable_utilization_percentage"
            ],
            "normal_layout_valid": normal_metrics["is_valid"],
            "rotated_layout_valid": rotated_metrics["is_valid"],
            "normal_validation_errors": normal_metrics["errors"],
            "rotated_validation_errors": rotated_metrics["errors"],
            "normal_government_rule_validation": normal_metrics[
                "government_rule_validation"
            ],
            "rotated_government_rule_validation": rotated_metrics[
                "government_rule_validation"
            ],
            "normal_planning_constraint_validation": normal_metrics[
                "planning_constraint_validation"
            ],
            "rotated_planning_constraint_validation": rotated_metrics[
                "planning_constraint_validation"
            ],
            "normal_candidate_metrics": normal_metrics,
            "rotated_candidate_metrics": rotated_metrics,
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
            "selected_buildable_utilization_percentage": (
                selected_metrics["buildable_utilization_percentage"]
            ),
            "selected_utilization_percentage": (
                float(total_plot_area / land.area * 100) if land.area else 0.0
            ),
            "selected_layout_valid": selected_metrics["is_valid"],
            "selection_scope": (
                "independently_validated_candidates_ranked_by_multi_objective_utility,"
                "legacy_baseline_breaks_ties"
            ),
        },
        "ml_recommendation": ml_recommendation,
        "plots": plots,
        "road_geometry": layout["road_geometry"],
        "road_network": layout["road_network"],
        "available_geometry": available,
    }


def subdivide_land_with_roads_and_setbacks(
    boundary: Sequence[tuple[float | int, float | int]],
    plot_width: float,
    plot_length: float,
    road_width: float,
    setback_distance: float,
    open_space_percentage: float = 0.0,
    preferred_orientation: str = "auto",
    requested_plot_count: int | None = None,
    land_type: str | None = None,
    government_rule_set: str | None = None,
    planning_area: str | None = None,
    minimum_plot_count: int | None = None,
    maximum_plot_count: int | None = None,
    planning_constraints: dict | None = None,
    optimization_objective: str = "balanced_development",
    road_network_preference: str = "auto",
    candidate_limit: int | None = None,
) -> dict:
    """Evaluate connected road-network topologies and select a feasible layout."""
    land = _validated_land(boundary)
    preferences = road_network_preferences(land, road_network_preference)
    candidates = []
    failures = []
    for preference in preferences:
        try:
            layout = _subdivide_single_road_network(
                boundary,
                plot_width,
                plot_length,
                road_width,
                setback_distance,
                open_space_percentage=open_space_percentage,
                preferred_orientation=preferred_orientation,
                requested_plot_count=requested_plot_count,
                land_type=land_type,
                government_rule_set=government_rule_set,
                planning_area=planning_area,
                minimum_plot_count=minimum_plot_count,
                maximum_plot_count=maximum_plot_count,
                planning_constraints=planning_constraints,
                optimization_objective=optimization_objective,
                road_network_preference=preference,
                candidate_limit=candidate_limit,
            )
        except (ValueError, RuntimeError) as error:
            failures.append(str(error))
            continue

        selected_metrics = layout["optimization_metrics"][
            f"{layout['orientation']}_candidate_metrics"
        ]
        score_input = {
            "is_valid": selected_metrics["is_valid"],
            "land_area": layout["land_area"],
            "available_area": layout["buildable_area"],
            "road_area": layout["road_area"],
            "total_plot_area": layout["total_plot_area"],
            "total_plots": layout["total_plots"],
            "plot_width": layout["plot_width"],
            "plot_length": layout["plot_length"],
            "requested_plot_width": layout["requested_plot_width"],
            "requested_plot_length": layout["requested_plot_length"],
            "requested_open_space_percentage": layout[
                "requested_open_space_percentage"
            ],
            "achieved_open_space_percentage": layout[
                "achieved_open_space_percentage"
            ],
            "requested_plot_count": requested_plot_count,
            "boundary_fit": selected_metrics["boundary_fit"],
            "layout_compactness": selected_metrics["layout_compactness"],
            "road_accessibility_percentage": selected_metrics[
                "road_accessibility_percentage"
            ],
            "infrastructure_area": (
                layout["road_area"]
                + layout["park_area"]
                + layout["setback_only_area"]
            ),
        }
        try:
            recommendation = score_candidate(
                score_input,
                optimization_objective,
            )
        except ValueError as error:
            failures.append(str(error))
            continue
        candidates.append(
            {
                "layout": layout,
                "score": recommendation["score"],
                "features": recommendation["features"],
                "network_preference": preference,
                "metrics": {
                    "plot_count": layout["total_plots"],
                    "plot_area": layout["total_plot_area"],
                    "road_area": layout["road_area"],
                    "infrastructure_area": score_input["infrastructure_area"],
                    "road_accessibility_percentage": selected_metrics[
                        "road_accessibility_percentage"
                    ],
                    "buildable_utilization_percentage": layout[
                        "buildable_utilization_percentage"
                    ],
                },
            }
        )

    if not candidates:
        details = "; ".join(dict.fromkeys(failures))[:800]
        suffix = f" Details: {details}" if details else ""
        raise ValueError(
            "No feasible connected road network can provide the requested layout."
            + suffix
        )

    candidates.sort(
        key=lambda item: (
            item["score"],
            item["metrics"]["buildable_utilization_percentage"],
            item["metrics"]["plot_count"],
            -item["metrics"]["road_area"],
        ),
        reverse=True,
    )
    selected = candidates[0]["layout"]
    selected["road_network"]["preference"] = road_network_preference
    selected["road_network_alternatives"] = [
        {
            "rank": rank,
            "preference": item["network_preference"],
            "configuration": item["layout"]["road_network"]["configuration"],
            "objective_score": item["score"],
            "features": item["features"],
            "metrics": item["metrics"],
        }
        for rank, item in enumerate(candidates, start=1)
    ]
    selected["road_network_recommendation"] = {
        "method": "objective_weighted_utility_after_geometry_validation",
        "optimization_objective": optimization_objective,
        "selected_configuration": selected["road_network"]["configuration"],
        "ranked_alternatives": selected["road_network_alternatives"],
    }
    return selected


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
    if not isfinite(width * length):
        raise ValueError("Requested plot area must be finite.")
    return width, length


def _validate_layout_geometry(
    land: Polygon,
    plots: list[dict],
    expected_width: float,
    expected_length: float,
    available: Polygon,
    road: Polygon,
    setback: Polygon,
    common_area: Polygon,
) -> dict:
    """Validate generated plot geometry against all reserved land areas."""
    expected_width, expected_length = _validated_dimensions(
        expected_width, expected_length
    )
    errors = []
    seen_ids = set()
    polygons = []
    total_plot_area = 0.0
    accessible_plots = 0
    tolerance = 1e-8

    for plot_data in plots:
        if not isinstance(plot_data, dict):
            errors.append("A plot must be an object.")
            continue

        plot_id = plot_data.get("plot_id")
        if not plot_id:
            errors.append("A plot is missing its ID.")
            continue
        if plot_id in seen_ids:
            errors.append(f"Duplicate plot ID: {plot_id}")
            continue
        seen_ids.add(plot_id)

        try:
            plot = _validated_land(plot_data["boundary"])
            width = float(plot_data["width"])
            length = float(plot_data["length"])
            reported_area = float(plot_data["area"])
            reported_perimeter = float(plot_data["perimeter"])
        except (KeyError, TypeError, ValueError, OverflowError):
            errors.append(f"{plot_id}: Missing or invalid dimensions or boundary.")
            continue

        if not all(
            isfinite(value)
            for value in (width, length, reported_area, reported_perimeter)
        ):
            errors.append(f"{plot_id}: Dimensions and measurements must be finite.")
            continue
        if plot.is_empty or not plot.is_valid or plot.area <= 0:
            errors.append(f"{plot_id}: Invalid plot geometry.")
            continue
        if not land.covers(plot):
            errors.append(f"{plot_id}: Plot extends outside the land boundary.")
        if not available.covers(plot):
            errors.append(f"{plot_id}: Plot extends outside available plot land.")
        if plot.intersection(road).area > tolerance:
            errors.append(f"{plot_id}: Plot overlaps the road.")
        if plot.intersection(setback).area > tolerance:
            errors.append(f"{plot_id}: Plot overlaps the setback.")
        if plot.intersection(common_area).area > tolerance:
            errors.append(f"{plot_id}: Plot overlaps a common area.")
        frontage_length = (
            0.0
            if road.is_empty
            else plot.boundary.intersection(road.boundary).length
        )
        if frontage_length <= tolerance:
            errors.append(f"{plot_id}: Plot has no direct road frontage.")
        else:
            accessible_plots += 1

        bounds = plot.bounds
        if (
            abs(width - expected_width) > tolerance
            or abs(length - expected_length) > tolerance
            or abs((bounds[2] - bounds[0]) - width) > tolerance
            or abs((bounds[3] - bounds[1]) - length) > tolerance
            or abs(plot.area - expected_width * expected_length) > tolerance
            or abs(plot.length - 2 * (expected_width + expected_length))
            > tolerance
        ):
            errors.append(f"{plot_id}: Incorrect reported dimensions.")
        if abs(plot.area - reported_area) > tolerance:
            errors.append(f"{plot_id}: Incorrect reported area.")
        if abs(plot.length - reported_perimeter) > tolerance:
            errors.append(f"{plot_id}: Incorrect reported perimeter.")

        total_plot_area += float(plot.area)
        polygons.append((plot_id, plot))

    if polygons:
        tree = STRtree([polygon for _, polygon in polygons])
        for index, (first_id, first) in enumerate(polygons):
            for match in tree.query(first):
                second_index = int(match)
                if second_index <= index:
                    continue
                second_id, second = polygons[second_index]
                if first.intersection(second).area > tolerance:
                    errors.append(f"{first_id} overlaps {second_id}.")

    if total_plot_area > land.area + tolerance:
        errors.append("Total plot area exceeds land area.")

    return {
        "errors": errors,
        "total_plot_area": total_plot_area,
        "total_plots_checked": len(polygons),
        "road_accessible_plots": accessible_plots,
    }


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
    requested_plot_count: int | None = None,
    land_type: str | None = None,
    government_rule_set: str | None = None,
    planning_area: str | None = None,
    minimum_plot_count: int | None = None,
    maximum_plot_count: int | None = None,
    planning_constraints: dict | None = None,
    optimization_objective: str = "balanced_development",
    road_network_preference: str = "auto",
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
        requested_plot_count=requested_plot_count,
        land_type=land_type,
        government_rule_set=government_rule_set,
        planning_area=planning_area,
        minimum_plot_count=minimum_plot_count,
        maximum_plot_count=maximum_plot_count,
        planning_constraints=planning_constraints,
        optimization_objective=optimization_objective,
        road_network_preference=road_network_preference,
    )

    if requested_plot_count is not None:
        if requested_plot_count < 1:
            raise ValueError("requested_plot_count must be at least 1.")
        generated_count = len(layout["plots"])
        if generated_count > requested_plot_count:
            layout["plots"] = layout["plots"][:requested_plot_count]
            layout["warnings"].append(
                f"Requested {requested_plot_count} plots; generated layout "
                f"was limited to the first {requested_plot_count} of "
                f"{generated_count} available complete plots."
            )
        elif generated_count < requested_plot_count:
            layout["warnings"].append(
                f"Requested {requested_plot_count} plots, but only "
                f"{generated_count} complete plots fit the available land."
            )
        truncated_geometries = [
            Polygon(plot["boundary"]) for plot in layout["plots"]
        ]
        truncated_area = (
            float(unary_union(truncated_geometries).area)
            if truncated_geometries
            else 0.0
        )
        layout["total_plots"] = len(layout["plots"])
        layout["total_plot_area"] = truncated_area
        layout["unused_area"] = float(layout["available_geometry"].area - truncated_area)
        layout["remaining_area"] = layout["unused_area"]
        layout["buildable_utilization_percentage"] = (
            truncated_area / layout["available_geometry"].area * 100
            if layout["available_geometry"].area
            else 0.0
        )
        layout["utilization_percentage"] = (
            truncated_area / layout["land_area"] * 100
            if layout["land_area"]
            else 0.0
        )

    available = layout["available_geometry"]
    road = layout["road_geometry"]
    setback_only = land.difference(land.buffer(-layout["setback_distance"])).difference(
        road
    )
    common_area = layout["park_geometry"]
    validation = _validate_layout_geometry(
        land,
        layout["plots"],
        layout["plot_width"],
        layout["plot_length"],
        available,
        road,
        setback_only,
        common_area,
    )
    validation_errors = validation["errors"]

    if not road.is_valid or not land.buffer(1e-8).covers(road):
        validation_errors.append("Road geometry is invalid or outside the land boundary.")
    if not setback_only.is_valid or (
        not setback_only.is_empty
        and not land.buffer(1e-8).covers(setback_only)
    ):
        validation_errors.append(
            "Setback geometry is invalid or outside the land boundary."
        )
    if not common_area.is_empty:
        if not common_area.is_valid or not land.buffer(1e-8).covers(common_area):
            validation_errors.append(
                "Common-area geometry is invalid or outside the land boundary."
            )
    if common_area.intersection(road).area > 1e-8:
        validation_errors.append("Common area overlaps the road.")
    if common_area.intersection(setback_only).area > 1e-8:
        validation_errors.append("Common area overlaps the setback.")
    if abs(layout["road_area"] - road.area) > 1e-8:
        validation_errors.append("Reported road area does not match its geometry.")
    if abs(layout["setback_only_area"] - setback_only.area) > 1e-8:
        validation_errors.append(
            "Reported setback area does not match its geometry."
        )
    if abs(layout["park_area"] - common_area.area) > 1e-8:
        validation_errors.append(
            "Reported common-area size does not match its geometry."
        )
    open_space_base = land.buffer(-layout["setback_distance"]).difference(road)
    if not open_space_base.is_valid or (
        not common_area.is_empty
        and not open_space_base.buffer(1e-8).covers(common_area)
    ):
        validation_errors.append(
            "Common-area geometry is outside the available land."
        )
    if abs(
        layout["open_space_base_area"] - open_space_base.area
    ) > 1e-8:
        validation_errors.append(
            "Reported open-space base area does not match its geometry."
        )
    actual_open_space_percentage = (
        common_area.area / open_space_base.area * 100
        if open_space_base.area
        else 0.0
    )
    if abs(
        layout["achieved_open_space_percentage"]
        - actual_open_space_percentage
    ) > 1e-8:
        validation_errors.append(
            "Reported achieved open-space percentage does not match its geometry."
        )

    if abs(layout["land_area"] - land.area) > 1e-8:
        validation_errors.append("Reported land area does not match the boundary.")
    if abs(layout["total_plot_area"] - validation["total_plot_area"]) > 1e-8:
        validation_errors.append(
            "Reported total plot area does not match the plot geometries."
        )
    if abs(
        layout["unused_area"]
        - (layout["buildable_area"] - validation["total_plot_area"])
    ) > 1e-8:
        validation_errors.append(
            "Reported unused area does not match the available plot area."
        )
    if abs(
        road.area
        + setback_only.area
        + common_area.area
        + layout["buildable_area"]
        - land.area
    ) > 1e-6:
        validation_errors.append(
            "Road, setback, common-area, and buildable areas do not account "
            "for the land area."
        )

    rule_validation = validate_layout_against_rules(
        layout,
        government_rule_set,
        land_type,
        planning_area,
    )
    validation_errors.extend(rule_validation["errors"])

    layout["land_id"] = land_id
    layout["extrusion_height"] = float(extrusion_height)
    layout["building_height"] = (
        float(building_height) if building_height is not None else None
    )
    layout["requested_plot_count"] = requested_plot_count
    selected_candidate_metrics = layout["optimization_metrics"][
        f'{layout["orientation"]}_candidate_metrics'
    ]
    layout["minimum_plot_count"] = selected_candidate_metrics["minimum_plot_count"]
    layout["maximum_plot_count"] = selected_candidate_metrics["maximum_plot_count"]
    layout["land_type"] = land_type
    layout["government_rule_set"] = rule_validation["rule_set"]
    layout["planning_area"] = planning_area
    layout["optimization_objective"] = optimization_objective
    layout["government_rule_validation"] = rule_validation
    layout["planning_constraint_validation"] = layout["optimization_metrics"][
        f"{layout['orientation']}_planning_constraint_validation"
    ]
    layout["optimization_metrics"]["selected_plot_count"] = len(layout["plots"])
    layout["optimization_metrics"]["selected_total_plot_area"] = layout[
        "total_plot_area"
    ]
    layout["optimization_metrics"]["selected_unused_area"] = layout["unused_area"]
    layout["optimization_metrics"]["selected_buildable_utilization_percentage"] = (
        layout["buildable_utilization_percentage"]
    )
    selected_validation = layout["optimization_metrics"][
        f"{layout['orientation']}_validation_errors"
    ]
    if preferred_orientation == "auto":
        ml_recommendation = layout.get("ml_recommendation") or {}
        reason = (
            f"Selected {layout['orientation']} orientation using "
            f"{ml_recommendation.get('method', 'baseline ranking')} with "
            "buildable utilization among the ranked features, "
            "after independent geometry and applicable-rule validation."
        )
    else:
        reason = (
            f"Used the requested {layout['orientation']} orientation; "
            "the generated geometry passed containment, overlap, road, setback, "
            "and common-area validation."
        )
    layout["recommendation"] = {
        "method": "rule_based",
        "optimization_objective": layout["optimization_objective"],
        "orientation": layout["orientation"],
        "score": float(
            layout["optimization_metrics"][
                "selected_buildable_utilization_percentage"
            ]
        ),
        "reason": reason,
        "criteria": [
            "valid plot, road, setback, and common-area geometry",
            "plotable-area utilization after road, setback, and common-area reservations",
            "number and total area of plots",
            "remaining unused plot area",
        ],
        "open_space_requested_percentage": layout[
            "requested_open_space_percentage"
        ],
        "open_space_achieved_percentage": layout[
            "achieved_open_space_percentage"
        ],
        "selected_validation_errors": selected_validation,
    }
    layout["validation"] = {
        "is_valid": not validation_errors,
        "total_plots_checked": validation["total_plots_checked"],
        "errors": validation_errors,
        "planning_constraint_validation": layout[
            "planning_constraint_validation"
        ],
    }
    if validation_errors:
        raise RuntimeError(
            "Generated land layout failed validation: "
            + "; ".join(validation_errors)
        )
    return layout


def generate_mixed_size_layout(
    boundary: list[tuple[float, float]],
    categories: list[dict],
    road_width: float = 4.0,
    setback_distance: float = 1.0,
    open_space_percentage: float = 10.0,
    preferred_orientation: str = "auto",
    land_id: str | None = None,
    building_height: float | None = 4.0,
    road_network_preference: str = "auto",
) -> dict:
    """Generate rectangular plots with multiple requested size categories."""
    land = _validated_land(boundary)
    if preferred_orientation not in {"auto", "normal", "rotated"}:
        raise ValueError("preferred_orientation must be auto, normal, or rotated.")

    base_width = float(categories[0]["width"])
    base_length = float(categories[0]["length"])
    layout = subdivide_land_with_roads_and_setbacks(
        boundary,
        base_width,
        base_length,
        road_width,
        setback_distance,
        open_space_percentage,
        preferred_orientation,
        candidate_limit=max(
            64, sum(int(category["quantity"]) for category in categories)
        ),
        road_network_preference=road_network_preference,
    )

    available = layout["available_geometry"]
    road = layout["road_geometry"]
    road_boundary = road.boundary
    common_area = layout["park_geometry"]
    min_x, min_y, max_x, max_y = available.bounds
    occupied: list[Polygon] = []
    plots: list[dict] = []
    road_parts = [
        polygon
        for segment in layout["road_network"]["segments"]
        for polygon in (
            list(segment["geometry"].geoms)
            if hasattr(segment["geometry"], "geoms")
            else [segment["geometry"]]
        )
        if not polygon.is_empty
    ]

    def tiled_positions(low: float, high: float, size: float) -> list[float]:
        if high - low < size - 1e-8:
            return []
        positions = []
        position = low
        while position + size <= high + 1e-8:
            positions.append(position)
            position += 1.0
        positions.append(high - size)
        return sorted(set(positions))

    for category in categories:
        width = float(category["width"])
        length = float(category["length"])
        if width <= 0 or length <= 0:
            raise ValueError("Mixed plot dimensions must be positive.")
        quantity = int(category["quantity"])
        for _ in range(quantity):
            placed = None
            candidate_positions = set()
            for road_part in road_parts:
                road_min_x, road_min_y, road_max_x, road_max_y = road_part.bounds
                if road_max_x - road_min_x >= road_max_y - road_min_y:
                    for y in (road_min_y - length, road_max_y):
                        if y < min_y - 1e-6 or y + length > max_y + 1e-6:
                            continue
                        for x in tiled_positions(
                            max(min_x, road_min_x),
                            min(max_x, road_max_x),
                            width,
                        ):
                            candidate_positions.add((x, y))
                else:
                    for x in (road_min_x - width, road_max_x):
                        if x < min_x - 1e-6 or x + width > max_x + 1e-6:
                            continue
                        for y in tiled_positions(
                            max(min_y, road_min_y),
                            min(max_y, road_max_y),
                            length,
                        ):
                            candidate_positions.add((x, y))

            for x, y in sorted(candidate_positions, key=lambda point: (point[1], point[0])):
                candidate = box(x, y, x + width, y + length)
                frontage = candidate.boundary.intersection(road_boundary).length
                if (
                    available.covers(candidate)
                    and frontage > 1e-6
                    and all(
                        candidate.intersection(existing).area <= 1e-8
                        for existing in occupied
                    )
                ):
                    placed = candidate
                    break

            if placed is None:
                raise ValueError(
                    f"Could not place the requested quantity for "
                    f"{category['name']}; increase available land or reduce plot size."
                )

            plot_id = f"PLOT_{len(plots) + 1:03d}"
            boundary_coordinates = [
                [float(px), float(py)]
                for px, py in list(placed.exterior.coords)[:-1]
            ]
            plots.append({
                "plot_id": plot_id,
                "width": width,
                "length": length,
                "area": float(placed.area),
                "perimeter": float(placed.length),
                "boundary": boundary_coordinates,
                "category": str(category["name"]),
            })
            occupied.append(placed)

    total_plot_area = sum(float(plot["area"]) for plot in plots)
    layout["plots"] = plots
    layout["total_plots"] = len(plots)
    layout["total_plot_area"] = total_plot_area
    layout["unused_area"] = float(layout["available_geometry"].area - total_plot_area)
    layout["remaining_area"] = layout["unused_area"]
    layout["buildable_utilization_percentage"] = (
        total_plot_area / layout["available_geometry"].area * 100
        if layout["available_geometry"].area
        else 0.0
    )
    layout["utilization_percentage"] = (
        total_plot_area / land.area * 100 if land.area else 0.0
    )
    layout["land_id"] = land_id
    layout["extrusion_height"] = 0.5
    layout["building_height"] = (
        float(building_height) if building_height is not None else None
    )
    layout["requested_plot_count"] = len(plots)
    layout["minimum_plot_count"] = len(plots)
    layout["maximum_plot_count"] = len(plots)
    layout["land_type"] = None
    layout["government_rule_set"] = "structural"
    layout["planning_area"] = "unknown"
    layout["optimization_objective"] = "balanced_development"
    layout["government_rule_validation"] = {
        "is_valid": True,
        "rule_set": "structural",
        "errors": [],
        "warnings": [],
    }
    layout["planning_constraint_validation"] = {
        "is_valid": True,
        "errors": [],
        "warnings": [],
    }
    layout["ml_recommendation"] = None
    layout["warnings"] = []
    layout["recommendation"] = {
        "method": "mixed_size_rule_based",
        "optimization_objective": "balanced_development",
        "orientation": layout["orientation"],
        "score": float(layout["buildable_utilization_percentage"]),
        "reason": "Generated from requested mixed plot categories after containment and overlap checks.",
        "criteria": [
            "complete placement inside available land",
            "no plot overlap",
            "preservation of road, setback, and open-space reservations",
        ],
    }
    errors = []
    for plot in plots:
        polygon = Polygon(plot["boundary"])
        if not land.covers(polygon):
            errors.append(f"{plot['plot_id']} extends outside the land boundary.")
        if not available.covers(polygon):
            errors.append(f"{plot['plot_id']} extends outside the available plot land.")
        if polygon.boundary.intersection(road.boundary).length <= 1e-6:
            errors.append(f"{plot['plot_id']} has no direct road frontage.")
    for index, first in enumerate(occupied):
        for second in occupied[index + 1 :]:
            if first.intersection(second).area > 1e-8:
                errors.append("Mixed plots overlap.")
                break
    layout["validation"] = {
        "is_valid": not errors,
        "total_plots_checked": len(plots),
        "errors": errors,
        "planning_constraint_validation": layout["planning_constraint_validation"],
    }
    if errors:
        raise RuntimeError("Mixed-size layout failed validation: " + "; ".join(errors))
    return layout


def customize_layout_plot(
    boundary: list[tuple[float, float]],
    layout_document: dict,
    plot_id: str,
    width: float,
    length: float,
    locked: bool = False,
) -> dict:
    """Resize one plot and reject infeasible overlap or boundary violations."""
    land = _validated_land(boundary)
    if width <= 0 or length <= 0:
        raise ValueError("Customized plot dimensions must be positive.")

    plots = layout_document.get("plots")
    if not isinstance(plots, list):
        raise ValueError("Layout does not contain plots.")

    target = next((plot for plot in plots if plot.get("plot_id") == plot_id), None)
    if target is None:
        raise ValueError(f"Plot {plot_id} was not found in the layout.")

    old_polygon = Polygon(target["boundary"])
    center_x, center_y = old_polygon.centroid.x, old_polygon.centroid.y
    road_value = layout_document.get("road", {}).get("geometry")
    road = shape(road_value) if isinstance(road_value, dict) else Polygon()
    frontage_edges = []
    coordinates = list(old_polygon.exterior.coords)
    for start, end in zip(coordinates, coordinates[1:]):
        edge = LineString([start, end])
        frontage = edge.intersection(road.boundary).length
        if frontage > 1e-8:
            frontage_edges.append((frontage, edge))
    if not frontage_edges:
        raise ValueError(
            f"{plot_id} has no direct road frontage to preserve while resizing."
        )
    _, frontage_edge = max(frontage_edges, key=lambda item: item[0])
    start, end = frontage_edge.coords[0], frontage_edge.coords[-1]
    if abs(end[0] - start[0]) >= abs(end[1] - start[1]):
        road_y = (start[1] + end[1]) / 2
        if road_y <= center_y:
            customized = box(
                center_x - width / 2,
                road_y,
                center_x + width / 2,
                road_y + length,
            )
        else:
            customized = box(
                center_x - width / 2,
                road_y - length,
                center_x + width / 2,
                road_y,
            )
    else:
        road_x = (start[0] + end[0]) / 2
        if road_x <= center_x:
            customized = box(
                road_x,
                center_y - length / 2,
                road_x + width,
                center_y + length / 2,
            )
        else:
            customized = box(
                road_x - width,
                center_y - length / 2,
                road_x,
                center_y + length / 2,
            )
    if not land.covers(customized):
        raise ValueError("Customized plot extends outside the land boundary.")

    road_geometry = road_value
    common_geometries = [
        item.get("geometry")
        for item in layout_document.get("common_areas", [])
        if isinstance(item, dict)
    ]
    buildable_value = layout_document.get("buildable_geometry")
    try:
        buildable = shape(buildable_value) if buildable_value is not None else land
    except (KeyError, TypeError, ValueError):
        buildable = land

    obstacles = [customized]
    if isinstance(road_geometry, dict):
        try:
            obstacles.append(shape(road_geometry))
        except (KeyError, TypeError, ValueError):
            pass
    for common_geometry in common_geometries:
        if isinstance(common_geometry, dict):
            try:
                obstacles.append(shape(common_geometry))
            except (KeyError, TypeError, ValueError):
                pass

    redistributed: list[dict] = []
    for plot in plots:
        if plot.get("plot_id") == plot_id:
            redistributed.append({
                **plot,
                "width": float(width),
                "length": float(length),
                "area": float(customized.area),
                "perimeter": float(customized.length),
                "boundary": [
                    [float(x), float(y)]
                    for x, y in list(customized.exterior.coords)[:-1]
                ],
                "locked": locked,
            })
            continue

        if plot.get("locked") is True:
            locked_polygon = Polygon(plot["boundary"])
            if customized.intersection(locked_polygon).area > 1e-8:
                raise ValueError(
                    "The requested modification overlaps a locked plot."
                )
            obstacles.append(locked_polygon)
            redistributed.append(dict(plot))
            continue

        unlocked_polygon = Polygon(plot["boundary"])
        unlocked_width = float(plot["width"])
        unlocked_length = float(plot["length"])
        min_x, min_y, max_x, max_y = buildable.bounds
        placed: Polygon | None = None
        if (
            buildable.covers(unlocked_polygon)
            and unlocked_polygon.boundary.intersection(road.boundary).length > 1e-8
            and all(
                unlocked_polygon.intersection(obstacle).area <= 1e-8
                for obstacle in obstacles
            )
        ):
            placed = unlocked_polygon
        y = min_y
        while y + unlocked_length <= max_y + 1e-8 and placed is None:
            x = min_x
            while x + unlocked_width <= max_x + 1e-8:
                candidate = box(
                    x,
                    y,
                    x + unlocked_width,
                    y + unlocked_length,
                )
                if (
                    buildable.covers(candidate)
                    and candidate.boundary.intersection(road.boundary).length
                    > 1e-8
                    and all(
                        candidate.intersection(obstacle).area <= 1e-8
                        for obstacle in obstacles
                    )
                ):
                    placed = candidate
                    break
                x += 1.0
            y += 1.0

        if placed is None:
            raise ValueError(
                f"Could not redistribute unlocked plot "
                f"{plot.get('plot_id')}; the modification leaves "
                "no feasible non-overlapping geometry."
            )
        obstacles.append(placed)
        redistributed.append({
            **plot,
            "width": float(unlocked_width),
            "length": float(unlocked_length),
            "area": float(placed.area),
            "perimeter": float(placed.length),
            "boundary": [
                [float(x), float(y)]
                for x, y in list(placed.exterior.coords)[:-1]
            ],
        })

    document = dict(layout_document)
    document["plots"] = redistributed
    document["customization"] = {
        "plot_id": plot_id,
        "locked": locked,
        "width": float(width),
        "length": float(length),
        "status": "applied",
    }
    updated_plot_area = sum(
        float(plot["area"])
        for plot in document["plots"]
    )
    buildable_area = float(document.get("buildable_area", document["land_area"]))
    document["total_plot_area"] = float(updated_plot_area)
    document["unused_area"] = float(max(buildable_area - updated_plot_area, 0.0))
    document["utilization_percentage"] = (
        float(updated_plot_area / document["land_area"] * 100)
        if document["land_area"]
        else 0.0
    )
    document["buildable_utilization_percentage"] = (
        float(updated_plot_area / buildable_area * 100)
        if buildable_area
        else 0.0
    )
    document["warnings"] = list(document.get("warnings") or [])
    document["warnings"].append(
        "Neighboring plots are preserved; redistribution is required when the "
        "customized polygon overlaps an existing plot."
    )
    validate_layout_json(document)
    return document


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
        "road_network": {
            "preference": layout["road_network"].get("preference", "auto"),
            "configuration": layout["road_network"]["configuration"],
            "connected": bool(layout["road_network"]["connected"]),
            "entrance": layout["road_network"]["entrance"],
            "segments": [
                {
                    "road_id": segment["road_id"],
                    "road_type": segment["road_type"],
                    "width": float(segment["width"]),
                    "area": float(segment["area"]),
                    "centerline": _geometry_to_json(segment["centerline"]),
                    "geometry": _geometry_to_json(segment["geometry"]),
                }
                for segment in layout["road_network"]["segments"]
            ],
        },
        "road_network_alternatives": layout.get(
            "road_network_alternatives", []
        ),
        "road_network_recommendation": layout.get(
            "road_network_recommendation"
        ),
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
        "requested_open_space_percentage": float(
            layout["requested_open_space_percentage"]
        ),
        "achieved_open_space_percentage": float(
            layout["achieved_open_space_percentage"]
        ),
        "open_space_base_area": float(layout["open_space_base_area"]),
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
        "requested_plot_count": layout["requested_plot_count"],
        "minimum_plot_count": layout["minimum_plot_count"],
        "maximum_plot_count": layout["maximum_plot_count"],
        "land_type": layout["land_type"],
        "government_rule_set": layout["government_rule_set"],
        "planning_area": layout["planning_area"],
        "government_rule_validation": layout["government_rule_validation"],
        "optimization_objective": layout["optimization_objective"],
        "planning_constraint_validation": layout[
            "planning_constraint_validation"
        ],
        "ml_recommendation": layout["ml_recommendation"],
        "optimization_metrics": layout["optimization_metrics"],
        "recommendation": layout["recommendation"],
        "validation": layout["validation"],
        "warnings": layout["warnings"],
        "area_accounting": (
            "land_area = road_area + setback_only_area + total_common_area + buildable_area; "
            "buildable_area = total_plot_area + unused_area"
        ),
    }
    validate_layout_json(payload)
    return json.dumps(payload, allow_nan=False, separators=(",", ":"))
