import json
import math
from pathlib import Path

import pytest

from landgen_ml.learned_ranker import (
    fit_pairwise_logistic_regression,
    load_ranker_model,
    predict_pairwise_probability,
    save_ranker_model,
)
from landgen_ml.recommendation import (
    FEATURE_WEIGHTS,
    extract_candidate_features,
    recommend_orientation,
    score_candidate,
)
from ml.evaluation.evaluate_model import evaluate
from ml.training.train_layout_model import (
    DATASET_FIELDS,
    _write_dataset,
    train,
    validate_training_dataset,
)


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

    result = recommend_orientation(
        candidates, model_path=Path("missing-layout-ranker.json")
    )

    assert result["baseline_orientation"] == "normal"
    assert result["predicted_orientation"] == "rotated"
    assert result["selected_score"] > result["baseline_score"]
    assert result["selected_utility_score"] == result["selected_score"]
    assert result["selected_probability"] is None
    assert "feature_descriptions" in result
    assert "score_explanation" in result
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


def test_pairwise_model_learns_and_persists_feature_preferences(tmp_path):
    samples = []
    feature_names = list(FEATURE_WEIGHTS)
    for index in range(80):
        prefers_first = index % 2 == 0
        samples.append(
            {
                "features": {
                    name: (
                        (0.8 if prefers_first else -0.8)
                        if name == "plot_utilization"
                        else 0.0
                    )
                    for name in feature_names
                },
                "preferred_first": prefers_first,
            }
        )

    model = fit_pairwise_logistic_regression(
        samples, epochs=300, learning_rate=0.2, seed=13
    )
    first = {name: 0.0 for name in feature_names}
    second = {name: 0.0 for name in feature_names}
    first["plot_utilization"] = 0.8
    second["plot_utilization"] = -0.8
    assert predict_pairwise_probability(model, first, second) > 0.9

    model.update(
        {
            "training_status": "trained_on_synthetic_geometry_objective_labels",
            "training_seed": 13,
            "training_scenarios": 80,
            "evaluation": {
                "evaluation_type": "held_out_synthetic_geometry_objective_pairs",
                "seed": 13,
                "synthetic_scenarios": 100,
                "training_scenarios": 80,
                "test_scenarios": 20,
                "test_accuracy_against_synthetic_objective": 0.95,
                "test_log_loss_against_synthetic_objective": 0.2,
                "training_data": "Synthetic unit-test examples.",
                "label_definition": "Synthetic feature preference.",
                "independent_preference_labels": False,
                "government_compliance_claim": False,
                "limitations": "Synthetic test data only.",
            },
        }
    )
    model_path = tmp_path / "ranker.json"
    save_ranker_model(model, model_path)
    assert load_ranker_model(model_path) == model
    recommendation = recommend_orientation(
        {
            "normal": _candidate(utilization=0.8, total_plot_area=400),
            "rotated": _candidate(utilization=0.4, total_plot_area=200),
        },
        model_path=model_path,
    )
    assert recommendation["method"] == "trained_pairwise_logistic_regression"
    assert recommendation["predicted_orientation"] == "normal"
    assert recommendation["normal_probability"] > 0.5
    assert recommendation["selected_probability"] == pytest.approx(
        recommendation["normal_probability"]
    )


def test_missing_model_falls_back_and_invalid_model_is_rejected(tmp_path):
    missing = tmp_path / "missing.json"
    assert load_ranker_model(missing) is None

    invalid = tmp_path / "invalid.json"
    invalid.write_text(json.dumps({"schema_version": 1}), encoding="utf-8")
    with pytest.raises(ValueError, match="algorithm"):
        load_ranker_model(invalid)

    with pytest.raises(ValueError, match="not a file"):
        load_ranker_model(tmp_path)

    unprovenanced = fit_pairwise_logistic_regression(
        [
            {
                "features": {name: 0.0 for name in FEATURE_WEIGHTS},
                "preferred_first": True,
            }
        ],
        epochs=2,
    )
    with pytest.raises(ValueError, match="training provenance"):
        save_ranker_model(unprovenanced, tmp_path / "unprovenanced.json")


def test_pairwise_prediction_rejects_non_finite_or_missing_features():
    model = fit_pairwise_logistic_regression(
        [
            {
                "features": {name: 0.0 for name in FEATURE_WEIGHTS},
                "preferred_first": True,
            }
        ],
        epochs=2,
    )
    features = {name: 0.0 for name in FEATURE_WEIGHTS}
    features["plot_utilization"] = math.nan

    with pytest.raises(ValueError, match="plot_utilization"):
        predict_pairwise_probability(model, features, features)

    with pytest.raises(ValueError, match="plot_utilization"):
        predict_pairwise_probability(model, {}, features)


def test_synthetic_training_scenarios_are_reproducible_and_evaluated_separately(
    tmp_path,
):
    result = train(sample_count=20, seed=719, epochs=30)
    repeat = train(sample_count=20, seed=719, epochs=30)

    assert len(result["samples"]) == 20
    assert result["evaluation"]["training_scenarios"] == 16
    assert result["evaluation"]["test_scenarios"] == 4
    assert result["evaluation"]["independent_preference_labels"] is False
    assert result["samples"] == repeat["samples"]
    assert result["evaluation"] == repeat["evaluation"]
    assert result["model"]["training_status"] == (
        "trained_on_synthetic_geometry_objective_labels"
    )
    dataset_path = tmp_path / "layout-ranker.csv"
    summary = _write_dataset(result["samples"], dataset_path, 0.8)
    assert summary == {"scenario_count": 20, "train": 16, "test": 4}
    assert validate_training_dataset(dataset_path) == summary


def test_training_dataset_rejects_non_finite_features(tmp_path):
    dataset_path = tmp_path / "invalid.csv"
    values = ["0", "train", "normal", *["0"] * len(FEATURE_WEIGHTS)]
    values[-1] = "nan"
    dataset_path.write_text(
        ",".join(DATASET_FIELDS) + "\n" + ",".join(values) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="non-finite"):
        validate_training_dataset(dataset_path)
