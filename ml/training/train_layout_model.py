"""Generate valid synthetic layouts and train a pairwise orientation ranker."""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
from pathlib import Path
from typing import Any

ML_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = ML_ROOT.parent
sys.path.insert(0, str(ML_ROOT / "src"))
sys.path.insert(0, str(REPOSITORY_ROOT / "backend"))

from app.subdivision import regenerate_land_layout
from landgen_ml.learned_ranker import (
    fit_pairwise_logistic_regression,
    predict_pairwise_probability,
    save_ranker_model,
)
from landgen_ml.recommendation import FEATURE_WEIGHTS, extract_candidate_features


FEATURE_NAMES = list(FEATURE_WEIGHTS)
DATASET_FIELDS = [
    "scenario_id",
    "split",
    "preferred_orientation",
    *FEATURE_NAMES,
]


def _geometry_objective(candidate: dict[str, Any]) -> tuple[float, ...]:
    """Create transparent preference labels from measured valid layout geometry."""
    return (
        float(candidate["total_plots"]),
        float(candidate["total_plot_area"]),
        -float(candidate["unused_area"]),
        float(candidate["boundary_fit"]),
        float(candidate["layout_compactness"]),
    )


def generate_synthetic_pairs(
    sample_count: int,
    seed: int,
) -> list[dict[str, Any]]:
    """Generate rectangle scenarios and both orientation candidates via backend geometry."""
    if not isinstance(sample_count, int) or isinstance(sample_count, bool) or sample_count < 20:
        raise ValueError("sample_count must be an integer >= 20.")
    rng = random.Random(seed)
    samples = []
    scenario_id = 0
    attempts = 0
    max_attempts = sample_count * 10
    while len(samples) < sample_count and attempts < max_attempts:
        attempts += 1
        width = rng.uniform(35, 150)
        length = rng.uniform(35, 150)
        requested_width = rng.uniform(4, min(25, width / 2))
        requested_length = rng.uniform(4, min(30, length / 2))
        road_width = rng.uniform(2, min(8, width / 3, length / 3))
        setback = rng.uniform(0, min(3, width / 10, length / 10))
        open_space = rng.uniform(0, 20)
        boundary = [(0.0, 0.0), (width, 0.0), (width, length), (0.0, length)]
        try:
            layout = regenerate_land_layout(
                boundary,
                requested_width,
                requested_length,
                road_width,
                setback,
                open_space_percentage=open_space,
                preferred_orientation="auto",
            )
        except (ValueError, RuntimeError):
            continue

        metrics = layout["optimization_metrics"]
        normal = metrics["normal_candidate_metrics"]
        rotated = metrics["rotated_candidate_metrics"]
        if not normal["is_valid"] or not rotated["is_valid"]:
            continue
        normal_features = extract_candidate_features(normal)
        rotated_features = extract_candidate_features(rotated)
        normal_preferred = _geometry_objective(normal) >= _geometry_objective(rotated)
        difference = {
            name: normal_features[name] - rotated_features[name]
            for name in FEATURE_NAMES
        }
        samples.append(
            {
                "scenario_id": scenario_id,
                "features": difference,
                "preferred_first": normal_preferred,
                "preferred_orientation": "normal" if normal_preferred else "rotated",
            }
        )
        scenario_id += 1

    if len(samples) < sample_count:
        raise RuntimeError(
            f"Generated {len(samples)} valid synthetic scenarios; "
            f"{sample_count} were requested."
        )
    return samples


def validate_training_dataset(dataset_path: Path) -> dict[str, int]:
    """Validate the generated CSV schema, labels, splits, and finite features."""
    try:
        dataset_file = dataset_path.open("r", newline="", encoding="utf-8")
    except OSError as error:
        raise ValueError(f"Unable to read training dataset: {dataset_path}") from error

    scenario_ids: set[int] = set()
    split_counts = {"train": 0, "test": 0}
    with dataset_file:
        reader = csv.DictReader(dataset_file)
        if reader.fieldnames != DATASET_FIELDS:
            raise ValueError("Training dataset columns do not match the feature schema.")
        for row_number, row in enumerate(reader, start=2):
            if None in row or any(row.get(field) is None for field in DATASET_FIELDS):
                raise ValueError(f"Training dataset row {row_number} is incomplete.")
            try:
                scenario_id = int(row["scenario_id"])
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Training dataset row {row_number} has an invalid scenario_id."
                ) from error
            if scenario_id < 0 or scenario_id in scenario_ids:
                raise ValueError(
                    f"Training dataset row {row_number} has a duplicate or negative scenario_id."
                )
            scenario_ids.add(scenario_id)
            if row["split"] not in split_counts:
                raise ValueError(
                    f"Training dataset row {row_number} has an invalid split."
                )
            split_counts[row["split"]] += 1
            if row["preferred_orientation"] not in {"normal", "rotated"}:
                raise ValueError(
                    f"Training dataset row {row_number} has an invalid label."
                )
            for name in FEATURE_NAMES:
                try:
                    value = float(row[name])
                except (TypeError, ValueError, OverflowError) as error:
                    raise ValueError(
                        f"Training dataset row {row_number} has invalid feature '{name}'."
                    ) from error
                if not math.isfinite(value):
                    raise ValueError(
                        f"Training dataset row {row_number} has non-finite feature '{name}'."
                    )

    if not scenario_ids or not all(split_counts.values()):
        raise ValueError("Training dataset must contain non-empty train and test splits.")
    return {"scenario_count": len(scenario_ids), **split_counts}


