
import pytest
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


RECTANGULAR_LAND_DIMENSIONS = [(20, 10), (30, 15), (40, 25), (12, 8)]
PLOT_DIMENSIONS = [(5, 5), (5, 10), (6, 12), (10, 15)]


@pytest.mark.parametrize("land_width,land_length", RECTANGULAR_LAND_DIMENSIONS)
@pytest.mark.parametrize("plot_width,plot_length", PLOT_DIMENSIONS)
def test_rectangular_dimension_matrix(
    land_width, land_length, plot_width, plot_length
):
    boundary = [
        (0, 0),
        (land_width, 0),
        (land_width, land_length),
        (0, land_length),
    ]

    result = subdivide_rectangular_land(boundary, plot_width, plot_length)
    land = Polygon(boundary)
    expected_count = (land_width // plot_width) * (land_length // plot_length)

    assert result["total_plots"] == expected_count
    assert result["remaining_area"] == pytest.approx(
        land.area - expected_count * plot_width * plot_length
    )
    assert all(plot["width"] == plot_width for plot in result["plots"])
    assert all(plot["length"] == plot_length for plot in result["plots"])
    assert all(plot["area"] == pytest.approx(plot_width * plot_length) for plot in result["plots"])
    for index, plot_data in enumerate(result["plots"]):
        plot = Polygon(plot_data["boundary"])
        min_x, min_y, max_x, max_y = plot.bounds
        assert plot.is_valid
        assert land.covers(plot)
        assert plot.area == pytest.approx(plot_width * plot_length)
        assert max_x - min_x == pytest.approx(plot_width)
        assert max_y - min_y == pytest.approx(plot_length)
        assert all(
            plot.intersection(Polygon(other["boundary"])).area == pytest.approx(0)
            for other in result["plots"][index + 1 :]
        )


IRREGULAR_BOUNDARIES = [
    pytest.param(
        [(0, 0), (12, 0), (12, 8), (6, 10), (0, 8)],
        id="five-points",
    ),
    pytest.param(
        [(0, 0), (20, 0), (20, 10), (10, 10), (10, 20), (0, 20)],
        id="six-points-concave",
    ),
    pytest.param(
        [(0, 0), (16, 0), (16, 5), (11, 5), (11, 10), (6, 10), (6, 15), (0, 15)],
        id="eight-points-concave",
    ),
    pytest.param(
        [(0, 0), (18, 1), (17, 8), (12, 7), (10, 13), (2, 12)],
        id="uneven-concave",
    ),
]


@pytest.mark.parametrize("boundary", IRREGULAR_BOUNDARIES)
def test_irregular_land_generates_only_complete_valid_plots(boundary):
    land = Polygon(boundary)
    result = subdivide_irregular_land(boundary, 2, 2)
    plots = [Polygon(plot["boundary"]) for plot in result["plots"]]

    assert land.is_valid
    assert all(plot.is_valid and land.covers(plot) for plot in plots)
    assert all(plot.area == pytest.approx(4) for plot in plots)
    assert all(
        (plot.bounds[2] - plot.bounds[0], plot.bounds[3] - plot.bounds[1]) == (2, 2)
        for plot in plots
    )
    assert result["remaining_area"] == pytest.approx(
        land.area - sum(plot.area for plot in plots)
    )
    for index, plot in enumerate(plots):
        assert all(
            plot.intersection(other).area == pytest.approx(0)
            for other in plots[index + 1 :]
        )


@pytest.mark.parametrize(
    "plot_width,plot_length",
    [(-1, 2), (1, 0), (float("inf"), 2)],
)
@pytest.mark.parametrize(
    "subdivider",
    [subdivide_rectangular_land, subdivide_irregular_land],
)
def test_invalid_plot_dimensions_raise_value_error(
    subdivider, plot_width, plot_length
):
    boundary = [(0, 0), (10, 0), (10, 10), (0, 10)]
    with pytest.raises(ValueError, match="dimensions"):
        subdivider(boundary, plot_width, plot_length)


@pytest.mark.parametrize(
    "boundary",
    [
        pytest.param(None, id="missing-boundary"),
        pytest.param([], id="no-points"),
        pytest.param([(0, 0), (10, 0), (10, 0), (0, 10)], id="duplicate-point"),
        pytest.param([(0, 0), (10, 10), (0, 10), (10, 0)], id="self-intersection"),
        pytest.param([(0, 0), (1, 1), (2, 2), (0, 0)], id="zero-area"),
        pytest.param([(0, 0), (1,), (1, 1), (0, 1)], id="malformed-coordinate"),
    ],
)
@pytest.mark.parametrize(
    "subdivider",
    [subdivide_rectangular_land, subdivide_irregular_land],
)
def test_invalid_land_boundaries_raise_meaningful_value_error(subdivider, boundary):
    with pytest.raises(ValueError, match="boundary|Boundary|land|Land"):
        subdivider(boundary, 1, 1)


def test_extremely_large_plots_leave_rectangular_land_unused():
    boundary = [(0, 0), (10, 0), (10, 10), (0, 10)]
    result = subdivide_rectangular_land(boundary, 1e300, 1e300)

    assert result["total_plots"] == 0
    assert result["plots"] == []
    assert result["remaining_area"] == pytest.approx(100)


def test_optimized_layout_selects_the_orientation_with_more_plots():
    boundary = [(0, 0), (30, 0), (30, 20), (0, 20)]
    normal = subdivide_irregular_land(boundary, 10, 15)
    rotated = subdivide_irregular_land(boundary, 15, 10)
    result = subdivide_land_optimized(boundary, 10, 15)

    assert normal["total_plots"] == 3
    assert rotated["total_plots"] == 4
    assert result["orientation"] == "rotated"
    assert result["total_plots"] == rotated["total_plots"]
    assert result["utilization_percentage"] == pytest.approx(100)
    assert all(
        (plot["width"], plot["length"]) in {(10, 15), (15, 10)}
        for plot in result["plots"]
    )
    for plot_data in result["plots"]:
        plot = Polygon(plot_data["boundary"])
        min_x, min_y, max_x, max_y = plot.bounds
        assert plot.area == pytest.approx(150)
        assert (max_x - min_x, max_y - min_y) in {(10, 15), (15, 10)}


@pytest.mark.parametrize(
    "boundary,road_width,setback_distance",
    [
        pytest.param(
            [(0, 0), (10, 0), (10, 8), (0, 8)], 1, 0.5, id="small-rectangle"
        ),
        pytest.param(
            [(0, 0), (100, 0), (100, 80), (0, 80)], 8, 5, id="large-rectangle"
        ),
        pytest.param(
            [(0, 0), (40, 0), (30, 30), (10, 30)], 4, 2, id="uneven-trapezoid"
        ),
    ],
)
def test_roads_and_setbacks_are_valid_and_area_accounting_is_consistent(
    boundary, road_width, setback_distance
):
    land = Polygon(boundary)
    result = plan_roads_and_setbacks(boundary, road_width, setback_distance)
    road = result["road_geometry"]
    buildable = land.buffer(-setback_distance)
    setback_zone = land.difference(buildable)
    available = result["available_geometry"]

    assert road.is_valid
    assert buildable.is_valid
    assert available.is_valid
    assert road.difference(land).area == pytest.approx(0, abs=1e-8)
    assert result["road_area"] == pytest.approx(road.area)
    assert result["buildable_area"] == pytest.approx(buildable.area)
    assert result["available_plot_area"] == pytest.approx(
        buildable.difference(road).area
    )
    assert available.intersection(road).area == pytest.approx(0, abs=1e-8)
    assert available.intersection(setback_zone).area == pytest.approx(0, abs=1e-8)

    setback_only_area = setback_zone.difference(road).area
    accounted_area = setback_only_area + road.area + available.area
    assert accounted_area == pytest.approx(land.area)


def test_setback_that_removes_all_buildable_land_raises_value_error():
    boundary = [(0, 0), (10, 0), (10, 8), (0, 8)]
    with pytest.raises(ValueError, match="Setback"):
        plan_roads_and_setbacks(boundary, road_width=2, setback_distance=5)


def test_overlapping_road_and_setback_areas_are_not_double_counted():
    boundary = [(0, 0), (40, 0), (30, 30), (10, 30)]
    land = Polygon(boundary)
    result = plan_roads_and_setbacks(boundary, road_width=4, setback_distance=2)
    setback_zone = land.difference(land.buffer(-2))
    road = result["road_geometry"]

    assert setback_zone.intersection(road).area > 0
    unique_setback_area = setback_zone.difference(road).area
    assert (
        unique_setback_area
        + result["road_area"]
        + result["available_plot_area"]
    ) == pytest.approx(land.area)


def test_road_and_setback_planner_rejects_missing_boundary():
    with pytest.raises(ValueError, match="boundary|Boundary|land|Land"):
        plan_roads_and_setbacks(None, road_width=2, setback_distance=1)
