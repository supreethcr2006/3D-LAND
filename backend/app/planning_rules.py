"""Backend-owned government rule registry and independent layout validation."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from shapely.geometry import Polygon


DEFAULT_RULE_SET = "structural"
RULES_DIR = Path(__file__).resolve().parents[1] / "planning_rules"
REGISTRY_PATH = RULES_DIR / "registry.json"


def _is_finite_number(value: Any) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


def _registry() -> list[dict[str, Any]]:
    try:
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError("Unable to read the backend planning-rule registry.") from error
    if not isinstance(data, dict):
        raise RuntimeError("The backend planning-rule registry must be a JSON object.")
    rule_sets = data.get("rule_sets", [])
    if not isinstance(rule_sets, list):
        raise RuntimeError(
            "The backend planning-rule registry must contain a rule_sets array."
        )
    return [
        item
        for item in rule_sets
        if isinstance(item, dict) and isinstance(item.get("rule_set"), str)
    ]


def available_rule_sets() -> list[str]:
    names = {DEFAULT_RULE_SET}
    names.update(item["rule_set"] for item in _registry())
    names.update(
        path.stem
        for path in RULES_DIR.glob("*.json")
        if path.name != REGISTRY_PATH.name
    )
    return sorted(names)


def load_rule_set(rule_set: str | None) -> dict[str, Any]:
    name = rule_set or DEFAULT_RULE_SET
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,99}", name):
        raise ValueError("Planning rule-set identifiers must be lowercase slugs.")
    if name == DEFAULT_RULE_SET:
        return {
            "rule_set": name,
            "label": "Structural geometry checks only",
            "scope": "structural",
            "status": "no_government_rules",
            "government_source": None,
            "mandatory_rules_applied": False,
            "rules": {},
            "note": "No jurisdiction-specific government constraints are configured.",
        }

    registered = next(
        (item for item in _registry() if item["rule_set"] == name),
        None,
    )
    path = RULES_DIR / f"{name}.json"
    if path.is_file():
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as error:
            raise ValueError(f"Unable to load planning rule set '{name}'.") from error
        if not isinstance(document, dict):
            raise ValueError(f"Planning rule set '{name}' must be a JSON object.")
        if document.get("rule_set") != name:
            raise ValueError(
                f"Planning rule set '{name}' has an inconsistent rule_set identifier."
            )
        if not isinstance(document.get("rules", {}), dict):
            raise ValueError("Planning rule set 'rules' must be an object.")
        return document

    if registered is not None:
        return registered
    raise ValueError(
        f"Unknown government rule set '{name}'. "
        f"Available rule sets: {', '.join(available_rule_sets())}"
    )


def validate_layout_against_rules(
    layout: dict[str, Any],
    rule_set: str | None,
    land_type: str | None,
    planning_area: str | None = None,
) -> dict[str, Any]:
    rule_document = load_rule_set(rule_set)
    configured = rule_document.get("rules", {})
    if not isinstance(configured, dict):
        raise ValueError("Planning rule set 'rules' must be an object.")

    errors: list[str] = []
    warnings: list[str] = []
    scope = rule_document.get("scope", "unclassified")
    source = rule_document.get("government_source")
    source_is_cited = isinstance(source, str) and bool(source.strip())
    is_verified = rule_document.get("status") == "verified" and source_is_cited
    scope_matches = scope == "structural" or planning_area == scope
    has_applicable_rules = bool(configured)
    rule_results: list[dict[str, Any]] = []

    if not is_verified:
        warnings.append(
            "Mandatory government rules were not applied: the selected rule set "
            "is unverified or has no cited official source."
        )
    elif not scope_matches:
        warnings.append(
            f"Rule set scope '{scope}' does not match planning area "
            f"'{planning_area or 'unspecified'}'; rules were not applied."
        )
    elif not has_applicable_rules:
        warnings.append(
            "No verified government rules are configured; authority confirmation "
            "is required before a compliance claim."
        )

    apply_rules = is_verified and scope_matches and has_applicable_rules
    if not apply_rules:
        for key in sorted(configured):
            rule_results.append(
                {
                    "rule": key,
                    "status": "unknown",
                    "reason": (
                        "Rule was not applied because the rule set is unverified, "
                        "out of scope, or contains no applicable configuration."
                    ),
                }
            )

    if apply_rules:
        numeric_rules = {
            "minimum_plot_width": (0.0, None),
            "maximum_plot_width": (0.0, None),
            "minimum_plot_length": (0.0, None),
            "maximum_plot_length": (0.0, None),
            "minimum_plot_area": (0.0, None),
            "maximum_plot_area": (0.0, None),
            "minimum_road_width": (0.0, None),
            "minimum_setback_distance": (0.0, None),
            "minimum_open_space_percentage": (0.0, 100.0),
            "maximum_open_space_percentage": (0.0, 100.0),
        }
        count_rules = {"minimum_plot_count", "maximum_plot_count"}
        zero_allowed_rules = {
            "minimum_setback_distance",
            "minimum_open_space_percentage",
            "maximum_open_space_percentage",
        }
        supported_rules = set(numeric_rules) | count_rules | {"allowed_land_types"}
        unknown_rules = sorted(set(configured) - supported_rules)
        if unknown_rules:
            errors.append(
                "Unsupported verified planning rule(s): " + ", ".join(unknown_rules)
            )

        valid_rules: dict[str, float] = {}
        rule_results_by_name: dict[str, dict[str, Any]] = {}
        for key, (minimum, maximum) in numeric_rules.items():
            if key not in configured or configured[key] is None:
                continue
            value = configured[key]
            if (
                not _is_finite_number(value)
                or value < minimum
                or (value == minimum and key not in zero_allowed_rules)
                or (maximum is not None and value > maximum)
            ):
                message = f"Rule '{key}' must be a finite value in its supported range."
                errors.append(message)
                rule_results_by_name[key] = {
                    "rule": key,
                    "status": "failed",
                    "message": message,
                }
                continue
            valid_rules[key] = float(value)
            rule_results_by_name[key] = {
                "rule": key,
                "status": "passed",
                "value": float(value),
            }

        valid_count_rules: dict[str, int] = {}
        for key in count_rules:
            if key not in configured or configured[key] is None:
                continue
            value = configured[key]
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                message = f"Rule '{key}' must be a positive integer."
                errors.append(message)
                rule_results_by_name[key] = {
                    "rule": key,
                    "status": "failed",
                    "message": message,
                }
                continue
            valid_count_rules[key] = value
            rule_results_by_name[key] = {
                "rule": key,
                "status": "passed",
                "value": value,
            }

        for minimum, maximum in (
            ("minimum_plot_width", "maximum_plot_width"),
            ("minimum_plot_length", "maximum_plot_length"),
            ("minimum_plot_area", "maximum_plot_area"),
            ("minimum_open_space_percentage", "maximum_open_space_percentage"),
        ):
            if (
                minimum in valid_rules
                and maximum in valid_rules
                and valid_rules[minimum] > valid_rules[maximum]
            ):
                message = f"Rule '{minimum}' must not exceed '{maximum}'."
                errors.append(message)
                rule_results_by_name[minimum]["status"] = "failed"
                rule_results_by_name[minimum]["message"] = message
                rule_results_by_name[maximum]["status"] = "failed"
                rule_results_by_name[maximum]["message"] = message
        if (
            "minimum_plot_count" in valid_count_rules
            and "maximum_plot_count" in valid_count_rules
            and valid_count_rules["minimum_plot_count"]
            > valid_count_rules["maximum_plot_count"]
        ):
            errors.append(
                "Rule 'minimum_plot_count' must not exceed 'maximum_plot_count'."
            )
            for key in ("minimum_plot_count", "maximum_plot_count"):
                rule_results_by_name[key]["status"] = "failed"
                rule_results_by_name[key]["message"] = (
                    "Minimum plot count exceeds maximum plot count."
                )

        plots = layout.get("plots", [])
        if not isinstance(plots, list):
            errors.append("Layout plots must be an array.")
            plots = []

        def check_rule(key: str, failed: bool, message: str) -> None:
            if failed:
                errors.append(message)
                result = rule_results_by_name.get(key)
                if result is not None:
                    result["status"] = "failed"
                    result["message"] = message

        dimension_rules = (
            ("minimum_plot_width", "width", True, "A plot is narrower than the configured minimum plot width."),
            ("maximum_plot_width", "width", False, "A plot exceeds the configured maximum plot width."),
            ("minimum_plot_length", "length", True, "A plot is shorter than the configured minimum plot length."),
            ("maximum_plot_length", "length", False, "A plot exceeds the configured maximum plot length."),
            ("minimum_plot_area", "area", True, "A plot area is below the configured minimum."),
            ("maximum_plot_area", "area", False, "A plot area exceeds the configured maximum."),
        )
        for key, metric, is_minimum, message in dimension_rules:
            if key not in valid_rules:
                continue
            if not plots:
                check_rule(key, True, f"Rule '{key}' cannot pass because the layout has no plots.")
                continue
            threshold = valid_rules[key]
            for plot in plots:
                actual = plot.get(metric) if isinstance(plot, dict) else None
                failed = (
                    not _is_finite_number(actual)
                    or (actual < threshold if is_minimum else actual > threshold)
                )
                check_rule(key, failed, message)

        plot_count = len(plots)
        for key, threshold in valid_count_rules.items():
            failed = (
                plot_count < threshold
                if key == "minimum_plot_count"
                else plot_count > threshold
            )
            check_rule(
                key,
                failed,
                f"Layout plot count violates configured {key}={threshold}.",
            )

        scalar_rules = (
            ("minimum_road_width", layout.get("road_width"), True,
             "Road width is below the configured minimum."),
            ("minimum_setback_distance", layout.get("setback_distance"), True,
             "Setback distance is below the configured minimum."),
            ("minimum_open_space_percentage", layout.get("achieved_open_space_percentage"), True,
             "Achieved open-space percentage is below the configured minimum."),
            ("maximum_open_space_percentage", layout.get("achieved_open_space_percentage"), False,
             "Achieved open-space percentage exceeds the configured maximum."),
        )
        for key, actual, is_minimum, message in scalar_rules:
            if key not in valid_rules:
                continue
            threshold = valid_rules[key]
            failed = (
                not _is_finite_number(actual)
                or (actual < threshold if is_minimum else actual > threshold)
            )
            check_rule(key, failed, message)

        allowed_types = configured.get("allowed_land_types")
        if "allowed_land_types" in configured:
            if (
                not isinstance(allowed_types, list)
                or not allowed_types
                or not all(isinstance(item, str) and item for item in allowed_types)
            ):
                errors.append("Rule 'allowed_land_types' must be a non-empty string array.")
                rule_results_by_name["allowed_land_types"] = {
                    "rule": "allowed_land_types",
                    "status": "failed",
                }
            elif land_type and land_type not in allowed_types:
                message = (
                    f"Land type '{land_type}' is not allowed by the selected rule set."
                )
                errors.append(message)
                rule_results_by_name["allowed_land_types"] = {
                    "rule": "allowed_land_types",
                    "status": "failed",
                    "message": message,
                }
            elif not land_type:
                warnings.append(
                    "Land-use type is unspecified; allowed-land-use verification "
                    "requires authority-confirmed official zoning."
                )
                rule_results_by_name["allowed_land_types"] = {
                    "rule": "allowed_land_types",
                    "status": "unknown",
                }
            else:
                rule_results_by_name["allowed_land_types"] = {
                    "rule": "allowed_land_types",
                    "status": "passed",
                    "value": land_type,
                }

        rule_results.extend(rule_results_by_name.values())

    return {
        "rule_set": rule_document["rule_set"],
        "label": rule_document.get("label", rule_document["rule_set"]),
        "scope": scope,
        "status": rule_document.get("status", "unverified"),
        "government_source": source,
        "rule_version": rule_document.get("rule_version"),
        "land_type": land_type,
        "planning_area": planning_area,
        "mandatory_rules_applied": apply_rules,
        "compliance_status": (
            "pass" if apply_rules and not errors
            else "fail" if apply_rules and errors
            else "unknown"
        ),
        "is_valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "rule_results": rule_results,
    }


_CONFIGURABLE_NUMERIC_RULES = {
    "minimum_plot_width": (0.0, "plot width"),
    "maximum_plot_width": (0.0, "plot width"),
    "minimum_plot_length": (0.0, "plot length"),
    "maximum_plot_length": (0.0, "plot length"),
    "minimum_plot_area": (0.0, "plot area"),
    "maximum_plot_area": (0.0, "plot area"),
    "minimum_road_width": (0.0, "road width"),
    "minimum_setback_distance": (0.0, "setback distance"),
    "minimum_buildable_area": (0.0, "buildable area"),
    "minimum_open_space_percentage": (0.0, "open-space percentage"),
    "maximum_open_space_percentage": (0.0, "open-space percentage"),
    "road_access_tolerance": (0.0, "road-access tolerance"),
}
_CONFIGURABLE_COUNT_RULES = {"minimum_plot_count", "maximum_plot_count"}
_CONFIGURABLE_BOOLEAN_RULES = {"require_road_access", "require_connected_roads"}
_CONFIGURABLE_ZERO_ALLOWED = {
    "minimum_setback_distance",
    "minimum_buildable_area",
    "minimum_open_space_percentage",
    "maximum_open_space_percentage",
    "road_access_tolerance",
}


def validate_configurable_constraints(
    layout: dict[str, Any],
    constraints: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate caller-supplied structural constraints without legal defaults."""
    if constraints is None:
        constraints = {}
    if not isinstance(constraints, dict):
        raise ValueError("Planning constraints must be an object.")
    supported = (
        set(_CONFIGURABLE_NUMERIC_RULES)
        | _CONFIGURABLE_COUNT_RULES
        | _CONFIGURABLE_BOOLEAN_RULES
        | {"optimization_objective"}
    )
    unknown = sorted(set(constraints) - supported)
    if unknown:
        raise ValueError(
            "Unsupported planning constraint(s): " + ", ".join(unknown)
        )

    normalized: dict[str, float | int | bool | str] = {}
    errors: list[str] = []
    warnings: list[str] = []
    results: list[dict[str, Any]] = []
    suggestions: list[str] = []

    for name, (minimum, _) in _CONFIGURABLE_NUMERIC_RULES.items():
        if name not in constraints or constraints[name] is None:
            continue
        value = constraints[name]
        if (
            not _is_finite_number(value)
            or value < minimum
            or (name not in _CONFIGURABLE_ZERO_ALLOWED and value == 0)
        ):
            raise ValueError(f"Constraint '{name}' must be a finite positive number.")
        normalized[name] = float(value)

    for name in _CONFIGURABLE_COUNT_RULES:
        if name not in constraints or constraints[name] is None:
            continue
        value = constraints[name]
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or value < 1
        ):
            raise ValueError(f"Constraint '{name}' must be a positive integer.")
        normalized[name] = value

    for name in _CONFIGURABLE_BOOLEAN_RULES:
        if name not in constraints or constraints[name] is None:
            continue
        value = constraints[name]
        if not isinstance(value, bool):
            raise ValueError(f"Constraint '{name}' must be a boolean.")
        normalized[name] = value

    if "optimization_objective" in constraints:
        objective = constraints["optimization_objective"]
        supported_objectives = {
            "balanced_development",
            "maximum_utilization",
            "green_development",
            "premium_residential",
        }
        if objective not in supported_objectives:
            raise ValueError("Unsupported planning optimization objective.")
        normalized["optimization_objective"] = objective

    for lower, upper in (
        ("minimum_plot_width", "maximum_plot_width"),
        ("minimum_plot_length", "maximum_plot_length"),
        ("minimum_plot_area", "maximum_plot_area"),
        ("minimum_open_space_percentage", "maximum_open_space_percentage"),
        ("minimum_plot_count", "maximum_plot_count"),
    ):
        if lower in normalized and upper in normalized and normalized[lower] > normalized[upper]:
            raise ValueError(f"Constraint '{lower}' must not exceed '{upper}'.")

    plots = layout.get("plots", [])
    if not isinstance(plots, list):
        raise ValueError("Layout plots must be a list.")
    plot_count = len(plots)
    land = layout.get("land_geometry")
    road = layout.get("road_geometry")
    access_tolerance = float(normalized.get("road_access_tolerance", 1e-6))

    def check(rule: str, failed: bool, message: str, suggestion: str) -> None:
        results.append(
            {
                "rule": rule,
                "status": "failed" if failed else "passed",
                "message": message,
                "suggestion": suggestion if failed else None,
            }
        )
        if failed:
            errors.append(message)
            suggestions.append(suggestion)

    for name, value in normalized.items():
        if name in _CONFIGURABLE_BOOLEAN_RULES or name == "road_access_tolerance":
            continue
        metric_name = name.removeprefix("minimum_").removeprefix("maximum_")
        if name in _CONFIGURABLE_COUNT_RULES:
            actual = plot_count
        elif metric_name == "road_width":
            actual = layout.get("road_width")
        elif metric_name == "setback_distance":
            actual = layout.get("setback_distance")
        elif metric_name == "buildable_area":
            actual = layout.get("buildable_area")
        elif metric_name == "open_space_percentage":
            actual = layout.get("achieved_open_space_percentage")
        else:
            actual = None

        if metric_name in {"plot_width", "plot_length", "plot_area"}:
            accessor = metric_name.removeprefix("plot_")
            if not plots:
                check(
                    name,
                    True,
                    f"Layout has no plots to validate against {name}.",
                    f"Generate at least one plot satisfying {name}={value:g}.",
                )
            for index, plot in enumerate(plots, start=1):
                actual = plot.get(accessor) if isinstance(plot, dict) else None
                below = name.startswith("minimum_")
                failed = (
                    not _is_finite_number(actual)
                    or (actual < value if below else actual > value)
                )
                check(
                    name,
                    failed,
                    f"Plot {index} {accessor} violates configured {name}={value:g}.",
                    f"Adjust plot dimensions so every plot satisfies {name}={value:g}.",
                )
            continue

        if name in {"minimum_plot_count", "maximum_plot_count"}:
            failed = plot_count < value if name.startswith("minimum_") else plot_count > value
        elif name == "minimum_road_width":
            failed = not _is_finite_number(actual) or actual < value
        elif name == "minimum_setback_distance":
            failed = not _is_finite_number(actual) or actual < value
        elif name == "minimum_buildable_area":
            failed = not _is_finite_number(actual) or actual < value
        elif name in {
            "minimum_open_space_percentage",
            "maximum_open_space_percentage",
        }:
            failed = (
                not _is_finite_number(actual)
                or (
                    actual < value
                    if name.startswith("minimum_")
                    else actual > value
                )
            )
        else:
            continue
        check(
            name,
            failed,
            f"Layout value for {metric_name} violates configured {name}={value}.",
            f"Adjust the layout so {metric_name} satisfies {name}={value}.",
        )

    if normalized.get("require_road_access"):
        if not isinstance(land, Polygon) or road is None or not hasattr(road, "is_empty"):
            raise ValueError(
                "Land and road geometry are required to validate road access."
            )
        for index, plot in enumerate(plots, start=1):
            try:
                plot_geometry = Polygon(plot["boundary"])
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(
                    f"Plot {index} has invalid geometry for road-access validation."
                ) from error
            failed = (
                road.is_empty
                or not road.is_valid
                or plot_geometry.boundary.intersection(road.boundary).length
                <= access_tolerance
            )
            check(
                "require_road_access",
                failed,
                f"Plot {index} does not have direct road frontage.",
                f"Provide plot {index} with a shared road-frontage edge longer than {access_tolerance:g} metres.",
            )

    if normalized.get("require_connected_roads"):
        if not isinstance(land, Polygon) or road is None or not hasattr(road, "is_empty"):
            raise ValueError(
                "Land and road geometry are required to validate road connectivity."
            )
        components = (
            list(road.geoms)
            if not road.is_empty and hasattr(road, "geoms")
            else [road]
        )
        connected_components = components[:1]
        remaining_components = components[1:]
        while connected_components and remaining_components:
            newly_connected = [
                component
                for component in remaining_components
                if any(
                    component.distance(connected) <= access_tolerance
                    for connected in connected_components
                )
            ]
            if not newly_connected:
                break
            connected_components.extend(newly_connected)
            remaining_components = [
                component
                for component in remaining_components
                if component not in newly_connected
            ]
        failed = (
            road.is_empty
            or not road.is_valid
            or bool(remaining_components)
            or not road.intersects(land.boundary)
            or (
                isinstance(layout.get("road_network"), dict)
                and layout["road_network"].get("connected") is not True
            )
        )
        check(
            "require_connected_roads",
            failed,
            "Road network must be valid and connect to the land boundary.",
            "Extend at least one road to the land boundary and reconnect road segments.",
        )

    if not normalized.keys() - {"optimization_objective"}:
        warnings.append("No caller-configured structural constraints were evaluated.")
    return {
        "is_valid": not errors,
        "constraints": normalized,
        "errors": errors,
        "warnings": warnings,
        "suggestions": suggestions,
        "rule_results": results,
    }
