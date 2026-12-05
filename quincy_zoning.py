"""Quincy historical source and narrower, separately cited ordinance evidence."""
from functools import lru_cache
import gzip
import json
from math import cos, isfinite, radians
from pathlib import Path
import re

from shapely.affinity import scale
from shapely.errors import GEOSException
from shapely.geometry import shape

from parcel_engine import STREET_TYPES, street_tokens

MAP_URL = "https://files.masscec.com/Quincy%20zoningmap-2014.pdf"
CODE_URL = "https://ecode360.com/29042507"
DISPOSITION = "https://ecode360.com/31031821"
MINUTES = ("https://cms7files1.revize.com/quincyma2024/Agendas%20%26%20Minutes/City%20Council/"
           "City%20Council/Minutes/Council_Minutes_2024_10_07.pdf#page=13")
PLANNING = "https://cms7files1.revize.com/quincyma2024/Planning/Projects/Council%20Order%202024-041/Planning%20Board%20Report.pdf#page=1"
FEMA = "https://www.mass.gov/info-details/massgis-data-fema-national-flood-hazard-layer"
COMPLIANCE = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=333"
DIGEST = "91d8bd9788adbb20d00e7cc8a6d0b499af20ce7cf1f90c5cb141712854773591"
DATA = Path(__file__).with_name("static_data") / "quincy_june2014_zoning.json.gz"
DISTRICTS = dict(zip("BUS-A BUS-B BUS-C IND-A IND-B OS PUD QCZD-10 QCZD-15 RES-A RES-B RES-C RES-D".split(),
                     ["Business A", "Business B", "Business C", "Industrial A", "Industrial B", "Open Space",
                      "Planned Unit Development", "Quincy Center District 10", "Quincy Center District 15",
                      "Residence A", "Residence B", "Residence C", "Residence D"], strict=True))


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"\d{4}-\d{1,4}(?:-[0-9A-Z]{0,4})?", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


def exact_fee(parcel):
    return (parcel.get("type") == "FEE" and parcel.get("parcel_number") == parcel.get("full_number")
            and parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))


def civic(value):
    if not isinstance(value, str):
        return None
    m = re.fullmatch(r"([1-9]\d{0,5}[A-Z]?)\s+([A-Z0-9 .'-]+)", " ".join(value.upper().split()))
    if not m:
        return None
    street = list(street_tokens(m[2]))
    # MassGIS uses the full suffix for the North Quincy Extension.
    if len(street) >= 3 and street[-1] in {"EXT", "EXTENSION"}:
        street[-1] = "EXT"
        street[-2] = STREET_TYPES.get(street[-2], street[-2])
    return (m[1], tuple(street)) if street else None


@lru_cache(maxsize=1)
def _districts():
    with gzip.open(DATA, "rt", encoding="utf-8") as source:
        payload = json.load(source)
    if payload.get("sha256") != DIGEST or payload.get("crs") != "EPSG:3857":
        raise ValueError("Unrecognized Quincy map")
    shapes = {code: shape(raw) for code, raw in payload["districts"].items()}
    if set(shapes) != set(DISTRICTS) or any(
        g.is_empty or not g.is_valid or g.geom_type not in {"Polygon", "MultiPolygon"} for g in shapes.values()
    ):
        raise ValueError("Unusable Quincy historical map")
    return shapes


def match_geometry(parcel, districts):
    if parcel.is_empty or not parcel.is_valid or not isfinite(parcel.area) or parcel.area <= 0:
        return None
    # A split or a nearby competing district with sub-metre accuracy would
    # be false precision for the printed 2014 geometry.
    nearby = {code: g for code, g in districts.items() if g.distance(parcel) <= 1.5}
    if len(nearby) != 1:
        return None
    (code, geom), = nearby.items()
    if geom.covers(parcel.representative_point()) and geom.intersection(parcel).area >= .98 * parcel.area:
        return code


