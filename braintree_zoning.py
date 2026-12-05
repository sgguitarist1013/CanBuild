"""Source-separated Braintree zoning, overlay rules and approved plan context."""
import math
import re

from shapely.ops import unary_union
from parcel_engine import requested_house_number, street_tokens

GIS = "https://services9.arcgis.com/wMoJraMZWuVPEmGK/arcgis/rest/services/"
SOURCE = GIS + "Zoning/FeatureServer/0"
PARCEL = GIS + "Parcels_View/FeatureServer/5"
MAP = "https://maps.braintreema.gov/search?collection=appAndMap"
CODE = "https://ecode360.com/14707492"
MCMOD = "https://ecode360.com/31299231"
FLOOD = "https://ecode360.com/31299226"
MUPUD = "https://ecode360.com/50101534"
PROJECT = "https://braintreema.gov/DocumentCenter/View/15669/ZOM---Stamped-DECISION#page=1"
BASE_CODES = set("ResA ResB ResC GBD HBD BWLD COMM OpenSpace Cluster1 Cluster2".split())
DISTRICTS = {
    "MBTA 1": ("Redline North", "25,000", 100, 4, 50, 30, 325),
    "MBTA 2": ("Redline South", "25,000", 100, 4, 50, 30, 325),
    "MBTA 3": ("Redline Village", "5,000", 50, 4, 50, 35, 150),
    "MBTA 4": ("Greenbush/Braintree-Weymouth Landing", "5,000", 50, 5, 60, 40, 150),
}
LAYERS = {
    "transit": (GIS + "MBTA_Overlay_Districts/FeatureServer/0", "LABEL", "Braintree multifamily overlay districts",
                {k: (f"{k} {v[0]}", "Check this Town subdistrict independently of base zoning and any other overlay.", MCMOD)
                 for k, v in DISTRICTS.items()}),
    "village": (GIS + "Village_Overlay_District/FeatureServer/0", "ZoneType", "Braintree Village Overlay map",
                {"Village Overlay": ("Village Overlay", "Check the Village Overlay standards separately from the State or Town multifamily overlays.", CODE)}),
    "planned": (GIS + "MUPUD_Overlay_District/FeatureServer/0", "LABEL", "Braintree planned development overlay",
                {"PUD": ("Mixed Use Planned Unit Development (MUPUD)", "Sections 135-612 and 135-617 distinguish multifamily use from project approval and special-permit conditions.", MUPUD)}),
    "watershed": (GIS + "WaterShed/FeatureServer/0", None, "Braintree watershed protection map",
                  {"mapped": ("Watershed Protection Overlay", "Check §135-609 and any existing exceptions for the specific use. This is not a floodplain map.", CODE)}),
    "billboard": (GIS + "Billboard_Overlay_District/FeatureServer/13", "NAME", "Braintree billboard overlay map",
                  {"Billboard District": ("Billboard District", "Check sign rules; this is not a housing overlay.", CODE)}),
}
PROJECT_MEMBERS = {
    ("2089 0 22", "F_785068_2905068"): "250 GRANITE ST",
    ("2039 0 6", "F_786033_2905273"): "131 LAKESIDE DR",
    ("2039 0 7", "F_785954_2905262"): "135 LAKESIDE DR",
}


def parcel_ids(parcel):
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    if (parcel.get("type") == "FEE" and lot == parcel.get("full_number")
            and re.fullmatch(r"\d{1,5} \d{1,4} \d{1,5}[A-Z]?", str(lot or ""))
            and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or ""))):
        return lot, loc


def same_civic(first, second):
    if not isinstance(first, str) or not isinstance(second, str):
        return False
    a, b = first.split(maxsplit=1), second.split(maxsplit=1)
    return bool(len(a) == len(b) == 2 and requested_house_number(first)
                and requested_house_number(first) == requested_house_number(second)
                and street_tokens(a[1]) == street_tokens(b[1]))


def empty_review():
    return {"source_url": SOURCE, "state": "unavailable", "district": None, "fee_matched": False, "layers": {}}


def _shares(rows, parcel, field, labels):
    if rows is None:
        return None
    groups = {}
    for attrs, geom, _ in rows:
        code = attrs.get(field) if field else "mapped"
        if not isinstance(code, str) or code not in labels:
            return None
        groups.setdefault(code, []).append(geom.intersection(parcel))
    return {code: unary_union(parts).area / parcel.area for code, parts in groups.items()}


