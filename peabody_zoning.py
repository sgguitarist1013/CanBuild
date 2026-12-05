"""Peabody's exact adopted multifamily parcel schedule and distinct State map."""
import re

MAP = "https://www.peabody-ma.gov/city%20clerk/Peabody_Zoning_Map_Final.pdf"
MINUTES = "https://www.peabody-ma.gov/archives/pdf_minutes/city_council/121224%20REG.%20MEETING%20MINS.pdf"
SCHEDULE = MINUTES + "#page=8"
CODE = MINUTES + "#page=3"
AFFORDABILITY = MINUTES + "#page=6"
STATE = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=321"

PATHS = {"229DDD": ("Dearborn", "DDD", 23), "229BR": ("Brooksby Village", "BR", 18)}
# Council motion P557-24, Section Four, not the earlier Section 6.17.2
# exhibit which drops the X at 0 Dearborn. LOC_ID verifies exact current controls.
PUBLISHED_IDENTITIES = {
    ("078-019", "F_793070_3016663"): ("229DDD", "7 DEARBORN RD"),
    ("089-010X", "F_793599_3015849"): ("229DDD", "0 DEARBORN RD"),
    ("027-005X", "F_798681_3026133"): ("229BR", "1 BROOKSBY VILLAGE DR"),
}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"[0-9]{3}-[0-9]{3}(?:-[0-9]{3})?[A-Z]?", str(lot or ""))
                and re.fullmatch(r"F_[0-9]{6}_[0-9]{7}", str(loc or "")))


def exact_fee(parcel):
    return (parcel.get("type") == "FEE" and parcel.get("parcel_number") == parcel.get("full_number")
            and parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))


def atlas_key(code, name):
    if code in PATHS and PATHS[code][0] == name:
        return code
    return None


def first_pass(p, state):
    if not exact_fee(p):
        return None
    refs = [{"title":"Peabody official zoning map, dated reference", "source_url":MAP,
             "summary":"The City map is labeled as amended through December 12, 2024. No current parcel-level base zoning, other overlays, or later amendments have been verified.",
             "links":[{"name":"City Assessors Office and map resources","url":"https://peabody-ma.gov/assessor.html"}]}]
    identity = (p["parcel_number"], p["loc_id"])
    named = PUBLISHED_IDENTITIES.get(identity)
    civic = " ".join(str(p.get("assessor_site_address") or "").upper().split())
    # Vacant parcels with a placeholder street number cannot be identified
    # uniquely from that number and street in the public address flow.
    code = named[0] if named and civic == named[1] and not civic.startswith("0 ") else None
    hits = (state or {}).get("mapped_overlays", [])
    material = [row for row in hits if row.get("intersection") != "boundary_or_sliver"]
    matched = bool(code and len(material) == 1 and material[0].get("district_key")==code
                   and material[0].get("intersection")=="most_or_all")
    if code or named or hits:
        statement = (
            f"The exact civic parcel matches the adopted {PATHS[code][0]} list and nearly all of the parcel is in the same State geography."
            if matched else
            "The exact civic parcel and adopted schedule are not independently confirmed by one near-full State subdistrict match. Whole-site standards are withheld."
            if named else
            "This parcel is not an exact verified match to a named parcel in Section Four. A geographic overlap or similar address is not enough. Whole-site standards are withheld."
        )
        refs.append({"title":"Council-adopted multifamily parcel schedule","source_url":SCHEDULE,
                     "summary":statement+" The older DDROD provision was deleted. Later subdivisions and amendments are not inferred.",
                     "links":[{"name":"April 2025 State compliance determination","url":STATE}]})
    if matched:
        name, base, density = PATHS[code]
        refs.append({"title":"Conditional standards: "+name,"source_url":CODE,
                     "summary":f"The adoption describes {base} as the underlying district for this route, not a fresh base-map verification. Section 6.17 allows qualifying multifamily by right with Planning Board site plan review. It lists 60,000 sq ft minimum lot area, 50 ft minimum frontage, 25/30/30 ft front/side/rear yards, and a 100 ft setback for multifamily from residential abutters. Maximums are 55 ft and 4 stories, 60% lot coverage, FAR 1.5, and {density} dwellings per acre. The published parking range is 1.5–1.75 spaces per dwelling. No buildable unit count is calculated.",
                     "links":[{"name":"Enacted section and written parcel list","url":SCHEDULE}]})
        refs.append({"title":"Separate §6.17.8 affordability check","source_url":AFFORDABILITY,
                     "summary":"The adopted rule starts at eight dwellings and generally sets aside 10% of constructed dwellings for households earning up to 80% of area median income, rounding fractional units down. Phasing cannot avoid the requirement. Verify later changes, floodplain, wetland and site design rules before underwriting."})
    return {"status":"local_zoning_unverified","base_district":None,"base_concept":None,
            "map_url":MAP,"conditional_paths":[],"peabody_references":refs,
            "geographic_layer_checks":[state] if state else []}
