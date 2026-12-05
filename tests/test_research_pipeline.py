from research_pipeline import guard_report, inspect_report


def test_unmatched_property_keeps_all_property_specific_sections_unavailable():
    quality = inspect_report({"parcel": None, "parcel_candidates": [], "zoning": None})
    checks = {check["key"]: check for check in quality["checks"]}
    assert checks["parcel_identity"]["state"] == "unavailable"
    assert checks["zoning"]["state"] == "unavailable"
    assert checks["buildout"]["state"] == "unavailable"
    assert checks["economics"]["state"] == "unavailable"


def test_ambiguous_parcel_and_historical_zoning_are_explicit_review_items():
    quality = inspect_report({
        "parcel": None, "address": "95 Main St", "parcel_candidates": [{"parcel_number": "1"}],
        "zoning": {"district": "R-1", "historical_reference": "old map"},
        "constraints": [{"name": "Historic", "status": "unavailable"}],
    })
    checks = {check["key"]: check for check in quality["checks"]}
    assert checks["parcel_identity"]["state"] == "review"
    assert checks["zoning"]["state"] == "review"
    assert checks["site_constraints"]["state"] == "review"
    assert quality["status"] == "review_required"


def test_market_range_must_have_three_sales_and_valid_bounds():
    quality = inspect_report({"current_valuation": {"market_range": {
        "low": 1_200_000, "high": 1_000_000, "comp_count": 2,
    }}})
    check = next(row for row in quality["checks"] if row["key"] == "as_is_comps")
    assert check["state"] == "error"


def test_priced_buildout_flags_cohorts_without_three_comparable_projects():
    quality = inspect_report({"redevelopment": {"best": {
        "gross_area_sqft": 12000, "sellout_low": 1_000_000,
        "unit_mix": [{"market_units": 3, "price_per_sqft_low": 700,
                      "price_per_sqft_high": 900, "comparable_projects": 2}],
    }}})
    checks = {check["key"]: check for check in quality["checks"]}
    assert checks["buildout"]["state"] == "error"
    assert checks["economics"]["state"] == "error"
    assert quality["status"] == "error"


def test_valid_scenario_still_carries_local_review_and_cost_assumption_limits():
    quality = inspect_report({
        "parcel": {"parcel_number": "1"}, "address": "95 Main St",
        "zoning": {"district": "R-1"}, "constraints": [],
        "constraints_screen_complete": True,
        "zoning_potential": {"rule_basis_verified": True},
        "redevelopment": {"best": {"gross_area_sqft": 12000,
            "sellout_low": 1_000_000, "sellout_high": 1_200_000,
            "cost_low": 900_000, "cost_high": 1_100_000,
            "surplus_low": -100_000, "surplus_high": 300_000,
            "unit_mix": [{"market_units": 3, "price_per_sqft_low": 700,
                          "price_per_sqft_high": 900, "comparable_projects": 3}] }},
    })
    checks = {check["key"]: check for check in quality["checks"]}
    assert checks["parcel_identity"]["state"] == "supported"
    assert checks["economics"]["state"] == "supported"


def test_incomplete_public_report_contains_no_property_facts_or_partial_estimates():
    from research_pipeline import public_report

    report = {"address": "229 MAIN ST, MONSON, MA", "parcel": {"owner": "PRIVATE OWNER"},
              "current_valuation": {"market_range": None}, "research_quality": {"status": "partial"}}
    published = public_report(report)
    assert published["ready"] is False and published["status"] == "incomplete"
    assert set(published) == {"ready", "status", "message", "remaining_checks"}
    assert "229 MAIN ST" not in str(published) and "PRIVATE OWNER" not in str(published)


def test_verified_record_is_allowlisted_but_unverified_estimates_are_not_published():
    from research_pipeline import public_report

    report = {
        "address": "95 Magazine Street, Cambridge, MA",
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"parcel_number": "95", "assessor_site_address": "95 MAGAZINE ST",
                   "fiscal_year": 2026, "recorded_owners": ["Test Owner"], "last_transfer": {"price": 1}},
        "zoning": {"district": "A-1"},
        "redevelopment": {"best": {"gross_area_sqft": 14000}},
    }
    published = public_report(guard_report(report))
    assert published["ready"] is False
    assert published["parcel_record"] == {
        "parcel_number": "95", "assessor_site_address": "95 MAGAZINE ST", "fiscal_year": 2026,
        "recorded_owners": ["Test Owner"], "match": "verified_address", "source": "MassGIS assessor extract",
    }
    assert "Verify current zoning and amendments" in published["remaining_checks"]
    assert "redevelopment" not in published and "zoning" not in published


