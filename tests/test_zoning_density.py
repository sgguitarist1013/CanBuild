import pytest
from shapely.geometry import box

from parcel_engine import conceptual_massing, lot_area_sqft
from research_pipeline import public_report
from zoning_density import AreaPerUnitRule, CAMBRIDGE_C1_SOURCE, minimum_lot_area_screen


def test_area_only_base_plus_increment_reference():
    # Historic Boston Article 51 Table D example, not an active district config.
    rule = AreaPerUnitRule("lot_area", 2500, base_units=2, base_area_sqft=5000)
    assert rule.area_only_ceiling(4999, measured_basis="lot_area") == 0
    assert rule.area_only_ceiling(5000, measured_basis="lot_area") == 2
    assert rule.area_only_ceiling("7499.999", measured_basis="lot_area") == 2
    assert rule.area_only_ceiling(7500, measured_basis="lot_area") == 3


def test_area_only_simple_divisor_with_separate_minimum():
    # Arlington B5 dimensional example; parcel use is gated separately.
    rule = AreaPerUnitRule("lot_area", 550, minimum_site_area_sqft=20000)
    assert rule.area_only_ceiling(19999, measured_basis="lot_area") == 0
    assert rule.area_only_ceiling(20000, measured_basis="lot_area") == 36


def test_explicit_area_basis_and_invalid_measurement():
    rule = AreaPerUnitRule("zoning_gfa", 900)
    assert rule.area_only_ceiling(5000, measured_basis="lot_area") is None
    assert rule.area_only_ceiling("2699.99", measured_basis="zoning_gfa") == 2
    assert rule.area_only_ceiling(2700, measured_basis="zoning_gfa") == 3
    for invalid in (None, True, 0, -1, "NaN", float("inf"), "5000 sf"):
        assert rule.area_only_ceiling(invalid, measured_basis="zoning_gfa") is None
    with pytest.raises(ValueError):
        AreaPerUnitRule("zoning_gfa", 900, minimum_site_area_sqft=5000)


def test_cambridge_threshold_is_not_a_divisor_and_cannot_round_up():
    assert minimum_lot_area_screen(5000, 5000, 5000) == "at_or_above_threshold"
    assert minimum_lot_area_screen(5000, 5000, 4999.99) == "sources_disagree"
    assert minimum_lot_area_screen(5000, 4999.9, 4999) == "below_threshold"
    assert minimum_lot_area_screen(5000, 5010, None) == "unresolved"
    assert lot_area_sqft({"LOT_SIZE": 4999.8, "LOT_UNITS": "SF"}, rounded=False) == 4999.8
    plot = box(0, 0, 100, 60)
    assert "inclusionary_scenario" not in conceptual_massing(plot, {
        "gis_area_sqft_approx": 5000, "assessor_lot_area_sqft_unrounded": 4999.8,
    }, None, "CAMBRIDGE", "C-1")
    assert "inclusionary_scenario" not in conceptual_massing(plot, {
        "gis_area_sqft_approx": 6000, "area_source": "GIS polygon area, approximate",
    }, None, "CAMBRIDGE", "C-1")


