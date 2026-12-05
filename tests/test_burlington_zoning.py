import asyncio

import httpx
from shapely.geometry import box

import burlington_zoning as town
import municipal_zoning as municipal
from research_pipeline import public_report
from zoning_feasibility import state_3a_geography


def parcel(lot="29-103-1",loc="M_225166_917371",site="29 CENTER ST"):
    return {"type":"FEE","parcel_number":lot,"full_number":lot,"loc_id":loc,"assessor_site_address":site}


def row(g,**attrs):
    return attrs,g,g.area


def overlay(g,desc="Civic Center"):
    return row(g,ZONEDESC=desc,MAP_PAR_ID="29-103-1",LOC_ID="M_225166_917371")


def atlas(code="48A",name="Subdistrict A",pct=73):
    return {"source_url":municipal.ATLAS_SOURCE,"status":"Mapped Section 3A district intersection",
             "districts":[{"code":code,"name":name,"parcel_overlap_pct":pct}]}


def public(p,view,zone=None,state=None):
    return public_report({"municipality_match":{"municipality":"Burlington"},"parcel":p,
        "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
        "burlington_map":view,"zoning":zone,"multifamily_screen":state})


def zone(code):
    return {"district":code,"source_url":town.SOURCE,"match_method":"At least 98% selected-parcel polygon coverage"}


def test_public_base_snapshot_and_independent_overlays():
    lot=box(0,0,100,100)
    p=parcel()
    view=town.map_review([row(lot,zoning="RO")],{"civic":[overlay(lot)],"central":[],"wireless":None},lot,p)
    r=public(p,view,zone("RO"))
    screen=r["zoning_feasibility"]
    assert screen["base_district"]=="RO" and not r["ready"] and screen["conditional_paths"]==[]
    assert [o["status"] for o in screen["geographic_layer_checks"]]==["mapped_intersections","none_in_this_layer","unavailable"]
    assert "not a bylaw effective date" in screen["burlington_references"][0]["summary"]
    for altered in ({"fee_matched":False},{"source_url":"https://invalid.test"},{"state":"split_or_unmatched"},{"district":"BG"}):
        assert "mapped_zoning" not in public(p,{**view,**altered},zone("RO"))


def test_pd_subdistricts_do_not_collapse_and_ro_overlap_is_unioned():
    lot=box(0,0,100,100)
    p=parcel()
    same_code=[row(box(0,0,99.4,100),zoning="PD",PDName="90 Middlesex Turnpike",pdNumb=5),
               row(box(99.4,0,100,100),zoning="PD",PDName="South Avenue II",pdNumb=3)]
    split=town.map_review(same_code,{},lot,p)
    assert not split["district"] and sorted(x["district"] for x in split["base_shares"])==[
        "PD 3: South Avenue II","PD 5: 90 Middlesex Turnpike"]
    assert town.map_review(same_code[:1],{},lot,p)["district"]=="PD 5: 90 Middlesex Turnpike"
    repeated=row(box(0,0,70,100),zoning="RO")
    assert town.map_review([repeated,repeated],{},lot,p)["district"] is None
    assert town.map_review([row(lot,zoning="ROW")],{},lot,p)["district"] is None


def test_article_16_withholds_base_and_keeps_exact_case_scoped():
    lot=box(0,0,100,100)
    p=parcel("56-63-0","M_223712_913599","49 MIDDLESEX TPK")
    view=town.map_review([row(lot,zoning="IG")],{},lot,p)
    assert view["state"]=="source_conflict" and view["district"] is None
    r=public(p,{**view,"state":"matched","district":"IG"},zone("IG"))
    assert "mapped_zoning" not in r and not r["ready"]
    refs=r["zoning_feasibility"]["burlington_references"]
    assert "Neither district is applied" in refs[0]["summary"]
    assert not town.disputed({**p,"assessor_site_address":"49 MIDDLESEX RD"})
    assert not town.disputed({**p,"loc_id":"M_223712_913590"})


def test_state_frontage_exception_and_named_layer_do_not_set_rights():
    p=parcel("42-99-0","M_225719_915542","1 LITTLES BROOK CRT")
    lot=box(0,0,100,100)
    view=town.map_review([row(lot,zoning="RO")],{},lot,p)
    r=public(p,view,zone("RO"),atlas())
    z=r["zoning_feasibility"]
    assert any("removed its units" in x["summary"] for x in z["burlington_references"])
    assert any("at least four homes" in x["summary"] for x in z["burlington_references"])
    assert "removed its units" not in str(public({**p,"loc_id":"M_225719_915543"},view,zone("RO"),atlas()))
    assert z["geographic_layer_checks"][-1]["mapped_overlays"][0]["intersection"]=="part"
    assert state_3a_geography(atlas(pct=1.03),"BURLINGTON")["mapped_overlays"][0]["intersection"]=="boundary_or_sliver"
    assert state_3a_geography(atlas("48A","Subdistrict B"),"BURLINGTON")["status"]=="unavailable"


def test_burlington_exact_civic_aliases_and_no_range_no_unit():
    assert town.civic_key("8 KIMBALL CRT")==town.civic_key("8 Kimball Court")
    assert town.civic_key("90 -92 MIDDLESEX TPK") is None
    assert town.civic_key("90 Middlesex Tpk #2") is None
    row={"attributes":{"CITY":"BURLINGTON","ADDR_NUM":"49","FULL_STR":"MIDDLESEX TPK","SITE_ADDR":"49  MIDDLESEX TPK",
        "MAP_PAR_ID":"56-63-0","LOC_ID":"M_223712_913599","POLY_TYPE":"FEE"},
        "geometry":{"rings":[[[-7927400,5234000],[-7927400,5234020],[-7927380,5234020],
                              [-7927380,5234000],[-7927400,5234000]]]}}
    async def go(rows,street):
        def respond(req):
            assert "CITY = 'BURLINGTON'" in req.url.params["where"] and "'MIDDLESEX TPK'" in req.url.params["where"]
            return httpx.Response(200,json={"spatialReference":{"wkid":3857},"features":rows})
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as c:
            return await municipal.burlington_parcel(c,street+", Burlington, MA")
    assert asyncio.run(go([row],"49 Middlesex Turnpike"))[0]["parcel_number"]=="56-63-0"
    assert asyncio.run(go([row,row],"49 Middlesex Turnpike")) is None
    assert asyncio.run(go([row],"49 Middlesex Turnpike Unit 2")) is None
    assert asyncio.run(go([{**row,"attributes":row["attributes"]|{"SITE_ADDR":"49 -51 MIDDLESEX TPK"}}],
                          "49 Middlesex Turnpike")) is None
