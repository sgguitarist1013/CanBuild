import asyncio
import json
from pathlib import Path

import httpx
import pytest
from shapely.geometry import box

import municipal_zoning as mun
import swampscott_zoning as town
from research_pipeline import public_report

FIX=json.loads((Path(__file__).parent/"fixtures/swampscott_controls.json").read_text())
P={"type":"FEE","parcel_number":"12-102A","full_number":"12-102A",
   "loc_id":"F_813089_2999673","assessor_site_address":"197 ESSEX ST"}


def state(code,pct):
    return {"code":code,"name":town.ATLAS[code][0],"parcel_overlap_pct":pct}


def report(detail,hits,parcel=P):
    zoning={"district":detail["district"],"source_url":town.SOURCE,
            "match_method":"At least 98% selected-parcel polygon coverage"}
    return public_report({"municipality_match":{"municipality":"Swampscott"},"parcel":parcel,
                          "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
                          "zoning":zoning,"swampscott_map":detail,
                          "multifamily_screen":{"source_url":mun.ATLAS_SOURCE,
                                                 "status":"Mapped Section 3A district intersection" if hits else "No district matched in the published state atlas",
                                                 "districts":hits}})


def test_map_provenance_and_state_geometry_is_not_independent_local_overlay():
    assert mun.coverage("Swampscott")["base_map_status"]=="municipal_snapshot"
    d={"district":"B2","source_url":town.SOURCE,"state":"matched","candidates":["B2"]}
    result=report(d,[state("291EssexSt",99.9)])
    assert result["mapped_zoning"]["district"]=="B2" and not result["ready"]
    z=result["zoning_feasibility"]
    assert z["base_district"]=="B2" and not z["conditional_paths"]
    assert "35 dwellings per acre if" in str(z) and "eligibility not verified" in str(z)
    assert "Not treated here as adopted law" in str(z)
    assert not report({**d,"source_url":"https://example.org/"},[]).get("mapped_zoning")


@pytest.mark.parametrize("addr",["197 ESSEX ST","555 ESSEX ST","22 MONUMENT AVE","330 PARADISE RD"])
def test_exact_actual_base_matches_and_splits(addr):
    expected={"197 ESSEX ST":"B2","555 ESSEX ST":None,"22 MONUMENT AVE":"A2","330 PARADISE RD":"B3"}
    f=FIX["local"][addr]
    geom=mun.esri_polygon(f["geometry"])
    d=town.screen(mun.to_ground(geom,42.48),42.48)
    assert d["district"]==expected[addr]
    if addr=="555 ESSEX ST":
        assert d["candidates"]==["B3","B4"]


def test_state_selected_repair_is_exact_and_negative_control():
    latitude=42.48
    atlas=FIX["v1"]
    g=mun.to_ground(mun.esri_polygon(FIX["local"]["330 PARADISE RD"]["geometry"]),latitude)
    groups=mun.atlas_intersections([atlas],g,latitude,"SWAMPSCOTT",envelope=True)
    pct=groups["291VinningSq_OV1"][0][1].area/g.area
    assert .99<pct<1
    big=atlas["geometry"]["rings"][0]
    assert town.repair_known_ring("291VinningSq_OV1",big)
    assert not town.repair_known_ring("291VinningSq_OV2",big)
    small=atlas["geometry"]["rings"][3]
    assert town.repair_known_ring("291VinningSq_OV1",small)=="polygonal"
    mutated=list(small)
    mutated[1]=[small[1][0]+.001,small[1][1]]
    assert not town.repair_known_ring("291VinningSq_OV1",mutated)
    d={"district":"B3","source_url":town.SOURCE,"state":"matched","candidates":["B3"]}
    partial=report(d,[state("291VinningSq_OV1",97.9999)])["zoning_feasibility"]
    assert "Whole-parcel overlay standards withheld" in str(partial) and "25 dwellings per acre" not in str(partial)


def test_duplicate_address_and_condo_suffix_fail_closed():
    a,b=FIX["duplicate"]
    async def run(rows,address):
        def response(req):
            return httpx.Response(200,json={"features":rows,"spatialReference":{"wkid":3857}})
        async with httpx.AsyncClient(transport=httpx.MockTransport(response)) as c:
            return await mun.swampscott_parcel(c,address+", Swampscott, MA")
    assert asyncio.run(run([a],"450 Paradise Rd"))
    assert asyncio.run(run([a,b],"450 Paradise Rd")) is None
    assert asyncio.run(run([a],"450 Paradise Rd Unit 2")) is None
    assert asyncio.run(run([a],"450A Paradise Rd")) is None
