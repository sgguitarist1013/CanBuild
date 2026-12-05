import asyncio

import httpx
import pytest
from shapely.geometry import box

import plymouth_zoning as town
from municipal_zoning import ATLAS_SOURCE, coverage, plymouth_lookup, to_ground
from research_pipeline import public_report

SITE = {"type": "FEE", "parcel_number": "077D-000-010-415", "full_number": "077D-000-010-415",
        "loc_id": "F_900702_2782311", "assessor_site_address": "4 MERCHANTS ROW"}
LOCAL = {"parcels_polygon_MAP_PAR_ID": SITE["parcel_number"], "parcels_polygon_POLY_TYPE": None,
         "CAMA_Street": "4", "CAMA_StreetName": "MERCHANTS ROW", "CAMA_CondoUnit": ""}


def report(review, state=None, parcel=SITE):
    return public_report({"municipality_match": {"municipality": "Plymouth"}, "parcel": parcel,
                          "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
                          "plymouth_map": review, "multifamily_screen": state,
                          "zoning": {"district": review["district"], "source_url": town.SOURCE,
                                     "historical_reference": True}})


def test_town_requires_exact_map_and_civic_noncondo():
    assert town.town_match(LOCAL, SITE)
    assert not town.town_match({**LOCAL, "CAMA_Street": "2"}, SITE)
    assert not town.town_match({**LOCAL, "CAMA_CondoUnit": "1"}, SITE)
    assert not town.town_match({**LOCAL, "CAMA_Street": "4A"}, SITE)
    assert not town.town_match(LOCAL, {**SITE, "type": "CONDO"})


def test_dated_base_and_named_layer_checks_are_not_current_entitlement():
    parcel = box(0, 0, 100, 100)
    base = [({"CODE": "RR"}, parcel, 10000)]
    half = box(0, 0, 50, 100)
    review = town.map_review(base, {"obery": [], "zone_ii": [({}, half, 5000)] * 2}, parcel)
    r = report(review)
    assert coverage("Plymouth")["base_map_status"] == "historical_reference"
    assert r["historical_zoning_reference"]["district_name"] == "RR"
    assert not r["ready"] and "mapped_zoning" not in r
    z = r["zoning_feasibility"]
    assert z["base_district"] is None and z["base_concept"] is None
    checks = {x["name"]: x for x in z["geographic_layer_checks"]}
    assert checks["Obery Street Overlay District"]["status"] == "none_in_this_layer"
    assert checks["Historic District"]["status"] == "unavailable"
    assert checks["Aquifer Protection Area 2 / Zone II"]["mapped_overlays"][0]["intersection"] == "part"


def test_split_base_and_five_story_sliver_do_not_assign_dimensions():
    parcel = box(0, 0, 100, 100)
    review = town.map_review([({"CODE": "RR"}, box(0, 0, 89, 100), 8900),
                              ({"CODE": "HC"}, box(89, 0, 100, 100), 1100)],
                             {"five_story": [({}, box(0, 0, .5, 100), 50)]}, parcel)
    r = report(review)
    assert "historical_zoning_reference" not in r and "mapped_zoning" not in r
    z = r["zoning_feasibility"]
    assert not z["conditional_paths"] and "single Town base" in z["plymouth_references"][0]["title"]
    hit = next(x for x in z["geographic_layer_checks"] if x["name"] == "Five-Story Overlay")["mapped_overlays"][0]
    assert hit["intersection"] == "boundary_or_sliver" and "No five-story height" in hit["effect"]


@pytest.mark.parametrize(("code", "raw", "town_name"), [
    ("239PH", "Subdistrict 4: Plaza Way", "Subdistrict 4: Pinehills"),
    ("239Plaza", "Subdistrict 3: Pinehills", "Subdistrict 3: Plaza Way"),
])
def test_state_swapped_labels_preserved_but_never_supply_dimensional_rules(code, raw, town_name):
    r = report(town.empty_review(), {"status": "Mapped Section 3A district intersection", "source_url": ATLAS_SOURCE,
                                    "districts": [{"code": code, "name": raw, "parcel_overlap_pct": 100}]})
    z = r["zoning_feasibility"]
    hit = z["geographic_layer_checks"][-1]["mapped_overlays"][0]
    assert hit["name"] == raw and town_name in hit["effect"]
    assert "Do not apply parcel-wide dimensions" in hit["effect"]
    assert z["plymouth_references"][-1]["source_url"] == town.TOWN_CHANGE
    assert z["base_district"] is None and not z["conditional_paths"] and not r["ready"]


def test_geometric_overlap_must_reconcile_in_both_directions():
    lat = 41.9
    x, y = -7869000, 5138000
    geom = {"rings": [[[x, y], [x, y+40], [x+41, y+40], [x+41, y], [x, y]]]}
    calls = []
    def transport(req):
        calls.append(req)
        return httpx.Response(200, json={"spatialReference": {"wkid": 3857}, "features": [
            {"attributes": LOCAL, "geometry": geom}]})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
            return await plymouth_lookup(client, to_ground(box(x, y, x+40, y+40), lat), lat, SITE)
    r = asyncio.run(run())
    assert len(calls) == 1 and "MAP_PAR_ID" in calls[0].url.params["where"]
    assert not r["plymouth_map"]["fee_matched"] and r["zoning"] is None and "do not reconcile" in r["status"]
