"""Interpret the City's combined base-zone and overlay polygon layer conservatively."""
from collections import defaultdict
from math import isfinite
import re

from shapely.ops import unary_union

AXIS = "https://services3.arcgis.com/bpeS3swje8g57sok/arcgis/rest/services"
SOURCE = AXIS + "/Custom_Layers/FeatureServer/52"
PARCEL_SOURCE = AXIS + "/AxisGISDataSync/FeatureServer/155"
CITY_MAP = "https://marlborough-ma.gov/346/GIS-Mapping"
CITY_CODE = "https://ecode360.com/9216860"
AMES_ORDER = "https://ecode360.com/MA1056/laws/LF2553087.pdf#page=2"
AMES_DECISION = "https://marlborough-ma.gov/AgendaCenter/ViewFile/Minutes/_04272026-2510#page=10"
AMES_LITIGATION = "https://marlborough-ma.gov/AgendaCenter/ViewFile/Agenda/_09282026-2683?packet=true#page=33"
FOREST_ORDER = "https://marlborough-ma.gov/AgendaCenter/ViewFile/Minutes/_07202026-2618#page=19"

BASE = {"A-1", "A-2", "A-3", "B", "CA", "I", "LI", "MV", "NB", "RB", "RC", "RCR", "RR", "W"}
OVERLAYS = {
    "AVD": "Ames Village Overlay District",
    "DLB": "Donald Lynch Boulevard District on the combined map",
    "EROD": "Executive Residential Overlay District",
    "FSROD": "Forest Street Residential Overlay District",
    "HRMUOD": "Hospitality and Recreation Mixed Use Overlay District",
    "LDOD": "Lizotte Drive Overlay District",
    "LGSPOD": "Large-Scale Ground-Mounted Solar Photovoltaic Overlay District",
    "LI-RCO": "Retirement Community Overlay District",
    "MFMHOD": "Multi-Family MBTA Housing Overlay District",
    "RWMUOD": "Results Way Mixed Use Overlay District",
}


def parcel_ids(parcel):
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    if (isinstance(lot, str) and re.fullmatch(r"\d{1,3}-\d{1,5}[A-Z]?", lot)
            and isinstance(loc, str) and re.fullmatch(r"M_\d{6}_\d{6,7}", loc)):
        return lot, loc
    return None


def map_review(matches, parcel):
    """Review clipped overlaps independently; same-code rows are dissolved."""
    empty = {"source_url": SOURCE, "state": "unavailable", "overlays": [], "district": None}
    if not isfinite(parcel.area) or parcel.area <= 0:
        return empty
    bases, overlays = defaultdict(list), defaultdict(list)
    mixed_base = False
    for attributes, polygon, _ in matches:
        code, base = attributes.get("CODE"), attributes.get("BASE_ZONE")
        overlap = polygon.intersection(parcel)
        if overlap.is_empty or overlap.area <= max(1, parcel.area * .001):
            continue
        if code in OVERLAYS:
            # Also preserve Results Way's named subdistrict as independent map context.
            description = attributes.get("ZONING_USE")
            suffix = (str(description)[-1] if code == "RWMUOD"
                      and re.fullmatch(r"INDUSTRIAL - RESULTS WAY MIXED USE OVERLAY [12]", str(description))
                      else None)
            overlays[(code, suffix or "")].append(overlap)
        if base not in BASE or not (code == base or code in OVERLAYS):
            mixed_base = True
        else:
            bases[base].append(overlap)
    overlaps = {key: unary_union(areas).area / parcel.area for key, areas in bases.items()}
    winners = [key for key, portion in overlaps.items() if portion >= .98]
    district = (winners[0] if not mixed_base and len(winners) == 1
                and all(key in winners or p <= .01 for key, p in overlaps.items()) else None)
    labels = []
    for (code, suffix), areas in sorted(overlays.items()):
        proportion = unary_union(areas).area / parcel.area
        label = {"code": code, "name": OVERLAYS[code] + (f" · mapped subdistrict {suffix}" if suffix else ""),
                 "intersection": "most_or_all" if proportion >= .98 else "part" if proportion > .02 else "boundary_or_sliver",
                 "coverage_pct_approx": round(100 * proportion, 2)}
        labels.append(label)
    return {**empty, "state": "base_attribute_conflict" if mixed_base else
            "matched" if district else "split_or_incomplete" if matches else "no_polygon",
            "district": district, "overlays": labels}


