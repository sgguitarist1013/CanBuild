"""Weymouth's dated Town polygons, distinct from case and State compliance evidence."""
import gzip
import json
from functools import lru_cache
from math import cos, isfinite, radians
from pathlib import Path
import re

from shapely.affinity import scale
from shapely.errors import GEOSException
from shapely.geometry import shape

MAP_URL = "https://www.weymouth.ma.us/DocumentCenter/View/11566/Zoning-Map"
CODE_URL = "https://ecode360.com/30091162"
LETTER = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=475"
JACKSON_RULE = "https://ecode360.com/42455200"
MIXED_USE = "https://ecode360.com/42455224"
UNION_POINT = "https://www.weymouth.ma.us/1858/Union-Point"
CASE_URL = "https://www.weymouth.ma.us/DocumentCenter/View/1693/Case--3514-Decision-Building-D#page=1"
DIGEST = "d201055a48bbfe6d7a4a6ede3db67bb04b2680f30183f6f2239fe88b57d941da"
DATA = Path(__file__).with_name("static_data") / "weymouth_mar2022_zoning.json.gz"
DISTRICTS = {
    "R-2": "Residence District (R-2)", "R-3": "Residence District (R-3)",
    "R-4": "Residence District (R-4)", "NCD": "Neighborhood Center District (NCD)",
    "POS": "Public, Semi-Public and Open Space (POS)", "B-1": "Limited Business (B-1)",
    "B-2": "General Business (B-2)", "POP": "Planned Office Park (POP)",
    "HT": "Highway Transition (HT)", "MSD": "Medical Services District (MSD)",
    "I-1": "Limited Industrial (I-1)", "I-2": "General Industrial (I-2)",
    "PIP": "Planned Industrial Park (PIP)",
}
LAYERS = {"groundwater": "Groundwater Protection District", "watershed": "Watershed Protection District"}
STATE_RULES = {
    "336JSOD": {
        "title": "Jackson Square: State and Town use rules differ",
        "summary": ("The May 19, 2025 State letter excludes Upper Jackson and floodplain permit-dependent capacity. "
                    "Its Lower Jackson model assumes multifamily without a commercial component, but Town "
                    "§120-25.44(A)(4) specifies 51% street-level commercial in both subdistricts. "
                    "§120-25.39 describes a qualifying 3-story/40-foot site-plan path and a separate "
                    "4-story/50-foot mixed-use special-permit path. Do not assume an all-residential by-right project."),
        "source_url": LETTER,
        "links": [{"name": "Town use rule", "url": MIXED_USE}, {"name": "Town height and review paths", "url": JACKSON_RULE}],
    },
    "336MUDD": {
        "title": "Mixed Use Development District: Southfield and environmental scope",
        "summary": ("The May 19, 2025 State letter models up to 6,000 units district-wide under the environmental "
                    "certificate, not a parcel yield, remaining allocation or environmental clearance. "
                    "Check the separate Southfield plans and governance before relying on this district."),
        "source_url": LETTER, "links": [{"name": "Town Union Point overview", "url": UNION_POINT}],
    },
}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"\d{1,4}-\d{1,5}[A-Z]?", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


@lru_cache(maxsize=1)
def _snapshot():
    with gzip.open(DATA, "rt", encoding="utf-8") as f:
        raw = json.load(f)
    if raw.get("pdf_sha256") != DIGEST or raw.get("crs") != "EPSG:3857":
        raise ValueError("Unverified Weymouth reference")
    groups = []
    for name, expected in (("districts", DISTRICTS), ("overlays", LAYERS)):
        polys = {c: shape(g) for c,g in raw[name].items()}
        if set(polys) != set(expected) or any(
            g.is_empty or not g.is_valid or g.geom_type not in {"Polygon", "MultiPolygon"} for g in polys.values()
        ):
            raise ValueError("Invalid Weymouth polygons")
        groups.append(polys)
    return groups


def _shares(plot, polys):
    return {k: 100*g.intersection(plot).area/plot.area for k,g in polys.items() if g.intersects(plot)}


