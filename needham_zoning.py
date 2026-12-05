"""Needham's signed parcel scope without an inferred effective local zoning map."""

import re

TOWN_RESULTS = "https://needhamma.gov/5777/May-2026-Annual-Town-Meeting"
TOWN_MAPS = "https://www.needhamma.gov/1475/Planning-Maps"
WARRANT = "https://needhamma.gov/DocumentCenter/View/61816/2026-Annual-Town-Meeting-Warrant-Book-?bidId="
AG_LOOKUP = "https://massago.hylandcloud.com/231publicaccess/MLU.html"
AG_APPROVAL = ("https://massago.hylandcloud.com/231publicaccess/api/Document/"
               "AZtM2MuymL%C3%89g1%C3%89DekjfaCFwHMVHHYVeilKEQ5ChaNhvAybEj2wt8jK9lGbpdAs%C3%89r35Vi8XESUgpNNvaUmm%C3%81F6Lc%3D/")


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"199\d{13}", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


def exact_amendment(parcel):
    lot = "1990470000100000"
    if (parcel.get("type"), parcel.get("parcel_number"), parcel.get("full_number"),
            parcel.get("loc_id")) != ("FEE", lot, lot, "F_728106_2927152"):
        return None
    civic = " ".join(str(parcel.get("assessor_site_address") or "").upper().split())
    if civic != "888 GREAT PLAIN AVE":
        return None
    return {
        "title": "Needham approved map changes: Articles 38 and 39",
        "summary": ("The approved maps move the land described as Assessor Map 47, Parcel 1 from "
                    "Single Residence B into Center Business and add that same land to the Needham Center Overlay. "
                    "The overlay subdistrict and current effective maps are not verified."),
        "source_url": f"{WARRANT}#page=63",
        "vote_url": TOWN_RESULTS,
        "approval_case": "12390",
        "approval_date": "2026-10-21",
        "approval_url": AG_APPROVAL,
        "approval_lookup_url": AG_LOOKUP,
        "approval_summary": ("The Attorney General signed approval on October 21, 2026. "
                             "Required Town posting or publication was not independently verified."),
        "effective_status": "posting_or_publication_unverified",
        "review_reference": {
            "title": "Article 40: mixed-use special permit",
            "summary": ("If in effect and applicable, §4.4.12 lets the Planning Board consider a special permit "
                        "to reduce an eligible §3.8.3.2 mixed-use building's side or rear setback adjoining "
                        "residential zoning to 20 feet, with landscaping under §4.4.8.5. "
                        "This is not an automatic setback, a project approval, or a unit estimate."),
            "source_url": f"{WARRANT}#page=65",
        },
    }


def first_pass(parcel, state_layer):
    local = {"name": "Needham local zoning overlays", "status": "unavailable", "mapped_overlays": [],
             "source_url": TOWN_MAPS, "scope_note": "The Town-wide current map and other local overlays are not verified."}
    screen = {"status": "local_zoning_unverified", "base_district": None, "map_url": None,
              "base_concept": None, "conditional_paths": [], "geographic_overlay_check": local,
              "geographic_layer_checks": [local] + ([state_layer] if state_layer else [])}
    if order := exact_amendment(parcel):
        screen["needham_amendment"] = order
    return screen
