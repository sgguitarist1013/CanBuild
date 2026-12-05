import asyncio

import httpx
from shapely.geometry import box

import municipal_zoning as municipal
from research_pipeline import public_report
import waltham_zoning as city


def test_map_version_components_and_boundary_overlap():
    mapped = city.shapes()
    assert set(mapped) == city.BASE_CODES | {"Riverfront"}
    assert all(g.is_valid for g in mapped.values())
    assert municipal.coverage("WALTHAM")["base_map_status"] == "historical_reference"
    lot = box(0, 0, 250, 250)
    matched = city.screen(lot, 2.5, {"RB":box(0,0,100,100), "I":box(110,0,150,100),
                                  "Riverfront":box(0,0,50,100)})
    assert matched["district"] == "RB"
    assert matched["riverfront"]["mapped_overlays"][0]["intersection"] == "part"
    split = city.screen(lot, 2.5, {"RB":box(0,0,80,100),"I":box(80,0,100,100),
                                "Riverfront":box(100.4,0,150,100)})
    assert split["district"] is None
    assert split["riverfront"]["mapped_overlays"][0]["intersection"] == "boundary_or_sliver"


def test_mcm_not_lot_cap_and_partial_state_keeps_current_city_boundary_open():
    premise = {"type":"FEE","parcel_number":"R055 002 0058","full_number":"R055 002 0058",
               "loc_id":"F_737843_2965343","assessor_site_address":"45 BARNES ST"}
    atlas = {"source_url":municipal.ATLAS_SOURCE,"status":"Mapped Section 3A district intersection",
             "districts":[{"code":"308WI","name":"Waverley Industrial","parcel_overlap_pct":1.9},
                          {"code":"308WC","name":"Waverley Commercial","parcel_overlap_pct":1}]}
    r = public_report({"municipality_match":{"municipality":"Waltham"}, "parcel":premise,
        "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
        "waltham_map":{"source_url":city.MAP,"district":"RA4","state":"historical_match"},
        "zoning":{"district":"RA4","historical_reference":True,"source_url":city.MAP},
        "multifamily_screen":atlas})
    z = r["zoning_feasibility"]
    refs = " ".join(x["summary"] for x in z["waltham_references"])
    assert "dated City map shows RA4" in refs and "More than one State subdistrict" in refs
    assert "per-building cap, not a lot-wide maximum" in refs
    assert "no later written determination is verified" in refs
    assert z["base_district"] is None and not r["ready"] and "mapped_zoning" not in r
    assert z["conditional_paths"] == [] and "modeled_units" not in str(z)
    assert not (public_report({"municipality_match":{"municipality":"Waltham"},"parcel":{**premise,"type":"UNIT"},
         "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
         "multifamily_screen":atlas}).get("zoning_feasibility") or {}).get("waltham_references")


def test_mcm_reference_requires_recognized_state_district():
    state={"status":"mapped_intersections","mapped_overlays":[]}
    assert len(city.first_pass(state, None)["waltham_references"])==1
    assert len(city.first_pass(state, {"districts":[{"code":"308BAD","parcel_overlap_pct":100}]})["waltham_references"])==1


def test_exact_waltham_fee_civic_does_not_resolve_condo_range_or_duplicate():
    row = {"attributes":{"CITY":"WALTHAM","ADDR_NUM":"60","FULL_STR":"HOPE AVE","SITE_ADDR":"60 HOPE AVE",
                         "MAP_PAR_ID":"R068 014 0005","LOC_ID":"F_724410_2959596","POLY_TYPE":"FEE"},
           "geometry":{"rings":[[[-7926500,5215970],[-7926500,5215990],[-7926480,5215990],
                                 [-7926480,5215970],[-7926500,5215970]]]}}
    async def go(rows,a):
        def respond(req):
            assert "CITY = 'WALTHAM'" in req.url.params["where"]
            return httpx.Response(200,json={"spatialReference":{"wkid":3857},"features":rows})
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as c:
            return await municipal.waltham_parcel(c,a+", Waltham, MA")
    assert asyncio.run(go([row],"60 Hope Ave"))[0]["parcel_number"]=="R068 014 0005"
    assert asyncio.run(go([row,row],"60 Hope Ave")) is None
    for site in ("60-70 HOPE AVE","60 HOPE AVE 307"):
        assert asyncio.run(go([{**row,"attributes":{**row["attributes"],"SITE_ADDR":site}}],"60 Hope Ave")) is None
    assert asyncio.run(go([row],"60 Hope Ave Unit 307")) is None
