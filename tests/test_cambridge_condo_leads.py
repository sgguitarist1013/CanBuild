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