def test_boston_candidates_hide_owners_and_selected_alias_does_not_clear_identity_check():
    from research_pipeline import public_report

    candidate = {"parcel_number": "0303029000", "address": "38 ATLANTIC AV", "recorded_owner": "Test Owner"}
    pending = public_report({"parcel_candidates": [candidate]})
    assert pending["parcel_candidates"] == [{"parcel_number": "0303029000", "address": "38 ATLANTIC AV"}]

    result = public_report({
        "address": "1 Lewis Wharf, Boston, MA",
        "parcel": {"parcel_number": "0303029000", "assessor_site_address": "38 ATLANTIC AV"},
        "verification": {"parcel": "User-selected Boston assessor record; address alias not verified"},
    })
    assert not result["ready"] and "Confirm the parcel" in result["remaining_checks"]
    assert result["parcel_record"]["match"] == "selected_record"


def test_report_is_released_only_after_every_required_stage_is_supported():
    from research_pipeline import public_report

    complete = {
        "address": "95 Example St, Test, MA", "parcel": {"parcel_number": "1"},
        "lawful_existing_use": {"parcel_number": "1", "verification": "reviewed_municipal_record",
            "record_type": "occupancy_certificate", "record_id": "CO-1", "building_count": 1,
            "dwelling_unit_count": 2, "source_url": "https://example.gov/records/CO-1"},
        "zoning": {"district": "R-1", "current_rules_verified": True},
        "constraints_screen_complete": True,
        "zoning_potential": {"rule_basis_verified": True},
        "current_valuation": {"market_range": {"low": 1_000_000, "high": 1_200_000, "comp_count": 3}},
        "redevelopment": {"comparison_status": "verified", "highest_and_best_use": "rebuild", "best": {
            "gross_area_sqft": 12000, "sellout_low": 2_000_000, "sellout_high": 2_400_000,
            "cost_low": 1_500_000, "cost_high": 1_800_000,
            "surplus_low": 200_000, "surplus_high": 900_000,
            "cost_lines": [{"name": "Construction", "upside": 1_000_000, "downside": 1_200_000}],
            "unit_mix": [{"market_units": 3, "price_per_sqft_low": 1000,
                          "price_per_sqft_high": 1200, "comparable_projects": 3}],
        }},
    }
    def reviewed(finding):
        return {"parcel_number": "1", "verification": "reviewed", "finding": finding,
                "basis": "Synthetic reviewed fixture", "source_url": "https://example.gov/reviews/1"}

    def case(sellout, cost):
        return {"gross_sellout": sellout, "total_cost": cost, "break_even_sellout": cost + 5_000,
                "profit": sellout - cost, "return_on_cost": (sellout - cost) / cost}

    complete["redevelopment"]["reviewed_options"] = {
        "retain_renovate": {"status": "not_feasible", "evidence": {"legal": reviewed("prohibited")}},
        "add_convert": {"status": "not_feasible", "evidence": {"physical": reviewed("does_not_fit")}},
        "rebuild": {"status": "by_right", "acquisition_basis": 1_100_000,
                    "exit_strategy": "separate_condo_sales",
                    "evidence": {"legal": reviewed("by_right"), "physical": reviewed("fits"),
                                 "sale_disposition": reviewed("separate_condo_conveyance_supported"),
                                 "finished_value": {**reviewed("supported"), "pricing_basis": "separate_condo_sales"},
                                 "costs": reviewed("supported")},
                    "pro_forma": {"base": case(2_200_000, 1_500_000), "downside": case(2_000_000, 1_800_000)},
                    "cost_lines": [{"name": "As-is acquisition basis", "base": 1_100_000, "downside": 1_100_000},
                                   {"name": "All other modeled costs", "base": 400_000, "downside": 700_000}]},
    }
    released = public_report(guard_report(complete))
    assert released["ready"] is True
    assert released["address"] == complete["address"]
    assert "redevelopment" not in released
    comparison = released["developer_comparison"]
    assert comparison["selected_use"] == "rebuild"
    assert len(comparison["paths"]) == 4 and comparison["paths"][-1]["pro_forma"]["base"]["profit"] == 700_000
    assert comparison["paths"][-1]["exit_strategy"] == "separate_condo_sales"
    assert "evidence" not in str(comparison)
    complete["redevelopment"]["reviewed_options"]["rebuild"]["cost_lines"][1]["base"] -= 1
    assert not public_report(complete)["ready"]
    complete["redevelopment"]["reviewed_options"]["rebuild"]["cost_lines"][1]["base"] += 1
    complete["redevelopment"]["highest_and_best_use"] = "no_project"
    assert public_report(guard_report(complete))["ready"] is False
    complete["redevelopment"]["comparison_status"] = "incomplete"
    complete["redevelopment"]["highest_and_best_use"] = None
    withheld = public_report(guard_report(complete))
    assert withheld["ready"] is False
    assert "Verify the highest-and-best-use comparison" in withheld["remaining_checks"]
    assert "redevelopment" not in withheld
    complete["redevelopment"].update(comparison_status="verified", highest_and_best_use="rebuild")

    # The no-project branch is publishable without inventing a redevelopment.
    from copy import deepcopy
    no_project = deepcopy(complete)
    no_project["redevelopment"]["highest_and_best_use"] = "no_project"
    del no_project["redevelopment"]["best"]
    no_project["redevelopment"]["reviewed_options"]["rebuild"] = {
        "status": "not_feasible", "evidence": {"legal": reviewed("prohibited")}}
    released = public_report(no_project)
    assert released["ready"] and released["developer_comparison"]["selected_use"] == "no_project"
    assert all("pro_forma" not in row for row in released["developer_comparison"]["paths"])
    no_project["zoning_potential"]["rule_basis_verified"] = False
    assert not public_report(no_project)["ready"]

    # An otherwise-ready report must not infer existing legal units from the
    # assessor or a permit unrelated to occupancy.
    evidence = complete.pop("lawful_existing_use")
    complete["existing_building"] = {"units": 2}
    assert "Verify existing buildings and lawful dwelling units" in public_report(guard_report(complete))["remaining_checks"]
    for changes in ({"record_type": "sewer_repair"}, {"parcel_number": "neighbor"}, {"dwelling_unit_count": True}):
        complete["lawful_existing_use"] = {**evidence, **changes}
        assert public_report(guard_report(complete))["ready"] is False
    complete["lawful_existing_use"] = evidence
    complete["zoning"]["current_rules_verified"] = False
    withheld = public_report(guard_report(complete))
    assert withheld["ready"] is False
    assert "address" not in withheld


