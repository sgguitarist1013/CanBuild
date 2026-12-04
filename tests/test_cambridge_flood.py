from copy import deepcopy

import httpx
import pytest

from cambridge_flood import SOURCE, lookup, parse


ROW = {"features": [{"attributes": {
    "ML": "36-13", "Full_Addr": "21 Hunting St", "MIN_GRND": 20.8, "MAX_GRND": 22.2,
    "LTFE_10perc": "21.2", "LTFE_1perc": "23.3",
}}]}


def test_floodviewer_uses_exact_parcel_and_city_datum_without_approving_project():
    data = parse(ROW, "36-13", "21-23 Hunting Street")
    assert data["status"] == "verified_map_record"
    assert (data["ltfe_10pct_ft"], data["ltfe_1pct_ft"]) == (21.2, 23.3)
    assert (data["modeled_ground_min_ft"], data["modeled_ground_max_ft"]) == (20.8, 22.2)
    assert data["habitable_protection_above_modeled_ground_ft"] == {"min_ft": 1.1, "max_ft": 2.5}
    assert data["datum"] == "Cambridge City Base"
    assert data["projection_year"] == 2070 and data["source_url"] == SOURCE
    assert "approval" not in str(data)


@pytest.mark.parametrize("field,bad", [
    ("ML", "36-14"), ("Full_Addr", "21 Highland St"), ("Full_Addr", "25 Hunting St"),
    ("LTFE_10perc", None), ("LTFE_1perc", "NaN"), ("LTFE_1perc", "20.1"),
    ("MIN_GRND", 23), ("MAX_GRND", False),
])
def test_bad_or_conflicting_values_are_not_published(field, bad):
    row = deepcopy(ROW)
    row["features"][0]["attributes"][field] = bad
    assert parse(row, "36-13", "21-23 Hunting St")["status"] == "unavailable"


def test_explicit_not_modeled_is_not_zero_or_a_failed_query():
    row = deepcopy(ROW)
    row["features"][0]["attributes"]["LTFE_10perc"] = "N/A"
    assert parse(row, "36-13", "21 Hunting St")["ltfe_10pct_ft"] is None
    assert parse({"features": []}, "36-13", "21 Hunting St")["status"] == "no_exact_record"
    assert parse({"error": "unavailable", "features": []}, "36-13", "21 Hunting St")["status"] == "unavailable"
    assert parse({"features": ROW["features"] * 2}, "36-13", "21 Hunting St")["status"] == "unavailable"



@pytest.mark.parametrize("ground_top, target", [(23.3, "23.3"), (24, "23.3"), (22.2, "N/A")])
def test_no_positive_offset_if_threshold_is_not_above_entire_modeled_range(ground_top, target):
    row = deepcopy(ROW)
    row["features"][0]["attributes"].update(MAX_GRND=ground_top, LTFE_1perc=target)
    result = parse(row, "36-13", "21 Hunting St")
    assert result["status"] == "verified_map_record"
    assert result["habitable_protection_above_modeled_ground_ft"] is None


@pytest.mark.anyio
async def test_city_feature_query_is_exact_and_bounded():
    def request(req):
        assert req.url.params.get("where") == "ML='36-13'"
        assert req.url.params.get("returnGeometry") == "false"
        assert req.url.params.get("resultRecordCount") == "3"
        return httpx.Response(200, json=ROW)
    async with httpx.AsyncClient(transport=httpx.MockTransport(request)) as client:
        assert (await lookup(client, "36-13", "21 Hunting St"))["ltfe_1pct_ft"] == 23.3
        assert (await lookup(client, "36-13' OR '1'='1", "21 Hunting St"))["status"] == "unavailable"


@pytest.mark.anyio
async def test_flood_endpoint_rejects_wrong_parcel_without_fetching_city_flood(monkeypatch):
    import app
    async def address_match(*_):
        return ({"parcel_number": "36-13"}, None, None, None, None)
    async def no_fetch(*_):
        raise AssertionError("Should not fetch a mismatched parcel")
    monkeypatch.setattr(app.cambridge_parcels, "lookup", address_match)
    monkeypatch.setattr(app.cambridge_flood, "lookup", no_fetch)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app.app), base_url="http://test") as client:
        r = await client.get("/api/cambridge/flood-elevations", params={"address": "21 Hunting St", "parcel": "36-14"})
        assert r.json()["status"] == "unavailable"
