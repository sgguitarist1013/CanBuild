"""The City's May 2026 parcel-colored GeoPDF is a dated base map, not current entitlement."""
import gzip
import json
from datetime import datetime, timezone
from functools import lru_cache
from math import cos, isfinite, radians
from pathlib import Path
import re

from shapely.affinity import scale as scale_xy
from shapely.errors import GEOSException
from shapely.geometry import shape

MAP_URL = ("https://resources.finalsite.net/images/v1780408976/medfordmaorg/"
           "x5a9y8pzsntkfjbffe8f/Zoning_Layout_5_2026.pdf")
CODE_URL = "https://www.medfordma.org/departments/planning-development-sustainability/zoning/adopted-zoning-proposals"
SQUARE_RULES = "https://resources.finalsite.net/images/v1781115731/medfordmaorg/o3ufumr6robs5pcavpjy/MedfoedSquareZoning-4.pdf#page=16"
MSO_RULES = "https://resources.finalsite.net/images/v1781115731/medfordmaorg/w2c8vhku9fgomjktvqmq/MedfoedSquareZoning-1.pdf#page=10"
MSO_MAP = "https://www.medfordma.org/fs/resource-manager/view/972a88d8-9ffd-4e35-abd2-3c196a4102a2"
LATER_VOTE = "https://medfordma.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1003,plainText=false)#page=7"
DIGEST = "a3972049e52406bc5548c829c9ccf49ad6648e1421eec8823dbb379e46a87e02"
DATA = Path(__file__).with_name("static_data") / "medford_may2026_zoning.json.gz"
DISTRICTS = {
    "APT1": "Apartment 1", "APT2": "Apartment 2", "C1": "Commercial 1", "C2": "Commercial 2",
    "GR": "General Residence", "I": "Industrial", "MACD-Commercial": "Mystic Avenue Commercial",
    "MACD-MX-1": "Mystic Avenue Mixed-Use 1", "MACD-MX-2": "Mystic Avenue Mixed-Use 2",
    "MACD-MX-3": "Mystic Avenue Mixed-Use 3", "MUZ": "MUZ", "O": "Office", "O2": "Office 2",
    "ROS": "Recreation and Open Space", "SF1": "Single-Family 1", "SF2": "Single-Family 2",
    "SSNCD-Commercial": "Salem Street Commercial", "SSNCD-MR": "Salem Street MR",
    "SSNCD-MX-1": "Salem Street Mixed-Use 1", "SSNCD-MX-2": "Salem Street Mixed-Use 2",
    "MS-1": "Medford Square 1 (MS-1)", "MS-2": "Medford Square 2 (MS-2)",
    "MS-3": "Medford Square 3 (MS-3)", "MS-4": "Medford Square 4 (MS-4)",
}
# Table 9.7-1: minima and baseline, not a lot calculation or overlay-specific inputs.
_SQUARE = {"MS-1": (3000, 30, 4, 50), "MS-2": (3000, 40, 5, 62),
           "MS-3": (4000, 40, 7, 86), "MS-4": (4000, 40, 8, 98)}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"[A-Z]-[0-9]{2}-[0-9]{1,5}[A-Z]?", str(lot or ""))
                and re.fullmatch(r"F_[0-9]{6}_[0-9]{7}", str(loc or "")))


@lru_cache(maxsize=1)
def _districts():
    with gzip.open(DATA, "rt", encoding="utf-8") as source:
        data = json.load(source)
    if data.get("sha256") != DIGEST or data.get("crs") != "EPSG:3857":
        raise ValueError("Unrecognized Medford source")
    objects = {code: shape(geometry) for code, geometry in data["districts"].items()}
    if set(objects) != set(DISTRICTS) or any(
        g.geom_type not in {"Polygon", "MultiPolygon"} or g.is_empty or not g.is_valid for g in objects.values()
    ):
        raise ValueError("Invalid Medford snapshot geometry")
    return objects


