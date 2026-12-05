import asyncio
import math

import httpx
import pytest

import grafton_zoning as town
from municipal_zoning import ATLAS_SOURCE, coverage, grafton_parcel, grafton_street
from research_pipeline import public_report

PINE = {"type":"FEE","parcel_number":"005.0-0000-0005.0","full_number":"005.0-0000-0005.0",
        "loc_id":"F_606406_2915964","assessor_site_address":"8 PINE STREET"}
MILL = {"type":"FEE","parcel_number":"005.0-0000-0001.H","full_number":"005.0-0000-0001.H",
        "loc_id":"F_605498_2915352","assessor_site_address":"5 MILLENNIUM DRIVE"}
NEIGHBOR = {"type":"FEE","parcel_number":"005.0-0000-0001.I","full_number":"005.0-0000-0001.I",
            "loc_id":"F_605225_2914706","assessor_site_address":"9 MILLENNIUM DRIVE"}


def report(p=PINE, code="110M1_NGTVA", share=99.3):
    return public_report({"municipality_match":{"municipality":"Grafton"},"parcel":p,
                          "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
                          "multifamily_screen":{"source_url":ATLAS_SOURCE,"status":"Mapped Section 3A district intersection",
                                                "districts":[{"code":code,"name":"State MCMOD area","parcel_overlap_pct":share}]},
                          "zoning":{"district":"VMU","source_url":town.MAP,
                                    "match_method":"At least 98% selected-parcel polygon coverage"}})


def read(p=PINE, code="110M1_NGTVA", share=99.3):
    r=report(p,code,share)
    assert not r["ready"] and "mapped_zoning" not in r
    return r["zoning_feasibility"]


def test_8_pine_dates_are_case_context_not_existing_occupancy_or_capacity():
    assert coverage("Grafton")["base_map_status"] == "not_connected"
    z=read()
    assert z["base_district"] is None and z["base_concept"] is None and not z["conditional_paths"]
    rec,=[r for r in z["grafton_references"] if r["source_url"] == town.PINE_EXTENSION]
    assert "June 9, 2027" in rec["summary"] and "July 9, 2029" in rec["summary"]
    assert "not actual construction, occupancy" in rec["summary"]


def test_5_millennium_project_is_distinct_from_9_millennium_context():
    main=read(MILL,"110M4_NGTVB",98.4)["grafton_references"]
    doc,=[p for p in main if p["source_url"]==town.MILLENNIUM]
    assert "233-rental plan" in doc["summary"] and "47 affordable" in doc["summary"]
    others=read(NEIGHBOR,"110M4_NGTVB",.2)["grafton_references"]
    assert not any("233" in x["summary"] or "Chapter 40R PA" in x["title"] for x in others)
    assert any("remaining 9 Millennium" in x["summary"] for x in others)


@pytest.mark.parametrize("code",town.DISTRICTS)
def test_south_grafton_affordability_is_never_applied_across_the_other_four_areas(code):
    z=read(code=code)
    assert z["conditional_paths"] == []
    assert any("25% rental" in x["summary"] for x in z["grafton_references"]) == (code=="110M2_VMUSG")


def test_wrong_address_or_small_hit_never_copies_approval_or_affordability():
    z=read({**PINE,"assessor_site_address":"10 PINE STREET"},"110M2_VMUSG",1.2)
    assert [x["title"] for x in z["grafton_references"]] == ["MCMOD 2 · South Grafton Village Mixed Use: small State map overlap"]
    assert not report({**PINE,"full_number":"005.0-0000-0005.A"}).get("zoning_feasibility",{}).get("grafton_references")


def test_exact_postal_alias_demands_unique_fee_and_exact_address():
    lon,lat=-71.713,42.235
    x,y=6378137*math.radians(lon),6378137*math.asinh(math.tan(math.radians(lat)))
    def row(address):
        return {"attributes":{"ADDR_NUM":"8","CITY":"GRAFTON","FULL_STR":"PINE STREET","SITE_ADDR":address,"POLY_TYPE":"FEE",
                              "MAP_PAR_ID":PINE["parcel_number"],"LOC_ID":PINE["loc_id"]},
                "geometry":{"rings":[[[x,y],[x,y+30],[x+30,y+30],[x+30,y],[x,y]]]}}
    def run(features):
        def respond(req):
            assert "CITY = 'GRAFTON'" in req.url.params["where"]
            return httpx.Response(200,json={"features":features,"spatialReference":{"wkid":3857}})
        async def query():
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as c:
                return await grafton_parcel(c,"8 Pine Street, North Grafton MA 01536")
        return asyncio.run(query())
    assert grafton_street("8 Pine Street, North Grafton MA 01536") == "8 Pine Street"
    assert grafton_street("8 Pine Street, Grafton NH") is None
    assert run([row("8 PINE STREET")])[0]["parcel_number"]==PINE["parcel_number"]
    assert run([row("8-10 PINE STREET")]) is None
    assert run([row("8 PINE STREET")]*2) is None
