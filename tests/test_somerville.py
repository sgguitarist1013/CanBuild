from datetime import date

import httpx
import pytest

from somerville import buildout, sale_candidates, sales


SUBJECT = {"use_description": "Multiple Houses on one parcel", "residential_area_sqft": 2722,
           "bedrooms_reported": 5, "bathrooms_reported": 2, "year_built": 1910}
PARCEL = {"parcel_number": "17-A-6", "gis_area_sqft_approx": 4996}


def feature(pid, dx, **fields):
    record = {"MBL": pid, "TaxParMBL": pid, "PCC": "1040", "SALE_VALID": "Q", "SALE_PRICE": 1300000,
              "SALE_DATE": "2026-09-08", "LIVING_AREA": 2600, "BEDROOM": 5, "BATH": 2,
              "AddNum": "14", "Street": "TEST ST"}
    lon, lat = -71.125 + dx, 42.4
    half_lon, half_lat = .00013, .000097
    return {"attributes": {**record, **fields}, "centroid": {"x": lon, "y": lat},
            "geometry": {"rings": [[[lon-half_lon,lat-half_lat],[lon+half_lon,lat-half_lat],
                                      [lon+half_lon,lat+half_lat],[lon-half_lon,lat+half_lat],
                                      [lon-half_lon,lat-half_lat]]]}}


def test_nr_screen_uses_real_lot_area_and_distinguishes_unit_options_from_yield():
    result = buildout(PARCEL, SUBJECT)
    assert result["lot_area_sqft"] == 4996
    assert "1–3" in result["district_unit_range"]
    assert result["existing_units"] is None
    assert any("multiple houses" in check for check in result["checks"])
    assert any("demolition" in check for check in result["checks"])


def test_comp_match_preserves_size_rooms_and_distinguishes_assessor_class():
    records = sale_candidates([
        feature("17-A-6", .001), feature("size", .001, LIVING_AREA=3200),
        feature("beds", .001, BEDROOM=3), feature("baths", .001, BATH=4),
        feature("missing", .001, BATH=None), feature("invalid", .001, SALE_VALID="U"),
        feature("exact", .002, PCC="1090"), feature("similar", .003),
    ], -71.125, 42.4, PARCEL, SUBJECT, date(2026, 11, 7))
    assert [r["parcel_number"] for r in records] == ["exact", "similar"]
    assert records[0]["comparison_label"] == "Same assessor class"
    assert "different assessor class" in records[1]["comparison_label"]


@pytest.mark.anyio
@pytest.mark.parametrize("verified_close,expected_queries", [(3, 1), (2, 2), (1, 3)])
async def test_sales_expand_only_until_three_deed_verified_matches(verified_close, expected_queries, monkeypatch):
    close = [feature(str(i), .001 * i, AddNum=str(i)) for i in range(1, 5)]
    close.append(feature("wrong-class", .0005, AddNum="90", PCC="1050"))
    middle = feature("mid", .008, AddNum="10")
    farther = feature("far", .015, AddNum="11")
    confirmed = {str(i) for i in range(1, verified_close+1)} | {"10", "11", "90"}
    monkeypatch.setattr("somerville.registry.check",
        lambda municipality, address, reference, price: {"status": "verified" if address.split()[0] in confirmed else "pending"})
    queries = []
    def handler(request):
        queries.append(request.url)
        assert "PCC = '1040'" in request.url.params["where"]
        rows = [close, [*close, middle], [*close, middle, farther]][len(queries)-1]
        return httpx.Response(200, json={"features": rows})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await sales(client, -71.125, 42.4, PARCEL, {**SUBJECT, "use_description": "Two-family"})
        multi = await sales(client, -71.125, 42.4, PARCEL, SUBJECT)
    assert multi["candidates"] == [] and "all buildings" in multi["status"]
    assert len(queries) == expected_queries
    assert sum(r["address"].split()[0] in confirmed for r in result["candidates"]) == 3
    assert len(result["candidates"]) >= 4  # Verified rows plus leads for follow-up.
    assert all(r["property_type_group"] == "two family" for r in result["candidates"])
    assert result["expanded"] == (expected_queries > 1)
    assert (result["radius_miles"] > .25) == (expected_queries > 1)


