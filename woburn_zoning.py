"""Parcel-matched Woburn City GIS and separately sourced ordinance paths."""

import math
import re

from shapely.ops import unary_union
from parcel_engine import clean

GIS = "https://services1.arcgis.com/ePzCWD2awZlZQ5jd/arcgis/rest/services/"
SOURCE = GIS + "Zoning_Base/FeatureServer/0"
OVERLAY = GIS + "Zoning_Overlay_Districts/FeatureServer/0"
GROUND = GIS + "Groundwater_Protection_District/FeatureServer/0"
PARCEL = GIS + "Parcels_with_CAMA/FeatureServer/0"
CODE = "https://woburnma.gov/government/city-clerk/ordinances/zoning-code/"
WEBGIS = "https://woburnma.maps.arcgis.com/apps/instant/lookup/index.html?appid=0a7537251ed14ec3a877a9037fbb402d"
DOCS = "https://woburnma.gov/wp-content/uploads/2017/06/"
SECTION34 = DOCS + "Section-34-Non-Age-Restricted-Multi-Family-Overly-District-MBTAOD.pdf"
GROUND_CODE = DOCS + "Section-15-Groundwater-Protection-District-1.pdf"
SIGNED_MAP = DOCS + "FY25-WZM-MBTAOD_Mayor-10-17-2024.pdf"
SIGNED_TBROD = DOCS + "FY26-WZO-Section-28-TBOD-to-TBROD-2026-05-07.pdf#page=3"
STATE_LETTER = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=486"
STATE_CONDITIONS = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=487"
ATLANTIC_PROJECT = "https://www.mass.gov/doc/secretarys-report-presented-to-the-massdot-board-on-december-2-2026/download#page=4"
BASE_CODES = set("OS R-2 I-G B-H R-1 O-P R-3 B-N S-I B-I I-P R-4 B-D S-2 O-P93 I-P2".split())
OVERLAYS = {
    "CWCOD": ("Commerce Way Corridor Overlay District", "Check Section 23 use and review requirements; do not combine standards across overlays.", CODE),
    "IOD": ("Intergenerational Overlay District", "Check Section 22 eligibility and project review.", CODE),
    "LBOD": ("Life Sciences and Business Overlay District", "Check Section 33 eligible uses and approvals before underwriting reuse.", CODE),
    "MBTAOD": ("MBTA Non-Age Restricted Multi-Family Overlay District", "Section 34 describes a by-right use path for qualifying multifamily projects; site plan review and site restrictions remain.", SECTION34),
    "ROD": ("Railway Overlay District", "Check Section 31 for separate eligibility and review.", CODE),
    "SGOD-WM": ("Woburn Mall Smart Growth Overlay District", "Check the Chapter 40R and Section 30 standards. This is not a second Section 34 allowance.", CODE),
    "SOD": ("Solar Overlay District", "Check Section 26; this is not a housing overlay.", CODE),
    "TBOD": ("Technology and Business/Residential Mixed Use Overlay District", "The City GIS still uses TBOD. The May 2026 ordinance renamed it TBROD and added a special-permit path for certain age-restricted ownership housing. No approved unit count is inferred.", SIGNED_TBROD),
    "TOD": ("Mishawum Station Transit-Oriented Development Overlay District", "Check Section 21. The State compliance letter includes this existing district; it is not a separate Section 34 entitlement.", CODE),
    "UMS": ("Upper Main Street Overlay District", "Check Section 25 use and project standards.", CODE),
    "WLBGOD": ("Woburn Loop Bikeway-Greenway Overlay District", "Check Section 20 and any independent site constraints.", CODE),
}
GROUND_LABELS = {z: (f"Groundwater protection zone {z}", "Check Section 15 use and activity restrictions; not a flood, wetland or cleanup clearance.", GROUND_CODE) for z in ("2", "3")}
SIGNED_PARCELS = set("100107 050101 090202 050110 040708 040707 040701 040706 040501 040705".split())


def parcel_ids(parcel):
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    if (parcel.get("type") == "FEE" and lot == parcel.get("full_number")
            and re.fullmatch(r"\d{6}", str(lot or ""))
            and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or ""))):
        return lot, loc


def empty_review():
    return {"source_url": SOURCE, "state": "unavailable", "district": None,
            "fee_matched": False, "overlays": None, "groundwater": None}


def _shares(rows, parcel, field, labels):
    if rows is None:
        return None
    groups = {}
    for attrs, geom, _ in rows:
        code = attrs.get(field)
        if not isinstance(code, str) or code not in labels:
            return None
        groups.setdefault(code, []).append(geom.intersection(parcel))
    return {code: unary_union(parts).area / parcel.area for code, parts in groups.items()}