def test_surplus_must_reconcile_to_sellout_and_cost_ranges():
    quality = inspect_report({"redevelopment": {"best": {
        "gross_area_sqft": 12000, "sellout_low": 1_000_000, "sellout_high": 1_200_000,
        "cost_low": 900_000, "cost_high": 1_100_000,
        "surplus_low": 250_000, "surplus_high": 300_000,
        "unit_mix": [{"market_units": 1, "price_per_sqft_low": 700,
                      "price_per_sqft_high": 900, "comparable_projects": 3}],
    }}})
    economics = next(check for check in quality["checks"] if check["key"] == "economics")
    assert economics["state"] == "error"


def test_guard_withholds_inconsistent_market_range_and_financial_values():
    report = {
        "current_valuation": {"market_range": {"low": 2_000_000, "high": 1_000_000, "comp_count": 1}},
        "redevelopment": {"best": {
            "gross_area_sqft": 12000, "sellout_low": 1_000_000, "sellout_high": 1_200_000,
            "cost_low": 900_000, "cost_high": 1_100_000,
            "surplus_low": 250_000, "surplus_high": 300_000, "cost_lines": [{"name": "Costs"}],
            "unit_mix": [{"market_units": 1, "price_per_sqft_low": 700,
                          "price_per_sqft_high": 900, "comparable_projects": 3}],
        }},
    }
    guarded = guard_report(report)
    assert guarded["current_valuation"]["market_range"] is None
    assert guarded["current_valuation"]["market_range_withheld_reason"]
    for field in ("sellout_low", "sellout_high", "cost_low", "cost_high", "surplus_low", "surplus_high"):
        assert guarded["redevelopment"]["best"][field] is None
    assert guarded["redevelopment"]["best"]["gross_area_sqft"] == 12000
    assert guarded["research_quality"]["status"] == "error"


def test_malformed_nonfinite_and_string_financial_values_are_withheld_safely():
    quality = inspect_report({"redevelopment": {"best": {
        "gross_area_sqft": 12000, "sellout_low": 1_000_000, "sellout_high": 1_200_000,
        "cost_low": 900_000, "cost_high": float("nan"), "surplus_low": "unknown",
        "unit_mix": [{"market_units": 1, "price_per_sqft_low": 700,
                      "price_per_sqft_high": 900, "comparable_projects": 3}],
    }}})
    economics = next(check for check in quality["checks"] if check["key"] == "economics")
    assert economics["state"] == "error"


