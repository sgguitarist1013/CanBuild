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
