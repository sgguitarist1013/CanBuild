"""Official April 2024 Town map and separately documented later Town vote."""
import gzip
import json
import math
import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from shapely.affinity import scale as scale_xy
from shapely.errors import GEOSException
from shapely.geometry import shape

from malden_zoning import _screen_exact_parcel

MAP_URL = "https://www.hingham-ma.gov/DocumentCenter/View/2123/Hingham-Zoning-Map-Part-A-PDF"
CODE_URL = "https://www.hingham-ma.gov/679/Proposed-By-Law-Amendments"
AG_APPROVAL = (
    "https://massago.hylandcloud.com/231publicaccess/api/Document/"
    "AeeTM%C3%89hvrWjBf%C3%89ROa1Gt6TPbW2JdCOA15%C3%89jbdUNztPFJgedo%C3%89QFRk3KHEintVWH0P04GNiZPJLh3RsdI3uuGhPE%3D/"
)
VOTE_URL = "https://www.hingham-ma.gov/1138/2026-Town-Meeting-Results"
FLOOD_URL = "https://www.hingham-ma.gov/DocumentCenter/View/2124/Hingham-Zoning-Map-Part-B-PDF"
OVERLAY_URL = "https://www.hingham-ma.gov/DocumentCenter/View/22653/Hingham-Zoning-Map-Part-C-PDF"
SOURCE_FINGERPRINT = "510deaa60f0d23c3f18091c56df2db3dd4baf17d94f3b8243f046f4314d2ba57"
DATA = Path(__file__).with_name("static_data") / "hingham_2024_zoning.json.gz"
DISTRICTS = {
    "BA": "Business A", "BB": "Business B", "BR": "Business Recreation",
    "I": "Industrial", "IP": "Industrial Park", "LIP": "Limited Industrial Park",
    "OP": "Office Park", "OOS": "Official and Open Space", "RA": "Residence A",
    "RB": "Residence B", "RC": "Residence C", "RD": "Residence D", "RE": "Residence E",
    "WB": "Waterfront Business", "WR": "Waterfront Recreation",
}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"131[0-9]{13}", str(lot or ""))
                and re.fullmatch(r"F_[0-9]{6}_[0-9]{7}", str(loc or "")))


@lru_cache(maxsize=1)
def _districts():
    with gzip.open(DATA, "rt", encoding="utf-8") as source:
        data = json.load(source)
    if data.get("sha256") != SOURCE_FINGERPRINT or data.get("crs") != "EPSG:3857":
        raise ValueError("Unrecognized Hingham source")
    objects = {code: shape(geometry) for code, geometry in data["districts"].items()}
    if set(objects) != set(DISTRICTS) or any(
        g.geom_type not in {"Polygon", "MultiPolygon"} or g.is_empty or not g.is_valid for g in objects.values()
    ):
        raise ValueError("Invalid Hingham map geometry")
    return objects


def lookup_snapshot(parcel_geometry, latitude):
    result = None
    status = "No historical Hingham district shown near a boundary, map gap, or unsupported area"
    try:
        factor = 3.280839895 * math.cos(math.radians(latitude))
        if not 2.3 < factor < 2.6:
            raise ValueError("Unrecognized parcel scale")
        parcel = scale_xy(parcel_geometry, xfact=1 / factor, yfact=1 / factor, origin=(0, 0))
        district = _screen_exact_parcel(parcel, _districts())
    except (OSError, EOFError, KeyError, TypeError, ValueError, GEOSException):
        status = "Historical Hingham zoning map unavailable"
    else:
        if district:
            status = "Historical Hingham town map match; current zoning not verified"
            result = {"district": district, "district_description": DISTRICTS[district],
                      "historical_reference": True, "current_amendments_verified": False,
                      "match_method": "Tax parcel and approximately 10-foot margin wholly within one district in an official GeoPDF",
                      "source_url": MAP_URL, "source_updated_at": "2024-04",
                      "source_checked_at": datetime.now(timezone.utc).isoformat(),
                      "snapshot_note": "Town Part A map printed April 2024. It does not verify later amendments or an active local overlay.",
                      "map_feed": "historical_municipal_geopdf"}
    return result, status, [
        {"name": "Hingham local floodplain district", "status": "unavailable", "labels": [], "source_url": FLOOD_URL,
         "note": "Town zoning map Part B was not used to determine parcel applicability."},
        {"name": "Hingham local multifamily overlay", "status": "unavailable", "labels": [], "source_url": OVERLAY_URL,
         "note": "Town zoning map Part C was not used to determine parcel applicability; a separately checked State layer is not Town clearance."},
    ]


def town_vote(parcel):
    """The vote and signed approval are verified; statutory posting and permits are not."""
    lot = "1310600000001190"
    if not (parcel.get("type") == "FEE" and parcel.get("parcel_number") == parcel.get("full_number") == lot
            and parcel.get("loc_id") == "F_819634_2913707"
            and " ".join(str(parcel.get("assessor_site_address") or "").upper().split())
            in {"230 NORTH STREET", "230 NORTH ST"}):
        return None
    return {
        "status": "ag_approved_publication_unverified",
        "title": "Article 37: Business A rezoning approved",
        "summary": ("Town Meeting voted to move this parcel from Official and Open Space to Business A. "
                    "The Attorney General approved the map amendment on August 14, 2026, case 12303. "
                    "Statutory posting or publication has not been independently verified. This is not a project approval."),
        "source_url": VOTE_URL,
        "status_source_url": AG_APPROVAL,
        "approval_date": "2026-08-14",
        "approval_case": "12303",
        "site_review": {"name": "Historic district and disposition",
            "summary": ("Town Meeting records identify the Lincoln Extension (Phase 1) Local Historic District. "
                        "Check Historic Districts Commission review before exterior work and confirm any sale or recorded conditions. "
                        "Article 21 authorized a sale, not a completed conveyance."),
            "source_url": VOTE_URL},
    }
