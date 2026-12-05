"""Dated Weston base map lookups; does not establish current local applicability."""
import gzip
import json
import math
import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
from shapely import area, box, intersection
from shapely.affinity import scale
from shapely.errors import GEOSException

MAP_URL = "https://www.westonma.gov/DocumentCenter/View/44544/Weston-Zoning-Map-October-15-2025"
CODE_URL = "https://www.westonma.gov/275/Zoning-By-law-Map"
PDF_SHA = "5a5f187fa8ba968706d96911a60cd325920d480953de2f5e3146681eed825c10"
DATA = Path(__file__).with_name("static_data") / "weston_oct2026_zoning.bin.gz"
DISTRICTS = dict(RB="Residence B", RC="Residence C", RD="Residence D", AA="Active Adult Residential District",
                 BA="Business A", BB="Business B", C="Commercial", ORDB="Office and Research & Development District B",
                 MDB="Multiple Dwelling B")
PIXEL_CODES = ("", *DISTRICTS)


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"\d{3}_\d{3}_\d{3}", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


@lru_cache(maxsize=1)
def _map():
    with gzip.open(DATA, "rb") as file:
        meta = json.loads(file.readline(600))
        image = file.read(16_000_000)
    expected = [-7942105.5, 3.5, 0.0, 5223340.5, 0.0, -3.5]
    if (meta["source_sha256"] != PDF_SHA or meta["crs"] != "EPSG:3857"
            or meta["affine"] != expected or (meta["width"], meta["height"]) != (3127, 4840)
            or len(image) != meta["width"] * meta["height"] or max(image) >= len(PIXEL_CODES)):
        raise ValueError("Unrecognized Weston map raster")
    return image, meta["width"], meta["height"], expected


def screen(parcel, image, width, height, affine):
    """Require one unambiguous fill across the exact parcel and its margin."""
    ox, size, _, oy, _, _ = affine
    buffered = parcel.buffer(2 * size)
    left, bottom, right, top = buffered.bounds
    low_x, high_x = math.floor((left - ox) / size), math.ceil((right - ox) / size)
    low_y, high_y = math.floor((oy - top) / size), math.ceil((oy - bottom) / size)
    if not (0 <= low_x < high_x <= width and 0 <= low_y < high_y <= height
            and (high_x - low_x) * (high_y - low_y) <= 75_000 and buffered.area > 0):
        return None
    point = parcel.representative_point()
    center = image[math.floor((oy - point.y) / size) * width + math.floor((point.x - ox) / size)]
    if not 0 < center < len(PIXEL_CODES):
        return None
    pixels = np.frombuffer(image, dtype=np.uint8).reshape(height, width)
    patch = pixels[low_y:high_y, low_x:high_x]
    rows, cols = np.nonzero(patch)
    labels = patch[rows, cols]
    xmin = ox + size * (low_x + cols)
    ymax = oy - size * (low_y + rows)
    cells = box(xmin, ymax - size, xmin + size, ymax)
    inside = np.bincount(labels, weights=area(intersection(cells, parcel)), minlength=len(PIXEL_CODES))
    margin = np.bincount(labels, weights=area(intersection(cells, buffered)), minlength=len(PIXEL_CODES))
    other = margin[:center].sum() + margin[center + 1:].sum()
    if inside[center] >= 0.94 * parcel.area and margin[center] >= 0.88 * buffered.area and other == 0:
        return PIXEL_CODES[center]
    return None


def lookup_snapshot(parcel_geometry, latitude):
    result = None
    status = "Historical Weston district withheld: ambiguous fill, map gap or nearby boundary"
    try:
        factor = 3.280839895 * math.cos(math.radians(latitude))
        if not 2.3 < factor < 2.6:
            raise ValueError("Unrecognized Weston coordinate scale")
        parcel = scale(parcel_geometry, xfact=1 / factor, yfact=1 / factor, origin=(0, 0))
        district = screen(parcel, *_map()) if parcel.is_valid and not parcel.is_empty and parcel.area > 0 else None
    except (OSError, EOFError, TypeError, ValueError, KeyError, GEOSException):
        status = "Dated Weston zoning map unavailable"
    else:
        if district:
            status = "Dated Weston Town map match; current amendments and local overlays not verified"
            result = {"district": district, "district_description": DISTRICTS[district],
                      "historical_reference": True, "current_amendments_verified": False,
                      "match_method": "One distinctive fill on at least 94% of the exact parcel in dated Town main-map imagery",
                      "source_url": MAP_URL, "source_updated_at": "2026-10-15",
                      "source_checked_at": datetime.now(timezone.utc).isoformat(),
                      "snapshot_note": "Town map legend lists amendments through October 15, 2026. Local overlays and later changes are not established.",
                      "map_feed": "historical_municipal_geopdf"}
    return result, status, [{"name": "Weston local zoning overlays", "status": "unavailable", "labels": [],
                             "source_url": CODE_URL,
                             "note": "The dated main-map fill is not a check of active local overlays."}]


