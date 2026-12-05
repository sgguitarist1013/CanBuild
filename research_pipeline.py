"""Evidence checks for each on-demand property research report.

This module does not infer missing facts or upgrade source confidence. It records
which report sections have evidence, and flags internal inconsistencies so the
UI and tests can make unsupported conclusions visible.
"""
from math import isfinite
import re
from urllib.parse import urlparse

from developer_comparison import publish_comparison
import cambridge_condo_leads
from la3_evidence import subject_history
import cambridge_parcels
import hingham_zoning
import beverly_zoning
import natick_zoning
import needham_zoning
import malden_zoning
import framingham_zoning
import marlborough_zoning
import medford_zoning
import medway_zoning
import dartmouth_zoning
import weymouth_zoning
import dedham_zoning
import grafton_zoning
import fall_river_zoning
import woburn_zoning
import braintree_zoning
import canton_zoning
import norwood_zoning
import barnstable_zoning
import plymouth_zoning
import quincy_zoning
import mvpc_zoning
import salem_zoning
import danvers_zoning
import waltham_zoning
import burlington_zoning
import wakefield_zoning
import middleton_zoning
import nahant_zoning
import ipswich_zoning
import melrose_zoning
import saugus_zoning
import lynn_zoning
import lynnfield_zoning
import swampscott_zoning
import weston_zoning
import wellesley_zoning
from zoning_feasibility import first_pass as zoning_first_pass
from permit_research import coverage as permit_coverage
from construction_references import (
    cambridge_new_construction_reference,
    cambridge_renovation_permit_reference,
    somerville_conversion_reference,
    somerville_planning_fee_reference,
    somerville_utility_reference,
    somerville_new_construction_reference,
    somerville_renovation_permit_reference,
    somerville_cottage_scope_reference,
)
from municipal_zoning import (ARLINGTON, BELMONT, BELMONT_MATCH, CAMBRIDGE_OVERLAY_SOURCE, LOWELL, SOMERVILLE_BUILDINGS,
                              SOMERVILLE_PARCEL_SCREENS, SOMERVILLE_PARCEL_ZONING,
                              WATERTOWN_PARCELS, WATERTOWN_PARCEL_VERIFICATION,
                              WRENTHAM_PARCELS, WRENTHAM_PARCEL_VERIFICATION, lowell_adopted_map_change)
from somerville_assessor import CARD, comparison_profile, residential_tax_reference
from somerville_parcel_evidence import reviewed_parcel_evidence
from zoning_density import (arlington_b5_base_reference, cambridge_c1_base_reference,
                            somerville_ur_apartment_density_reference)
from somerville import (
    ADU_FAQ, AFFORDABLE_OVERLAY_ACTION, AFFORDABLE_OVERLAY_ORDINANCE, CONDO_PROCESS,
    DEMO_MAP, DEMO_RULE, GIS as SOMERVILLE_GIS, assessor_map_dimensions, nr_base_unit_rule,
)


def _check(key, state, message):
    return {"key": key, "state": state, "message": message}


def verified_existing_use(evidence, parcel_number):
    """Require a reviewed municipal record for this parcel, not assessor or permit labels."""
    evidence = evidence or {}
    if (not parcel_number or evidence.get("parcel_number") != parcel_number
            or evidence.get("verification") != "reviewed_municipal_record"
            or evidence.get("record_type") not in {"occupancy_certificate", "zoning_determination"}
            or not str(evidence.get("record_id") or "").strip()):
        return False
    counts = (evidence.get("building_count"), evidence.get("dwelling_unit_count"))
    if any(type(count) is not int or count < 0 for count in counts) or (counts[0] == 0 and counts[1] > 0):
        return False
    url = urlparse(evidence.get("source_url") or "")
    return url.scheme == "https" and bool(url.hostname) and not (url.username or url.password)


