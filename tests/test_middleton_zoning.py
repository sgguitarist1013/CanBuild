import asyncio

import httpx
import pytest
from shapely.geometry import box

import middleton_zoning as town
import municipal_zoning as mun
from research_pipeline import public_report

PARCEL={"type":"FEE","parcel_number":"0009-0000-0059","full_number":"0009-0000-0059",
        "loc_id":"F_776888_3051700","assessor_site_address":"319 NORTH MAIN ST"}


def layer(geom, attrs):
    return {"attributes":attrs,"geometry":{"rings":[list(geom.exterior.coords)]}}


def test_historical_refs_fail_closed_on_split_or_unknown_base():
    assert town.shapes().keys()==town.BASE|{"watershed"}
    assert mun.coverage("Middleton")["historical_zoning_only"]
    assert not mun.coverage("Middleton")["base_zoning_connected"]
    lot=box(0,0,100,100)
    data={k:box(200,200,300,300) for k in town.BASE|{"watershed"}}
    data["B"]=box(0,0,66,100)
    data["M1"]=box(66,0,100,100)
    data["watershed"]=box(0,0,22,100)
    district,codes,water=town.historical(lot,data)
    assert district is None and codes==["B","M1"]
    assert water["mapped_overlays"][0]["parcel_overlap_pct"]==22
    assert water["mapped_overlays"][0]["intersection"]=="part"
    data["B"]=box(0,0,100,100)
    data["M1"]=box(200,200,300,300)
    assert town.historical(lot,data)[0]=="B"


@pytest.mark.parametrize("flood,attrs,name",[
    (False,{"ZII_NUM":582},"MassDEP Zone II"),
    (True,{"FLD_ZONE":"AE","SFHA_TF":"T"},"FEMA Zone AE"),
])
def test_live_layer_unions_valid_shapes_and_keeps_outage_separate(flood,attrs,name):
    p=box(0,0,40,20)
    rows=[layer(box(0,0,15,20),attrs),layer(box(5,0,20,20),attrs)]
    f=lambda rows,error=None:town.live(p,rows,error,mun.esri_polygon,flood=flood)
    r=f(rows)
    assert r["status"]=="mapped_intersections"
    assert r["mapped_overlays"][0]["name"]==name
    assert r["mapped_overlays"][0]["parcel_overlap_pct"]==50
    assert f([])["status"]=="none_in_this_layer"
    assert f([],"timeout")["status"]=="unavailable"
    assert f([layer(p,{})])["status"]=="unavailable"
    assert f([{"attributes":attrs,"geometry":{"rings":[]}}])["status"]=="unavailable"


def test_public_separates_rules_and_pending_notice_from_entitlement():
    layers=[town.layer(name,source,"scope",[town.hit(name,pct,"conditional")])
            for name,source,pct in [("Watershed",town.MAP,.22),("Groundwater",town.DEP_SOURCE,1),("FEMA",town.FEMA_SOURCE,.45)]]
    raw={"municipality_match":{"municipality":"Middleton"},
         "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
         "parcel":PARCEL,"zoning":{"district":"M1","source_url":town.MAP,
                                 "match_method":"At least 98% selected-parcel polygon coverage"},
         "middleton_map":{"source_url":town.MAP,"district":"M1","map_available":True,"layers":layers}}
    p=public_report(raw)
    assert not p["ready"] and "mapped_zoning" not in p
    z=p["zoning_feasibility"]
    refs=str(z["middleton_references"])
    assert z["base_district"] is None and z["conditional_paths"]==[]
    assert "May 2016" in refs and "January 2023" in refs
    assert "only part" in refs and "40,000" not in refs
    assert "greater of 15%" in refs and "July 8, 2025" in refs
    assert "does not establish the decision" in refs
    other=public_report({**raw,"parcel":{**PARCEL,"loc_id":"F_777023_3051977"}})
    assert "October 22" not in str(other["zoning_feasibility"])
    bad=public_report({**raw,"middleton_map":{**raw["middleton_map"],"source_url":"https://example.com"}})
    assert bad.get("zoning_feasibility") is None


def test_middleton_same_civic_does_not_alias_condo_or_suffixed_lots():
    attrs={"CITY":"MIDDLETON","ADDR_NUM":"225","FULL_STR":"MAPLE ST","SITE_ADDR":"225 MAPLE ST",
           "MAP_PAR_ID":"0019-0000-0011 A","LOC_ID":"F_792638_3042473","POLY_TYPE":"FEE"}
    # Use local geographic coordinates for the exact parcel sanity guard.
    import math
    x=math.radians(-71.013)*6378137
    y=math.asinh(math.tan(math.radians(42.61)))*6378137
    r=layer(box(x,y,x+30,y+30),attrs)
    async def get(addr,rows):
        limits={"features":rows,"spatialReference":{"wkid":3857}}
        async with httpx.AsyncClient(transport=httpx.MockTransport(
                lambda _:httpx.Response(200,json=limits))) as c:
            return await mun.middleton_parcel(c,addr+", Middleton, MA")
    assert asyncio.run(get("225 Maple St",[r]))[0]["parcel_number"]==attrs["MAP_PAR_ID"]
    assert asyncio.run(get("225 Maple Ave",[r])) is None
    assert asyncio.run(get("225A Maple St",[r])) is None
    assert asyncio.run(get("225 Maple St Unit A",[r])) is None
    assert asyncio.run(get("225 Maple St",[r,r])) is None
    assert asyncio.run(get("225 Maple St",[dict(r,attributes={**attrs,"SITE_ADDR":"225 MAPLE ST 1"})])) is None
