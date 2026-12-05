"""Source-backed municipal references, not parcel-level cost evidence."""

from copy import deepcopy
from datetime import date
from urllib.parse import urlencode

_SOMERVILLE = {
    "source_url": "https://s3.amazonaws.com/somervillema-live/s3fs-public/financial-feasibility-analysis-2025.pdf#page=16",
    "source_name": "Somerville financial feasibility analysis, Figures 3–4",
    "published": "June 2025",
    "interview_period": "January–May 2025",
    "applies_to": "new construction prototypes only",
    "hard_cost_per_sqft": [
        {"type": "Wood frame (ownership prototype)", "usd": 250},
        {"type": "Wood frame", "usd": 293},
        {"type": "Wood frame over podium", "usd": 411},
        {"type": "Steel frame", "usd": 558},
    ],
    "soft_cost_pct_of_hard": 20,
}


def somerville_new_construction_reference():
    return deepcopy(_SOMERVILLE)


_CITY_PERMIT_API = "https://data.somervillema.gov/resource/nneb-s3f7.json"

_SOMERVILLE_RENOVATION = {
    "source_url": "https://s3.amazonaws.com/somervillema-live/s3fs-public/official-bond-statement.pdf",
    "source_name": "City of Somerville bond statement: Major Building Permits",
    "basis": "historical_approximate_permit_value",
    "projects": [
        {"address": "20 Gorham St", "year": 2023, "usd": 763712,
         "scope": "Second- and third-floor renovation with dormer addition",
         "permit_id": "B23-000787", "issued_on": "2023-08-23"},
        {"address": "557 Somerville Ave", "year": 2023, "usd": 514300,
         "scope": "Gut renovation of a three-family home"},
        {"address": "63 Putnam St", "year": 2023, "usd": 573000,
         "scope": "Rehabilitation of a two-family home into two duplex condos"},
        {"address": "207 Morrison Ave", "year": 2021, "usd": 610700,
         "scope": "Gut renovation of two units including basement excavation",
         "permit_id": "B21-001796", "issued_on": "2021-11-03",
         "scope_limit": "The declaration covers the entire renovation and does not isolate excavation cost."},
        {"address": "19 Gorham St", "year": 2021, "usd": 521700,
         "scope": "Whole-house two-family remodel and new two-story rear addition",
         "permit_id": "B21-000569", "issued_on": "2021-07-29",
         "scope_limit": "An addition plus a remodel is not a same-footprint renovation budget."},
    ],
}


def somerville_renovation_permit_reference(parcel_number=None):
    reference = deepcopy(_SOMERVILLE_RENOVATION)
    for row in reference["projects"]:
        if permit_id := row.get("permit_id"):
            row["permit_source_url"] = _CITY_PERMIT_API + "?" + urlencode({"application_number": permit_id})
    if parcel_number == "17-A-6":
        # Verified centroids of exact City parcels. No municipality-wide distance claims.
        distances = {"B21-000569": 0.0236, "B21-001796": 0.3355}
        for row in reference["projects"]:
            if row.get("permit_id") in distances:
                row["distance_miles"] = distances[row["permit_id"]]
    return reference


_CAMBRIDGE_HUNTING_REFERENCE = {
    "source_url": "https://data.cambridgema.gov/d/qu2z-8suj",
    "source_name": "Cambridge building alteration and addition records",
    "basis": "historical_permit_declared_scope_values",
    "projects": [
        {"address": "15 Hunting St", "year": 2025, "usd": 865000,
         "scope": "Interior gut renovation of six existing units, including building systems and fire protection",
         "scope_limit": "Exterior and window work are excluded. This is not final cost.",
         "permit_id": "1154179", "issued_on": "2025-05-14"},
        {"address": "15 Hunting St", "year": 2025, "usd": 360000,
         "scope": "Exterior work, decks and first-floor-unit expansion into the existing basement",
         "scope_limit": "The permit points to 1154179 for all interior work. It does not isolate the cost of basement work.",
         "permit_id": "1169070", "issued_on": "2025-07-03"},
    ],
    "notice": ("Two declared scopes at the same nearby project, not two independent cost examples. "
               "Neither is an all-in project cost or a price for building at this address."),
}


