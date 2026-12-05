import asyncio
import math

import httpx
import pytest
from shapely.geometry import box

import weymouth_zoning as town
from municipal_zoning import ATLAS_SOURCE, coverage, weymouth_parcel
from research_pipeline import public_report

VERIFY = "MassGIS address-verified parcel record; not a legal survey"
SITE = {"type": "FEE", "parcel_number": "306-11", "full_number": "306-11",
        "loc_id": "F_812142_2903849", "assessor_site_address": "1409 COMMERCIAL ST"}


def report(*, fields=None, ref=None, code="336JSOD", pct=98.3, match=VERIFY):
    p = {**SITE, **(fields or {})}
    return public_report({"address": "1409 Commercial St, Weymouth, MA",
        "municipality_match":{"municipality":"Weymouth"}, "verification":{"parcel":match}, "parcel":p,
        "zoning":{"district":"B-2", "historical_reference":True, "map_feed":"historical_municipal_geopdf",
                  "source_url":town.MAP_URL},
        "weymouth_layers":{"source_url":town.MAP_URL, "map_date":"2022-03-03", "overlaps_pct":{"watershed":100},
                           "parcel_number":SITE["parcel_number"], "loc_id":SITE["loc_id"], **(ref or {})},
        "multifamily_screen":{"source_url":ATLAS_SOURCE, "status":"Mapped Section 3A district intersection",
                              "districts":[{"code":code, "name":"Mapped overlay", "parcel_overlap_pct":pct}]}})


def test_exact_case_and_state_conflict_separate_from_dated_map():
    r = report()
    z = r["zoning_feasibility"]
    assert not r["ready"] and "mapped_zoning" not in r
    assert r["historical_zoning_reference"]["map_date"] == "March 3, 2022"
    assert r["historical_zoning_reference"]["district_name"] == "General Business (B-2)"
    assert z["base_district"] is z["base_concept"] is None and z["conditional_paths"] == []
    assert z["geographic_overlay_check"]["status"] == "unavailable"
    assert z["geographic_layer_checks"][2]["mapped_overlays"][0]["name"] == "Watershed Protection District"
    state, case = z["weymouth_references"]
    assert "51%" in state["summary"] and "Do not assume" in state["summary"]
    assert case["source_url"] == town.CASE_URL and "not been verified" in case["summary"]
    assert coverage("Weymouth")["base_map_status"] == "historical_reference"


@pytest.mark.parametrize("fields", [{"assessor_site_address":"1404 COMMERCIAL ST"},
                                    {"full_number":"306-12"}, {"loc_id":"F_812142_2903848"}])
def test_case_stays_on_exact_fee_record(fields):
    z = report(fields=fields)["zoning_feasibility"]
    assert all(ref["source_url"] != town.CASE_URL for ref in z.get("weymouth_references", []))


def test_unmatched_local_reference_and_unrelated_state_code_do_not_leak():
    r = report(ref={"parcel_number":"306-12"}, code="999JSOD")
    z = r["zoning_feasibility"]
    assert [ref["source_url"] for ref in z["weymouth_references"]] == [town.CASE_URL]
    assert len(z["geographic_layer_checks"]) == 2
    assert not report(match="unverified").get("historical_zoning_reference")
    state = report(code="336MUDD")["zoning_feasibility"]["weymouth_references"][0]
    assert "district-wide" in state["summary"] and "not a parcel yield" in state["summary"]
    assert all(ref["source_url"] != town.LETTER for ref in
               report(pct=1)["zoning_feasibility"]["weymouth_references"])


def test_historic_base_requires_single_covered_polygon(monkeypatch):
    base,layers = town._snapshot()
    assert set(base) == set(town.DISTRICTS) and "R-1" not in base
    assert set(layers) == set(town.LAYERS)
    lat = 42.20
    factor = 3.280839895 * math.cos(math.radians(lat))
    parcel = box(0, 0, 100*factor, 100*factor)
    for polys, expected in (
        ({"B-2":box(0,0,99,100)}, "B-2"),
        ({"B-2":box(0,0,97.99,100)}, None),
        ({"B-2":box(0,0,99,100), "B-1":box(99.1,0,100,100)}, None),
        ({},None),
    ):
        monkeypatch.setattr(town, "_snapshot", lambda: (polys, {"watershed": box(0,0,100,100)}))
        zone,_,review = town.lookup_reference(parcel,lat,SITE)
        assert (zone or {}).get("district") == expected
        assert review["overlaps_pct"]["watershed"] == pytest.approx(100)


def test_exact_civic_requires_address_and_unique_fee():
    x = 6378137*math.radians(-70.96)
    y = 6378137*math.asinh(math.tan(math.radians(42.23)))
    def row(site):
        return {"attributes":{"MAP_PAR_ID":"306-11","LOC_ID":SITE["loc_id"],"POLY_TYPE":"FEE","ADDR_NUM":"1409",
                              "FULL_STR":"COMMERCIAL ST","SITE_ADDR":site,"CITY":"WEYMOUTH","FY":2026},
                "geometry":{"rings":[[[x,y],[x,y+20],[x+20,y+20],[x+20,y],[x,y]]]}}
    async def run(features):
        def respond(req):
            assert "CITY = 'WEYMOUTH'" in req.url.params["where"]
            return httpx.Response(200, json={"features":features,"spatialReference":{"wkid":3857}})
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            return await weymouth_parcel(client,"1409 Commercial Street, Weymouth, MA 02189")
    assert asyncio.run(run([row("1409 COMMERCIAL ST")]))[0]["parcel_number"] == "306-11"
    assert asyncio.run(run([row("1409-1411 COMMERCIAL ST")])) is None
    assert asyncio.run(run([row("1409 COMMERCIAL ST")]*2)) is None
