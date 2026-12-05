"""Parcel-level dated references from a regional planning source, not operative zoning."""
from datetime import date
from math import isfinite
import re

from shapely.errors import GEOSException
from shapely.ops import unary_union

SERVICE = ("https://portal.mvpc.org/arcgis/rest/services/MVPC_EconomicDevelopment/"
           "MVPC_Zoning_and_Zoning_Overlays/MapServer")
BASE = SERVICE + "/1"
OVERLAYS = SERVICE + "/0"
TOWNS = {"HAVERHILL": 128, "LAWRENCE": 149, "ANDOVER": 9}
CODES = {
    "HAVERHILL": "https://ecode360.com/6262973",
    "LAWRENCE": "https://www.cityoflawrence.com/331/Planning---Zoning---Permitting",
    "ANDOVER": "https://andoverma.gov/DocumentCenter/View/10732/Re-Codified-Andover-Zoning-Bylaw-",
}
LETTERS = {"HAVERHILL": (163, {"128DSGOD", "128MSGROD", "128WD-C", "128WD-E"}),
           "LAWRENCE": (190, {"149MFHOA"}),
           "ANDOVER": (12, {"9MOD_B", "9MOD_DT1", "9MOD_DT2", "9MOD_DTR", "9MOD_RR_E", "9MOD_RR_W"})}
# These source objects have reviewed self-touching rings. Repair remains
# restricted to same-area polygon results; a different failure is withheld.
BASE_RING_REPAIR = {("HAVERHILL", 561, "RH"), ("HAVERHILL", 593, "CC"),
                    ("LAWRENCE", 204, "B-2"), ("LAWRENCE", 212, "R-2")}
LABELS = {
    "HAVERHILL": {
        "MRHID": ("Market Rate Housing Incentive District", "Incentive geography, not a zoning permission."),
        "UCH-TIF": ("Urban Center Housing Tax Increment Financing", "Tax incentive geography, not a zoning permission."),
        "MSTDD": ("Merrimack Street Transformative Development District", "Economic development geography, not a zoning permission."),
        "MSGROD": ("Merrimack Street Gateway Renaissance Overlay", "Regional map has no verified revision date; local boundary, adoption and standards need separate confirmation."),
        "WD-A": ("Waterfront A: Washington Street Area", "Regional map has no verified revision date. This is not the mapped State Section 3A Waterfront C or E geography."),
        "WD-B": ("Waterfront B: South Side of Merrimack Street", "Review its relationship with the Gateway Renaissance Overlay under §§9.3.4 and 9.5; do not stack allowances."),
    } | {f"DSGOD-{c}": (f"Downtown Smart Growth Overlay District, Subzone {c}",
                        "Undated regional subzone reference; the State's broader Section 3A map does not confirm this local subzone.") for c in "ABCDE"},
    "LAWRENCE": {
        "MBTA": ("Regional multifamily layer", "Regional atlas description is not the governing district name. The signed State letter names the MBTA Community Development Overlay District."),
        "SG": ("Regional 40R geography", "Generic regional label; the exact local district, current boundary and ordinance are not verified."),
        "HD": ("Regional historic geography", "Generic regional label; no current designation or review requirement is established."),
    },
    "ANDOVER": {"MBTA": ("Regional multifamily layer", "An Excel-style source date is not verified. Check the separate State geography and adopted Town rules.")},
}