def cambridge_renovation_permit_reference(parcel_number, civic_address):
    from cambridge_parcels import split_address

    n, name = split_address(str(civic_address or "").split(",", 1)[0])
    if parcel_number != "36-13" or n not in {"21-23", "21", "23"} or name != ["HUNTING", "STREET"]:
        return None
    reference = deepcopy(_CAMBRIDGE_HUNTING_REFERENCE)
    for row in reference["projects"]:
        row["permit_source_url"] = ("https://data.cambridgema.gov/resource/qu2z-8suj.json?"
                                    + urlencode({"$where": f"id='{row['permit_id']}'"}))
    return reference


_CAMBRIDGE_NEW = {
    "source_url": ("https://www.cambridgema.gov/-/media/files/cdd/housing/inclusionary/"
                   "cambridgeinclusionaryhousingstudy2026.pdf#page=40"),
    "source_name": "Cambridge inclusionary housing study, Table 27",
    "published": "September 2026",
    "interview_period": "in 2026",
    "applies_to": "citywide new-construction prototypes only",
    "hard_cost_per_sqft": [
        {"type": "Wood frame (1–4 story prototype)", "usd": 320},
        {"type": "Wood frame over podium (5–7 story prototype)", "usd": 372},
        {"type": "Mass timber", "usd": 372},
        {"type": "Steel frame", "usd": 520},
    ],
    "soft_cost_pct_of_hard": 15,
    "parking_cost_per_space": [
        {"type": "Surface", "usd": 15000},
        {"type": "Aboveground structured", "usd": 55000},
        {"type": "Belowground structured", "usd": 85000},
    ],
    "building_fee_reference": {
        "source_url": "https://www.cambridgema.gov/inspection/buildingelectricplumbingpermits/buildingfees",
        "standard_per_started_thousand_usd": 20,
        "small_residential_per_started_thousand_usd": 15,
        "small_residential_max_units": 3,
        "minimum_usd": 50,
        "residential_occupancy_first_unit_usd": 100,
        "residential_occupancy_each_additional_unit_usd": 50,
    },
}


def _city_index_row(dataset, ident):
    return f"https://data.cambridgema.gov/resource/{dataset}.json?" + urlencode({"$where": f"id='{ident}'"})


def _webster_mixed_scope_reference():
    """One historical project; permit and occupancy-index roles are not interchangeable."""
    scopes = []
    for number, permit_id, file_number, scope_kind, scope, declared, dataset, occ_id, occ_date, occ_permit, occ_permit_date in (
        (33, "170886", 33, "renovation", "Full renovation of an existing house, including systems and attic expansion",
         500000, "qu2z-8suj", "1186480", "2025-11-20", "BLDC-170886-2022", "2022-06-24"),
        (35, "170895", 35, "renovation", "Full renovation of an existing house, with no floor-area change reported",
         300000, "qu2z-8suj", "1190133", "2025-12-08", "171360", "2022-04-19"),
        (37, "171360", 35, "new_detached_dwelling",
         "New detached house with a basement and garage; not a flat in a multifamily building",
         650000, "9qm7-wbdc", "1204129", "2026-04-30", "BLDC-170895-2022", "2022-06-24"),
    ):
        scopes.append({
            "address": f"{number} Webster Ave", "scope_kind": scope_kind, "scope": scope,
            "permit": {"id": permit_id, "filed_address": f"{file_number} Webster Ave",
                       "issued_on": "2022-06-24", "declared_usd": declared,
                       "source_url": _city_index_row(dataset, permit_id)},
            "occupancy_index": {"id": occ_id, "indexed_address": f"{number} Webster Ave",
                                "issued_on": occ_date, "recorded_permit_reference": occ_permit,
                                "recorded_permit_issue_date": occ_permit_date,
                                "link_status": "matches_scope_index" if number == 33 else "conflicting_scope_reference",
                                "source_url": _city_index_row("qwvv-deed", occ_id)},
        })
    return {
        "basis": "related_historical_permit_scopes_not_subject_estimate",
        "parent_parcel": "40-14", "address": "33–37 Webster Ave",
        "distance_miles_approx": 0.4, "scopes": scopes,
        "plan_source_url": ("https://www.cambridgema.gov/-/media/files/inspectionalservicesdepartment/"
                            "bzadocuments/33websteravebza155114documents1.pdf#page=6"),
        "cost_notice": ("These are separate June 2022 permit declarations on one project. Do not add them or "
                        "use them as a current budget, bid, completed cost, or comparable sale."),
        "index_notice": ("The City occupancy index at 35 and 37 cites different permit numbers than the scope "
                         "shown by the building permits. Keep the occupancy rows separate; check the original "
                         "certificates before relying on either entry as proof of which work was approved."),
    }


