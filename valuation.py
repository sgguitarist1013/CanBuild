"""Separate current market evidence from the tax assessment."""
from datetime import date
from math import ceil, floor, isfinite


def positive_number(value):
    return type(value) in (int, float) and isfinite(value) and value > 0


def current_valuation(parcel, building, sales):
    building = building or {}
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
    if sales.get("truncated") or not all(positive_number(n) for n in (area, beds, baths)):
        return result

    eligible = []
    for sale in sales.get("candidates", ()):
        deed = sale.get("deed_verification") or {}
        size = sale.get("comparison_area_sqft")
        sale_beds, sale_baths = sale.get("bedrooms_reported"), sale.get("bathrooms_reported")
        distance = sale.get("distance_miles")
        price = deed.get("consideration")
        lot_area = sale.get("lot_area_sqft")
        subject_lot = (parcel or {}).get("gis_area_sqft_approx")
        lot_match = (not positive_number(subject_lot) or
                     (positive_number(lot_area) and abs(lot_area-subject_lot) <= .30*subject_lot))
        if (deed.get("status") == "verified" and price == sale.get("sale_price")
                and _same_area_basis(sale.get("comparison_area_basis"), living_area_subject)
                and sale.get("parcel_number") and sale["parcel_number"] != parcel.get("parcel_number")
                and all(positive_number(n) for n in (size, sale_beds, sale_baths, price))
                and type(distance) in (int, float) and isfinite(distance) and distance >= 0
                and abs(size - area) <= .15 * area
                and abs(sale_beds - beds) <= 1 and abs(sale_baths - baths) <= 1
                and lot_match):
            eligible.append(sale)
    def sale_age(sale):
        try:
            return (date.today() - date.fromisoformat(sale.get("sale_date") or "")).days
        except (TypeError, ValueError):
            return 10_000

    def similarity(sale):
        lot_delta = (abs(sale["lot_area_sqft"] - subject_lot) / subject_lot
                     if positive_number(subject_lot) and positive_number(sale.get("lot_area_sqft")) else 0)
        return (
            sale.get("comparison_label") != "Same assessor class",
            abs(sale["comparison_area_sqft"] - area) / area
            + .08 * (abs(sale["bedrooms_reported"] - beds) + abs(sale["bathrooms_reported"] - baths))
            + .25 * lot_delta,
            sale_age(sale), sale["distance_miles"],
        )

    def choose(rows):
        matches = {}
        for sale in sorted(rows, key=similarity):
            matches.setdefault(sale["parcel_number"], sale)
        return list(matches.values())

    selected = []
    # Exhaust the tighter radius before expanding. Within each radius use
    # the youngest period that still has three independent verified sales.
    for radius in (.25, .5, float("inf")):
        local = [sale for sale in eligible if sale["distance_miles"] <= radius]
        for age in (365, 730, float("inf")):
            cohort = choose([sale for sale in local if 0 <= sale_age(sale) <= age])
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
    """Compare measurement meaning across municipal feeds' different labels."""
    text = str(label or "").casefold()
    sale_is_living = "living" in text or "residential area" in text
    sale_is_gross = "gross" in text or "building area" in text
    if living_area_subject:
        return sale_is_living
    return sale_is_gross and not sale_is_living