def test_demolition_screen_keeps_age_and_map_flag_separate_from_clearance():
    from datetime import date
    from somerville import demolition_screen

    now = date(2026, 12, 1)
    older = demolition_screen({"year_built": 1910, "demolition_map_flag": "No"}, now)
    assert older["reported_build_year"] == 1910
    assert older["age_screen"] == "check" and older["mapped_exemption"] == "not_mapped_exempt"
    assert "clearance" not in older
    assert demolition_screen({"year_built": 1910, "demolition_map_flag": "Yes"}, now)["age_screen"] == "check"
    assert demolition_screen({"year_built": 1990}, now)["mapped_exemption"] == "unresolved"
    assert demolition_screen({"year_built": "1910", "demolition_map_flag": None}, now) is None


@pytest.mark.anyio
async def test_whole_parcel_sale_screen_filters_combined_card_area_and_keeps_prices_private(monkeypatch):
    import asyncio
    from datetime import date
    from shapely.geometry import box
    import somerville as s
    import somerville_assessor
    import municipal_zoning

    today = date(2026, 12, 2)
    subject = {"parcel_number": "17-A-6", "gis_area_sqft_approx": 4996}
    def building(sf, beds, baths):
        return {"living_sqft": sf, "reported_beds": beds, "reported_full_baths": baths, "reported_half_baths": 0}
    subject_card = {"buildings": [building(2722, 5, 2), building(1141, 1, 2)]}
    bad_card = {"source_url": somerville_assessor.card_url(6534),
                "buildings": [{"living_sqft": 4050}, building(614, 1, 2)]}
    async def rows(_client, params):
        assert "geometry" in params
        assert "PCC = '1090'" in params["where"]
        assert "LIVING_AREA" not in params["where"]
        raw = {"MBL": "34-D-7", "TaxParMBL": "34-D-7", "AddNum": "156", "Street": "ALBION ST",
               "PCC": "1090", "SALE_DATE": "2026-05-07", "SALE_VALID": "Q", "SALE_PRICE": 1230000, "AV_PID": 6534}
        return {"features": [
            {"attributes": raw, "centroid": {"x": -71.111, "y": 42.4}},
            {"attributes": {**raw, "MBL": "17-A-24", "TaxParMBL": "17-A-24",
                "AddNum": "24", "Street": "GORHAM ST", "AV_PID": 5555, "BOOK_PAGE": "84805/0062"},
             "centroid": {"x": -71.1115, "y": 42.3987}},
            {"attributes": {**raw, "MBL": "UNIT"}, "centroid": {"x": -71.111, "y": 42.4}},
            {"attributes": {**raw, "MBL": "FAR", "TaxParMBL": "FAR"}, "centroid": {"x": -71.55, "y": 42.4}},
        ]}
    async def card(_client, parcel, address, pid):
        if (parcel, address, pid) == ("17-A-24", "24 GORHAM ST", 5555):
            return {**subject_card, "source_url": somerville_assessor.card_url(pid)}
        assert (parcel, address, pid) == ("34-D-7", "156 ALBION ST", 6534)
        return bad_card
    monkeypatch.setattr(s, "query", rows)
    monkeypatch.setattr(s, "parcel_area_sqft", lambda _: 4900)
    monkeypatch.setattr(somerville_assessor, "retrieve_card", card)
    monkeypatch.setattr(municipal_zoning, "lonlat_geometry", lambda *_: box(-71.112, 42.398, -71.110, 42.399))
    provided = asyncio.get_running_loop().create_future()
    provided.set_result(subject_card)
    result = await s.whole_parcel_sales_screen(None, subject, box(0, 0, 10, 10), 42.4, provided, today=today)
    assert result["status"] == "checked"
    assert result["indexed_leads"] == result["screened_cards"] == 2 and result["further_review"] == 1
    assert result["matching_leads"] == [{"reason": "needs_deed_and_condition", "address": "24 GORHAM ST",
        "source_url": somerville_assessor.card_url(5555), "distance_miles": .029, "assessor_living_sqft": 3863,
        "assessor_sale_date": "2026-05-07", "assessor_deed_reference": "84805/62"}]
    assert result["nearest_exclusion"]["reason"] == "outside_living_area_tolerance"
    assert result["nearest_exclusion"]["living_area_difference_pct"] == 20.7
    assert "sale_price" not in result["nearest_exclusion"]
    assert "1230000" not in str(result)


