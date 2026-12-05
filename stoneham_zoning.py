"""Stoneham parcel-scoped references, with no municipal base boundary inference."""
import re

MAP = "https://www.stoneham-ma.gov/DocumentCenter/View/2045/Official--Zoning-Map-accepted-May-1-2023"
CODE = "https://www.stoneham-ma.gov/DocumentCenter/View/1223/Ch15-Zoning-Part-1"
MINUTES = "https://www.stoneham-ma.gov/DocumentCenter/View/12129/May-4-2026#page=102"
LETTER = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=399"
AFFORDABLE = "https://www.stoneham-ma.gov/DocumentCenter/View/1225/Ch15-Zoning-Part-3#page=65"
ACTION_PLAN = "https://www.mass.gov/doc/submitted-section-3a-action-plans/download#page=710"
FALLON_HISTORY = "https://www.stoneham-ma.gov/DocumentCenter/View/1104/October-01-2012#page=23"

FALLON = "Fallon Road Mixed Use District"
NORTH_MAIN = "North Main Mixed Use Residential Overlay District"
PATHS = {
    "284Fallon_MUD": (FALLON, CODE + "#page=42",
        "Fallon Road is a local base district, not an overlay. Town §4.13.3 lists multifamily and mixed-use housing as separate options with Select Board site plan approval."),
    "284NoMain_MUROD": (NORTH_MAIN, CODE + "#page=64",
        "Town §4.24 is an overlay on Highway Business land directly abutting the east side of Main Street between Elm and Collincote. It lists multifamily and mixed-use housing subject to Select Board site plan review."),
}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"284_\d{1,3}_\d{1,5}[A-Z]{0,2}", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


def exact_fee(parcel):
    return (parcel.get("type") == "FEE" and parcel.get("parcel_number") == parcel.get("full_number")
            and parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))


def first_pass(parcel, state):
    refs = [
        {"title": "October 2024 Town zoning map",
         "summary": "The map itself is dated October 21, 2024, despite the link’s older May 2023 label. This is a map reference, not a verified parcel-level base district or a complete overlay check.",
         "source_url": MAP},
        {"title": "2026 replacement zoning and map did not pass",
         "summary": "The May 4, 2026 Town Meeting indefinitely postponed Article 17. The proposed replacement map and renumbered bylaw sections are not applied.",
         "source_url": MINUTES},
    ]
    key = (parcel.get("parcel_number"), parcel.get("loc_id"),
           " ".join(str(parcel.get("assessor_site_address") or "").upper().split()))
    if key == ("284_26_2", "F_760887_2995636", "200 FALLON RD"):
        refs.append({
            "title": "200 Fallon Road: earlier overlay and later district are not the same rule",
            "summary": "The October 2012 published minutes identify land at this address in the former Fallon residential overlay article. The Town subsequently removed that overlay and created the Fallon Road Mixed Use District in 2022. This history is not proof of the current parcel boundary or approval.",
            "source_url": FALLON_HISTORY,
            "links": [{"name": "Town’s State filing describing the 2022 change", "url": ACTION_PLAN}],
        })
    hits = (state or {}).get("mapped_overlays", [])
    # Multiple State hits are shown separately, never used to stack standards.
    for hit in hits if len(hits) == 1 else []:
        # Partial and adjacent parcels receive the mapped overlap but not assumptions.
        if hit["intersection"] != "most_or_all":
            continue
        if hit["name"] == FALLON:
            refs.append({"title": "Fallon Road checks before underwriting",
                         "summary": "The published Town §4.13.6 lists 1.7 parking spaces per dwelling and conditional height treatment for one parking level below eligible uses. Check applicable parking rules, access and site plan before using this in a pro forma.",
                         "source_url": CODE + "#page=43",
                         "links": [{"name": "State compliance determination", "url": LETTER}]})
        elif hit["name"] == NORTH_MAIN:
            refs.append({"title": "North Main checks before underwriting",
                         "summary": "A State map match does not verify Highway Business zoning or qualifying east-side frontage. Published §4.24.3 refers projects of eight or more dwellings to §6.12 inclusionary housing. Treat this threshold as a rule to check, not a unit cap or approval.",
                         "source_url": CODE + "#page=64",
                         "links": [{"name": "Published Town inclusionary provisions", "url": AFFORDABLE},
                                   {"name": "State compliance determination", "url": LETTER}]})
    return {"status": "local_zoning_unverified", "base_district": None, "base_concept": None,
            "map_url": MAP, "conditional_paths": [], "stoneham_references": refs,
            "geographic_layer_checks": [state] if state else []}
