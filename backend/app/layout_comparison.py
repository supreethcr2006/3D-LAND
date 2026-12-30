"""Independent area accounting, structural validation, and ranking of layouts."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from shapely.geometry import GeometryCollection, Polygon, shape
from shapely.errors import GEOSException
from shapely.ops import unary_union
from shapely.strtree import STRtree

from app.planning_rules import validate_configurable_constraints
from app.subdivision import _validated_land


_AREA_TOLERANCE = 1e-8


def _component_geometry(value: Any, label: str):
    if value is None:
        return GeometryCollection()
    if hasattr(value, "geom_type"):
        geometry = value
    elif isinstance(value, dict):
        try:
            geometry = shape(value)
        except (TypeError, ValueError, KeyError) as error:
            raise ValueError(f"{label} has invalid GeoJSON geometry.") from error
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        try:
            geometry = Polygon(value)
        except (TypeError, ValueError, IndexError) as error:
            raise ValueError(f"{label} has invalid polygon coordinates.") from error
    else:
        raise ValueError(f"{label} must be a GeoJSON geometry or coordinate ring.")
    if geometry.is_empty:
        return geometry
    if geometry.geom_type not in {"Polygon", "MultiPolygon"} or not geometry.is_valid:
        raise ValueError(f"{label} must be a valid Polygon or MultiPolygon.")
    return geometry


def _union(geometries: list, label: str):
    nonempty = [geometry for geometry in geometries if not geometry.is_empty]
    if not nonempty:
        return GeometryCollection()
    try:
        result = unary_union(nonempty)
    except GEOSException as error:
        raise ValueError(f"Unable to combine {label} geometry.") from error
    if not result.is_valid:
        raise ValueError(f"Combined {label} geometry is invalid.")
    return result


def _layout_component(layout: dict, keys: tuple[str, ...], label: str):
    geometries = []
    for key in keys:
        value = layout.get(key)
        if value is None:
            continue
        if isinstance(value, list):
            entries = value
        else:
            entries = [value]
        for index, item in enumerate(entries, start=1):
            if isinstance(item, dict):
                geometry_data = (
                    item
                    if "type" in item and "coordinates" in item
                    else item.get("geometry", item.get("boundary"))
                )
            else:
                geometry_data = item
            geometries.append(
                _component_geometry(geometry_data, f"{label} {key}[{index}]")
            )
    return _union(geometries, label)


def _plot_dimensions(polygon: Polygon) -> tuple[float, float]:
    rectangle = polygon.minimum_rotated_rectangle
    coordinates = list(rectangle.exterior.coords)
    edge_lengths = [
        math.hypot(
            coordinates[index + 1][0] - coordinates[index][0],
            coordinates[index + 1][1] - coordinates[index][1],
        )
        for index in range(4)
    ]
    return min(edge_lengths), max(edge_lengths)


def _finite_metric(value: Any) -> float | None:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    try:
        numeric = float(value)
    except (OverflowError, ValueError):
        return None
    return numeric if math.isfinite(numeric) else None


def compare_layouts(
    land_boundary: Sequence[Sequence[float]],
    layouts: list[dict[str, Any]],
    planning_constraints: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate, compare, and rank layouts without counting overlapping areas twice."""
    land = _validated_land(land_boundary)
    if not isinstance(layouts, list) or len(layouts) < 1:
        raise ValueError("At least one layout alternative is required.")

    layout_ids = []
    for index, layout in enumerate(layouts, start=1):
        if not isinstance(layout, dict):
            raise ValueError(f"Layout alternative {index} must be an object.")
        layout_ids.append(
            str(layout.get("layout_id") or layout.get("land_id") or f"layout_{index}")
        )
    duplicate_ids = {
        layout_id
        for layout_id in layout_ids
        if layout_ids.count(layout_id) > 1
    }

    reports = []
    for index, layout in enumerate(layouts, start=1):
        layout_id = layout_ids[index - 1]
        errors: list[str] = []
        if layout_id in duplicate_ids:
            errors.append(f"Duplicate layout ID: {layout_id}.")
        plots_data = layout.get("plots", [])
        if not isinstance(plots_data, list):
            raise ValueError(f"Layout '{layout_id}' plots must be a list.")

        plots = []
        dimensions = []
        for plot_index, plot_data in enumerate(plots_data, start=1):
            if not isinstance(plot_data, dict):
                errors.append(f"Plot {plot_index} must be an object.")
                continue
            try:
                polygon = _component_geometry(
                    plot_data.get("boundary", plot_data.get("coordinates")),
                    f"Plot {plot_index}",
                )
            except ValueError as error:
                errors.append(str(error))
                continue
            if polygon.is_empty or polygon.geom_type != "Polygon" or polygon.area <= 0:
                errors.append(f"Plot {plot_index} must have positive polygon area.")
                continue
            if not land.buffer(_AREA_TOLERANCE).covers(polygon):
                errors.append(f"Plot {plot_index} extends outside the land boundary.")
            actual_width, actual_length = _plot_dimensions(polygon)
            rectangle_area = polygon.minimum_rotated_rectangle.area
            if not math.isclose(
                rectangle_area, polygon.area, rel_tol=1e-7, abs_tol=_AREA_TOLERANCE
            ):
                errors.append(f"Plot {plot_index} is not rectangular.")
            reported_width = _finite_metric(plot_data.get("width"))
            reported_length = _finite_metric(plot_data.get("length"))
            reported_area = _finite_metric(plot_data.get("area"))
            if ("width" in plot_data) != ("length" in plot_data):
                errors.append(f"Plot {plot_index} must report both width and length.")
            if "width" in plot_data and reported_width is None:
                errors.append(f"Plot {plot_index} reported width must be finite.")
            if "length" in plot_data and reported_length is None:
                errors.append(f"Plot {plot_index} reported length must be finite.")
            if "area" in plot_data and reported_area is None:
                errors.append(f"Plot {plot_index} reported area must be finite.")
            if reported_width is not None and reported_length is not None:
                reported_dimensions = sorted((reported_width, reported_length))
                measured_dimensions = sorted((actual_width, actual_length))
                if any(
                    not math.isclose(
                        reported, measured, rel_tol=1e-7, abs_tol=_AREA_TOLERANCE
                    )
                    for reported, measured in zip(
                        reported_dimensions, measured_dimensions
                    )
                ):
                    errors.append(
                        f"Plot {plot_index} reported dimensions do not match its geometry."
                    )
            if reported_width is not None and not math.isclose(
                reported_width * reported_length
                if reported_length is not None else -1,
                polygon.area,
                rel_tol=1e-7,
                abs_tol=_AREA_TOLERANCE,
            ):
                errors.append(f"Plot {plot_index} reported dimensions do not match its geometry.")
            if reported_area is not None and not math.isclose(
                reported_area, polygon.area, rel_tol=1e-7, abs_tol=_AREA_TOLERANCE
            ):
                errors.append(f"Plot {plot_index} reported area does not match its geometry.")
            plot_id = str(plot_data.get("plot_id") or f"plot_{plot_index}")
            if any(existing_id == plot_id for existing_id, _ in plots):
                errors.append(f"Duplicate plot ID: {plot_id}.")
            plots.append((plot_id, polygon))
            dimensions.append(
                {
                    "plot_id": plot_id,
                    "width": float(reported_width if reported_width is not None else actual_width),
                    "length": float(reported_length if reported_length is not None else actual_length),
                    "area": float(polygon.area),
                }
            )

        road = _layout_component(layout, ("road", "roads", "road_geometry"), "road")
        setbacks = _layout_component(
            layout, ("setbacks", "setback_geometry"), "setback"
        )
        open_spaces = _layout_component(
            layout,
            (
                "common_areas",
                "parks",
                "gardens",
                "community_areas",
                "shared_areas",
                "areas",
                "park_geometry",
            ),
            "open-space",
        )
        for label, geometry in (
            ("Road", road),
            ("Setback", setbacks),
            ("Open space", open_spaces),
        ):
            if not geometry.is_empty and not land.buffer(_AREA_TOLERANCE).covers(geometry):
                errors.append(f"{label} geometry extends outside the land boundary.")

        for category, geometry in (("road", road), ("setback", setbacks), ("open space", open_spaces)):
            if not geometry.is_empty and not geometry.is_valid:
                errors.append(f"{category.capitalize()} geometry is invalid.")

        if road.intersection(setbacks).area > _AREA_TOLERANCE:
            errors.append("Road overlaps setback geometry.")
        if road.intersection(open_spaces).area > _AREA_TOLERANCE:
            errors.append("Road overlaps open-space geometry.")
        if setbacks.intersection(open_spaces).area > _AREA_TOLERANCE:
            errors.append("Setback overlaps open-space geometry.")
        if plots and (
            road.is_empty
            or not road.is_valid
            or road.geom_type != "Polygon"
            or not road.intersects(land.boundary)
        ):
            errors.append(
                "Road network must be one connected geometry that reaches the land boundary."
            )

        for plot_id, polygon in plots:
            if (
                road.is_empty
                or polygon.boundary.intersection(road.boundary).length
                <= _AREA_TOLERANCE
            ):
                errors.append(f"{plot_id} has no direct road frontage.")
            if polygon.intersection(road).area > _AREA_TOLERANCE:
                errors.append(f"{plot_id} overlaps road geometry.")
            if polygon.intersection(setbacks).area > _AREA_TOLERANCE:
                errors.append(f"{plot_id} overlaps setback geometry.")
            if polygon.intersection(open_spaces).area > _AREA_TOLERANCE:
                errors.append(f"{plot_id} overlaps open-space geometry.")
        road_accessible_plots = sum(
            not road.is_empty
            and polygon.boundary.intersection(road.boundary).length
            > _AREA_TOLERANCE
            for _, polygon in plots
        )
        if plots:
            tree = STRtree([polygon for _, polygon in plots])
            for first_index, (first_id, first) in enumerate(plots):
                for match in tree.query(first):
                    second_index = int(match)
                    if second_index <= first_index:
                        continue
                    second_id, second = plots[second_index]
                    if first.intersection(second).area > _AREA_TOLERANCE:
                        errors.append(f"{first_id} overlaps {second_id}.")

        land_geometry = land
        land_union = land
        road_in_land = road.intersection(land)
        setback_only = setbacks.intersection(land).difference(road_in_land)
        open_space_only = (
            open_spaces.intersection(land)
            .difference(road_in_land)
            .difference(setback_only)
        )
        buildable = (
            land_union.difference(road_in_land)
            .difference(setback_only)
            .difference(open_space_only)
        )
        plot_union = _union([polygon for _, polygon in plots], "plot")
        plot_area = float(plot_union.intersection(buildable).area)
        unused_area = float(max(0.0, buildable.area - plot_area))
        road_area = float(road_in_land.area)
        setback_area = float(setback_only.area)
        open_space_area = float(open_space_only.area)
        total_plots = len(plots)
        land_utilization = plot_area / land.area * 100
        buildable_utilization = plot_area / buildable.area * 100 if buildable.area else 0.0
        open_space_base = land.difference(road_in_land).difference(setback_only).area
        achieved_open_space = (
            open_space_area / open_space_base * 100 if open_space_base else 0.0
        )
        if abs(
            road_area + setback_area + open_space_area + plot_area + unused_area
            - land.area
        ) > 1e-6:
            errors.append("Area accounting does not equal total land area.")

        road_width = _finite_metric(layout.get("road_width"))
        road_item = layout.get("road")
        if road_width is None and isinstance(road_item, dict):
            road_width = _finite_metric(road_item.get("width"))
        setback_distance = _finite_metric(layout.get("setback_distance"))
        if setback_distance is None:
            setback_item = layout.get("setbacks")
            if isinstance(setback_item, dict):
                setback_distance = _finite_metric(setback_item.get("distance"))
        constraint_validation = validate_configurable_constraints(
            {
                "plots": [
                    {
                        "plot_id": plot_id,
                        "width": dimensions[plot_index]["width"],
                        "length": dimensions[plot_index]["length"],
                        "area": polygon.area,
                        "boundary": list(polygon.exterior.coords),
                    }
                    for plot_index, (plot_id, polygon) in enumerate(plots)
                ],
                "road_width": road_width,
                "setback_distance": setback_distance,
                "buildable_area": float(buildable.area),
                "achieved_open_space_percentage": achieved_open_space,
                "land_geometry": land_geometry,
                "road_geometry": road,
            },
            planning_constraints,
        )
        errors.extend(constraint_validation["errors"])

        ml_recommendation = layout.get("ml_recommendation")
        road_network = layout.get("road_network")
        road_network_configuration = (
            road_network.get("configuration")
            if isinstance(road_network, dict)
            else None
        )
        road_segments = (
            road_network.get("segments", [])
            if isinstance(road_network, dict)
            else []
        )
        orientation = layout.get(
            "selected_orientation", layout.get("orientation")
        )
        if isinstance(ml_recommendation, dict):
            if orientation == "normal":
                ml_score = _finite_metric(
                    ml_recommendation.get("normal_probability")
                )
            elif orientation == "rotated":
                ml_score = _finite_metric(
                    ml_recommendation.get("rotated_probability")
                )
            else:
                ml_score = _finite_metric(
                    ml_recommendation.get("selected_score")
                )
        else:
            ml_score = None
        reports.append(
            {
                "layout_id": layout_id,
                "is_valid": not errors,
                "evaluation_score": (
                    float(buildable_utilization) if not errors else None
                ),
                "score_basis": "buildable_area_utilization_percentage",
                "errors": errors,
                "warnings": constraint_validation["warnings"],
                "rule_results": constraint_validation["rule_results"],
                "metrics": {
                    "total_land_area": float(land.area),
                    "road_area": road_area,
                    "setback_area": setback_area,
                    "open_space_area": open_space_area,
                    "total_plot_area": plot_area,
                    "unused_area": unused_area,
                    "total_plots": total_plots,
                    "road_network_configuration": road_network_configuration,
                    "road_segment_count": (
                        len(road_segments) if isinstance(road_segments, list) else 0
                    ),
                    "road_accessible_plots": road_accessible_plots,
                    "road_accessibility_percentage": (
                        road_accessible_plots / total_plots * 100
                        if total_plots
                        else 0.0
                    ),
                    "land_utilization_percentage": float(land_utilization),
                    "buildable_area": float(buildable.area),
                    "buildable_area_utilization_percentage": float(buildable_utilization),
                    "plot_dimensions": dimensions,
                    "achieved_open_space_percentage": float(achieved_open_space),
                    "ml_recommendation_score": ml_score,
                },
                "suggestions": constraint_validation["suggestions"],
            }
        )

    valid_reports = [report for report in reports if report["is_valid"]]
    ranked = sorted(
        valid_reports,
        key=lambda report: (
            report["metrics"]["buildable_area_utilization_percentage"],
            report["metrics"]["total_plot_area"],
            report["metrics"]["total_plots"],
            -report["metrics"]["unused_area"],
        ),
        reverse=True,
    )
    ranking = [
        {
            "rank": rank,
            "layout_id": report["layout_id"],
            "evaluation_score": report["evaluation_score"],
        }
        for rank, report in enumerate(ranked, start=1)
    ]
    best = ranked[0] if ranked else None
    return {
        "is_valid_comparison": bool(valid_reports),
        "ranking": ranking,
        "recommended_layout_id": best["layout_id"] if best else None,
        "recommendation_reasons": (
            [
                "The recommended alternative passes geometry and configured rule validation.",
                "The evaluation score is buildable-area utilization percentage; ties are broken by total plot area, plot count, then lower unused area.",
                "Area accounting uses disjoint geometry differences, so overlaps are not counted twice.",
            ]
            if best
            else ["No alternative passed geometry and configured rule validation."]
        ),
        "warnings": (
            []
            if best
            else ["Invalid alternatives are retained in the report but cannot be recommended."]
        ),
        "alternatives": reports,
    }
