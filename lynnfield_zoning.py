"""Separate Lynnfield's dated base, adopted MFOD map, and State compliance map."""
from functools import lru_cache
import gzip
import hashlib
import json
import math
from pathlib import Path
import re

from shapely.affinity import scale
from shapely.geometry import shape

CODE = "https://ecode360.com/33482752"
MAP = "https://ecode360.com/attachment/336971/LY3190-260c%20Zoning%20Map.pdf"
WEBMAP = "https://www.arcgis.com/home/item.html?id=21a30f22296b4613b532577dac8cfd78"
MFOD = "https://ecode360.com/48288142"
LOCAL = "https://www.lynnfieldma.gov/DocumentCenter/View/298/Map-PDF"
STATE = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=221"
WILLIS = "https://www.lynnfieldma.gov/AgendaCenter/ViewFile/Minutes/_01292026-1429"
FILE = Path(__file__).parent / "static_data/lynnfield_reference.json.gz"
INPUT_DIGESTS = {
    "base": "1f016d6720ad577206f35efc49471c6808e2d01bf447d496d25ae8c481ab7a62",
    "local": "5ac4a08caa958bc61861198cf4f1959d2fb794b60bf3da94919b259f3eab842a",
}
CONTENT_DIGEST = "c186e9e81530fd15d0307c2292498336c1eb556f2592f18d05aadfbd33bc85ef"
COUNTS = {"base": 28, "BN": 55, "BS": 26, "PVDD": 33}
BASE = frozenset("RA RB RC RD EH LB GB C OP LI MD PVD-MFRSD PVD-TNVSD".split())
PATHS = {
    "BN": ("Broadway North", 30000, 20, 2.5, 35, 120, 40, 16),
    "BS": ("Broadway South", 50000, 20, 3.5, 40, 120, 40, 18),
    "PVDD": ("PVDD", 80000, 35, 4, 50, 0, 30, 16),
}


def atlas_key(code, name):
    key = code.removeprefix("164MFOD-")
    if code == "164MFOD-" + key and key in PATHS and name == "Multifamily Overlay District - " + PATHS[key][0]:
        return key
    return None


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"[0-9]{4} [0-9]{4} [0-9]{4}", str(lot or ""))
                and re.fullmatch(r"M_[0-9]{6}_[0-9]{6}", str(loc or "")))


def exact_fee(parcel):
    return (parcel.get("type") == "FEE" and parcel.get("parcel_number") == parcel.get("full_number")
            and parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))


@lru_cache(maxsize=1)
def shapes():
    raw = gzip.decompress(FILE.read_bytes())
    if hashlib.sha256(raw).hexdigest() != CONTENT_DIGEST:
        raise ValueError("Unexpected Lynnfield geometry bytes")
    data = json.loads(raw)
    if (data["crs"] != 3857 or data["input_digests"] != INPUT_DIGESTS or data["counts"] != COUNTS
            or data["base"].keys() != BASE or data["local"].keys() != PATHS.keys()):
        raise ValueError("Unexpected Lynnfield map metadata")
    def decode(rows):
        decoded = {k: shape(v) for k,v in rows.items()}
        if any(g.geom_type not in {"Polygon","MultiPolygon"} or not g.is_valid or g.area <= 0 for g in decoded.values()):
            raise ValueError("Invalid Lynnfield polygon")
        return decoded
    return decode(data["base"]), decode(data["local"])


def classify(share):
    if share >= .98:
        return "most_or_all"
    return "part" if share >= .02 else "boundary_or_sliver"