def cambridge_new_construction_reference(parcel_number=None, civic_address=None):
    """Keep a manually reconciled local permit separate from model inputs."""
    from cambridge_parcels import split_address

    result = deepcopy(_CAMBRIDGE_NEW)
    n, name = split_address(str(civic_address or "").split(",", 1)[0])
    if parcel_number == "36-13" and n in {"21-23", "21", "23"} and name == ["HUNTING", "STREET"]:
        result["mixed_scope_permit_reference"] = _webster_mixed_scope_reference()
        result["nearby_permit_reference"] = {
            "basis": "nearby_permit_declared_cost_not_subject_estimate",
            "address": "307 Columbia St",
            "parcel_number": "79-15",
            "distance_miles": 0.309,
            "new_build_permit_id": "1202812",
            "issued_on": "2026-06-17",
            "stories": 3,
            "dwellings": 9,
            "gross_sqft": 9995,
            "construction_declared_usd": 2150000,
            "demolition_declared_usd": 45000,
            "construction_url": "https://data.cambridgema.gov/resource/9qm7-wbdc.json?%24where=id%3D%271202812%27",
            "demolition_url": "https://data.cambridgema.gov/resource/kcfi-ackv.json?%24where=id%3D%271175967%27",
            "scope": "Wood-frame new construction on a raised slab, with no basement or vehicle parking.",
        }
    return result


_SOMERVILLE_CONVERSION = {
    "source_url": "https://www.somervillema.gov/condo-conversion-process",
    "amendment_url": ("https://s3.amazonaws.com/somervillema-live/s3fs-public/"
                      "amendments-to-Condo-ordinance-effective20251001.pdf"),
    "relocation_source_url": ("https://s3.amazonaws.com/somervillema-live/s3fs-public/"
                              "condominium-conversion-relocation-fees_0.pdf"),
    "basis": "city_process_and_dated_fee_reference_not_parcel_cost",
    "preliminary_application_fee_per_unit_usd": 800,
    "typical_currently_rented_notice_years": 1,
    "vacant_wait_years_if_no_exception": 2,
}


def somerville_conversion_reference(on_date=None):
    """Publish dated examples only, never choose a permit path or sum costs."""
    result = deepcopy(_SOMERVILLE_CONVERSION)
    today = on_date if on_date is not None else date.today()
    start, end = date(2026, 2, 1), date(2027, 1, 31)
    if start <= today <= end:
        result["relocation_schedule"] = {
            "applications_from": "2025-10-01",
            "vacates_from": start.isoformat(), "vacates_through": end.isoformat(),
            "ordinary_per_unit_usd": 14378, "enhanced_per_unit_usd": 18486,
        }
    return result