def combined_overlay_check(review):
    if not isinstance(review, dict) or review.get("source_url") != SOURCE:
        return None
    if review.get("state") in {"unavailable", "no_polygon"} or (
            review.get("state") == "base_attribute_conflict" and not review["overlays"]):
        status = "unavailable"
    else:
        status = "mapped_intersections" if review["overlays"] else "none_in_this_layer"
    mapped = []
    for row in review["overlays"]:
        item = dict(row)
        if item["code"] == "AVD" and item["intersection"] != "boundary_or_sliver":
            item.update(effect=(
                "The adopted Ames Village overlay can allow multifamily housing only by City Council special permit. "
                "The 90-unit limit applies across the overlay, not to this lot. The order also specifies 100,000 sq ft "
                "minimum lot area, 100 ft frontage, a four-story limit excluding qualifying partly below-grade parking, "
                "50% coverage across the overlay, affordability and buffer rules. Confirm applicable site plan review."),
                rule_url=AMES_ORDER)
        if item["code"] == "FSROD" and item["intersection"] != "boundary_or_sliver":
            item.update(effect="The Council ordained the Forest Street Residential Overlay in July 2026. "
                               "Check the overlay use table and the exact project review path before using base standards alone.",
                        rule_url=FOREST_ORDER)
        mapped.append(item)
    scope = ("This is the City's combined zoning layer. Separate floodplain, wetland, historic and other checks may apply. "
             "A mapped overlay is not a permit or proof that its standards can be combined.")
    if review["state"] == "base_attribute_conflict":
        scope += " The map's base codes disagree or are unrecognized, so no base district is reported."
    if review["state"] == "split_or_incomplete":
        scope += " A split or incomplete base district match cannot establish one district for the lot."
    return {"name": "Marlborough combined zoning layer", "source_url": SOURCE, "status": status,
            "mapped_overlays": mapped, "scope_note": scope}


def ames_decision(parcel, map_review):
    """This is the actual decision on the submitted project, not the overlay."""
    address = str(parcel.get("assessor_site_address") or "").split(",", 1)[0].strip()
    if (parcel_ids(parcel) != ("100-15", "M_193020_897955")
            or not re.fullmatch(r"343\s+FOREST\s+(?:ST|STREET)", address, re.I)
            or not any(row["code"] == "AVD" and row["intersection"] in {"most_or_all", "part"}
                       for row in map_review.get("overlays", []))):
        return None
    return {
        "title": "Ames Village special-permit decision",
        "summary": ("On April 27, 2026, the Council denied the submitted two-building, 90-unit proposal "
                    "(Order 26-1009664D). The motion to grant did not carry. The adopted overlay does not grant that permit."),
        "source_url": AMES_DECISION,
        "follow_up": {"summary": ("A September City Solicitor memo documents related Land Court litigation "
                                 "(26 MISC 000280). A later court ruling or permit outcome has not been verified."),
                      "source_url": AMES_LITIGATION},
    }


USE_TABLE = "https://ecode360.com/attachment/319039/MA1056-650a%20Table%20of%20Use%20Regs.pdf#page=1"
DIMENSION_TABLE = "https://ecode360.com/attachment/319039/MA1056-650b%20Table%20of%20Lot%20Areas.pdf#page=1"
MV_RULE = "https://ecode360.com/30525375#:~:text=Marlborough%20Village%20District"
BASE_CONCEPTS = {
    "A-3": ("The base table allows a single-family dwelling by right. A qualifying conversion of an existing "
            "detached one-family to two-family is a special permit path, not permission to build a new two-family. "
            "Multifamily is not a base use. Check the separate overlay and the property's actual legal use.", USE_TABLE),
    "MV": ("The Village District table lists multifamily as a special-permit use. Section 650-34 also provides "
           "site plan review for applicable work, including projects otherwise permitted by right. Hotels and "
           "projects over 10,000 sq ft have City Council review. No project fit is established.", MV_RULE),
    "RB": ("Attachment 2 starts with an 8,000 sq ft minimum lot and adds 4,000 sq ft for each dwelling "
           "above two. This is the lot-area rule, not a unit count. Both use permission and site constraints apply.",
           DIMENSION_TABLE),
    "RC": ("Attachment 2 starts with a 10,000 sq ft minimum lot and adds 2,000 sq ft for each dwelling "
           "above three. This is the lot-area rule, not a unit count. Both use permission and site constraints apply.",
           DIMENSION_TABLE),
}


def first_pass(mapped_zone, map_review, *, premise, state_layer=None):
    layer = combined_overlay_check(map_review)
    if not layer:
        return None
    district = mapped_zone.get("district") if mapped_zone.get("source_url") == SOURCE else None
    if district != map_review["district"]:
        district = None
    reference = BASE_CONCEPTS.get(district)
    result = {
        "status": "zoning_concept_only" if district else "base_map_conflict" if map_review["state"] == "base_attribute_conflict" else "overlay_geography_only",
        "base_district": district, "map_url": SOURCE,
        "base_concept": {"summary": reference[0], "source_url": reference[1]} if reference else None,
        "conditional_paths": [], "geographic_overlay_check": layer,
        "geographic_layer_checks": [layer, *([state_layer] if state_layer else [])],
    }
    if district == "A-3":
        result["base_dimensions"] = {"summary": ("Attachment 2 lists a 12,500 sq ft minimum lot, 100 ft frontage, "
            "2½ stories and 30% maximum lot coverage in Residence A-3. Verify setbacks, applicable footnotes and legal lot status."),
            "source_url": DIMENSION_TABLE}
    decision = ames_decision(premise, map_review)
    if decision:
        result["marlborough_ames_decision"] = decision
    return result