def screen(parcel, latitude, maps=None):
    if parcel.is_empty or not parcel.is_valid or parcel.area <= 0 or not 42 < latitude < 43:
        raise ValueError("Invalid Lynnfield parcel")
    f = 3.280839895 * math.cos(math.radians(latitude))
    lot = scale(parcel, xfact=1/f, yfact=1/f, origin=(0,0))
    base, locals_ = shapes() if maps is None else maps
    base_pcts = {k:g.intersection(lot).area / lot.area for k,g in base.items()}
    candidates = sorted(k for k,v in base_pcts.items() if v > .005)
    district = candidates[0] if len(candidates) == 1 and base_pcts[candidates[0]] >= .98 else None
    local_rows = []
    for key, geo in locals_.items():
        pct = geo.intersection(lot).area / lot.area
        if pct > 0:
            local_rows.append({"name": PATHS[key][0], "district_key":key,
                "intersection": classify(pct), "source_url":LOCAL, "rule_url":MFOD,
                "effect":"Town October 2024 published boundary reference. Compare separately with the State map; this is not a survey or approved site plan."})
    local_layer = {"name":"Town adopted multifamily overlay map", "source_url":LOCAL,
                   "status":"mapped_intersections" if local_rows else "none_in_this_layer",
                   "scope_note":"October 3, 2024 map only. Later changes and separate wetland, floodplain, groundwater and Planned Village steps are not screened.",
                   "mapped_overlays":local_rows}
    return {"source_url":WEBMAP, "historical_district":district, "historical_candidates":candidates,
            "local_layer":local_layer}


def first_pass(mapped, state, parcel):
    d = mapped or {}
    district = d.get("historical_district")
    candidates = [k for k in d.get("historical_candidates", []) if k in BASE]
    base = (f"The September 2019 map shows {district}." if district in BASE else
            f"No single historical district verified; the map shows {', '.join(candidates)}." if candidates else
            "No historical district verified for the exact parcel.")
    refs = [{"title":"Lynnfield September 2019 base-map reference",
             "source_url":MAP,
             "summary":base+" This is not a current base-zoning or entitlement determination.",
             "links":[{"name":"2019 digital map","url":WEBMAP},{"name":"Town district bylaw","url":CODE}]}]
    if (parcel.get("parcel_number"), parcel.get("loc_id")) == ("0013 0000 1000","M_238042_923442"):
        refs.append({"title":"Separate Willis Brook project record","source_url":WILLIS,
                     "summary":"January 2026 Planning Board minutes discuss the existing project-specific special permit and requests for occupancy certificates at 1301 Main. This does not confirm occupancy or a right to reuse those approvals for a new design."})
    local = d.get("local_layer") or {"name":"Town adopted multifamily overlay map","source_url":LOCAL,
                                    "status":"unavailable","mapped_overlays":[]}
    state_hits = (state or {}).get("mapped_overlays", [])
    local_hits = local.get("mapped_overlays", [])
    material = lambda rows: [r for r in rows if r.get("intersection") != "boundary_or_sliver"]
    left, right = material(local_hits), material(state_hits)
    key = left[0].get("district_key") if len(left) == 1 else None
    agree = (key in PATHS and len(right) == 1 and key == right[0].get("district_key")
             and left[0].get("intersection") == right[0].get("intersection") == "most_or_all")
    if local_hits or state_hits:
        refs.append({"title":"Independent Town and State multifamily boundaries", "source_url":LOCAL,
                     "summary":("The named Town subdistrict and State map both cover nearly all of this parcel. This is a screening match, not legal confirmation."
                                if agree else "The mapped overlap is partial, at a boundary, or not the same near-full result in both sources. Whole-parcel subdistrict standards are withheld."),
                     "links":[{"name":"June 2025 State compliance determination","url":STATE}]})
    if agree:
        name, lot, coverage, stories, feet, frontage, front, density = PATHS[key]
        refs.append({"title":"Conditional standards: "+name, "source_url":MFOD,
                     "summary":f"Section 9.6 lists a minimum {lot:,} sq ft lot and {frontage} ft frontage, up to {coverage}% lot coverage, {stories:g} stories and {feet} ft, {front}/30/20 ft front/side/rear setbacks, and up to {density} dwellings per acre. This is an elective by-right multifamily route with required Board of Appeals site plan approval. The bylaw also lists 1.5 parking spaces per dwelling and at least 10% affordable when net dwelling count increases by 10 or more, rounded down. Separate site, floodplain and wetland requirements still apply. No project unit count is calculated."})
    return {"status":"local_zoning_unverified","base_district":None,"base_concept":None,
            "map_url":MAP,"conditional_paths":[],"lynnfield_references":refs,
            "geographic_layer_checks":[local]+([state] if state else [])}
