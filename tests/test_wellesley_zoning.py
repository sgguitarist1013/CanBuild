import asyncio

import httpx
from shapely.geometry import box

from municipal_zoning import coverage, esri_polygon, to_ground, wellesley_lookup, wellesley_street
from research_pipeline import public_report
import wellesley_zoning as w

MASSGIS = "MassGIS address-verified parcel record; not a legal survey"
WESTON = {"parcel_number": "149-2", "full_number": "149-2", "loc_id": "F_710022_2933397",
          "type": "FEE", "assessor_site_address": "140 WESTON ROAD"}
LOCAL = box(0, 0, 100, 100)


def public(review, parcel=WESTON, *, verification=MASSGIS, city="Wellesley"):
    return public_report({"address": parcel["assessor_site_address"], "parcel": parcel,
                          "municipality_match": {"municipality": city}, "verification": {"parcel": verification},
                          "wellesley_map": review,
                          "zoning": {"district": review["district"], "source_url": w.SOURCE,
                                     "match_method": "At least 98% selected-parcel polygon coverage"}})


def test_exact_rio_and_water_full_intersections_and_scoped_base_rule():
    review = w.map_review([("GR", LOCAL)] * 2, [(w.RIO, LOCAL), (w.WATER, LOCAL)], LOCAL)
    p = public(review)
    screen = p["zoning_feasibility"]
    assert screen["base_district"] == "GR" and "two-unit dwelling or duplex" in screen["base_concept"]["summary"]
    assert "7,000 sq ft of lot per unit" in screen["base_dimensions"]["summary"]
    assert screen["wellesley_rio_amendment"]["source_url"] == w.RIO_NOTICE
    assert "does not grant a special permit" in screen["wellesley_rio_amendment"]["summary"]
    hits = screen["geographic_overlay_check"]["mapped_overlays"]
    assert {h["name"] for h in hits if h["intersection"] == "most_or_all"} == {w.RIO, w.WATER}
    assert all(h["coverage_pct_approx"] == 100 and h["effect"] for h in hits)
    assert not p["ready"] and "base_zoning_unit_rule" not in p and "as_is_market_range" not in p


def test_overlay_survives_split_base_but_boundary_touch_does_not_supply_rules():
    cedar = {"parcel_number": "15-6", "full_number": "15-6", "type": "FEE",
             "loc_id": "F_724956_2939827", "assessor_site_address": "150 CEDAR STREET"}
    review = w.map_review([("SR15", box(0, 0, 94, 100)), ("Bus", box(94, 0, 100, 100))],
                          [(w.RIO, LOCAL), (w.WATER, box(100, 0, 120, 100))], LOCAL)
    p = public(review, cedar)
    z = p["zoning_feasibility"]
    assert z["base_district"] is None and "mapped_zoning" not in p
    assert z["wellesley_rio_amendment"]["source_url"] == w.RIO_NOTICE
    water = next(h for h in z["geographic_overlay_check"]["mapped_overlays"] if h["name"] == w.WATER)
    assert water == {"name": w.WATER, "coverage_pct_approx": 0.0, "intersection": "boundary_or_sliver"}


def test_unknown_conflict_missing_and_duplicate_layers_fail_independently():
    assert w.map_review([("GR", box(0, 0, 70, 100))] * 3, [], LOCAL)["district"] is None
    assert w.map_review([("GR", LOCAL), ("Bus", box(0, 0, 2, 100))], [], LOCAL)["district"] is None
    actual = w.map_review([("unknown", LOCAL)], [(w.WATER, LOCAL)], LOCAL)
    assert actual["state"] == "unavailable" and actual["overlay_status"] == "mapped_intersections"
    actual = w.map_review([("SR10", LOCAL)], [("unknown", LOCAL)], LOCAL)
    assert actual["district"] == "SR10" and actual["overlay_status"] == "unavailable"
    assert w.map_review([("SR10", LOCAL)], [], LOCAL)["overlay_status"] == "none_in_this_layer"
    actual = w.map_review([("GR", LOCAL)], [(w.WATER, box(101, 0, 103, 100))], LOCAL)
    assert actual["overlay_status"] == "none_in_this_layer"


def test_exact_signed_exception_cannot_inherit_and_map_source_is_required():
    r = w.map_review([("GR", LOCAL)], [(w.RIO, LOCAL)], LOCAL)
    for field, value in [("loc_id", "F_710022_2933398"), ("parcel_number", "149-4"),
                         ("assessor_site_address", "140 WESTON ROAD UNIT 1"), ("type", "ROW")]:
        assert "wellesley_rio_amendment" not in public(r, {**WESTON, field: value}).get("zoning_feasibility", {})
    for city, verify in [("Needham", MASSGIS), ("Wellesley", "unverified")]:
        assert "wellesley_rio_amendment" not in public(r, city=city, verification=verify).get("zoning_feasibility", {})
    assert "mapped_zoning" not in public({**r, "source_url": "https://example.org"})
    registered = coverage("Wellesley")
    assert registered["base_zoning_connected"] and registered["map_url"] == w.SOURCE
    assert wellesley_street("140 Weston Rd, Wellesley, MA 02482") == "140 Weston Rd"
    assert not wellesley_street("140 Weston Rd, Weston, MA")


def test_town_query_identity_allows_empty_overlay_but_not_wrong_projection():
    official_ring = [[-7937260, 5208120], [-7937260, 5208220], [-7937160, 5208220],
                     [-7937160, 5208120], [-7937260, 5208120]]
    geom = {"rings": [official_ring]}
    town_attrs = {"MapBlockLot": "149-2", "LocationID": "F_710022_2933397", "PolyType": "FEE",
                  "PropertyAddress": "140 WESTON ROAD"}
    sr = {"wkid": 102100, "latestWkid": 3857}
    urls = []

    async def lookup(*, town_changes=None, overlay=None, base_sr=sr, selected=None):
        def handle(req):
            url = str(req.url).split("?")[0]
            urls.append(url)
            if url == w.PARCEL_SOURCE + "/query":
                assert "LocationID" in req.url.params["where"] and "149-2" in req.url.params["where"]
                return httpx.Response(200, json={"spatialReference": sr, "features": [
                    {"attributes": {**town_attrs, **(town_changes or {})}, "geometry": geom}]})
            if url == w.SOURCE + "/query":
                return httpx.Response(200, json={"spatialReference": base_sr, "features": [
                    {"attributes": {"ZoningCode": "GR"}, "geometry": geom}]})
            assert url == w.OVERLAY_SOURCE + "/query"
            return httpx.Response(200, json=overlay if overlay is not None else {"features": []})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as c:
            return await wellesley_lookup(c, selected if selected is not None else to_ground(esri_polygon(geom), 42.3), 42.3, WESTON)

    r = asyncio.run(lookup())["wellesley_map"]
    assert r["district"] == "GR" and r["overlay_status"] == "none_in_this_layer"
    assert asyncio.run(lookup(base_sr={"wkid": 2249}))["wellesley_map"]["district"] is None
    assert asyncio.run(lookup(overlay={"error": {"code": 500}}))["wellesley_map"]["district"] == "GR"
    for kwargs in ({"town_changes": {"PropertyAddress": "140 WESTON ROAD UNIT 1"}}, {"selected": LOCAL}):
        urls.clear()
        assert asyncio.run(lookup(**kwargs))["zoning"] is None
        assert urls == [w.PARCEL_SOURCE + "/query"]