def inspect_report(report):
    """Return a compact, deterministic quality summary for one property report."""
    report = report or {}
    parcel = report.get("parcel") or {}
    zoning = report.get("zoning") or {}
    valuation = report.get("current_valuation") or {}
    market = valuation.get("market_range")
    redevelopment = report.get("redevelopment") or {}
    best = redevelopment.get("best") or {}
    checks = []

    if ((report.get("verification") or {}).get("parcel") ==
            "User-selected Boston assessor record; address alias not verified"):
        checks.append(_check("parcel_identity", "review", "The selected assessor record is not a verified address match."))
    elif parcel and report.get("address") and parcel.get("assessor_account_count", 1) == 1:
        checks.append(_check("parcel_identity", "supported", "A parcel record is attached to the selected address."))
    elif parcel:
        checks.append(_check("parcel_identity", "review", "Multiple assessor accounts may describe this site; confirm the development rights and parcel scope."))
    elif report.get("parcel_candidates"):
        checks.append(_check("parcel_identity", "review", "Choose the correct assessor record before relying on property-specific results."))
    else:
        checks.append(_check("parcel_identity", "unavailable", "No assessor parcel was matched."))

    occupancy = verified_existing_use(report.get("lawful_existing_use"), parcel.get("parcel_number"))
    checks.append(_check("existing_use", "supported" if occupancy else "review",
        "A reviewed municipal record confirms the existing building and dwelling counts." if occupancy
        else "Verify existing buildings and lawful dwelling units. Assessor records and ordinary permits do not establish legal occupancy."))

    if zoning.get("district"):
        historical = bool(zoning.get("historical_reference"))
        current = zoning.get("current_rules_verified") is True and not historical
        checks.append(_check("zoning", "supported" if current else "review",
            "Current district rules and applicable amendments were verified for this parcel." if current
            else "A mapped district exists, but current district rules and applicable amendments are not verified."))
    else:
        checks.append(_check("zoning", "unavailable", "A zoning district was not confirmed."))

    constraints = report.get("constraints") or []
    unavailable = [row for row in constraints if row.get("status") == "unavailable"]
    constraints_complete = report.get("constraints_screen_complete") is True
    checks.append(_check("site_constraints", "supported" if constraints_complete else "review",
        "Required site-constraint layers were checked for this parcel." if constraints_complete
        else f"{len(unavailable)} required layer(s) failed; screening is incomplete until all required layers are checked."))

    if market:
        count = market.get("comp_count")
        low, high = market.get("low"), market.get("high")
        valid_range = (type(count) is int and count >= 3 and _finite_number(low)
                       and _finite_number(high) and low > 0 and high >= low)
        checks.append(_check("as_is_comps", "supported" if valid_range else "error",
            "Market range has at least three distinct qualifying sales." if valid_range
            else "Market range failed minimum count or numeric consistency checks."))
    else:
        checks.append(_check("as_is_comps", "unavailable", "A current market range is unavailable."))

    comparison_complete = _verified_comparison(report)
    rule_basis = (report.get("zoning_potential") or {}).get("rule_basis_verified") is True
    if comparison_complete and rule_basis:
        checks.append(_check("buildout", "supported", "Each development path has a reviewed fit or exclusion."))
        checks.append(_check("economics", "supported", "The as-is baseline and any supported project costs reconcile."))
    elif best:
        envelope_ok = (type(best.get("gross_area_sqft")) in (int, float)
                       and best.get("gross_area_sqft", 0) > 0
                       and (report.get("zoning_potential") or {}).get("rule_basis_verified") is True)
        checks.append(_check("buildout", "supported" if envelope_ok else "error",
            "A parcel-specific scenario is calculated from verified current zoning rules." if envelope_ok
            else "A modeled floor area is not enough; verified parcel-specific zoning rules are required."))
        market_mix = [row for row in best.get("unit_mix", []) if row.get("market_units", 0) > 0]
        pricing_rows = [row for row in market_mix if row.get("price_per_sqft_low") is not None
                        or row.get("price_per_sqft_high") is not None]
        unsupported = [row for row in pricing_rows
                       if type(row.get("comparable_projects")) is not int
                       or row.get("comparable_projects") < 3
                       or row.get("price_per_sqft_low") is None
                       or row.get("price_per_sqft_high") is None]
        has_financials = any(best.get(field) is not None for field in
                             ("sellout_low", "sellout_high", "cost_low", "cost_high", "surplus_low", "surplus_high"))
        incomplete_pricing = len(pricing_rows) != len(market_mix)
        if has_financials and (unsupported or incomplete_pricing):
            checks.append(_check("economics", "error", "Financial figures include a unit type with fewer than three priced comparable projects."))
        elif has_financials and not _financials_consistent(best):
            checks.append(_check("economics", "error", "Financial ranges or surplus arithmetic are internally inconsistent."))
        elif has_financials:
            checks.append(_check("economics", "supported", "Sellout and cost ranges reconcile to verified sales and disclosed cost assumptions."))
        else:
            checks.append(_check("economics", "unavailable", "Financial estimates are withheld because required pricing evidence is incomplete."))
    else:
        checks.append(_check("buildout", "unavailable", "A parcel-specific redevelopment scenario is unavailable."))
        checks.append(_check("economics", "unavailable", "Financial estimates require a supported building scenario and pricing evidence."))

    checks.append(_check("developer_comparison", "supported" if comparison_complete else "review",
        "A verified developer comparison supports the selected use." if comparison_complete
        else "Compare the no-project baseline against legally and physically feasible development options using verified inputs."))

    states = {row["state"] for row in checks}
    overall = "error" if "error" in states else "ready" if states <= {"supported"} else "review_required" if "review" in states else "partial"
    return {"status": overall, "checks": checks,
            "summary": f"{sum(row['state'] in ('review', 'error') for row in checks)} checks need review; unsupported sections remain unavailable."}


def guard_report(report):
    """Withhold suspect numeric estimates, retaining the report and audit trail."""
    quality = inspect_report(report)
    errors = {row["key"] for row in quality["checks"] if row["state"] == "error"}
    if "as_is_comps" in errors:
        valuation = report.get("current_valuation") or {}
        valuation["market_range"] = None
        valuation["market_range_withheld_reason"] = "Comp count or value-range validation failed."
    if "economics" in errors:
        redevelopment = report.get("redevelopment") or {}
        for scenario in ([redevelopment.get("best")] + redevelopment.get("alternatives", [])):
            if not scenario:
                continue
            for field in ("sellout_low", "sellout_high", "cost_low", "cost_high",
                          "surplus_low", "surplus_high", "cost_lines", "pro_forma"):
                scenario[field] = [] if field == "cost_lines" else None
        redevelopment["acquisition_proxy"] = None
        redevelopment["financial_estimates_withheld_reason"] = "Comparable-pricing or arithmetic validation failed."
    report["research_quality"] = quality
    return report


def _verified_comparison(report):
    parcel_number = (report.get("parcel") or {}).get("parcel_number")
    market = (report.get("current_valuation") or {}).get("market_range")
    redevelopment = report.get("redevelopment") or {}
    return publish_comparison(parcel_number, market, redevelopment)

def report_is_publishable(report):
    """Return true only when every required research stage is verified and generated."""
    quality = inspect_report(report)
    if quality.get("status") != "ready":
        return False
    checks = {row.get("key"): row.get("state") for row in quality.get("checks", [])}
    required = {"parcel_identity", "existing_use", "zoning", "site_constraints", "as_is_comps", "buildout", "economics", "developer_comparison"}
    return required <= checks.keys() and all(checks[key] == "supported" for key in required)

_PUBLIC_STAGE_LABELS = {
    "parcel_identity": "Confirm the parcel",
    "existing_use": "Verify existing buildings and lawful dwelling units",
    "zoning": "Verify current zoning and amendments",
    "site_constraints": "Check applicable site constraints",
    "as_is_comps": "Verify comparable sales for the existing property",
    "buildout": "Calculate a supported buildout",
    "economics": "Verify sellout and cost inputs",
    "developer_comparison": "Verify the highest-and-best-use comparison",
}


