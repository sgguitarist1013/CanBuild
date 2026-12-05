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


SIGNED_418 = "https://www.cityofmalden.org/DocumentCenter/View/7847/CCP-418-23-MBTA-Zoning-Ordinance-FINAL"
SIGNED_171 = "https://www.cityofmalden.org/DocumentCenter/View/11093/CCP-171-25-MBTA-CZ-Ord-Amendments-ORD"
SIGNED_335 = "https://s3-us-west-2.amazonaws.com/municipalcodeonline.com-new/malden/ordinances/documents/1795555150_335-26%20Inclusionary%20Zoning%20Ordinance%2012.12.300.pdf"
SIGNED_335A = "https://s3-us-west-2.amazonaws.com/municipalcodeonline.com-new/malden/ordinances/documents/1795555176_335A-26%20Section%20F%20of%20Inclusionary%20Zoning%20Ordinance%2012.12.300.pdf"


def inclusionary_references():
    return {
        "inclusionary_update": {
            "summary": ("Citywide §12.12.300 generally applies at a net increase of 8 dwellings or 8 dwelling lots, "
                        "including phased work over five years. The minimum is 10% of total dwellings excluding incentive units, "
                        "not 10% of net additions. Confirm lawful existing use, exceptions and project-specific compliance before underwriting."),
            "mayor_approval_date": "2026-11-12", "source_url": SIGNED_335,
        },
        "incentive_reference": {
            "summary": ("The separate §12.12.300.F amendment permits two bonus dwellings per required affordable dwelling on qualifying projects, "
                        "with affordable-project limitations and separate parking adjustments. "
                        "The one-story height incentive is for eligible all-affordable projects by special permit, not an automatic market-rate bonus."),
            "mayor_approval_date": "2026-11-12", "source_url": SIGNED_335A,
        },
    }

_MD1_CHANGES = {
    "151-627-770": ("F_781652_2985202", "474 488 BROADWAY", "removed"),
    "185-575-508": ("F_783935_2986426", "22 GRANITE LN", "added"),
    "185-575-510": ("F_783878_2986103", "0 STATE HIGHWAY", "added"),
    "185-575-513": ("F_784108_2985447", "18 ROCK LN", "added"),
    "185-575-506": ("F_783692_2985668", "0 STATE HIGHWAY", "added in part"),
}


def local_overlay_evidence(parcel):
    """Finite facts from signed exact parcel exhibits, independent of Atlas availability.

    A dated map designation or amendment is not a surveyed current boundary, the
    extent of an approved development site, or authorization to stack overlays.
    """
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    if parcel.get("type") != "FEE" or not isinstance(lot, str) or parcel.get("full_number") != lot:
        return None
    civic = " ".join(str(parcel.get("assessor_site_address") or "").upper().split())
    if lot == "51-275-510" and loc == "F_771529_2980965" and civic in {
        "190 PLEASANT ST", "205 PLEASANT ST", "215 PLEASANT ST",
    }:
        return {
            "status": "adopted_parcel_schedule", "overlay": "MMUD", "change": "listed",
            "title": "Mandatory Mixed-Use Overlay (MMUD)",
            "summary": ("The signed City parcel schedule lists this parent lot for 190, 205 and 215 Pleasant Street. "
                        "This does not establish the boundaries or development rights of an individual condo or tax account."),
            "source_url": SIGNED_418 + "#page=15",
            "development_reference": {
                "min_lot_sqft": 5000, "min_lot_sqft_per_dwelling": 400,
                "max_height_stories": 7, "max_lot_coverage_pct": 50,
                "min_usable_open_space_sqft_per_dwelling": 250,
                "summary": ("The City’s §12.12.400.2 table lists a 5,000 sq ft minimum lot, 400 sq ft of lot area per dwelling, "
                            "seven stories, 50% maximum lot coverage and 250 sq ft of usable open space per dwelling. "
                            "The overlay path pairs housing above with eligible nonresidential ground-floor use and requires site plan review. "
                            "No unit count: confirm the qualifying development lot, boundary, parking, current affordability rules and site fit."),
                "source_url": SIGNED_418 + "#page=4",
            },
            **inclusionary_references(),
        }
    row = _MD1_CHANGES.get(lot)
    if row is None or (loc, civic) != row[:2]:
        return None
    action = row[2]
    out = {
        "status": "adopted_map_amendment", "overlay": "MCMOD-MD1", "change": action,
        "title": "Medium Density 1 (MCMOD-MD1) map amendment",
        "summary": (f"Signed Council Paper 171-25 {action.replace('added in part', 'added part of')} "
                    f"{'city parcel' if action == 'added in part' else 'the exact parcel'} {lot} "
                    f"{'from' if action == 'removed' else 'to'} the MD1 overlay in June 2025. "
                    "Use the adopted map to resolve any difference with the State GIS layer."),
        "source_url": SIGNED_171 + "#page=1",
    }
    out.update(inclusionary_references())
    if action != "removed":
        out["development_reference"] = {
            "min_lot_sqft": 18750, "min_lot_sqft_per_dwelling": 1200,
            "max_height_stories": 4, "max_lot_coverage_pct": 40,
            "min_usable_open_space_sqft_per_dwelling": 250,
            "summary": ("The signed MD1 dimensional row lists an 18,750 sq ft minimum lot, 1,200 sq ft of lot area per dwelling, "
                        "four stories, 40% maximum lot coverage and 250 sq ft of usable open space per dwelling. "
                        "Paper 171-25 removed an old districtwide cap, not the per-dwelling lot-area rule. "
                        "No site yield: verify the applicable overlay boundary, current rules and site plan."),
            "source_url": SIGNED_418 + "#page=3",
        }
    return out
