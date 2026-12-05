"""Medway Town's January 2026 zoning map as a dated base-district reference."""

from datetime import datetime, timezone
from functools import lru_cache
import gzip
import json
from math import cos, isfinite, radians
from pathlib import Path
import re

from shapely.affinity import scale
from shapely.errors import GEOSException
from shapely.geometry import shape

from parcel_engine import street_tokens

MAP_URL = "https://storage.googleapis.com/juniper-media-library/117/2026/01/Zoning2026.pdf"
CODE_URL = "https://www.medwayma.gov/zoning-bylaw-and-map-current/"
FALL_VOTE_URL = "https://medwayma.gov/news-and-notices/fall-town-meeting-results-2/"
DIGEST = "0ccedae3d2edd4d7769376923bb2268e240af5db0922e03414de6f8264dd640e"
DATA = Path(__file__).with_name("static_data") / "medway_jan2026_zoning.json.gz"
DISTRICTS = {
    "AR1": "Agricultural Residential I (AR-I)", "AR2": "Agricultural Residential II (AR-II)",
    "AR3": "Agricultural Residential III (AR-III)", "BI": "Business Industrial (BI)",
    "CB": "Central Business (CB)", "EI": "East Industrial (EI)",
    "ER": "Energy Resource (ER)", "NC": "Neighborhood Commercial (NC)",
    "OGBP": "Oak Grove Business Park (OGBP)", "OGN": "Oak Grove Neighborhood (OGN)",
    "OGVC": "Oak Grove Village Center (OGVC)", "VC": "Village Commercial (VC)",
    "VR": "Village Residential (VR)", "WI": "West Industrial (WI)",
}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"\d{2}-\d{3}(?:-\d{4})?", str(lot or ""))
                and re.fullmatch(r"M_\d{6}_\d{6}", str(loc or "")))


def civic_parts(line):
    if not isinstance(line, str):
        return None
    match = re.fullmatch(r"\s*([1-9]\d{0,5})\s*([A-Z])?\s+(.+?)\s*", line, re.I)
    if match:
        number, suffix, street = match.groups()
        return number, (suffix or "").upper(), street
    return None


def same_civic(actual, requested):
    a, b = civic_parts(actual), civic_parts(requested)
    return bool(a and b and a[:2] == b[:2] and street_tokens(a[2]) == street_tokens(b[2]))


@lru_cache(maxsize=1)
def _districts():
    with gzip.open(DATA, "rt", encoding="utf-8") as source:
        payload = json.load(source)
    if payload.get("sha256") != DIGEST or payload.get("crs") != "EPSG:3857":
        raise ValueError("Unrecognized Medway source")
    districts = {code: shape(geom) for code, geom in payload["districts"].items()}
    if set(districts) != set(DISTRICTS) or any(
        g.is_empty or not g.is_valid or g.geom_type not in {"Polygon", "MultiPolygon"}
        for g in districts.values()
    ):
        raise ValueError("Invalid Medway snapshot")
    return districts


def _match(parcel, districts):
    if (parcel.is_empty or not parcel.is_valid or parcel.geom_type not in {"Polygon", "MultiPolygon"}
            or not isfinite(parcel.area) or parcel.area <= 0):
        return None
    shares = {code: g.intersection(parcel).area / parcel.area for code, g in districts.items() if g.intersects(parcel)}
    winners = [code for code, share in shares.items()
               if share >= .98 and districts[code].covers(parcel.representative_point())]
    if len(winners) == 1 and sum(v for k, v in shares.items() if k != winners[0]) <= .01:
        return winners[0]
    return None


def lookup_snapshot(parcel_geometry, latitude):
    try:
        factor = 3.280839895 * cos(radians(latitude))
        if not 2.42 < factor < 2.45:
            raise ValueError("Unrecognized Medway scale")
        code = _match(scale(parcel_geometry, xfact=1/factor, yfact=1/factor, origin=(0, 0)), _districts())
    except (TypeError, KeyError, OSError, EOFError, ValueError, GEOSException):
        return None, "Medway Town map unavailable", []
    if not code:
        return None, "Medway Town map did not verify one district for the parcel", []
    return {
        "district": code, "district_description": DISTRICTS[code],
        "historical_reference": True, "current_amendments_verified": False,
        "map_feed": "historical_municipal_geopdf",
        "match_method": "One dated Town district covers at least 98% of the parcel; no material competing labels",
        "source_url": MAP_URL, "source_updated_at": "2026-01-08",
        "snapshot_note": "January 8, 2026 Town map reference. Current zoning and active local overlays are not verified.",
        "source_checked_at": datetime.now(timezone.utc).isoformat(),
    }, "Medway dated base map matched; later zoning and local overlay applicability not verified", []


def first_pass(state_layer=None):
    local = {"name": "Medway local zoning overlays", "source_url": MAP_URL, "status": "unavailable",
             "mapped_overlays": [],
             "scope_note": "Overlay hatching and strokes in the Town PDF do not verify parcel applicability."}
    return {"status": "local_zoning_unverified", "base_district": None, "map_url": None,
            "base_concept": None, "conditional_paths": [], "geographic_overlay_check": local,
            "geographic_layer_checks": [local] + ([state_layer] if state_layer else []),
            "medway_code_reference": {
                "summary": "The Town lists this map separately from the May 2026 bylaw edition. November votes included later text changes; this map does not establish current development rules.",
                "source_url": CODE_URL, "fall_vote_url": FALL_VOTE_URL,
            }}
