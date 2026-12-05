"""Lynn's published December 2025 local map and independent State geography."""
from functools import lru_cache
import gzip
import hashlib
import json
import math
from pathlib import Path
import re

import httpx
from shapely.affinity import scale
from shapely.geometry import shape
from shapely.errors import GEOSException

SERVICE = "https://services8.arcgis.com/vFKGBS59j3zLGs8e/arcgis/rest/services/Lynn_s_Zoning_Map_251209_WFL1/FeatureServer"
SOURCE = SERVICE + "/11"
SITE = "https://www.lynnma.gov/cms/One.aspx?pageId=136758&portalId=109810"
FILES = "https://www.lynnma.gov/UserFiles/Servers/Server_109726/File/CityGovernment/Departments/Inspectional%20Services/Zoning/"
MAP = FILES + "Lynn%20Zoning%20Map%20-%2024x36.pdf"
CODE = FILES + "Lynn%20Zoning%20Ordinance%20v2025-12-09%20as%20adopted.pdf"
STATE = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=218"
VINTAGE = "2025-12-09"
FILE = Path(__file__).parent / "static_data/lynn_frontage.json.gz"
CROSSWALK = {"CB": "BC", "LI": "IL", "HI": "IH", "RTOD": "RT"}
NAMES = {
    "B1": "Neighborhood Business", "B2": "Urban Business", "BC": "Central Business",
    "CIV": "Civic", "IH": "Heavy Industrial", "IL": "Light Industrial",
    "M1": "Mixed Use Midrise", "M2": "Mixed Use Highrise", "MV": "Medical Village",
    "R1": "Single Family Residential", "R2": "Two Family Residential", "R3": "Medium Density Residential", "R4": "High Density Residential",
    "RD": "Research and Development", "RT": "Riverworks Transit-Oriented Development",
}
ATLAS = {"163CBD": "CBD", "163R4": "R4", "163R5": "R5"}
DIMENSIONS = {
    "R2": (2375, None), "R3": (1500, 1000), "R4": (350, 350), "B1": (500, 400),
    "B2": (500, 400), "BC": (150, 100), "M1": (500, 400), "M2": (350, 350),
    "MV": (1500, 1500), "RT": (350, None),
}
FRONTAGE_CONTENT_DIGEST = "14b37e41fa822c56995e2a56174a0fa502bb95a93befebdc1b25dc49c62413c0"
LAYER_DIGESTS = {"9": "089c862c85393f2e254f52a57200231af731ad2698e270a27751952091a0a0fa",
                 "10": "f3a7afc8841e24d36821b628ca3c1aaaf7a7ad4c02ea5f5d72018af3c7a27795"}
MULTIFAMILY = {**dict.fromkeys(("R3", "B1", "RD"), "listed as special permit"),
               **dict.fromkeys(("R4", "M1", "M2", "RT"), "listed by right subject to other rules"),
               **dict.fromkeys(("B2", "BC"), "listed by right on upper stories, subject to footnote (a) and other rules")}
LAYERS = {
    "9": ("Required ground-floor commercial", "32",
          "Check the project frontage: 75% of the building linear footage within 70 ft of the marked frontage must be occupied by qualifying commercial uses, with at least 20 ft active depth (or building depth if less). Special permit may alter the requirement. Within 70 ft, parking must be screened from the street by compliant commercial uses."),
    "10": ("Required thoroughfares", "31",
           "Check required street alignment and network connections. Section 7.D allows centerline movement up to 25 ft subject to network and intersection spacing conditions."),
}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"[0-9]{3}-[0-9]{3}-[0-9]{3}", str(lot or ""))
                and re.fullmatch(r"M_[0-9]{6}_[0-9]{6}", str(loc or "")))


def exact_fee(parcel):
    return (parcel.get("type") == "FEE" and parcel.get("parcel_number") == parcel.get("full_number")
            and parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))


@lru_cache(maxsize=1)
def local_shapes():
    raw = gzip.decompress(FILE.read_bytes())
    if hashlib.sha256(raw).hexdigest() != FRONTAGE_CONTENT_DIGEST:
        raise ValueError("Unexpected Lynn frontage snapshot")
    data = json.loads(raw)
    if data["source_digests"] != LAYER_DIGESTS or data["counts"] != {"9": 171, "10": 3}:
        raise ValueError("Unexpected Lynn source metadata")
    geometries = {key: shape(data["layers"][key]) for key in LAYERS}
    if any(g.geom_type not in {"Polygon", "MultiPolygon"} or not g.is_valid or g.area <= 0 for g in geometries.values()):
        raise ValueError("Invalid Lynn frontage")
    return geometries


def local_layers(parcel):
    checked = []
    shapes = local_shapes()
    for key, (name, page, detail) in LAYERS.items():
        share = shapes[key].intersection(parcel).area / parcel.area
        row = {"name": name, "source_url": SERVICE + "/" + key,
               "status": "mapped_intersections" if share > 0 else "none_in_this_layer",
               "scope_note": "Frontage and alignment geography, not a whole-lot overlay. Floodplain Overlay (O-FP) and later amendments not checked here.",
               "mapped_overlays": []}
        if share > 0:
            row["mapped_overlays"].append({"name": name, "effect": detail,
                                          "intersection": "most_or_all" if share >= .98 else "part" if share >= .02 else "boundary_or_sliver",
                                          "rule_url": CODE + "#page=" + page, "source_url": row["source_url"]})
        checked.append(row)
    return checked


