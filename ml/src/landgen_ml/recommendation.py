"""Transparent, validation-gated ranking for generated layout candidates."""

from __future__ import annotations

import math
from typing import Any


FEATURE_WEIGHTS = {
    "plot_utilization": 0.20,
    "road_area_efficiency": 0.10,
    "open_space_fit": 0.10,
    "requested_plot_count_achievement": 0.15,
    "plot_dimension_suitability": 0.15,
    "boundary_fit": 0.15,
    "layout_compactness": 0.15,
}
FEATURE_DESCRIPTIONS = {
    "plot_utilization": "Fraction of available buildable area covered by plots.",
    "road_area_efficiency": (
        "Infrastructure area efficiency combined with the proportion of plots "
        "having validated direct road frontage."
    ),
    "open_space_fit": "Closeness of achieved open space to the requested percentage.",
    "requested_plot_count_achievement": "Fraction of requested plots generated.",
    "plot_dimension_suitability": "Closeness of generated dimensions to requested dimensions.",
    "boundary_fit": "Measured fit of the layout against the remaining boundary.",
    "layout_compactness": "Compactness of the generated plot arrangement.",
}
OBJECTIVE_WEIGHTS = {
    "balanced_development": FEATURE_WEIGHTS,
    "maximum_utilization": {
        "plot_utilization": 0.35,
        "road_area_efficiency": 0.20,
        "open_space_fit": 0.05,
        "requested_plot_count_achievement": 0.20,
        "plot_dimension_suitability": 0.05,
        "boundary_fit": 0.075,
        "layout_compactness": 0.075,
    },
    "green_development": {
        "plot_utilization": 0.10,
        "road_area_efficiency": 0.05,
        "open_space_fit": 0.40,
        "requested_plot_count_achievement": 0.05,
        "plot_dimension_suitability": 0.05,
        "boundary_fit": 0.15,
        "layout_compactness": 0.20,
    },
    "premium_residential": {
        "plot_utilization": 0.10,
        "road_area_efficiency": 0.05,
        "open_space_fit": 0.05,
        "requested_plot_count_achievement": 0.05,
        "plot_dimension_suitability": 0.35,
        "boundary_fit": 0.20,
        "layout_compactness": 0.20,
    },
}


def _number(candidate: dict[str, Any], key: str, *, minimum: float = 0.0) -> float:
    value = candidate.get(key)
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(float(value))
        or value < minimum
    ):
        raise ValueError(f"Candidate field '{key}' must be a finite number >= {minimum}.")
    return float(value)


def _bounded_score(value: float) -> float:
    return max(0.0, min(1.0, value))


def extract_candidate_features(
    candidate: dict[str, Any],
    optimization_objective: str = "balanced_development",
) -> dict[str, float]:
    """Derive comparable preference scores from one backend-validated candidate."""
    if optimization_objective not in OBJECTIVE_WEIGHTS:
        raise ValueError("Unsupported planning optimization objective.")
    if candidate.get("is_valid") is not True:
        raise ValueError("Only independently validated candidates can be scored.")

    land_area = _number(candidate, "land_area")
    available_area = _number(candidate, "available_area")
    road_area = _number(candidate, "road_area")
    plot_area = _number(candidate, "total_plot_area")
    plot_count = _number(candidate, "total_plots")
    actual_width = _number(candidate, "plot_width", minimum=1e-12)
    actual_length = _number(candidate, "plot_length", minimum=1e-12)
    requested_width = _number(candidate, "requested_plot_width", minimum=1e-12)
    requested_length = _number(candidate, "requested_plot_length", minimum=1e-12)
    requested_open_space = _number(candidate, "requested_open_space_percentage")
    achieved_open_space = _number(candidate, "achieved_open_space_percentage")
    boundary_fit = _number(candidate, "boundary_fit")
    layout_compactness = _number(candidate, "layout_compactness")

    if land_area <= 0:
        raise ValueError("Candidate land area must be greater than zero.")
    if requested_open_space > 100 or achieved_open_space > 100:
        raise ValueError("Open-space percentages must not exceed 100.")
    if boundary_fit > 1 + 1e-9 or layout_compactness > 1 + 1e-9:
        raise ValueError("Boundary-fit and compactness scores must be between 0 and 1.")
    if plot_count != int(plot_count):
        raise ValueError("Candidate total_plots must be an integer.")

    requested_count = candidate.get("requested_plot_count")
    if requested_count is None:
        count_score = 1.0
    else:
        if (
            not isinstance(requested_count, int)
            or isinstance(requested_count, bool)
            or requested_count < 1
        ):
            raise ValueError("Candidate requested_plot_count must be a positive integer.")
        count_score = _bounded_score(plot_count / requested_count)

    actual_dimensions = sorted((actual_width, actual_length))
    requested_dimensions = sorted((requested_width, requested_length))
    dimension_error = sum(
        abs(math.log(actual / requested))
        for actual, requested in zip(actual_dimensions, requested_dimensions)
    )
    open_space_error = abs(achieved_open_space - requested_open_space) / 100.0
    infrastructure_area = (
        _number(candidate, "infrastructure_area")
        if "infrastructure_area" in candidate
        else road_area
    )
    infrastructure_total = plot_area + infrastructure_area
    infrastructure_efficiency = (
        _bounded_score(plot_area / infrastructure_total)
        if infrastructure_total > 0
        else 0.0
    )
    if "road_accessibility_percentage" in candidate:
        road_accessibility = _number(candidate, "road_accessibility_percentage")
        if road_accessibility > 100:
            raise ValueError("Road accessibility percentage must not exceed 100.")
        road_accessibility /= 100.0
    else:
        road_accessibility = infrastructure_efficiency

    features = {
        "plot_utilization": (
            _bounded_score(plot_area / available_area)
            if available_area > 0
            else 0.0
        ),
        "road_area_efficiency": (
            _bounded_score(
                0.65 * infrastructure_efficiency + 0.35 * road_accessibility
            )
        ),
        "open_space_fit": _bounded_score(1.0 - open_space_error),
        "requested_plot_count_achievement": count_score,
        "plot_dimension_suitability": math.exp(-dimension_error),
        "boundary_fit": _bounded_score(boundary_fit),
        "layout_compactness": _bounded_score(layout_compactness),
    }
    if optimization_objective == "green_development":
        features["open_space_fit"] = _bounded_score(achieved_open_space / 100.0)
    elif optimization_objective == "premium_residential":
        features["plot_dimension_suitability"] = _bounded_score(
            plot_area / land_area * 10.0
        )
    return features


