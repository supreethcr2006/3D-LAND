import math

import pytest
from shapely.geometry import Polygon

from app.land_classification import classify_land


def test_classifies_square_and_reports_shape_features():
    result = classify_land([(0, 0), (10, 0), (10, 10), (0, 10)])

    assert {"regular_polygon", "rectangular", "square"} <= set(
        result["classifications"]
    )
    assert result["features"]["area"] == pytest.approx(100)
    assert result["features"]["perimeter"] == pytest.approx(40)
    assert result["features"]["aspect_ratio"] == pytest.approx(1)
    assert result["features"]["compactness"] == pytest.approx(math.pi / 4)


def test_classifies_rotated_rectangle_using_true_rectangle_dimensions():
    result = classify_land(
        Polygon([(0, 0), (4, 4), (2, 6), (-2, 2)])
    )

    assert {"irregular_polygon", "rectangular"} <= set(result["classifications"])
    assert "square" not in result["classifications"]
    assert result["features"]["minimum_rotated_rectangle_dimensions"] == {
        "short": pytest.approx(2 * math.sqrt(2)),
        "long": pytest.approx(4 * math.sqrt(2)),
    }
    assert result["features"]["aspect_ratio"] == pytest.approx(2)


def test_classifies_irregular_elongated_and_complex_boundary():
    result = classify_land(
        [(0, 0), (30, 0), (30, 4), (15, 5), (0, 4)],
        complex_vertex_threshold=5,
    )

    assert "irregular_polygon" in result["classifications"]
    assert "narrow_or_elongated" in result["classifications"]
    assert "complex_or_unusual" in result["classifications"]
    assert result["features"]["boundary_vertex_count"] == 5


def test_classifies_concave_polygons_and_explains_the_classification():
    result = classify_land(
        [(0, 0), (4, 0), (4, 1), (1, 1), (1, 4), (0, 4)]
    )

    assert "concave" in result["classifications"]
    assert "convex" not in result["classifications"]
    assert result["features"]["is_concave"] is True
    assert result["features"]["concavity_area"] == pytest.approx(4.5)
    assert result["explanations"]["concave"]
    assert set(result["explanations"]) == set(result["classifications"])


def test_area_classes_require_caller_supplied_thresholds():
    boundary = [(0, 0), (10, 0), (10, 10), (0, 10)]
    default = classify_land(boundary)
    configured = classify_land(boundary, small_area_max=100, large_area_min=1000)
    large = classify_land(boundary, large_area_min=100)

    assert "small_area" not in default["classifications"]
    assert "small_area" in configured["classifications"]
    assert "large_area" in large["classifications"]


@pytest.mark.parametrize(
    "geometry",
    [
        Polygon(),
        [(0, 0), (2, 2), (0, 2), (2, 0)],
        [(0, 0), (1, 0)],
    ],
)
def test_rejects_empty_invalid_or_malformed_land(geometry):
    with pytest.raises(ValueError):
        classify_land(geometry)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"relative_tolerance": 0},
        {"elongated_aspect_ratio": float("inf")},
        {"complex_vertex_threshold": 3},
        {"small_area_max": 10, "large_area_min": 5},
    ],
)
def test_rejects_invalid_classification_configuration(kwargs):
    with pytest.raises(ValueError):
        classify_land([(0, 0), (10, 0), (10, 10), (0, 10)], **kwargs)
