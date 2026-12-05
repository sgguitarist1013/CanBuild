import asyncio

import pytest

import httpx
from municipal_zoning import coverage, needham_parcel, needham_street
from needham_zoning import AG_APPROVAL, AG_LOOKUP, TOWN_RESULTS, exact_amendment
from research_pipeline import public_report

MASSGIS = "MassGIS address-verified parcel record; not a legal survey"
EXACT = {"parcel_number": "1990470000100000", "full_number": "1990470000100000",
         "type": "FEE", "loc_id": "F_728106_2927152", "assessor_site_address": "888 GREAT PLAIN AVE"}


def published(*, fields=None, town="Needham", verification=MASSGIS):
    return public_report({
        "address": "888 GREAT PLAIN AVE", "municipality_match": {"municipality": town},
        "verification": {"parcel": verification},
        "parcel": {**EXACT, **(fields or {})},
        "zoning": {"district": "CB", "source_url": TOWN_RESULTS,
                   "match_method": "At least 98% selected-parcel polygon coverage"},
    })


def test_needham_shows_exact_approval_without_current_base_or_active_overlay():
    result = published()
    screen = result["zoning_feasibility"]
    order = screen["needham_amendment"]
    assert order["approval_case"] == "12390" and order["approval_date"] == "2026-10-21"
    assert order["approval_url"] == AG_APPROVAL and order["approval_lookup_url"] == AG_LOOKUP
    assert order["effective_status"] == "posting_or_publication_unverified"
    assert "Parcel 1" in order["summary"] and "Needham Center Overlay" in order["summary"]
    assert "20 feet" in order["review_reference"]["summary"]
    assert "project approval" in order["review_reference"]["summary"]
    assert screen["geographic_overlay_check"]["status"] == "unavailable"
    assert screen["geographic_overlay_check"]["mapped_overlays"] == []
    assert screen["base_district"] is None and screen["base_concept"] is None
    assert screen["conditional_paths"] == []
    assert "mapped_zoning" not in result and result["ready"] is False
    assert coverage("Needham")["base_map_status"] == "not_connected"


@pytest.mark.parametrize("fields", [
    {"type": "ROW"}, {"loc_id": "F_727490_2927451"}, {"full_number": "1990510000100000"},
    {"assessor_site_address": "888R GREAT PLAIN AVE"}, {"parcel_number": "1990510000100000"},
])
def test_needham_never_inherits_order_from_address_or_neighbor(fields):
    assert exact_amendment({**EXACT, **fields}) is None
    assert "needham_amendment" not in published(fields=fields).get("zoning_feasibility", {})


def test_needham_wrong_town_and_geocoder_without_civic_verification():
    assert "needham_amendment" not in published(town="Wellesley").get("zoning_feasibility", {})
    assert "needham_amendment" not in published(verification="unverified").get("zoning_feasibility", {})
    assert needham_street("888 Great Plain Avenue, Needham, MA 02492") == "888 Great Plain Avenue"
    assert needham_street("888 Great Plain Avenue, Needham Heights, MA") is None
    assert needham_street("888 Great Plain Avenue, Wellesley, MA") is None
    assert asyncio.run(needham_parcel(None, "Great Plain Avenue, Needham, MA")) is None


def test_needham_massgis_exact_unique_civic_row(monkeypatch):
    from municipal_zoning import SERVICE
    from shapely.geometry import Polygon
    from municipal_zoning import math

    project = lambda lon, lat: [6378137 * math.radians(lon),
                               6378137 * math.asinh(math.tan(math.radians(lat)))]
    shell = [project(lon, lat) for lon, lat in Polygon([
        (-71.2350, 42.2800), (-71.2350, 42.2803),
        (-71.2347, 42.2803), (-71.2347, 42.2800)]).exterior.coords]
    row = {"attributes": {"MAP_PAR_ID": EXACT["parcel_number"], "LOC_ID": EXACT["loc_id"],
                          "POLY_TYPE": "FEE", "SITE_ADDR": "888 GREAT PLAIN AVE", "ADDR_NUM": "888",
                          "FULL_STR": "GREAT PLAIN AVE", "CITY": "NEEDHAM", "FY": 2027},
           "geometry": {"rings": [shell]}}
    async def run(features):
        def respond(request):
            assert str(request.url).startswith(SERVICE)
            assert request.url.params["where"] == (
                "ADDR_NUM = '888' AND CITY = 'NEEDHAM' AND POLY_TYPE = 'FEE' "
                "AND FULL_STR IN ('GREAT PLAIN AV','GREAT PLAIN AVE','GREAT PLAIN AVENUE')"
            )
            return httpx.Response(200, json={"spatialReference": {"wkid": 3857}, "features": features})
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            return await needham_parcel(client, "888 Great Plain Avenue, Needham, MA")
    parcel, _, label, *_ = asyncio.run(run([row]))
    assert exact_amendment(parcel) and label == "888 Great Plain Ave, Needham, MA"
    assert asyncio.run(run([row, row])) is None