def public_report(report):
    """Publish a complete report or a small, explicitly sourced identity preview.

    Preview data is an allowlist. No third-party content, provisional planning
    figures, or unmatched ownership claims are copied from the research report.
    """
    parcel = report.get("parcel") or {}
    match = (report.get("verification") or {}).get("parcel")
    verified = match in {
        "MassGIS address-verified parcel record; not a legal survey",
        "Somerville municipal parcel GIS; not a legal survey",
        WATERTOWN_PARCEL_VERIFICATION, WRENTHAM_PARCEL_VERIFICATION,
        cambridge_parcels.VERIFICATION,
        "Exact Boston municipal street and house-number match",
    }
    municipality = str((report.get("municipality_match") or {}).get("municipality")).strip().upper()
    transfer_history = (subject_history(municipality, parcel.get("parcel_number"), parcel.get("assessor_site_address"))
                        if verified else [])
    if report_is_publishable(report):
        comparison = _verified_comparison(report)
        result = {key: value for key, value in report.items() if key != "redevelopment"}
        return {**result, "developer_comparison": comparison,
                "research_quality": inspect_report(report), "ready": True,
                **({"state_transfer_history": transfer_history} if transfer_history else {})}
    quality = report.get("research_quality") or inspect_report(report)
    checks = {row["key"]: row["state"] for row in quality.get("checks", [])}
    result = {
        "ready": False,
        "status": "incomplete",
        "message": "The development report isn't ready. Unverified rules and estimates are not shown.",
        "remaining_checks": [label for key, label in _PUBLIC_STAGE_LABELS.items()
                             if checks.get(key) != "supported"],
    }
    selected = match == "User-selected Boston assessor record; address alias not verified"
    if parcel.get("parcel_number") and parcel.get("assessor_site_address") and (verified or selected):
        record = {key: parcel[key] for key in ("parcel_number", "assessor_site_address", "fiscal_year")
                  if parcel.get(key) is not None}
        record["match"] = "selected_record" if selected else "verified_address"
        record["source"] = (
            "Boston municipal assessor" if selected or match.startswith("Exact Boston")
            else "Somerville municipal GIS" if match.startswith("Somerville")
            else "Watertown municipal GIS" if match == WATERTOWN_PARCEL_VERIFICATION
            else "Wrentham municipal GIS" if match == WRENTHAM_PARCEL_VERIFICATION
            else "Cambridge municipal address and parcel GIS" if match == cambridge_parcels.VERIFICATION
            else "MassGIS assessor extract"
        )
        if selected or (verified and match not in {"Somerville municipal parcel GIS; not a legal survey", WATERTOWN_PARCEL_VERIFICATION, WRENTHAM_PARCEL_VERIFICATION}
                        and parcel.get("assessor_account_count", 1) == 1):
            record["recorded_owners"] = parcel.get("recorded_owners") or []
        if match == WATERTOWN_PARCEL_VERIFICATION:
            record["source_url"] = WATERTOWN_PARCELS
        if match == WRENTHAM_PARCEL_VERIFICATION:
            record["source_url"] = WRENTHAM_PARCELS
        if match == cambridge_parcels.VERIFICATION:
            record["source_url"] = cambridge_parcels.PARCEL_SOURCE
            record["address_source_url"] = cambridge_parcels.ADDR_SOURCE
            if parcel.get("area_source") == cambridge_parcels.AREA_SOURCE:
                record["area_source_url"] = cambridge_parcels.ASSESSOR_SOURCE
        result["parcel_record"] = record
        if verified and checks.get("existing_use") != "supported":
            permit_url = urlparse((report.get("permit_coverage") or {}).get("official_lookup_url") or "")
            if permit_url.scheme == "https" and permit_url.hostname and not (permit_url.username or permit_url.password):
                result["existing_use_lookup_url"] = permit_url.geturl()

        land_area = parcel.get("gis_area_sqft_approx")
        if _finite_number(land_area) and land_area > 0:
            record["approximate_lot_sqft"] = land_area
        zoning = report.get("zoning") or {}
        url = urlparse(zoning.get("source_url") or "")
        if transfer_history:
            result["state_transfer_history"] = transfer_history
        exact_belmont = (municipality == "BELMONT" and url.geturl() == BELMONT + "/10"
                         and zoning.get("map_feed") == "town_parcel_flag"
                         and zoning.get("match_method") == BELMONT_MATCH)
        lowell_exact = municipality == "LOWELL" and match == "MassGIS address-verified parcel record; not a legal survey"
        lowell_map = lowell_exact and url.geturl() == LOWELL + "/7"
        local_amendment = lowell_adopted_map_change(parcel) if lowell_exact else None
        marlborough_map = (report.get("marlborough_map") if verified and municipality == "MARLBOROUGH"
                           and match == "MassGIS address-verified parcel record; not a legal survey" else None)
        marlborough_verified = (isinstance(marlborough_map, dict)
                                and marlborough_map.get("source_url") == marlborough_zoning.SOURCE
                                and marlborough_map.get("state") == "matched"
                                and marlborough_map.get("district") == zoning.get("district")
                                and url.geturl() == marlborough_zoning.SOURCE)
        swampscott_map = (report.get("swampscott_map") if verified and municipality == "SWAMPSCOTT"
                         and match == "MassGIS address-verified parcel record; not a legal survey"
                         and swampscott_zoning.exact_fee(parcel) else None)
        swampscott_verified = (isinstance(swampscott_map, dict) and swampscott_map.get("state") == "matched"
                               and swampscott_map.get("source_url") == url.geturl() == swampscott_zoning.SOURCE
                               and swampscott_map.get("district") == zoning.get("district")
                               and zoning.get("district") in swampscott_zoning.NAMES)
        lynnfield_map = (report.get("lynnfield_map") if verified and municipality == "LYNNFIELD"
                         and match == "MassGIS address-verified parcel record; not a legal survey"
                         and lynnfield_zoning.exact_fee(parcel) else None)
        lynn_map = (report.get("lynn_map") if verified and municipality == "LYNN"
                    and match == "MassGIS address-verified parcel record; not a legal survey"
                    and lynn_zoning.exact_fee(parcel) else None)
        lynn_verified = (isinstance(lynn_map, dict) and lynn_map.get("state") == "matched"
                         and lynn_map.get("source_url") == url.geturl() == lynn_zoning.SOURCE
                         and lynn_map.get("district") == zoning.get("district")
                         and zoning.get("district") in lynn_zoning.NAMES)
        saugus_map = (report.get("saugus_map") if verified and municipality == "SAUGUS"
                       and match == "MassGIS address-verified parcel record; not a legal survey"
                       and saugus_zoning.exact_fee(parcel) else None)
        saugus_verified = (isinstance(saugus_map, dict)
                           and saugus_map.get("source_url") == url.geturl() == saugus_zoning.SOURCE
                           and saugus_map.get("state") == "matched"
                           and saugus_map.get("district") == zoning.get("district")
                           and zoning.get("district") in saugus_zoning.NAMES)
        melrose_map = (report.get("melrose_map") if verified and municipality == "MELROSE"
                       and match == "MassGIS address-verified parcel record; not a legal survey"
                       and melrose_zoning.exact_fee(parcel) else None)
        ipswich_coastal = (report.get("ipswich_coastal") if verified and municipality == "IPSWICH"
                           and ipswich_zoning.exact_fee(parcel) else None)
        nahant_coastal = (report.get("nahant_coastal") if verified and municipality == "NAHANT"
                          and nahant_zoning.exact_fee(parcel) else None)
        middleton_map = (report.get("middleton_map") if verified and municipality == "MIDDLETON"
                         and match == "MassGIS address-verified parcel record; not a legal survey"
                         and middleton_zoning.exact_fee(parcel) else None)
        wakefield_map = (report.get("wakefield_map") if verified and municipality == "WAKEFIELD"
                         and match == "MassGIS address-verified parcel record; not a legal survey"
                         and wakefield_zoning.exact_fee(parcel) else None)
        waltham_map = (report.get("waltham_map") if verified and municipality == "WALTHAM"
                       and match == "MassGIS address-verified parcel record; not a legal survey"
                       and waltham_zoning.exact_fee(parcel) else None)
        danvers_map = (report.get("danvers_map") if verified and municipality == "DANVERS"
                       and match == "MassGIS address-verified parcel record; not a legal survey"
                       and danvers_zoning.exact_fee(parcel) else None)
        burlington_map = (report.get("burlington_map") if verified and municipality == "BURLINGTON"
                           and match == "MassGIS address-verified parcel record; not a legal survey"
                           and burlington_zoning.exact_fee(parcel) else None)
        burlington_verified = (isinstance(burlington_map, dict)
            and burlington_map.get("source_url") == url.geturl() == burlington_zoning.SOURCE
            and burlington_map.get("state") == "matched" and burlington_map.get("fee_matched") is True
            and burlington_map.get("district") == zoning.get("district")
            and not burlington_zoning.disputed(parcel))
        salem_map = (report.get("salem_map") if verified and municipality == "SALEM"
                     and match == "MassGIS address-verified parcel record; not a legal survey"
                     and salem_zoning.exact_fee(parcel) else None)
        salem_verified = (isinstance(salem_map, dict) and salem_map.get("source_url") == url.geturl() == salem_zoning.SOURCE
                          and salem_map.get("fee_matched") is True and salem_map.get("state") == "matched"
                          and salem_map.get("district") == zoning.get("district"))
        mvpc_exact = (verified and municipality in mvpc_zoning.TOWNS
                      and match == "MassGIS address-verified parcel record; not a legal survey"
                      and mvpc_zoning.exact_fee(municipality, parcel))
        mvpc_layer = report.get("mvpc_layer") if mvpc_exact else None
        if mvpc_exact and url.geturl() == mvpc_zoning.BASE and zoning.get("historical_reference") is True \
                and zoning.get("map_feed") == "dated_regional_polygon":
            dated = zoning.get("source_updated_at")
            if isinstance(dated, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", dated):
                result["historical_zoning_reference"] = {
                    "district_name": f"{zoning['district']} ({zoning['district_description']})",
                    "map_date": dated, "source_url": mvpc_zoning.BASE, "source_kind": "regional",
                }
        plymouth_map = (report.get("plymouth_map") if verified and municipality == "PLYMOUTH"
                        and match == "MassGIS address-verified parcel record; not a legal survey"
                        and plymouth_zoning.parcel_ids(parcel) else None)
        if (isinstance(plymouth_map, dict) and plymouth_map.get("fee_matched") is True
                and plymouth_map.get("source_url") == url.geturl() == plymouth_zoning.SOURCE
                and plymouth_map.get("state") == "dated_match" and zoning.get("historical_reference") is True
                and zoning.get("district") == plymouth_map.get("district") and zoning.get("district") in plymouth_zoning.BASE):
            result["historical_zoning_reference"] = {
                "district_name": zoning["district"], "map_date": "October 31, 2023", "source_url": plymouth_zoning.SOURCE,
            }
        barnstable_map = (report.get("barnstable_map") if verified and municipality == "BARNSTABLE"
                           and match == "MassGIS address-verified parcel record; not a legal survey"
                           and barnstable_zoning.parcel_ids(parcel) else None)
        barnstable_verified = (isinstance(barnstable_map, dict) and barnstable_map.get("fee_matched") is True
                                and barnstable_map.get("source_url") == url.geturl() == barnstable_zoning.SOURCE
                                and barnstable_map.get("state") == "matched"
                                and barnstable_map.get("district") in barnstable_zoning.BASE
                                and barnstable_map.get("district") == zoning.get("district"))
        norwood_map = (report.get("norwood_map") if verified and municipality == "NORWOOD"
                       and match == "MassGIS address-verified parcel record; not a legal survey"
                       and norwood_zoning.parcel_ids(parcel) else None)
        norwood_verified = (isinstance(norwood_map, dict) and norwood_map.get("fee_matched") is True
                            and norwood_map.get("source_url") == url.geturl() == norwood_zoning.SOURCE
                            and norwood_map.get("state") == "matched"
                            and norwood_map.get("district") in norwood_zoning.BASE_CODES
                            and norwood_map.get("district") == zoning.get("district"))
        canton_map = (report.get("canton_map") if verified and municipality == "CANTON"
                      and match == "MassGIS address-verified parcel record; not a legal survey"
                      and canton_zoning.parcel_ids(parcel) else None)
        canton_verified = (isinstance(canton_map, dict) and canton_map.get("fee_matched") is True
                           and canton_map.get("source_url") == url.geturl() == canton_zoning.SOURCE
                           and canton_map.get("state") == "matched"
                           and canton_map.get("district") in canton_zoning.BASE_CODES
                           and canton_map.get("district") == zoning.get("district"))
        braintree_map = (report.get("braintree_map") if verified and municipality == "BRAINTREE"
                         and match == "MassGIS address-verified parcel record; not a legal survey"
                         and braintree_zoning.parcel_ids(parcel) else None)
        braintree_verified = (isinstance(braintree_map, dict) and braintree_map.get("fee_matched") is True
                              and braintree_map.get("source_url") == url.geturl() == braintree_zoning.SOURCE
                              and braintree_map.get("state") == "matched"
                              and braintree_map.get("district") in braintree_zoning.BASE_CODES
                              and braintree_map.get("district") == zoning.get("district"))
        woburn_map = (report.get("woburn_map") if verified and municipality == "WOBURN"
                      and match == "MassGIS address-verified parcel record; not a legal survey"
                      and woburn_zoning.parcel_ids(parcel) else None)
        woburn_verified = (isinstance(woburn_map, dict) and woburn_map.get("fee_matched") is True
                           and woburn_map.get("source_url") == url.geturl() == woburn_zoning.SOURCE
                           and woburn_map.get("state") == "matched"
                           and woburn_map.get("district") in woburn_zoning.BASE_CODES
                           and woburn_map.get("district") == zoning.get("district"))
        fall_river_map = (report.get("fall_river_map") if verified and municipality == "FALL RIVER"
                          and match == "MassGIS address-verified parcel record; not a legal survey"
                          and fall_river_zoning.parcel_ids(parcel) else None)
        fall_river_verified = (isinstance(fall_river_map, dict) and fall_river_map.get("fee_matched") is True
                               and fall_river_map.get("source_url") == url.geturl() == fall_river_zoning.SOURCE
                               and fall_river_map.get("state") == "matched"
                               and fall_river_map.get("district") in fall_river_zoning.BASE_CODES
                               and fall_river_map.get("district") == zoning.get("district"))
        beverly_map = (report.get("beverly_map") if municipality == "BEVERLY"
                        and match == "MassGIS address-verified parcel record; not a legal survey"
                        and beverly_zoning.parcel_ids(parcel) else None)
        beverly_verified = (isinstance(beverly_map, dict) and beverly_map.get("fee_matched") is True
                            and beverly_map.get("source_url") == url.geturl() == beverly_zoning.SOURCE
                            and beverly_map.get("state") == "matched"
                            and beverly_map.get("district") in beverly_zoning.BASE_CODES
                            and beverly_map.get("district") == zoning.get("district"))
        wellesley_map = (report.get("wellesley_map") if verified and municipality == "WELLESLEY"
                         and parcel.get("type") == "FEE" and match == "MassGIS address-verified parcel record; not a legal survey"
                         else None)
        wellesley_verified = (isinstance(wellesley_map, dict)
                              and wellesley_map.get("source_url") == wellesley_zoning.SOURCE
                              and wellesley_map.get("state") == "matched"
                              and wellesley_map.get("district") == zoning.get("district")
                              and url.geturl() == wellesley_zoning.SOURCE)
        if (verified and zoning.get("district") and not zoning.get("historical_reference")
                and (municipality != "SWAMPSCOTT" or swampscott_verified)
                and (municipality != "LYNN" or lynn_verified)
                and (municipality != "SAUGUS" or saugus_verified)
                and (municipality != "WELLESLEY" or wellesley_verified)
                and (municipality != "BEVERLY" or beverly_verified)
                and (municipality != "FALL RIVER" or fall_river_verified)
                and (municipality != "WOBURN" or woburn_verified)
                and (municipality != "BARNSTABLE" or barnstable_verified)
                and (municipality != "SALEM" or salem_verified)
                and (municipality != "BURLINGTON" or burlington_verified)
                and (municipality != "NORWOOD" or norwood_verified)
                and (municipality != "CANTON" or canton_verified)
                and (municipality != "BRAINTREE" or braintree_verified)
                and municipality not in mvpc_zoning.TOWNS
                and municipality not in {"IPSWICH", "NAHANT", "MIDDLETON", "MARBLEHEAD", "PEABODY", "LYNNFIELD", "STONEHAM", "MELROSE", "WAKEFIELD", "QUINCY", "PLYMOUTH", "CONCORD", "DARTMOUTH", "DEDHAM", "GRAFTON", "HINGHAM", "MEDFORD", "MEDWAY", "NATICK", "NEEDHAM", "WESTON", "WEYMOUTH"}
                and (municipality != "LOWELL" or lowell_map)
                and (municipality != "MARLBOROUGH" or marlborough_verified)
                and not (local_amendment and zoning["district"] != local_amendment["adopted_district"])
                and (exact_belmont or zoning.get("match_method") == "At least 98% selected-parcel polygon coverage")
                and url.scheme == "https" and url.hostname and not url.username):
            result["mapped_zoning"] = {"district": zoning["district"], "source_url": url.geturl()}
            if exact_belmont:
                result["mapped_zoning"]["map_feed"] = "town_parcel_flag"
        hingham_exact = (verified and municipality == "HINGHAM" and parcel.get("type") == "FEE"
                         and match == "MassGIS address-verified parcel record; not a legal survey"
                         and hingham_zoning.parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))
        weymouth_exact = (verified and municipality == "WEYMOUTH" and parcel.get("type") == "FEE"
                          and parcel.get("parcel_number") == parcel.get("full_number")
                          and match == "MassGIS address-verified parcel record; not a legal survey"
                          and weymouth_zoning.parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))
        dartmouth_exact = (verified and municipality == "DARTMOUTH" and parcel.get("type") == "FEE"
                           and parcel.get("parcel_number") == parcel.get("full_number")
                           and match == "MassGIS address-verified parcel record; not a legal survey"
                           and dartmouth_zoning.parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))
        medway_exact = (verified and municipality == "MEDWAY" and parcel.get("type") == "FEE"
                        and parcel.get("parcel_number") == parcel.get("full_number")
                        and match == "MassGIS address-verified parcel record; not a legal survey"
                        and medway_zoning.parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))
        medford_exact = (verified and municipality == "MEDFORD" and parcel.get("type") == "FEE"
                         and match == "MassGIS address-verified parcel record; not a legal survey"
                         and medford_zoning.parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))
        weston_exact = (verified and municipality == "WESTON" and parcel.get("type") == "FEE"
                        and parcel.get("parcel_number") == parcel.get("full_number")
                        and match == "MassGIS address-verified parcel record; not a legal survey"
                        and weston_zoning.parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))
        quincy_exact = (verified and municipality == "QUINCY" and quincy_zoning.exact_fee(parcel)
                        and match == "MassGIS address-verified parcel record; not a legal survey")
        historical_source, historical_date = (
            (quincy_zoning, "June 2014") if quincy_exact else
            (weston_zoning, "October 15, 2026") if weston_exact else
            (weymouth_zoning, "March 3, 2022") if weymouth_exact else
            (dartmouth_zoning, "June 6, 2023") if dartmouth_exact else
            (medway_zoning, "January 8, 2026") if medway_exact else
            (medford_zoning, "May 2026") if medford_exact else
            (hingham_zoning, "April 2024") if hingham_exact else
            (malden_zoning, "August 2025") if municipality == "MALDEN"
            and match == "MassGIS address-verified parcel record; not a legal survey" else (None, None))
        if (historical_source and url.geturl() == historical_source.MAP_URL
                and zoning.get("map_feed") == "historical_municipal_geopdf"
                and zoning.get("historical_reference") is True and zoning.get("district") in historical_source.DISTRICTS):
            result["historical_zoning_reference"] = {
                "district_name": historical_source.DISTRICTS[zoning["district"]],
                "map_date": historical_date, "source_url": historical_source.MAP_URL,
            }
        district = str((result.get("mapped_zoning") or {}).get("district", "")).strip().upper()
        if municipality == "CAMBRIDGE" and district and zoning.get("map_feed") in {"city_arcgis", "city_socrata"}:
            result["mapped_zoning"]["map_feed"] = zoning["map_feed"]
        if verified and municipality == "CAMBRIDGE":
            if match == cambridge_parcels.VERIFICATION:
                result["market_cost_reference"] = cambridge_new_construction_reference(
                        parcel["parcel_number"], parcel["assessor_site_address"])
                result["permit_coverage"] = {"municipality": "Cambridge", **permit_coverage("Cambridge")}
            renovation = cambridge_renovation_permit_reference(parcel["parcel_number"], parcel["assessor_site_address"])
            if renovation:
                result["renovation_permit_reference"] = renovation
            measured = report.get("cambridge_assessor_areas") or {}
            if (measured.get("parcel_number") == parcel.get("parcel_number")
                    and measured.get("source_url") == cambridge_parcels.ASSESSOR_SOURCE
                    and measured.get("fiscal_year") == 2027):
                result["cambridge_assessor_areas"] = {k:v for k,v in measured.items() if k != "assessed_value_usd"}
                if match == cambridge_parcels.VERIFICATION:
                    tax_reference = cambridge_parcels.residential_tax_reference(measured)
                    if tax_reference:
                        result["cambridge_residential_tax_reference"] = tax_reference
            if match == cambridge_parcels.VERIFICATION:
                if cambridge_condo_leads.hunting_research_targets(parcel["parcel_number"], parcel["assessor_site_address"]):
                    result["cambridge_condo_research_available"] = True
                outlines = report.get("cambridge_mapped_building_outlines") or {}
                if (outlines.get("source_url") == cambridge_parcels.BUILDINGS_SOURCE
                        and outlines.get("parcel_number") == parcel["parcel_number"]):
                    result["cambridge_mapped_building_outlines"] = outlines
                result["cambridge_demolition_reference"] = cambridge_parcels.demolition_reference(
                    parcel["parcel_number"], parcel["assessor_site_address"], result.get("cambridge_assessor_areas"))
            overlay = report.get("cambridge_overlay_map") or {}
            if overlay.get("source_url") == CAMBRIDGE_OVERLAY_SOURCE and overlay.get("status") in {
                    "mapped_intersections", "none_in_this_layer", "unavailable"}:
                result["cambridge_overlay_map"] = overlay
        if verified and municipality == "CAMBRIDGE" and district in {"C-1", "RESIDENCE C-1"}:
            # A geometry fallback must not be counted as an independent assessor observation.
            assessor_area = parcel.get("assessor_lot_area_sqft_unrounded") if parcel.get("area_source") in {"MassGIS assessor LOT_SIZE", cambridge_parcels.AREA_SOURCE} else None
            result["base_zoning_unit_rule"] = cambridge_c1_base_reference(
                assessor_area, parcel.get("polygon_area_sqft_unrounded"))
        if verified and municipality == "ARLINGTON" and district == "B5" and zoning.get("source_url") == ARLINGTON + "/1":
            report_screens = [row for row in report.get("constraints") or [] if row.get("source_url") == ARLINGTON + "/0"]
            overlay = report_screens[0] if len(report_screens) == 1 else None
            area = parcel.get("assessor_lot_area_sqft_unrounded") if parcel.get("area_source") == "MassGIS assessor LOT_SIZE" else None
            result["base_zoning_unit_rule"] = arlington_b5_base_reference(area, parcel.get("polygon_area_sqft_unrounded"), overlay)
        if verified and municipality == "SOMERVILLE":
            if parcel_evidence := reviewed_parcel_evidence(parcel):
                result["somerville_parcel_evidence"] = parcel_evidence
            if (district == "UR" and zoning.get("source_url") == SOMERVILLE_PARCEL_ZONING
                    and zoning.get("map_feed") == "city_exact_parcel"):
                result["base_zoning_unit_rule"] = somerville_ur_apartment_density_reference()
            card = report.get("assessor_building_card") or {}
            source = card.get("source_url") or ""
            if (card.get("parcel_number") == parcel["parcel_number"] and source.startswith(CARD + "?pid=")
                    and source.removeprefix(CARD + "?pid=").isascii() and source.removeprefix(CARD + "?pid=").isdigit()):
                result["assessor_building_card"] = {"source_url": source, "buildings": card["buildings"]}
                profile = comparison_profile(card)
                if profile is not None:
                    result["assessor_building_card"]["reported_totals"] = profile
                # The independently matched City assessor card establishes
                # the assessment even when MassGIS confirmed the street address.
                tax_reference = residential_tax_reference(card)
                if tax_reference:
                    result["somerville_residential_tax_reference"] = tax_reference
            if report.get("whole_parcel_sales_review_needed") is True:
                result["whole_parcel_sales_review_needed"] = True
                sale_screen = report.get("whole_parcel_sales_screen") or {}
                if sale_screen.get("source_url") == SOMERVILLE_GIS and sale_screen.get("status") in {
                        "checked", "limited", "needs_subject", "unavailable"}:
                    result["whole_parcel_sales_screen"] = sale_screen
            mapped_dimensions = assessor_map_dimensions(parcel["parcel_number"], parcel["assessor_site_address"])
            if mapped_dimensions:
                result["assessor_map_dimensions"] = mapped_dimensions
            result["market_cost_reference"] = somerville_new_construction_reference()
            result["renovation_permit_reference"] = somerville_renovation_permit_reference(parcel["parcel_number"])
            if cottage := somerville_cottage_scope_reference(parcel["parcel_number"], parcel["assessor_site_address"]):
                result["nearby_cottage_scope_reference"] = cottage
            if (result.get("mapped_zoning") or {}).get("district", "").strip().upper() in {"NR", "NEIGHBORHOOD RESIDENCE"}:
                result["municipal_amendments_available"] = True
                result["base_zoning_unit_rule"] = nr_base_unit_rule()
                result["protected_adu_rules_url"] = ADU_FAQ
                if report.get("affordable_overlay_map_flag") == "Yes":
                    result["affordable_overlay_screen"] = {
                        "status": "parcel_layer_flag",
                        "map_url": SOMERVILLE_GIS,
                        "ordinance_url": AFFORDABLE_OVERLAY_ORDINANCE,
                        "amendment_url": AFFORDABLE_OVERLAY_ACTION,
                    }
            result["condo_conversion_rules_url"] = CONDO_PROCESS
            result["somerville_conversion_reference"] = somerville_conversion_reference()
            result["somerville_planning_fee_reference"] = somerville_planning_fee_reference()
            result["somerville_utility_reference"] = somerville_utility_reference(
                parcel["parcel_number"], parcel["assessor_site_address"])
            demolition = report.get("demolition_review_screen") or {}
            if demolition.get("source_url") == SOMERVILLE_GIS:
                flag = demolition.get("mapped_exemption")
                result["demolition_review_screen"] = {
                    "reported_build_year": demolition.get("reported_build_year"),
                    "age_screen": "check" if demolition.get("age_screen") == "check" else "unresolved",
                    "mapped_exemption": flag if flag in {"mapped_exempt", "not_mapped_exempt"} else "unresolved",
                    "source_url": SOMERVILLE_GIS, "map_url": DEMO_MAP, "rule_url": DEMO_RULE,
                }
            allowed = {source: name for name, source, _ in SOMERVILLE_PARCEL_SCREENS}
            mapped = []
            seen = set()
            for row in report.get("constraints") or []:
                source, status = row.get("source_url"), row.get("status")
                if (source not in allowed or source in seen
                        or status not in {"mapped intersection", "no mapped intersection"}):
                    continue
                seen.add(source)
                mapped.append({"name": allowed[source], "status": status, "source_url": source})
            if mapped:
                result["mapped_site_checks"] = mapped
            footprints = report.get("mapped_building_footprints") or {}
            if footprints.get("source_url") == SOMERVILLE_BUILDINGS:
                result["mapped_building_footprints"] = {k: footprints[k] for k in (
                    "source_url", "footprint_count", "crossing_footprints",
                    "approximate_footprint_sqft", "footprint_sqft_each") if k in footprints}
                mapped = footprints.get("mapped_placement") or {}
                gap, edge = mapped.get("separation_ft_approx"), mapped.get("nearest_parcel_edge_ft_approx")
                share = mapped.get("footprints_pct_of_mapped_parcel")
                if (footprints.get("footprint_count") == 2
                        and mapped.get("basis") == "municipal_footprints_selected_parcel_screening_only"
                        and type(gap) is int and gap > 0):
                    placement = {"basis": mapped["basis"], "separation_ft_approx": gap}
                    if (footprints.get("crossing_footprints") == 0 and type(edge) is int and edge > 0
                            and type(share) is int and 0 < share <= 100):
                        placement.update(nearest_parcel_edge_ft_approx=edge, footprints_pct_of_mapped_parcel=share)
                    result["mapped_building_footprints"]["mapped_placement"] = placement
            if (report.get("permit_coverage") or {}).get("official_lookup_url") == "https://www.somervillema.gov/citizenserve":
                result["permit_coverage"] = {
                    "municipality": "Somerville",
                    "source_url": "https://data.somervillema.gov/d/nneb-s3f7",
                    "official_lookup_url": "https://www.somervillema.gov/citizenserve",
                    "coverage_note": "City application and permit indexes do not establish legal occupancy.",
                }
        if local_amendment and not result.get("mapped_zoning"):
            mapped = report.get("municipal_amendment_map_code") or (zoning.get("district") if lowell_map else None)
            local_amendment = {**local_amendment, "mapped_district": mapped}
        else:
            local_amendment = None
        malden_overlay = (malden_zoning.local_overlay_evidence(parcel)
                          if municipality == "MALDEN" and match == "MassGIS address-verified parcel record; not a legal survey"
                          else None)
        framingham_amendment = (framingham_zoning.adopted_map_evidence(parcel)
                                if municipality == "FRAMINGHAM" and match == "MassGIS address-verified parcel record; not a legal survey"
                                else None)
        natick_amendment = (natick_zoning.adopted_map_evidence(parcel)
                            if municipality == "NATICK" and match == "MassGIS address-verified parcel record; not a legal survey"
                            else None)
        grafton_exact = (verified and municipality == "GRAFTON" and parcel.get("type") == "FEE"
                         and parcel.get("parcel_number") == parcel.get("full_number")
                         and match == "MassGIS address-verified parcel record; not a legal survey"
                         and grafton_zoning.parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))
        dedham_exact = (verified and municipality == "DEDHAM" and parcel.get("type") == "FEE"
                        and parcel.get("parcel_number") == parcel.get("full_number")
                        and match == "MassGIS address-verified parcel record; not a legal survey"
                        and dedham_zoning.parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))
        needham_exact = (verified and municipality == "NEEDHAM" and parcel.get("type") == "FEE"
                         and parcel.get("parcel_number") == parcel.get("full_number")
                         and match == "MassGIS address-verified parcel record; not a legal survey"
                         and needham_zoning.parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))
        if zoning_screen := zoning_first_pass(municipality, result, report.get("constraints") or [],
                                              report.get("multifamily_screen"), local_amendment=local_amendment,
                                              malden_overlay=malden_overlay, framingham_amendment=framingham_amendment,
                                              marlborough_map=marlborough_map, premise=parcel,
                                              hingham_exact=hingham_exact, wellesley_map=wellesley_map,
                                              quincy_exact=quincy_exact, mvpc_layer=mvpc_layer, burlington_map=burlington_map, salem_map=salem_map, danvers_map=danvers_map, waltham_map=waltham_map, wakefield_map=wakefield_map, melrose_map=melrose_map, saugus_map=saugus_map, lynn_map=lynn_map, lynnfield_map=lynnfield_map, swampscott_map=swampscott_map, middleton_map=middleton_map, nahant_coastal=nahant_coastal, ipswich_coastal=ipswich_coastal, plymouth_map=plymouth_map, barnstable_map=barnstable_map, norwood_map=norwood_map, canton_map=canton_map,
                                              weymouth_exact=weymouth_exact, weymouth_layers=report.get("weymouth_layers"),
                                              dartmouth_exact=dartmouth_exact, dartmouth_layers=report.get("dartmouth_layers"),
                                              medway_exact=medway_exact, medford_exact=medford_exact, weston_exact=weston_exact,
                                              natick_amendment=natick_amendment, beverly_map=beverly_map, fall_river_map=fall_river_map, woburn_map=woburn_map, braintree_map=braintree_map,
                                              grafton_exact=grafton_exact, dedham_exact=dedham_exact, needham_exact=needham_exact, concord_exact=(match == "MassGIS address-verified parcel record; not a legal survey")):
            result["zoning_feasibility"] = zoning_screen
        valuation = (report.get("current_valuation") or {}).get("market_range")
        if verified and not result.get("whole_parcel_sales_review_needed") and checks.get("as_is_comps") == "supported" and valuation:
            result["as_is_market_range"] = {key: valuation[key] for key in (
                "low", "high", "comp_count", "radius_miles", "comp_addresses") if key in valuation}
            references = []
            priced_addresses = set(valuation.get("comp_addresses") or [])
            for sale in (report.get("sales_research") or {}).get("candidates", []):
                deed = sale.get("deed_verification") or {}
                address = sale.get("address")
                if (address not in priced_addresses or deed.get("status") != "verified"
                        or not _finite_number(deed.get("consideration")) or deed["consideration"] <= 0):
                    continue
                priced_addresses.remove(address)
                references.append({"address": address, "consideration": deed["consideration"],
                                   "recorded_date": deed.get("recorded_date"), "book": deed.get("book"),
                                   "page": deed.get("page"), "office": deed.get("office")})
            if references:
                result["as_is_market_range"]["sale_references"] = references

    if not parcel and report.get("parcel_candidates"):
        result["parcel_candidates"] = [
            {"parcel_number": row["parcel_number"], "address": row["address"]}
            for row in report["parcel_candidates"] if row.get("parcel_number") and row.get("address")
        ]
    return result


