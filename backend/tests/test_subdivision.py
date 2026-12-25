
import json
import pytest
from shapely.geometry import Polygon, shape

from app.subdivision import (
    subdivide_rectangular_land,
    subdivide_irregular_land,
    validate_subdivision,
    subdivide_land_optimized,
    subdivide_land_with_roads_and_setbacks,
    regenerate_land_layout,
    export_land_layout_json,
    generate_mixed_size_layout,
    customize_layout_plot,
    _validate_layout_geometry,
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


@pytest.mark.parametrize(
    "field,value,error_fragment",
    [
        ("width", 9, "Incorrect width"),
        ("length", 9, "Incorrect length"),
        ("area", 99, "Incorrect reported area"),
        ("perimeter", 39, "Incorrect reported perimeter"),
        ("area", float("nan"), "Missing or invalid reported area"),
    ],
)
def test_validate_subdivision_rejects_incorrect_plot_metrics(
    field, value, error_fragment
):
    boundary = [(0, 0), (20, 0), (20, 20), (0, 20)]
    plot = {
        "plot_id": "PLOT_001",
        "width": 10,
        "length": 10,
        "area": 100,
        "perimeter": 40,
        "boundary": [[0, 0], [10, 0], [10, 10], [0, 10]],
    }
    plot[field] = value

    validation = validate_subdivision(boundary, [plot], 10, 10)

    assert validation["is_valid"] is False
    assert any(error_fragment in error for error in validation["errors"])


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


@pytest.mark.parametrize(
    "plot_width,plot_length,road_width,setback_distance",
    [
        pytest.param(5, 5, 2, 1, id="small-plots-narrow-road"),
        pytest.param(6, 8, 4, 2, id="medium-plots-medium-road"),
        pytest.param(10, 5, 6, 3, id="wide-road"),
    ],
)
def test_road_aware_rectangular_subdivision_respects_buildable_geometry(
    plot_width, plot_length, road_width, setback_distance
):
    boundary = [(0, 0), (40, 0), (40, 30), (0, 30)]
    land = Polygon(boundary)
    result = subdivide_land_with_roads_and_setbacks(
        boundary, plot_width, plot_length, road_width, setback_distance
    )
    plots = [Polygon(plot["boundary"]) for plot in result["plots"]]
    road = result["road_geometry"]
    setback_zone = land.difference(land.buffer(-setback_distance))

    assert result["total_plots"] == len(plots)
    assert all(result["available_geometry"].covers(plot) for plot in plots)
    assert all(plot.is_valid for plot in plots)
    assert all(plot.area == pytest.approx(plot_width * plot_length) for plot in plots)
    assert all(plot.intersection(road).area == pytest.approx(0) for plot in plots)
    assert all(
        plot.intersection(setback_zone).area == pytest.approx(0)
        for plot in plots
    )
    for index, plot in enumerate(plots):
        assert all(
            plot.intersection(other).area == pytest.approx(0)
            for other in plots[index + 1 :]
        )
    assert result["total_plot_area"] == pytest.approx(
        sum(plot.area for plot in plots)
    )
    assert result["orientation"] in {"normal", "rotated"}
    assert (result["plot_width"], result["plot_length"]) in {
        (plot_width, plot_length),
        (plot_length, plot_width),
    }
    for plot_data, plot in zip(result["plots"], plots):
        min_x, min_y, max_x, max_y = plot.bounds
        assert plot_data["plot_id"]
        assert plot_data["area"] == pytest.approx(plot.area)
        assert max_x - min_x == pytest.approx(plot_data["width"])
        assert max_y - min_y == pytest.approx(plot_data["length"])
    assert result["unused_area"] == pytest.approx(
        result["buildable_area"] - result["total_plot_area"]
    )
    assert result["setback_only_area"] == pytest.approx(
        setback_zone.difference(road).area
    )
    assert (
        result["road_area"]
        + result["setback_only_area"]
        + result["buildable_area"]
    ) == pytest.approx(land.area)


def test_road_aware_subdivision_supports_concave_irregular_land():
    boundary = [
        (0, 0),
        (30, 0),
        (30, 10),
        (18, 10),
        (18, 20),
        (0, 20),
    ]
    land = Polygon(boundary)
    result = subdivide_land_with_roads_and_setbacks(
        boundary, plot_width=3, plot_length=4, road_width=2, setback_distance=1
    )

    assert result["total_plots"] > 0
    assert all(
        result["available_geometry"].covers(Polygon(plot["boundary"]))
        for plot in result["plots"]
    )
    assert result["land_area"] == pytest.approx(land.area)
    assert (
        result["road_area"]
        + result["setback_only_area"]
        + result["buildable_area"]
    ) == pytest.approx(land.area)


def test_road_aware_subdivision_handles_disconnected_buildable_regions():
    boundary = [
        (0, 0),
        (8, 0),
        (8, 4),
        (12, 4),
        (12, 0),
        (20, 0),
        (20, 10),
        (12, 10),
        (12, 6),
        (8, 6),
        (8, 10),
        (0, 10),
    ]
    result = subdivide_land_with_roads_and_setbacks(
        boundary, plot_width=2, plot_length=2, road_width=2, setback_distance=0
    )
    available = result["available_geometry"]
    plots = [Polygon(plot["boundary"]) for plot in result["plots"]]

    assert available.geom_type == "MultiPolygon"
    assert len(available.geoms) > 1
    assert result["total_plots"] > 0
    assert all(available.covers(plot) for plot in plots)
    assert all(plot.is_valid for plot in plots)
    assert all(
        first.intersection(second).area == pytest.approx(0)
        for index, first in enumerate(plots)
        for second in plots[index + 1 :]
    )


def test_road_aware_subdivision_returns_empty_layout_when_road_uses_all_land():
    boundary = [(0, 0), (10, 0), (10, 10), (0, 10)]
    result = subdivide_land_with_roads_and_setbacks(
        boundary, plot_width=2, plot_length=2, road_width=20, setback_distance=0
    )

    assert result["available_geometry"].is_empty
    assert result["total_plots"] == 0
    assert result["plots"] == []
    assert result["total_plot_area"] == 0
    assert result["buildable_area"] == 0
    assert result["unused_area"] == 0
    assert result["road_area"] == pytest.approx(result["land_area"])


def test_road_aware_subdivision_rejects_invalid_plot_dimensions():
    boundary = [(0, 0), (10, 0), (10, 10), (0, 10)]
    with pytest.raises(ValueError, match="Plot dimensions"):
        subdivide_land_with_roads_and_setbacks(
            boundary, plot_width=0, plot_length=2, road_width=2, setback_distance=1
        )


def test_regenerate_land_layout_returns_valid_fresh_layout():
    boundary = [(0, 0), (40, 0), (40, 30), (0, 30)]
    initial = regenerate_land_layout(
        boundary, 5, 5, road_width=2, setback_distance=1, land_id="LAND_001"
    )
    updated = regenerate_land_layout(
        boundary, 4, 6, road_width=4, setback_distance=2, land_id="LAND_001"
    )

    assert initial["validation"]["is_valid"] is True
    assert updated["validation"]["is_valid"] is True
    assert initial["land_id"] == updated["land_id"] == "LAND_001"
    assert (updated["requested_plot_width"], updated["requested_plot_length"]) == (4, 6)
    assert updated["road_width"] == 4
    assert updated["setback_distance"] == 2
    assert updated["road_area"] != initial["road_area"]
    assert updated["buildable_area"] != initial["buildable_area"]
    assert updated["plots"] is not initial["plots"]
    assert [plot["plot_id"] for plot in updated["plots"]] == [
        f"PLOT_{index:03d}" for index in range(1, updated["total_plots"] + 1)
    ]


def test_multiple_regenerations_use_the_original_boundary_without_stale_plots():
    boundary = [(0, 0), (30, 0), (30, 20), (0, 20)]
    first = regenerate_land_layout(boundary, 5, 5, 2, 1)
    second = regenerate_land_layout(boundary, 10, 5, 4, 2)
    third = regenerate_land_layout(boundary, 3, 4, 1, 0.5)

    for result in (first, second, third):
        assert result["validation"]["is_valid"] is True
        assert result["land_area"] == pytest.approx(600)
        assert all(
            Polygon(plot["boundary"]).is_valid for plot in result["plots"]
        )
    assert first["plots"] is not second["plots"]
    assert second["plots"] is not third["plots"]
    assert second["road_width"] == 4
    assert third["road_width"] == 1
    assert second["setback_distance"] == 2
    assert third["setback_distance"] == 0.5


def test_regeneration_recalculates_open_space_and_recommendation():
    boundary = [(0, 0), (40, 0), (40, 30), (0, 30)]
    initial = regenerate_land_layout(boundary, 5, 6, 2, 1, open_space_percentage=0)
    updated = regenerate_land_layout(boundary, 5, 6, 2, 1, open_space_percentage=25)

    assert initial["park_area"] == 0
    assert initial["achieved_open_space_percentage"] == 0
    assert updated["park_area"] > initial["park_area"]
    assert updated["requested_open_space_percentage"] == 25
    assert updated["achieved_open_space_percentage"] == pytest.approx(25)
    assert updated["plots"] is not initial["plots"]
    assert updated["recommendation"] is not initial["recommendation"]
    assert updated["recommendation"]["open_space_achieved_percentage"] == pytest.approx(25)
    assert updated["validation"]["is_valid"] is True


@pytest.mark.parametrize(
    "plot_width,plot_length,road_width,setback_distance",
    [
        (0, 5, 2, 1),
        (5, -1, 2, 1),
        (5, 5, 0, 1),
        (5, 5, 2, -1),
    ],
)
def test_regeneration_rejects_invalid_updated_dimensions_and_constraints(
    plot_width, plot_length, road_width, setback_distance
):
    boundary = [(0, 0), (20, 0), (20, 20), (0, 20)]
    with pytest.raises(ValueError):
        regenerate_land_layout(
            boundary, plot_width, plot_length, road_width, setback_distance
        )


@pytest.mark.parametrize(
    "boundary",
    [
        None,
        [],
        [(0, 0), (10, 10), (0, 10), (10, 0)],
        [(0, 0), (1, 1), (2, 2), (0, 0)],
    ],
)
def test_regeneration_rejects_invalid_boundaries(boundary):
    with pytest.raises(ValueError):
        regenerate_land_layout(boundary, 2, 2, 1, 0)


def test_json_export_is_valid_and_reconstructs_land_and_plot_polygons():
    boundary = [(0, 0), (40, 0), (40, 30), (0, 30)]
    layout = regenerate_land_layout(
        boundary, 5, 5, road_width=2, setback_distance=1, land_id="LAND_002"
    )

    serialized = export_land_layout_json(boundary, layout)
    document = json.loads(serialized)

    assert document["schema_version"] == "1.0"
    assert document["coordinate_system"] == "local_meters"
    assert document["coordinate_order"] == "x_y"
    assert document["units"] == "meters"
    assert document["land_id"] == "LAND_002"
    assert Polygon(document["boundary"]).is_valid
    assert Polygon(document["boundary"]).area == pytest.approx(layout["land_area"])
    assert document["road"]["geometry"]["type"] == layout["road_geometry"].geom_type
    assert document["setbacks"]["geometry"]["type"] in {
        "Polygon",
        "MultiPolygon",
        "GeometryCollection",
    }
    assert document["total_plots"] == len(document["plots"])
    assert document["total_plot_area"] == pytest.approx(layout["total_plot_area"])
    assert document["unused_area"] == pytest.approx(layout["unused_area"])
    assert document["utilization_percentage"] == pytest.approx(
        layout["utilization_percentage"]
    )
    assert document["selected_orientation"] == layout["orientation"]
    assert all(
        Polygon(plot["boundary"]).is_valid
        and Polygon(plot["boundary"]).area == pytest.approx(plot["area"])
        for plot in document["plots"]
    )


def test_json_export_serializes_disconnected_buildable_regions():
    boundary = [
        (0, 0),
        (8, 0),
        (8, 4),
        (12, 4),
        (12, 0),
        (20, 0),
        (20, 10),
        (12, 10),
        (12, 6),
        (8, 6),
        (8, 10),
        (0, 10),
    ]
    layout = regenerate_land_layout(boundary, 2, 2, road_width=2, setback_distance=0)

    document = json.loads(export_land_layout_json(boundary, layout))

    assert document["buildable_geometry"]["type"] == "MultiPolygon"
    assert len(document["buildable_geometry"]["coordinates"]) > 1
    assert all(Polygon(plot["boundary"]).is_valid for plot in document["plots"])


def test_json_export_supports_empty_plot_layout():
    boundary = [(0, 0), (10, 0), (10, 10), (0, 10)]
    layout = regenerate_land_layout(boundary, 2, 2, road_width=20, setback_distance=0)

    document = json.loads(export_land_layout_json(boundary, layout))

    assert document["plots"] == []
    assert document["total_plots"] == 0
    assert document["total_plot_area"] == 0
    assert document["unused_area"] == 0
    assert document["buildable_area"] == 0


def test_layout_supports_open_space_and_preferred_orientation():
    boundary = [(0, 0), (40, 0), (40, 30), (0, 30)]
    result = subdivide_land_with_roads_and_setbacks(
        boundary,
        plot_width=5,
        plot_length=5,
        road_width=2,
        setback_distance=1,
        open_space_percentage=10,
        preferred_orientation="normal",
    )

    assert result["open_space_percentage"] == 10
    assert result["park_area"] > 0
    assert result["park_geometry"].is_valid
    assert result["orientation"] == "normal"
    assert all(
        result["available_geometry"].covers(Polygon(plot["boundary"]))
        for plot in result["plots"]
    )


def test_irregular_common_area_reports_actual_reserved_percentage():
    boundary = [(0, 0), (40, 0), (30, 30), (10, 30)]
    layout = regenerate_land_layout(
        boundary,
        plot_width=4,
        plot_length=5,
        road_width=2,
        setback_distance=1,
        open_space_percentage=17.5,
    )
    document = json.loads(export_land_layout_json(boundary, layout))

    assert layout["validation"]["is_valid"] is True
    assert layout["park_geometry"].is_valid
    assert Polygon(boundary).covers(layout["park_geometry"])
    assert layout["park_area"] == pytest.approx(
        layout["open_space_base_area"] * 0.175, abs=1e-7
    )
    assert layout["achieved_open_space_percentage"] == pytest.approx(17.5)
    assert document["requested_open_space_percentage"] == pytest.approx(17.5)
    assert document["achieved_open_space_percentage"] == pytest.approx(17.5)
    assert document["common_areas"][0]["area"] == pytest.approx(
        shape(document["common_areas"][0]["geometry"]).area
    )
    assert not layout["warnings"]


def test_auto_recommendation_ranks_valid_normal_and_rotated_layouts():
    boundary = [(0, 0), (30, 0), (30, 30), (0, 30)]
    layout = regenerate_land_layout(
        boundary,
        plot_width=10,
        plot_length=15,
        road_width=2,
        setback_distance=1,
    )

    assert layout["optimization_metrics"]["normal_layout_valid"] is True
    assert layout["optimization_metrics"]["rotated_layout_valid"] is True
    assert layout["optimization_metrics"]["rotated_plot_count"] > (
        layout["optimization_metrics"]["normal_plot_count"]
    )
    assert layout["orientation"] == "rotated"
    assert layout["recommendation"]["method"] == "rule_based"
    assert "utilization" in layout["recommendation"]["reason"]
    assert layout["recommendation"]["score"] == pytest.approx(
        layout["buildable_utilization_percentage"]
    )


def test_requested_plot_count_limits_generated_plots_and_reports_limit():
    layout = regenerate_land_layout(
        [(0, 0), (30, 0), (30, 20), (0, 20)],
        plot_width=5,
        plot_length=5,
        road_width=2,
        setback_distance=1,
        requested_plot_count=3,
        preferred_orientation="normal",
    )

    assert layout["requested_plot_count"] == 3
    assert layout["total_plots"] == 3
    assert len(layout["plots"]) == 3
    assert any("limited" in warning for warning in layout["warnings"])


def test_requested_plot_count_reports_when_layout_cannot_supply_count():
    layout = regenerate_land_layout(
        [(0, 0), (10, 0), (10, 8), (0, 8)],
        plot_width=20,
        plot_length=20,
        road_width=1,
        setback_distance=0,
        requested_plot_count=5,
    )

    assert layout["requested_plot_count"] == 5
    assert layout["total_plots"] == 0
    assert any("only 0" in warning for warning in layout["warnings"])


def test_learned_ranker_reports_synthetic_training_limitations():
    layout = regenerate_land_layout(
        [(0, 0), (30, 0), (30, 20), (0, 20)],
        plot_width=5,
        plot_length=5,
        road_width=2,
        setback_distance=1,
    )

    recommendation = layout["ml_recommendation"]
    assert (
        recommendation["model_status"]
        == "trained_on_synthetic_geometry_objective_labels"
    )
    assert recommendation["training_status"] == "synthetic_geometry_training_only"
    assert recommendation["predicted_orientation"] in {"normal", "rotated"}
    assert 0 <= recommendation["rotated_probability"] <= 1
    assert recommendation["candidate_scores"]


def test_geometry_and_rule_validation_precede_candidate_ranking(monkeypatch):
    from app import subdivision

    validation_calls = []
    original_rule_validator = subdivision.validate_layout_against_rules
    original_ranker = subdivision.recommend_orientation

    def track_rule_validation(layout, rule_set, land_type, planning_area):
        result = original_rule_validator(
            layout, rule_set, land_type, planning_area
        )
        validation_calls.append((layout, result))
        return result

    def assert_candidates_valid_before_ranking(candidate_metrics):
        assert len(validation_calls) >= 2
        assert all(candidate["is_valid"] for candidate in candidate_metrics.values())
        assert all(
            "government_rule_validation" in candidate
            for candidate in candidate_metrics.values()
        )
        return original_ranker(candidate_metrics)

    monkeypatch.setattr(
        subdivision, "validate_layout_against_rules", track_rule_validation
    )
    monkeypatch.setattr(
        subdivision, "recommend_orientation", assert_candidates_valid_before_ranking
    )
    layout = regenerate_land_layout(
        [(0, 0), (30, 0), (30, 20), (0, 20)],
        plot_width=5,
        plot_length=5,
        road_width=2,
        setback_distance=1,
        government_rule_set="karnataka_2025_outside_lpa",
        planning_area="karnataka_outside_lpa",
    )

    assert len(validation_calls) >= 3
    assert all(call[1]["compliance_status"] == "unknown" for call in validation_calls)
    assert layout["optimization_metrics"]["normal_government_rule_validation"][
        "mandatory_rules_applied"
    ] is False
    assert layout["optimization_metrics"]["rotated_government_rule_validation"][
        "mandatory_rules_applied"
    ] is False


def test_impossible_plot_and_open_space_request_returns_accurate_empty_layout():
    boundary = [(0, 0), (10, 0), (10, 8), (0, 8)]
    layout = regenerate_land_layout(
        boundary,
        plot_width=20,
        plot_length=20,
        road_width=1,
        setback_distance=0,
        open_space_percentage=100,
    )

    assert layout["validation"]["is_valid"] is True
    assert layout["plots"] == []
    assert layout["total_plot_area"] == 0
    assert layout["achieved_open_space_percentage"] == pytest.approx(100)
    assert any("No plots" in warning for warning in layout["warnings"])


def test_layout_geometry_validation_reports_incorrect_dimensions_and_area():
    land = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])
    plot = {
        "plot_id": "PLOT_BAD",
        "width": 6,
        "length": 5,
        "area": 29,
        "perimeter": 22,
        "boundary": [[0, 0], [6, 0], [6, 5], [0, 5]],
    }

    validation = _validate_layout_geometry(
        land,
        [plot],
        expected_width=5,
        expected_length=5,
        available=land,
        road=Polygon(),
        setback=Polygon(),
        common_area=Polygon(),
    )

    assert any("Incorrect reported dimensions" in error for error in validation["errors"])
    assert any("Incorrect reported area" in error for error in validation["errors"])