def somerville_planning_fee_reference():
    """Dated City schedule excerpt; no permit applicability or subject costs."""
    return {
        "basis": "published_fee_schedule_not_parcel_cost",
        "effective_from": "2026-09-23",
        "source_url": "https://s3.amazonaws.com/somervillema-live/s3fs-public/planning-fy27-fee-schedule-combined.pdf",
        "schedule_index_url": "https://www.somervillema.gov/planning-division-helpful-documents",
        "demolition_review_usd": 150,
        "public_notice_usd": 250,
        "special_permit_each_usd": 500,
        "hardship_variance_base_each_usd": 500,
        "hardship_variance_per_relief_sqft_usd": 1,
        "building_site_plan_base_usd": 500,
        "building_site_plan_per_new_gross_sqft_usd": 0.16,
        "building_site_plan_master_plan_per_new_gross_sqft_usd": 0.12,
    }

def somerville_utility_reference(parcel, address):
    """Separate site reviews and sewer fees from any subject scope or budget."""
    from parcel_engine import street_tokens

    result = {
        "basis": "city_references_not_site_clearance",
        "site_permit_rules_url": "https://www.somervillema.gov/sites/default/files/engineering-site-permit-rules-regs.pdf",
        "sewer_policy_url": "https://s3.amazonaws.com/somervillema-live/s3fs-public/sewer-drain-infiltration-inflow-policy.pdf",
        "sewer_fee_source_url": "https://s3.amazonaws.com/somervillema-live/s3fs-public/i-i-rate-analysis-2025.pdf#page=2",
        "engineering_source_url": "https://www.somervillema.gov/departments/department-infrastructure-and-asset-management-iam/engineering",
        "soil_trigger_strictly_above_cubic_ft": 200,
        "roof_trigger_strictly_above_sqft": 30,
        "aggregation_months": 24,
        "city_engineering_fee_usd_per_added_gpd": 32,
        "city_engineering_fee_effective_from": "2025-07-01",
    }
    if (parcel == "17-A-6"
            and street_tokens(str(address or "").split(",", 1)[0]) == ["9", "GORHAM", "STREET"]):
        result["water_inventory_record"] = {
            "inventory_date": "2025-07-10", "record_address": "9 Gorham St",
            "public_line_material": "copper", "private_line_material": "copper",
            "source_url": "https://s3.amazonaws.com/somervillema-live/s3fs-public/Service%20Line%20Inventory%20Website%2020250710.xlsx",
        }
    return result


def somerville_cottage_scope_reference(parcel_number, civic_address):
    """Reviewed, nearby scope evidence; never a cost, sale, or conveyance assumption."""
    from parcel_engine import street_tokens

    if (parcel_number != "17-A-6"
            or street_tokens(str(civic_address or "").split(",", 1)[0]) != ["9", "GORHAM", "STREET"]):
        return None
    def permit(number):
        return _CITY_PERMIT_API + "?" + urlencode({"application_number": number})
    return {
        "basis": "separate_neighbor_project_scopes_not_subject_estimate",
        "address": "37 Kingston St Unit R", "parent_parcel": "17-J-9", "distance_miles": 0.166,
        "cottage_permit": {"declared_usd": 350000, "issued_on": "2025-09-16", "source_url": permit("B25-001494")},
        "foundation_permit": {"declared_usd": 20000, "issued_on": "2025-05-01", "source_url": permit("B24-002311")},
        "cottage_occupancy_index": {"issued_on": "2026-09-08", "source_url": permit("CO26-000111")},
        "main_occupancy_index": {"source_url": permit("CO26-000110")},
        "condo_board_vote": {
            "voted_on": "2026-06-29",
            "source_url": "https://s3.amazonaws.com/somervillema-live/s3fs-public/2026-08/condo-review-20260629-minutes.pdf#page=3",
        },
        "market_context": {
            "status": "excluded_from_existing_rear_building_valuation",
            "source_url": "https://www.realtor.com/realestateandhomes-detail/37-Kingston-St-R_Somerville_MA_02144_M93504-24992",
            "note": "The public listing describes a materially larger newly built cottage than the subject’s existing rear building. Area bases are unverified and no independently confirmed exact unit deed is included.",
        },
    }
