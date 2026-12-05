import asyncio

import httpx
import pytest

import municipal_zoning as municipal
from research_pipeline import public_report
from winchester_zoning import STATE_NAMES
from zoning_feasibility import state_3a_geography


def atlas(code="344MOD1", name="MOD1 [CBD]", share=100):
    return {"source_url":municipal.ATLAS_SOURCE, "status":"Mapped Section 3A district intersection",
            "districts":[{"code":code, "name":name, "parcel_overlap_pct":share}]}


def public(parcel, state=None, city="Winchester"):
    return public_report({"municipality_match":{"municipality":city}, "parcel":parcel,
        "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
        "multifamily_screen":state})


@pytest.mark.parametrize("code",STATE_NAMES)
@pytest.mark.parametrize(("share","intersection"),[(100,"most_or_all"),(97.4,"part"),(3.6,"part"),(1,"boundary_or_sliver")])
def test_winchester_only_authorized_state_labels(code,share,intersection):
    name, label = STATE_NAMES[code]
    state = state_3a_geography(atlas(code,name,share),"WINCHESTER")
    assert state["status"]=="mapped_intersections"
    overlay, = state["mapped_overlays"]
    assert overlay["name"]==label and overlay["intersection"]==intersection
    assert "not establish local eligibility or a unit count" in overlay["effect"]
    assert state_3a_geography(atlas(code,name,share),"WALTHAM")["status"]=="unavailable"


@pytest.mark.parametrize(("code","name"),[("344MOD5","MOD1 [CBD]"),("344MOD1","MOD3 [GBD2]"),
                                            ("344MOD1","CBD"),("344MOD1","[CBD](javascript:bad)")])
def test_unrecognized_or_conflicting_state_names_are_withheld(code,name):
    state=state_3a_geography(atlas(code,name),"WINCHESTER")
    assert state["status"]=="unavailable" and state["mapped_overlays"]==[]


def test_certified_vote_scope_and_distinct_local_paths_without_yield():
    p={"type":"FEE","parcel_number":"11-75","full_number":"11-75","loc_id":"F_755870_2993122",
       "assessor_site_address":"18  RAYMOND PL"}
    report=public(p,atlas(share=3.6))
    z=report["zoning_feasibility"]
    refs=z["winchester_references"]
    assert "RG-6.5" in refs[1]["summary"] and "RB-6.5" in refs[1]["summary"]
    assert "Neither label" in refs[1]["summary"]
    assert "§8.11" in refs[2]["title"] and "§8.12" in refs[3]["title"]
    assert not report["ready"] and "mapped_zoning" not in report
    assert z["base_district"] is None and z["conditional_paths"]==[]
    for key,value in (("assessor_site_address","18 RAYMOND PL UNIT 2"),("loc_id","F_755870_2993123")):
        assert "RG-6.5" not in str(public({**p,key:value})["zoning_feasibility"])
    assert not public({**p,"type":"UNIT"},atlas()).get("zoning_feasibility")
    assert "winchester_references" not in (public(p,atlas(),city="Waltham").get("zoning_feasibility") or {})
    assert municipal.coverage("Winchester")["base_map_status"]=="not_connected"
    assert not municipal.coverage("Winchester")["base_zoning_connected"]


def test_exact_fee_civic_rejects_condo_range_or_duplicate():
    row={"attributes":{"CITY":"WINCHESTER","ADDR_NUM":"71","FULL_STR":"MOUNT VERNON ST",
            "SITE_ADDR":"71  MOUNT VERNON ST","MAP_PAR_ID":"9-7","LOC_ID":"F_754814_2990249","POLY_TYPE":"FEE"},
         "geometry":{"rings":[[[-7920000,5229000],[-7920000,5229020],[-7919980,5229020],
                                [-7919980,5229000],[-7920000,5229000]]]}}
    async def go(rows,a):
        def respond(req):
            assert "CITY = 'WINCHESTER'" in req.url.params["where"]
            if "Unit" not in a:
                assert "'MOUNT VERNON ST'" in req.url.params["where"]
            return httpx.Response(200,json={"spatialReference":{"wkid":3857},"features":rows})
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as c:
            return await municipal.winchester_parcel(c,a+", Winchester, MA")
    assert asyncio.run(go([row],"71 Mt Vernon St"))[0]["parcel_number"]=="9-7"
    assert asyncio.run(go([row,row],"71 Mt Vernon St")) is None
    for change in ({"SITE_ADDR":"71-73 MOUNT VERNON ST"},{"SITE_ADDR":"71 MOUNT VERNON ST UNIT 1"},
                   {"MAP_PAR_ID":"9-7:9-15"},{"CITY":"WOBURN"}):
        assert asyncio.run(go([{**row,"attributes":row["attributes"]|change}],"71 Mt Vernon St")) is None
    assert asyncio.run(go([row],"71 Mt Vernon St Unit 307")) is None