def test_mapped_district_is_only_a_current_snapshot_and_requires_an_exact_parcel():
    from research_pipeline import public_report

    report = {"address": "95 Magazine Street", "parcel": {
        "parcel_number": "95", "assessor_site_address": "95 MAGAZINE ST",
    }, "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "zoning": {"district": "C-1", "source_url": "https://www.cambridgema.gov/zoning",
                   "match_method": "At least 98% selected-parcel polygon coverage"}}
    preview = public_report(report)
    assert preview["mapped_zoning"]["district"] == "C-1"
    assert "Verify current zoning and amendments" in preview["remaining_checks"]
    assert "zoning" not in preview
    report["zoning"]["historical_reference"] = True
    assert "mapped_zoning" not in public_report(report)
    report["zoning"]["historical_reference"] = False
    report["verification"] = {}
    assert "mapped_zoning" not in public_report(report)


def test_verified_market_preview_only_identifies_comps_used_in_the_range():
    from research_pipeline import public_report

    sale = {"address": "9 Jay St", "deed_verification": {"status": "verified", "consideration": 1430000,
            "recorded_date": "2025-09-19", "book": 84631, "page": 516}}
    pending = {"address": "47 Another St", "deed_verification": {"status": "pending", "consideration": 999}}
    extra = {"address": "2 Other St", "deed_verification": {"status": "verified", "consideration": 999}}
    report = {"address": "9 Gorham St", "parcel": {"parcel_number": "17-A-6", "assessor_site_address": "9 GORHAM ST"},
              "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
              "current_valuation": {"market_range": {"low": 1000000, "high": 2000000, "comp_count": 3,
                  "comp_addresses": ["9 Jay St", "47 Another St", "5 Example St"]}},
              "sales_research": {"candidates": [sale, pending, extra]}}
    preview = public_report(report)
    assert preview["as_is_market_range"]["sale_references"][0]["book"] == 84631
    assert len(preview["as_is_market_range"]["sale_references"]) == 1


def test_watertown_city_parcel_publishes_zoning_without_claiming_assessor_or_ownership():
    from municipal_zoning import WATERTOWN, WATERTOWN_PARCELS, WATERTOWN_PARCEL_VERIFICATION
    from research_pipeline import public_report

    report = {"address": "1 Main Street, Watertown, MA",
              "parcel": {"parcel_number": "1002 2 0", "assessor_site_address": "1 Main Street, Watertown, MA",
                         "recorded_owners": ["Not assessor verified"]},
              "verification": {"parcel": WATERTOWN_PARCEL_VERIFICATION},
              "municipality_match": {"municipality": "Watertown"},
              "zoning": {"district": "WSQ3", "source_url": WATERTOWN + "/17",
                         "match_method": "At least 98% selected-parcel polygon coverage"}}
    preview = public_report(report)
    assert preview["parcel_record"]["source_url"] == WATERTOWN_PARCELS
    assert preview["parcel_record"]["parcel_number"] == "1002 2 0"
    assert "recorded_owners" not in preview["parcel_record"]
    assert preview["mapped_zoning"]["district"] == "WSQ3"
    assert not preview["ready"]


def test_partial_map_checks_only_publish_allowlisted_successful_somerville_queries():
    from municipal_zoning import SOMERVILLE
    from research_pipeline import public_report

    historic = SOMERVILLE + "/LocalHistoricDistricts/MapServer/0"
    transit = SOMERVILLE + "/TransitAreas/MapServer/0"
    report = {"address": "9 Gorham St, Somerville, MA",
              "parcel": {"parcel_number": "17-A-6", "assessor_site_address": "9 GORHAM ST"},
              "verification": {"parcel": "Somerville municipal parcel GIS; not a legal survey"},
              "municipality_match": {"municipality": "Somerville"},
              "constraints": [{"name": "Ignore raw labels", "status": "no mapped intersection", "source_url": historic},
                              {"status": "unavailable", "source_url": transit},
                              {"status": "mapped intersection", "source_url": "https://example.com/unsafe"}]}
    out = public_report(report)
    assert out["mapped_site_checks"] == [
        {"name": "Local historic districts", "status": "no mapped intersection", "source_url": historic}]
    assert "Check applicable site constraints" in out["remaining_checks"]
    assert out["ready"] is False
    report["verification"]["parcel"] = "unverified"
    assert "mapped_site_checks" not in public_report(report)


