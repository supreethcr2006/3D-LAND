"""Compare the legacy utility ranker with its baseline on synthetic pairs."""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from typing import Any

ML_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_ROOT / "src"))

from landgen_ml.recommendation import recommend_orientation


def _candidate_pair(rng: random.Random) -> dict[str, dict[str, Any]]:
    land_width = rng.uniform(35, 150)
    land_length = rng.uniform(35, 150)
    land_area = land_width * land_length
    requested_width = rng.uniform(5, 25)
    requested_length = rng.uniform(6, 32)
    road_width = rng.uniform(2, 10)
    setback = rng.uniform(0, 4)
    requested_open_space = rng.uniform(0, 25)
    requested_count = rng.choice([None, 4, 8, 12, 16])
    usable_width = max(0.0, land_width - 2 * setback)
    usable_length = max(0.0, land_length - 2 * setback - road_width)
    plotable_width = usable_width * (1 - requested_open_space / 100)
    available_area = plotable_width * usable_length
    road_area = min(land_area, land_width * road_width)
    pair = {}

    for orientation, width, length in (
        ("normal", requested_width, requested_length),
        ("rotated", requested_length, requested_width),
    ):
        columns = int(plotable_width // width)
        rows = int(usable_length // length)
        uncapped_count = columns * rows
        count = (
            min(uncapped_count, requested_count)
            if requested_count is not None
            else uncapped_count
        )
        total_plot_area = count * requested_width * requested_length
        remaining_width = plotable_width - columns * width
        remaining_length = usable_length - rows * length
        residual_components = int(remaining_width > 1e-8) + int(
            remaining_length > 1e-8
        )
        boundary_fit = (
            1.0 / residual_components if residual_components else 1.0
        )
        occupied_bounds_area = (
            columns * width * rows * length if count else 0.0
        )
        layout_compactness = (
            total_plot_area / occupied_bounds_area
            if occupied_bounds_area
            else 0.0
        )
        buildable_utilization = (
            total_plot_area / available_area * 100
            if available_area
            else 0.0
        )
        pair[orientation] = {
            "is_valid": True,
            "total_plots": count,
            "total_plot_area": total_plot_area,
            "unused_area": max(0.0, available_area - total_plot_area),
            "buildable_utilization_percentage": buildable_utilization,
            "land_area": land_area,
            "available_area": available_area,
            "road_area": road_area,
            "achieved_open_space_percentage": requested_open_space,
            "requested_open_space_percentage": requested_open_space,
            "requested_plot_count": requested_count,
            "plot_width": width,
            "plot_length": length,
            "requested_plot_width": requested_width,
            "requested_plot_length": requested_length,
            "boundary_fit": boundary_fit,
            "layout_compactness": layout_compactness,
        }

    if rng.random() < 0.05:
        pair[rng.choice(["normal", "rotated"])]["is_valid"] = False
    return pair


def evaluate(sample_count: int = 1000, seed: int = 7319) -> dict[str, Any]:
    if sample_count < 1:
        raise ValueError("sample_count must be at least one.")

    rng = random.Random(seed)
    agreements = 0
    selected_scores = []
    baseline_scores = []
    invalid_selections = 0
    evaluated = 0
    skipped_no_valid_candidate = 0

    for _ in range(sample_count):
        candidates = _candidate_pair(rng)
        if not any(candidate["is_valid"] for candidate in candidates.values()):
            skipped_no_valid_candidate += 1
            continue
        result = recommend_orientation(
            candidates,
            model_path=ML_ROOT / "models" / "ranker_not_available_for_legacy_eval.json",
        )
        selected = result["predicted_orientation"]
        baseline = result["baseline_orientation"]
        agreements += selected == baseline
        selected_scores.append(result["selected_score"])
        baseline_scores.append(result["baseline_score"])
        invalid_selections += not candidates[selected]["is_valid"]
        evaluated += 1

    if not evaluated:
        raise RuntimeError("No valid candidate pairs were available to evaluate.")

    mean_selected_utility = sum(selected_scores) / evaluated
    mean_baseline_utility = sum(baseline_scores) / evaluated
    metrics = {
        "evaluation_type": "independent_synthetic_candidate_pair_comparison",
        "seed": seed,
        "candidate_pairs_requested": sample_count,
        "candidate_pairs_evaluated": evaluated,
        "candidate_pairs_skipped_no_valid_candidate": skipped_no_valid_candidate,
        "legacy_baseline_agreement": agreements / evaluated,
        "mean_ranker_utility": mean_selected_utility,
        "mean_legacy_baseline_utility": mean_baseline_utility,
        "mean_utility_delta_vs_legacy_baseline": (
            mean_selected_utility - mean_baseline_utility
        ),
        "invalid_candidate_selections": invalid_selections,
        "training_data_used": False,
        "learned_ranker_used": False,
        "accuracy_metric": None,
        "government_compliance_claim": False,
        "note": (
            "This is a deterministic synthetic scenario comparison of a "
            "hand-specified utility ranker and the legacy geometry baseline. "
            "The candidates are not planner-reviewed layouts, so agreement "
            "and utility scores do not establish real-world preference quality "
            "or government compliance."
        ),
    }
    return metrics


def main() -> None:
    metrics = evaluate()
    output = ML_ROOT / "evaluation" / "metrics.json"
    output.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
