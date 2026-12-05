"""Separate current market evidence from the tax assessment."""
from datetime import date
from math import ceil, floor, isfinite

from sale_property_type import specific_group
from la3_evidence import reviewed_transfer


MAX_SALE_AGE_DAYS = 1096


def positive_number(value):
    return type(value) in (int, float) and isfinite(value) and value > 0


def current_valuation(parcel, building, sales, *, municipality=None):
    building = building or {}
    municipality = municipality or parcel.get("municipality")
    assessment = building.get("assessed_value")
    result = {
        "market_range": None,
        "assessment": {"amount": assessment, "fiscal_year": parcel.get("fiscal_year")}
        if positive_number(assessment) else None,
    }
    area = building.get("residential_area_sqft") or building.get("building_area_sqft")
    living_area_subject = bool(building.get("residential_area_sqft"))
    beds = building.get("bedrooms_reported")
    baths = building.get("bathrooms_reported")
    subject_lot = parcel.get("gis_area_sqft_approx")
    subject_type = specific_group(building.get("use_description"), building.get("use_code"),
                                  municipality=municipality)
    if (not subject_type or subject_type == "multiple houses" or sales.get("truncated")):
        return result
    if not all(positive_number(n) for n in (area, beds, baths)):
        return result

    eligible = []
    today = date.today()
    for sale in sales.get("candidates", ()):
        try:
            age = (today - date.fromisoformat(sale.get("sale_date") or "")).days
        except (TypeError, ValueError):
            continue
        if not 0 <= age <= MAX_SALE_AGE_DAYS:
            continue
        state = reviewed_transfer(municipality, sale.get("parcel_number"),
                                  sale.get("address"), sale.get("sale_date"), sale.get("sale_price"))
        if state and state["status"] == "private_off_market":
            continue
        deed = sale.get("deed_verification") or {}
        size = sale.get("comparison_area_sqft")
        sale_beds, sale_baths = sale.get("bedrooms_reported"), sale.get("bathrooms_reported")
        distance = sale.get("distance_miles")
        price = deed.get("consideration")
        lot_area = sale.get("lot_area_sqft")
        lot_match = (not positive_number(subject_lot) or
                     (positive_number(lot_area) and abs(lot_area-subject_lot) <= .30*subject_lot))
        sale_type = sale.get("property_type_group")
        comparable_transfer = (sale.get("arm_length_status") == "City sale flag Q"
                               or deed.get("arm_length_verified") is True)
        if (sale_type == subject_type and comparable_transfer
                and deed.get("status") == "verified" and price == sale.get("sale_price")
                and _same_area_basis(sale.get("comparison_area_basis"), living_area_subject)
                and sale.get("parcel_number") and sale["parcel_number"] != parcel.get("parcel_number")
                and all(positive_number(n) for n in (size, sale_beds, sale_baths, price))
                and type(distance) in (int, float) and isfinite(distance) and distance >= 0
                and abs(size - area) <= .15 * area
                and abs(sale_beds - beds) <= 1 and abs(sale_baths - baths) <= 1
                and lot_match):
            eligible.append((sale, age))

    def similarity(entry):
        sale, age = entry
        lot_delta = (abs(sale["lot_area_sqft"] - subject_lot) / subject_lot
                     if positive_number(subject_lot) and positive_number(sale.get("lot_area_sqft")) else 0)
        return (
            abs(sale["comparison_area_sqft"] - area) / area
            + .08 * (abs(sale["bedrooms_reported"] - beds) + abs(sale["bathrooms_reported"] - baths))
            + .25 * lot_delta,
            age, sale["distance_miles"],
        )

    def choose(rows):
        matches = {}
        for sale, _ in sorted(rows, key=similarity):
            matches.setdefault(sale["parcel_number"], sale)
        return list(matches.values())

    selected = []
    # Exhaust the tighter radius before expanding. Within each radius use
    # the youngest period that still has three independent verified sales.
    for radius in (.25, .5, float("inf")):
        local = [entry for entry in eligible if entry[0]["distance_miles"] <= radius]
        for max_age in (365, 730, MAX_SALE_AGE_DAYS):
            cohort = choose([entry for entry in local if entry[1] <= max_age])
            if len(cohort) >= 3:
                selected = sorted(cohort[:4], key=lambda row: row["distance_miles"])
                break
        if selected:
            break
    if len(selected) >= 3:
        prices = [sale["deed_verification"]["consideration"] / sale["comparison_area_sqft"] * area for sale in selected]
        result["market_range"] = {
            "low": floor(min(prices) / 10000) * 10000,
            "high": ceil(max(prices) / 10000) * 10000,
            "comp_count": len(selected),
            "radius_miles": max(sale["distance_miles"] for sale in selected),
            "comp_addresses": [sale["address"] for sale in selected],
        }
    return result


def _same_area_basis(label, living_area_subject):
    """Allow only the known like-for-like assessor labels used by the feeds.

    Unqualified assessor area is not interchangeable with expressly
    above-grade, below-grade or combined MLS figures, even on a verified sale.
    """
    text = " ".join(str(label or "").casefold().split())
    if living_area_subject:
        return text in {"assessor living area", "residential living area"}
    return text in {"assessor gross building area", "assessor building area"}
