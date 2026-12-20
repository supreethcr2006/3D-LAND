import pytest

from landgen_ml.recommendation import (
    FEATURE_WEIGHTS,
    extract_candidate_features,
    recommend_orientation,
    score_candidate,
)
from ml.evaluation.evaluate_model import evaluate


def _candidate(
    *,
    is_valid=True,
    utilization=0.6,
    total_plots=3,
    total_plot_area=300,
    road_area=100,
    achieved_open_space=10,
    requested_open_space=10,
    requested_plot_count=5,
    plot_width=10,
    plot_length=20,
    boundary_fit=0.7,
    layout_compactness=0.8,
):
    return {
        "is_valid": is_valid,
        "total_plots": total_plots,
        "total_plot_area": total_plot_area,
        "unused_area": 500 - total_plot_area,
        "buildable_utilization_percentage": utilization * 100,
        "land_area": 1000,
        "available_area": 500,
        "road_area": road_area,
        "achieved_open_space_percentage": achieved_open_space,
        "requested_open_space_percentage": requested_open_space,
        "requested_plot_count": requested_plot_count,
        "plot_width": plot_width,
        "plot_length": plot_length,
        "requested_plot_width": 10,
        "requested_plot_length": 20,
        "boundary_fit": boundary_fit,
        "layout_compactness": layout_compactness,
    }


def test_candidate_features_capture_plot_and_request_suitability():
    features = extract_candidate_features(_candidate())

    assert features["plot_utilization"] == pytest.approx(0.6)
    assert features["road_area_efficiency"] == pytest.approx(0.75)
    assert features["open_space_fit"] == pytest.approx(1.0)
    assert features["requested_plot_count_achievement"] == pytest.approx(0.6)
    assert features["plot_dimension_suitability"] == pytest.approx(1.0)
    assert features["boundary_fit"] == pytest.approx(0.7)
    assert features["layout_compactness"] == pytest.approx(0.8)


def test_utility_score_is_bounded_and_uses_documented_feature_weights():
    scored = score_candidate(_candidate())

    assert sum(FEATURE_WEIGHTS.values()) == pytest.approx(1.0)
    assert 0 <= scored["score"] <= 1
    assert set(scored["features"]) == set(FEATURE_WEIGHTS)


def test_ranker_can_prefer_user_and_boundary_fit_over_legacy_utilization():
    candidates = {
        "normal": _candidate(
            utilization=0.9,
            total_plots=5,
            total_plot_area=450,
            achieved_open_space=10,
            boundary_fit=0.5,
            layout_compactness=0.5,
        ),
        "rotated": _candidate(
            utilization=0.8,
            total_plots=5,
            total_plot_area=400,
            achieved_open_space=95,
            plot_width=20,
            plot_length=10,
            boundary_fit=1.0,
            layout_compactness=1.0,
        ),
    }

    result = recommend_orientation(candidates)

    assert result["baseline_orientation"] == "normal"
    assert result["predicted_orientation"] == "rotated"
    assert result["selected_score"] > result["baseline_score"]
    assert result["rotated_probability"] is None
    assert result["training_status"] == "not_trained_no_reviewed_labels"


def test_ranker_never_scores_or_recommends_an_invalid_candidate():
    candidates = {
        "normal": _candidate(
            is_valid=False,
            utilization=1.0,
            total_plots=100,
            total_plot_area=500,
        ),
        "rotated": _candidate(is_valid=True),
    }

    result = recommend_orientation(candidates)

    assert result["predicted_orientation"] == "rotated"
    assert "normal" not in result["candidate_scores"]
    with pytest.raises(ValueError, match="independently validated"):
        extract_candidate_features(candidates["normal"])


def test_ranker_refuses_to_recommend_when_all_candidates_are_invalid():
    candidates = {
        "normal": _candidate(is_valid=False),
        "rotated": _candidate(is_valid=False),
    }

    with pytest.raises(ValueError, match="No independently validated"):
        recommend_orientation(candidates)


def test_invalid_numeric_candidate_features_are_rejected():
    candidate = _candidate()
    candidate["boundary_fit"] = float("nan")

    with pytest.raises(ValueError, match="boundary_fit"):
        extract_candidate_features(candidate)


def test_independent_synthetic_evaluation_compares_against_legacy_baseline():
    metrics = evaluate(sample_count=40, seed=9271)

    assert metrics["candidate_pairs_evaluated"] > 0
    assert metrics["training_data_used"] is False
    assert metrics["accuracy_metric"] is None
    assert metrics["invalid_candidate_selections"] == 0
    assert 0 <= metrics["legacy_baseline_agreement"] <= 1
    assert metrics["mean_utility_delta_vs_legacy_baseline"] >= -1e-12
