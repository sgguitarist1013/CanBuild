import asyncio
from datetime import date

import httpx
import pytest
from shapely.geometry import box

import municipal_zoning as municipal
import mvpc_zoning as mvpc
from research_pipeline import public_report


@pytest.mark.parametrize("bad", [0, 45412, 1142026, 20260230, 20260500, 20990101, None, True, "20260205", 20260205.4, float("inf")])
def test_source_dates_fail_closed(bad):
    assert mvpc.map_date(bad) is None


def test_full_valid_date_even_when_latest_edit_is_not_a_date():
    assert date.fromisoformat(mvpc.map_date(20260205)) == date(2026, 2, 5)


def row(city, geo, *, code="SRA", name="Single Residence A", date_=20240624, extra=None):
    attrs = {"TOWN": city.title(), "TOWNNUM": mvpc.TOWNS[city], "TOWNZONE": code, "ZONE_NAME": name, "CURR_AS_OF": date_}
    return {"attributes": {**attrs, **(extra or {})}, "geometry": geo}


def identity(g, _):
    return g


def test_unique_base_dated_and_null_or_wrong_municipality_blocks_only_a_real_overlap():
    lot = box(0, 0, 100, 100)
    main = row("ANDOVER", lot)
    nearby = row("ANDOVER", box(101, 0, 120, 100), extra={"TOWNNUM": None})
    match = mvpc.base_match("ANDOVER", lot, [main, nearby], identity)
    assert match["historical_reference"] and not match["current_amendments_verified"]
    assert match["district"] == "SRA" and match["source_updated_at"] == "2024-06-24"
    for bad_id in (None, 10):
        with pytest.raises(ValueError, match="town identifier"):
            mvpc.base_match("ANDOVER", lot, [main, row("ANDOVER", box(99, 0, 120, 100), extra={"TOWNNUM": bad_id})], identity)
    split = [row("ANDOVER", box(0, 0, 58, 100)),
             row("ANDOVER", box(58, 0, 100, 100), code="IG", name="Industrial G")]
    assert mvpc.base_match("ANDOVER", lot, split, identity) is None
    assert mvpc.base_match("ANDOVER", lot, [row("ANDOVER", box(0, 0, 97.9, 100))], identity) is None
    assert mvpc.base_match("ANDOVER", lot, [main, row("ANDOVER", lot, date_=20250624)], identity) is None


def test_named_incentive_and_unknown_hits_not_treated_as_active():
    lot = box(0, 0, 100, 100)
    r = row("HAVERHILL", lot, extra={"OVCODE": "MRHID"})
    unnamed = row("HAVERHILL", lot, extra={"OVCODE": "OT"})
    layer = mvpc.overlay_layer("HAVERHILL", lot, [r, r, unnamed], identity)
    assert [o["name"] for o in layer["mapped_overlays"]] == ["Market Rate Housing Incentive District"]
    assert "not a zoning permission" in layer["mapped_overlays"][0]["effect"]
    assert "not classified" in layer["scope_note"]
    assert mvpc.overlay_layer("HAVERHILL", lot, [unnamed], identity)["status"] == "unavailable"