def test_layout_geometry_validation_rejects_road_setback_and_common_area_conflicts():
    land = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])
    plot = {
        "plot_id": "PLOT_001",
        "width": 2,
        "length": 2,
        "area": 4,
        "perimeter": 8,
        "boundary": [[2, 2], [4, 2], [4, 4], [2, 4]],
    }

    validation = _validate_layout_geometry(
        land,
        [plot],
        expected_width=2,
        expected_length=2,
        available=land,
        road=Polygon([(2, 2), (3, 2), (3, 4), (2, 4)]),
        setback=Polygon([(3, 2), (4, 2), (4, 4), (3, 4)]),
        common_area=Polygon([(2, 2), (4, 2), (4, 4), (2, 4)]),
    )

    assert any("overlaps the road" in error for error in validation["errors"])
    assert any("overlaps the setback" in error for error in validation["errors"])
    assert any("overlaps a common area" in error for error in validation["errors"])


def test_exported_layout_contains_common_area_and_recommendation():
    boundary = [(0, 0), (40, 0), (40, 30), (0, 30)]
    layout = regenerate_land_layout(
        boundary,
        5,
        5,
        road_width=2,
        setback_distance=1,
        land_id="LAYOUT_TEST",
        open_space_percentage=10,
        preferred_orientation="normal",
        extrusion_height=0.5,
        building_height=3,
    )

    document = json.loads(export_land_layout_json(boundary, layout))

    assert document["land_id"] == "LAYOUT_TEST"
    assert document["total_common_area"] > 0
    assert document["common_areas"][0]["type"] == "park"
    assert document["extrusion_height"] == 0.5
    assert document["building_height"] == 3
    assert document["recommendation"]["method"] == "rule_based"
    assert document["recommendation"]["criteria"]
    assert document["requested_open_space_percentage"] == pytest.approx(10)
    assert document["achieved_open_space_percentage"] == pytest.approx(10)


