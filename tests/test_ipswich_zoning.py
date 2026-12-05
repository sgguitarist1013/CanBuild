import asyncio

import httpx
from shapely.geometry import box

import essex_flood
import ipswich_zoning as town
import municipal_zoning as muni
import zoning_feasibility as zoning

ESTES = {"type":"FEE","parcel_number":"42A 186 0","full_number":"42A 186 0",
         "loc_id":"F_834028_3072629","assessor_site_address":"6 ESTES ST"}


def get_layer(*intersections):
    a={"source_url":muni.ATLAS_SOURCE,"status":"Mapped Section 3A district intersection",
       "districts":[{"code":key,"name":town.SUBDISTRICTS[key][0],"parcel_overlap_pct":share}
                    for key,share in intersections]}
    return zoning.state_3a_geography(a,"IPSWICH")


def parcel(lot, loc, civic):
    return {**ESTES,"parcel_number":lot,"full_number":lot,"loc_id":loc,"assessor_site_address":civic}


def test_adopted_schedule_keeps_exact_suffix_and_overlap():
    assert town.schedule("42A 186 0")==["144MOD1"]
    assert town.schedule("41B 294 0")==["144MOD2"]
    assert town.schedule("41D 080A 0")==["144MOD3"]
    assert town.schedule("41D 080 0")==["144MOD3"]
    assert town.schedule("42A 182 0")==["144MOD4"]
    assert town.schedule("41B 277 0")==town.schedule("41B 295 0")==["144MOD2","144MOD4"]
    assert town.schedule("41B 295A 0")==["144MOD4"]
    assert town.schedule("41B 294A 0")==town.schedule("42A 186 1")==[]
    assert muni.coverage("Ipswich")["base_map_status"]=="not_connected"


def test_6_estes_model_exclusion_is_independent_of_map_and_fema_outage():
    state=get_layer(("144MOD1",99.1481))
    out=town.first_pass(ESTES,state,town.unavailable_coastal(None))
    x=out["ipswich_references"]
    assert "excluded from the State capacity model" in x[2]["title"]
    assert "neither a local rezoning nor a permit decision" in x[2]["summary"]
    assert "22 dwellings per acre" in x[3]["summary"] and "not a parcel yield" in x[3]["summary"]
    assert "seven or more" in x[4]["summary"] and "over seven" in x[4]["summary"]
    assert out["base_district"] is None and out["base_concept"] is None and not out["conditional_paths"]
    assert out["geographic_layer_checks"][0]["status"]=="unavailable"
    assert out["geographic_layer_checks"][1]["mapped_overlays"][0]["parcel_overlap_pct"]==99.1481
    assert "excluded from the State capacity model" not in str(town.first_pass({**ESTES,"loc_id":"F_834028_3072628"},state))
    assert zoning.first_pass("IPSWICH",{"parcel_record":{"match":"point_only"}},[],premise=ESTES) is None


def test_mandatory_mixed_use_and_exact_schedule_disagreement():
    p=parcel("42A 182 0","F_834194_3073305","20 MARKET ST")
    r=town.first_pass(p,get_layer(("144MOD4",99.9908)))["ipswich_references"]
    assert "nonresidential ground-floor component" in r[-1]["summary"] and "less than half" in r[-1]["summary"]
    assert "15% at 80%" not in str(r)
    partial=town.first_pass(p,get_layer(("144MOD4",48.4)))
    assert "Dimensional standards are withheld" in str(partial) and "not a parcel yield" not in str(partial)
    wrong=town.first_pass(p,get_layer(("144MOD2",100)))
    assert "Dimensional standards are withheld" in str(wrong)
    h=parcel("41B 295 0","F_833441_3073512","21 HAMMATT ST")
    split=town.first_pass(h,get_layer(("144MOD2",3.383),("144MOD4",96.3573)))
    assert "MOD-2, MOD-4" in str(split) and "Dimensional standards are withheld" in str(split)
    assert "not a parcel yield" not in str(split)


def test_civic_range_only_and_no_unit_alias():
    exact={"CITY":"IPSWICH","ADDR_NUM":"21-23","SITE_ADDR":"21-23 MARKET ST","FULL_STR":"MARKET ST"}
    assert town.state_match(exact,town.civic_parts("21–23 Market Street"))
    assert not town.state_match(exact,town.civic_parts("21 Market Street"))
    assert not town.civic_parts("0 Union St")
    assert not town.civic_parts("50 Market St #2")
    assert not town.civic_parts("50 Market St Unit 2")
    assert not town.civic_parts("23-21 Market St")


def test_service_does_not_alias_range_or_duplicate_fee_record():
    row={"attributes":{"CITY":"IPSWICH","ADDR_NUM":"21-23","SITE_ADDR":"21-23 MARKET ST","FULL_STR":"MARKET ST",
                      "POLY_TYPE":"FEE","MAP_PAR_ID":"42A 212 0","LOC_ID":"F_833979_3073419","FY":2026},
         "geometry":{"rings":[[[-7879100,5256400],[-7879100,5256420],[-7879070,5256420],
                               [-7879070,5256400],[-7879100,5256400]]]}}
    rows=[row]
    def handler(req):
        return httpx.Response(200,json={"spatialReference":{"wkid":3857},"features":rows})
    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            r=await muni.ipswich_parcel(c,"21–23 Market St, Ipswich, MA")
            assert r[0]["parcel_number"]=="42A 212 0"
            assert not await muni.ipswich_parcel(c,"21 Market St, Ipswich, MA")
            rows.append(row)
            assert not await muni.ipswich_parcel(c,"21-23 Market St, Ipswich, MA")
    asyncio.run(check())


def test_shared_essex_layer_retains_local_distinct_ordinance_urls():
    attrs={"DFIRM_ID":"25009C","SFHA_TF":"T","FLD_ZONE":"AE"}
    r=essex_flood.flood_result(box(0,0,100,100),[{"attributes":attrs,"geometry":box(0,0,65,100)}],False,
                              lambda g:g,scope=town.FLOOD_SCOPE,rule_url=town.FLOOD+"#page=3")
    assert r["mapped_overlays"][0]["rule_url"]==town.FLOOD+"#page=3"
    assert r["mapped_overlays"][0]["parcel_overlap_pct"]==65
    assert "July 8, 2025" in r["scope_note"]
