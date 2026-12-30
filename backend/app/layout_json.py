"""Validation for layout JSON artifacts consumed by the graphics module."""

from __future__ import annotations

import math
from typing import Any

from shapely.geometry import Point, Polygon, shape
from shapely.ops import unary_union
from shapely.strtree import STRtree


TOLERANCE = 1e-8


def _finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite number.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{label} must be a finite number.")
    return numeric


def _finite_coordinate_ring(value: Any, label: str) -> list[list[float]]:
    if not isinstance(value, list) or len(value) < 3:
        raise ValueError(f"{label} must contain at least three coordinate pairs.")
    ring = []
    for index, point in enumerate(value):
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError(
                f"{label} coordinate {index + 1} must contain x and y."
            )
        ring.append(
            [
                _finite_number(point[0], f"{label} x coordinate"),
                _finite_number(point[1], f"{label} y coordinate"),
            ]
        )
    return ring


def _geometry(value: Any, label: str, *, allow_empty: bool = False):
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a GeoJSON geometry object.")
    try:
        geometry = shape(value)
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"{label} has invalid GeoJSON geometry.") from error
    if geometry.is_empty and not allow_empty:
        raise ValueError(f"{label} must not be empty.")
    if geometry.geom_type not in {"Polygon", "MultiPolygon"}:
        raise ValueError(f"{label} must be a Polygon or MultiPolygon.")
    if not geometry.is_valid:
        raise ValueError(f"{label} geometry is invalid.")
    return geometry


def _line_geometry(value: Any, label: str):
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a GeoJSON line geometry.")
    try:
        geometry = shape(value)
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"{label} has invalid GeoJSON geometry.") from error
    if (
        geometry.is_empty
        or geometry.geom_type not in {"LineString", "MultiLineString"}
        or not geometry.is_valid
        or geometry.length <= 0
    ):
        raise ValueError(f"{label} must be a non-empty valid line geometry.")
    return geometry