def lookup_snapshot(geometry, latitude, parcel):
    if not exact_fee(parcel):
        return None, "No exact Quincy fee parcel", []
    try:
        if not 42.19 < latitude < 42.34:
            raise ValueError("Unexpected Quincy latitude")
        factor = 3.280839895 * cos(radians(latitude))
        code = match_geometry(scale(geometry, xfact=1/factor, yfact=1/factor, origin=(0, 0)), _districts())
    except (GEOSException, TypeError, AttributeError, ValueError, KeyError, EOFError, OSError):
        return None, "Quincy dated map unavailable", []
    if not code:
        return None, "Quincy historical map does not identify a single sufficiently clear district", []
    return {"district": code, "district_description": DISTRICTS[code], "source_url": MAP_URL,
            "source_updated_at": "2014-06", "historical_reference": True, "current_amendments_verified": False,
            "map_feed": "historical_municipal_geopdf",
            "match_method": "One dated City district covers at least 98% of the lot with no neighboring district within 1.5 metres",
            "snapshot_note": "June 2014 City map only. Enacted changes and current ordinary zoning are separate."}, "Quincy dated 2014 map matched", []


def first_pass(parcel, state_layer, atlas, area):
    local = {"name": "Other Quincy local zoning overlays", "source_url": CODE_URL, "status": "unavailable",
             "mapped_overlays": [], "scope_note": "Transit-oriented and other local districts are separate from the State Section 3A atlas."}
    flood = {"name": "Quincy Floodplain Overlay District", "source_url": FEMA, "status": "unavailable",
             "mapped_overlays": [], "scope_note": "Section 8.1 uses the effective FEMA flood boundaries; current parcel-level applicability and approval path are not verified here."}
    checks = [local, flood] + ([state_layer] if state_layer else [])
    refs = []
    if (exact_fee(parcel) and parcel.get("parcel_number") == "5077-6-"
            and parcel.get("loc_id") == "F_789017_2920164"
            and civic(parcel.get("assessor_site_address")) == civic("954 Hancock Street")):
        refs.append({"title": "954 Hancock City zoning amendment",
                     "summary": "The City lists Council Order 2024-041 for the former Residence D bus-yard site and the minutes record the vote to move it to Open Space. This is not a verification of current ownership, a new project approval, or a parcel-wide survey.",
                     "source_url": MINUTES, "links": [{"name": "City disposition list", "url": DISPOSITION},
                                                      {"name": "Planning Board report", "url": PLANNING}]})
    if exact_fee(parcel) and state_layer and state_layer.get("status") == "mapped_intersections":
        qualifying = [r for r in (atlas or {}).get("districts", []) if r.get("code") in {"243NQZD", "243WQZD"}]
        if qualifying:
            strong = len(qualifying) == 1 and qualifying[0].get("parcel_overlap_pct", 0) >= 98
            lot = (" The mapped lot area is below the 10,000 sq ft threshold; verify by survey before assuming eligibility."
                   if type(area) in (float, int) and isfinite(area) and 0 < area < 9800 else "")
            fit = (" The State map covers most or all of this fee parcel, but does not prove the local boundary."
                   if strong else " A partial or competing State match does not establish the whole lot's eligibility.")
            refs.extend([
                {"title": "Quincy §8.6 multifamily overlay route",
                 "summary": "The City ordinance allows qualifying multifamily and specified mixed-use development with site-plan review. District standards include a 10,000 sq ft lot minimum, 325 sq ft of lot area per dwelling, eight stories and 10 ft setbacks." + fit + lot + " No parcel yield is assigned.",
                 "source_url": CODE_URL},
                {"title": "Affordability and flood review remain separate",
                 "summary": "Check §8.6.9 for 10% affordability at ten or more units. The State compliance letter excludes MBTA land from modeled capacity and calls out flood review; the district-wide model is not an entitlement.",
                 "source_url": COMPLIANCE},
            ])
    return {"status": "local_zoning_unverified", "base_district": None, "base_concept": None,
            "map_url": MAP_URL, "conditional_paths": [], "quincy_references": refs,
            "geographic_overlay_check": local, "geographic_layer_checks": checks}
