import asyncio
import httpx
import pytest
from shapely.geometry import box

import braintree_zoning as b
from municipal_zoning import ATLAS_SOURCE, SERVICE, braintree_parcel, coverage
from research_pipeline import public_report

LOT = box(0, 0, 100, 100)
P = {"type": "FEE", "parcel_number": "2089 0 22", "full_number": "2089 0 22",
     "loc_id": "F_785068_2905068", "assessor_site_address": "250  GRANITE ST"}


def rows(code, field="LAYER", geometry=LOT):
    return [({field: code}, geometry, geometry.intersection(LOT).area)]


def publish(review, p=P, zone="HBD", **kw):
    return public_report({"address": p["assessor_site_address"], "municipality_match": {"municipality": "Braintree"},
                          "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
                          "parcel": p, "zoning": {"district": zone, "source_url": b.SOURCE,
                                                 "match_method": "At least 98% selected-parcel polygon coverage"},
                          "braintree_map": review, **kw})


def test_duplicate_base_polygons_do_not_turn_split_mall_into_verified_single_district():
    hbd = rows("HBD", geometry=box(0,0,96,100))
    r = publish(b.map_review(hbd + hbd + rows("ResB", geometry=box(96,0,100,100)),
                {"planned": rows("PUD", "LABEL", box(0,0,8,100))}, LOT))
    z = r["zoning_feasibility"]
    assert z["base_district"] is None and "mapped_zoning" not in r
    assert z["geographic_layer_checks"][2]["mapped_overlays"][0]["intersection"] == "part"
    project = z["braintree_case_references"][0]
    assert "325-dwelling plan" in project["summary"] and "combined site" in project["summary"]
    assert project["source_url"] == b.PROJECT
    assert not r["ready"] and not z["conditional_paths"] and "as_is_market_range" not in r
    assert coverage("Braintree")["base_map_status"] == "municipal_snapshot"


@pytest.mark.parametrize("p", [
    P | {"loc_id": "F_785068_2905069"}, P | {"assessor_site_address": "251 GRANITE ST"},
    P | {"type": "CONDO"}, P | {"full_number": "2089 0 23"},
])
def test_signed_group_does_not_leak_to_neighbor_or_condo(p):
    r = publish(b.map_review(rows("HBD"), {"planned": rows("PUD", "LABEL")}, LOT), p)
    assert not r.get("zoning_feasibility", {}).get("braintree_case_references")


@pytest.mark.parametrize(("code", "min_lot", "density", "cap"),
                         [("MBTA 1","25,000",30,325),("MBTA 2","25,000",30,325),
                          ("MBTA 3","5,000",35,150),("MBTA 4","5,000",40,150)])
def test_local_subdistrict_rules_and_adopted_flood_review_not_site_clearance(code,min_lot,density,cap):
    p = P | {"parcel_number":"1007 0 7", "full_number":"1007 0 7", "loc_id":"F_790359_2898082",
             "assessor_site_address":"110 HANCOCK ST"}
    r = publish(b.map_review(rows("COMM"), {"transit": rows(code,"LABEL"), "village": []}, LOT), p, "COMM")
    z = r["zoning_feasibility"]
    assert z["base_district"] == "COMM" and not r["ready"] and "base_zoning_unit_rule" not in r
    rule = z["conditional_paths"][0]["summary"]
    assert f"{min_lot} sq ft" in rule and f"{density} units per acre" in rule and f"{cap}-unit" in rule
    assert "not this parcel's yield" in rule
    assert z["braintree_case_references"][0]["source_url"] == b.FLOOD
    assert "does not confirm this parcel's flood exposure" in z["braintree_case_references"][0]["summary"]
    assert z["geographic_layer_checks"][1]["status"] == "none_in_this_layer"
    assert z["geographic_layer_checks"][3]["status"] == "unavailable"


@pytest.mark.parametrize("overlay", [
    rows("UNKNOWN","LABEL"), rows("MBTA 3","LABEL",box(0,0,97,100)), rows("MBTA 3","LABEL")+rows("MBTA 4","LABEL"),
])
def test_state_hit_only_or_local_ambiguity_never_grants_path(overlay):
    a = {"source_url": ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
         "districts": [{"code": "40RL2", "name": "Redline 2", "parcel_overlap_pct": 100}]}
    r = publish(b.map_review(rows("HBD"), {"transit": overlay}, LOT), multifamily_screen=a)
    assert not r["zoning_feasibility"]["conditional_paths"]


@pytest.mark.parametrize(("same", "moved", "expect"), [
    (True, False, True), (True, True, False), (False, False, False)
])
def test_only_identical_state_fee_records_can_collapse(same,moved,expect):
    async def run():
        def feature(lot,x):
            return {"attributes": {"MAP_PAR_ID": lot,"LOC_ID": P["loc_id"],"POLY_TYPE":"FEE", "CITY":"BRAINTREE",
                                    "ADDR_NUM":"250","SITE_ADDR":"250  GRANITE ST","FULL_STR":"GRANITE ST","FY":2025},
                    "geometry": {"rings":[[[x,5193000],[x,5193025],[x+25,5193025],[x+25,5193000],[x,5193000]]]}}
        async def handler(req):
            assert str(req.url).startswith(SERVICE)
            return httpx.Response(200,json={"spatialReference":{"wkid":3857},"features":[
                feature("2089 0 22",-7906500),feature("2089 0 22" if same else "2089 0 23",-7906460 if moved else -7906500)]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await braintree_parcel(c,"250 Granite Street, Braintree, MA")
    assert (asyncio.run(run()) is not None)==expect


def test_city_and_state_address_comparison_rejects_unit_alias():
    assert b.same_civic("17  MYRTLE AV", "17 MYRTLE AVE ")
    assert not b.same_civic("250 UNIT 3 GROSSMAN DR", "250 GROSSMAN DR")
    assert not b.same_civic("COMMERCIAL ST", "25 COMMERCIAL ST")
