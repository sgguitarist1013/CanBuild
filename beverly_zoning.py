"""Beverly City map snapshot, separately checked from legal development capacity."""

import math
import re

from shapely.ops import unary_union

from parcel_engine import requested_house_number, street_tokens

GIS = "https://services1.arcgis.com/IVwtHDf2UjOF6PcX/arcgis/rest/services/Combined_gdb/FeatureServer"
SOURCE, OVERLAY, PARCEL = GIS + "/31", GIS + "/21", GIS + "/5"
MAP = "https://www.beverlyma.gov/182/City-Maps"
CODE = "https://ecode360.com/29283330"
DISTRICT_CODE = "https://ecode360.com/42813266"
ARTICLE_XX = "https://ecode360.com/46249000"
UPDATED = "2025-08-13"
BASE_CODES = set("BHD CC CC2 CG CN HD IG IR MOSR R10 R15 R22 R45 R6 R90 RHD RMD RSD WDR".split())
OVERLAYS = {
    "DPOD": ("Depot Parking Overlay District", "Check the use-specific parking standard; partial coverage does not establish a parking reduction.", CODE),
    "IROD": ("Restricted Industrial Overlay District", "Check the industrial overlay standards and special-permit path for the proposed use.", CODE),
    "LHD": ("Fish Flake Hill Local Historic District", "Check whether the work requires Historic District Commission review.", CODE),
    "MBTA": ("MBTA Communities Overlay District", "Article XX has different standards for RMD, RHD and CC/CC2. Base zoning, exact boundary and site fit are separate checks.", ARTICLE_XX),
    "MMU": ("Mandatory Mixed Use Overlay District", "Section 300-141 requires activated ground-floor use in qualifying mixed-use buildings; listed uses can still need a special permit.", ARTICLE_XX),
    "SGOD": ("Smart Growth Overlay District", "Check Article XIX eligibility and plan approval. This is separate from the MBTA overlay.", "https://ecode360.com/33132995"),
    "WPOD": ("Water Protection Overlay District", "Check the adopted water-protection restrictions; this does not verify floodplain or wetland status.", CODE),
}


def parcel_ids(parcel):
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    if (parcel.get("type") == "FEE" and lot == parcel.get("full_number")
            and re.fullmatch(r"\d{1,4}-\d{1,5}[A-Z]?", str(lot or ""))
            and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or ""))):
        return lot, loc


def same_civic(city, massgis):
    if not isinstance(city, str) or not isinstance(massgis, str):
        return False
    num = requested_house_number(city)
    return bool(num and num == requested_house_number(massgis)
                and city.split(maxsplit=1)[1:] and massgis.split(maxsplit=1)[1:]
                and street_tokens(city.split(maxsplit=1)[1]) == street_tokens(massgis.split(maxsplit=1)[1]))


def empty_review():
    return {"source_url": SOURCE, "state": "unavailable", "district": None,
            "fee_matched": False, "overlay_checked": False, "overlays": []}


def map_review(base_matches, overlay_matches, parcel):
    result = empty_review()
    result["fee_matched"] = True
    if base_matches is not None:
        groups = {}
        for attrs, geometry, _ in base_matches:
            code = attrs.get("ZONE_")
            if code not in BASE_CODES:
                groups = None
                break
            groups.setdefault(code, []).append(geometry.intersection(parcel))
        if groups is not None:
            by_share = sorted(((unary_union(gs).area / parcel.area, key) for key, gs in groups.items()), reverse=True)
            if by_share and by_share[0][0] >= .98 and not any(s >= .005 for s, _ in by_share[1:]):
                result.update(state="matched", district=by_share[0][1])
            else:
                result["state"] = "split_or_unmatched"
    if overlay_matches is None:
        return result
    groups = {}
    for attrs, geometry, _ in overlay_matches:
        category, kind, site = (attrs.get(x) for x in ("CATEGORY", "CLASSIFICATION", "NAME_SITE"))
        if category in OVERLAYS and kind == "LOCAL":
            groups.setdefault((category, OVERLAYS[category][0]), []).append(geometry.intersection(parcel))
        elif category == "NHL" and kind == "NATIONAL REGISTER" and isinstance(site, str) and re.fullmatch(r"[A-Za-z0-9 .&'()/\-]{1,100}", site.strip()):
            groups.setdefault((category, site.strip().title()), []).append(geometry.intersection(parcel))
        else:
            # An unknown hit cannot establish that the named overlay layer is clear.
            return result
    result["overlay_checked"] = True
    result["overlays"] = [
        {"code": category, "name": name, "share": unary_union(gs).area / parcel.area}
        for (category, name), gs in sorted(groups.items())
    ]
    return result


