"""Melrose City map references and distinct Section 3A paths, not entitlements."""
from functools import lru_cache
import gzip
import json
from pathlib import Path
import re

from shapely.affinity import scale
from shapely.geometry import shape

MAP = "https://www.arcgis.com/home/item.html?id=8bc4d6d5269d47ea91a6999a076ba181"
LAYER = "https://services8.arcgis.com/Uq3S4MXcujsXGedp/arcgis/rest/services/Layers/FeatureServer"
CODE = "https://ecode360.com/15360049"
RCOD = "https://ecode360.com/46633767"
SGD = "https://ecode360.com/46633580"
AFFORDABLE = "https://ecode360.com/46633480"
STATE = "https://www.cityofmelrose.org/DocumentCenter/View/2647/MBTA-Communities-Compliance-Letter"
CITY = "https://www.cityofmelrose.org/783/MBTA-Communities-Law"
REVISION = "https://www.cityofmelrose.org/909/Zoning-and-Subdivision-Revisions-Project"
FILE = Path(__file__).parent / "static_data/melrose_city_reference.json.gz"
DIGESTS = {
    "0": "7c3c34a72486c520fa51ab6f8a19f733fc1a98cf05645d9ac1bb71d274abc6af",
    "1": "c675bff1a49426ecb0c9ccff90fa1a37bb1eaf4d7c801b1ec1395c2b226ee918",
    "3": "2e2e428b092b0aa1e968d28413d363ce4157d9f3d40b0aa96edf21e845646336",
}
BASE = frozenset("BA-1 BA-2 BB BB-1 BC BD I I-A SR SR-A SR-B UR-A UR-B UR-C UR-D".split())
OVERLAYS = {
    "RCOD": ("Rail Corridor Overlay District", "0", RCOD,
             "Section 235-7.2 uses a written assessor-parcel schedule. Check exact schedule membership and Planning Board site plan review before using this alternative to base zoning. The overlay use list allows multifamily, including townhouses and apartments."),
    "SGD": ("Smart Growth Overlay District", "1", SGD,
            "The City identifies a separate lower Washington Street Smart Growth route in §235-7.1. The overlay use list allows multifamily alone or with other permitted uses. Check the written lot schedule, design standards and plan approval."),
}
ATLAS = {
    "178BA-1": ("BA-1", "Business A-1", "The State approval identifies this as a mandatory mixed-use area, not an apartment-only pathway."),
    "178BA-2": ("BA-2", "Business A-2", "The State approval identifies this as a mandatory mixed-use area, not an apartment-only pathway."),
    "178BD": ("BD", "Medical Business District (BD)", "Check the separate local Medical Business standards for qualifying multifamily."),
    "178BD-Townhouse": ("BD-Townhouse", "Medical Business District (BD-Townhouse)", "The atlas marks a separate townhouse geography. Do not carry the other BD standards across it."),
    "178RCOD": ("RCOD", OVERLAYS["RCOD"][0], OVERLAYS["RCOD"][3]),
    "178SGD": ("SGD", OVERLAYS["SGD"][0], OVERLAYS["SGD"][3]),
    "178UR-D": ("URD", "Urban Residential-D", "UR-D is a local base district used for State compliance, not a blanket overlay that adds unit allowances."),
}


def atlas_path(code, name):
    entry = ATLAS.get(code)
    return entry[1:] if entry and entry[0] == name else None


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"[A-Z][0-9]{1,2}-0-[0-9]{1,5}[A-Z]?", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


def exact_fee(p):
    return (p.get("type") == "FEE" and p.get("parcel_number") == p.get("full_number")
            and parcel_ids(p.get("parcel_number"), p.get("loc_id")))


@lru_cache(maxsize=1)
def shapes():
    with gzip.open(FILE, "rt") as f:
        data = json.load(f)
    if (data.get("crs") != 3857 or data.get("digests") != DIGESTS
            or data.get("counts") != {"0": 2, "1": 1, "3": 32}
            or data["districts"].keys() != BASE | OVERLAYS.keys()):
        raise ValueError("Unexpected Melrose City reference")
    shapes = {code: shape(value) for code, value in data["districts"].items()}
    if any(not g.is_valid or g.is_empty or g.geom_type not in {"Polygon", "MultiPolygon"}
           or g.area <= 0 for g in shapes.values()):
        raise ValueError("Invalid Melrose City geometry")
    return shapes


