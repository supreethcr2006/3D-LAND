"""Pure-Python pairwise logistic ranking model with JSON-only persistence."""

from __future__ import annotations

import json
import math
import os
import random
from pathlib import Path
from typing import Any


MODEL_PATH = Path(__file__).resolve().parents[2] / "models" / "layout_ranker.json"
MODEL_ALGORITHM = "pairwise_logistic_regression"
TRAINING_STATUS = "trained_on_synthetic_geometry_objective_labels"
EVALUATION_TYPE = "held_out_synthetic_geometry_objective_pairs"


def _finite(value: Any, label: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"{label} must be a finite number.")
    try:
        numeric = float(value)
    except (OverflowError, ValueError) as error:
        raise ValueError(f"{label} must be a finite number.") from error
    if not math.isfinite(numeric):
        raise ValueError(f"{label} must be a finite number.")
    return numeric


def _validate_model(model: dict[str, Any]) -> dict[str, Any]:
    from landgen_ml.recommendation import FEATURE_WEIGHTS

    if not isinstance(model, dict):
        raise ValueError("The learned ranker model must be a JSON object.")
    feature_names = list(FEATURE_WEIGHTS)
    if model.get("schema_version") != 1:
        raise ValueError("Unsupported learned ranker model schema.")
    if model.get("algorithm") != MODEL_ALGORITHM:
        raise ValueError("Unsupported learned ranker algorithm.")
    if model.get("feature_names") != feature_names:
        raise ValueError("Learned ranker feature names do not match the runtime.")
    weights = model.get("weights")
    if not isinstance(weights, list) or len(weights) != len(feature_names):
        raise ValueError("Learned ranker weights do not match its feature list.")
    validated_weights = [
        _finite(weight, "model weight") for weight in weights
    ]
    intercept = _finite(model.get("intercept"), "model intercept")
    return {
        **model,
        "feature_names": feature_names,
        "weights": validated_weights,
        "intercept": intercept,
    }


def _validate_trained_model(model: dict[str, Any]) -> dict[str, Any]:
    validated = _validate_model(model)
    if validated.get("training_status") != TRAINING_STATUS:
        raise ValueError("Learned ranker model is missing verified training provenance.")
    seed = validated.get("training_seed")
    training_scenarios = validated.get("training_scenarios")
    evaluation = validated.get("evaluation")
    if (
        not isinstance(seed, int)
        or isinstance(seed, bool)
        or not isinstance(training_scenarios, int)
        or isinstance(training_scenarios, bool)
        or training_scenarios < 1
        or not isinstance(evaluation, dict)
        or evaluation.get("evaluation_type") != EVALUATION_TYPE
        or evaluation.get("seed") != seed
        or evaluation.get("training_scenarios") != training_scenarios
        or evaluation.get("independent_preference_labels") is not False
        or evaluation.get("government_compliance_claim") is not False
    ):
        raise ValueError("Learned ranker model training provenance is invalid.")
    test_scenarios = evaluation.get("test_scenarios")
    synthetic_scenarios = evaluation.get("synthetic_scenarios")
    accuracy = evaluation.get("test_accuracy_against_synthetic_objective")
    log_loss = evaluation.get("test_log_loss_against_synthetic_objective")
    if (
        not isinstance(test_scenarios, int)
        or isinstance(test_scenarios, bool)
        or test_scenarios < 1
        or synthetic_scenarios != training_scenarios + test_scenarios
        or not isinstance(evaluation.get("training_data"), str)
        or "synthetic" not in evaluation["training_data"].lower()
        or not isinstance(evaluation.get("label_definition"), str)
        or not evaluation["label_definition"].strip()
        or not isinstance(evaluation.get("limitations"), str)
        or not evaluation["limitations"].strip()
        or not 0 <= _finite(accuracy, "test accuracy") <= 1
        or _finite(log_loss, "test log loss") < 0
    ):
        raise ValueError("Learned ranker model evaluation provenance is invalid.")
    return validated


