"""Wellesley Town GIS base and overlay checks kept separate from project approval."""
from collections import defaultdict
from math import isfinite
import re

from shapely.ops import unary_union

SERVICE = "https://services6.arcgis.com/f6G5SbcwuEVmR1CW/ArcGIS/rest/services/Open_Data_Layers/FeatureServer"
SOURCE, OVERLAY_SOURCE, PARCEL_SOURCE = (SERVICE + f"/{n}" for n in (26, 25, 13))
CODE = "https://wellesleyma.gov/281/Zoning-Bylaws"
DOC = "https://wellesleyma.gov/DocumentCenter/View/"
RIO_NOTICE = "https://www.wellesleyma.gov/DocumentCenter/View/54352/October-13-2026-Notice-of-Publication-ATM-2026-Article-32-Zoning-Bylaw-Amendment"
MAP_EDIT_DATE = "2026-11-10"

BASE = {"Ad/P", "Bus", "Bus A", "Con", "Ed", "Ed A", "Ed B", "GR", "Ind", "Ind A",
        "LFVCD", "Lt A", "Lt B", "Lt R", "MR", "SR10", "SR15", "SR20", "SR30", "SR40",
        "SRA", "T", "TH", "WSCD"}
RIO = "Residential Incentive Overlay District"
WATER = "Water Supply Protection District"
OTHER_OVERLAYS = {
    "Historic District", "Commercial Recreation Overlay District", "Large-Scale Solar Overlay District",
    "Linden Street Corridor Overlay District", "Wellesley Park Smart Growth Overlay District",
}
OVERLAYS = OTHER_OVERLAYS | {RIO, WATER}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"[0-9]{1,4}-[0-9]{1,5}[A-Z]?", str(lot or ""))
                and re.fullmatch(r"F_[0-9]{6}_[0-9]{7}", str(loc or "")))


def map_review(base_pairs, overlay_pairs, parcel):
    """Each layer fails closed independently; duplicates do not increase coverage."""
    if not parcel.is_valid or not isfinite(parcel.area) or parcel.area <= 0:
        base_pairs = overlay_pairs = None

    def measure(pairs, accepted, *, keep_boundary):
        if pairs is None:
            return None
        areas = defaultdict(list)
        for label, polygon in pairs:
            if polygon.is_empty or not polygon.is_valid:
                return None
            # Even slightly disjoint rows from the same query must not be counted.
            if not polygon.intersects(parcel):
                continue
            g = polygon.intersection(parcel)
            if not keep_boundary and g.area <= max(1, .001 * parcel.area):
                continue
            if not isinstance(label, str) or label not in accepted:
                return None
            areas[label].append(g)
        return {label: unary_union(parts).area / parcel.area for label, parts in areas.items()}

    base = measure(base_pairs, BASE, keep_boundary=False)
    overlays = measure(overlay_pairs, OVERLAYS, keep_boundary=True)
    winners = [code for code, portion in (base or {}).items() if portion >= .98]
    district = winners[0] if len(winners) == 1 and all(code in winners or part <= .01
                                                        for code, part in base.items()) else None
    mapped = [
        {"name": name, "coverage_pct_approx": round(portion * 100, 2),
         "intersection": "most_or_all" if portion >= .98 else "part" if portion > .02 else "boundary_or_sliver"}
        for name, portion in sorted((overlays or {}).items())
    ]
    return {"source_url": SOURCE, "district": district,
            "state": "matched" if district else "split_or_incomplete" if base is not None else "unavailable",
            "overlays": mapped, "overlay_source_url": OVERLAY_SOURCE,
            "overlay_status": "unavailable" if overlays is None else "mapped_intersections" if mapped else "none_in_this_layer"}


# Only clean, exact FEE examples; a condo unit, address range, or unverified lot
# must not inherit an exception shown for a parent project in the Town notice.
RIO_EXACT = {
    ("149-2", "F_710022_2933397"): "140 WESTON ROAD",
    ("15-2", "F_724972_2940011"): "192 WORCESTER STREET",
    ("15-3", "F_724874_2939994"): "194 WORCESTER STREET",
    ("15-6", "F_724956_2939827"): "150 CEDAR STREET",
}


