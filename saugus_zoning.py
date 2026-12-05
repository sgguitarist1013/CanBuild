"""Independently sourced Saugus base, local layers, and written Section 3A schedule."""
from functools import lru_cache
import gzip
import json
import math
from pathlib import Path
import re

from shapely.affinity import scale
from shapely.geometry import shape

SERVICE = "https://services8.arcgis.com/w4w12uRF9ARwSdqM/arcgis/rest/services/AxisGISDataSync/FeatureServer"
SOURCE = SERVICE + "/88"
MAP = "https://axisgis.com/saugusma/"
CODE = "https://www.saugus-ma.gov/DocumentCenter/View/1494/Saugus-Zoning-Bylaws-Updated-2026-PDF"
STATE = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=369"
FILE = Path(__file__).parent / "static_data/saugus_town_zoning.json.gz"
VINTAGE = "2026-11-22"
DIGESTS = {
    "84": "5d8d2b551ce93c3556cb8c185477284ba4829ac4abd14f51c4802f1be2526f43",
    "85": "54c6a826fffad056b21ad5a81b83b898234a23980014b930b0d753c32f9acae8",
    "86": "5b742d2fa362f495d4842890ed3b968f01301f6bd57267b038e93d399f800430",
    "88": "a907a4d476013f7fdac9db4734f3af9dfe30da5c684a61b23377adb174418524",
}
COUNTS = {"84": 1, "85": 1, "86": 2, "88": 162}
NAMES = {
    "B-1": "Neighborhood Business", "B-2": "High-Rise Business and Industrial",
    "B-3": "Business A Special", "I": "Industrial", "I-2": "Heavy Industrial",
    "R-1": "Residential A, Single Family", "R-2": "Residential B, Single Family",
    "R-3": "General Residential, Two Family", "R-4": "Multi-Density Residential, Apartment",
}
BASE = NAMES.keys() | {"I-1", "OTHER"}
OVERLAYS = {
    "84": ("Business Highway Residential Subdistrict", "84", "112",
           "Separate Route 1 Article XXI screening area. Check the residential subdistrict standards and approval route; do not combine its dimensions with Article XXIII."),
    "85": ("Business Highway Subdistrict", "85", "112",
           "Separate Route 1 Article XXI screening area and use rules. This does not establish eligibility under Article XXIII."),
    "Route 107 Overlay": ("Route 107 Solar Overlay", "86", "106",
           "Mapped solar siting layer only; no additional housing entitlement."),
    "DPW Overlay": ("DPW Solar Overlay", "86", "106",
           "Mapped solar siting layer only; no additional housing entitlement."),
}
SCHEDULE = {
    "A": frozenset("010.D-0002-0001.0 010.D-0002-0006.0 010.D-0002-0012.0 011.C-0010-0006.0 011.D-0001-0002.0 011.D-0002-0009.0 011.D-0002-0011.0".split()),
    "B": frozenset("010.D-0001-0002.0 010.D-0001-0003.0 010.D-0001-0004.0 010.D-0001-0006.0".split()),
    "C": frozenset("010.D-0002-0005.0 010.D-0002-0008.0".split()),
}
DENSITY = {"A": 21, "B": 15, "C": 12}


def atlas_subdistrict(code, name):
    match = re.fullmatch(r"262_MCMOD-([ABC])", code)
    if match and name == "MBTA Communities Multi-family Overlay District - " + match[1]:
        return match[1]
    return None


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"\d{3}\.[A-Z]-\d{4}-\d{4}\.\d", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


def exact_fee(p):
    return (p.get("type") == "FEE" and p.get("parcel_number") == p.get("full_number")
            and parcel_ids(p.get("parcel_number"), p.get("loc_id")))


@lru_cache(maxsize=1)
def shapes():
    with gzip.open(FILE, "rt") as f:
        data = json.load(f)
    if (data.get("crs") != 3857 or data.get("digests") != DIGESTS or data.get("counts") != COUNTS
            or data["districts"].keys() != BASE | OVERLAYS.keys()):
        raise ValueError("Unexpected Saugus geometry metadata")
    geoms = {k: shape(v) for k, v in data["districts"].items()}
    if any(g.is_empty or not g.is_valid or g.geom_type not in {"Polygon", "MultiPolygon"}
           or g.area <= 0 for g in geoms.values()):
        raise ValueError("Invalid Saugus geometry")
    return geoms