def score_candidate(
    candidate: dict[str, Any],
    optimization_objective: str = "balanced_development",
) -> dict[str, Any]:
    """Return a bounded weighted utility score and its interpretable features."""
    if optimization_objective not in OBJECTIVE_WEIGHTS:
        raise ValueError("Unsupported planning optimization objective.")
    features = extract_candidate_features(candidate, optimization_objective)
    weights = OBJECTIVE_WEIGHTS[optimization_objective]
    score = sum(weights[name] * features[name] for name in weights)
    return {
        "score": float(score),
        "features": features,
        "optimization_objective": optimization_objective,
        "feature_weights": weights.copy(),
        "feature_descriptions": FEATURE_DESCRIPTIONS.copy(),
    }


def _score_explanation(
    learned_model: dict[str, Any] | None,
    optimization_objective: str,
) -> dict[str, Any]:
    result = {
        "feature_descriptions": FEATURE_DESCRIPTIONS.copy(),
        "optimization_objective": optimization_objective,
        "utility_feature_weights": OBJECTIVE_WEIGHTS[optimization_objective].copy(),
    }
    if learned_model is None:
        result["score_explanation"] = (
            "The fallback score is the weighted sum of the documented candidate "
            "features; validation is performed before scoring."
        )
    else:
        result["learned_model_coefficients"] = dict(
            zip(learned_model["feature_names"], learned_model["weights"])
        )
        result["score_explanation"] = (
            "Pairwise probabilities are computed by applying logistic regression "
            "to the learned coefficient-weighted difference between candidate "
            "feature vectors. They express agreement with the synthetic training "
            "objective, not real-world preference."
        )
    return result


def _legacy_baseline_rank(candidate: dict[str, Any]) -> tuple[float, float, float, float]:
    return (
        float(candidate["buildable_utilization_percentage"]),
        float(candidate["total_plots"]),
        float(candidate["total_plot_area"]),
        -float(candidate["unused_area"]),
    )


