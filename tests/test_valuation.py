from datetime import date, timedelta

from valuation import current_valuation


def test_as_is_estimate_uses_three_distinct_registry_confirmed_like_sales():
    parcel = {"parcel_number": "subject", "fiscal_year": 2026}
    building = {"use_description": "Two-family", "assessed_value": 900000, "residential_area_sqft": 2000,
                "bedrooms_reported": 3, "bathrooms_reported": 2}
    base = {
        "sale_date": (date.today() - timedelta(days=30)).isoformat(),
        "property_type_group": "two family", "arm_length_status": "City sale flag Q",
        "comparison_area_basis": "residential living area", "bedrooms_reported": 3, "bathrooms_reported": 2,
    }

    def comp(identifier, distance, size, price, status="verified", **changes):
        return {**base, "parcel_number": identifier, "address": identifier, "distance_miles": distance,
                "comparison_area_sqft": size, "sale_price": price,
                "deed_verification": {"status": status, "consideration": price}, **changes}

    candidates = [
        comp("a", .12, 2000, 1000000),
        comp("a", .13, 2000, 1900000),
        comp("pending", .15, 2000, 1900000, "pending"),
        comp("other class", .2, 2000, 1900000, property_type_group="three family"),
        comp("wrong size", .22, 2301, 1900000),
        comp("wrong beds", .23, 2000, 1900000, bedrooms_reported=5),
        comp("b", .25, 1800, 990000),
        comp("c", .55, 2200, 1320000),
        comp("far", .8, 2000, 1900000),
    ]
    report = current_valuation(parcel, building, {"candidates": candidates})
    assert report["market_range"] == {"low": 1000000, "high": 1900000, "comp_count": 4,
                                       "radius_miles": .8, "comp_addresses": ["a", "b", "c", "far"]}
    assert report["assessment"] == {"amount": 900000, "fiscal_year": 2026}
    assert current_valuation(parcel, building, {"candidates": candidates[:7]})["market_range"] is None
    assert current_valuation(parcel, building, {"candidates": candidates, "truncated": True})["market_range"] is None


def test_missing_assessment_and_comps_stay_unavailable():
    assert current_valuation({}, {"assessed_value": float("inf")}, {}) == {"market_range": None, "assessment": None}


def test_somerville_assessor_living_area_label_matches_residential_living_area_subject():
    parcel = {"parcel_number": "subject", "gis_area_sqft_approx": 5000}
    building = {"use_description": "Two-family", "residential_area_sqft": 2700, "bedrooms_reported": 5, "bathrooms_reported": 2}
    sales = {"candidates": [
        {"parcel_number": f"comp-{n}", "address": f"{n} Example St", "comparison_area_sqft": 2700,
         "comparison_area_basis": "assessor living area", "bedrooms_reported": 5,
         "property_type_group": "two family", "arm_length_status": "City sale flag Q",
         "sale_date": (date.today() - timedelta(days=30)).isoformat(),
         "bathrooms_reported": 2, "lot_area_sqft": 5000, "distance_miles": .1 * n,
         "sale_price": price, "deed_verification": {"status": "verified", "consideration": price}}
        for n, price in enumerate((1_200_000, 1_300_000, 1_400_000), start=1)
    ]}
    result = current_valuation(parcel, building, sales)
    assert result["market_range"]["comp_count"] == 3


def test_nearby_recent_verified_cohort_beats_stale_and_far_alternatives():
    parcel = {"parcel_number": "subject", "gis_area_sqft_approx": 5000}
    building = {"use_description": "Two-family", "residential_area_sqft": 2700, "bedrooms_reported": 5, "bathrooms_reported": 2}
    def sale(name, dist, age, status="verified"):
        return {"parcel_number": name, "address": name, "comparison_area_sqft": 2700,
                "comparison_area_basis": "assessor living area", "bedrooms_reported": 5,
         "property_type_group": "two family", "arm_length_status": "City sale flag Q", "bathrooms_reported": 2,
                "lot_area_sqft": 5000, "distance_miles": dist, "sale_price": 1500000,
                "sale_date": (date.today() - timedelta(days=age)).isoformat(),
                "deed_verification": {"status": status, "consideration": 1500000}}
    rows = [sale("stale", .01, 500), sale("near-a", .12, 50), sale("near-b", .2, 80),
            sale("near-c", .23, 20), sale("far", .4, 5), sale("unconfirmed", .1, 3, "pending")]
    report = current_valuation(parcel, building, {"candidates": rows})
    assert report["market_range"]["comp_addresses"] == ["near-a", "near-b", "near-c"]
    assert report["market_range"]["radius_miles"] == .23


def test_verified_price_does_not_validate_area_basis_or_date():
    parcel = {"parcel_number": "subject"}
    building = {"use_description": "Two-family", "residential_area_sqft": 2000, "bedrooms_reported": 3, "bathrooms_reported": 2}
    recent = (date.today() - timedelta(days=30)).isoformat()
    template = {"comparison_area_sqft": 2000, "comparison_area_basis": "assessor living area",
                "bedrooms_reported": 3, "bathrooms_reported": 2, "distance_miles": .10,
                "property_type_group": "two family", "arm_length_status": "City sale flag Q",
                "sale_price": 1_000_000, "sale_date": recent,
                "deed_verification": {"status": "verified", "consideration": 1_000_000}}

    def comp(name, **overrides):
        return {**template, "parcel_number": name, "address": name, **overrides}

    candidates = [comp("one"), comp("two"),
                  comp("above", comparison_area_basis="Above-grade living area"),
                  comp("below", comparison_area_basis="Finished below-grade living area"),
                  comp("mixed", comparison_area_basis="MLS total living area with basement"),
                  comp("unknown", comparison_area_basis="Living area"),
                  comp("unknown type", property_type_group=None),
                  comp("unverified arms length", arm_length_status="Not verified"),
                  comp("gross", comparison_area_basis="Assessor gross building area"),
                  comp("no-date", sale_date=None), comp("bad-date", sale_date="2026-13-01"),
                  comp("future", sale_date=(date.today() + timedelta(days=1)).isoformat()),
                  comp("stale", sale_date=(date.today() - timedelta(days=1097)).isoformat())]
    assert current_valuation(parcel, building, {"candidates": candidates})["market_range"] is None
    candidates.append(comp("third", comparison_area_basis="residential living area"))
    result = current_valuation(parcel, building, {"candidates": candidates})["market_range"]
    assert result["comp_addresses"] == ["one", "two", "third"]
