"""City permit declarations for research only, never budgets or comp values."""

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from math import asin, cos, radians, sin, sqrt
import re
from urllib.parse import urlencode

import httpx

from cambridge_parcels import ADDR, split_address

API = "https://data.cambridgema.gov/resource/9qm7-wbdc.json"
SOURCE = "https://data.cambridgema.gov/d/9qm7-wbdc"
LOT = r"[0-9]{1,4}-[0-9]{1,5}[A-Z]?"
SCOPE = "Building: New Construction"
USE = "Multi Family (3 or more dwelling units)"
RADIUS = .5
LIMIT = 75
TIMEOUT = httpx.Timeout(8, connect=3)
FIELDS = ("id,full_address,mbl,issue_date,status,permit_type,proposed_building_use,latitude,longitude,"
          "gross_square_footage,proposed_count_of_dwelling,total_cost_of_construction,stories_above_grade")


def _point(lat, lon):
    y, x = float(lat), float(lon)
    if not 42.30 < y < 42.45 or not -71.25 < x < -71.02:
        raise ValueError("Non-Cambridge coordinates")
    return y, x


def _distance(lat, lon, y, x):
    a, b, c, d = map(radians, (lat, lon, y, x))
    return 3958.76 * 2 * asin(sqrt(min(1, sin((c-a)/2)**2 + cos(a)*cos(c)*sin((d-b)/2)**2)))


def _number(value, lower, upper, *, integer=False):
    n = Decimal(str(value))
    if not n.is_finite() or not lower <= n <= upper or (integer and n != n.to_integral_value()):
        raise ValueError("Invalid permit figure")
    return int(n) if integer else float(n)


def _parse(row, parcel, today, cutoff):
    mbl, ident, full = (row[k] for k in ("mbl", "id", "full_address"))
    if (not isinstance(mbl, str) or mbl == parcel or not re.fullmatch(LOT, mbl)
            or not isinstance(ident, str) or not re.fullmatch(r"[0-9]{1,12}", ident)
            or not isinstance(full, str) or len(full) > 150
            or not re.fullmatch(r"[^,]+,\s*Cambridge,\s*MA(?:\s+\d{5})?", full, re.I)
            or row.get("permit_type") != SCOPE or row.get("proposed_building_use") != USE
            or row.get("status") not in {"Active", "Complete"}):
        return None
    when = date.fromisoformat(row["issue_date"].split("T", 1)[0])
    if not cutoff <= when <= today:
        return None
    address = full.split(",")[0].strip()
    number, street = split_address(address)
    if not number or not street:
        return None
    return {
        "parcel_number": mbl, "permit_id": ident, "address": address, "issued_on": when.isoformat(),
        "dwellings": _number(row["proposed_count_of_dwelling"], 6, 12, integer=True),
        "gross_sqft": _number(row["gross_square_footage"], 7000, 12000),
        "stories": _number(row["stories_above_grade"], 1, 8, integer=True),
        "construction_declared_usd": _number(row["total_cost_of_construction"], 10000, 50000000),
        "city_permit_status": row["status"],
        "source_url": API + "?" + urlencode({"$where": f"id='{ident}'"}),
        "_address_identity": (number, street),
        "_point": _point(row["latitude"], row["longitude"]),
    }


async def nearby(client, parcel, lat, lon, *, today=None):
    result = {"status": "unavailable", "source_url": SOURCE, "parcel_number": parcel,
              "radius_miles": RADIUS, "entries": []}
    if not isinstance(parcel, str) or not re.fullmatch(LOT, parcel):
        return result
    try:
        lat, lon = _point(lat, lon)
        today = today or date.today()
        cutoff = today - timedelta(days=1096)
        # Search a slightly wider rectangle than the final crow-flight circle.
        where = (f"latitude between {lat-.008:.7f} and {lat+.008:.7f} AND "
                 f"longitude between {lon-.011:.7f} and {lon+.011:.7f} AND "
                 f"issue_date >= '{cutoff.isoformat()}T00:00:00' AND "
                 "proposed_count_of_dwelling between 6 and 12 AND gross_square_footage between 7000 and 12000")
        response = await client.get(API, params={"$where": where, "$select": FIELDS,
                                                 "$limit": LIMIT, "$order": "issue_date DESC,id"}, timeout=TIMEOUT)
        response.raise_for_status()
        raw = response.json()
        if not isinstance(raw, list) or len(raw) >= LIMIT:
            return result
        candidates = {}
        for row in raw:
            try:
                candidate = _parse(row, parcel, today, cutoff)
            except (ValueError, TypeError, AttributeError, KeyError, InvalidOperation):
                continue
            if candidate is not None:
                candidates.setdefault(candidate["parcel_number"], []).append(candidate)
        if not candidates:
            return {**result, "status": "research_only"}
        ids = ",".join(f"'{mbl}'" for mbl in sorted(candidates))
        response = await client.get(ADDR, params={"$where": f"ml in ({ids})",
                  "$select": "stnm,full_addr,ml,the_geom", "$limit": 250}, timeout=TIMEOUT)
        response.raise_for_status()
        points = response.json()
        if not isinstance(points, list) or len(points) >= 250:
            return result
        entries = []
        for mbl, matching in candidates.items():
            if len(matching) != 1:
                continue  # Multiple scopes on one parcel need reconciliation first.
            candidate = matching[0]
            number, street = candidate.pop("_address_identity")
            permit_point = candidate.pop("_point")
            equivalent = set()
            for point in points:
                if (not isinstance(point, dict) or point.get("ml") != mbl
                        or str(point.get("stnm") or "").upper().strip() != number
                        or split_address(point.get("full_addr") or "") != (number, street)):
                    continue
                geo = point.get("the_geom") or {}
                if not isinstance(geo, dict) or geo.get("type") != "Point":
                    continue
                try:
                    x, y = geo["coordinates"]
                    equivalent.add(_point(y, x))
                except (ValueError, TypeError, KeyError):
                    continue
            if len(equivalent) != 1:
                continue
            pos = equivalent.pop()
            if _distance(*permit_point, *pos) > .05:
                continue
            distance = _distance(lat, lon, *pos)
            if distance <= RADIUS:
                entries.append((distance, candidate))
        ranked = sorted(entries, key=lambda item: (item[0], item[1]["parcel_number"]))[:4]
        return {**result, "status": "research_only",
                "entries": [{**row, "distance_miles": round(distance, 3)} for distance, row in ranked]}
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError):
        return result
