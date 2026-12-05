"""Dartmouth official dated zoning map, corroborated by the State's public geometry."""

import gzip
import json
from functools import lru_cache
from math import cos, isfinite, radians
from pathlib import Path
import re
from urllib.parse import urlencode

from shapely.affinity import scale
from shapely.errors import GEOSException
from shapely.geometry import shape

MAP_URL = "https://dartmouthma.gov/DocumentCenter/View/3054/Zoning-Map"
CODE_URL = "https://ecode360.com/47392469"
STATE_MAP = "https://maps.massgis.digital.mass.gov/MassMapper/MassMapper-Dartmouth.html"
BASE_WFS = "https://gis-prod.digital.mass.gov/geoserver/wfs"
DIGEST = "74fcf4bcb899837ad89b743bcb82c5d29088e9554a431f998b77c8b7d228a603"
DATA = Path(__file__).with_name("static_data") / "dartmouth_jun2023_zoning.json.gz"
DISTRICTS = {
    "BC-MU": "Bliss Corner Mixed Use (BC-MU)", "GB": "General Business (GB)",
    "GI": "General Industrial (GI)", "GR": "General Residence (GR)",
    "LB": "Limited Business (LB)", "LI": "Limited Industrial (LI)", "MI": "Marine Industrial (MI)",
    "NB": "Neighborhood Business (NB)", "OI": "Office Industrial (OI)", "OP": "Office Park (OP)",
    "SR-A": "Single Residence A (SR-A)", "SR-B": "Single Residence B (SR-B)",
    "SR-C": "Single Residence C (SR-C)", "VB": "Village Business (VB)",
}
OVERLAYS = {
    "LP": ("Lincoln Park Smart Growth Overlay District", "Article 12", "https://ecode360.com/30834883",
           "Chapter 40R projects have a separate Plan Approval Authority. Density depends on the subzone; "
           "the State map does not establish the A/B/C boundary or additional rights for an existing lot."),
    "FC": ("Faunce Corner Overlay District", "Article 29", "https://ecode360.com/30836396",
           "Check the road-widening and acquired-land provisions. A mapped intersection does not grant a use or a density bonus."),
    "WF": ("Waterfront Overlay District", "Article 26", "https://ecode360.com/30836217",
           "Harbor-dependent rules and selected Planning Board special-permit uses are separate from the base district. "
           "This check is not floodplain clearance."),
    "MO": ("Marijuana Establishments Overlay District", "Article 4", "https://ecode360.com/30833582",
           "Check Article 4 for establishment-specific restrictions and approvals. This is not a housing overlay."),
}


EXACT_RECORDS = {
    ("163_63", "F_783191_2693446", "813 STATE RD"): {
        "title": "813 State Road: special-permit application",
        "summary": ("The Town lists PSP-25-2 on the December 7, 2026 hearing agenda. March minutes document unresolved "
                    "sewer tie-in capacity at that hearing; this is not a decision or a finding of available capacity."),
        "source_url": "https://www.dartmouthma.gov/AgendaCenter/ViewFile/Agenda/_12072026-5973",
        "prior_url": "https://www.dartmouthma.gov/AgendaCenter/ViewFile/Minutes/_03232026-5564#page=1",
    },
    ("125_59", "F_799122_2679106", "484 RUSSELLS MILLS RD"): {
        "title": "484 Russells Mills Road: lot-plan record",
        "summary": ("The November 16, 2026 agenda identifies PANR-26-13 for this assessor parcel. The agenda does not "
                    "establish an endorsed or recorded division, separate buildable lots, or legal dwelling counts."),
        "source_url": "https://www.dartmouthma.gov/AgendaCenter/ViewFile/Agenda/_11162026-5948",
    },
}


def overlay_source(code):
    return BASE_WFS + "?" + urlencode({"service": "WFS", "version": "2.0.0", "request": "GetFeature",
                                       "typeNames": f"massgis:GISDATA.M72_ZONING_{code}_OL_POLY", "count": 25,
                                       "srsName": "EPSG:4326", "outputFormat": "application/json"})


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"\d{1,3}_\d{1,4}(?:_[A-Z0-9]{1,6}){0,2}", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


def civic_street(address):
    m = re.fullmatch(r"(.+?)(?:,\s*|\s+)(?:(?:North|South)\s+)?Dartmouth(?:,\s*|\s+)"
                     r"(?:MA|Massachusetts)(?:(?:,\s*|\s+)\d{5}(?:-\d{4})?)?", address.strip(), re.I)
    return m[1] if m else None