def load_ranker_model(model_path: str | Path | None = None) -> dict[str, Any] | None:
    """Load a validated JSON model; return None only when the file is absent."""
    path = Path(model_path) if model_path is not None else MODEL_PATH
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f"Learned ranker model path is not a file: {path}")
    try:
        model = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Unable to load learned ranker model: {path}") from error
    return _validate_trained_model(model)


def save_ranker_model(model: dict[str, Any], model_path: str | Path) -> None:
    """Validate and atomically persist a JSON model without executable payloads."""
    validated = _validate_trained_model(model)
    path = Path(model_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(path.name + ".tmp")
    temporary_path.write_text(
        json.dumps(validated, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary_path, path)


def _sigmoid(value: float) -> float:
    value = max(-40.0, min(40.0, value))
    return 1.0 / (1.0 + math.exp(-value))


def predict_pairwise_probability(
    model: dict[str, Any],
    first_features: dict[str, float],
    second_features: dict[str, float],
) -> float:
    """Estimate the probability that the first valid alternative is preferred."""
    validated = _validate_model(model)
    difference = [
        _finite(first_features.get(name), f"feature '{name}'")
        - _finite(second_features.get(name), f"feature '{name}'")
        for name in validated["feature_names"]
    ]
    logit = validated["intercept"] + sum(
        weight * value
        for weight, value in zip(validated["weights"], difference)
    )
    return _sigmoid(logit)


def fit_pairwise_logistic_regression(
    samples: list[dict[str, Any]],
    *,
    epochs: int = 1200,
    learning_rate: float = 0.1,
    l2: float = 0.001,
    seed: int = 2026,
) -> dict[str, Any]:
    """Fit a binary logistic preference model from pairwise feature examples."""
    from landgen_ml.recommendation import FEATURE_WEIGHTS

    if not samples:
        raise ValueError("At least one training sample is required.")
    if not isinstance(epochs, int) or isinstance(epochs, bool) or epochs < 1:
        raise ValueError("epochs must be a positive integer.")
    learning_rate = _finite(learning_rate, "learning_rate")
    l2 = _finite(l2, "l2")
    if learning_rate <= 0 or l2 < 0:
        raise ValueError("learning_rate must be positive and l2 cannot be negative.")

    feature_names = list(FEATURE_WEIGHTS)
    validated_samples = []
    for sample in samples:
        if not isinstance(sample, dict):
            raise ValueError("Every training sample must be an object.")
        values = sample.get("features")
        label = sample.get("preferred_first")
        if not isinstance(values, dict) or set(values) != set(feature_names):
            raise ValueError("Training sample features do not match the model schema.")
        if not isinstance(label, bool):
            raise ValueError("Training labels must be booleans.")
        validated_samples.append(
            (
                [_finite(values[name], f"feature '{name}'") for name in feature_names],
                1.0 if label else 0.0,
            )
        )

    weights = [0.0] * len(feature_names)
    intercept = 0.0
    rng = random.Random(seed)
    for _ in range(epochs):
        order = list(range(len(validated_samples)))
        rng.shuffle(order)
        gradients = [0.0] * len(feature_names)
        intercept_gradient = 0.0
        for index in order:
            values, label = validated_samples[index]
            probability = _sigmoid(
                intercept + sum(weight * value for weight, value in zip(weights, values))
            )
            residual = probability - label
            intercept_gradient += residual
            for feature_index, value in enumerate(values):
                gradients[feature_index] += residual * value
        scale = 1.0 / len(validated_samples)
        intercept -= learning_rate * intercept_gradient * scale
        weights = [
            weight
            - learning_rate
            * (gradient * scale + l2 * weight)
            for weight, gradient in zip(weights, gradients)
        ]

    return _validate_model(
        {
            "schema_version": 1,
            "algorithm": MODEL_ALGORITHM,
            "feature_names": feature_names,
            "weights": weights,
            "intercept": intercept,
        }
    )
