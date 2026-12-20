"""Backend-owned government rule registry and independent layout validation."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any


DEFAULT_RULE_SET = "structural"
RULES_DIR = Path(__file__).resolve().parents[1] / "planning_rules"
REGISTRY_PATH = RULES_DIR / "registry.json"


def _is_finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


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
        for key in (
            "minimum_plot_width",
            "maximum_plot_width",
            "minimum_plot_length",
            "maximum_plot_length",
            "minimum_plot_area",
            "maximum_plot_area",
            "minimum_road_width",
            "minimum_setback_distance",
            "minimum_open_space_percentage",
            "maximum_open_space_percentage",
        ):
            if key in configured and (
                not isinstance(configured[key], (int, float))
                or isinstance(configured[key], bool)
                or not math.isfinite(float(configured[key]))
            ):
                errors.append(f"Rule '{key}' must be numeric.")
            elif key in configured:
                rule_results.append(
                    {
                        "rule": key,
                        "status": "enabled",
                        "value": configured[key],
                    }
                )

        for plot in layout.get("plots", []):
            width = plot.get("width")
            length = plot.get("length")
            area = plot.get("area")
            if configured.get("minimum_plot_width") is not None and (
                not _is_finite_number(width)
                or width < configured["minimum_plot_width"]
            ):
                errors.append("A plot is narrower than the configured minimum plot width.")
            if configured.get("maximum_plot_width") is not None and (
                not _is_finite_number(width)
                or width > configured["maximum_plot_width"]
            ):
                errors.append("A plot exceeds the configured maximum plot width.")
            if configured.get("minimum_plot_length") is not None and (
                not _is_finite_number(length)
                or length < configured["minimum_plot_length"]
            ):
                errors.append("A plot is shorter than the configured minimum plot length.")
            if configured.get("maximum_plot_length") is not None and (
                not _is_finite_number(length)
                or length > configured["maximum_plot_length"]
            ):
                errors.append("A plot exceeds the configured maximum plot length.")
            if configured.get("minimum_plot_area") is not None and (
                not _is_finite_number(area)
                or area < configured["minimum_plot_area"]
            ):
                errors.append("A plot area is below the configured minimum.")
            if configured.get("maximum_plot_area") is not None and (
                not _is_finite_number(area)
                or area > configured["maximum_plot_area"]
            ):
                errors.append("A plot area exceeds the configured maximum.")

        road_width = layout.get("road_width")
        if configured.get("minimum_road_width") is not None and (
            not _is_finite_number(road_width)
            or road_width < configured["minimum_road_width"]
        ):
            errors.append("Road width is below the configured minimum.")

        setback = layout.get("setback_distance")
        if configured.get("minimum_setback_distance") is not None and (
            not _is_finite_number(setback)
            or setback < configured["minimum_setback_distance"]
        ):
            errors.append("Setback distance is below the configured minimum.")

        open_space = layout.get("achieved_open_space_percentage")
        if configured.get("minimum_open_space_percentage") is not None and (
            not _is_finite_number(open_space)
            or open_space < configured["minimum_open_space_percentage"]
        ):
            errors.append("Achieved open-space percentage is below the configured minimum.")
        if configured.get("maximum_open_space_percentage") is not None and (
            not _is_finite_number(open_space)
            or open_space > configured["maximum_open_space_percentage"]
        ):
            errors.append("Achieved open-space percentage exceeds the configured maximum.")

        allowed_types = configured.get("allowed_land_types")
        if "allowed_land_types" in configured:
            if (
                not isinstance(allowed_types, list)
                or not allowed_types
                or not all(isinstance(item, str) and item for item in allowed_types)
            ):
                errors.append("Rule 'allowed_land_types' must be a non-empty string array.")
            elif land_type and land_type not in allowed_types:
                errors.append(
                    f"Land type '{land_type}' is not allowed by the selected rule set."
                )
            elif not land_type:
                warnings.append(
                    "Land-use type is unspecified; allowed-land-use verification "
                    "requires authority-confirmed official zoning."
                )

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
