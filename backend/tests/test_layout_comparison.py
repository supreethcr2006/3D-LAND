import pytest

from app.layout_comparison import compare_layouts


BOUNDARY = [(0, 0), (20, 0), (20, 10), (0, 10)]
ROAD = {
    "width": 2,
    "geometry": {
        "type": "Polygon",
        "coordinates": [[[0, 4], [20, 4], [20, 6], [0, 6], [0, 4]]],
    },
}


def _layout(layout_id, plots):
    return {
        "layout_id": layout_id,
        "road": ROAD,
        "plots": plots,
    }


def _plot(plot_id, x1, y1, x2, y2):
    return {
        "plot_id": plot_id,
        "width": x2 - x1,
        "length": y2 - y1,
        "area": (x2 - x1) * (y2 - y1),
        "boundary": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
    }


def test_comparison_accounts_for_area_without_double_counting_and_ranks():
    result = compare_layouts(
        BOUNDARY,
        [
            _layout("one-plot", [_plot("PLOT_001", 1, 1, 5, 4)]),
            _layout(
                "two-plots",
                [
                    _plot("PLOT_001", 1, 1, 5, 4),
                    _plot("PLOT_002", 6, 6, 10, 9),
                ],
            ),
        ],
        {"require_road_access": True, "road_access_tolerance": 1},
    )

    assert result["is_valid_comparison"] is True
    assert result["recommended_layout_id"] == "two-plots"
    first, second = result["alternatives"]
    assert first["is_valid"] is True
    assert second["is_valid"] is True
    assert first["metrics"]["total_land_area"] == pytest.approx(200)
    assert first["metrics"]["road_area"] == pytest.approx(40)
    assert first["metrics"]["total_plot_area"] == pytest.approx(12)
    assert first["evaluation_score"] == pytest.approx(
        first["metrics"]["buildable_area_utilization_percentage"]
    )
    assert result["ranking"][0]["evaluation_score"] == pytest.approx(
        result["alternatives"][1]["evaluation_score"]
    )
    assert sum(
        first["metrics"][key]
        for key in ("road_area", "setback_area", "open_space_area", "total_plot_area", "unused_area")
    ) == pytest.approx(first["metrics"]["total_land_area"])


def test_invalid_layout_is_reported_but_never_recommended():
    valid = _layout("valid", [_plot("PLOT_001", 1, 1, 5, 4)])
    invalid = _layout("overlapping-road", [_plot("PLOT_001", 1, 4, 5, 7)])

    result = compare_layouts(BOUNDARY, [invalid, valid])

    assert result["recommended_layout_id"] == "valid"
    assert result["alternatives"][0]["is_valid"] is False
    assert result["alternatives"][0]["evaluation_score"] is None
    assert any("overlaps road" in error for error in result["alternatives"][0]["errors"])


def test_reported_plot_dimensions_are_checked_against_geometry():
    layout = _layout("wrong-dimensions", [_plot("PLOT_001", 1, 1, 5, 4)])
    layout["plots"][0]["width"] = 20

    result = compare_layouts(BOUNDARY, [layout])

    assert result["is_valid_comparison"] is False
    assert result["recommended_layout_id"] is None
    assert any(
        "reported dimensions" in error
        for error in result["alternatives"][0]["errors"]
    )


def test_comparison_reports_road_network_topology_and_plot_frontage():
    layout = _layout("grid-layout", [_plot("PLOT_001", 1, 1, 5, 4)])
    layout["road_network"] = {
        "configuration": "grid",
        "segments": [{}, {}, {}],
    }

    result = compare_layouts(BOUNDARY, [layout])
    metrics = result["alternatives"][0]["metrics"]

    assert metrics["road_network_configuration"] == "grid"
    assert metrics["road_segment_count"] == 3
    assert metrics["road_accessible_plots"] == 1
    assert metrics["road_accessibility_percentage"] == pytest.approx(100)


def test_constraint_failure_excludes_alternative_from_valid_ranking():
    result = compare_layouts(
        BOUNDARY,
        [
            _layout("too-few", [_plot("PLOT_001", 1, 1, 5, 4)]),
            _layout(
                "enough",
                [
                    _plot("PLOT_001", 1, 1, 5, 4),
                    _plot("PLOT_002", 6, 6, 10, 9),
                ],
            ),
        ],
        {"minimum_plot_count": 2},
    )

    assert result["recommended_layout_id"] == "enough"
    assert result["alternatives"][0]["is_valid"] is False
    assert result["alternatives"][1]["is_valid"] is True


def test_raw_geojson_road_is_read_and_non_rectangular_plots_are_rejected():
    layout = {
        "layout_id": "raw-geojson-road",
        "road_geometry": ROAD["geometry"],
        "plots": [
            {
                "plot_id": "PLOT_001",
                "boundary": [[1, 1], [5, 1], [4, 5], [1, 4]],
            }
        ],
    }

    result = compare_layouts(BOUNDARY, [layout])

    assert result["is_valid_comparison"] is False
    errors = result["alternatives"][0]["errors"]
    assert any("not rectangular" in error for error in errors)
    assert any("overlaps road" in error for error in errors)


def test_duplicate_plot_ids_are_rejected():
    result = compare_layouts(
        BOUNDARY,
        [
            _layout(
                "duplicate-ids",
                [
                    _plot("PLOT_001", 1, 1, 5, 4),
                    _plot("PLOT_001", 6, 6, 10, 9),
                ],
            )
        ],
    )

    assert result["is_valid_comparison"] is False
    assert any(
        "Duplicate plot ID" in error
        for error in result["alternatives"][0]["errors"]
    )


def test_duplicate_layout_ids_cannot_be_recommended():
    result = compare_layouts(
        BOUNDARY,
        [
            _layout("duplicate", [_plot("PLOT_001", 1, 1, 5, 4)]),
            _layout("duplicate", [_plot("PLOT_002", 6, 6, 10, 9)]),
        ],
    )

    assert result["recommended_layout_id"] is None
    assert all(not alternative["is_valid"] for alternative in result["alternatives"])
    assert all(
        "Duplicate layout ID: duplicate." in alternative["errors"]
        for alternative in result["alternatives"]
    )
