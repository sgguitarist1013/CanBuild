import asyncio

import httpx
from shapely.geometry import box

import danvers_zoning as town
import municipal_zoning as municipal
from research_pipeline import public_report


def test_conventional_reference_uses_type_not_numeric_id_and_unions_same_district():
    lot = box(0, 0, 100, 100)
    r = {"TYPE": "R1", "DESCRIPT": "Residential I", "ZONE_ID": 20}
    c = {"TYPE": "C3", "DESCRIPT": "Commercial III", "ZONE_ID": 31}
    assert town.conventional([(r, box(0, 0, 65, 100), 6500), (r, box(65, 0, 99, 100), 3400)], lot) == {
        "state": "historical_match", "district": "R1", "district_description": "Residential I"}
    for rows in ([(r, box(0, 0, 97, 100), 9700), (r, box(0, 0, 21, 100), 2100)],
                 [(r, box(0, 0, 60, 100), 6000), (c, box(60, 0, 100, 100), 4000)],
                 [({"ZONE_ID": 20}, lot, 10000)]):
        assert town.conventional(rows, lot) == {"state": "split_or_unmatched"}
    assert town.conventional(None, lot) == {"state": "unavailable"}


def test_flood_positive_separate_from_undated_base_and_zone_x_never_claimed_hazard():
    lot = box(0, 0, 100, 100)
    assert town.flood_layer([], lot)["status"] == "unavailable"
    x = ({"FLD_ZONE": "X", "SFHA_TF": "F"}, lot, 10000)
    ae = ({"FLD_ZONE": "AE", "SFHA_TF": "T"}, box(0, 0, 30, 100), 3000)
    assert town.flood_layer([x], lot)["status"] == "none_in_this_layer"
    layer = town.flood_layer([ae, x], lot)
    assert layer["mapped_overlays"][0]["intersection"] == "part"
    assert "Zone AE" in layer["mapped_overlays"][0]["name"]
    assert town.flood_layer([({"FLD_ZONE": "AE"}, lot, 10000)], lot)["status"] == "unavailable"


def test_exact_massgis_address_requires_complete_civic_and_single_fee():
    row = {"attributes": {"CITY": "DANVERS", "ADDR_NUM": "10", "FULL_STR": "ELM ST", "SITE_ADDR": "10  ELM ST",
                          "MAP_PAR_ID": "043 339", "LOC_ID": "F_808157_3031380", "POLY_TYPE": "FEE"},
           "geometry": {"rings": [[[-7896500, 5245970], [-7896500, 5245990], [-7896480, 5245990],
                                   [-7896480, 5245970], [-7896500, 5245970]]]}}
    async def go(rows, address):
        calls = []
        def response(req):
            calls.append(req)
            return httpx.Response(200, json={"spatialReference": {"wkid": 3857}, "features": rows})
        async with httpx.AsyncClient(transport=httpx.MockTransport(response)) as client:
            return await municipal.danvers_parcel(client, address), calls
    result, calls = asyncio.run(go([row], "10 Elm Street, Danvers, MA"))
    assert result and result[0]["parcel_number"] == "043 339"
    assert len(calls) == 1 and "CITY = 'DANVERS'" in calls[0].url.params["where"]
    for rows, civic in (([row, row], "10 Elm Street"), ([row], "10–12 Elm Street"), ([row], "10 Elm Street Unit 2")):
        assert asyncio.run(go(rows, civic + ", Danvers, MA"))[0] is None


def test_split_state_rules_are_distinct_and_never_claim_current_entitlement():
    mapped = {"source_url": town.BASE, "state": "historical_match", "district": "C1A",
              "district_description": "Commercial IA"}
    parcel = {"type": "FEE", "parcel_number": "043 398", "full_number": "043 398",
              "loc_id": "F_807759_3031994", "assessor_site_address": "5 CHERRY ST"}
    atlas = {"source_url": municipal.ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
             "districts": [{"code": "71DTC-C", "name": "DTC-C", "parcel_overlap_pct": 3, "modeled_units": 100},
                           {"code": "71DTC-LW", "name": "DTC-LW", "parcel_overlap_pct": 94}]}
    report = {"municipality_match": {"municipality": "Danvers"}, "parcel": parcel,
              "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
              "danvers_map": mapped, "multifamily_screen": atlas}
    r = public_report(report)
    z = r["zoning_feasibility"]
    assert not r["ready"] and "mapped_zoning" not in r
    assert z["base_district"] is None and z["conditional_paths"] == []
    refs = z["danvers_references"]
    assert "C1A" in refs[0]["summary"] and "not verified current base zoning" in refs[0]["summary"]
    assert "More than one State district" in refs[1]["summary"]
    assert "mixed-use building type by special permit" in refs[3]["summary"]
    assert "modeled_units" not in str(z)
    assert municipal.coverage("DANVERS")["base_map_status"] == "historical_reference"
    for bad in ({"loc_id": "F_00000_0000000"}, {"type": "UNIT"}, {"full_number": "043 339"}):
        w = public_report({**report, "parcel": {**parcel, **bad}})
        assert not (w.get("zoning_feasibility") or {}).get("danvers_references")


def test_exact_local_case_minutes_do_not_become_signed_or_parcel_wide_capacity():
    h = {"type": "FEE", "parcel_number": "043 405", "full_number": "043 405",
         "loc_id": "F_807405_3032365", "assessor_site_address": "6  HOBART ST"}
    r = town.case_reference(h)
    assert "DTC-C" in r["summary"] and "Hobart and Locust Street" in r["summary"]
    assert "not a signed recorded approval" in r["summary"]
    assert town.case_reference({**h, "assessor_site_address": "8 Hobart St"}) is None
    assert town.case_reference({**h, "loc_id": "F_807405_3032366"}) is None
    for lot, loc, number, district in (("043 543", "F_806847_3033030", 156, "I-1"),
                                       ("043 544", "F_806866_3033171", 158, "R-1")):
        m = town.case_reference({**h, "parcel_number": lot, "full_number": lot, "loc_id": loc,
                                "assessor_site_address": f"{number} Maple St"})
        assert district in m["summary"] and "not an individual-lot yield" in m["summary"]