def test_somerville_cost_reference_is_context_not_parcel_economics():
    from research_pipeline import public_report

    report = {
        "municipality_match": {"municipality": "Somerville"},
        "verification": {"parcel": "Somerville municipal parcel GIS; not a legal survey"},
        "parcel": {"parcel_number": "17-A-6", "assessor_site_address": "9 GORHAM ST"},
        "market_cost_reference": {"hard_cost_per_sqft": [{"usd": 1}]},
        "renovation_permit_reference": {"projects": [{"usd": 1}]},
    }
    result = public_report(report)
    reference = result["market_cost_reference"]
    assert reference["published"] == "June 2025"
    assert reference["applies_to"] == "new construction prototypes only"
    assert [row["usd"] for row in reference["hard_cost_per_sqft"]] == [250, 293, 411, 558]
    assert reference["soft_cost_pct_of_hard"] == 20
    renovation = result["renovation_permit_reference"]
    assert renovation["basis"] == "historical_approximate_permit_value"
    assert [(row["address"], row["year"], row["usd"]) for row in renovation["projects"]] == [
        ("20 Gorham St", 2023, 763712), ("557 Somerville Ave", 2023, 514300),
        ("63 Putnam St", 2023, 573000), ("207 Morrison Ave", 2021, 610700),
        ("19 Gorham St", 2021, 521700),
    ]
    excavation, neighbor = renovation["projects"][-2:]
    assert excavation["distance_miles"] == 0.3355 and "does not isolate excavation" in excavation["scope_limit"]
    assert neighbor["distance_miles"] == 0.0236 and neighbor["issued_on"] == "2021-07-29"
    assert neighbor["permit_source_url"].endswith("application_number=B21-000569")
    assert not result["ready"] and "redevelopment" not in result
    report["parcel"] = {"parcel_number": "17-A-9", "assessor_site_address": "19 GORHAM ST"}
    assert all("distance_miles" not in p for p in public_report(report)["renovation_permit_reference"]["projects"])
    report["verification"] = {}
    assert {"market_cost_reference", "renovation_permit_reference"}.isdisjoint(public_report(report))
    report["verification"] = {"parcel": "MassGIS address-verified parcel record; not a legal survey"}
    report["municipality_match"] = {"municipality": "Cambridge"}
    assert {"market_cost_reference", "renovation_permit_reference"}.isdisjoint(public_report(report))


def test_somerville_development_checkpoints_cannot_release_an_option():
    from research_pipeline import public_report
    from somerville import demolition_screen

    raw = {
        "municipality_match": {"municipality": "Somerville"},
        "verification": {"parcel": "Somerville municipal parcel GIS; not a legal survey"},
        "parcel": {"parcel_number": "17-A-6", "assessor_site_address": "9 GORHAM ST"},
        "zoning": {"district": "NR", "source_url": "https://example.gov",
                   "match_method": "At least 98% selected-parcel polygon coverage"},
        "demolition_review_screen": demolition_screen({"year_built": 1910, "demolition_map_flag": "No"}),
    }
    result = public_report(raw)
    assert result["demolition_review_screen"]["mapped_exemption"] == "not_mapped_exempt"
    assert result["protected_adu_rules_url"].startswith("https://www.mass.gov/")
    assert "condo_conversion_rules_url" in result
    assert result["somerville_conversion_reference"]["preliminary_application_fee_per_unit_usd"] == 800
    fees = result["somerville_planning_fee_reference"]
    assert fees["effective_from"] == "2026-09-23"
    assert fees["demolition_review_usd"] == 150 and fees["public_notice_usd"] == 250
    assert (fees["building_site_plan_per_new_gross_sqft_usd"],
            fees["building_site_plan_master_plan_per_new_gross_sqft_usd"]) == (.16, .12)
    assert "total_usd" not in fees and "permit_required" not in fees
    util = result["somerville_utility_reference"]
    assert util["soil_trigger_strictly_above_cubic_ft"] == 200
    assert util["city_engineering_fee_usd_per_added_gpd"] == 32
    assert util["water_inventory_record"]["public_line_material"] == "copper"
    assert util["water_inventory_record"]["private_line_material"] == "copper"
    assert "sewer_charge" not in util and "permit_required" not in util
    alternate = {**raw, "parcel": {**raw["parcel"], "assessor_site_address": "9R GORHAM ST"}}
    assert "water_inventory_record" not in public_report(alternate)["somerville_utility_reference"]
    raw["municipality_match"] = {"municipality": "Cambridge"}
    assert {"somerville_conversion_reference", "somerville_planning_fee_reference", "somerville_utility_reference"}.isdisjoint(public_report(raw))
    raw["municipality_match"] = {"municipality": "Somerville"}
    assert not result["ready"] and "redevelopment" not in result
    raw["verification"] = {}
    assert {"demolition_review_screen", "somerville_planning_fee_reference", "somerville_utility_reference"}.isdisjoint(public_report(raw))
    raw["verification"] = {"parcel": "Exact Boston municipal street and house-number match"}
    raw["municipality_match"] = {"municipality": "Boston"}
    assert "protected_adu_rules_url" not in public_report(raw)


