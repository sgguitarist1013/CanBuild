"""Reviewed Massachusetts DLS transfer classifications; never deed or value evidence."""

import json
import re
from datetime import date, datetime
from pathlib import Path

from parcel_engine import requested_house_number, street_tokens

SOURCE = "https://dlsgateway.dor.state.ma.us/gateway/DLSPublic/ParcelSearch"
CODE_GUIDE = "https://www.mass.gov/doc/property-type-codes/download#page=13"

_HOUSE = re.compile(r"^\s*\d+[a-z]?(?:\s*[-–—]\s*\d+[a-z]?)?\s+", re.I)
_UNIT = re.compile(r"\s*(?:#\s*|\s+(?:UNIT|APT\.?)[ ]+)([a-z0-9-]+)\s*$", re.I)
_PARCEL = re.compile(r"[A-Z0-9]+(?:-[A-Z0-9]+)+")
# Symbols in the public export separate map, block, lot and condo suffix.
# They do not establish that a condo is the same asset as its parent lot.
_EXPORT_PARCEL = re.compile(r"[A-Z0-9]+(?:_+[A-Z0-9]+)+_?")


def _date(value):
    value = str(value)
    for pattern in ("%Y-%m-%d", "%Y%m%d"):
        try:
            parsed = datetime.strptime(value, pattern).date()
            if parsed.strftime(pattern) == value:
                return parsed
        except ValueError:
            pass
    return None


def _address(value, unit=None):
    street = str(value or "").split(",", 1)[0].strip()
    match = _UNIT.search(street)
    unit = str(unit or "").strip().upper()
    if match:
        embedded = match[1].upper()
        if unit and unit != embedded:
            return None
        unit = embedded
        street = street[:match.start()].rstrip()
    number = requested_house_number(street)
    rest = tuple(street_tokens(_HOUSE.sub("", street, count=1)))
    return (number, rest, unit) if number and rest else None


def _load():
    rows = json.loads((Path(__file__).parent / "docs/verified_la3_transfers.json").read_text())
    index = {}
    for row in rows:
        municipality, parcel = row["municipality"].upper(), row["parcel"]
        exported_parcel = row["la3_parcel"]
        sold, checked = _date(row["sale_date"]), _date(row["checked_on"])
        unit = row.get("unit")
        addresses = [_address(value, unit) for value in (row["civic"], *row["verified_aliases"])]
        years = row["fiscal_years"]
        if (not _PARCEL.fullmatch(parcel) or not _EXPORT_PARCEL.fullmatch(exported_parcel)
                or re.sub(r"_+", "-", exported_parcel.rstrip("_")) != parcel
                or (unit is not None and parcel.rsplit("-", 1)[-1] != unit)
                or not sold or not checked or sold > checked or not all(addresses)
                or type(row["sale_price"]) is not int or row["sale_price"] < 1
                or row["nal_code"] not in ("", "U")
                or not years or len(set(years)) != len(years)
                or any(type(year) is not int or not sold.year <= year <= checked.year + 1 for year in years)):
            raise ValueError(f"Invalid state transfer record: {municipality} {parcel}")
        key = (municipality, parcel, sold.isoformat(), row["sale_price"])
        if key in index:
            raise ValueError(f"Duplicate state transfer record: {municipality} {parcel}")
        index[key] = (row, frozenset(addresses))
    return index


_REVIEWED = _load()


def _public(row):
    private = row["nal_code"] == "U"
    return {
        "status": "private_off_market" if private else "no_non_arm_length_flag_reported",
        "sale_date": row["sale_date"], "reported_address": row["civic"],
        "checked_on": row["checked_on"], "fiscal_years": list(row["fiscal_years"]),
        "classification_code": "U" if private else None,
        "source_url": SOURCE, "code_guide_url": CODE_GUIDE,
    }


def reviewed_transfer(municipality, parcel, address, sold, price, *, unit=None):
    """Bind evidence to the same parcel, civic scope, date and consideration."""
    day = _date(sold)
    if not day or type(price) is not int:
        return None
    hit = _REVIEWED.get((str(municipality or "").upper(), parcel, day.isoformat(), price))
    if hit and _address(address, unit) in hit[1]:
        return _public(hit[0])
    return None


def subject_history(municipality, parcel_number, address):
    """Separate reviewed history; never claim it is the latest transfer."""
    addr = _address(address)
    reviewed = [
        _public(row) for (city, parcel, _, _), (row, addresses) in _REVIEWED.items()
        if city == str(municipality or "").upper() and parcel == parcel_number and addr in addresses
    ]
    return sorted(reviewed, key=lambda row: row["sale_date"], reverse=True)


def hunting_finished_lead_history():
    """A reviewed sale-date discrepancy, not a substitute for exact unit deed review."""
    item = reviewed_transfer("Cambridge", "36-14-2", "145 Willow St", "2025-01-31", 1_100_000, unit="2")
    if item:
        return [{**item, "unit": "2", "unit_parcel": "36-14-2", "status": "municipal_assessor_date_differs"}]
    return []