def _match(parcel, districts):
    if (parcel.geom_type not in {"Polygon", "MultiPolygon"} or not parcel.is_valid
            or not isfinite(parcel.area) or parcel.is_empty or parcel.area <= 0):
        return None
    # This map is colored per lot. Do not pretend blank road area is the
    # neighboring district, but do withhold a split or a material map gap.
    fractions = {code: region.intersection(parcel).area / parcel.area for code, region in districts.items()
                 if region.intersects(parcel)}
    winners = [code for code, percent in fractions.items()
               if percent >= .98 and districts[code].covers(parcel.representative_point())]
    if len(winners) == 1 and sum(portion for code, portion in fractions.items() if code != winners[0]) <= .01:
        return winners[0]
    return None


def lookup_snapshot(parcel_geometry, latitude):
    state = "Historical Medford map did not establish one district for the parcel"
    try:
        factor = 3.280839895 * cos(radians(latitude))
        if not 2.3 < factor < 2.6:
            raise ValueError("Unrecognized parcel scale")
        parcel = scale_xy(parcel_geometry, xfact=1 / factor, yfact=1 / factor, origin=(0, 0))
        code = _match(parcel, _districts())
    except (OSError, EOFError, KeyError, TypeError, ValueError, GEOSException):
        return None, "Historical Medford map unavailable", []
    if not code:
        return None, state, []
    return {
        "district": code, "district_description": DISTRICTS[code], "historical_reference": True,
        "current_amendments_verified": False, "map_feed": "historical_municipal_geopdf",
        "match_method": "One historical base color covers at least 98% of the selected parcel; no material competing labels",
        "source_url": MAP_URL, "source_updated_at": "2026-05", "source_checked_at": datetime.now(timezone.utc).isoformat(),
        "snapshot_note": "Medford Engineering map printed May 2026. Later amendments and local overlays are not verified.",
    }, "Historical Medford base map match; current zoning not verified", []


def first_pass(historical, state_layer=None):
    """Keep adopted ordinance terms separate from a finding that they apply here."""
    overlay = {"name": "Medford City Hall overlay (MSO)", "source_url": MSO_MAP, "status": "unavailable",
               "mapped_overlays": [], "scope_note": ("The City publishes a separate overlay map. "
                                                    "Parcel applicability is not verified by the base map.")}
    result = {"status": "local_zoning_unverified", "base_district": None, "map_url": None,
              "base_concept": None, "conditional_paths": [],
              "geographic_overlay_check": overlay, "geographic_layer_checks": [overlay]}
    if state_layer:
        result["geographic_layer_checks"].append(state_layer)
    result["medford_later_vote"] = {
        "summary": ("The City Council overrode the veto of the Boston Avenue zoning change in October 2026. "
                    "The May map predates that change and cannot establish whether it applies here."),
        "source_url": LATER_VOTE,
    }
    if not historical or historical.get("source_url") != MAP_URL:
        return result
    code = next((k for k, name in DISTRICTS.items() if name == historical.get("district_name")), None)
    if code in _SQUARE:
        lot, frontage, stories, feet = _SQUARE[code]
        result["medford_square_reference"] = {
            "summary": (f"The adopted April table for {code} lists a {lot:,} sq ft minimum lot, {frontage} ft frontage, "
                        f"and {stories} stories / {feet} ft base height before frontage footnotes and other limits. "
                        "The historic-conversion formula uses existing principal building gross floor area divided by 600 sq ft, "
                        "not lot area. This is a district reference, not verified parcel eligibility or a unit estimate."),
            "source_url": SQUARE_RULES,
        }
    if code in {"MS-3", "MS-4"}:
        result["medford_overlay_reference"] = {
            "summary": ("The separate adopted City Hall overlay has its own dimensions and review. Its historic-conversion "
                        "rule divides existing principal building gross floor area by 900 sq ft. Do not combine it with the "
                        "Medford Square rule or assume the overlay applies to this parcel."),
            "source_url": MSO_RULES,
        }
    return result
