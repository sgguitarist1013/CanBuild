"""Fall River City maps, ordinance checks, and distinct incentive geography."""

import math
import re

from shapely.ops import unary_union

GIS = "https://gishost.cdmsmithgis.com/cdmsmithgis/rest/services/FallRiverMA_Ops_Layers/MapServer"
SOURCE, OVERLAY, INCENTIVE, PARCEL = (f"{GIS}/{i}" for i in (13, 0, 12, 9))
CODE = "https://ecode360.com/29930807"
WTOD = "https://ecode360.com/32983223"
ARTS = "https://ecode360.com/29930947"
STATE_LETTER = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=116"
HD_CODE = "https://ecode360.com/29931141"
HD_VOTE = ("https://cms2.revize.com/revize/fallriver/City%20Council%20Agendas/Minutes/"
           "2026/6-23-26%20-%20City%20Council.pdf#page=7")
BASE_CODES = set("A-2 B-L B-N CBD CMD G M MBD MD OS R-4 R-8 R-30 R-80 S WR WTOD".split()) | {"INDUSTRIAL PARK"}
OVERLAYS = {
    "AOD": ("Arts Overlay District", "Section 86-376 limits residential first-floor frontage on specified parts of North and South Main streets. Verify frontage before applying that rule to a particular lot.", ARTS),
    "RDOD": ("Research and Development Overlay District", "Check allowed uses and review for this overlay separately.", "https://ecode360.com/29930967"),
    "WWD": ("Watershed and Water Supply Protection District", "Check water-supply protections separately from wetlands and floodplain.", "https://ecode360.com/29930878"),
    "KPMOD": ("King Philip Mills Overlay District", "Check the separate conversion and project standards in §86-178.", "https://ecode360.com/32983223"),
}


def parcel_ids(parcel):
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    if (parcel.get("type") == "FEE" and lot == parcel.get("full_number")
            and re.fullmatch(r"[A-Z]-\d{1,3}-\d{1,5}[A-Z]?", str(lot or ""))
            and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or ""))):
        return lot, loc


def empty_review():
    return {"source_url": SOURCE, "state": "unavailable", "district": None,
            "fee_matched": False, "overlays": None, "incentives": None}


def shares(rows, parcel, field, allowed):
    if rows is None:
        return None
    groups = {}
    for attrs, geom, _ in rows:
        code = attrs.get(field)
        if code not in allowed:
            return None
        groups.setdefault(code, []).append(geom.intersection(parcel))
    return {code: unary_union(geometries).area / parcel.area for code, geometries in groups.items()}


def map_review(base, overlays, incentives, parcel):
    result = empty_review()
    result["fee_matched"] = True
    districts = shares(base, parcel, "Text_", BASE_CODES)
    if districts is not None:
        ordered = sorted(((share, code) for code, share in districts.items()), reverse=True)
        if ordered and ordered[0][0] >= .98 and not any(share >= .005 for share, _ in ordered[1:]):
            result.update(state="matched", district=ordered[0][1])
        else:
            result["state"] = "split_or_unmatched"
    result["overlays"] = shares(overlays, parcel, "RefName", OVERLAYS)
    result["incentives"] = shares(incentives, parcel, "HD_ZONE", {"HD 1", "HD 3"})
    return result


def _layer(review, key, name, url, scope, labels, *, reference=False):
    rows = review.get(key)
    items = []
    checked = review.get("fee_matched") is True and isinstance(rows, dict) and set(rows) <= labels.keys()
    if checked:
        for code, share in sorted(rows.items()):
            if type(share) not in (float, int) or not math.isfinite(share) or not 0 < share <= 1.000001:
                checked, items = False, []
                break
            label, effect, rule = labels[code]
            kind = "most_or_all" if share >= .98 else "part" if share >= .02 else "boundary_or_sliver"
            items.append({"name": label, "intersection": kind, "effect": effect, "rule_url": rule})
    return {"name": name, "source_url": url, "status": "mapped_intersections" if items else
            ("none_in_this_layer" if checked and not reference else "unavailable"),
            "mapped_overlays": items, "scope_note": scope}


def first_pass(zone, review, state_layer):
    if review.get("source_url") != SOURCE:
        return None
    district = zone.get("district") if (zone.get("source_url") == SOURCE
        and review.get("fee_matched") is True and review.get("state") == "matched"
        and zone.get("district") == review.get("district") and review.get("district") in BASE_CODES) else None
    local = _layer(review, "overlays", "Fall River City zoning overlays", OVERLAY,
                   "Checks the named City polygons only; other overlays and later amendments are not verified.", OVERLAYS)
    hd = _layer(review, "incentives", "Fall River housing incentive map reference", INCENTIVE,
                "This layer is not a determination of current incentive eligibility.",
                {code: (f"{code} housing incentive map reference", "Separate from zoning density. Project certification and any award require separate approvals.", HD_CODE)
                 for code in ("HD 1", "HD 3")}, reference=True)
    paths = []
    concept = None
    if district == "WTOD":
        concept = {"summary": "Section 86-175 lists a height limit of six stories or 80 ft, whichever is greater. Residential parking is 1.5 spaces per unit below 50 units and 1.25 at 50 or more. Check use, coastal and wetlands rules separately. These standards do not establish a parcel yield.", "source_url": WTOD}
        paths.append({"name": "Discretionary height option", "status": "requires_review",
                      "summary": "The Zoning Board may consider up to 12 stories or 150 ft by special permit.", "source_url": WTOD})
    if district == "S":
        concept = {"summary": "The City GIS labels this parcel S. Confirm the governing use and dimensional tables before applying standards; the map code alone does not establish development rights.", "source_url": SOURCE}
    if district == "WTOD" and state_layer and any(
            row.get("name") in {"WTOD", "Waterfront & Transit Oriented Development"}
            for row in state_layer.get("mapped_overlays", [])) and any(
            item["name"] == OVERLAYS["AOD"][0] for item in local["mapped_overlays"]):
        state_layer = dict(state_layer)
        state_layer["scope_note"] = ("The State compliance letter excludes WTOD land that overlaps the Arts Overlay from its modeled Section 3A capacity because of ground-floor nonresidential requirements. The State map hit is not a second entitlement.")
        state_layer["mapped_overlays"] = [
            {**row, "effect": "The compliance letter excludes WTOD land in the Arts Overlay from its modeled Section 3A capacity. Verify the ground-floor use rule and exact boundary; no parcel unit count is established.",
             "rule_url": STATE_LETTER} if row.get("name") in {"WTOD", "Waterfront & Transit Oriented Development"} else row
            for row in state_layer["mapped_overlays"]
        ]
    return {"status": "zoning_concept_only" if district else "local_zoning_unverified",
            "base_district": district, "map_url": SOURCE, "base_concept": concept, "conditional_paths": paths,
            "fall_river_hd_amendment": {"summary": "The City Council approved submitting an HD 1 boundary expansion on June 23, 2026; the mayor approved it June 25. Final State approval and reflection in this map are unverified.", "source_url": HD_VOTE},
            "geographic_overlay_check": local,
            "geographic_layer_checks": [local, hd] + ([state_layer] if state_layer else [])}
