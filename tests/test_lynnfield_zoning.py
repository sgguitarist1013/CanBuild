import asyncio
import json
from pathlib import Path

import httpx
import pytest

import lynnfield_zoning as town
import municipal_zoning as mun
from research_pipeline import public_report

CONTROLS=json.loads((Path(__file__).parent/"fixtures/lynnfield_map_controls.json").read_text())
PARCEL={"type":"FEE","parcel_number":"0052 0000 2599","full_number":"0052 0000 2599",
        "loc_id":"M_240755_917982","assessor_site_address":"375 BROADWAY"}


def state(code, pct):
    return {"code":"164MFOD-"+code,"name":"Multifamily Overlay District - "+town.PATHS[code][0],"parcel_overlap_pct":pct}


def report(screen, hits, parcel=PARCEL):
    return public_report({"municipality_match":{"municipality":"Lynnfield"},
                          "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
                          "parcel":parcel, "lynnfield_map":screen, "zoning":{"district":"GB","source_url":town.WEBMAP},
                          "multifamily_screen":{"source_url":mun.ATLAS_SOURCE,
                                                "status":"Mapped Section 3A district intersection" if hits else "No district matched in the published state atlas",
                                                "districts":hits}})


def test_coverage_is_dated_and_exact_map_geometry_is_pinned():
    c=mun.coverage("Lynnfield")
    assert c["base_map_status"]=="historical_reference" and not c["base_zoning_connected"]
    base,local=town.shapes()
    assert base.keys()==town.BASE and local.keys()==town.PATHS.keys()


@pytest.mark.parametrize("a",list(CONTROLS))
def test_pin_controls(a):
    f,b,local=CONTROLS[a]
    lat=42.513
    g=mun.to_ground(mun.esri_polygon(f["geometry"]),lat)
    result=town.screen(g,lat)
    assert result["historical_district"]==b
    assert {x["district_key"]:x["intersection"] for x in result["local_layer"]["mapped_overlays"]}==local


def test_two_independent_near_full_matches_unlock_standards_not_yield():
    f=CONTROLS["375 BROADWAY"][0]
    lat=42.513
    context=town.screen(mun.to_ground(mun.esri_polygon(f["geometry"]),lat),lat)
    r=report(context,[state("BN",99.6673)])
    z=r["zoning_feasibility"]
    assert z["base_district"] is None and not r.get("mapped_zoning")
    assert not r["ready"] and z["conditional_paths"]==[]
    assert "16 dwellings per acre" in str(z) and "30,000 sq ft" in str(z)
    assert "Board of Appeals" in str(z) and "No project unit count" in str(z)
    assert "September 2019 map shows GB" in str(z)
    for hits in ([state("BN",97.7897)], [state("BS",100)], [state("BN",100),state("BS",2.1)], [], [{**state("BN",99),"name":"wrong"}]):
        z=report(context,hits)["zoning_feasibility"]
        assert "16 dwellings per acre" not in str(z)
    assert "16 dwellings per acre" not in str(report(None,[state("BN",99)]))
    assert "16 dwellings per acre" not in str(report({**context,"source_url":"https://example.com/"},[state("BN",99)]))


def test_old_base_no_future_legal_occupancy_claim():
    p={**PARCEL,"parcel_number":"0013 0000 1000","full_number":"0013 0000 1000","loc_id":"M_238042_923442"}
    z=report(None,[],p)["zoning_feasibility"]
    assert "Separate Willis Brook project record" in str(z) and "does not confirm occupancy" in str(z)
    assert not report(None,[],{**p,"loc_id":"F_238042_923442"}).get("zoning_feasibility")


def test_address_identity_guard_for_rear_and_duplicate():
    a=CONTROLS["2 BROADWAY"][0]
    rear=CONTROLS["2 REAR BROAD WAY"][0]
    async def run(rows,address):
        def handler(request):
            assert "'LYNNFIELD'" in request.url.params["where"]
            return httpx.Response(200,json={"features":rows,"spatialReference":{"wkid":3857}})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await mun.lynnfield_parcel(c,address+", Lynnfield, MA")
    assert asyncio.run(run([a,rear],"2 Broadway"))[0]["parcel_number"]=="0059 0000 1289"
    assert asyncio.run(run([a,a],"2 Broadway")) is None
    assert asyncio.run(run([rear],"2 Broadway")) is None
    assert asyncio.run(run([a],"2A Broadway")) is None
    assert asyncio.run(run([a],"2 Broadway Unit 1")) is None
