import asyncio

import httpx
import pytest
from shapely.geometry import box

import municipal_zoning as mun
import peabody_zoning as city
from research_pipeline import public_report

DEARBORN={"type":"FEE","parcel_number":"078-019","full_number":"078-019",
          "loc_id":"F_793070_3016663","assessor_site_address":"7 DEARBORN RD"}
BROOKSBY={"type":"FEE","parcel_number":"027-005X","full_number":"027-005X",
          "loc_id":"F_798681_3026133","assessor_site_address":"1 BROOKSBY VILLAGE DR"}
ZERO={"type":"FEE","parcel_number":"089-010X","full_number":"089-010X",
      "loc_id":"F_793599_3015849","assessor_site_address":"0 DEARBORN RD"}


def atlas(code,pct):
    return {"code":code,"name":city.PATHS[code][0],"parcel_overlap_pct":pct}


def run(parcel,hits):
    return public_report({"municipality_match":{"municipality":"Peabody"},
                          "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
                          "parcel":parcel,"zoning":{"district":"DDD","source_url":city.MAP},
                          "multifamily_screen":{"source_url":mun.ATLAS_SOURCE,
                                                "status":"Mapped Section 3A district intersection" if hits else "No district matched in the published state atlas",
                                                "districts":hits}})


@pytest.mark.parametrize("parcel,hit,title,density",[
    (DEARBORN,atlas("229DDD",99.5625),"Dearborn",23),
    (BROOKSBY,atlas("229BR",99.6278),"Brooksby Village",18),
])
def test_independent_full_match(parcel,hit,title,density):
    r=run(parcel,[hit])
    z=r["zoning_feasibility"]
    assert not r["ready"] and not r.get("mapped_zoning") and not z["base_district"]
    assert "Conditional standards: "+title in str(z)
    assert f"{density} dwellings per acre" in str(z) and "No buildable unit count" in str(z)
    assert "eight dwellings" in str(z) and "Planning Board site plan" in str(z)
    assert z["conditional_paths"]==[]
    assert not mun.coverage("Peabody")["base_zoning_connected"]


@pytest.mark.parametrize("parcel,hits",[
    (DEARBORN,[atlas("229DDD",97.9999)]),
    (DEARBORN,[atlas("229BR",99)]),
    (DEARBORN,[atlas("229DDD",99),atlas("229BR",2)]),
    (DEARBORN,[]),
    (ZERO,[atlas("229DDD",99.3956)]),
    ({**DEARBORN,"assessor_site_address":"4 DEARBORN RD"},[atlas("229DDD",99)]),
    ({**DEARBORN,"loc_id":"F_700000_3000000"},[atlas("229DDD",99)]),
    ({**DEARBORN,"parcel_number":"078-019A","full_number":"078-019A"},[atlas("229DDD",99)]),
    (DEARBORN,[{**atlas("229DDD",99),"name":"Brooksby Village"}]),
])
def test_no_inheritance_or_partial_housing_rights(parcel,hits):
    z=run(parcel,hits)["zoning_feasibility"]
    assert not z["base_district"] and "dwellings per acre" not in str(z)


def test_exact_addresses_do_not_alias_adjacent_and_placeholder_sites():
    attr={"CITY":"PEABODY","ADDR_NUM":"7","FULL_STR":"DEARBORN RD","SITE_ADDR":"7 DEARBORN RD",
          "MAP_PAR_ID":DEARBORN["parcel_number"],"LOC_ID":DEARBORN["loc_id"],"POLY_TYPE":"FEE"}
    g={"rings":[list(box(-7902690,5239880,-7902678,5239900).exterior.coords)]}
    row={"attributes":attr,"geometry":g}
    async def lookup(rows,address):
        async with httpx.AsyncClient(transport=httpx.MockTransport(
                lambda _:httpx.Response(200,json={"features":rows,"spatialReference":{"wkid":3857}}))) as c:
            return await mun.peabody_parcel(c,address+", Peabody, MA")
    assert asyncio.run(lookup([row],"7 Dearborn Rd"))[0]["parcel_number"]=="078-019"
    for a in ("7A Dearborn Rd","7 Dearborn Ave","7 Dearborn Rd Unit 1","0 Dearborn Rd"):
        assert asyncio.run(lookup([row],a)) is None
    assert asyncio.run(lookup([row,row],"7 Dearborn Rd")) is None
