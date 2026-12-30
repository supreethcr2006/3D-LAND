"""Bounded, geometry-derived candidate generation for automatic planning."""

from __future__ import annotations

import json
import math
from copy import deepcopy
from itertools import product
from typing import Any

from landgen_ml.learned_ranker import (
    load_ranker_model,
    predict_pairwise_probability,
)
from landgen_ml.recommendation import score_candidate

from app.subdivision import (
    _validated_land,
    export_land_layout_json,
    regenerate_land_layout,
)
from app.road_network import road_network_preferences


_DIMENSION_FRACTIONS = (0.12, 0.16, 0.20, 0.25)
_MAX_DIMENSION_PAIRS = 4
_MAX_CANDIDATES = 12
_MAX_RETURNED_ALTERNATIVES = 3


def _positive_number(value: Any) -> float | None:
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(float(value))
        or value <= 0
    ):
        return None
    return float(value)


def _unique(values: list[float]) -> list[float]:
    result: list[float] = []
    seen: set[float] = set()
    for value in values:
        key = round(value, 9)
        if key not in seen:
            seen.add(key)
            result.append(value)
    return result


def _dimension_candidates(
    boundary: list[tuple[float, float]],
    constraints: dict[str, Any],
    minimum_area: float | None,
    maximum_area: float | None,
) -> list[tuple[float, float]]:
    land = _validated_land(boundary)
    min_x, min_y, max_x, max_y = land.bounds
    short_extent = min(max_x - min_x, max_y - min_y)
    long_extent = max(max_x - min_x, max_y - min_y)

    min_width = constraints.get("minimum_plot_width")
    max_width = constraints.get("maximum_plot_width")
    min_length = constraints.get("minimum_plot_length")
    max_length = constraints.get("maximum_plot_length")
    width_values = [
        short_extent * fraction for fraction in _DIMENSION_FRACTIONS
    ]
    length_values = [
        long_extent * fraction for fraction in _DIMENSION_FRACTIONS
    ]
    for value in (min_width, max_width):
        numeric = _positive_number(value)
        if numeric is not None:
            width_values.append(numeric)
    for value in (min_length, max_length):
        numeric = _positive_number(value)
        if numeric is not None:
            length_values.append(numeric)

    for area in (minimum_area, maximum_area):
        if area is not None and area > 0:
            width = math.sqrt(area * short_extent / long_extent)
            length = math.sqrt(area * long_extent / short_extent)
            width_values.append(width)
            length_values.append(length)

    width_values = [
        value
        for value in _unique(width_values)
        if value <= long_extent + 1e-9
        and (min_width is None or value + 1e-9 >= min_width)
        and (max_width is None or value <= max_width + 1e-9)
    ]
    length_values = [
        value
        for value in _unique(length_values)
        if value <= long_extent + 1e-9
        and (min_length is None or value + 1e-9 >= min_length)
        and (max_length is None or value <= max_length + 1e-9)
    ]

    pairs = [
        (width, length)
        for width, length in product(width_values, length_values)
        if (minimum_area is None or width * length + 1e-9 >= minimum_area)
        and (maximum_area is None or width * length <= maximum_area + 1e-9)
    ]
    pairs.sort(key=lambda pair: (pair[0] * pair[1], pair[0], pair[1]))
    if len(pairs) <= _MAX_DIMENSION_PAIRS:
        return pairs
    indexes = {
        round(
            index * (len(pairs) - 1) / (_MAX_DIMENSION_PAIRS - 1)
        )
        for index in range(_MAX_DIMENSION_PAIRS)
    }
    return [pairs[index] for index in sorted(indexes)]


