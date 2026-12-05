import asyncio
import json
from pathlib import Path

import httpx
import pytest
from shapely.geometry import box

import lynn_zoning as lynn
import municipal_zoning as municipal
from research_pipeline import public_report

P = {"type":"FEE", "parcel_number":"081-580-041", "full_number":"081-580-041",
     "loc_id":"M_246110_912634", "assessor_site_address":"106 BROAD ST"}
G = {"rings":[list(box(0,0,100,100).exterior.coords)]}
BASE = {"PROP_ID":P["parcel_number"], "LOC_ID":P["loc_id"], "ZONE":"CB"}


def screen(rows, geometry=None):
    async def run():
        def handler(request):
            assert str(request.url).startswith(lynn.SOURCE + "/query")
            assert request.url.params["where"] == "PROP_ID = '081-580-041' OR LOC_ID = 'M_246110_912634'"
            return httpx.Response(200,json={"features":rows,"spatialReference":{"wkid":3857}})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            polygon = municipal.to_ground(geometry or box(0,0,100,100),42.47)
            return await lynn.screen(c,polygon,42.47,P,municipal.esri_polygon)
    return asyncio.run(run())


def public(detail, code=None, name=None, overlap=100):
    hits = [{"code":code,"name":name,"parcel_overlap_pct":overlap}] if code else []
    zoning = {"district":detail["district"],"source_url":lynn.SOURCE,
              "match_method":"At least 98% selected-parcel polygon coverage"}
    return public_report({"municipality_match":{"municipality":"Lynn"},"parcel":P,
                          "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
                          "zoning":zoning,"lynn_map":detail,
                          "multifamily_screen":{"source_url":municipal.ATLAS_SOURCE,
                                                 "status":"Mapped Section 3A district intersection" if hits else "No district matched in the published state atlas",
                                                 "districts":hits}})


def test_public_two_maps_separate():
    mapped=screen([{"attributes":BASE,"geometry":G}])
    assert mapped["state"]=="matched"
    assert mapped["raw_district"]=="CB" and mapped["district"]=="BC"
    aligned=public(mapped,"163CBD","CBD")
    assert aligned["mapped_zoning"]["district"]=="BC" and not aligned["ready"]
    z=aligned["zoning_feasibility"]
    assert not z["conditional_paths"]
    assert "150 sq ft" in str(z) and "100 sq ft" in str(z) and "upper stories" in str(z)
    assert "does not add an overlay" in str(z)
    conflict=public(mapped,"163R5","R5")["zoning_feasibility"]
    assert "does not match" in str(conflict) and "150 sq ft" not in str(conflict)
    assert conflict["base_district"]=="BC" and not conflict["conditional_paths"]
    malformed=public(mapped,"163R5","R4")["zoning_feasibility"]
    assert malformed["geographic_layer_checks"][-1]["status"]=="unavailable"
    missing=public({**mapped,"source_url":"https://example.org/"})
    assert not missing.get("mapped_zoning") and not missing["zoning_feasibility"]["base_district"]


@pytest.mark.parametrize("raw,expected",[("CB","BC"),("LI","IL"),("HI","IH"),("RTOD","RT"),("R3","R3"),("R5",None),("CBD",None)])
def test_only_published_crosswalk(raw,expected):
    assert screen([{"attributes":{**BASE,"ZONE":raw},"geometry":G}])["district"]==expected


def test_exact_ids_unique_reciprocal():
    primary={"attributes":BASE,"geometry":G}
    for bad in ([],[primary,primary],
                [{"attributes":{**BASE,"PROP_ID":P["parcel_number"]+"-001"},"geometry":G}],
                [{"attributes":{**BASE,"LOC_ID":"M_111111_222222"},"geometry":G}]):
        assert screen(bad)["district"] is None
    assert screen([primary],box(0,0,96,100))["district"] is None
    assert screen([primary],box(0,0,103,100))["district"] is None
    assert screen([primary],box(0,0,99,100))["district"]=="BC"
    assert set(lynn.local_shapes()) == {"9","10"}


def test_duplicate_and_wrong_civic_withheld():
    attrs={"CITY":"LYNN","ADDR_NUM":"106","FULL_STR":"BROAD ST","SITE_ADDR":"106 BROAD ST",
           "MAP_PAR_ID":P["parcel_number"],"LOC_ID":P["loc_id"],"POLY_TYPE":"FEE"}
    # Published coordinates of the exact 106 Broad City parcel.
    g={"rings":[list(box(-7896292,5230980,-7896280,5231000).exterior.coords)]}
    row={"attributes":attrs,"geometry":g}
    async def look(rows,address):
        async with httpx.AsyncClient(transport=httpx.MockTransport(
                lambda _:httpx.Response(200,json={"features":rows,"spatialReference":{"wkid":3857}}))) as c:
            return await municipal.lynn_parcel(c,address+", Lynn, MA")
    assert asyncio.run(look([row],"106 Broad St"))[0]["parcel_number"]==P["parcel_number"]
    for address in ("106 Broad Ave","106 Broad St Unit 2","106A Broad St","104-106 Broad St"):
        assert asyncio.run(look([row],address)) is None
    assert asyncio.run(look([row,row],"106 Broad St")) is None


def test_authentic_frontage_controls():
    path=Path(__file__).parent/"fixtures"/"lynn_frontage_controls.json"
    for case in json.loads(path.read_text()):
        rows=lynn.local_layers(municipal.esri_polygon(case["geometry"]))
        assert [row["status"]=="mapped_intersections" for row in rows] == case["hits"]
