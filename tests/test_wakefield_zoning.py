import asyncio

import httpx
from shapely.geometry import box

import municipal_zoning as municipal
import wakefield_zoning as town
from research_pipeline import public_report
from zoning_feasibility import state_3a_geography


def atlas(code="305MOD-NMU",pct=99.5,name=None):
    return {"source_url":municipal.ATLAS_SOURCE,"status":"Mapped Section 3A district intersection",
            "districts":[{"code":code,"name":name or "MBTA Communities Overlay District - "+town.MOD[code[7:]][0],
                          "parcel_overlap_pct":pct}]}


def test_published_zoning_shapes_have_no_base_overlap_and_confirm_extent():
    d=town.shapes()
    assert len(d)==14
    assert all(d[k].area>10_000 for k in d)
    assert all(d[k].intersection(d[j]).area<.1 for k in town.BASE for j in town.BASE if k!=j)
    assert d["SR"].area<.7*sum(d[k].area for k in town.BASE)
    assert municipal.coverage("Wakefield")["base_map_status"]=="historical_reference"


def test_split_base_does_not_block_independent_overlay_geography():
    lot=box(0,0,250,250)
    g={k:box(200,200,225,225) for k in town.shapes()}
    g.update({k:box(200,200,225,225) for k in town.BASE})
    g.update(SR=box(0,0,60,100),B=box(60,0,100,100),NMU=box(0,0,100,100),
             SSFOD=box(98.7,0,100,100))
    g.update({k:box(200,200,225,225) for k in town.MOD if k!="NMU"})
    r=town.screen(lot,2.5,g)
    assert r["district"] is None
    assert r["town_mod"]["mapped_overlays"][0]["intersection"]=="most_or_all"
    assert r["self_storage"]["mapped_overlays"][0]["intersection"]=="boundary_or_sliver"
    assert "no residential allowance" in r["self_storage"]["mapped_overlays"][0]["effect"]


def test_matching_state_and_town_show_path_differences_not_estimates():
    p={"type":"FEE","parcel_number":"11-176-64B","full_number":"11-176-64B","loc_id":"F_770115_3009279",
       "assessor_site_address":"345 NORTH AVE"}
    layer={"status":"mapped_intersections","mapped_overlays":[
            {"name":town.MOD["NMU"][0],"intersection":"most_or_all"}]}
    raw={"municipality_match":{"municipality":"Wakefield"},"parcel":p,
         "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
         "wakefield_map":{"source_url":town.MAP,"district":"B","town_mod":layer},
         "zoning":{"district":"B","source_url":town.MAP},"multifamily_screen":atlas()}
    r=public_report(raw); z=r["zoning_feasibility"]
    refs=" ".join(ref["summary"] for ref in z["wakefield_references"])
    assert not r["ready"] and "mapped_zoning" not in r and z["base_district"] is None
    assert z["conditional_paths"]==[] and "does not allow MOD apartments alone" in refs
    assert "Separate affordability tests" in str(z) and "up to 80% AMI from eight homes" in refs
    s=public_report({**raw,"multifamily_screen":atlas(pct=63)})["zoning_feasibility"]
    assert "Overlay coverage needs parcel-specific review" in str(s)
    assert "minimum frontage" not in str(s)
    assert not public_report({**raw,"parcel":{**p,"type":"UNIT"}}).get("zoning_feasibility")
    assert state_3a_geography(atlas(name="Unknown"),"WAKEFIELD")["status"]=="unavailable"


def test_civic_rejects_composite_and_duplicate_and_matches_exact():
    row={"attributes":{"CITY":"WAKEFIELD","ADDR_NUM":"68","FULL_STR":"ALBION ST","SITE_ADDR":"68  ALBION ST",
           "MAP_PAR_ID":"12-084-158","LOC_ID":"F_771315_3008480","POLY_TYPE":"FEE"},
         "geometry":{"rings":[[[-7912000,5238200],[-7912000,5238220],[-7911980,5238220],
                                [-7911980,5238200],[-7912000,5238200]]]}}
    async def go(rows,a):
        def respond(req):
            assert "CITY = 'WAKEFIELD'" in req.url.params["where"]
            return httpx.Response(200,json={"spatialReference":{"wkid":3857},"features":rows})
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as c:
            return await municipal.wakefield_parcel(c,a+", Wakefield, MA")
    assert asyncio.run(go([row],"68 Albion St"))[0]["parcel_number"]=="12-084-158"
    assert asyncio.run(go([row,row],"68 Albion St")) is None
    for change in ({"SITE_ADDR":"68-72 ALBION ST"},{"SITE_ADDR":"68 ALBION ST UNIT 1"},
                   {"MAP_PAR_ID":"12-084-158/159"},{"CITY":"MELROSE"}):
        assert asyncio.run(go([{**row,"attributes":row["attributes"]|change}],"68 Albion St")) is None
    assert asyncio.run(go([row],"68 Albion St Unit 1")) is None
