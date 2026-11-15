
from shapely.geometry import Polygon

from app.subdivision import (
    subdivide_rectangular_land,
    subdivide_irregular_land,
    validate_subdivision,
    subdivide_land_optimized,
)


# --------------------------------------------------
# 1. RECTANGULAR LAND SUBDIVISION
# --------------------------------------------------

def test_rectangular_land_subdivision():
    boundary = [
        (0, 0),
        (30, 0),
        (30, 20),
        (0, 20),
    ]

    result = subdivide_rectangular_land(
        boundary, 10, 10
    )

    assert result["land_area"] == 600
    assert result["total_plots"] == 6
    assert result["remaining_area"] == 0


def test_rectangular_land_with_leftover_area():
    boundary = [
        (0, 0),
        (25, 0),
        (25, 20),
        (0, 20),
    ]

    result = subdivide_rectangular_land(
        boundary, 10, 10
    )

    assert result["total_plots"] == 4
    assert result["remaining_area"] == 100


def test_invalid_plot_dimensions():
    boundary = [
        (0, 0),
        (20, 0),
        (20, 20),
        (0, 20),
    ]

    try:
        subdivide_rectangular_land(boundary, 0, 10)
        assert False, "Expected ValueError"
    except ValueError:
        pass


# --------------------------------------------------
# 2. IRREGULAR LAND SUBDIVISION
# --------------------------------------------------

def test_irregular_land_subdivision():
    boundary = [
        (0, 0),
        (20, 0),
        (20, 10),
        (10, 10),
        (10, 20),
        (0, 20),
    ]

    result = subdivide_irregular_land(
        boundary, 10, 10
    )

    assert result["land_area"] == 300
    assert result["total_plots"] == 3
    assert result["remaining_area"] == 0

    land = Polygon(boundary)

    for plot_data in result["plots"]:
        plot = Polygon(plot_data["boundary"])
        assert land.covers(plot)


def test_irregular_land_with_remaining_area():
    boundary = [
        (0, 0),
        (20, 0),
        (20, 10),
        (10, 10),
        (10, 20),
        (0, 20),
    ]

    result = subdivide_irregular_land(
        boundary, 6, 6
    )

    assert result["total_plots"] > 0
    assert result["remaining_area"] > 0
    assert result["remaining_area"] < result["land_area"]


def test_irregular_land_invalid_dimensions():
    boundary = [
        (0, 0),
        (20, 0),
        (20, 10),
        (10, 10),
        (10, 20),
        (0, 20),
    ]

    try:
        subdivide_irregular_land(boundary, 0, 10)
        assert False, "Expected ValueError"
    except ValueError:
        pass


# --------------------------------------------------
# 3. PLOT VALIDATION
# --------------------------------------------------

def test_validate_valid_subdivision():
    boundary = [
        (0, 0),
        (20, 0),
        (20, 20),
        (0, 20),
    ]

    result = subdivide_rectangular_land(
        boundary, 10, 10
    )

    validation = validate_subdivision(
        boundary,
        result["plots"],
        10,
        10,
    )

    assert validation["is_valid"] is True
    assert validation["total_plots_checked"] == 4
    assert validation["errors"] == []


def test_validate_overlapping_plots():
    boundary = [
        (0, 0),
        (20, 0),
        (20, 20),
        (0, 20),
    ]

    plots = [
        {
            "plot_id": "PLOT_001",
            "width": 10,
            "length": 10,
            "boundary": [
                (0, 0), (10, 0), (10, 10), (0, 10)
            ],
        },
        {
            "plot_id": "PLOT_002",
            "width": 10,
            "length": 10,
            "boundary": [
                (5, 0), (15, 0), (15, 10), (5, 10)
            ],
        },
    ]

    result = validate_subdivision(
        boundary, plots, 10, 10
    )

    assert result["is_valid"] is False
    assert any(
        "overlaps" in error for error in result["errors"]
    )


def test_validate_plot_outside_land():
    boundary = [
        (0, 0),
        (20, 0),
        (20, 20),
        (0, 20),
    ]

    plots = [
        {
            "plot_id": "PLOT_001",
            "width": 10,
            "length": 10,
            "boundary": [
                (15, 15), (25, 15), (25, 25), (15, 25)
            ],
        }
    ]

    result = validate_subdivision(
        boundary, plots, 10, 10
    )

    assert result["is_valid"] is False
    assert any(
        "outside" in error for error in result["errors"]
    )


# --------------------------------------------------
# 4. OPTIMIZED PLOT ORIENTATION
# --------------------------------------------------

def test_optimized_subdivision_returns_orientation():
    boundary = [
        (0, 0),
        (30, 0),
        (30, 20),
        (0, 20),
    ]

    result = subdivide_land_optimized(
        boundary, 10, 15
    )

    assert result["orientation"] in ["normal", "rotated"]
    assert result["total_plots"] > 0
    assert 0 <= result["utilization_percentage"] <= 100


def test_optimized_subdivision_calculates_utilization():
    boundary = [
        (0, 0),
        (20, 0),
        (20, 20),
        (0, 20),
    ]

    result = subdivide_land_optimized(
        boundary, 10, 10
    )

    assert result["total_plots"] == 4
    assert result["remaining_area"] == 0
    assert result["utilization_percentage"] == 100

from app.subdivision import plan_roads_and_setbacks


def test_road_and_setback_planning():
    boundary = [
        (0, 0),
        (40, 0),
        (40, 30),
        (0, 30),
    ]

    result = plan_roads_and_setbacks(
        boundary,
        road_width=4,
        setback_distance=2,
    )

    assert result["land_area"] == 1200
    assert result["road_area"] == 160
    assert result["buildable_area"] > 0
    assert result["available_plot_area"] >= 0


def test_invalid_road_width():
    boundary = [
        (0, 0),
        (40, 0),
        (40, 30),
        (0, 30),
    ]

    try:
        plan_roads_and_setbacks(boundary, 0, 2)
        assert False, "Expected ValueError"
    except ValueError:
        pass
