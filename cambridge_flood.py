"""Optional Cambridge FloodViewer 2025 exact-parcel evidence, not design approval."""
import re

import httpx

from cambridge_parcels import split_address

SOURCE = "https://www.cambridgema.gov/services/floodmap"
RULES = ("https://www.cambridgema.gov/-/media/files/publicworksdepartment/stormwatermanagement/"
         "floodviewerupdate2025/november2025finalregulations.pdf")
DESIGN_GUIDANCE = "https://www.cambridgema.gov/services/climateresiliencezoning"
LAYER = ("https://services1.arcgis.com/WnzC35krSYGuYov4/arcgis/rest/services/"
         "FV2025_Parcels_FINAL_DRAFT_FOR_PUBLIC_REVIEW/FeatureServer/192")
FIELDS = "ML,Full_Addr,MIN_GRND,MAX_GRND,LTFE_10perc,LTFE_1perc"
LOT = r"[0-9]{1,4}[A-Z]?-[0-9]{1,5}[A-Z]?"


def elevation(value, *, allow_na=False):
    if allow_na and value == "N/A":
        return None
    if type(value) not in (int, float, str) or not re.fullmatch(r"-?[0-9]{1,3}(?:\.[0-9]{1,3})?", str(value)):
        raise ValueError("Missing or unexpected City elevation")
    return float(value)


def parse(data, parcel_id, verified_street):
    base = {"status": "unavailable", "source_url": SOURCE}
    if not isinstance(data, dict) or data.get("error") or data.get("exceededTransferLimit"):
        return base
    rows = data.get("features")
    if not isinstance(rows, list):
        return base
    if not rows:
        return {**base, "status": "no_exact_record"}
    if len(rows) != 1 or not isinstance(rows[0], dict):
        return base
    attrs = rows[0].get("attributes")
    if not isinstance(attrs, dict) or attrs.get("ML") != parcel_id or not isinstance(attrs.get("Full_Addr"), str):
        return base
    requested, street = split_address(verified_street)
    listed, city_street = split_address(attrs["Full_Addr"])
    if not requested or not street or street != city_street or listed not in {requested, *requested.split("-")}:
        return base
    try:
        low, high = (elevation(attrs.get(f)) for f in ("MIN_GRND", "MAX_GRND"))
        ten, one = (elevation(attrs.get(f), allow_na=True) for f in ("LTFE_10perc", "LTFE_1perc"))
    except ValueError:
        return base
    if low > high or (ten is not None and one is not None and ten > one):
        return base
    # This is a difference against parcel-wide modeled extrema, not surveyed
    # grade at the building or the rise of an accessible path.
    offset = ({"min_ft": round(one - high, 3), "max_ft": round(one - low, 3)}
              if one is not None and one > high else None)
    return {**base, "status": "verified_map_record", "parcel_number": parcel_id,
            "datum": "Cambridge City Base", "projection_year": 2070,
            "ltfe_10pct_ft": ten, "ltfe_1pct_ft": one,
            "modeled_ground_min_ft": low, "modeled_ground_max_ft": high,
            "habitable_protection_above_modeled_ground_ft": offset,
            "regulations_url": RULES, "design_guidance_url": DESIGN_GUIDANCE}


async def lookup(client, parcel_id, verified_street):
    if not isinstance(parcel_id, str) or not re.fullmatch(LOT, parcel_id):
        return {"status": "unavailable", "source_url": SOURCE}
    try:
        r = await client.get(LAYER + "/query", params={
            "f": "json", "where": f"ML='{parcel_id}'", "outFields": FIELDS,
            "returnGeometry": "false", "resultRecordCount": 3,
        }, timeout=httpx.Timeout(6, connect=3))
        r.raise_for_status()
        return parse(r.json(), parcel_id, verified_street)
    except (httpx.HTTPError, ValueError):
        return {"status": "unavailable", "source_url": SOURCE}