def screen(parcel, lat, data=None):
    if parcel.is_empty or not parcel.is_valid or not parcel.area > 0 or not 42 < lat < 43:
        raise ValueError("Invalid Saugus parcel")
    factor = 3.280839895 * math.cos(math.radians(lat))
    lot = scale(parcel, xfact=1 / factor, yfact=1 / factor, origin=(0, 0))
    data = shapes() if data is None else data
    shares = {k: g.intersection(lot).area / lot.area for k, g in data.items()}
    material = sorted(k for k in BASE if shares[k] > .005)
    zone = material[0] if len(material) == 1 and material[0] in NAMES and shares[material[0]] >= .98 else None
    layers = []
    for title, keys in (("Town Route 1 business subdistricts", ("84", "85")),
                        ("Town solar overlay districts", ("Route 107 Overlay", "DPW Overlay"))):
        rows = []
        for k in keys:
            if (share := shares[k]) <= 0:
                continue
            name, layer, page, effect = OVERLAYS[k]
            rows.append({"name":name,
                         "intersection":"most_or_all" if share >= .98 else "part" if share >= .02 else "boundary_or_sliver",
                         "effect":effect, "rule_url":CODE + "#page=" + page,
                         "source_url":SERVICE + "/" + layer})
        links = {SERVICE + "/" + OVERLAYS[k][1] for k in keys}
        layers.append({"name":title, "source_url":next(iter(links)) if len(links) == 1 else SERVICE,
                       "status":"mapped_intersections" if rows else "none_in_this_layer",
                       "scope_note":"Named Town GIS layers only. Other local maps and amendments are not verified.",
                       "mapped_overlays":rows})
    return {"district":zone, "state":"matched" if zone else "conflicted_or_unmatched",
            "candidates":material, "source_url":SOURCE, "layers":layers}


def first_pass(zone, mapped, state, p):
    district = zone.get("district") if zone.get("source_url") == SOURCE else None
    detail = mapped or {}
    candidates = [x for x in detail.get("candidates", []) if x in BASE]
    candidate_note = (
        " The GIS I-1 code has an inconsistent industrial description." if "I-1" in candidates else ""
    )
    refs = [{"title":"Town base zoning source", "source_url":SOURCE,
             "summary":(f"The Town GIS snapshot shows {district} ({NAMES[district]}). " if district in NAMES else
                        f"The Town GIS returned {', '.join(candidates)} but does not support a single base district.{candidate_note} " if candidates else
                        "No base district from the Town GIS snapshot was verified for this parcel. ")
                       + "The November 2026 synchronization date is not an enactment date. Confirm the adopted map and later amendments.",
             "links":[{"name":"Town viewer", "url":MAP},{"name":"Town Article IV", "url":CODE+"#page=13"}]}]
    listed = next((key for key, ids in SCHEDULE.items() if p["parcel_number"] in ids), None)
    overlay_rows = (state or {}).get("mapped_overlays", [])
    material = [row for row in overlay_rows if row.get("intersection") != "boundary_or_sliver"]
    same = len(material) == 1 and material[0].get("district_key") == listed
    if listed or overlay_rows:
        schedule = f"The exact assessor lot is listed in Subdistrict {listed}." if listed else "The exact assessor lot is not in the published parcel schedule."
        conclusion = (
            " The State atlas and written schedule show the same single material subdistrict."
            if same and material[0].get("intersection")=="most_or_all" else
            " The State atlas and written schedule do not confirm the same subdistrict across nearly all the parcel. Whole-site dimensions are withheld."
        )
        refs.append({"title":"Article XXIII written parcel schedule", "source_url":CODE+"#page=146",
                     "summary":schedule+conclusion,
                     "links":[{"name":"December 2025 State compliance determination","url":STATE}]})
        if same and material[0].get("intersection") == "most_or_all":
            refs.append({"title":f"Conditional Subdistrict {listed} standards", "source_url":CODE+"#page=149",
                "summary":f"Published rules: up to {DENSITY[listed]} homes per acre, 20,000 sq ft minimum lot area, 20 ft minimum frontage, at most 35 ft and three stories, 30% minimum open space and 20/20/25 ft front/side/rear yards. Qualifying multifamily is by right with Planning Board site plan review; Article XV affordability applies as applicable. These are standards, not a buildable unit count.",
                "links":[{"name":"Site plan and affordability provisions","url":CODE+"#page=152"}]})
    return {"status":"mapped_local_zoning" if district in NAMES else "local_zoning_unverified",
            "base_district":district if district in NAMES else None,"base_concept":None,"map_url":MAP,
            "conditional_paths":[],"saugus_references":refs,
            "geographic_layer_checks":detail.get("layers",[]) + ([state] if state else [])}