def parcel_ids(city, lot, loc):
    return bool(city in TOWNS and re.fullmatch(r"[0-9A-Z]{1,8}(?:-[0-9A-Z]{1,9}){1,4}", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}|M_\d{6}_\d{6}", str(loc or "")))


def exact_fee(city, parcel):
    return (parcel.get("type") == "FEE" and parcel.get("parcel_number") == parcel.get("full_number")
            and parcel_ids(city, parcel.get("parcel_number"), parcel.get("loc_id")))


def map_date(raw):
    if type(raw) not in (int, float) or not isfinite(raw) or not 19900101 <= raw <= 99991231 or int(raw) != raw:
        return None
    s = str(int(raw))
    try:
        value = date(int(s[:4]), int(s[4:6]), int(s[6:]))
    except ValueError:
        return None
    return value.isoformat() if value <= date.today() else None


def verified_town(city, attrs):
    return (str(attrs.get("TOWN") or "").strip().upper() == city
            and type(attrs.get("TOWNNUM")) in (int, float) and attrs["TOWNNUM"] == TOWNS[city])


def checked_hits(city, parcel, rows, polygon):
    hits = []
    for row in rows:
        attrs = row["attributes"]
        g = polygon(row.get("geometry"), attrs)
        if g.is_empty or not g.is_valid or not isfinite(g.area) or g.area <= 0:
            raise ValueError("Invalid regional geometry")
        clipped = g.intersection(parcel)
        if clipped.area > max(.1, parcel.area * .0001):
            # Query town name or ID: a materially intersecting row
            # with a missing or inconsistent town number blocks that layer.
            if not verified_town(city, attrs):
                raise ValueError("Unverified regional town identifier")
            hits.append((attrs, clipped))
    return hits


def base_match(city, parcel, rows, polygon):
    hits = checked_hits(city, parcel, rows, polygon)
    groups = {}
    for a, g in hits:
        code, name, dated = a.get("TOWNZONE"), a.get("ZONE_NAME"), map_date(a.get("CURR_AS_OF"))
        if not (isinstance(code, str) and re.fullmatch(r"[A-Z0-9-]{1,15}", code)
                and isinstance(name, str) and re.fullmatch(r"[\w .,'’&():/-]{1,100}", name) and dated):
            return None
        groups.setdefault((code, name, dated), []).append(g)
    if len(groups) != 1:
        return None
    (code, name, dated), shapes = next(iter(groups.items()))
    if unary_union(shapes).area / parcel.area < .98:
        return None
    return {"district": code, "district_description": name, "source_url": BASE, "source_updated_at": dated,
            "historical_reference": True, "map_feed": "dated_regional_polygon", "current_amendments_verified": False,
            "match_method": "Dated regional polygon covers at least 98% of the exact fee parcel without a competing district",
            "snapshot_note": f"Regional planning map dated {dated}. Current City or Town base zoning remains unverified.",
            "regulatory_links": [{"name": "Municipal zoning reference", "url": CODES[city]}]}


def overlay_layer(city, parcel, rows, polygon, *, unavailable=False):
    result = {"name": "MVPC regional overlay references", "source_url": OVERLAYS, "status": "unavailable",
              "scope_note": "Regional layers may be undated or incomplete. They do not confirm active local overlays or rule out other districts.",
              "mapped_overlays": []}
    if unavailable:
        return result
    try:
        groups = {}
        unknown = False
        for a, g in checked_hits(city, parcel, rows, polygon):
            code = a.get("OVCODE")
            if not isinstance(code, str) or code not in LABELS[city]:
                unknown = True
                continue
            groups.setdefault(code, []).append(g)
        for code, shapes in sorted(groups.items()):
            label, effect = LABELS[city][code]
            share = unary_union(shapes).area / parcel.area
            result["mapped_overlays"].append({"name": label, "intersection": "most_or_all" if share >= .98 else "part",
                                               "effect": effect, "rule_url": CODES[city]})
        if unknown:
            result["scope_note"] += " Additional regional hits have generic or unsupported labels and are not classified."
        if groups:
            result["status"] = "mapped_intersections"
        elif not unknown:
            result["status"] = "none_in_this_layer"
    except (GEOSException, TypeError, ValueError, KeyError, AttributeError):
        result["mapped_overlays"] = []
    return result


def first_pass(city, regional, state_layer, atlas):
    layers = [regional] + ([state_layer] if state_layer else [])
    refs = []
    page, codes = LETTERS.get(city, (None, set()))
    if state_layer and state_layer.get("status") == "mapped_intersections" and any(
        r.get("code") in codes for r in (atlas or {}).get("districts", [])
    ):
        summary = ("The signed letter identifies the MBTA Community Development Overlay District; it is distinct from generic historic and 40R maps."
                   if city == "LAWRENCE" else
                   "The signed letter identifies six Andover multifamily districts. Local subdistrict boundaries, later amendments and project standards still need verification."
                   if city == "ANDOVER" else
                   "The signed letter identifies Downtown Smart Growth, Merrimack Street Gateway Renaissance and Waterfront C/E compliance geography. Waterfront A/B and regional incentive layers are separate.")
        refs.append({"title": "Signed State multifamily compliance letter",
                     "summary": summary + " Compliance is not parcel entitlement, legal occupancy, or a unit count.",
                     "source_url": f"https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page={page}"})
    return {"status": "local_zoning_unverified", "base_district": None, "base_concept": None,
            "map_url": BASE, "conditional_paths": [], "mvpc_references": refs,
            "geographic_overlay_check": regional, "geographic_layer_checks": layers}
