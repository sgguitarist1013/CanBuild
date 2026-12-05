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
