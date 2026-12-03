import asyncio
from datetime import date

import httpx

from cambridge_condo_leads import find


def test_city_leads_do_not_prove_sales_and_keep_units_distinct():
    def row(parcel="36-116", unit="3", **kw):
        return {"gisid": parcel, "map_lot": f"{parcel}-{unit}", "unit": unit,
                "address": "747 Cambridge St", "yearofassessment": "2027",
                "stateclasscode": "102", "latitude": "42.373",
                "longitude": "-71.093", "saledate": "2025-12-02T00:00:00.000",
                "saleprice": "1195000", "book_page": "84949/528",
                "interior_bedrooms": "2", "interior_livingarea": "1000",
                "interior_fullbaths": "2", "interior_halfbaths": "0",
                "condition_yearbuilt": "2021", "finishedbasementgross": "0", **kw}

    def respond(request):
        assert "interior_livingarea between 765 and 1035" in request.url.params["$where"]
        return httpx.Response(200, json=[
            row(), row(unit="4"), row("36-13"), row("36-117", interior_livingarea="1036"),
            row("36-118", longitude="-71.11"), row("36-119", saledate="2026-12-03"),
            row("36-120"), row("36-120", saleprice="500000"),
            row("36-121", stateclasscode="327"), row("36-122", book_page="unavailable"),
            row("36-123", latitude="NaN"),
        ])

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            result = await find(client, parcel="36-13", lat=42.3734, lon=-71.0912,
                                beds=2, area=900, today=date(2026, 12, 2))
        assert result["status"] == "assessor_leads_only"
        assert [a["unit_parcel"] for a in result["leads"]] == ["36-116-3", "36-116-4"]
        assert all(a["deed_status"] == "unreviewed" and a["half_baths"] == 0 for a in result["leads"])
        assert "sellout" not in result
    asyncio.run(check())


def test_no_partial_valuation_after_source_failure_or_truncation():
    async def check():
        for response, status in ((httpx.Response(503), "unavailable"), (
            httpx.Response(200, json=[{}] * 500), "bounded_query_incomplete"
        )):
            async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: response)) as client:
                result = await find(client, parcel="36-13", lat=42.3734, lon=-71.0912, beds=2, area=900)
            assert result["status"] == status and result["leads"] == []
    asyncio.run(check())


def test_public_concept_search_uses_distinct_parents_and_ignores_prices():
    from cambridge_condo_leads import _public_group, hunting_research_targets

    assert hunting_research_targets("36-13", "21–23 Hunting St, Cambridge, MA") == ((1, 650), (1, 700), (2, 900))
    assert hunting_research_targets("36-14", "21 Hunting St") == ()
    assert hunting_research_targets("36-13", "219 Hunting St") == ()

    def lead(lot, number, distance):
        return {"parent_parcel": lot, "unit_parcel": f"{lot}-{number}", "address": "747 Cambridge St",
                "unit": str(number), "assessor_sale_date": "2025-12-02", "assessor_living_sqft": 1000,
                "beds": 2, "full_baths": 2, "half_baths": 0, "assessor_year_built": 2021,
                "distance_miles": distance, "assessor_book_page": "84949/528",
                "assessor_sale_price": 1195000}

    rows = [lead("36-116", 3, 0.126), lead("36-116", 4, 0.128),
            lead("36-117", 1, 0.158), lead("36-118", 1, 0.31)]
    source = {"status": "assessor_leads_only", "leads": rows}
    group = _public_group(source, 2, 900)
    assert group["radius_miles"] == 0.5 and group["distinct_parent_parcels"] == 3
    assert [r["unit_parcel"] for r in group["records"]] == ["36-116-3", "36-117-1", "36-118-1"]
    assert all("assessor_sale_price" not in record and record["book"] == 84949
               and "saleprice" not in record["assessor_record_url"] for record in group["records"])
    source["leads"] = [*rows[:3], lead("36-119", 2, 0.2), rows[-1]]
    narrow = _public_group(source, 2, 900)
    assert narrow["radius_miles"] == 0.25 and len(narrow["records"]) == 3


def test_condo_endpoint_rechecks_municipal_parcel_before_search(monkeypatch):
    import app as server
    from fastapi.testclient import TestClient

    visited = []

    async def lookup(_client, address):
        visited.append(address)
        return {"parcel_number": "36-14"}, None, "21-23 Hunting St, Cambridge, MA", -71.091, 42.373

    monkeypatch.setattr(server.cambridge_parcels, "lookup", lookup)
    client = TestClient(server.app)
    endpoint = "/api/cambridge/nearby-condo-research"
    assert client.get(endpoint, params={"parcel": "36-13", "address": "21-23 Hunting Rd"}).json()["status"] == "not_configured"
    assert not visited
    result = client.get(endpoint, params={"parcel": "36-13", "address": "21-23 Hunting St"}).json()
    assert result["status"] == "unavailable" and not result["groups"]
    assert visited == ["21-23 Hunting St, Cambridge, MA"]
