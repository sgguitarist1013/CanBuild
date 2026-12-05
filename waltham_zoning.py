"""Exact-parcel Waltham references; State map overlap is not a local boundary ruling."""
import gzip
import json
from functools import lru_cache
from pathlib import Path
import re

from shapely.affinity import scale
from shapely.geometry import shape

MAP = "https://www.city.waltham.ma.us/DocumentCenter/View/2372/Zoning-Map---City-Color-Scheme---36x36---Mbta-Overlay-Districts-0"
CODE = "https://ecode360.com/26938383"
DIMENSIONS = "https://ecode360.com/51587455"
AFFORDABLE = "https://ecode360.com/26938393"
RIVER_CODE = "https://ecode360.com/26938382"
MAP_DATE = "2026-08-04"
LETTER = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=437"
DISTRICTS = {
    "308HR1": "Hope Avenue Redevelopment District One (HR1)",
    "308RI": "Roberts Industrial",
    "308RRC": "Roberts Residence C",
    "308WC": "Waverley Commercial",
    "308WI": "Waverley Industrial",
}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"R\d{3} \d{3} [0-9A-Z]{4}", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


def exact_fee(parcel):
    return (parcel.get("type") == "FEE" and parcel.get("parcel_number") == parcel.get("full_number")
            and parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))


FILE = Path(__file__).parent / "static_data/waltham_aug2026_zoning.json.gz"
FINGERPRINT = "b3fcc5bf31d33451f8582f7abff3efb3fbcdbcbc6fda8fb8533a37a01267c0e4"
BASE_CODES = frozenset("BA BB BC C CR HR1 HR2 I LC RA1 RA2 RA3 RA4 RB RC RD".split())


@lru_cache(maxsize=1)
def shapes():
    with gzip.open(FILE, "rt") as f:
        d = json.load(f)
    if (d.get("sha256") != FINGERPRINT or d.get("crs") != "EPSG:3857"
            or not 0 <= d.get("alignment_error_ft", 99) <= 1.25 or not .9999 <= d.get("boundary_overlap", 0) <= 1
            or d["districts"].keys() != BASE_CODES | {"Riverfront"}):
        raise ValueError("Waltham static map metadata could not be verified")
    out = {key:shape(geometry) for key,geometry in d["districts"].items()}
    if any(g.is_empty or not g.is_valid or g.geom_type not in {"Polygon","MultiPolygon"} for g in out.values()):
        raise ValueError("Invalid Waltham map geometry")
    return out


def screen(lot, feet_per_map_unit, data=None):
    if lot.is_empty or not lot.is_valid or not lot.area > 0 or not 2 < feet_per_map_unit < 3:
        raise ValueError("Invalid Waltham parcel geometry")
    data = shapes() if data is None else data
    local = scale(lot, xfact=1/feet_per_map_unit, yfact=1/feet_per_map_unit, origin=(0, 0))
    # Treat small drafting or boundary differences as uncertain, never a
    # basis to apply current district rules to a cross-boundary property.
    by_code = {key:g.intersection(local).area/local.area for key,g in data.items() if key != "Riverfront"}
    candidates = [key for key,v in by_code.items() if v > .005]
    base = candidates[0] if len(candidates) == 1 and by_code[candidates[0]] >= .98 else None
    river = data["Riverfront"]
    area = river.intersection(local).area/local.area
    hit = ("most_or_all" if area >= .98 else "part" if area >= .02 else
           "boundary_or_sliver" if area > 0 or river.distance(local)*feet_per_map_unit <= 2 else None)
    layer = {"name":"August 2026 City Riverfront Overlay reference","source_url":MAP,
             "status":"mapped_intersections" if hit else "none_in_this_layer",
             "scope_note":"Dated City exhibit outline only. Does not rule out later changes, other overlays or flood requirements.",
             "mapped_overlays":[]}
    if hit:
        layer["mapped_overlays"].append({"name":"Riverfront Overlay District","intersection":hit,
            "effect":"Article VIII §8.4 is a separate elective special-permit route; the reference outline is not permit eligibility or authority to combine allowances.",
            "rule_url":RIVER_CODE})
    return {"source_url":MAP, "district":base,
            "state":"historical_match" if base else "split_or_unmatched", "riverfront":layer}


def first_pass(state, atlas, mapped=None):
    mapped = mapped or {}
    refs = [{"title": "August 4, 2026 City zoning map",
             "summary": ((f"The dated City map shows {mapped['district']} at this parcel. " if mapped.get("district")
                          else "No single district is supported by the dated map. " if mapped.get("state") == "split_or_unmatched"
                          else "City base map unavailable for this parcel. ")
                         + "This does not verify current base zoning or all active City overlays."),
             "source_url": MAP}]
    rows = (atlas or {}).get("districts") or []
    if rows and state and state.get("status") == "mapped_intersections" and all(r["code"] in DISTRICTS for r in rows):
        labels = ", ".join(DISTRICTS[r["code"]] for r in rows)
        scope = ("More than one State subdistrict intersects the parcel. None establishes the local boundary or applies one set of rules to the whole site."
                 if len(rows) > 1 else
                 "Only part of the parcel overlaps this State subdistrict. Do not apply the district to the entire lot."
                 if rows[0]["parcel_overlap_pct"] < 98 else
                 "The State map substantially covers the parcel. Confirm the City boundary description before using this pathway.")
        refs.extend([
            {"title": "MBTA Communities Multi-Family Overlay (MCMOD)",
             "summary": f"State map: {labels}. {scope} City §8.811 gives the written boundary description priority if maps conflict. Underlying zoning still governs other uses.",
             "source_url": CODE},
            {"title": "MCMOD dimensions, if the local route applies",
             "summary": "Minimum 6,000 sq ft lot and 50 ft frontage; 10 ft front and side setbacks, 20 ft rear, 40% lot coverage subject to exclusions, and up to four stories and 48 ft. Four homes is a per-building cap, not a lot-wide maximum or an area divisor. Multiple buildings must meet all dimensions including 10 ft separation. The code lists no FAR or dwelling-units-per-acre cap, and requires one parking and one bicycle storage space per home.",
             "source_url": DIMENSIONS},
            {"title": "Affordability decision required at 10 or more homes",
             "summary": "City §8.87 specifies 20% at up to 80% of area median income, with a fallback tied to a written State finding. The May 2025 State letter required an economic feasibility analysis within one year; no later written determination is verified here. Do not assume either percentage in underwriting.",
             "source_url": AFFORDABLE, "links": [{"name": "May 2025 State determination", "url": LETTER}]},
        ])
    return {"status": "local_zoning_unverified", "base_district": None, "base_concept": None,
            "map_url": MAP, "conditional_paths": [], "waltham_references": refs,
            "geographic_layer_checks": [layer for layer in (mapped.get("riverfront"), state) if layer]}
