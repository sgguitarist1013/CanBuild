"""The City's August 2025 GeoPDF is an historical reference, not a current zoning feed."""
import gzip
import json
import math
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from shapely.affinity import scale as scale_xy
from shapely.errors import GEOSException
from shapely.geometry import shape

MAP_URL = "https://www.cityofmalden.org/DocumentCenter/View/10358/FY2026_Zoning_Mappdf"
CODE_URL = "https://malden.municipalcodeonline.com/book/print?name=12_ZONING&type=ordinances"
COUNCIL_OVERLAYS = "https://cityofmalden.legistar.com/LegislationDetail.aspx?GUID=D4E2E6D8-FBF6-49A0-8365-0E81688751BE&ID=6413072"
SOURCE_FINGERPRINT = "1795b8b0196c1a8cf2b61acb415c81fae4e9ad86adeb02f1660351075646193a"
DATA = Path(__file__).with_name("static_data") / "malden_fy2026_zoning.json.gz"
DISTRICTS = {
    "CB": "Central Business (BC in zoning code)",
    "HB": "Highway Business (BH in zoning code)",
    "NB": "Neighborhood Business (BN in zoning code)",
    "I1": "Industrial 1", "I2": "Industrial 2",
    "RA": "Residence A", "RB": "Residence B", "RC": "Residence C",
    "RO": "Residential Office",
    "RQ1": "Rowe's Quarry subdistrict 1", "RQ3": "Rowe's Quarry subdistrict 3",
}


@lru_cache(maxsize=1)
def _districts():
    with gzip.open(DATA, "rt", encoding="utf-8") as source:
        data = json.load(source)
    if data.get("sha256") != SOURCE_FINGERPRINT or data.get("crs") != "EPSG:3857":
        raise ValueError("Unrecognized Malden source")
    objects = {code: shape(geometry) for code, geometry in data["districts"].items()}
    if set(objects) != set(DISTRICTS) or any(
        g.geom_type not in {"Polygon", "MultiPolygon"} or g.is_empty or not g.is_valid for g in objects.values()
    ):
        raise ValueError("Invalid Malden snapshot geometry")
    return objects


def _screen_exact_parcel(parcel, districts):
    if parcel.geom_type not in {"Polygon", "MultiPolygon"} or not parcel.is_valid or parcel.is_empty:
        return None
    # 4 US-Web-Mercator meters here is approximately 3 meters on the ground.
    # Withhold even a 99% intersection near a colored boundary or masked area.
    margin = parcel.buffer(4)
    if margin.is_empty or not all(math.isfinite(n) for n in margin.bounds):
        return None
    hits = [code for code, region in districts.items() if region.intersects(margin)]
    return hits[0] if len(hits) == 1 and districts[hits[0]].covers(margin) else None


def lookup_snapshot(parcel_geometry, latitude):
    status = "No historical district shown near a boundary, map gap, or unsupported area"
    zoning = None
    try:
        factor = 3.280839895 * math.cos(math.radians(latitude))
        if not 2.3 < factor < 2.6:
            raise ValueError("Unrecognized parcel scale")
        parcel = scale_xy(parcel_geometry, xfact=1 / factor, yfact=1 / factor, origin=(0, 0))
        district = _screen_exact_parcel(parcel, _districts())
    except (OSError, EOFError, KeyError, TypeError, ValueError, GEOSException):
        status = "Historical Malden zoning map unavailable"
    else:
        if district:
            status = "Historical Malden city map match; current zoning not verified"
            zoning = {
                "district": district, "district_description": DISTRICTS[district],
                "historical_reference": True, "current_amendments_verified": False,
                "match_method": "Tax parcel and approximately 10-foot margin wholly within one district in an official GeoPDF",
                "source_url": MAP_URL, "source_updated_at": "2025-08-06",
                "source_checked_at": datetime.now(timezone.utc).isoformat(),
                "snapshot_note": "FY2026 city map referencing July 8, 2025; not current zoning or a survey. Local overlays and later amendments are not verified by this match.",
                "map_feed": "historical_municipal_geopdf",
                "regulatory_links": [{"name": "Malden zoning ordinance", "url": CODE_URL}],
            }
    return zoning, status, [{
        "name": "Malden local overlays",
        "status": "unavailable",
        "labels": [],
        "source_url": COUNCIL_OVERLAYS,
        "note": "The base snapshot does not evaluate local mixed-use, redevelopment, or other overlays.",
    }]
