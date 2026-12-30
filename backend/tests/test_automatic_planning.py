import pytest

from app.automatic_planning import generate_intelligent_layouts
from landgen_ml.recommendation import score_candidate


BOUNDARY = [(0.0, 0.0), (60.0, 0.0), (60.0, 40.0), (0.0, 40.0)]


def test_automatic_planner_returns_bounded_valid_and_ranked_alternatives():
    result = generate_intelligent_layouts(
        BOUNDARY,
        road_width=4,
        setback_distance=1,
        open_space_percentage=10,
        explicit_fields=set(),
    )

    automatic = result["automatic_planning"]
    assert 1 <= automatic["candidate_count"] <= 12
    assert automatic["selected_candidate_id"] == automatic["ranking"][0]["candidate_id"]
    assert result["selected_layout"]["validation"]["is_valid"] is True
    assert result["selected_document"]["automatic_planning"]["alternatives"]
    alternatives = result["selected_document"]["automatic_planning"]["alternatives"]
    configurations = {
        alternative["metrics"]["road_network_configuration"]
        for alternative in alternatives
    }
    assert len(configurations) > 1
    assert all(
        alternative["layout"]["road_network"]["connected"] is True
        for alternative in alternatives
    )
    assert "not government requirements" in " ".join(
        automatic["assumptions"]
    )
    assert automatic["ranker"]["evaluation"]["training_data"].startswith(
        "Backend-generated"
    )


def test_automatic_planner_obeys_area_constraints_and_fails_meaningfully():
    result = generate_intelligent_layouts(
        BOUNDARY,
        road_width=4,
        setback_distance=1,
        open_space_percentage=10,
        explicit_fields=set(),
        min_plot_area=60,
        planning_constraints={"minimum_plot_area": 60},
    )

    assert result["selected_layout"]["plots"]
    assert all(
        plot["area"] >= 60
        for plot in result["selected_layout"]["plots"]
    )

    with pytest.raises(ValueError, match="No automatic plot dimensions fit"):
        generate_intelligent_layouts(
            BOUNDARY,
            road_width=4,
            setback_distance=1,
            open_space_percentage=10,
            explicit_fields=set(),
            min_plot_area=2401,
        )


def _rank_candidate(
    *,
    utilization: float,
    open_space: float,
    plot_area: float,
) -> dict:
    return {
        "is_valid": True,
        "land_area": 1000,
        "available_area": 600,
        "road_area": 100,
        "total_plot_area": plot_area,
        "total_plots": 4,
        "plot_width": 8,
        "plot_length": 12,
        "requested_plot_width": 8,
        "requested_plot_length": 12,
        "requested_plot_count": None,
        "requested_open_space_percentage": 10,
        "achieved_open_space_percentage": open_space,
        "boundary_fit": 0.8,
        "layout_compactness": 0.8,
        "buildable_utilization_percentage": utilization,
    }


def test_objectives_change_candidate_scores_using_actual_metrics():
    compact = _rank_candidate(
        utilization=40,
        open_space=10,
        plot_area=200,
    )
    green = _rank_candidate(
        utilization=40,
        open_space=40,
        plot_area=200,
    )
    larger_plots = _rank_candidate(
        utilization=40,
        open_space=10,
        plot_area=400,
    )

    assert score_candidate(green, "green_development")["score"] > score_candidate(
        compact, "green_development"
    )["score"]
    assert score_candidate(
        larger_plots, "premium_residential"
    )["score"] > score_candidate(compact, "premium_residential")["score"]
    assert score_candidate(green, "balanced_development")["score"] < score_candidate(
        compact, "balanced_development"
    )["score"]