def _financials_consistent(scenario):
    """Check published ranges and the surplus arithmetic without rounding drift."""
    sellout_low, sellout_high = scenario.get("sellout_low"), scenario.get("sellout_high")
    cost_low, cost_high = scenario.get("cost_low"), scenario.get("cost_high")
    for low, high in ((sellout_low, sellout_high), (cost_low, cost_high)):
        if (low is None) != (high is None):
            return False
        if low is not None and (not _finite_number(low) or not _finite_number(high)
                                or low < 0 or high < low):
            return False
    surplus_low, surplus_high = scenario.get("surplus_low"), scenario.get("surplus_high")
    if surplus_low is not None and (not _finite_number(surplus_low) or sellout_low is None or cost_high is None
                                    or abs(surplus_low - (sellout_low - cost_high)) > 1):
        return False
    if surplus_high is not None and (not _finite_number(surplus_high) or sellout_high is None or cost_low is None
                                     or abs(surplus_high - (sellout_high - cost_low)) > 1):
        return False
    pro_forma = scenario.get("pro_forma")
    if pro_forma is not None:
        if not isinstance(pro_forma, dict) or set(pro_forma) != {"base", "downside"}:
            return False
        for case, row in pro_forma.items():
            needed = ("gross_sellout", "total_cost", "break_even_sellout", "profit", "return_on_cost")
            if not isinstance(row, dict) or not all(_finite_number(row.get(key)) for key in needed):
                return False
            sellout, cost = row["gross_sellout"], row["total_cost"]
            if (sellout < 0 or cost <= 0 or row["break_even_sellout"] <= 0
                    or row["profit"] != sellout - cost
                    or abs(row["return_on_cost"] - row["profit"] / cost) > 1e-9
                    or (case == "downside" and (sellout != sellout_low or cost != cost_high))):
                return False
    return True


def _finite_number(value):
    return type(value) in (int, float) and isfinite(value)
