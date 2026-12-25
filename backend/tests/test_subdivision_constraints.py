import pytest

from app.subdivision import regenerate_land_layout


BOUNDARY = [(0, 0), (30, 0), (30, 20), (0, 20)]


def test_maximum_plot_count_caps_generated_layout_and_preserves_area_accounting():
    layout = regenerate_land_layout(
        BOUNDARY,
        plot_width=5,
        plot_length=5,
        road_width=2,
        setback_distance=1,
        maximum_plot_count=2,
    )

    assert layout["total_plots"] == 2
    assert layout["maximum_plot_count"] == 2
    assert layout["total_plot_area"] == pytest.approx(50)
    assert layout["validation"]["is_valid"] is True
    assert layout["unused_area"] == pytest.approx(
        layout["buildable_area"] - layout["total_plot_area"]
    )


def test_minimum_plot_count_rejects_layouts_that_cannot_meet_it():
    with pytest.raises(ValueError, match="No feasible layout satisfies"):
        regenerate_land_layout(
            BOUNDARY,
            plot_width=5,
            plot_length=5,
            road_width=2,
            setback_distance=1,
            minimum_plot_count=100,
        )


def test_generated_roads_are_checked_for_plot_access_before_ranking():
    layout = regenerate_land_layout(
        BOUNDARY,
        plot_width=5,
        plot_length=5,
        road_width=2,
        setback_distance=1,
        planning_constraints={
            "require_road_access": True,
            "require_connected_roads": True,
        },
    )

    assert layout["validation"]["is_valid"] is True
    results = layout["planning_constraint_validation"]["rule_results"]
    assert {rule["rule"] for rule in results} >= {
        "require_road_access",
        "require_connected_roads",
    }


def test_plot_count_range_is_validated():
    with pytest.raises(ValueError, match="minimum_plot_count"):
        regenerate_land_layout(
            BOUNDARY,
            plot_width=5,
            plot_length=5,
            road_width=2,
            setback_distance=1,
            minimum_plot_count=3,
            maximum_plot_count=2,
        )


def test_nested_plot_count_constraints_are_preserved_in_generated_layout():
    layout = regenerate_land_layout(
        BOUNDARY,
        plot_width=5,
        plot_length=5,
        road_width=2,
        setback_distance=1,
        planning_constraints={
            "minimum_plot_count": 2,
            "maximum_plot_count": 3,
        },
    )

    assert layout["minimum_plot_count"] == 2
    assert layout["maximum_plot_count"] == 3
    assert 2 <= layout["total_plots"] <= 3