def test_lawrence_exact_address_lists_historical_base_and_independent_state_letter():
    city = "LAWRENCE"
    lot = box(0, 0, 100, 100)
    parcel = {"type": "FEE", "parcel_number": "65-0-12", "full_number": "65-0-12",
              "loc_id": "M_228826_939229", "assessor_site_address": "280 MERRIMACK ST"}
    zone = mvpc.base_match(city, lot, [row(city, lot, code="I-2", name="General Industrial District", date_=20160328)], identity)
    layer = mvpc.overlay_layer(city, lot, [row(city, lot, extra={"OVCODE": "MBTA"})], identity)
    atlas = {"source_url": municipal.ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
             "districts": [{"code": "149MFHOA", "name": "Multi-Family Housing Overlay District",
                            "parcel_overlap_pct": 100, "modeled_units": 100}]}
    r = public_report({"municipality_match": {"municipality": city.title()}, "parcel": parcel,
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "zoning": zone, "mvpc_layer": layer, "multifamily_screen": atlas})
    assert not r["ready"] and "mapped_zoning" not in r
    assert r["historical_zoning_reference"]["district_name"] == "I-2 (General Industrial District)"
    assert r["historical_zoning_reference"]["source_kind"] == "regional"
    z = r["zoning_feasibility"]
    assert z["base_district"] is None and z["conditional_paths"] == []
    assert "MBTA Community Development Overlay District" in z["mvpc_references"][0]["summary"]
    assert "modeled_units" not in str(z) and len(z["geographic_layer_checks"]) == 2
    assert all(municipal.coverage(city)["base_map_status"] == "historical_reference" for city in mvpc.TOWNS)


def test_duplicate_lawrence_fee_rows_fail_closed_before_geo_matching():
    a = {"MAP_PAR_ID": "26-2-1-152", "LOC_ID": "M_229407_939390", "POLY_TYPE": "FEE",
         "CITY": "LAWRENCE", "ADDR_NUM": "500", "SITE_ADDR": "500 MERRIMACK ST", "FULL_STR": "MERRIMACK ST"}
    def handle(req):
        return httpx.Response(200, json={"spatialReference": {"wkid": 3857},
            "features": [{"attributes": a}, {"attributes": a}, {"attributes": {**a, "SITE_ADDR": "500 MERRIMACK ST #1"}}]})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as c:
            return await municipal._massgis_civic_parcel(c, "500 Merrimack St, Lawrence, MA", "LAWRENCE")
    assert asyncio.run(run()) is None


def test_address_only_haverhill_uses_exact_civic_source_before_any_road_geocoder(monkeypatch):
    from fastapi.testclient import TestClient
    import app as server
    lot = box(0, 0, 100, 100)
    a = "4 Summer St, Haverhill, MA"
    parcel = {"type": "FEE", "parcel_number": "202-37-1", "full_number": "202-37-1",
              "loc_id": "F_769808_3108875", "assessor_site_address": "4 SUMMER ST"}
    async def fee(client, address, city):
        assert city == "HAVERHILL" and address == a
        return parcel, lot, a, -71.0767, 42.7782
    async def local(client, city, polygon, lat, record):
        assert city == "Haverhill" and polygon.equals(lot) and record == parcel
        dated = mvpc.base_match("HAVERHILL", lot, [
            row("HAVERHILL", lot, code="CC", name="Commercial Central", date_=20260205)
        ], identity)
        return {"zoning": dated, "constraints": [], "review": None}
    async def atlas(*args, **kwargs):
        return None
    async def external(self, url, *args, **kwargs):
        assert url != server.CENSUS, "Census may return the wrong municipality"
        return httpx.Response(503, request=httpx.Request("GET", url))
    monkeypatch.setattr(municipal, "_massgis_civic_parcel", fee)
    monkeypatch.setattr(municipal, "lookup", local)
    monkeypatch.setattr(municipal, "multifamily_screen", atlas)
    monkeypatch.setattr(httpx.AsyncClient, "get", external)
    response = TestClient(server.app).get("/api/property", params={"address": a})
    assert response.status_code == 200
    r = response.json()
    assert r["parcel_record"]["parcel_number"] == "202-37-1" and not r["ready"]
    assert r["historical_zoning_reference"]["map_date"] == "2026-02-05"


def test_address_service_error_is_not_a_missing_parcel(monkeypatch):
    from fastapi.testclient import TestClient
    import app as server
    async def fee(*args, **kwargs):
        raise httpx.ReadTimeout("Source unavailable")
    monkeypatch.setattr(municipal, "_massgis_civic_parcel", fee)
    response = TestClient(server.app).get("/api/property", params={"address": "4 Summer St, Haverhill, MA"})
    assert response.status_code == 503
