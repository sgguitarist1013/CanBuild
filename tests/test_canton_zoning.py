import asyncio
import math

import httpx
import pytest
from shapely.geometry import box

import canton_zoning as town
from municipal_zoning import ATLAS_SOURCE, canton_lookup, coverage, to_ground
from research_pipeline import public_report

VERIFICATION = "MassGIS address-verified parcel record; not a legal survey"
SITE = {"type":"FEE","parcel_number":"27_7_0","full_number":"27_7_0",
        "loc_id":"F_750998_2882897","assessor_site_address":"16 LINCOLN ST","gis_area_sqft_approx":30014}


def fixture(*, overlays=None, state=100, code="50-CJOD1", fee=True, fields=None, map_source=town.SOURCE):
    overlays = {town.JUNCTION:1, town.GROUND:.31, town.ZONE_II:.61} if overlays is None else overlays
    return public_report({
        "address":"16 Lincoln St, Canton, MA", "municipality_match":{"municipality":"Canton"},
        "verification":{"parcel":VERIFICATION}, "parcel":{**SITE,**(fields or {})},
        "canton_map":{"state":"matched","fee_matched":fee,"source_url":map_source,"district":"GR","overlays":overlays},
        "zoning":{"source_url":town.SOURCE,"district":"GR","match_method":"At least 98% selected-parcel polygon coverage"},
        "multifamily_screen":{"source_url":ATLAS_SOURCE,"status":"Mapped Section 3A district intersection",
                              "districts":[{"code":code,"name":"Canton Junction Overlay District 1","parcel_overlap_pct":state}]},
    })


def test_mapped_overlay_is_elective_and_groundwater_substance_remains():
    r = fixture()
    assert not r["ready"] and r["mapped_zoning"]["district"] == "GR"
    assert coverage("Canton")["base_map_status"] == "municipal_snapshot"
    z = r["zoning_feasibility"]
    screen, = z["conditional_paths"]
    assert "minimum (not maximum)" in screen["summary"] and "below one acre" in screen["summary"]
    assert "unit count" in screen["summary"] and screen["status"] == "requires_review"
    assert any("substantive groundwater" in x["summary"] for x in z["canton_references"])
    water = z["geographic_layer_checks"][1:3]
    assert [x["mapped_overlays"][0]["name"] for x in water] == [town.GROUND,town.ZONE_II]


@pytest.mark.parametrize("overlays,state,code",[
    ({town.JUNCTION:.9603},100,"50-CJOD2"),
    ({town.JUNCTION:1},97.99,"50-CJOD1"),
    ({town.JUNCTION:1},100,"50-CJOD99"),
    ({town.JUNCTION:True},100,"50-CJOD1"),
    ({},100,"50-CJOD2"),
])
def test_partial_or_unsupported_overlay_never_activates_parcel_wide_screen(overlays,state,code):
    z = fixture(overlays=overlays,state=state,code=code)["zoning_feasibility"]
    assert not z["conditional_paths"]
    assert any("Do not assume" in x["summary"] for x in z["canton_references"])


def test_rejects_unverified_map_or_non_fee_identity():
    for r in (fixture(fee=False), fixture(map_source=town.OVERLAY), fixture(fields={"type":"ROW"}),
              fixture(fields={"full_number":"27_8_0"})):
        assert "mapped_zoning" not in r
        assert not r.get("zoning_feasibility",{}).get("conditional_paths")


def test_unique_full_base_and_union_of_overlay_shapes():
    g = box(0,0,100,100)
    z = lambda code, b: ({"ZONE_":code},b,b.area)
    o = lambda name, b: ({"OVERLAY_ZONE":name},b,b.area)
    overlaps = [o(town.JUNCTION+" ",box(0,0,50,100))]*2
    report = town.map_review([z("GR",g)], overlaps, g)
    assert report["district"] == "GR" and report["overlays"] == {town.JUNCTION:.5}
    assert town.map_review([z("GR",box(0,0,97.99,100))],overlaps,g)["district"] is None
    assert town.map_review([z("GR",g),z("CB",box(99.55,0,100,100)),z("I",box(0,0,.3,100))],overlaps,g)["district"] is None
    assert town.map_review([z("GR",g)],[o("Unexpected",g)],g)["overlays"] is None


@pytest.mark.parametrize("attrs,offset", [
    ({"ADDRESS":"16-18 LINCOLN ST"},0),
    ({"POLY_TYPE":"ROW"},0),
    ({"Full_Num":"F_750999_2882897"},0),
    ({},3),
])
def test_does_not_fetch_zoning_if_town_fee_differs(attrs,offset):
    lat,lon=42.15,-71.15
    x,y=6378137*math.radians(lon),6378137*math.asinh(math.tan(math.radians(lat)))
    b=to_ground(box(x,y,x+40,y+40),lat)
    def ring():
        return [[[x+offset,y],[x+offset,y+40],[x+40+offset,y+40],[x+40+offset,y],[x+offset,y]]]
    def respond(request):
        assert str(request.url).startswith(town.PARCEL)
        return httpx.Response(200,json={"spatialReference":{"wkid":3857},"features":[{"attributes":{
            "LOC_ID":SITE["loc_id"],"MAP_PAR_ID":SITE["parcel_number"],"Full_Num":SITE["loc_id"],"POLY_TYPE":"FEE",
            "ADDRESS":SITE["assessor_site_address"],**attrs},"geometry":{"rings":ring()}}]})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as c:
            return await canton_lookup(c,b,lat,SITE)
    r = asyncio.run(run())
    assert not r["canton_map"]["fee_matched"] and r["zoning"] is None
