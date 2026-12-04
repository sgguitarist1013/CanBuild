from datetime import date
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

import app
import cambridge_new_build_leads as leads


@pytest.fixture
def anyio_backend():
    return "asyncio"


def permit(id="1213857", mbl="36-241", address="51 Porter St", **extra):
    return {"id": id, "mbl": mbl, "full_address": address + ", Cambridge, MA 02141",
            "issue_date": "2026-09-14T00:00:00", "status": "Active", "permit_type": leads.SCOPE,
            "proposed_building_use": leads.USE, "latitude": "42.373719", "longitude": "-71.089406",
            "gross_square_footage": "9998", "proposed_count_of_dwelling": "9",
            "total_cost_of_construction": "2268600", "stories_above_grade": "3", **extra}


def point(mbl, number, street, coords=(-71.089405, 42.373710)):
    return {"ml": mbl, "stnm": number, "full_addr": number + " " + street,
            "the_geom": {"type": "Point", "coordinates": list(coords)}}


@pytest.mark.anyio
async def test_ranked_issued_permits_require_exact_civic_and_lot():
    a = permit()
    b = permit("1202812", "79-15", "307 Columbia St", latitude="42.370672", longitude="-71.095894")
    rows = [b, a, permit("111", "36-13"), permit("222", "87-136", status="Pending"),
            permit("333", "87-10", issue_date="2027-01-01"), permit("444", "87-12", gross_square_footage="NaN"),
            permit("555", "90-12", address="53 Porter St"), permit("666", "1-8"), permit("777", "1-8"),
            permit("888", "14-89", address="52 Porter St", latitude=42.38, longitude=-71.145)]
    calls = []
    def handler(req):
        calls.append(req.url)
        points = [point("36-241", "51", "Porter St"),
                  point("79-15", "307", "Columbia St", (-71.0958938, 42.3706637)),
                  point("90-12", "55", "Porter St"), point("1-8", "51", "Porter St"),
                  point("14-89", "52", "Porter St", (-71.145, 42.38))]
        return httpx.Response(200, json=rows if req.url.path.endswith("/9qm7-wbdc.json") else points)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        found = await leads.nearby(client, "36-13", 42.373402, -71.091180, today=date(2026, 12, 4))
    assert "latitude between" in calls[0].params["$where"]
    assert "applicant_name" not in calls[0].params["$select"]
    assert len(calls) == 2 and found["status"] == "research_only"
    assert [(r["permit_id"], r["distance_miles"]) for r in found["entries"]] == [("1213857", .093), ("1202812", .306)]
    porter = found["entries"][0]
    assert (porter["dwellings"], porter["stories"], porter["gross_sqft"], porter["construction_declared_usd"]) == (9, 3, 9998, 2268600)
    assert parse_qs(urlparse(porter["source_url"]).query) == {"$where": ["id='1213857'"]}
    assert {"market_value", "comps", "price_per_sqft", "actual_cost", "budget"}.isdisjoint(porter)


@pytest.mark.anyio
@pytest.mark.parametrize("rows,status", [([], "research_only"), ([{}]*leads.LIMIT, "unavailable")])
async def test_complete_empty_query_differs_from_truncated_search(rows, status):
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(200, json=rows))) as client:
        found = await leads.nearby(client, "36-13", 42.373402, -71.091180, today=date(2026, 12, 4))
    assert found["status"] == status and found["entries"] == []


def test_route_revalidates_subject_before_research(monkeypatch):
    async def match(client, address):
        assert address == "21-23 Hunting St, Cambridge, MA"
        return {"parcel_number": "36-13"}, None, address, -71.09118, 42.3734
    async def lookup(client, parcel, lat, lon):
        assert (parcel, lat, lon) == ("36-13", 42.3734, -71.09118)
        return {"status": "research_only", "parcel_number": parcel, "entries": []}
    monkeypatch.setattr(app.cambridge_parcels, "lookup", match)
    monkeypatch.setattr(leads, "nearby", lookup)
    client = TestClient(app.app)
    path = "/api/cambridge/nearby-new-builds"
    assert client.get(path, params={"address": "21-23 Hunting St", "parcel": "36-12"}).json()["status"] == "unavailable"
    assert client.get(path, params={"address": "21-23 Hunting St", "parcel": "36-13"}).json()["status"] == "research_only"