def _parameter_profiles(
    short_extent: float,
    constraints: dict[str, Any],
    *,
    road_width: float,
    setback_distance: float,
    open_space_percentage: float,
    explicit_fields: set[str],
) -> list[dict[str, float]]:
    minimum_road = constraints.get("minimum_road_width", 0.0)
    minimum_setback = constraints.get("minimum_setback_distance", 0.0)
    minimum_open = constraints.get("minimum_open_space_percentage", 0.0)
    maximum_open = constraints.get("maximum_open_space_percentage", 100.0)

    road_values = (
        [road_width]
        if "road_width" in explicit_fields
        else [
            max(float(minimum_road or 0.0), short_extent * fraction)
            for fraction in (0.05, 0.075, 0.10)
        ]
    )
    setback_values = (
        [setback_distance]
        if "setback_distance" in explicit_fields
        else [
            max(float(minimum_setback or 0.0), short_extent * fraction)
            for fraction in (0.005, 0.01, 0.02)
        ]
    )
    open_values = (
        [open_space_percentage]
        if "open_space_percentage" in explicit_fields
        else [
            min(
                float(maximum_open),
                max(float(minimum_open), proposed),
            )
            for proposed in (5.0, 10.0, 15.0)
        ]
    )

    count = max(len(road_values), len(setback_values), len(open_values))
    profiles = []
    seen: set[tuple[float, float, float]] = set()
    for index in range(count):
        values = (
            road_values[min(index, len(road_values) - 1)],
            setback_values[min(index, len(setback_values) - 1)],
            open_values[min(index, len(open_values) - 1)],
        )
        key = tuple(round(value, 9) for value in values)
        if key in seen:
            continue
        seen.add(key)
        profiles.append(
            {
                "road_width": values[0],
                "setback_distance": values[1],
                "open_space_percentage": values[2],
            }
        )
    return profiles


def _candidate_features(
    layout: dict[str, Any],
    requested_plot_count: int | None,
) -> dict[str, Any]:
    orientation = layout["orientation"]
    metrics = layout["optimization_metrics"][
        f"{orientation}_candidate_metrics"
    ]
    return {
        "is_valid": layout["validation"]["is_valid"],
        "land_area": layout["land_area"],
        "available_area": layout["buildable_area"],
        "road_area": layout["road_area"],
        "infrastructure_area": (
            layout["road_area"]
            + layout["park_area"]
            + layout["setback_only_area"]
        ),
        "road_accessibility_percentage": layout["optimization_metrics"][
            f"{orientation}_candidate_metrics"
        ]["road_accessibility_percentage"],
        "total_plot_area": layout["total_plot_area"],
        "total_plots": layout["total_plots"],
        "plot_width": layout["plot_width"],
        "plot_length": layout["plot_length"],
        "requested_plot_width": layout["requested_plot_width"],
        "requested_plot_length": layout["requested_plot_length"],
        "requested_open_space_percentage": layout[
            "requested_open_space_percentage"
        ],
        "achieved_open_space_percentage": layout[
            "achieved_open_space_percentage"
        ],
        "requested_plot_count": requested_plot_count,
        "boundary_fit": metrics["boundary_fit"],
        "layout_compactness": metrics["layout_compactness"],
    }


