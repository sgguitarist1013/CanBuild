import asyncio
import math
import httpx
import pytest
from shapely.geometry import box

import barnstable_zoning as town
from municipal_zoning import barnstable_parcel, barnstable_lookup, coverage, to_ground
from research_pipeline import public_report

SITE={"type":"FEE","parcel_number":"022_011","full_number":"022_011","loc_id":"F_944949_2692028",
      "assessor_site_address":"350 MAIN STREET (COTUIT), COTUIT"}
LOCAL={"MAPPAR":"022011","PARCEL_ID":"022011","LOC_ID":SITE["loc_id"],"SITE_ADDR":"350 MAIN STREET (COTUIT)",
       "ADDR_NUM":"350","GIS_VILLAGE":"CT","GIS_ZONING":"RF","GIS_ZONING_SPLIT":None}


def fixture(review):
    return public_report({"municipality_match":{"municipality":"Barnstable"},"parcel":SITE,
        "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},"barnstable_map":review,
        "zoning":{"district":review.get("district"),"source_url":town.SOURCE,
                  "match_method":"At least 98% selected-parcel polygon coverage"}})


def test_zoning_polygon_and_separate_flag_must_agree():
    g=box(0,0,100,100)
    base=[({"ZONING_DISTRICT":"DMS"},g,g.area)]
    rv=town.map_review(base,{"resource":[],"water":[]},g,{**LOCAL,"GIS_ZONING":"HVB"})
    r=fixture(rv)
    assert not r["ready"] and "mapped_zoning" not in r
    z=r["zoning_feasibility"]
    assert z["base_district"] is None and z["conditional_paths"]==[]
    assert "polygon shows DMS" in z["barnstable_references"][0]["summary"]
    assert "flag is HVB" in z["barnstable_references"][0]["summary"]
    r=fixture(town.map_review(base,{"resource":[],"water":[]},g,{**LOCAL,"GIS_ZONING":"DMS"}))
    assert r["mapped_zoning"]["district"]=="DMS"
    assert "December 17, 2026" in r["zoning_feasibility"]["barnstable_references"][-1]["summary"]
    assert coverage("Barnstable")["base_map_status"]=="municipal_snapshot"


def test_resource_and_water_are_separate_and_duplicate_fragments_dissolve():
    g=box(0,0,100,100)
    water=[({"district_type":"WP"},box(0,0,40,100),4000)]*2+[({"district_type":"GP"},box(40,0,100,100),6000)]
    mapped=town.map_review([({"ZONING_DISTRICT":"RF"},g,g.area)],
                          {"resource":[({"district_name":"RPOD   "},g,g.area)],"water":water},g,LOCAL)
    assert mapped["layers"]=={"resource":{"RPOD":1},"water":{"WP":.4,"GP":.6}}
    found=fixture(mapped)["zoning_feasibility"]["geographic_layer_checks"]
    assert [o["intersection"] for o in found[1]["mapped_overlays"]]==["part","part"]
    assert "Aquifer Protection" in found[1]["scope_note"]


def test_exact_village_civic_identity_excludes_street_ranges_and_unknown_tags():
    attrs={"ADDR_NUM":"350","CITY":"BARNSTABLE","SITE_ADDR":SITE["assessor_site_address"]}
    assert town.state_match(attrs,"350 Main St, Cotuit, MA")
    assert not town.state_match(attrs,"350 Main St, Osterville, MA")
    assert not town.state_match({**attrs,"SITE_ADDR":"350 MAIN STREET (OST.), COTUIT"},"350 Main St, Cotuit, MA")
    assert not town.state_match({**attrs,"SITE_ADDR":"350-360 MAIN STREET (COTUIT), COTUIT"},"350 Main St, Cotuit, MA")
    assert not town.state_match({**attrs,"SITE_ADDR":"350 MAIN STREET (REAR), COTUIT"},"350 Main St, Cotuit, MA")
    assert town.town_match(LOCAL,SITE)
    assert not town.town_match({**LOCAL,"GIS_VILLAGE":"OS"},SITE)
    assert not town.town_match({**LOCAL,"MAPPAR":"022012"},SITE)


def test_villages_disambiguate_same_main_street_but_generic_town_does_not():
    lon,lat=-70.42,41.62
    x,y=6378137*math.radians(lon),6378137*math.asinh(math.tan(math.radians(lat)))
    def row(lot,loc,address):
        return {"attributes":{"MAP_PAR_ID":lot,"LOC_ID":loc,"SITE_ADDR":address,"POLY_TYPE":"FEE","CITY":"BARNSTABLE","ADDR_NUM":"350"},
                "geometry":{"rings":[[[x,y],[x,y+40],[x+40,y+40],[x+40,y],[x,y]]]}}
    rows=[row(SITE["parcel_number"],SITE["loc_id"],SITE["assessor_site_address"]),
          row("165_029","F_964996_2693331","350 MAIN STREET (OST.), OSTERVILLE")]
    def respond(req):
        assert "CITY = 'BARNSTABLE'" in req.url.params["where"]
        assert "'MAIN STREET (OST.)'" in req.url.params["where"]
        return httpx.Response(200,json={"spatialReference":{"wkid":3857},"features":rows})
    async def run(address):
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as c:
            return await barnstable_parcel(c,address)
    assert asyncio.run(run("350 Main St, Cotuit, MA"))[0]["parcel_number"]=="022_011"
    assert asyncio.run(run("350 Main St, Osterville, MA"))[0]["parcel_number"]=="165_029"
    assert asyncio.run(run("350 Main St, Barnstable, MA")) is None


@pytest.mark.parametrize("offset,attrs",[(3,{}),(0,{"GIS_VILLAGE":"OS"}),(0,{"PARCEL_ID":"022012"})])
def test_town_identity_and_symmetric_geometry_precede_zoning(offset,attrs):
    lon,lat=-70.42,41.62
    x,y=6378137*math.radians(lon),6378137*math.asinh(math.tan(math.radians(lat)))
    def respond(req):
        assert str(req.url).startswith(town.PARCEL)
        rings=[[[x+offset,y],[x+offset,y+40],[x+40+offset,y+40],[x+40+offset,y],[x+offset,y]]]
        return httpx.Response(200,json={"spatialReference":{"wkid":3857},
            "features":[{"attributes":{**LOCAL,**attrs},"geometry":{"rings":rings}}]})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as c:
            return await barnstable_lookup(c,to_ground(box(x,y,x+40,y+40),lat),lat,SITE)
    result=asyncio.run(run())
    assert result["zoning"] is None and not result["barnstable_map"]["fee_matched"]
