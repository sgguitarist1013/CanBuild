"""Find nearby city assessment condo leads; never verify a deed or project value."""
import asyncio
from datetime import date, timedelta
from math import asin, cos, radians, sin, sqrt
import re
from urllib.parse import urlencode

import httpx

from cambridge_parcels import ASSESSOR, ASSESSOR_SOURCE, split_address
from registry import reference_pair

MAX_ROWS = 500
TIMEOUT = httpx.Timeout(12, connect=3)
FIELDS = (
    "gisid,map_lot,bldgnum,address,unit,latitude,longitude,stateclasscode,saleprice,book_page,"
    "saledate,interior_livingarea,interior_bedrooms,interior_fullbaths,interior_halfbaths,"
    "condition_yearbuilt,finishedbasementgross,yearofassessment"
)


def _integer(raw):
    if isinstance(raw, bool) or not re.fullmatch(r"\d{1,9}", str(raw if raw is not None else "")):
        return None
    return int(raw)


def _distance(lat1, lon1, lat2, lon2):
    a, b, c, d = map(radians, (lat1, lon1, lat2, lon2))
    return 3958.76 * 2 * asin(sqrt(min(1, sin((c-a)/2)**2 + cos(a)*cos(c)*sin((d-b)/2)**2)))


def _lead(row, *, parcel, lat, lon, beds, area, cutoff, today):
    parent, key, unit = (str(row.get(k) or "").strip() for k in ("gisid", "map_lot", "unit"))
    address = str(row.get("address") or "").strip()
    if (not re.fullmatch(r"[0-9A-Za-z-]{1,40}", key) or not parent or parent == parcel
            or not key.startswith(parent + "-") or
            not unit or len(unit) > 32 or not address or len(address) > 120 or
            str(row.get("yearofassessment")) != "2027" or str(row.get("stateclasscode")) != "102"):
        return None
    y, x = float(row["latitude"]), float(row["longitude"])
    if not 42.30 < y < 42.45 or not -71.25 < x < -71.02:
        return None
    when = date.fromisoformat(row["saledate"].split("T", 1)[0])
    price, size, room_count = (_integer(row.get(k)) for k in
                              ("saleprice", "interior_livingarea", "interior_bedrooms"))
    ref = reference_pair(row.get("book_page"))
    if (not cutoff <= when <= today or not price or price < 100_000 or not size
            or abs(size-area)*100 > area*15 or room_count != beds or not ref):
        return None
    return {
        "parent_parcel": parent, "unit_parcel": key, "address": address, "unit": unit,
        "distance_miles": _distance(lat, lon, y, x), "assessor_sale_date": when.isoformat(),
        "assessor_sale_price": price, "assessor_book_page": row["book_page"],
        "assessor_living_sqft": size, "beds": room_count,
        "full_baths": _integer(row.get("interior_fullbaths")),
        "half_baths": _integer(row.get("interior_halfbaths")),
        "assessor_year_built": _integer(row.get("condition_yearbuilt")),
        "reported_finished_basement_gross_sqft": _integer(row.get("finishedbasementgross")),
        "deed_status": "unreviewed",
    }