def test_partial_report_limits_cambridge_reference_to_exact_verified_map():
    raw = {
        "municipality_match": {"municipality": "Cambridge"},
        "parcel": {"parcel_number": "1-1", "assessor_site_address": "TEST ST",
                   "gis_area_sqft_approx": 5000, "area_source": "MassGIS assessor LOT_SIZE",
                   "polygon_area_sqft_unrounded": 5200, "assessor_lot_area_sqft_unrounded": 4999.8},
        "zoning": {"district": "C-1", "source_url": CAMBRIDGE_C1_SOURCE,
                   "match_method": "At least 98% selected-parcel polygon coverage"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
    }
    result = public_report(raw)
    assert result["ready"] is False
    rule = dict(result["base_zoning_unit_rule"])
    from zoning_density import CAMBRIDGE_C1_TABLE, CAMBRIDGE_OPEN_SPACE_ORDINANCE
    assert rule.pop("dimensional_reference") == {
        "base_max_stories_above_grade": 4, "base_max_height_ft": 45,
        "base_front_setback_ft": 10, "base_side_or_rear_setback_ft": 5,
        "open_space_pct_of_lot": 30, "private_pct_of_required_open_space": 50,
        "permeable_pct_of_required_open_space": 50,
        "source_url": CAMBRIDGE_C1_TABLE + "#page=14", "footnotes_url": CAMBRIDGE_C1_TABLE + "#page=16",
        "open_space_url": CAMBRIDGE_OPEN_SPACE_ORDINANCE + "#page=3",
    }
    review = rule.pop("development_review_reference")
    assert review["application_scope"] == "new_multifamily_base_path_only"
    assert (review["notice_stories_strictly_above"], review["notice_height_ft_strictly_above"]) == (3, 35)
    assert (review["notice_sign_days_total"], review["notice_sign_days_before_meeting"]) == (20, 10)
    assert review["notice_ordinance_url"] == CAMBRIDGE_C1_TABLE + "#page=22"
    assert rule == {
        "basis": "no_base_residential_lot_area_per_unit", "source_url": CAMBRIDGE_C1_SOURCE,
        "inclusionary_min_lot_sqft": 5000, "approximate_lot_area_screen": "sources_disagree",
        "inclusionary_project_thresholds": {
            "minimum_dwelling_units": 10, "minimum_gross_residential_sqft": 10000,
            "affordable_percent_of_dwelling_unit_net_floor_area": 20,
            "source_url": "https://www.cambridgema.gov/-/media/files/cdd/housing/inclusionary/ihpplanform.pdf#page=2",
        },
    }
    assert "existing_building" not in result
    assert "developer_comparison" not in result
    assert "base_zoning_unit_rule" not in public_report(dict(raw, zoning=dict(raw["zoning"], historical_reference=True)))
    assert "base_zoning_unit_rule" not in public_report(dict(raw, verification={}))
    assert "base_zoning_unit_rule" not in public_report(dict(raw, municipality_match={"municipality": "Worcester"}))
    assert "base_zoning_unit_rule" not in public_report(dict(raw, zoning=dict(raw["zoning"], district="C-1A")))

def test_cambridge_project_thresholds_do_not_confuse_hunting_concept_with_verified_entitlement():
    from zoning_density import cambridge_inclusionary_threshold as screen

    counts_and_area = [(4, 900, 900), (5, 650, 700)]
    units = sum(count for count, _, _ in counts_and_area)
    net_low = sum(count * low for count, low, _ in counts_and_area)
    net_high = sum(count * high for count, _, high in counts_and_area)
    assert (units, net_low, net_high) == (9, 6850, 7100)
    assert (9000 - net_high, 9500 - net_low) == (1900, 2650)
    assert screen(units, 9500) == ("below_on_inputs_aggregation_unreviewed", [])
    assert screen(9, 9999, aggregation_reviewed=True) == ("below_numeric_thresholds", [])
    assert screen(9, 10000) == ("threshold_met", ["gross_residential_floor_area"])
    assert screen(10, 9999) == ("threshold_met", ["dwelling_units"])
    assert screen(10, None) == ("threshold_met", ["dwelling_units"])
    assert screen(9, None, aggregation_reviewed=True) == ("missing_project_totals", [])
    assert screen(True, 9999, aggregation_reviewed=True) == ("missing_project_totals", [])


def test_arlington_base_area_only_never_applies_to_overlay_or_disagreement():
    from zoning_density import arlington_b5_base_reference as ref

    clear = {"status": "no mapped intersection", "labels": []}
    assert ref(20000, "20000.01", clear)["area_only_whole_units"] == 36
    assert ref(19999, "19999.99", clear)["screen"] == "below_minimum"
    assert ref("19999.99", 20000, clear)["screen"] == "area_sources_disagree"
    assert ref(20349, 20350, clear)["screen"] == "area_sources_disagree"
    assert ref(None, 22000, clear)["screen"] == "missing_area"
    for row, expected in (
        (None, "overlay_unresolved"),
        ({"status": "unavailable", "labels": []}, "overlay_unresolved"),
        ({"status": "mapped intersection", "labels": []}, "overlay_unresolved"),
        ({"status": "mapped intersection", "labels": ["Mass Ave/Broadway Multi-Family Housing"]}, "mapped_multifamily_overlay"),
        ({"status": "mapped intersection", "labels": ["Neighborhood Multi-Family Housing"]}, "mapped_multifamily_overlay"),
        ({"status": "mapped intersection", "labels": ["Russell District"]}, "other_mapped_overlay"),
    ):
        data = ref(22000, 22000, row)
        assert data["screen"] == expected and "area_only_whole_units" not in data


def test_arlington_base_area_rule_requires_exact_town_district_and_separate_sources():
    from municipal_zoning import ARLINGTON

    report = {
        "municipality_match": {"municipality": "Arlington"},
        "parcel": {"parcel_number": "X-1", "assessor_site_address": "1 TEST ST",
                   "assessor_lot_area_sqft_unrounded": 20350, "polygon_area_sqft_unrounded": 20500,
                   "area_source": "MassGIS assessor LOT_SIZE"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "zoning": {"district": "B5", "source_url": ARLINGTON + "/1",
                   "match_method": "At least 98% selected-parcel polygon coverage"},
        "constraints": [{"source_url": ARLINGTON + "/0", "status": "no mapped intersection", "labels": []}],
    }
    result = public_report(report)
    assert result["ready"] is False
    assert result["base_zoning_unit_rule"]["area_only_whole_units"] == 37
    assert "zoning_potential" not in result and "redevelopment" not in result
    assert "base_zoning_unit_rule" not in public_report({**report, "verification": {}})
    for wrong_scope in ({"district": "B4"}, {"source_url": "https://example.gov/zoning"}, {"historical_reference": True}):
        assert "base_zoning_unit_rule" not in public_report({**report, "zoning": {**report["zoning"], **wrong_scope}})
    no_overlay = public_report({**report, "constraints": []})
    assert no_overlay["base_zoning_unit_rule"]["screen"] == "overlay_unresolved"
    fallback = public_report({**report, "parcel": {**report["parcel"], "area_source": "GIS estimate"}})
    assert fallback["base_zoning_unit_rule"]["screen"] == "missing_area"


def test_somerville_ur_apartment_gfa_rule_uses_lot_tier_and_rounds_up():
    from zoning_density import somerville_ur_apartment_area_only as count

    options = {"applicable_base_rule_verified": True}
    assert count("4999.99", 4500, **options) == 3
    assert count(5000, 4500, **options) == 4
    assert count(5000, "4500.001", **options) == 5
    assert count(5000, 4500, **options, energy_and_leed_verified=True) == 6
    assert count(5000, 4500, **options, energy_and_leed_verified="reported") == 4
    assert count(5000, 4500) is None
    assert count(5000, None, **options) is None
    assert count(True, 4500, **options) is None
    assert count(5000, "NaN", **options) is None


def test_live_ur_base_summary_never_promotes_assessor_area_to_project_gfa():
    from municipal_zoning import SOMERVILLE_PARCEL_ZONING

    raw = {"parcel": {"parcel_number": "12-A-3", "assessor_site_address": "5 TEST ST",
                      "assessor_lot_area_sqft_unrounded": 5050},
           "existing_building": {"building_area_sqft": 4500},
           "municipality_match": {"municipality": "Somerville"},
           "verification": {"parcel": "Somerville municipal parcel GIS; not a legal survey"},
           "zoning": {"district": "UR", "source_url": SOMERVILLE_PARCEL_ZONING, "map_feed": "city_exact_parcel",
                      "match_method": "At least 98% selected-parcel polygon coverage"}}
    result = public_report(raw)
    rule = result["base_zoning_unit_rule"]
    assert rule["basis"] == "somerville_ur_apartment_building_gfa"
    assert (rule["lot_tier_sqft"], rule["gfa_factor_below_lot_tier"], rule["gfa_factor_at_or_above_lot_tier"]) == (5000, 1500, 1125)
    assert "area_only_whole_units" not in rule
    assert not result["ready"] and "zoning_potential" not in result
    for changed in ({"map_feed": "point"}, {"source_url": "https://example.org/"},
                    {"historical_reference": True}, {"district": "MR3"}):
        altered = {**raw, "zoning": {**raw["zoning"], **changed}}
        assert "base_zoning_unit_rule" not in public_report(altered)
    nr = public_report({**raw, "zoning": {**raw["zoning"], "district": "NR"}})["base_zoning_unit_rule"]
    assert nr["basis"] == "principal_building_type" and nr["maximum_units_in_this_building_type"] == 3
