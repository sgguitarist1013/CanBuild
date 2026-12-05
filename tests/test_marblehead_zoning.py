import asyncio
from urllib.parse import parse_qs

import httpx
import pytest
from shapely.geometry import box

import marblehead_zoning as town
import municipal_zoning as mun
from research_pipeline import public_report

BROUGHTON = {"type":"FEE","parcel_number":"61-27-0","full_number":"61-27-0",
             "loc_id":"F_825354_3005105","assessor_site_address":"1 3 BROUGHTON RD"}
TEDESCO = {"type":"FEE","parcel_number":"1-2-0","full_number":"1-2-0",
           "loc_id":"F_819652_3002138","assessor_site_address":"154 TEDESCO ST"}
PROJECT = {"type":"FEE","parcel_number":"1-1-0","full_number":"1-1-0",
           "loc_id":"F_818554_3002207","assessor_site_address":"202 204 TEDESCO ST"}
T, B = town.DISTRICTS


def atlas(code, overlap):
    return {"code":code,"name":town.DISTRICTS[code][0],"parcel_overlap_pct":overlap}


def report(parcel, hits):
    return public_report({
        "municipality_match":{"municipality":"Marblehead"},
        "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
        "parcel":parcel,
        "multifamily_screen":{"source_url":mun.ATLAS_SOURCE,"districts":hits,
                              "status": "Mapped Section 3A district intersection" if hits else "No district matched in the published state atlas"},
    })


@pytest.mark.parametrize("parcel,code,lot,density,mixed", [
    (BROUGHTON,B,"7,460",19,"Mixed use is not permitted"),
    (TEDESCO,T,"27,460",25,"Mixed use is limited to this subdistrict"),
])
def test_adoption_and_state_geography_are_distinct(parcel,code,lot,density,mixed):
    r = report(parcel,[atlas(code,99.95)])
    z = r["zoning_feasibility"]
    refs = str(z["marblehead_references"])
    assert not r["ready"] and not r.get("mapped_zoning") and z["base_district"] is None
    assert not z["conditional_paths"]
    assert mixed in refs and lot in refs and f"{density} dwellings per acre" in refs
    assert "May 4, 2026" in refs and town.AG in refs and town.STATE in refs
    assert "more than six dwellings" in refs.lower() and "1 sq ft per 2 sq ft" in refs
    assert "not a buildable unit count" in refs and "except §J" in refs
    assert not mun.coverage("Marblehead")["base_zoning_connected"]


@pytest.mark.parametrize("hits", [
    [atlas(B,2.7325)], [atlas(B,1.924)], [atlas(B,97.9999)],
    [atlas(B,99),atlas(T,0.5)], [], [{**atlas(B,99),"name":town.DISTRICTS[T][0]}],
])
def test_partial_sliver_split_missing_or_unknown_geography_withholds(hits):
    z = report(BROUGHTON,hits)["zoning_feasibility"]
    assert "Adopted district standards" not in str(z)
    assert not z["conditional_paths"] and z["base_district"] is None


def test_three_town_application_does_not_inherit_boundary_or_approval():
    z = report(PROJECT,[atlas(T,.5395)])["zoning_feasibility"]
    refs = str(z["marblehead_references"])
    assert "299 Salem Street" in refs and "2 Vinnin Street" in refs and "not an approval" in refs
    assert "Adopted district standards" not in refs
    for other in (TEDESCO,{**PROJECT,"loc_id":TEDESCO["loc_id"]},
                  {**PROJECT,"assessor_site_address":"202 TEDESCO ST"}):
        assert "Separate pending" not in str(report(other,[atlas(T,99)])["zoning_feasibility"])


def test_exact_civic_parcel_range_no_aliases():
    attr={"CITY":"MARBLEHEAD","ADDR_NUM":"1-3","FULL_STR":"BROUGHTON RD",
          "SITE_ADDR":"1 3 BROUGHTON RD","MAP_PAR_ID":BROUGHTON["parcel_number"],
          "LOC_ID":BROUGHTON["loc_id"],"POLY_TYPE":"FEE"}
    geom={"rings":[list(box(-7888716,5230693,-7888704,5230705).exterior.coords)]}
    row={"attributes":attr,"geometry":geom}
    async def lookup(rows,address):
        def handler(req):
            where=parse_qs(req.url.query.decode())["where"][0]
            if address.startswith(("1-3 ","1 3 ","1–3 ","1 - 3 ")):
                assert "ADDR_NUM = '1-3'" in where
            return httpx.Response(200,json={"features":rows,"spatialReference":{"wkid":3857}})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await mun.marblehead_parcel(c,address+", Marblehead, MA")
    for a in ("1-3 Broughton Rd","1 3 Broughton Road","1–3 Broughton Rd","1 - 3 Broughton Rd"):
        assert asyncio.run(lookup([row],a))[0]["parcel_number"]=="61-27-0"
    for a in ("1 Broughton Rd","3 Broughton Rd","1-5 Broughton Rd","3-1 Broughton Rd",
              "1-3 Broughton Ln","1-3 Broughton Rd Unit 1","1-3 Broughton Rd #3"):
        assert asyncio.run(lookup([row],a)) is None
    assert asyncio.run(lookup([row,row],"1-3 Broughton Rd")) is None
    conflict={"attributes":{**attr,"SITE_ADDR":"1 5 BROUGHTON RD"},"geometry":geom}
    assert asyncio.run(lookup([conflict],"1-3 Broughton Rd")) is None