def recommend_orientation(
    candidate_metrics: dict[str, dict[str, Any]],
    model_path=None,
    optimization_objective: str = "balanced_development",
) -> dict[str, Any]:
    """Choose the highest-scoring valid candidate; utility never relaxes validation."""
    if optimization_objective not in OBJECTIVE_WEIGHTS:
        raise ValueError("Unsupported planning optimization objective.")
    if not {"normal", "rotated"}.issubset(candidate_metrics):
        raise ValueError("Both normal and rotated candidates are required.")

    valid_orientations = [
        orientation
        for orientation in ("normal", "rotated")
        if candidate_metrics[orientation].get("is_valid") is True
    ]
    if not valid_orientations:
        raise ValueError("No independently validated layout candidate is available.")

    candidate_scores = {
        orientation: score_candidate(
            candidate_metrics[orientation], optimization_objective
        )
        for orientation in valid_orientations
    }
    baseline_orientation = max(
        valid_orientations,
        key=lambda orientation: _legacy_baseline_rank(
            candidate_metrics[orientation]
        ),
    )
    from landgen_ml.learned_ranker import (
        load_ranker_model,
        predict_pairwise_probability,
    )

    learned_model = (
        load_ranker_model(model_path)
        if optimization_objective == "balanced_development"
        else None
    )
    if learned_model is not None and {"normal", "rotated"}.issubset(
        set(valid_orientations)
    ):
        normal_probability = predict_pairwise_probability(
            learned_model,
            candidate_scores["normal"]["features"],
            candidate_scores["rotated"]["features"],
        )
        selected_orientation = (
            "normal"
            if normal_probability > 0.5
            else "rotated"
            if normal_probability < 0.5
            else baseline_orientation
        )
        selected_probability = (
            normal_probability
            if selected_orientation == "normal"
            else 1.0 - normal_probability
        )
        return {
            **_score_explanation(learned_model, optimization_objective),
            "method": "trained_pairwise_logistic_regression",
            "model_status": "trained_on_synthetic_geometry_objective_labels",
            "training_status": "synthetic_geometry_training_only",
            "training_limitations": (
                "The model was trained on synthetic valid geometry and "
                "optimization-objective labels, not planner-reviewed preferences."
            ),
            "predicted_orientation": selected_orientation,
            "rotated_probability": 1.0 - normal_probability,
            "normal_probability": normal_probability,
            "baseline_method": "legacy_valid_candidate_lexicographic_rank",
            "baseline_orientation": baseline_orientation,
            "selected_score": candidate_scores[selected_orientation]["score"],
            "selected_utility_score": candidate_scores[selected_orientation]["score"],
            "selected_probability": selected_probability,
            "baseline_score": candidate_scores[baseline_orientation]["score"],
            "candidate_scores": candidate_scores,
            "fallback_reason": (
                "Pairwise preference probabilities tied; the legacy valid-candidate "
                "baseline broke the tie."
                if normal_probability == 0.5
                else "Selected the independently validated candidate with the "
                "higher learned pairwise preference probability."
            ),
            "model_evaluation": learned_model.get("evaluation"),
        }
    if learned_model is not None:
        selected_orientation = valid_orientations[0]
        return {
            **_score_explanation(learned_model, optimization_objective),
            "method": (
                "single_valid_candidate_gate"
                if optimization_objective == "balanced_development"
                else "objective_weighted_utility"
            ),
            "model_status": (
                "trained_on_synthetic_geometry_objective_labels"
                if optimization_objective == "balanced_development"
                else "not_used_objective_specific_weights"
            ),
            "training_status": (
                "synthetic_geometry_training_only"
                if optimization_objective == "balanced_development"
                else "objective_weighted_no_objective_specific_model"
            ),
            "training_limitations": (
                "The model was trained on synthetic valid geometry and "
                "optimization-objective labels, not planner-reviewed preferences."
                if optimization_objective == "balanced_development"
                else "This objective uses documented transparent utility weights; "
                "no objective-specific planner-reviewed model is available."
            ),
            "predicted_orientation": selected_orientation,
            "rotated_probability": None,
            "normal_probability": None,
            "baseline_method": "legacy_valid_candidate_lexicographic_rank",
            "baseline_orientation": baseline_orientation,
            "selected_score": candidate_scores[selected_orientation]["score"],
            "selected_utility_score": candidate_scores[selected_orientation]["score"],
            "selected_probability": None,
            "baseline_score": candidate_scores[baseline_orientation]["score"],
            "candidate_scores": candidate_scores,
            "fallback_reason": (
                "Only one candidate passed independent validation; it was selected "
                "without a model comparison."
            ),
            "model_evaluation": learned_model.get("evaluation"),
        }

    best_score = max(
        candidate_scores[orientation]["score"]
        for orientation in valid_orientations
    )
    tied_orientations = [
        orientation
        for orientation in valid_orientations
        if math.isclose(
            candidate_scores[orientation]["score"],
            best_score,
            rel_tol=0.0,
            abs_tol=1e-12,
        )
    ]
    selected_orientation = (
        baseline_orientation
        if baseline_orientation in tied_orientations
        else tied_orientations[0]
    )
    fallback_reason = (
        "Utility scores tied; the legacy valid-candidate baseline broke the tie."
        if selected_orientation == baseline_orientation
        else "Selected the independently validated candidate with the higher "
        "multi-objective utility score."
    )

    return {
        **_score_explanation(None, optimization_objective),
        "method": (
            "transparent_multi_objective_candidate_ranker"
            if optimization_objective == "balanced_development"
            else "objective_weighted_utility"
        ),
        "model_status": (
            "utility_ranker"
            if optimization_objective == "balanced_development"
            else "not_used_objective_specific_weights"
        ),
        "training_status": (
            "not_trained_no_reviewed_labels"
            if optimization_objective == "balanced_development"
            else "objective_weighted_no_objective_specific_model"
        ),
        "predicted_orientation": selected_orientation,
        "rotated_probability": None,
        "baseline_method": "legacy_valid_candidate_lexicographic_rank",
        "baseline_orientation": baseline_orientation,
        "selected_score": candidate_scores[selected_orientation]["score"],
        "selected_utility_score": candidate_scores[selected_orientation]["score"],
        "selected_probability": None,
        "baseline_score": candidate_scores[baseline_orientation]["score"],
        "candidate_scores": candidate_scores,
        "fallback_reason": fallback_reason,
    }