def screen(parcel, factor, data=None):
    if not parcel.is_valid or parcel.is_empty or not parcel.area > 0 or not 2 < factor < 3:
        raise ValueError("Invalid Melrose parcel geometry")
    lot = scale(parcel, xfact=1 / factor, yfact=1 / factor, origin=(0, 0))
    data = shapes() if data is None else data
    shares = {k: g.intersection(lot).area / lot.area for k, g in data.items()}
    candidates = [k for k in BASE if shares[k] > .005]
    district = candidates[0] if len(candidates) == 1 and shares[candidates[0]] >= .98 else None
    layers = []
    for code, (name, lid, url, effect) in OVERLAYS.items():
        share = shares[code]
        rows = []
        if share > 0:
            intersection = "most_or_all" if share >= .98 else "part" if share >= .02 else "boundary_or_sliver"
            rows.append({"name": name, "intersection": intersection, "effect": effect, "rule_url": url})
        layers.append({"name": "City " + name + " map reference", "source_url": LAYER + "/" + lid,
                       "status": "mapped_intersections" if rows else "none_in_this_layer",
                       "scope_note": "City map reference only, not a complete check of active overlays or legal eligibility.",
                       "mapped_overlays": rows})
    return {"source_url": MAP, "district": district,
            "state": "historical_match" if district else "split_or_unmatched", "city_layers": layers}


PUBLISHED_STANDARDS = {
    "RCOD": "Section 235-7.2(E) lists a 10,000 sq ft minimum site, 50 ft public-way frontage, 90 ft minimum depth, FAR up to 1.5, at least 10% open space and a 35 dwellings per acre limit for ordinary residential projects.",
    "SGD": "Section 235-7.1(E) lists a half-acre minimum site, 100 ft public-way frontage, a 35 dwellings per acre limit and a base FAR of 1.25, rising with commercial space to at most 2.0. Open space varies by the landmark rehabilitation rules.",
}


# Exact crosswalk for the independently reviewed parcels only, not the full legal schedule.
SCHEDULE_CONTROLS = {
    ("B10-0-64", "F_772177_2993919"): "RCOD",
    ("B11-0-72", "F_772345_2994711"): "RCOD",
    ("B2-0-21", "F_771922_2985822"): "SGD",
    ("B2-0-17", "F_771910_2986123"): "SGD",
}


def first_pass(mapped, state, parcel=None):
    mapped = mapped or {}
    district = mapped.get("district")
    base = (f"The older City GIS shows {district}." if district in BASE else
            "No single district was supported by the City reference." if mapped.get("state") == "split_or_unmatched" else
            "The City map reference could not be validated for this parcel.")
    references = [{
        "title": "Melrose City base map reference",
        "summary": base + " This does not verify current base zoning or later amendments. The City's zoning revisions project is separate from enacted law.",
        "source_url": MAP,
        "links": [{"name": "Published City zoning map", "url": "https://www.cityofmelrose.org/DocumentCenter/View/215/Zoning-Map-PDF"},
                  {"name": "City zoning revisions project", "url": REVISION}],
    }]
    local = mapped.get("city_layers", [])
    hits = [row for layer in local for row in layer.get("mapped_overlays", [])]
    state_hits = (state or {}).get("mapped_overlays", [])
    p = parcel or {}
    code = SCHEDULE_CONTROLS.get((p.get("parcel_number"), p.get("loc_id"))) if exact_fee(p) else None
    if code:
        name, _, url, _ = OVERLAYS[code]
        if any(row["name"] == name and row["intersection"] == "most_or_all" for row in hits):
            references.append({
                "title": name + " written parcel schedule",
                "summary": "The exact assessor lot appears in the published ordinance schedule and the City map covers nearly all of the parcel. This provides a route to investigate, not a permit or buildable yield.",
                "links": [{"name": "Published district standards", "url": url}],
                "source_url": url,
            })
            references.append({
                "title": "Conditional standards: " + name,
                "summary": PUBLISHED_STANDARDS[code] + " A qualifying project is subject to Planning Board site plan review. Do not apply these limits as a unit estimate; setbacks, access and other rules still apply.",
                "source_url": url,
            })
    if hits or state_hits:
        references.append({
            "title": "Separate local development paths",
            "summary": "Choose the applicable local path; do not stack standards across layers or carry a small overlap across the parcel. The September 2025 State approval describes qualifying multifamily routes and reports 15% affordable at up to 80% AMI for projects with at least five dwellings. Verify the operative local rules before underwriting.",
            "source_url": STATE,
            "links": [{"name": "City Section 3A and ordinance sources", "url": CITY},
                      {"name": "City §235-5.4 affordability", "url": AFFORDABLE}],
        })
    return {"status": "local_zoning_unverified", "base_district": None, "base_concept": None,
            "map_url": MAP, "conditional_paths": [], "melrose_references": references,
            "geographic_layer_checks": local + ([state] if state else [])}
