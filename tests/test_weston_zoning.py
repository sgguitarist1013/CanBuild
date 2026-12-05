import asyncio
import json
import math
from pathlib import Path

import pytest

import municipal_zoning
import weston_zoning as weston
from app import coverage
from research_pipeline import public_report

FIXTURES = json.loads(Path(__file__).with_name("fixtures").joinpath("weston_map_controls.json").read_text())
MATCH = "MassGIS address-verified parcel record; not a legal survey"


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda row: row["attributes"]["SITE_ADDR"])
def test_dated_town_map_is_not_current_zoning(fixture):
    attributes = fixture["attributes"]
    geometry = municipal_zoning.esri_polygon(fixture["geometry"])
    lat = math.degrees(math.atan(math.sinh(geometry.representative_point().y / 6378137)))
    fee = {"assessor_site_address": attributes["SITE_ADDR"], "fiscal_year": attributes["FY"],
           "parcel_number": attributes["MAP_PAR_ID"], "full_number": attributes["MAP_PAR_ID"],
           "loc_id": attributes["LOC_ID"], "type": attributes["POLY_TYPE"]}
    report = asyncio.run(municipal_zoning.lookup(
        None, "Weston", municipal_zoning.to_ground(geometry, lat), lat, fee))
    assert (report["zoning"] or {}).get("district") == fixture["expected"]
    assert report["coverage"]["base_map_status"] == "historical_reference"
    assert report["constraints"][0]["status"] == "unavailable"
    raw = {"address": fee["assessor_site_address"], "parcel": fee, "zoning": report["zoning"],
           "municipality_match": {"municipality": "Weston"}, "verification": {"parcel": MATCH}}
    public = public_report(raw)
    screen = public["zoning_feasibility"]
    assert not screen["base_district"] and not screen["base_concept"]
    assert screen["geographic_layer_checks"][0]["status"] == "unavailable"
    assert "mapped_zoning" not in public and not public["ready"]
    if expected := fixture["expected"]:
        assert public["historical_zoning_reference"] == {
            "district_name": weston.DISTRICTS[expected], "map_date": "October 15, 2026", "source_url": weston.MAP_URL}
        for key, value in [("type", "ROW"), ("loc_id", "unknown"), ("full_number", "999_000_000")]:
            assert "historical_zoning_reference" not in public_report({**raw, "parcel": {**fee, key: value}})
        assert "mapped_zoning" not in public_report({**raw, "zoning": {
            "district": "RB", "source_url": weston.MAP_URL,
            "match_method": "At least 98% selected-parcel polygon coverage"}})
    else:
        assert "historical_zoning_reference" not in public


def test_weston_coverage_and_exact_civic_parser():
    matrix = coverage()
    row = next(row for row in matrix["municipalities"] if row["municipality"].upper() == "WESTON")
    assert not row["base_zoning_connected"] and row["base_map_status"] == "historical_reference"
    assert sum(matrix["base_map_counts"].values()) == 351
    assert municipal_zoning.weston_street("3 Georgian Road, Weston, MA 02493") == "3 Georgian Road"
    assert municipal_zoning.weston_street("3 Georgian Road, Newton, MA") is None
    assert asyncio.run(municipal_zoning.weston_parcel(None, "Georgian Road, Weston, MA")) is None


ATLAS_URL = municipal_zoning.ATLAS_SOURCE
STATE_NAME = "IV - Maplewood and CRR"
SITE = {"type": "FEE", "parcel_number": "041_042_001", "full_number": "041_042_001",
        "loc_id": "F_720826_2952530", "assessor_site_address": "99 NORUMBEGA RD", "fiscal_year": 2026}


def overlay_report(site=SITE, *, city="Weston", name=STATE_NAME, code="333MCRR",
                   share=99.9, date="2025-10-30", source=ATLAS_URL, multiple=False):
    rows = [{"name": name, "code": code, "parcel_overlap_pct": share, "municipal_submission_date": date}]
    if multiple:
        rows.append({"name": "I - Boston Properties", "code": "333BP", "parcel_overlap_pct": 10})
    atlas = {"source_url": source, "status": "Mapped Section 3A district intersection",
             "districts": rows, "modeled_units": 999}
    return public_report({"address": site["assessor_site_address"], "parcel": site,
                          "municipality_match": {"municipality": city}, "verification": {"parcel": MATCH},
                          "multifamily_screen": atlas})


def test_approved_weston_overlay_shows_site_specific_ratio_without_capacity():
    public = overlay_report()
    screen = public["zoning_feasibility"]
    fact = screen["weston_overlay_approval"]
    assert fact["approval_case"] == "12039" and fact["approved_on"] == "2025-11-21"
    assert fact["source_url"] == weston.AG_APPROVAL and fact["status"] == "approved_overlay_rules_state_geometry"
    assert "0.53" in fact["development_reference"]["summary"]
    assert "0.03" not in fact["development_reference"]["summary"]
    assert "Do not assume 15%" in fact["affordability_reference"]["summary"]
    assert not public["ready"] and "mapped_zoning" not in public and not screen["base_district"]
    assert "modeled_units" not in json.dumps(public) and "999" not in json.dumps(fact)
    assert screen["geographic_layer_checks"][0]["status"] == "unavailable"
    assert screen["geographic_layer_checks"][1]["status"] == "mapped_intersections"


def test_other_weston_sites_do_not_inherit_dimensions():
    other = {**SITE, "assessor_site_address": "97 NORUMBEGA RD"}
    general = overlay_report(other)["zoning_feasibility"]["weston_overlay_approval"]["development_reference"]["summary"]
    assert "0.53" not in general and "0.03" not in general
    site75 = {"type": "FEE", "parcel_number": "041_039_000", "full_number": "041_039_000",
              "loc_id": "F_720508_2952403", "assessor_site_address": "75 NORUMBEGA RD", "fiscal_year": 2026}
    rule75 = overlay_report(site75)["zoning_feasibility"]["weston_overlay_approval"]["development_reference"]["summary"]
    assert "0.03 floor-area ratio for 75" in rule75 and "does not apply" in rule75
    site133 = {"type": "FEE", "parcel_number": "024_001_000", "full_number": "024_001_000",
               "loc_id": "F_716694_2960632", "assessor_site_address": "133 BOSTON POST RD", "fiscal_year": 2026}
    rulea = overlay_report(site133, code="333BP", name="I - Boston Properties")["zoning_feasibility"]["weston_overlay_approval"]
    assert "does not distinguish those phases" in rulea["development_reference"]["summary"]
    assert "480" not in json.dumps(rulea)


@pytest.mark.parametrize("filters", [
    {"share": 97.9}, {"name": "another row"}, {"date": "2024-01-01"}, {"source": "https://example.com"},
    {"multiple": True}, {"city": "Boston"}, {"code": "unrecognized"},
    {"site": {**SITE, "type": "ROW"}}, {"site": {**SITE, "full_number": "041_042_000"}},
])
def test_no_approved_local_overlay_reference_without_verified_state_geography(filters):
    assert "weston_overlay_approval" not in overlay_report(**filters).get("zoning_feasibility", {})