def test_somerville_multi_building_card_does_not_confirm_use_or_release_old_estimate():
    from research_pipeline import public_report
    from somerville_assessor import CARD

    raw = {
        "municipality_match": {"municipality": "Somerville"},
        "verification": {"parcel": "Somerville municipal parcel GIS; not a legal survey"},
        "parcel": {"parcel_number": "17-A-6", "assessor_site_address": "9 GORHAM ST"},
        "whole_parcel_sales_review_needed": True,
        "assessor_building_card": {"parcel_number": "17-A-6", "source_url": CARD + "?pid=3921",
                                   "current_residential_assessment": {"fiscal_year": 2026, "assessed_value_usd": 1763700},
                                   "buildings": [{"number": 1, "living_sqft": 2722}, {"number": 2, "living_sqft": 1141}]},
        "current_valuation": {"market_range": {"low": 100, "high": 200, "comp_count": 3}},
    }
    public = public_report(raw)
    assert len(public["assessor_building_card"]["buildings"]) == 2
    assert public["whole_parcel_sales_review_needed"] and "as_is_market_range" not in public
    assert public["somerville_residential_tax_reference"]["monthly_equivalent_usd"] == 1613.79
    assert public["somerville_residential_tax_reference"]["historical"]
    assert public["ready"] is False
    assert "Verify existing buildings and lawful dwelling units" in public["remaining_checks"]
    raw["verification"]["parcel"] = "MassGIS address-verified parcel record; not a legal survey"
    assert public_report(raw)["somerville_residential_tax_reference"] == public["somerville_residential_tax_reference"]
    raw["verification"]["parcel"] = "Unverified"
    assert "somerville_residential_tax_reference" not in public_report(raw)
    raw["verification"]["parcel"] = "Somerville municipal parcel GIS; not a legal survey"
    raw["assessor_building_card"]["parcel_number"] = "17-A-60"
    assert {"assessor_building_card", "somerville_residential_tax_reference"}.isdisjoint(public_report(raw))


def test_somerville_nr_affordable_overlay_flag_is_distinct_from_no_polygon_hits():
    from research_pipeline import public_report
    from municipal_zoning import SOMERVILLE_PARCEL_SCREENS

    raw = {
        "municipality_match": {"municipality": "Somerville"},
        "verification": {"parcel": "Somerville municipal parcel GIS; not a legal survey"},
        "parcel": {"parcel_number": "17-A-6", "assessor_site_address": "9 GORHAM ST"},
        "zoning": {"district": "NR", "source_url": "https://example.test/",
                   "match_method": "At least 98% selected-parcel polygon coverage"},
        "affordable_overlay_map_flag": "Yes",
        "constraints": [{"source_url": SOMERVILLE_PARCEL_SCREENS[0][1],
                         "status": "no mapped intersection"}],
    }
    result = public_report(raw)
    assert result["mapped_site_checks"][0]["name"] == "Zoning overlay polygon layer"
    assert result["affordable_overlay_screen"]["status"] == "parcel_layer_flag"
    assert "ID=7927982" in result["affordable_overlay_screen"]["amendment_url"]
    assert not result["ready"] and "redevelopment" not in result
    raw["affordable_overlay_map_flag"] = "No"
    assert "affordable_overlay_screen" not in public_report(raw)