AG_APPROVAL = (
    "https://massago.hylandcloud.com/231publicaccess/api/Document/"
    "ASEdSJ2jKwLEzhM6NaY%C3%890My7Ceh%C3%89TB6X7WATExVbDWOAKt6vD%C3%817yvx%C3%81"
    "Bg58fArnKJQ7y%C3%81%C3%89C1%C3%89iPtcVrELduifqo%3D/"
)
OVERLAY_RULES = (
    "https://www.westonma.gov/DocumentCenter/View/44156/"
    "Zoning-By-Law-October-25-2025with-Amendments-PDF#page=87"
)
OVERLAY_MAP = "https://www.westonma.gov/1884/3A-MBTA-Multifamily-Zoning"
EOHLC = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=441"

# MassGIS compliance layer names and codes are not exact local phase boundaries.
_STATE_TO_LOCAL = {
    "333BP": ("I - Boston Properties", "A"),
    "333MV": ("II - Merriam Village", "B"),
    "333BPR751": ("III - 751 Boston Post Rd", "C"),
    "333MCRR": ("IV - Maplewood and CRR", "D"),
}
# The Town expressly identifies these properties. No suffix/neighbor inheritance.
_EXACT_OVERLAY_SITES = {
    ("024_001_000", "F_716694_2960632", "133 BOSTON POST RD"): ("A",
        "Town districts A-1, A-2, and A-3 have floor-area ratios of 0.30, 0.35, and 0.30. "
        "The state polygon does not distinguish those phases. Do not choose a site-wide ratio or infer a unit count."),
    ("041_042_001", "F_720826_2952530", "99 NORUMBEGA RD"): ("D",
        "Section XIII.F.8 lists a 0.53 floor-area ratio for 99 Norumbega Road. It is a site-specific rule, not a buildable area or unit count."),
    ("041_039_000", "F_720508_2952403", "75 NORUMBEGA RD"): ("D",
        "Section XIII.F.8 lists a 0.03 floor-area ratio for 75 Norumbega Road. The 0.53 rule for 99 Norumbega does not apply."),
}
_DISTRICT_REFERENCES = {
    "A": "Confirm the official A-1, A-2, or A-3 phase before applying dimensions.",
    "B": "Section XIII.F.6 lists a 0.18 floor-area ratio and a 500,000 sq ft minimum lot size for Town overlay B.",
    "C": "Section XIII.F.7 lists a 0.09 floor-area ratio, 130 ft exterior setbacks, and 100 ft minimum frontage for Town overlay C.",
    "D": "The Town bylaw sets different floor-area ratios at 75 and 99 Norumbega Road. This parcel was not matched to either exact site.",
}


def overlay_evidence(atlas, state_layer, parcel):
    """Match the approved local rule reference to positive State geography, never a parcel entitlement."""
    if not state_layer or state_layer.get("status") != "mapped_intersections":
        return None
    rows = (atlas or {}).get("districts") or []
    if len(rows) != 1:
        return None
    row = rows[0]  # state_3a_geography validated the row and source
    label, district = _STATE_TO_LOCAL.get(row.get("code"), (None, None))
    if not district or row.get("name") != label or row.get("municipal_submission_date") != "2025-10-30":
        return None
    # Small or partial state intersections are not enough to bring forward these local rules.
    if row["parcel_overlap_pct"] < 98:
        return None
    key = (parcel.get("parcel_number"), parcel.get("loc_id"),
           " ".join(str(parcel.get("assessor_site_address") or "").upper().split()))
    if key[2].endswith(" ROAD"):
        key = (key[0], key[1], key[2][:-5] + " RD")
    specific = _EXACT_OVERLAY_SITES.get(key)
    detail = specific[1] if specific and specific[0] == district else _DISTRICT_REFERENCES[district]
    return {
        "status": "approved_overlay_rules_state_geometry",
        "title": "Weston MBTA multifamily overlay: " + district,
        "approved_on": "2025-11-21",
        "approval_case": "12039",
        "summary": ("The Attorney General approved Article 5 and its map on November 21, 2025. "
                    "Section XIII allows qualifying multifamily by right, subject to site plan review; "
                    "the state mapped overlap is not a survey or independent verification of the current Town boundary."),
        "source_url": AG_APPROVAL,
        "development_reference": {"summary": detail, "source_url": OVERLAY_RULES},
        "affordability_reference": {
            "summary": ("For projects with 10 or more units, Section XIII has a conditional 15% provision. "
                        "EOHLC approval is required above 10%; the latest feasibility approval was not verified here. Do not assume 15% or use this text to underwrite."),
            "source_url": EOHLC,
        },
    }
