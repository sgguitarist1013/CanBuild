import asyncio
from copy import deepcopy

import httpx
import pytest
from shapely.geometry import Polygon

from concord_zoning import APPROVAL_URL
from municipal_zoning import ATLAS_SOURCE, concord_parcel, coverage, multifamily_screen, to_ground
from research_pipeline import public_report

MASSGIS = "MassGIS address-verified parcel record; not a legal survey"
PARCEL = {"parcel_number": "3809-101-71", "full_number": "3809-101-71", "type": "FEE",
          "loc_id": "F_687283_2991627", "assessor_site_address": "707 CONCORD GREENE"}
ATLAS = {"source_url": ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
         "districts": [{"code": "67BAA4", "name": "Subdistrict 4 - Baker Ave Area",
                        "municipal_submission_date": "2026-05-19", "parcel_overlap_pct": 99.9,
                        "district_cap_reported": 300}], "modeled_units": 300}


def published(parcel=None, atlas=None, *, verification=MASSGIS, city="Concord"):
    return public_report({
        "address": "707 Concord Greene", "parcel": parcel if parcel is not None else PARCEL,
        "municipality_match": {"municipality": city}, "verification": {"parcel": verification},
        "multifamily_screen": atlas if atlas is not None else ATLAS,
    })


@pytest.mark.parametrize("number", [707, 708])
def test_concord_separates_signed_overlay_from_base_or_condo_rights(number):
    r = published(PARCEL | {"assessor_site_address": f"{number} CONCORD GREENE"})
    assert r["ready"] is False and "mapped_zoning" not in r
    screen = r["zoning_feasibility"]
    assert screen["base_district"] is None and screen["geographic_overlay_check"]["status"] == "unavailable"
    a = screen["concord_overlay_approval"]
    assert a["approval_url"] == APPROVAL_URL and a["approval_case"] == "12257"
    assert "shared condominium parent parcel" in a["summary"]
    assert "rather than waived" in a["review_reference"]["summary"]
    assert "15 homes per acre" in a["development_reference"]["summary"]
    assert "modeled_units" not in r and "300" not in str(screen)
    assert not coverage("Concord")["base_zoning_connected"]


@pytest.mark.parametrize("change", [
    {"assessor_site_address": "1 BAKER AVE"}, {"assessor_site_address": "16 CONCORD GREENE"},
    {"loc_id": "F_688833_2993462"}, {"parcel_number": "3802-1"},
    {"full_number": "3809-101-71-X"}, {"type": "ROW"},
])
def test_concord_positive_not_copied_to_neighbors_or_inexact_accounts(change):
    assert "concord_overlay_approval" not in published(PARCEL | change).get("zoning_feasibility", {})


def test_concord_needs_fresh_signed_map_match_not_unverified_or_sliver():
    cases = [published(verification="unverified"), published(city="Lincoln")]
    for field, bad in (("parcel_overlap_pct", 1.1), ("code", "67ESA5"),
                       ("municipal_submission_date", "2026-03-10"), ("name", "A different overlay")):
        atlas = deepcopy(ATLAS)
        atlas["districts"][0][field] = bad
        cases.append(published(atlas=atlas))
    cases.append(published(atlas=ATLAS | {"districts": ATLAS["districts"] * 2}))
    assert all("concord_overlay_approval" not in x.get("zoning_feasibility", {}) for x in cases)
    assert asyncio.run(concord_parcel(None, "Concord Greene, Concord, MA")) is None


def test_concord_uses_a_bounded_get_and_intersects_the_real_parcel():
    # The candidate is inside the parcel's bounding box but outside its concave outline.
    x, y, lat = -7935000, 5225000, 42.46
    raw = Polygon([(x,y),(x+100,y),(x+100,y+10),(x+10,y+10),(x+10,y+100),(x,y+100)])
    ring = [[x+60,y+60],[x+70,y+60],[x+70,y+70],[x+60,y+70],[x+60,y+60]]

    async def check(wkid):
        def layer(request):
            assert request.method == "GET"
            assert request.url.params["geometryType"] == "esriGeometryEnvelope"
            assert len(request.url.params["geometry"].split(",")) == 4
            return httpx.Response(200, json={
                "spatialReference": {"wkid": wkid}, "features": [{"attributes": {
                    "MUNI":"Concord", "ZONECOD":"67BAA4", "ZONENAM":"Subdistrict 4 - Baker Ave Area"},
                    "geometry":{"rings":[ring]}}]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(layer)) as client:
            return await multifamily_screen(client, "Concord", to_ground(raw, lat), lat, PARCEL["loc_id"])

    exact = asyncio.run(check(3857))
    assert exact["status"] == "No district matched in the published state atlas" and exact["districts"] == []
    assert asyncio.run(check(4326))["status"] == "State atlas temporarily unavailable"
