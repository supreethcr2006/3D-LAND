import pytest

import app.planning_rules as planning_rules
from app.planning_rules import (
    available_rule_sets,
    load_rule_set,
    validate_layout_against_rules,
)


def test_jurisdiction_rule_sets_are_listed_and_unverified():
    assert {
        "karnataka_2025_outside_lpa",
        "bengaluru_bda_declared_lpa",
        "other_declared_lpa",
        "india_central",
    }.issubset(available_rule_sets())
    assert load_rule_set("karnataka_2025_outside_lpa")["rules"] == {}
    assert (
        load_rule_set("karnataka_2025_outside_lpa")["status"]
        == "unverified_pending_source"
    )


def test_unverified_karnataka_rules_are_not_applied_to_bengaluru():
    result = validate_layout_against_rules(
        {"plots": []},
        "karnataka_2025_outside_lpa",
        land_type="residential",
        planning_area="bengaluru_bda_declared_lpa",
    )

    assert result["mandatory_rules_applied"] is False
    assert result["compliance_status"] == "unknown"
    assert result["is_valid"] is True
    assert result["warnings"]


def test_structural_set_has_no_government_rules():
    result = validate_layout_against_rules(
        {
            "plots": [{"width": 10, "length": 12, "area": 120}],
            "road_width": 4,
            "setback_distance": 1,
            "achieved_open_space_percentage": 10,
        },
        "structural",
        land_type="residential",
        planning_area="unknown",
    )

    assert result["status"] == "no_government_rules"
    assert result["mandatory_rules_applied"] is False
    assert result["compliance_status"] == "unknown"
    assert result["government_source"] is None
    assert result["errors"] == []


def test_unverified_rules_remain_disabled_even_for_matching_scope():
    result = validate_layout_against_rules(
        {
            "plots": [{"width": 1, "length": 1, "area": 1}],
            "road_width": 1,
            "setback_distance": 0,
            "achieved_open_space_percentage": 0,
        },
        "karnataka_2025_outside_lpa",
        land_type="residential",
        planning_area="karnataka_outside_lpa",
    )

    assert result["mandatory_rules_applied"] is False
    assert result["compliance_status"] == "unknown"
    assert result["is_valid"] is True
    assert result["errors"] == []


def test_registry_entries_cite_the_reference_pdf_but_have_no_government_source():
    for rule_set in (
        "karnataka_2025_outside_lpa",
        "bengaluru_bda_declared_lpa",
        "other_declared_lpa",
        "india_central",
    ):
        document = load_rule_set(rule_set)
        assert document["government_source"] is None
        assert document["rules"] == {}
        assert document["reference_document"].endswith(
            "India_Karnataka_Residential_Layout_Planning_Rules_Copilot_Reference.pdf"
        )


@pytest.mark.parametrize(
    "rules",
    [
        {"minimum_plot_width": "not-a-number"},
        {"minimum_plot_width": 8, "maximum_plot_width": 4},
    ],
)
def test_invalid_verified_rule_values_are_reported_without_comparison_errors(
    monkeypatch, rules
):
    monkeypatch.setattr(
        planning_rules,
        "load_rule_set",
        lambda _: {
            "rule_set": "verified-test",
            "label": "Test rules",
            "scope": "structural",
            "status": "verified",
            "government_source": "test fixture",
            "rules": rules,
        },
    )

    result = validate_layout_against_rules(
        {
            "plots": [{"width": 5, "length": 6, "area": 30}],
            "road_width": 3,
            "setback_distance": 0,
            "achieved_open_space_percentage": 0,
        },
        "verified-test",
        land_type="residential",
    )

    assert result["is_valid"] is False
    assert result["compliance_status"] == "fail"
    assert result["errors"]


def test_verified_plot_rule_fails_when_layout_has_no_plots(monkeypatch):
    monkeypatch.setattr(
        planning_rules,
        "load_rule_set",
        lambda _: {
            "rule_set": "verified-test",
            "label": "Test rules",
            "scope": "structural",
            "status": "verified",
            "government_source": "test fixture",
            "rules": {"minimum_plot_width": 3},
        },
    )

    result = validate_layout_against_rules(
        {"plots": []},
        "verified-test",
        land_type="residential",
    )

    assert result["is_valid"] is False
    assert any("no plots" in error for error in result["errors"])
