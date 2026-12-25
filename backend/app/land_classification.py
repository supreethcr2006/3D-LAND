"""Geometry-derived land shape features and configurable classifications."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from shapely.geometry import Polygon


def _finite_positive(value: float | None, name: str) -> float | None:
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(f"{name} must be a finite positive number.") from error
    if not math.isfinite(numeric) or numeric <= 0:
        raise ValueError(f"{name} must be a finite positive number.")
    return numeric


def _relative_difference(first: float, second: float) -> float:
    scale = max(abs(first), abs(second), 1e-12)
    return abs(first - second) / scale


def _is_rectangular(coordinates: list[tuple[float, float]], tolerance: float) -> bool:
    if len(coordinates) != 4:
        return False
    edges = [
        (
            coordinates[(index + 1) % 4][0] - coordinates[index][0],
            coordinates[(index + 1) % 4][1] - coordinates[index][1],
        )
        for index in range(4)
    ]
    lengths = [math.hypot(dx, dy) for dx, dy in edges]
    if min(lengths) <= 0:
        return False
    for index in range(4):
        first = edges[index]
        second = edges[(index + 1) % 4]
        if abs(first[0] * second[0] + first[1] * second[1]) > (
            tolerance * lengths[index] * lengths[(index + 1) % 4]
        ):
            return False
    return (
        _relative_difference(lengths[0], lengths[2]) <= tolerance
        and _relative_difference(lengths[1], lengths[3]) <= tolerance
    )


def _is_regular_polygon(
    coordinates: list[tuple[float, float]], tolerance: float
) -> bool:
    count = len(coordinates)
    if count < 3:
        return False
    edges = [
        (
            coordinates[(index + 1) % count][0] - coordinates[index][0],
            coordinates[(index + 1) % count][1] - coordinates[index][1],
        )
        for index in range(count)
    ]
    lengths = [math.hypot(dx, dy) for dx, dy in edges]
    if min(lengths) <= 0 or max(lengths) - min(lengths) > tolerance * max(lengths):
        return False

    turns = []
    signs = set()
    for index, first in enumerate(edges):
        second = edges[(index + 1) % count]
        cross = first[0] * second[1] - first[1] * second[0]
        dot = first[0] * second[0] + first[1] * second[1]
        if abs(cross) <= 1e-15 * lengths[index] * lengths[(index + 1) % count]:
            return False
        signs.add(1 if cross > 0 else -1)
        turns.append(abs(math.atan2(cross, dot)))
    expected_turn = 2 * math.pi / count
    turn_tolerance = tolerance * max(expected_turn, 1e-6)
    return (
        len(signs) == 1
        and all(abs(turn - expected_turn) <= turn_tolerance for turn in turns)
    )


def classify_land(
    geometry: Polygon | Sequence[Sequence[float]],
    *,
    relative_tolerance: float = 1e-3,
    elongated_aspect_ratio: float = 3.0,
    complex_vertex_threshold: int = 8,
    small_area_max: float | None = None,
    large_area_min: float | None = None,
) -> dict[str, Any]:
    """Return measured land features and classifications.

    Area-size thresholds are intentionally caller-supplied because there is no
    universal definition of a small or large parcel. The elongation and
    boundary-complexity thresholds are configurable geometric heuristics.
    """
    try:
        tolerance = float(relative_tolerance)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("relative_tolerance must be finite and between 0 and 1.") from error
    if not math.isfinite(tolerance) or not 0 < tolerance <= 1:
        raise ValueError("relative_tolerance must be finite and between 0 and 1.")

    elongated_threshold = _finite_positive(
        elongated_aspect_ratio, "elongated_aspect_ratio"
    )
    small_threshold = _finite_positive(small_area_max, "small_area_max")
    large_threshold = _finite_positive(large_area_min, "large_area_min")
    if (
        small_threshold is not None
        and large_threshold is not None
        and small_threshold >= large_threshold
    ):
        raise ValueError("small_area_max must be less than large_area_min.")
    if (
        not isinstance(complex_vertex_threshold, int)
        or isinstance(complex_vertex_threshold, bool)
        or complex_vertex_threshold < 4
    ):
        raise ValueError("complex_vertex_threshold must be an integer >= 4.")

    try:
        polygon = geometry if isinstance(geometry, Polygon) else Polygon(geometry)
    except (TypeError, ValueError, IndexError, OverflowError) as error:
        raise ValueError("Land boundary must contain valid coordinate pairs.") from error

    if polygon.is_empty:
        raise ValueError("Land boundary must not be empty.")
    if not polygon.is_valid:
        raise ValueError("Land boundary geometry is invalid.")
    if not math.isfinite(polygon.area) or polygon.area <= 0:
        raise ValueError("Land area must be a finite positive number.")
    if not math.isfinite(polygon.length) or polygon.length <= 0:
        raise ValueError("Land perimeter must be a finite positive number.")

    exterior = list(polygon.exterior.coords)[:-1]
    min_x, min_y, max_x, max_y = polygon.bounds
    bounding_width = max_x - min_x
    bounding_length = max_y - min_y
    rotated_bounds = Polygon(exterior).minimum_rotated_rectangle
    rotated_edges = list(rotated_bounds.exterior.coords)
    rotated_dimensions = sorted(
        math.hypot(
            rotated_edges[index + 1][0] - rotated_edges[index][0],
            rotated_edges[index + 1][1] - rotated_edges[index][1],
        )
        for index in range(4)
    )
    short_dimension, long_dimension = rotated_dimensions[0], rotated_dimensions[-1]
    aspect_ratio = long_dimension / short_dimension if short_dimension > 0 else math.inf
    compactness = 4 * math.pi * polygon.area / (polygon.length ** 2)
    perimeter_irregularity = max(0.0, 1.0 - compactness)
    convex_hull_area = float(polygon.convex_hull.area)
    concavity_area = max(0.0, convex_hull_area - polygon.area)
    concavity_tolerance_area = max(polygon.area * 1e-12, 1e-12)
    is_concave = concavity_area > concavity_tolerance_area
    concavity_ratio = concavity_area / convex_hull_area if convex_hull_area else 0.0
    vertex_count = len(exterior) + sum(
        len(ring.coords) - 1 for ring in polygon.interiors
    )
    has_holes = bool(polygon.interiors)
    is_rectangle = not has_holes and _is_rectangular(exterior, tolerance)
    side_lengths = [
        math.hypot(
            exterior[(index + 1) % len(exterior)][0] - exterior[index][0],
            exterior[(index + 1) % len(exterior)][1] - exterior[index][1],
        )
        for index in range(len(exterior))
    ]
    is_square = (
        is_rectangle
        and _relative_difference(min(side_lengths), max(side_lengths)) <= tolerance
    )
    is_regular = (
        not has_holes and _is_regular_polygon(exterior, tolerance)
    )

    classifications = [
        "regular_polygon" if is_regular else "irregular_polygon"
    ]
    if is_rectangle:
        classifications.append("rectangular")
    if is_square:
        classifications.append("square")
    classifications.append("concave" if is_concave else "convex")
    if aspect_ratio >= elongated_threshold:
        classifications.append("narrow_or_elongated")
    if has_holes or vertex_count >= complex_vertex_threshold:
        classifications.append("complex_or_unusual")
    if small_threshold is not None and polygon.area <= small_threshold:
        classifications.append("small_area")
    if large_threshold is not None and polygon.area >= large_threshold:
        classifications.append("large_area")

    explanations = {
        "regular_polygon": (
            "All boundary edges and turning angles meet the configured "
            "regular-polygon tolerance."
        ),
        "irregular_polygon": (
            "The boundary does not meet the configured regular-polygon "
            "edge-length and turning-angle tolerances."
        ),
        "rectangular": (
            "The four-sided boundary has perpendicular adjacent edges and "
            "matching opposite edge lengths within the configured tolerance."
        ),
        "square": (
            "The boundary is rectangular and its side lengths match within "
            "the configured tolerance."
        ),
        "concave": (
            "The polygon area is measurably smaller than its convex hull area."
        ),
        "convex": (
            "The polygon area matches its convex hull area within numerical "
            "geometry tolerance."
        ),
        "narrow_or_elongated": (
            "The minimum-rotated-rectangle aspect ratio meets or exceeds the "
            "configured elongated threshold."
        ),
        "complex_or_unusual": (
            "The boundary has a hole or meets the configured vertex-count "
            "threshold."
        ),
        "small_area": "The measured area is at or below small_area_max.",
        "large_area": "The measured area is at or above large_area_min.",
    }

    return {
        "classifications": classifications,
        "explanations": {
            classification: explanations[classification]
            for classification in classifications
        },
        "features": {
            "area": float(polygon.area),
            "perimeter": float(polygon.length),
            "bounding_box": {
                "min_x": float(min_x),
                "min_y": float(min_y),
                "max_x": float(max_x),
                "max_y": float(max_y),
                "width": float(bounding_width),
                "length": float(bounding_length),
            },
            "minimum_rotated_rectangle_dimensions": {
                "short": float(short_dimension),
                "long": float(long_dimension),
            },
            "aspect_ratio": float(aspect_ratio),
            "boundary_vertex_count": vertex_count,
            "hole_count": len(polygon.interiors),
            "convex_hull_area": convex_hull_area,
            "concavity_area": float(concavity_area),
            "concavity_tolerance_area": float(concavity_tolerance_area),
            "concavity_ratio": float(concavity_ratio),
            "compactness": float(compactness),
            "perimeter_irregularity": float(perimeter_irregularity),
            "is_regular_polygon": is_regular,
            "is_rectangle": is_rectangle,
            "is_square": is_square,
            "is_concave": is_concave,
            "is_convex": not is_concave,
        },
        "classification_criteria": {
            "relative_tolerance": tolerance,
            "elongated_aspect_ratio": elongated_threshold,
            "complex_vertex_threshold": complex_vertex_threshold,
            "small_area_max": small_threshold,
            "large_area_min": large_threshold,
        },
    }
