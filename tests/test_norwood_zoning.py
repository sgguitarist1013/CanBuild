import asyncio
import math

import httpx
import pytest
from shapely.geometry import box

import norwood_zoning as town
from municipal_zoning import ATLAS_SOURCE, norwood_lookup, coverage, to_ground
from research_pipeline import public_report

ADDRESS = {"type":"FEE","parcel_number":"4_1_1","full_number":"4_1_1","loc_id":"M_224864_882128",
           "assessor_site_address":"129 GUILD ST"}


def result(*, local=None, atlas=None, district="M", fee=True, site=None):
    atlas = [{"code":"220NC","name":"Norwood Central","parcel_overlap_pct":98.68}] if atlas is None else atlas
    return public_report({
        "municipality_match":{"municipality":"Norwood"},
        "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
        "parcel":{**ADDRESS,**(site or {})},
        "zoning":{"district":district,"source_url":town.SOURCE,"match_method":"At least 98% selected-parcel polygon coverage"},
        "norwood_map":{"district":district,"source_url":town.SOURCE,"fee_matched":fee,
                       "state":"matched" if district else "split_or_unmatched",
                       "overlays":{"NC":1.0,"GSSGOD":1.0} if local is None else local},
        "multifamily_screen":{"source_url":ATLAS_SOURCE,"status":"Mapped Section 3A district intersection","districts":atlas},
    })


def test_40r_and_section_3a_stay_separate():
    r = result()
    assert coverage("Norwood")["base_map_status"] == "municipal_snapshot"
    assert r["mapped_zoning"]["district"] == "M" and not r["ready"]
    z = r["zoning_feasibility"]
    assert {x["name"] for x in z["geographic_overlay_check"]["mapped_overlays"]} == {
        "Guild Street Smart Growth Overlay District","Norwood Central"}
    screen, = z["conditional_paths"]
    assert "Norwood Central" in screen["name"] and "at 40 ft" in screen["summary"]
    assert "No unit yield" in screen["summary"]
    assert any("§7.4" in x["summary"] for x in z["norwood_references"])


@pytest.mark.parametrize("local, rows",[
    ({},[("220NC",3.88)]),
    ({"NC":.97},[("220NC",100)]),
    ({"NC":1},[("220ND",100)]),
    ({"NC":1},[("220NC",100),("220ND",3)]),
    ({"NC":True},[("220NC",100)]),
])
def test_mismatch_does_not_publish_parcel_wide_rules(local,rows):
    r = result(local=local,atlas=[{"code":c,"name":"Subdistrict","parcel_overlap_pct":p} for c,p in rows])
    z = r["zoning_feasibility"]
    assert not z["conditional_paths"]
    assert any("Do not apply" in x["summary"] for x in z["norwood_references"])


def test_spco_is_never_base_even_with_raw_base_flag():
    g=box(0,0,100,100)
    rows=[({"Name":"SPCO","Type":0},g,g.area)]*2
    review=town.map_review(rows,g)
    assert review["district"] is None and review["overlays"]=={"SPCO":1}
    z=result(local=review["overlays"],district="SPCO",atlas=[])
    assert "mapped_zoning" not in z
    assert z["zoning_feasibility"]["norwood_references"][0]["source_url"]==town.SPACE_CODE
    assert town.map_review([({"Name":"Unexpected","Type":2},g,g.area)],g)["overlays"] is None
    assert town.map_review([({"Name":"M","Type":0},g,g.area),
                            ({"Name":"G","Type":0},box(0,0,1,100),100)],g)["district"] is None
    assert town.town_id("4||2|A|6|||") == "4_2_A_6"
    assert town.town_id("4_2_A_6") is None


@pytest.mark.parametrize("civic,parcel_ref,geometry_offset",[
    ("129-131 GUILD ST","4-1-1",0), ("129 GUILD ST","4-1-2",0), ("129 GUILD ST","4-1-1",3),
])
def test_dual_town_fee_requires_matching_address_reference_and_geometry(civic,parcel_ref,geometry_offset):
    lon,lat=-71.2,42.19
    x,y=6378137*math.radians(lon),6378137*math.asinh(math.tan(math.radians(lat)))
    loc=ADDRESS["loc_id"]
    def geom(offset):
        return {"rings":[[[x+offset,y],[x+offset,y+40],[x+40+offset,y+40],[x+40+offset,y],[x+offset,y]]]}
    def respond(request):
        url=str(request.url)
        if url.startswith(town.PARCEL):
            attrs={"MA_Map_Par_ID":"4||1||1|||","MA_Loc_ID":loc,"Full_Num":loc,"Parcel_Num":"4-1-1","Type":"PARCEL"}
            g=geom(0)
        elif url.startswith(town.ADDRESS):
            attrs={"PropertyAddress":civic,"GisFullNumber":loc,"ParcelNumber":parcel_ref}
            g=geom(geometry_offset)
        else:
            pytest.fail("Zoning request must not run before Town fee and civic agreement")
        return httpx.Response(200,json={"spatialReference":{"wkid":3857},"features":[{"attributes":attrs,"geometry":g}]})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as c:
            return await norwood_lookup(c,to_ground(box(x,y,x+40,y+40),lat),lat,ADDRESS)
    r=asyncio.run(run())
    assert not r["norwood_map"]["fee_matched"] and r["zoning"] is None