def lookup_reference(geometry, latitude, parcel):
    offline = (None, "Weymouth dated Town map unavailable", None)
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    if parcel.get("type") != "FEE" or parcel.get("full_number") != lot or not parcel_ids(lot, loc):
        return offline
    try:
        if not 42.13 < latitude < 42.265:
            return offline
        factor = 3.280839895*cos(radians(latitude))
        plot = scale(geometry, xfact=1/factor, yfact=1/factor, origin=(0,0))
        if plot.is_empty or not plot.is_valid or plot.geom_type not in {"Polygon", "MultiPolygon"} or plot.area <= 0:
            return offline
        base, overlays = _snapshot()
        shares = _shares(plot, base)
        hits = [code for code,pct in shares.items() if pct >= 98 and base[code].covers(plot.representative_point())]
        observed = {"source_url": MAP_URL, "map_date": "2022-03-03", "parcel_number": lot, "loc_id": loc,
                    "overlaps_pct": _shares(plot, overlays)}
        if len(hits) != 1 or sum(v for c,v in shares.items() if c != hits[0]) >= .5:
            return None, "No unambiguous district on the dated Weymouth Town map", observed
    except (AttributeError, TypeError, ValueError, OSError, KeyError, EOFError, GEOSException):
        return offline
    code = hits[0]
    return {
        "district": code, "district_description": DISTRICTS[code], "historical_reference": True,
        "current_amendments_verified": False, "map_feed": "historical_municipal_geopdf",
        "match_method": "Legend-verified fill covers at least 98% of the exact parcel without competing mapped zoning",
        "source_url": MAP_URL, "source_updated_at": "2022-03-03",
        "snapshot_note": "Official March 3, 2022 Town reference, not current zoning. Unclassified fills are not interpreted.",
    }, "Weymouth dated zoning map reference matched", observed


def first_pass(state_layer, atlas, reference, parcel):
    local = {"name": "Current Weymouth local overlays", "source_url": CODE_URL, "status": "unavailable",
             "mapped_overlays": [], "scope_note": "The dated Town map is not a check of current local or environmental overlays."}
    checks = [local]
    screen = {"status": "local_zoning_unverified", "base_district": None, "map_url": None,
              "base_concept": None, "conditional_paths": [], "geographic_overlay_check": local,
              "geographic_layer_checks": checks, "weymouth_references": []}
    if (isinstance(reference, dict) and reference.get("source_url") == MAP_URL
            and reference.get("map_date") == "2022-03-03"
            and reference.get("parcel_number") == parcel.get("parcel_number")
            and reference.get("loc_id") == parcel.get("loc_id")):
        shares = reference.get("overlaps_pct")
        if isinstance(shares, dict) and all(
            k in LAYERS and type(v) in (int,float) and isfinite(v) and 0 <= v <= 100.000001
            for k,v in shares.items()
        ):
            for key, name in LAYERS.items():
                pct = shares.get(key)
                hits = [] if pct is None else [{
                    "name": name, "rule_url": MAP_URL,
                    "intersection": "most_or_all" if pct >= 98 else "part" if pct >= 2 else "boundary_or_sliver",
                    "effect": "Mapped on March 3, 2022. Current boundary and environmental clearance are not established.",
                }]
                checks.append({"name": f"Dated Town map: {name}", "source_url": MAP_URL,
                               "status": "mapped_intersections" if hits else "none_in_this_layer",
                               "scope_note": "March 3, 2022 source only. A miss is not a current clearance.", "mapped_overlays": hits})
    if state_layer:
        checks.append(state_layer)
        if state_layer.get("status") == "mapped_intersections":
            # state_3a_geography has already validated every row in this atlas payload.
            for row in atlas["districts"]:
                if row["parcel_overlap_pct"] >= 2 and row["code"] in STATE_RULES:
                    screen["weymouth_references"].append(STATE_RULES[row["code"]])
    civic = " ".join(str(parcel.get("assessor_site_address") or "").upper().split())
    if (parcel.get("parcel_number"), parcel.get("loc_id"), civic) in {
        ("306-11", "F_812142_2903849", "1409 COMMERCIAL ST"),
        ("306-11", "F_812142_2903849", "1409 COMMERCIAL STREET"),
    }:
        screen["weymouth_references"].append({
            "title": "1409 Commercial Street: clerk-certified Case 3514",
            "summary": ("The decision identifies B-2 and Lower Jackson at the time of the case and concerns Building D. "
                        "Filed February 6, 2024; the clerk certified no appeal February 27. Norfolk Registry recording "
                        "required for effect has not been verified. The 200-unit figure is for the combined project, not this lot."),
            "source_url": CASE_URL,
        })
    return screen
