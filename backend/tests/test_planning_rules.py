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