@lru_cache(maxsize=1)
def _snapshot():
    with gzip.open(DATA, "rt", encoding="utf-8") as f:
        obj = json.load(f)
    if obj.get("pdf_sha256") != DIGEST or obj.get("crs") != "EPSG:3857":
        raise ValueError("Unrecognized Dartmouth reference")
    groups = []
    for name, expected in (("districts", DISTRICTS), ("overlays", OVERLAYS)):
        g = {c: shape(v) for c,v in obj[name].items()}
        if set(g) != set(expected) or any(
            p.is_empty or not p.is_valid or p.geom_type not in {"Polygon", "MultiPolygon"} for p in g.values()
        ):
            raise ValueError("Invalid Dartmouth map geometry")
        groups.append(g)
    return groups


def _base_match(parcel, district):
    fractions = {code: g.intersection(parcel).area/parcel.area for code,g in district.items() if g.intersects(parcel)}
    hits = [c for c,v in fractions.items() if v >= .98 and district[c].covers(parcel.representative_point())]
    if len(hits) == 1 and sum(v for c,v in fractions.items() if c != hits[0]) <= .01:
        return hits[0]
    return None


def lookup_reference(parcel_geometry, latitude, parcel):
    offline = (None, "Dartmouth official map reference unavailable", None)
    if (parcel.get("type") != "FEE" or parcel.get("full_number") != parcel.get("parcel_number")
            or not parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id"))):
        return offline
    try:
        if not 41.49 < latitude < 41.75:
            return offline
        factor = 3.280839895*cos(radians(latitude))
        plot = scale(parcel_geometry, xfact=1/factor, yfact=1/factor, origin=(0,0))
        if plot.is_empty or not plot.is_valid or plot.geom_type not in {"Polygon", "MultiPolygon"} or plot.area <= 0:
            return offline
        base, overlays = _snapshot()
        code = _base_match(plot, base)
        overlaps = {k: 100*g.intersection(plot).area/plot.area for k,g in overlays.items() if g.intersects(plot)}
    except (AttributeError, TypeError, ValueError, OSError, KeyError, EOFError, GEOSException):
        return offline
    review = {"map_date_confirmed": False, "source_url": STATE_MAP,
              "parcel_number": parcel["parcel_number"], "loc_id": parcel["loc_id"], "overlaps_pct": overlaps}
    if not code:
        return None, "Dartmouth Town and State maps did not corroborate one district for this parcel", review
    return {
        "district": code, "district_description": DISTRICTS[code],
        "historical_reference": True, "current_amendments_verified": False,
        "map_feed": "historical_municipal_geopdf",
        "match_method": "Town map and MassGIS agreement covers at least 98% of the exact parcel",
        "source_url": MAP_URL, "source_updated_at": "2023-06-06",
        "snapshot_note": "Published June 6, 2023 Town map and State geometry agree here. Later changes and current applicability are not verified.",
    }, "Dartmouth dated zoning map reference matched", review


def first_pass(state_layer, reference, parcel):
    local = {"name": "Dartmouth other local overlays", "source_url": CODE_URL, "status": "unavailable",
             "mapped_overlays": [],
             "scope_note": "Floodplain and other local overlay layers were not checked here."}
    screen = {"status": "local_zoning_unverified", "base_district": None, "map_url": None,
              "base_concept": None, "conditional_paths": [], "geographic_overlay_check": local,
              "geographic_layer_checks": [local]}
    if (isinstance(reference, dict) and reference.get("source_url") == STATE_MAP
            and reference.get("map_date_confirmed") is False
            and reference.get("parcel_number") == parcel.get("parcel_number")
            and reference.get("loc_id") == parcel.get("loc_id")):
        shares = reference.get("overlaps_pct")
        if isinstance(shares, dict) and all(
            k in OVERLAYS and type(v) in (int,float) and isfinite(v) and 0 <= v <= 100.000001
            for k,v in shares.items()
        ):
            for k,(name,article,url,effect) in OVERLAYS.items():
                hits = []
                if k in shares:
                    pct = shares[k]
                    hits = [{"name": name, "article": article, "rule_url": url, "effect": effect,
                             "intersection": "most_or_all" if pct >= 98 else "part" if pct >= 2 else "boundary_or_sliver"}]
                screen["geographic_layer_checks"].append({
                    "name": f"MassGIS reference: {name}", "source_url": overlay_source(k),
                    "status": "mapped_intersections" if hits else "none_in_this_layer",
                    "scope_note": "State-published geometry; layer date and current legal applicability are not verified.",
                    "mapped_overlays": hits,
                })
    if state_layer:
        screen["geographic_layer_checks"].append(state_layer)
    civic = " ".join(str(parcel.get("assessor_site_address") or "").upper().split())
    case = EXACT_RECORDS.get((parcel.get("parcel_number"), parcel.get("loc_id"), civic))
    if case:
        screen["dartmouth_agenda_reference"] = case.copy()
    return screen
