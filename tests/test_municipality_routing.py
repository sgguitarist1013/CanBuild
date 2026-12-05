import asyncio
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

import app as server


def census_match(locality, subdivision, basename=None):
    return {
        "matchedAddress": f"367 MAIN ST, {locality}, MA",
        "addressComponents": {
            "city": locality, "state": "MA", "streetName": "MAIN", "suffixType": "ST",
        },
        "coordinates": {"x": -70.286, "y": 41.652},
        "geographies": {"County Subdivisions": [
            {"STATE": "25", "NAME": subdivision, "BASENAME": basename},
        ]} if subdivision else {},
    }


@pytest.mark.parametrize(("locality", "subdivision", "basename", "expected"), [
    ("HYANNIS", "Barnstable Town city", "Barnstable Town", "BARNSTABLE"),
    ("DORCHESTER", "Boston city", "Boston", "BOSTON"),
    ("NORTH CHELMSFORD", "Chelmsford town", None, "CHELMSFORD"),
    ("CHESTNUT HILL", "Newton city", "Newton", "NEWTON"),
    ("MANCHESTER", "Manchester-by-the-Sea town", "Manchester-by-the-Sea", "MANCHESTER-BY-THE-SEA"),
])
def test_county_subdivision_precedes_mailing_locality(locality, subdivision, basename, expected):
    assert server.municipality_for_match(census_match(locality, subdivision, basename)) == (
        expected, "Census municipal boundary",
    )


def test_missing_boundary_only_falls_back_to_recognized_municipality():
    assert server.municipality_for_match(census_match("PITTSFIELD", None)) == (
        "PITTSFIELD", "Census address locality",
    )
    assert server.municipality_for_match(census_match("HYANNIS", None)) == ("", None)


@pytest.fixture
def mock_census(monkeypatch):
    def configure(matches):
        async def respond(request):
            assert str(request.url.copy_with(query=None)) == server.CENSUS
            assert request.url.params["layers"] == "County Subdivisions"
            return httpx.Response(200, json={"result": {"addressMatches": matches}})

        client_class = httpx.AsyncClient

        def make_client(**kwargs):
            return client_class(transport=httpx.MockTransport(respond), **kwargs)

        monkeypatch.setattr(server.httpx, "AsyncClient", make_client)

    return configure


def test_hyannis_uses_exact_barnstable_parcel_zoning_and_deed_route(monkeypatch, mock_census):
    mock_census([census_match("HYANNIS", "Barnstable Town city", "Barnstable Town")])
    from shapely.geometry import box
    parcel = {"type":"FEE","parcel_number":"326_021","full_number":"326_021","loc_id":"F_988855_2700539",
              "assessor_site_address":"367 MAIN STREET (HYANNIS), HYANNIS","fiscal_year":2026}
    shape = box(0,0,100,100)
    exact = AsyncMock(return_value=(parcel,shape,"367 Main Street, Hyannis, MA",-70.28,41.65))
    monkeypatch.setattr(server.municipal_zoning,"barnstable_parcel",exact)
    old_resolver = AsyncMock(side_effect=AssertionError("must use the exact Barnstable village parcel"))
    monkeypatch.setattr(server,"resolve_parcel",old_resolver)
    municipal = AsyncMock(return_value={"zoning":None,"constraints":[],"review":None})
    monkeypatch.setattr(server.municipal_zoning,"lookup",municipal)
    atlas = AsyncMock(return_value={})
    monkeypatch.setattr(server.municipal_zoning, "multifamily_screen", atlas)
    sales = AsyncMock(return_value={"candidates": []})
    monkeypatch.setattr(server.ma_sales, "search", sales)
    research = AsyncMock(return_value={})
    monkeypatch.setattr(server, "search_zoning_sources", research)
    monkeypatch.setattr(server, "queue_registry_review", lambda *args: None)

    response = TestClient(server.app).get("/api/property", params={"address": "367 Main St, Hyannis, MA"})

    assert response.status_code == 200
    result = response.json()
    assert result["ready"] is False
    assert "address" not in result and "parcel" not in result
    assert result["parcel_record"]["parcel_number"] == "326_021"
    exact.assert_awaited_once()
    old_resolver.assert_not_awaited()
    assert municipal.await_args.args[1].upper() == "BARNSTABLE"
    assert atlas.await_args.args[1].upper() == research.await_args.args[0].upper() == "BARNSTABLE"
    sales.assert_not_awaited()  # Exact fee geometry does not establish a comparable building.
    assert server.registry.district_for("BARNSTABLE")["district"] == "Barnstable"


def test_conflicting_municipalities_require_a_more_specific_address(mock_census):
    mock_census([
        census_match("HYANNIS", "Barnstable Town city", "Barnstable Town"),
        census_match("CENTERVILLE", "Yarmouth town", "Yarmouth"),
    ])
    response = TestClient(server.app).get("/api/property", params={"address": "367 Main St, MA"})
    assert response.status_code == 409
    assert "multiple municipalities" in response.json()["detail"]


@pytest.mark.parametrize("wait_for_sales", [False, True])
def test_slow_assessor_sales_dont_delay_or_unlock_zoning(monkeypatch, mock_census, wait_for_sales):
    mock_census([census_match("CHICOPEE", "Chicopee city", "Chicopee")])
    parcel = {"parcel_number": "test-lot", "loc_id": "test-lot", "assessor_site_address": "367 Main St",
              "fiscal_year": 2026}
    monkeypatch.setattr(server, "resolve_parcel", AsyncMock(return_value=(parcel, {"use_description": "Single Family"}, None)))
    monkeypatch.setattr(server.municipal_zoning, "lookup", AsyncMock(return_value={
        "zoning": {"district": "ResB", "source_url": "https://www.chicopeema.gov/",
                   "match_method": "At least 98% selected-parcel polygon coverage", "snapshot_note": "Unverified amendments"},
        "constraints": [], "review": None,
    }))
    monkeypatch.setattr(server.municipal_zoning, "multifamily_screen", AsyncMock(return_value={}))
    monkeypatch.setattr(server, "search_zoning_sources", AsyncMock(return_value={}))
    monkeypatch.setattr(server, "queue_registry_review", lambda *args: None)
    monkeypatch.setattr(server, "PROPERTY_ASSESSOR_SALES_WAIT_SECONDS", .001)
    observed = {}
    guard = server.guard_report

    def capture(report):
        observed["sales"] = report["sales_research"]
        return guard(report)

    async def slow_sales(*args):
        try:
            await asyncio.sleep(.03)
            observed["completed"] = True
            return {"status": "Test source finished", "candidates": []}
        except asyncio.CancelledError:
            observed["cancelled"] = True
            raise

    monkeypatch.setattr(server, "guard_report", capture)
    monkeypatch.setattr(server.ma_sales, "search", slow_sales)
    response = TestClient(server.app).get("/api/property", params={"address": "367 Main St, Chicopee, MA",
                                                                  "wait_for_sales": wait_for_sales})
    assert response.status_code == 200
    assert response.json()["mapped_zoning"]["district"] == "ResB"
    assert response.json()["ready"] is False
    assert "as_is_market_range" not in response.json()
    if wait_for_sales:
        assert observed["completed"] and observed["sales"]["status"] == "Test source finished"
    else:
        assert observed["cancelled"] and observed["sales"]["truncated"]