def map_review(base, overlays, parcel):
    result = empty_review()
    result["fee_matched"] = True
    districts = _shares(base, parcel, "LAYER", BASE_CODES)
    if districts is not None:
        order = sorted(((share, code) for code, share in districts.items()), reverse=True)
        if order and order[0][0] >= .98 and not any(share >= .005 for share, _ in order[1:]):
            result.update(state="matched", district=order[0][1])
        else:
            result["state"] = "split_or_unmatched"
    result["layers"] = {k: _shares(overlays.get(k), parcel, field, labels)
                        for k, (_, field, _, labels) in LAYERS.items()}
    return result


def _layer(review, key):
    url, _, name, labels = LAYERS[key]
    values = (review.get("layers") or {}).get(key)
    matches = []
    ok = review.get("fee_matched") is True and isinstance(values, dict) and set(values) <= labels.keys()
    if ok:
        for code, share in sorted(values.items()):
            if type(share) not in (int, float) or not math.isfinite(share) or not 0 < share <= 1.000001:
                ok, matches = False, []
                break
            label, effect, link = labels[code]
            boundary = "most_or_all" if share >= .98 else "part" if share >= .02 else "boundary_or_sliver"
            matches.append({"name": label, "intersection": boundary, "effect": effect, "rule_url": link})
    return {"name": name, "source_url": url, "status": "mapped_intersections" if matches else
            ("none_in_this_layer" if ok else "unavailable"), "mapped_overlays": matches,
            "scope_note": "Checks this named Town map only. Confirm later changes and independent site restrictions."}


def first_pass(zone, review, state_layer, parcel):
    if review.get("source_url") != SOURCE:
        return None
    fee = review.get("fee_matched") is True
    district = zone.get("district") if (fee and zone.get("source_url") == SOURCE and review.get("state") == "matched"
                                        and zone.get("district") == review.get("district") and review.get("district") in BASE_CODES) else None
    layers = [_layer(review, key) for key in LAYERS]
    transit = layers[0]
    paths, references = [], []
    if len(transit["mapped_overlays"]) == 1 and transit["mapped_overlays"][0]["intersection"] == "most_or_all":
        code = next(iter(review["layers"]["transit"]))
        name, min_lot, frontage, floors, height, density, cap = DISTRICTS[code]
        paths.append({"name": f"{code} {name} multifamily screen", "status": "requires_review",
                      "summary": (f"Section 135-616 lists a {min_lot} sq ft minimum lot, {frontage} ft frontage, {floors} stories "
                                  f"and {height} ft, {density} units per acre, and a {cap}-unit per-lot standard. The Planning Board "
                                  "reviews site plans; separate use and dimensional rules apply to mixed-use or discretionary relief. "
                                  "These are ordinance standards, not this parcel's yield."),
                      "source_url": MCMOD})
        references.append({"title": "MCMOD floodplain review, not a clearance",
                           "summary": ("Under the June 2025 amendment, §135-608 floodplain standards for qualifying MCMOD work "
                                       "are reviewed with the site plan rather than through a separate floodplain special permit. "
                                       "The rule does not confirm this parcel's flood exposure or replace other environmental approvals."),
                           "source_url": FLOOD})
    ids = parcel_ids(parcel) if fee else None
    if ids in PROJECT_MEMBERS and same_civic(parcel.get("assessor_site_address"), PROJECT_MEMBERS[ids]):
        references.append({"title": "PB 25-02: approved three-parcel project",
                           "summary": ("The stamped May 2025 special permit and site plan decision approves a 325-dwelling plan for parts "
                                       "of a combined site at 250 Granite and 131 and 135 Lakeside. That is not the yield of this parcel "
                                       "alone. The decision is conditional, including plan endorsement and water/sewer permits; "
                                       "recording and construction status are not verified."),
                           "source_url": PROJECT})
    if state_layer and state_layer.get("status") == "mapped_intersections":
        state_layer = {**state_layer, "scope_note": ("State geography is checked separately from the Town subdistrict. Do not add "
                                                     "the two allowances or substitute State geometry for the Town boundary.")}
    return {"status": "zoning_concept_only" if district else "local_zoning_unverified",
            "base_district": district, "map_url": SOURCE, "base_concept": None, "conditional_paths": paths,
            "braintree_case_references": references, "geographic_overlay_check": transit,
            "geographic_layer_checks": layers + ([state_layer] if state_layer else [])}