async def screen(client, parcel, latitude, p, decode):
    verdict = {"district": None, "raw_district": None, "state": "unavailable", "layers": [], "source_url": SOURCE}
    if not exact_fee(p) or not 42 < latitude < 43 or parcel is None or not parcel.is_valid or parcel.area <= 0:
        return verdict
    factor = 3.280839895 * math.cos(math.radians(latitude))
    polygon = scale(parcel, xfact=1 / factor, yfact=1 / factor, origin=(0, 0))
    lot, loc = p["parcel_number"], p["loc_id"]
    try:
        reply = await client.get(SOURCE + "/query", params={
            "f": "json", "where": f"PROP_ID = '{lot}' OR LOC_ID = '{loc}'",
            "outFields": "PROP_ID,LOC_ID,ZONE", "returnGeometry": "true",
            "outSR": 3857, "resultRecordCount": 6,
        }, timeout=httpx.Timeout(8, connect=3))
        reply.raise_for_status()
        data = reply.json()
        sr, rows = data.get("spatialReference") or {}, data.get("features")
        if (data.get("error") or data.get("exceededTransferLimit")
                or not isinstance(rows, list)
                or (rows and sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100})):
            return verdict
        verdict["state"] = "identity_or_geometry_unverified"
        if len(rows) == 1:
            attrs = rows[0]["attributes"]
            raw = attrs.get("ZONE")
            district = CROSSWALK.get(raw, raw)
            if attrs.get("PROP_ID") == lot and attrs.get("LOC_ID") == loc and district in NAMES:
                feature = decode(rows[0]["geometry"])
                if (feature.is_valid and feature.geom_type in {"Polygon", "MultiPolygon"}
                        and feature.area > 0
                        and feature.intersection(polygon).area >= .98 * max(feature.area, polygon.area)):
                    verdict.update(district=district, raw_district=raw, state="matched")
    except (httpx.HTTPError, ValueError, AttributeError, KeyError, TypeError, GEOSException):
        pass
    # Frontage geometry is separate from the City base query, and must never
    # be reinterpreted as a second base district or a project-wide requirement.
    verdict["layers"] = local_layers(polygon)
    return verdict


def first_pass(zone, detail, state):
    district = zone.get("district") if zone.get("source_url") == SOURCE else None
    raw = (detail or {}).get("raw_district")
    valid = district in NAMES and (detail or {}).get("state") == "matched" and CROSSWALK.get(raw, raw) == district
    memo = "No City base district verified for this parcel."
    if valid:
        memo = f"The City December 2025 map shows {district} ({NAMES[district]})."
        if raw != district:
            memo += f" The interactive raw label {raw} corresponds to {district} in the published ordinance and map legend."
    refs = [{"title": "Lynn published local zoning map", "source_url": MAP,
             "summary": memo + " Mapped evidence only. Floodplain Overlay (O-FP) and later adopted changes have not been verified.",
             "links": [{"name": "City zoning publication", "url": SITE},
                       {"name":"City parcel zoning layer", "url":SOURCE}, {"name":"City December 2025 ordinance", "url":CODE}]}]
    rows = (state or {}).get("mapped_overlays", [])
    aliases = {"CBD":"BC", "R4":"R4"}
    conflict = any(aliases.get(r["name"]) != district for r in rows) if valid else bool(rows)
    if rows:
        refs.append({"title":"Separate State Section 3A geography", "source_url":STATE,
                     "summary":("The pre-rewrite State compliance map does not match the published City base district. Do not apply the older label or its standards here. "
                                if conflict else
                                "The earlier State geography is consistent with the City label; it does not add an overlay or establish current development rights. ")
                               + "Use the published City text and applicable project review."})
    if valid and not conflict:
        route = MULTIFAMILY.get(district, "not listed as permitted in the general multifamily use row")
        refs.append({"title": f"{district} published multifamily use route", "source_url": CODE + "#page=6",
                     "summary": f"The City table shows general multifamily is {route}. This is not parcel or project approval; special residential use rows may differ.",
                     "links": [{"name": "Use table footnotes", "url": CODE + "#page=8"}]})
    if valid and not conflict and district in DIMENSIONS:
        nominal, special = DIMENSIONS[district]
        text = f"Section 4 lists {nominal:,} sq ft minimum lot area per dwelling."
        if special is not None and special != nominal:
            text += f" The separate special-permit column lists {special:,} sq ft."
        text += " Apply only to an eligible residential use; frontage, use, building dimensions and other constraints still govern. No buildable unit count calculated."
        refs.append({"title":f"{district} published dimensional screen", "source_url": CODE + "#page=14", "summary":text,
                     "links":[{"name":"City use table", "url":CODE + "#page=6"}]})
    return {"status":"mapped_local_zoning" if valid else "local_zoning_unverified",
            "base_district":district if valid else None,"base_concept":None,"map_url":MAP,
            "conditional_paths":[],"lynn_references":refs,
            "geographic_layer_checks":(detail or {}).get("layers", []) + ([state] if state else [])}