def _validated_train_fraction(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("train_fraction must be at least 0.5 and less than 1.")
    try:
        fraction = float(value)
    except (OverflowError, ValueError) as error:
        raise ValueError(
            "train_fraction must be at least 0.5 and less than 1."
        ) from error
    if not math.isfinite(fraction) or not 0.5 <= fraction < 1:
        raise ValueError("train_fraction must be at least 0.5 and less than 1.")
    return fraction


def _write_dataset(
    samples: list[dict[str, Any]], output_path: Path, train_fraction: float
) -> dict[str, int]:
    train_fraction = _validated_train_fraction(train_fraction)
    split_index = int(len(samples) * train_fraction)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as dataset_file:
        writer = csv.DictWriter(dataset_file, fieldnames=DATASET_FIELDS)
        writer.writeheader()
        for index, sample in enumerate(samples):
            writer.writerow(
                {
                    "scenario_id": sample["scenario_id"],
                    "split": "train" if index < split_index else "test",
                    "preferred_orientation": sample["preferred_orientation"],
                    **sample["features"],
                }
            )
    return validate_training_dataset(output_path)


def train(
    sample_count: int = 500,
    seed: int = 2026,
    epochs: int = 1200,
    train_fraction: float = 0.8,
) -> dict[str, Any]:
    train_fraction = _validated_train_fraction(train_fraction)
    samples = generate_synthetic_pairs(sample_count, seed)
    split_index = int(len(samples) * train_fraction)
    training = samples[:split_index]
    testing = samples[split_index:]
    if not training or not testing:
        raise ValueError("Training and evaluation splits must both be non-empty.")

    model = fit_pairwise_logistic_regression(
        training,
        epochs=epochs,
        seed=seed,
    )
    correct = 0
    log_loss = 0.0
    for sample in testing:
        difference = sample["features"]
        probability = predict_pairwise_probability(
            model,
            difference,
            {name: 0.0 for name in FEATURE_NAMES},
        )
        expected = sample["preferred_first"]
        correct += (probability >= 0.5) == expected
        clipped = max(1e-12, min(1 - 1e-12, probability))
        log_loss -= (
            (1.0 if expected else 0.0) * math.log(clipped)
            + (0.0 if expected else 1.0) * math.log(1 - clipped)
        )

    evaluation = {
        "evaluation_type": "held_out_synthetic_geometry_objective_pairs",
        "seed": seed,
        "synthetic_scenarios": len(samples),
        "training_scenarios": len(training),
        "test_scenarios": len(testing),
        "test_accuracy_against_synthetic_objective": correct / len(testing),
        "test_log_loss_against_synthetic_objective": log_loss / len(testing),
        "training_data": (
            "Backend-generated normal/rotated alternatives for synthetic "
            "axis-aligned rectangular parcels; no survey data."
        ),
        "label_definition": (
            "Lexicographic comparison of valid generated alternatives by plot "
            "count, plot area, lower leftover area, residual boundary fit, and "
            "layout compactness."
        ),
        "independent_preference_labels": False,
        "government_compliance_claim": False,
        "limitations": (
            "Holdout metrics measure agreement with the synthetic geometry "
            "objective only. They are not real-world preference accuracy, "
            "planning approval, or legal compliance."
        ),
    }
    model.update(
        {
            "training_status": "trained_on_synthetic_geometry_objective_labels",
            "training_seed": seed,
            "training_scenarios": len(training),
            "evaluation": evaluation,
        }
    )
    return {"model": model, "evaluation": evaluation, "samples": samples}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train a pairwise orientation ranker from valid synthetic geometry."
    )
    parser.add_argument("--samples", type=int, default=500)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--epochs", type=int, default=1200)
    parser.add_argument("--train-fraction", type=float, default=0.8)
    args = parser.parse_args()

    result = train(args.samples, args.seed, args.epochs, args.train_fraction)
    dataset_path = ML_ROOT / "datasets" / "layout_ranker_synthetic.csv"
    model_path = ML_ROOT / "models" / "layout_ranker.json"
    metrics_path = ML_ROOT / "evaluation" / "learned_ranker_metrics.json"
    dataset_summary = _write_dataset(
        result["samples"], dataset_path, args.train_fraction
    )
    evaluation = {
        **result["evaluation"],
        "dataset_validation": dataset_summary,
    }
    result["model"]["evaluation"] = evaluation
    save_ranker_model(result["model"], model_path)
    metrics_path.write_text(
        json.dumps(evaluation, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(evaluation, indent=2))


if __name__ == "__main__":
    main()
