import pytest
from shapely.geometry import Polygon

from app.planning_rules import validate_configurable_constraints


def _layout():
    return {
        "land_geometry": Polygon([(0, 0), (20, 0), (20, 10), (0, 10)]),
        "road_geometry": Polygon([(0, 4), (20, 4), (20, 6), (0, 6)]),
        "road_width": 2,
        "setback_distance": 1,
        "buildable_area": 100,
        "achieved_open_space_percentage": 10,
        "plots": [
            {
                "plot_id": "PLOT_001",
                "width": 4,
                "length": 3,
                "area": 12,
                "boundary": [[1, 1], [5, 1], [5, 4], [1, 4]],
            }
        ],
    }


def test_configured_constraints_pass_with_accessible_connected_plot():
    result = validate_configurable_constraints(
        _layout(),
        {
            "minimum_plot_width": 3,
            "minimum_plot_count": 1,
            "minimum_road_width": 2,
            "minimum_setback_distance": 1,
            "minimum_open_space_percentage": 10,
            "require_road_access": True,
            "require_connected_roads": True,
        },
    )

    assert result["is_valid"] is True
    assert result["errors"] == []
    assert {rule["status"] for rule in result["rule_results"]} == {"passed"}


def test_constraint_failures_include_actionable_suggestions():
    result = validate_configurable_constraints(
        _layout(),
        {
            "minimum_plot_width": 5,
            "minimum_plot_count": 2,
            "minimum_open_space_percentage": 20,
            "require_road_access": True,
        },
    )

    assert result["is_valid"] is False
    assert len(result["errors"]) == 3
    assert len(result["suggestions"]) == 3


def test_plot_dimension_constraints_fail_when_layout_has_no_plots():
    layout = _layout()
    layout["plots"] = []

    result = validate_configurable_constraints(
        layout,
        {"minimum_plot_width": 3},
    )

    assert result["is_valid"] is False
    assert any("no plots" in error for error in result["errors"])


def test_require_road_access_rejects_plot_far_from_road():
    layout = _layout()
    layout["plots"][0]["boundary"] = [
        [1, 7],
        [5, 7],
        [5, 10],
        [1, 10],
    ]

    result = validate_configurable_constraints(
        layout, {"require_road_access": True}
    )

    assert result["is_valid"] is False
    assert "does not have configured road access" in result["errors"][0]


@pytest.mark.parametrize(
    "constraints",
    [
        {"unknown_rule": 1},
        [],
        {"minimum_plot_count": 0},
        {"require_road_access": 1},
        {"minimum_plot_width": float("nan")},
        {"minimum_plot_width": 5, "maximum_plot_width": 4},
    ],
)
def test_invalid_constraint_configuration_is_rejected(constraints):
    with pytest.raises(ValueError):
        validate_configurable_constraints(_layout(), constraints)