def map_review(base, overlays, ground, parcel):
    result = empty_review()
    result["fee_matched"] = True
    districts = _shares(base, parcel, "ZoningAnno", BASE_CODES)
    if districts is not None:
        order = sorted(((share, code) for code, share in districts.items()), reverse=True)
        if order and order[0][0] >= .98 and not any(share >= .005 for share, _ in order[1:]):
            result.update(state="matched", district=order[0][1])
        else:
            result["state"] = "split_or_unmatched"
    result["overlays"] = _shares(overlays, parcel, "ZoningAnno", OVERLAYS)
    result["groundwater"] = _shares(ground, parcel, "zone", GROUND_LABELS)
    return result


def _layer(review, key, name, url, labels, scope):
    values = review.get(key)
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
            ("none_in_this_layer" if ok else "unavailable"), "mapped_overlays": matches, "scope_note": scope}


def first_pass(zone, review, state_layer, parcel):
    if review.get("source_url") != SOURCE:
        return None
    fee = review.get("fee_matched") is True
    district = zone.get("district") if (fee and zone.get("source_url") == SOURCE and review.get("state") == "matched"
                                        and zone.get("district") == review.get("district") and review.get("district") in BASE_CODES) else None
    local = _layer(review, "overlays", "Woburn City zoning overlays", OVERLAY, OVERLAYS,
                   "These are the named City map layers. Verify later changes and independent environmental restrictions.")
    groundwater = _layer(review, "groundwater", "Woburn groundwater protection map", GROUND, GROUND_LABELS,
                         "Checks the City groundwater polygons only; it is not a floodplain or environmental clearance.")
    paths, cases = [], []
    ids = parcel_ids(parcel) if fee else None
    if (ids and ids[0] in SIGNED_PARCELS and any(x["name"] == OVERLAYS["MBTAOD"][0] and x["intersection"] == "most_or_all"
                                                for x in local["mapped_overlays"])):
        paths.append({"name": "Section 34 multifamily review", "status": "requires_review",
                      "summary": ("The signed map amendment lists this parcel. Section 34 allows eligible multifamily as of right, "
                                  "with Planning Board site plan review for buildings with three or more units, and lists 1.5 off-street "
                                  "spaces per dwelling. Check Section 6 dimensions, exact boundaries and site restrictions; no yield inferred."),
                      "source_url": SIGNED_MAP})
        cases.append({"title": "Section 34 inclusionary standard",
                      "summary": ("For projects of 10 or more dwellings, the October 2026 State determination supports the ordinance fallback "
                                  "of 15% deed-restricted affordable units at up to 80% of area median income. Section 34.7 lists 20% "
                                  "before the written feasibility fallback. This is not the standard for the Mall, TOD or TBROD paths."),
                      "source_url": STATE_LETTER})
    if fee and any(x["name"] == OVERLAYS["TBOD"][0] and x["intersection"] == "most_or_all"
                   for x in local["mapped_overlays"]):
        paths.append({"name": "TBROD age-restricted ownership option", "status": "requires_review",
                      "summary": ("The amended Section 28 special-permit path lists 1.5 spaces per unit and at least 12% affordable "
                                  "for the age-restricted ownership category, below 80% of area median income for at least 30 years. "
                                  "This is separate from Section 34 and does not establish a parcel yield or granted permit."),
                      "source_url": SIGNED_TBROD})
    if ids and ids[1] in {"F_752384_3015023", "F_752205_3015300"}:
        cases.append({"title": "Public parcel excluded from modeled capacity",
                      "summary": "The State compliance letter excluded this public parcel from its capacity model. A mapped overlay does not establish development availability.",
                      "source_url": STATE_LETTER})
    if ids == ("100107", "F_752185_3013960") and clean(parcel.get("assessor_site_address")) == "100 ATLANTIC AVE":
        cases += [
            {"title": "Anderson RTC: State model limited to six acres",
             "summary": ("The State counted only the six acres made available through procurement, conditional on a transfer primarily "
                         "for qualifying private multifamily. The letter also identifies Industri-Plex remediation constraints. "
                         "This is not a whole-parcel capacity or a cleanup clearance."),
             "source_url": STATE_CONDITIONS},
            {"title": "Anderson RTC: negotiations, not final approval",
             "summary": ("MassDOT reported on December 2 that Massport authorized term-sheet negotiations on November 19. "
                         "The 595 rentals and about 10,000 sq ft of retail are the developer's proposal; it still requires further "
                         "board authorization. No transfer, project permit or zoning yield is established."),
             "source_url": ATLANTIC_PROJECT},
        ]
    if state_layer and state_layer.get("status") == "mapped_intersections":
        state_layer = {**state_layer, "scope_note": (
            "The State compliance map includes several separately governed City districts. These map hits do not add development rights "
            "or establish control of public land, site remediation or parcel capacity.")}
    return {"status": "zoning_concept_only" if district else "local_zoning_unverified",
            "base_district": district, "map_url": SOURCE, "base_concept": None, "conditional_paths": paths,
            "woburn_case_references": cases, "geographic_overlay_check": local,
            "geographic_layer_checks": [local, groundwater] + ([state_layer] if state_layer else [])}