def rio_amendment(parcel, mapped):
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    if (not parcel_ids(lot, loc) or parcel.get("type") != "FEE" or lot != parcel.get("full_number")
            or RIO_EXACT.get((lot, loc)) != " ".join(str(parcel.get("assessor_site_address") or "").upper().split())
            or not any(r["name"] == RIO and r["intersection"] in {"most_or_all", "part"} for r in mapped)):
        return None
    return {
        "title": "Published 2026 Residential Incentive Overlay amendment",
        "summary": ("Article 32 amended §3.2.B. The published notice names this property in an exception to the "
                    "restriction on applying the Residential Incentive Overlay over districts established under §1.2. "
                    "The exception does not grant a special permit or override water protection and other review."),
        "source_url": RIO_NOTICE,
    }


SINGLE = ("Section 2.1 lists a one-unit dwelling as a permitted use. An accessory dwelling follows its own rules. "
          "Neither implies a second principal dwelling, a lawful existing unit count, or site fit.", DOC + "587#page=1")
BASE_RULES = {
    **{code: SINGLE for code in ("SR10", "SR15", "SR20", "SR30", "SR40")},
    "GR": ("Section 2.2 lists a two-unit dwelling or duplex and separately regulates townhouses of three or more. "
           "Check the project category, dimensional requirements and review before relying on those uses.", DOC + "590#page=1"),
    "Bus": ("Section 2.10 lists apartment houses and residences for more than two families as base uses. "
            "Verify applicable project review, dimensions, inclusionary rules and overlay requirements before "
            "using a density or site-fit number.", DOC + "602#page=1"),
    "LFVCD": ("Section 2.11 lists the Lower Falls Village Commercial District's uses and separate project standards. "
              "Check special permits and the Town's inclusionary rules separately rather than assuming residential yield.", DOC + "593#page=1"),
}
OVERLAY_RULES = {
    RIO: ("Section 3.2 offers a special-permit path for qualifying residential projects. Confirm the published 2026 "
          "amendment, eligibility, the applicable standards and any other mapped restrictions.", DOC + "552#page=1"),
    WATER: ("Section 3.8 restricts certain uses and addresses drainage and groundwater protection. "
            "Check the proposal, the applicable boundaries and any review before assuming a development plan fits.", DOC + "551#page=1"),
    "Linden Street Corridor Overlay District": ("Section 3.3 has separate use, design and review requirements. "
                                              "Check the applicable corridor rules and the project scope.", DOC + "553#page=1"),
    "Wellesley Park Smart Growth Overlay District": ("Section 3.6.1 provides a separate Chapter 40R project path. "
                                                    "Check plan approval, dimensional and affordability requirements.", DOC + "18062#page=1"),
}


def first_pass(mapped_zone, review, *, premise, state_layer=None):
    if (review.get("source_url"), review.get("overlay_source_url")) != (SOURCE, OVERLAY_SOURCE):
        return None
    district = mapped_zone.get("district") if mapped_zone.get("source_url") == SOURCE else None
    if district != review["district"]:
        district = None
    mapped = []
    for hit in review["overlays"]:
        item = dict(hit)
        if rule := OVERLAY_RULES.get(hit["name"]):
            if hit["intersection"] != "boundary_or_sliver":
                item.update(effect=rule[0], rule_url=rule[1])
        mapped.append(item)
    scope = ("This Town layer does not establish floodplain clearance or cover every applicable rule. "
             "A boundary touch or small overlap does not establish that an overlay applies to the project.")
    if review["state"] == "split_or_incomplete":
        scope += " The base layer did not establish one district for this whole parcel."
    layer = {"name": "Wellesley Town zoning overlay map", "source_url": OVERLAY_SOURCE,
             "status": review["overlay_status"], "mapped_overlays": mapped, "scope_note": scope}
    result = {"status": "zoning_concept_only" if district else "overlay_geography_only", "base_district": district,
              "map_url": SOURCE, "base_concept": None, "conditional_paths": [], "geographic_overlay_check": layer,
              "geographic_layer_checks": [layer, *([state_layer] if state_layer else [])]}
    if base := BASE_RULES.get(district):
        result["base_concept"] = {"summary": base[0], "source_url": base[1]}
    if district == "GR":
        result["base_dimensions"] = {"summary": (
            "For townhouses of three or more, §2.2's conventional category starts at 21,000 sq ft of lot area "
            "and 7,000 sq ft of lot per unit. Categories with qualifying assisted units have different standards. "
            "This is not the duplex rule, an approval, or an estimated unit count."), "source_url": DOC + "590#page=1"}
    if amendment := rio_amendment(premise, mapped):
        result["wellesley_rio_amendment"] = amendment
    return result