async def find(client, *, parcel, lat, lon, beds, area, today=None):
    """One proposed unit size. Return assessor leads within 0.5 mi, closest first.

    Estimates may not use these rows directly. Parent independence, transaction
    type/consideration, as-built finish, below-grade area and restrictions still
    require evidence. The snapshot records only the assessor's reported last sale.
    """
    if (not isinstance(parcel, str) or not parcel or type(beds) is not int or not 1 <= beds <= 6
            or type(area) is not int or not 300 <= area <= 5000
            or type(lat) not in (int, float) or type(lon) not in (int, float)
            or not 42.30 < lat < 42.45 or not -71.25 < lon < -71.02):
        raise ValueError("A verified Cambridge parcel, location, and target unit mix are required.")
    today = today or date.today()
    cutoff = today - timedelta(days=1096)
    where = (f"latitude between {lat-.008:.7f} and {lat+.008:.7f} AND "
             f"longitude between {lon-.011:.7f} and {lon+.011:.7f} AND "
             f"saledate >= '{cutoff.isoformat()}T00:00:00' AND saleprice>=100000 "
             f"AND stateclasscode='102' AND interior_bedrooms={beds} "
             f"AND interior_livingarea between {(area*85+99)//100} and {area*115//100} "
             "AND yearofassessment=2027")
    result = {"status": "unavailable", "source_url": ASSESSOR_SOURCE, "leads": []}
    try:
        response = await client.get(ASSESSOR, params={
            "$where": where, "$select": FIELDS, "$limit": MAX_ROWS, "$order": "map_lot,bldgnum",
        }, timeout=TIMEOUT)
        response.raise_for_status()
        rows = response.json()
        if not isinstance(rows, list):
            return result
        if len(rows) >= MAX_ROWS:
            return {**result, "status": "bounded_query_incomplete"}
        # Multiple rows on the same condo account need building or sale
        # reconciliation; none may silently stand for the whole unit.
        seen, duplicates, accepted = set(), set(), {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            key = str(row.get("map_lot") or "").strip()
            if key in seen:
                duplicates.add(key)
            seen.add(key)
            try:
                item = _lead(row, parcel=parcel, lat=lat, lon=lon, beds=beds, area=area,
                             cutoff=cutoff, today=today)
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
            if item is not None and item["distance_miles"] <= .5:
                accepted[key] = item
        candidates = sorted(
            (v for k, v in accepted.items() if k not in duplicates),
            key=lambda x: (x["distance_miles"] > .25,
                           x["distance_miles"], x["unit_parcel"]),
        )
        return {**result, "status": "assessor_leads_only", "leads": candidates}
    except (httpx.HTTPError, ValueError, TypeError):
        return result


def hunting_research_targets(parcel, civic_address):
    """The documented concept sizes for this case, never a proposed program for another parcel."""
    number, street = split_address(str(civic_address or "").split(",", 1)[0])
    if parcel == "36-13" and street == ["HUNTING", "STREET"] and number in {"21", "23", "21-23"}:
        return ((1, 650), (1, 700), (2, 900))
    return ()


def _public_group(result, beds, area):
    grouped = {"beds": beds, "example_living_sqft": area, "status": result["status"], "records": []}
    if result["status"] != "assessor_leads_only":
        return grouped
    candidates = result["leads"]
    close_parents = {row["parent_parcel"] for row in candidates if row["distance_miles"] <= 0.25}
    radius = 0.25 if len(close_parents) >= 3 else 0.5
    seen = set()
    picked = []
    for row in candidates:
        distance = row["distance_miles"]
        parent = row["parent_parcel"]
        if distance > radius or parent in seen:
            continue
        seen.add(parent)
        if len(picked) >= 4:
            continue
        book, page = reference_pair(row["assessor_book_page"])
        key = row["unit_parcel"]
        fields = ("parent_parcel", "unit_parcel", "address", "unit", "assessor_sale_date",
                  "assessor_living_sqft", "beds", "full_baths", "half_baths", "assessor_year_built")
        picked.append({**{field: row[field] for field in fields},
                       "distance_miles": round(distance, 3), "book": book, "page": page,
                       "assessor_record_url": ASSESSOR + "?" + urlencode({
                           "$where": f"map_lot='{key}' AND yearofassessment=2027",
                           "$select": ("map_lot,gisid,address,unit,book_page,saledate,interior_livingarea,"
                                       "interior_bedrooms,interior_fullbaths,interior_halfbaths,condition_yearbuilt"),
                       })})
    return {**grouped, "records": picked, "radius_miles": radius, "distinct_parent_parcels": len(seen)}


async def hunting_public_research(client, parcel, civic_address, lat, lon):
    targets = hunting_research_targets(parcel, civic_address)
    groups = await asyncio.gather(*(find(client, parcel=parcel, lat=lat, lon=lon, beds=beds, area=area)
                                    for beds, area in targets))
    return {"status": "research_only" if any(g["status"] == "assessor_leads_only" for g in groups) else "unavailable",
            "parcel_number": parcel, "source_url": ASSESSOR_SOURCE,
            "groups": [_public_group(g, *target) for g, target in zip(groups, targets)]}