def generate_intelligent_layouts(
    boundary: list[tuple[float, float]],
    *,
    road_width: float,
    setback_distance: float,
    open_space_percentage: float,
    explicit_fields: set[str],
    planning_constraints: dict[str, Any] | None = None,
    min_plot_area: float | None = None,
    max_plot_area: float | None = None,
    requested_plot_count: int | None = None,
    minimum_plot_count: int | None = None,
    maximum_plot_count: int | None = None,
    preferred_orientation: str = "auto",
    land_type: str | None = None,
    government_rule_set: str | None = None,
    planning_area: str | None = None,
    optimization_objective: str = "balanced_development",
    road_network_preference: str = "auto",
    extrusion_height: float = 0.5,
    building_height: float | None = None,
    land_id: str | None = None,
) -> dict[str, Any]:
    """Generate, independently validate, then rank a bounded candidate set."""
    constraints = planning_constraints or {}
    if not isinstance(constraints, dict):
        raise ValueError("Planning constraints must be an object.")
    land = _validated_land(boundary)
    min_x, min_y, max_x, max_y = land.bounds
    short_extent = min(max_x - min_x, max_y - min_y)
    minimum_area_values = [
        value
        for value in (
            min_plot_area,
            constraints.get("minimum_plot_area"),
        )
        if value is not None
    ]
    maximum_area_values = [
        value
        for value in (
            max_plot_area,
            constraints.get("maximum_plot_area"),
        )
        if value is not None
    ]
    minimum_area = max(minimum_area_values) if minimum_area_values else None
    maximum_area = min(maximum_area_values) if maximum_area_values else None
    if minimum_area is not None and maximum_area is not None:
        if minimum_area > maximum_area:
            raise ValueError("Minimum plot area must not exceed maximum plot area.")

    dimensions = _dimension_candidates(
        boundary,
        constraints,
        minimum_area,
        maximum_area,
    )
    if not dimensions:
        raise ValueError(
            "No automatic plot dimensions fit the land and configured dimension or area constraints."
        )
    profiles = _parameter_profiles(
        short_extent,
        constraints,
        road_width=road_width,
        setback_distance=setback_distance,
        open_space_percentage=open_space_percentage,
        explicit_fields=explicit_fields,
    )
    network_preferences = road_network_preferences(land, road_network_preference)
    candidate_specs = list(product(dimensions, profiles, network_preferences))
    if len(candidate_specs) > _MAX_CANDIDATES:
        first_by_network = [
            next(
                spec
                for spec in candidate_specs
                if spec[2] == preference
            )
            for preference in network_preferences
        ]
        selected_specs = list(first_by_network)
        remaining_specs = [
            spec for spec in candidate_specs if spec not in selected_specs
        ]
        slots = _MAX_CANDIDATES - len(selected_specs)
        if slots > 0 and remaining_specs:
            indexes = {
                round(index * (len(remaining_specs) - 1) / max(slots - 1, 1))
                for index in range(slots)
            }
            selected_specs.extend(
                remaining_specs[index] for index in sorted(indexes)
            )
        candidate_specs = selected_specs[:_MAX_CANDIDATES]

    candidates: list[dict[str, Any]] = []
    failures: list[str] = []
    for (width, length), profile, network_preference in candidate_specs:
        try:
            layout = regenerate_land_layout(
                boundary,
                width,
                length,
                profile["road_width"],
                profile["setback_distance"],
                land_id=land_id,
                open_space_percentage=profile["open_space_percentage"],
                preferred_orientation=preferred_orientation,
                extrusion_height=extrusion_height,
                building_height=building_height,
                requested_plot_count=requested_plot_count,
                land_type=land_type,
                government_rule_set=government_rule_set,
                planning_area=planning_area,
                minimum_plot_count=minimum_plot_count,
                maximum_plot_count=maximum_plot_count,
                planning_constraints=constraints,
                optimization_objective=optimization_objective,
                road_network_preference=network_preference,
            )
            if not layout["plots"] or not layout["validation"]["is_valid"]:
                failures.extend(layout["validation"]["errors"][:2])
                continue
            features = _candidate_features(layout, requested_plot_count)
            scored = score_candidate(features, optimization_objective)
            document = json.loads(
                export_land_layout_json(boundary, layout, land_id=land_id)
            )
            candidates.append(
                {
                    "candidate_id": f"AUTO_{len(candidates) + 1:03d}",
                    "score": scored["score"],
                    "features": scored["features"],
                    "layout": layout,
                    "document": document,
                    "metrics": {
                        "plot_count": layout["total_plots"],
                        "plot_area": layout["total_plot_area"],
                        "road_area": layout["road_area"],
                        "infrastructure_area": (
                            layout["road_area"]
                            + layout["park_area"]
                            + layout["setback_only_area"]
                        ),
                        "road_accessibility_percentage": features[
                            "road_accessibility_percentage"
                        ],
                        "road_network_configuration": layout["road_network"][
                            "configuration"
                        ],
                        "open_space_area": layout["park_area"],
                        "land_utilization_percentage": layout[
                            "utilization_percentage"
                        ],
                        "buildable_utilization_percentage": layout[
                            "buildable_utilization_percentage"
                        ],
                        "plot_width": layout["plot_width"],
                        "plot_length": layout["plot_length"],
                        "road_width": layout["road_width"],
                        "setback_distance": layout["setback_distance"],
                        "open_space_percentage": layout[
                            "requested_open_space_percentage"
                        ],
                    },
                }
            )
        except (ValueError, RuntimeError) as error:
            failures.append(str(error))
    if not candidates:
        details = "; ".join(dict.fromkeys(failures))[:800]
        suffix = f" Details: {details}" if details else ""
        raise ValueError(
            "No feasible automatic layout satisfies the configured geometry and planning constraints."
            + suffix
        )

    objective_model = None
    if optimization_objective == "balanced_development":
        objective_model = load_ranker_model()
    pairwise_scores = [0.0] * len(candidates)
    if objective_model is not None and len(candidates) > 1:
        for first in range(len(candidates)):
            for second in range(first + 1, len(candidates)):
                probability = predict_pairwise_probability(
                    objective_model,
                    candidates[first]["features"],
                    candidates[second]["features"],
                )
                pairwise_scores[first] += probability
                pairwise_scores[second] += 1.0 - probability
        pairwise_scores = [
            value / (len(candidates) - 1) for value in pairwise_scores
        ]

    ranking_indexes = sorted(
        range(len(candidates)),
        key=lambda index: (
            pairwise_scores[index] if objective_model is not None else candidates[index]["score"],
            candidates[index]["score"],
            candidates[index]["metrics"]["buildable_utilization_percentage"],
            candidates[index]["metrics"]["plot_area"],
            -index,
        ),
        reverse=True,
    )
    ranking = [
        {
            "rank": rank,
            "candidate_id": candidates[index]["candidate_id"],
            "objective_score": candidates[index]["score"],
            "pairwise_preference_score": (
                pairwise_scores[index] if objective_model is not None else None
            ),
            "metrics": candidates[index]["metrics"],
        }
        for rank, index in enumerate(ranking_indexes, start=1)
    ]
    selected_index = ranking_indexes[0]
    selected = candidates[selected_index]
    alternatives = []
    selected_alternative_indexes = []
    seen_configurations = set()
    for index in ranking_indexes:
        configuration = candidates[index]["layout"]["road_network"][
            "configuration"
        ]
        if configuration in seen_configurations:
            continue
        seen_configurations.add(configuration)
        selected_alternative_indexes.append(index)
        if len(selected_alternative_indexes) >= _MAX_RETURNED_ALTERNATIVES:
            break
    if len(selected_alternative_indexes) < _MAX_RETURNED_ALTERNATIVES:
        selected_alternative_indexes.extend(
            index
            for index in ranking_indexes
            if index not in selected_alternative_indexes
            and len(selected_alternative_indexes) < _MAX_RETURNED_ALTERNATIVES
        )
    for index in selected_alternative_indexes:
        candidate = candidates[index]
        alternatives.append(
            {
                "candidate_id": candidate["candidate_id"],
                "objective_score": candidate["score"],
                "metrics": candidate["metrics"],
                "layout": deepcopy(candidate["document"]),
            }
        )

    model_metadata = (
        {
            "method": "trained_pairwise_logistic_regression",
            "model_version": f"layout_ranker_schema_{objective_model['schema_version']}",
            "training_status": objective_model["training_status"],
            "evaluation": objective_model["evaluation"],
            "limitations": (
                "Pairwise ranking is trained on synthetic geometry-objective labels, "
                "not planner-reviewed preferences or verified legal standards."
            ),
        }
        if objective_model is not None
        else {
            "method": "transparent_objective_weighted_utility",
            "model_version": None,
            "training_status": "no_objective_specific_learned_model_used",
            "evaluation": None,
            "limitations": (
                "Non-balanced objectives use documented utility weights; no "
                "planner-reviewed objective-specific model is available."
            ),
        }
    )
    automatic_metadata = {
        "profile": "scale_derived_demonstration_heuristic_v1",
        "optimization_objective": optimization_objective,
        "candidate_limit": _MAX_CANDIDATES,
        "candidate_count": len(candidates),
        "selected_candidate_id": selected["candidate_id"],
        "ranker": model_metadata,
        "ranking": ranking,
        "alternatives": alternatives,
        "assumptions": [
            "Plot dimensions, road widths, setbacks, and open-space candidates are derived from measured local-metre parcel extents when the caller does not set them.",
            "Scale-derived values are demonstration heuristics, not government requirements or legal-compliance findings.",
            "Every ranked candidate passes geometry validation and all applicable configured constraints; unverified government rules remain unknown.",
            "Every plot has direct frontage on the connected internal road geometry; the selected boundary entrance is proposed and its public-road connection is unverified.",
        ],
    }
    selected["document"]["automatic_planning"] = automatic_metadata
    selected["layout"]["automatic_planning"] = automatic_metadata
    return {
        "selected_layout": selected["layout"],
        "selected_document": selected["document"],
        "automatic_planning": automatic_metadata,
        "orientation_alternatives": selected["layout"]["optimization_metrics"],
    }