def test_generate_mixed_size_layout_preserves_category_geometry():
    boundary = [(0, 0), (40, 0), (40, 30), (0, 30)]
    layout = generate_mixed_size_layout(
        boundary,
        [
            {"name": "Small", "width": 5, "length": 5, "quantity": 4},
            {"name": "Large", "width": 10, "length": 5, "quantity": 2},
        ],
        road_width=2,
        setback_distance=1,
        open_space_percentage=10,
        preferred_orientation="normal",
        land_id="MIXED_TEST",
    )

    document = json.loads(export_land_layout_json(boundary, layout, "MIXED_TEST"))

    assert document["total_plots"] == 6
    assert {plot["width"] for plot in document["plots"]} == {5, 10}
    assert document["validation"]["is_valid"]
    assert sum(plot["area"] for plot in document["plots"]) == pytest.approx(
        document["total_plot_area"]
    )


def test_customize_layout_plot_rejects_overlap_and_accepts_valid_shrink():
    boundary = [(0, 0), (40, 0), (40, 30), (0, 30)]
    initial = regenerate_land_layout(
        boundary,
        5,
        5,
        road_width=2,
        setback_distance=1,
        open_space_percentage=10,
        preferred_orientation="normal",
    )
    document = json.loads(export_land_layout_json(boundary, initial))
    first_plot = document["plots"][0]

    shrunk = customize_layout_plot(
        boundary,
        document,
        first_plot["plot_id"],
        4,
        4,
        locked=True,
    )

    assert shrunk["customization"]["locked"] is True
    assert shrunk["customization"]["status"] == "applied"
    assert shrunk["total_plot_area"] <= document["buildable_area"]

    with pytest.raises(ValueError, match="outside|overlaps"):
        customize_layout_plot(
            boundary,
            document,
            first_plot["plot_id"],
            8,
            8,
        )