def test_reviewed_assessor_map_labels_require_exact_parcel_address_and_municipality():
    from research_pipeline import public_report

    raw = {
        "municipality_match": {"municipality": "Somerville"},
        "verification": {"parcel": "Somerville municipal parcel GIS; not a legal survey"},
        "parcel": {"parcel_number": "17-A-6", "assessor_site_address": "9 Gorham Street, Somerville, MA"},
    }
    result = public_report(raw)
    facts = result["assessor_map_dimensions"]
    assert facts["source_basis"] == "reviewed_assessor_map_labels_not_survey"
    assert facts["frontage_label_ft"] == 43.5
    assert facts["side_labels_ft"] == [91.61, 99.0] and facts["map_area_label_sqft"] == 4994
    assert facts["source_url"].endswith("parcel-tax-map-017.pdf")
    assert "redevelopment" not in result and not result["ready"]
    raw["parcel"]["assessor_site_address"] = "19 Gorham Street, Somerville, MA"
    assert "assessor_map_dimensions" not in public_report(raw)
    raw["parcel"]["assessor_site_address"] = "9 Gorham Street, Cambridge, MA"
    raw["municipality_match"]["municipality"] = "Cambridge"
    assert "assessor_map_dimensions" not in public_report(raw)


def test_cambridge_scoped_cost_benchmark_does_not_imply_subject_budget():
    from research_pipeline import public_report
    from cambridge_parcels import VERIFICATION

    report = {"verification":{"parcel":VERIFICATION}, "municipality_match":{"municipality":"Cambridge"},
              "parcel":{"parcel_number":"36-13", "assessor_site_address":"21–23 Hunting St"},
              "renovation_permit_reference": {"projects":[{"usd":1}]}}
    result = public_report(report)
    reference = result["renovation_permit_reference"]
    assert reference["basis"] == "historical_permit_declared_scope_values"
    assert [r["usd"] for r in reference["projects"]] == [865000, 360000]
    assert len({r["address"] for r in reference["projects"]}) == 1
    assert "estimated_total" not in reference and "developer_comparison" not in result
    assert result["ready"] is False
    for wrong in ("15 Hunting St", "21–23 Hunting Ave", "21–23 Brighton St"):
        assert "renovation_permit_reference" not in public_report(
            {**report, "parcel":{**report["parcel"], "assessor_site_address":wrong}})
    assert "renovation_permit_reference" not in public_report({**report, "verification":{}})


def test_cambridge_city_cost_references_are_separate_from_underwriting():
    import cambridge_parcels
    from research_pipeline import public_report
    raw = {"municipality_match": {"municipality": "Cambridge"},
           "verification": {"parcel": cambridge_parcels.VERIFICATION},
           "parcel": {"parcel_number": "36-13", "assessor_site_address": "21-23 HUNTING ST"},
           "market_cost_reference": {"published": "caller-supplied draft"}}
    result = public_report(raw)
    reference = result["market_cost_reference"]
    assert reference["published"] == "September 2026"
    assert [r["usd"] for r in reference["hard_cost_per_sqft"]] == [320,372,372,520]
    assert [r["usd"] for r in reference["parking_cost_per_space"]] == [15000,55000,85000]
    assert reference["soft_cost_pct_of_hard"] == 15
    assert reference["building_fee_reference"]["small_residential_max_units"] == 3
    local = reference["nearby_permit_reference"]
    assert (local["parcel_number"], local["dwellings"], local["stories"], local["gross_sqft"]) == ("79-15", 9, 3, 9995)
    assert (local["construction_declared_usd"], local["demolition_declared_usd"]) == (2150000, 45000)
    assert local["basis"] == "nearby_permit_declared_cost_not_subject_estimate"
    for wrong in ("84-56", "36-130"):
        modified = {**raw, "parcel": {**raw["parcel"], "parcel_number": wrong}}
        assert "nearby_permit_reference" not in public_report(modified)["market_cost_reference"]
    modified = {**raw, "parcel": {**raw["parcel"], "assessor_site_address": "21 Hunting Place"}}
    assert "nearby_permit_reference" not in public_report(modified)["market_cost_reference"]
    assert "renovation_permit_reference" in result
    assert not result["ready"] and "redevelopment" not in result


def test_somerville_conversion_reference_expires_dated_relocation_amounts():
    from datetime import date
    from construction_references import somerville_conversion_reference

    fee = somerville_conversion_reference(date(2026, 12, 3))["relocation_schedule"]
    assert fee["applications_from"] == "2025-10-01"
    assert (fee["ordinary_per_unit_usd"], fee["enhanced_per_unit_usd"]) == (14378, 18486)
    assert "relocation_schedule" in somerville_conversion_reference(date(2027, 1, 31))
    for missing_rate in [date(2026, 1, 31), date(2027, 2, 1)]:
        assert "relocation_schedule" not in somerville_conversion_reference(missing_rate)
    assert "parcel_cost" not in fee and "unit_count" not in fee and "sellout_date" not in fee