@pytest.mark.anyio
async def test_nearby_context_stays_in_tight_ring_and_never_discloses_prices(monkeypatch):
    import asyncio
    from datetime import date
    from shapely.geometry import box
    import municipal_zoning
    import somerville as s
    import somerville_assessor

    subject = {"parcel_number": "17-A-6", "gis_area_sqft_approx": 4996}
    def building(sf, beds, baths):
        return {"living_sqft": sf, "reported_beds": beds, "reported_full_baths": baths, "reported_half_baths": 0}
    pivot = -71.125
    def sale(n, x, **overrides):
        raw = {"AddNum": str(n), "Street": "EXAMPLE ST", "MBL": f"20-A-{n}", "TaxParMBL": f"20-A-{n}",
               "PCC": "1050", "SALE_DATE": "2026-03-02", "SALE_VALID": "Q", "AV_PID": n,
               "BOOK_PAGE": f"85700/{n}", "SALE_PRICE": 2345678, **overrides}
        return {"attributes": raw, "centroid": {"x": pivot+x, "y": 42.4}}
    async def rows(_client, params):
        assert "BETWEEN 3284 AND 4442" in params["where"] and "geometry" in params
        return {"features": [sale(1,.001),sale(2,.002),sale(3,.003),
                  sale(4,.0062),sale(5,.002,SALE_DATE="2027-01-01"),sale(6,.002,TaxParMBL="OTHER"),
                  sale(7,.002),sale(8,.002,BOOK_PAGE=""),sale(9,.002),sale(9,.002)]}
    async def card(_client, parcel, address, pid, *, allow_single):
        assert allow_single and pid not in (5, 6, 8, 9)
        pieces = [building(3700, 6, 3)] if pid != 7 else [building(2700,4,2),building(1000,2,1)]
        return {"buildings": pieces, "source_url": somerville_assessor.card_url(pid)}
    monkeypatch.setattr(s, "query", rows)
    monkeypatch.setattr(s, "parcel_area_sqft", lambda _: 4900)
    monkeypatch.setattr(somerville_assessor, "retrieve_card", card)
    monkeypatch.setattr(municipal_zoning, "lonlat_geometry", lambda *_: box(pivot-.00005,42.39995,pivot+.00005,42.40005))
    card_future = asyncio.get_running_loop().create_future()
    card_future.set_result({"buildings": [building(2722,5,2),building(1141,1,2)]})
    result = await s.nearby_multifamily_context(None,subject,box(0,0,10,10),42.4,card_future,date(2026,12,2))
    assert result["radius_miles"] == .25
    assert [row["address"] for row in result["entries"]] == ["1 Example St","2 Example St","3 Example St"]
    assert [row["book"] for row in result["entries"]] == [85700,85700,85700]
    assert "2345678" not in str(result) and "sale_price" not in str(result)


def test_context_deed_requires_exact_identity_and_assessor_agreement():
    from somerville import context_deed

    exact = ("12-B-33", "53 PAULINA STREET", (84894, 222), "2025-11-18", 1400000)
    reviewed = context_deed(*exact)
    assert reviewed["status"] == "index_matched"
    assert reviewed["document_number"] == 141540 and reviewed["consideration"] == 1400000
    for index, other in enumerate(("17-A-6", "53 Paulina St Unit 1", (84894, 223), "2025-11-19", 1400001)):
        mismatch = list(exact)
        mismatch[index] = other
        assert context_deed(*mismatch) is None
    from registry import check
    assert check("Somerville", "53 Paulina St", (84894, 222))["status"] == "pending"