def first_pass(zone, review, state_layer=None):
    if not isinstance(review, dict) or review.get("source_url") != SOURCE:
        return None
    district = zone.get("district") if zone.get("source_url") == SOURCE and review.get("fee_matched") is True else None
    if district not in BASE_CODES or review.get("state") != "matched" or district != review.get("district"):
        district = None
    checked = review.get("fee_matched") is True and review.get("overlay_checked") is True
    local = {"name": "Beverly City zoning overlays", "status": "none_in_this_layer" if checked else "unavailable",
             "source_url": OVERLAY, "mapped_overlays": [],
             "scope_note": "The City map snapshot is dated August 2025. Other rules, floods, wetlands and later changes are not cleared."}
    historic = {"name": "Beverly City map: National Register districts", "status": local["status"],
                "source_url": OVERLAY, "mapped_overlays": [],
                "scope_note": "National Register mapping is not a local historic zoning designation."}
    result = {"status": "zoning_concept_only" if district else "local_zoning_unverified",
              "base_district": district, "map_url": SOURCE, "base_concept": None, "conditional_paths": [],
              "geographic_overlay_check": local, "geographic_layer_checks": [local, historic] + ([state_layer] if state_layer else [])}
    if district in {"RMD", "RHD"}:
        result["base_concept"] = {
            "summary": f"{district} is a multifamily district. Check the base use and dimensions separately from any MBTA overlay and project review.",
            "source_url": DISTRICT_CODE,
        }
    if checked:
        valid = []
        for row in review.get("overlays") or ():
            if not isinstance(row, dict):
                continue
            code, name, share = (row.get(x) for x in ("code", "name", "share"))
            if (not isinstance(name, str) or not name.strip() or len(name) > 100
                    or type(share) not in (int, float) or not math.isfinite(share) or not 0 < share <= 1.000001):
                continue
            boundary = "most_or_all" if share >= .98 else "part" if share >= .02 else "boundary_or_sliver"
            if code == "NHL":
                historic["mapped_overlays"].append({"name": name + " (National Register)", "intersection": boundary,
                    "effect": "Historic designation context only; this does not establish a local historic district.", "rule_url": MAP})
            elif code in OVERLAYS:
                label, effect, link = OVERLAYS[code]
                local["mapped_overlays"].append({"name": label, "intersection": boundary, "effect": effect, "rule_url": link})
                if code == "MBTA":
                    valid.append(share)
        if local["mapped_overlays"]:
            local["status"] = "mapped_intersections"
        if historic["mapped_overlays"]:
            historic["status"] = "mapped_intersections"
        if len(valid) == 1 and valid[0] >= .995 and district in {"RMD", "RHD"}:
            minimum, frontage, maximum, height, yards, subsection = (
                ("8,000", 65, 8, 35, "20/10/20", "B") if district == "RMD"
                else ("6,000", 50, 9, 40, "15/10/20", "C")
            )
            summary = (f"Section 300-140({subsection}) lists {minimum} sq ft minimum lot area, {frontage} ft minimum frontage, "
                       f"{height} ft maximum height, {yards} ft front/side/rear setbacks and an ordinance cap of {maximum} dwellings. ")
            if district == "RHD":
                summary += "Side setback increases to 15 ft above three stories. "
            result["beverly_overlay_dimensions"] = {
                "summary": summary + "This is a rule reference, not this parcel’s yield. Confirm actual dimensions, legal lot status and project review.",
                "source_url": ARTICLE_XX,
            }
    return result
