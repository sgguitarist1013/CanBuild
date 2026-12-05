from pathlib import Path
import asyncio
import json
import math

import httpx
import pytest
from shapely.geometry import box

from app import coverage
import medford_zoning as med
import municipal_zoning as local
from research_pipeline import public_report

FIXTURES = json.loads((Path(__file__).with_name("fixtures") / "medford_map_controls.json").read_text())
EXPECTED = {"M-09-13": "MS-3", "L-09-30": "MS-2", "M-08-14": "MS-1", "M-09-8": "MS-3",
            "L-09-27A": "MS-2", "K-09-26": "SF1", "K-10-52": "GR", "P-07-39": "SF2"}
MASSGIS = "MassGIS address-verified parcel record; not a legal survey"


def row_from_fixture(fixture):
    x = fixture["attributes"]
    return {"parcel_number": x["MAP_PAR_ID"], "full_number": x["MAP_PAR_ID"], "loc_id": x["LOC_ID"],
            "type": "FEE", "assessor_site_address": x["SITE_ADDR"]}


def public(parcel, zoning=None, verify=MASSGIS, city="Medford"):
    return public_report({"address": parcel["assessor_site_address"], "parcel": parcel,
                          "municipality_match": {"municipality": city},
                          "verification": {"parcel": verify}, "zoning": zoning})


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda f: f["attributes"]["MAP_PAR_ID"])
def test_exact_medford_controls_recover_dated_base_without_current_entitlement(fixture):
    parcel = row_from_fixture(fixture)
    p = local.esri_polygon(fixture["geometry"])
    lat = math.degrees(math.atan(math.sinh(p.centroid.y / 6378137)))
    result = asyncio.run(local.lookup(None, "Medford", local.to_ground(p, lat), lat, parcel))
    zone = result["zoning"]
    code = EXPECTED[parcel["parcel_number"]]
    assert zone["district"] == code and zone["historical_reference"]
    assert not zone["current_amendments_verified"]
    out = public(parcel, zone)
    assert out["historical_zoning_reference"] == {
        "district_name": med.DISTRICTS[code], "map_date": "May 2026", "source_url": med.MAP_URL,
    }
    first = out["zoning_feasibility"]
    assert not out["ready"] and first["base_district"] is None and not first["conditional_paths"]
    assert first["geographic_overlay_check"]["status"] == "unavailable"
    assert first["medford_later_vote"]["source_url"] == med.LATER_VOTE
    assert "mapped_zoning" not in out and "base_zoning_unit_rule" not in out and "as_is_market_range" not in out
    if code.startswith("MS-"):
        assert "not lot area" in first["medford_square_reference"]["summary"]
        assert first["medford_square_reference"]["source_url"] == med.SQUARE_RULES
    else:
        assert "medford_square_reference" not in first
    assert ("medford_overlay_reference" in first) is (code in {"MS-3", "MS-4"})


def test_medford_history_withholds_blank_gaps_splits_and_overlapping_conflicting_labels():
    site = box(0, 0, 10, 10)
    assert med._match(site, {"A": box(0, 0, 9.8, 10)}) == "A"
    assert med._match(site, {"A": box(0, 0, 9.79, 10)}) is None
    assert med._match(site, {"A": box(0, 0, 9.8, 10), "B": box(9.8, 0, 10, 10)}) is None
    assert med._match(site, {"A": site, "B": box(0, 0, .2, 10)}) is None
    assert med._match(site, {"A": site, "B": box(10, 0, 14, 10)}) == "A"


def test_medford_coverage_and_public_boundary_do_not_turn_a_dated_map_into_current_map():
    p = row_from_fixture(FIXTURES[0])
    r = {"district": "MS-3", "historical_reference": True, "map_feed": "historical_municipal_geopdf",
         "source_url": med.MAP_URL}
    assert "historical_zoning_reference" not in public(p, r, verify="unverified")
    assert "historical_zoning_reference" not in public(p, {**r, "source_url": "https://example.org"})
    assert "historical_zoning_reference" not in public({**p, "type": "ROW"}, r)
    assert "mapped_zoning" not in public(p, {**r, "historical_reference": False,
                                           "match_method": "At least 98% selected-parcel polygon coverage"})
    row = local.coverage("Medford")
    assert row["base_map_status"] == "historical_reference" and not row["base_zoning_connected"]
    assert sum(coverage()["base_map_counts"].values()) == 351


def test_medford_exact_civic_fallback_rejects_repeated_condo_parent_records():
    fixture = FIXTURES[0]
    proj = {"spatialReference": {"latestWkid": 3857}}
    chosen = {**fixture, "attributes": {**fixture["attributes"], "CITY": "MEDFORD", "POLY_TYPE": "FEE",
                                         "ADDR_NUM": "85", "FULL_STR": "GEORGE P HASSETT DR"}}

    async def lookup(rows):
        def mock(request):
            clause = request.url.params["where"]
            assert "CITY = 'MEDFORD'" in clause and "GEORGE P HASSETT DR" in clause
            return httpx.Response(200, json={**proj, "features": rows})
        async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as c:
            return await local.medford_parcel(c, "85 George P Hassett Drive, Medford, MA")

    assert local.medford_street("85 George P Hassett Dr, Medford, MA 02155")
    assert local.medford_street("85 George P Hassett Dr, Boston, MA") is None
    result = asyncio.run(lookup([chosen]))
    assert result[0]["parcel_number"] == "M-09-13"
    assert asyncio.run(lookup([chosen, chosen])) is None
    assert not med.parcel_ids("M-09-1400-1402", "F_762481_2977345")