def test_wrentham_town_geometry_does_not_publish_assessor_or_entitlement():
    from municipal_zoning import SNAPSHOT_CONNECTORS, WRENTHAM_PARCELS, WRENTHAM_PARCEL_VERIFICATION
    from research_pipeline import public_report

    address = "78 Elysium St, Wrentham, MA"
    preview = public_report({
        "address": address,
        "parcel": {"parcel_number": "J-09_1_1_0", "assessor_site_address": address,
                   "recorded_owners": ["Historical owner"]},
        "verification": {"parcel": WRENTHAM_PARCEL_VERIFICATION},
        "municipality_match": {"municipality": "Wrentham"},
        "zoning": {"district": "R-87", "source_url": SNAPSHOT_CONNECTORS["WRENTHAM"]["base"],
                   "match_method": "At least 98% selected-parcel polygon coverage"},
    })
    assert preview["parcel_record"]["source"] == "Wrentham municipal GIS"
    assert preview["parcel_record"]["source_url"] == WRENTHAM_PARCELS
    assert "recorded_owners" not in preview["parcel_record"]
    assert preview["mapped_zoning"]["district"] == "R-87"
    assert not preview["ready"]


def test_cottage_scope_is_bound_to_9_gorham_and_does_not_supply_price_or_yield():
    from research_pipeline import public_report
    report = {
        "municipality_match": {"municipality": "Somerville"},
        "verification": {"parcel": "Somerville municipal parcel GIS; not a legal survey"},
        "parcel": {"parcel_number": "17-A-6", "assessor_site_address": "9 Gorham Street, Somerville, MA"},
    }
    result = public_report(report)
    cottage = result["nearby_cottage_scope_reference"]
    assert cottage["distance_miles"] == 0.166 and cottage["parent_parcel"] == "17-J-9"
    assert cottage["cottage_permit"]["declared_usd"] == 350000
    assert cottage["foundation_permit"]["declared_usd"] == 20000
    assert cottage["cottage_occupancy_index"]["source_url"].endswith("CO26-000111")
    assert cottage["main_occupancy_index"]["source_url"].endswith("CO26-000110")
    assert cottage["condo_board_vote"]["voted_on"] == "2026-06-29"
    assert cottage["market_context"]["status"] == "excluded_from_existing_rear_building_valuation"
    assert "price" not in cottage["market_context"] and "sale_price" not in cottage["market_context"]
    assert not result["ready"] and "redevelopment" not in result and "as_is_market_range" not in result
    assert "nearby_cottage_scope_reference" not in public_report(dict(report, verification={}))
    for wrong in ({"parcel_number": "17-A-9"}, {"assessor_site_address": "19 GORHAM ST"}):
        changed = dict(report, parcel=dict(report["parcel"], **wrong))
        assert "nearby_cottage_scope_reference" not in public_report(changed)


def test_somerville_reviewed_parcel_evidence_does_not_validate_existing_use():
    from research_pipeline import public_report

    raw = {
        "municipality_match": {"municipality": "Somerville"},
        "verification": {"parcel": "Somerville municipal parcel GIS; not a legal survey"},
        "parcel": {"parcel_number": "17-A-6", "assessor_site_address": "9 Gorham Street, Somerville, MA"},
    }
    gorham = public_report(raw)
    evidence = gorham["somerville_parcel_evidence"]
    assert evidence["kind"] == "historical_marketing_layout"
    assert evidence["as_of_year"] == 2022
    assert (evidence["main_advertised_units"], evidence["rear_advertised_units"]) == (2, 1)
    berkeley = public_report(dict(raw, parcel={"parcel_number": "51-E-20", "assessor_site_address": "24 Berkeley St"}))
    evidence = berkeley["somerville_parcel_evidence"]
    assert evidence["case_id"] == "ZP26-000037" and evidence["disposition"] == "appeal_denied_permits_upheld"
    assert evidence["applications"] == ["B25-001643", "B25-001644"]
    for public in (gorham, berkeley):
        assert "Verify existing buildings and lawful dwelling units" in public["remaining_checks"]
        assert public["ready"] is False
        assert "as_is_market_range" not in public and "redevelopment" not in public
    for civic in ("19 Gorham Street", "9 Gorham Avenue", "9R Gorham Street", "24 Berkeley St"):
        assert "somerville_parcel_evidence" not in public_report(
            dict(raw, parcel=dict(raw["parcel"], assessor_site_address=civic)))
    assert "somerville_parcel_evidence" not in public_report(dict(raw, verification={}))
