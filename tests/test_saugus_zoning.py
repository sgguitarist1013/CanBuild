import asyncio

import httpx
from shapely.geometry import box

import municipal_zoning as municipal
import saugus_zoning as town
from research_pipeline import public_report

BASE = {"parcel_number": "011.D-0002-0011.0", "full_number": "011.D-0002-0011.0",
        "type": "FEE", "loc_id": "F_784690_2997831", "assessor_site_address": "748 BROADWAY"}


def atlas(key,pct):
    return {"code":"262_MCMOD-"+key,"name":"MBTA Communities Multi-family Overlay District - "+key,
            "parcel_overlap_pct":pct}


def public(p=BASE, hits=None, mapped=None):
    zoning = {"district":"B-2","source_url":town.SOURCE,
              "match_method":"At least 98% selected-parcel polygon coverage"}
    atlas_data = {"source_url":municipal.ATLAS_SOURCE,
                  "status":"Mapped Section 3A district intersection" if hits else "No district matched in the published state atlas",
                  "districts":hits or []}
    return public_report({"municipality_match":{"municipality":"Saugus"},
                          "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
                          "parcel":p,"saugus_map":mapped,"zoning":zoning,"multifamily_screen":atlas_data})


def test_saugus_geometry_and_coverage():
    assert municipal.coverage("Saugus")["base_map_status"] == "municipal_snapshot"
    assert set(town.shapes()) == town.BASE | town.OVERLAYS.keys()
    assert town.shapes()["B-2"].area > 1_000_000


def test_split_and_disagreeing_base_do_not_contaminate_local_overlays():
    lat=42.47
    g={k:box(180,180,200,200) for k in town.BASE | town.OVERLAYS.keys()}
    g.update({"B-2":box(0,0,100,100),"R-1":box(75,0,100,100),"84":box(0,0,100,100)})
    s=town.screen(municipal.to_ground(box(0,0,100,100),lat),lat,g)
    assert s["district"] is None and s["candidates"] == ["B-2","R-1"]
    assert s["layers"][0]["mapped_overlays"][0]["name"] == town.OVERLAYS["84"][0]
    assert not public(mapped=s).get("mapped_zoning")
    g["R-1"]=box(180,180,200,200)
    g["I-1"]=box(0,0,100,100)
    assert town.screen(municipal.to_ground(box(0,0,100,100),lat),lat,g)["district"] is None


def test_exact_schedule_and_state_aligned_but_no_yield():
    snapshot = {"district":"B-2","source_url":town.SOURCE,"state":"matched","candidates":["B-2"],"layers":[]}
    r=public(hits=[atlas("A",99.2),atlas("C",.6243)],mapped=snapshot)
    z=r["zoning_feasibility"]
    assert r["mapped_zoning"]["district"]=="B-2" and z["base_district"]=="B-2"
    assert not r["ready"] and not z["conditional_paths"]
    assert "21 homes per acre" in str(z) and "not a buildable unit count" in str(z)
    assert "boundary_or_sliver" in str(z)
    assert not public(mapped={**snapshot,"source_url":"https://example.com/other"}).get("mapped_zoning")


def test_schedule_disagreement_and_near_full_boundary_drop_dimensions():
    not_listed={**BASE,"parcel_number":"010.D-0002-0016.0","full_number":"010.D-0002-0016.0"}
    for p,hits in ((BASE,[atlas("C",100)]),(BASE,[atlas("A",97.963)]),
                   (BASE,[atlas("A",99.5),atlas("C",5.2)]),
                   (not_listed,[atlas("C",99.2)]),(BASE,None)):
        z=public(p,hits)["zoning_feasibility"]
        assert "Whole-site dimensions are withheld" in str(z)
        assert "homes per acre" not in str(z)
    assert "not in the published parcel schedule" in str(public(not_listed,[atlas("C",99.2)]))
    bad={**atlas("A",99),"name":"MBTA Communities Multi-family Overlay District - B"}
    assert public(hits=[bad])["zoning_feasibility"]["geographic_layer_checks"][0]["status"]=="unavailable"


def test_civic_rear_matches_only_explicit_request_and_duplicates_are_not_collapsed():
    a={"CITY":"SAUGUS","ADDR_NUM":"39","FULL_STR":"FOREST ST","SITE_ADDR":"39 R FOREST ST",
       "MAP_PAR_ID":"010.D-0001-0006.0","LOC_ID":"F_783820_2997347","POLY_TYPE":"FEE"}
    g={"rings":[[[-7908500,5233000],[-7908500,5233020],[-7908480,5233020],
                 [-7908480,5233000],[-7908500,5233000]]]}
    row={"attributes":a,"geometry":g}
    async def run(rows,address):
        def receive(req):
            assert "'FOREST ST'" in req.url.params["where"]
            return httpx.Response(200,json={"spatialReference":{"wkid":3857},"features":rows})
        async with httpx.AsyncClient(transport=httpx.MockTransport(receive)) as c:
            return await municipal.saugus_parcel(c,address+", Saugus, MA")
    assert asyncio.run(run([row],"39 R Forest St"))[0]["parcel_number"]==a["MAP_PAR_ID"]
    assert asyncio.run(run([row],"39 Forest St")) is None
    assert asyncio.run(run([row,row],"39 R Forest St")) is None