def validate_layout_json(document: Any) -> dict[str, Any]:
    """Validate a generated base or subdivision JSON artifact.

    Single-land documents are valid with just boundary metadata. Layout
    documents must contain a complete, contained, non-overlapping rectangular
    plot list plus valid road, setback, and open-space components.
    """
    if not isinstance(document, dict):
        raise ValueError("Generated layout JSON must be an object.")
    if document.get("schema_version") not in {None, "1.0"}:
        raise ValueError("Unsupported layout schema_version.")
    if document.get("coordinate_system") != "local_meters":
        raise ValueError("Generated layout coordinates must use local_meters.")
    if document.get("coordinate_order") not in {None, "x_y"}:
        raise ValueError("Generated layout coordinates must use x_y order.")
    if document.get("units") != "meters":
        raise ValueError("Generated layout units must be meters.")

    boundary_value = document.get(
        "land_boundary",
        document.get("boundary"),
    )
    ring = _finite_coordinate_ring(boundary_value, "Land boundary")
    if len(ring) < 4:
        raise ValueError("Land boundary must contain at least four coordinate pairs.")
    land = Polygon(ring)
    if land.is_empty or not land.is_valid or land.area <= 0:
        raise ValueError("Land boundary must be a valid positive-area polygon.")

    for alias in ("land_boundary", "boundary"):
        if alias in document:
            alias_ring = _finite_coordinate_ring(document[alias], alias)
            if Polygon(alias_ring).area != land.area:
                raise ValueError(f"{alias} does not match the land boundary.")

    if "area" in document:
        area = _finite_number(document["area"], "Land area")
        if area <= 0 or not math.isclose(area, land.area, rel_tol=1e-7, abs_tol=TOLERANCE):
            raise ValueError("Land area does not match the land boundary.")
    if "land_area" in document:
        land_area = _finite_number(document["land_area"], "land_area")
        if not math.isclose(
            land_area,
            land.area,
            rel_tol=1e-7,
            abs_tol=TOLERANCE,
        ):
            raise ValueError("land_area does not match the land boundary.")
    if "perimeter" in document:
        perimeter = _finite_number(document["perimeter"], "Land perimeter")
        if perimeter <= 0 or not math.isclose(
            perimeter,
            land.length,
            rel_tol=1e-7,
            abs_tol=TOLERANCE,
        ):
            raise ValueError("Land perimeter does not match the land boundary.")

    if "plots" not in document:
        return {
            "is_valid": True,
            "layout_type": "single_land",
            "land_area": float(land.area),
            "total_plots": 0,
            "errors": [],
        }

    plots_value = document.get("plots")
    if not isinstance(plots_value, list):
        raise ValueError("plots must be an array.")

    plot_ids: set[str] = set()
    plot_polygons: list[tuple[str, Polygon]] = []
    total_plot_area = 0.0
    errors: list[str] = []

    for index, plot in enumerate(plots_value, start=1):
        if not isinstance(plot, dict):
            errors.append(f"Plot {index} must be an object.")
            continue
        plot_id = plot.get("plot_id")
        if not isinstance(plot_id, str) or not plot_id.strip():
            errors.append(f"Plot {index} is missing a plot_id.")
            continue
        if plot_id in plot_ids:
            errors.append(f"Duplicate plot ID: {plot_id}.")
            continue
        plot_ids.add(plot_id)

        try:
            ring = _finite_coordinate_ring(plot.get("boundary"), f"{plot_id} boundary")
            polygon = Polygon(ring)
        except ValueError as error:
            errors.append(str(error))
            continue
        if polygon.is_empty or not polygon.is_valid or polygon.area <= 0:
            errors.append(f"{plot_id} has invalid polygon geometry.")
            continue
        if not land.buffer(TOLERANCE).covers(polygon):
            errors.append(f"{plot_id} extends outside the land boundary.")

        width = _finite_number(plot.get("width"), f"{plot_id} width")
        length = _finite_number(plot.get("length"), f"{plot_id} length")
        area = _finite_number(plot.get("area"), f"{plot_id} area")
        perimeter = _finite_number(plot.get("perimeter"), f"{plot_id} perimeter")
        bounds = polygon.bounds
        if width <= 0 or length <= 0:
            errors.append(f"{plot_id} dimensions must be positive.")
        if not math.isclose(
            bounds[2] - bounds[0],
            width,
            rel_tol=1e-7,
            abs_tol=TOLERANCE,
        ) or not math.isclose(
            bounds[3] - bounds[1],
            length,
            rel_tol=1e-7,
            abs_tol=TOLERANCE,
        ):
            errors.append(f"{plot_id} reported dimensions do not match its boundary.")
        if not math.isclose(area, polygon.area, rel_tol=1e-7, abs_tol=TOLERANCE):
            errors.append(f"{plot_id} reported area does not match its boundary.")
        if not math.isclose(
            perimeter,
            polygon.length,
            rel_tol=1e-7,
            abs_tol=TOLERANCE,
        ):
            errors.append(f"{plot_id} reported perimeter does not match its boundary.")

        plot_polygons.append((plot_id, polygon))
        total_plot_area += polygon.area

    if plot_polygons:
        tree = STRtree([polygon for _, polygon in plot_polygons])
        for first_index, (first_id, first) in enumerate(plot_polygons):
            for match in tree.query(first):
                second_index = int(match)
                if second_index <= first_index:
                    continue
                second_id, second = plot_polygons[second_index]
                if first.intersection(second).area > TOLERANCE:
                    errors.append(f"{first_id} overlaps {second_id}.")

    road = None
    road_value = document.get("road")
    if road_value is not None:
        if not isinstance(road_value, dict):
            errors.append("Road must be an object.")
        else:
            width = _finite_number(road_value.get("width"), "Road width")
            if width <= 0:
                errors.append("Road width must be positive.")
            road = _geometry(
                road_value.get("geometry"),
                "Road",
            )
            if not land.buffer(TOLERANCE).covers(road):
                errors.append("Road extends outside the land boundary.")

    road_network_value = document.get("road_network")
    if road_network_value is not None:
        if not isinstance(road_network_value, dict):
            errors.append("Road network must be an object.")
        else:
            configuration = road_network_value.get("configuration")
            preference = road_network_value.get("preference")
            supported_networks = {
                "adaptive",
                "spine",
                "grid",
                "branching",
                "loop",
            }
            if configuration not in supported_networks:
                errors.append("Road-network configuration is unsupported.")
            if preference not in supported_networks | {"auto"}:
                errors.append("Road-network preference is unsupported.")
            if road_network_value.get("connected") is not True:
                errors.append("Road network must be marked connected.")
            entrance = road_network_value.get("entrance")
            if not isinstance(entrance, dict):
                errors.append("Road network must identify a proposed entrance.")
            else:
                coordinates = entrance.get("coordinates")
                try:
                    if not isinstance(coordinates, (list, tuple)) or len(coordinates) != 2:
                        raise ValueError("Road entrance must contain x and y.")
                    entrance_point = Point(
                        _finite_number(coordinates[0], "Road entrance x coordinate"),
                        _finite_number(coordinates[1], "Road entrance y coordinate"),
                    )
                except (TypeError, ValueError):
                    errors.append("Road entrance coordinates are invalid.")
                else:
                    if (
                        entrance.get("status") != "proposed"
                        or entrance.get("external_public_road_verified") is not False
                    ):
                        errors.append(
                            "Road entrance must remain labeled proposed and unverified."
                        )
                    if (
                        land.boundary.distance(entrance_point) > TOLERANCE
                        or road is None
                        or road.distance(entrance_point) > TOLERANCE
                    ):
                        errors.append(
                            "Proposed entrance must lie on the land boundary and connect to the road network."
                        )

            segments = road_network_value.get("segments")
            if not isinstance(segments, list) or not segments:
                errors.append("Road network must contain road segments.")
            else:
                segment_geometries = []
                supported_road_types = {
                    "primary_access",
                    "secondary",
                    "cross",
                }
                for index, segment in enumerate(segments, start=1):
                    if not isinstance(segment, dict):
                        errors.append(f"Road segment {index} must be an object.")
                        continue
                    if (
                        not isinstance(segment.get("road_id"), str)
                        or not segment["road_id"].strip()
                    ):
                        errors.append(f"Road segment {index} is missing its ID.")
                    if segment.get("road_type") not in supported_road_types:
                        errors.append(f"Road segment {index} has an unsupported type.")
                    width = _finite_number(
                        segment.get("width"), f"Road segment {index} width"
                    )
                    if width <= 0:
                        errors.append(f"Road segment {index} width must be positive.")
                    segment_geometry = _geometry(
                        segment.get("geometry"), f"Road segment {index}"
                    )
                    centerline = _line_geometry(
                        segment.get("centerline"),
                        f"Road segment {index} centerline",
                    )
                    if not land.buffer(TOLERANCE).covers(segment_geometry):
                        errors.append(
                            f"Road segment {index} extends outside the land boundary."
                        )
                    if centerline.distance(segment_geometry) > TOLERANCE:
                        errors.append(
                            f"Road segment {index} centerline is outside its road geometry."
                        )
                    reported_segment_area = _finite_number(
                        segment.get("area"), f"Road segment {index} area"
                    )
                    if not math.isclose(
                        reported_segment_area,
                        segment_geometry.area,
                        rel_tol=1e-7,
                        abs_tol=TOLERANCE,
                    ):
                        errors.append(
                            f"Road segment {index} area does not match its geometry."
                        )
                    segment_geometries.append(segment_geometry)

                if segment_geometries:
                    segment_union = unary_union(segment_geometries)
                    if road is None or segment_union.symmetric_difference(road).area > TOLERANCE:
                        errors.append(
                            "Road segments do not match the generated road geometry."
                        )
                    if segment_union.geom_type != "Polygon":
                        errors.append("Road segments must form one connected network.")

    setbacks = None
    setbacks_value = document.get("setbacks")
    if setbacks_value is not None:
        if not isinstance(setbacks_value, dict):
            errors.append("Setbacks must be an object.")
        else:
            distance = _finite_number(
                setbacks_value.get("distance"),
                "Setback distance",
            )
            if distance < 0:
                errors.append("Setback distance must be non-negative.")
            setbacks = _geometry(
                setbacks_value.get("geometry"),
                "Setback",
                allow_empty=True,
            )
            if not setbacks.is_empty and not land.buffer(TOLERANCE).covers(setbacks):
                errors.append("Setback geometry extends outside the land boundary.")

    common_areas = []
    for index, area in enumerate(document.get("common_areas", []), start=1):
        if not isinstance(area, dict):
            errors.append(f"Common area {index} must be an object.")
            continue
        common_id = area.get("common_area_id") or f"PARK_{index:03d}"
        common_area = _geometry(
            area.get("geometry"),
            f"Common area {common_id}",
        )
        if not land.buffer(TOLERANCE).covers(common_area):
            errors.append(f"Common area {common_id} extends outside the land boundary.")
        reported_area = _finite_number(
            area.get("area"),
            f"Common area {common_id} area",
        )
        if not math.isclose(
            reported_area,
            common_area.area,
            rel_tol=1e-7,
            abs_tol=TOLERANCE,
        ):
            errors.append(
                f"Common area {common_id} reported area does not match its geometry."
            )
        common_areas.append(common_area)

    common_union = unary_union(common_areas) if common_areas else None
    for plot_id, polygon in plot_polygons:
        if (
            road is None
            or road.is_empty
            or polygon.boundary.intersection(road.boundary).length
            <= TOLERANCE
        ):
            errors.append(f"{plot_id} has no direct road frontage.")
        if road is not None and polygon.intersection(road).area > TOLERANCE:
            errors.append(f"{plot_id} overlaps the road.")
        if setbacks is not None and polygon.intersection(setbacks).area > TOLERANCE:
            errors.append(f"{plot_id} overlaps the setback.")
        if common_union is not None and polygon.intersection(common_union).area > TOLERANCE:
            errors.append(f"{plot_id} overlaps a common area.")

    reported_total = document.get("total_plot_area")
    if reported_total is not None:
        numeric_total = _finite_number(reported_total, "total_plot_area")
        if not math.isclose(
            numeric_total,
            total_plot_area,
            rel_tol=1e-7,
            abs_tol=TOLERANCE,
        ):
            errors.append("total_plot_area does not match the plot geometries.")
    if total_plot_area > land.area + TOLERANCE:
        errors.append("Total plot area exceeds land area.")

    if errors:
        raise ValueError(
            "Generated layout JSON failed validation: " + " ".join(errors)
        )

    return {
        "is_valid": True,
        "layout_type": "subdivision",
        "land_area": float(land.area),
        "total_plots": len(plot_polygons),
        "errors": [],
    }
