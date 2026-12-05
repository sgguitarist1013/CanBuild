"""Marblehead exact civic parcels, independent State geography, and adopted §200-43."""
import re

from parcel_engine import street_tokens

BASE = "https://marbleheadma.gov/wp-content/uploads/2025/05/marblehead_zoning_map_0-compressed.pdf"
MAP = "https://marbleheadma.gov/wp-content/uploads/2026/02/3A-Multifamily-Overlay-District-Map-February-11-2026.pdf"
TEXT = "https://marbleheadma.gov/wp-content/uploads/2026/02/2026-02-26-Annual-Town-Meeting-Warrant.pdf"
AG = "https://massago.hylandcloud.com/231publicaccess/api/Document/Ab5V1Atwdq1y%C3%81aWIz5C1x9fFft2KIO5SMLX5s%C3%89Jbg9u31Q94lBqKtiGLUVCaBON7M45Gcl70KuvxYmDOYU27hM4%3D/"
STATE = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=233"
PROJECT = "https://marbleheadma.gov/wp-content/uploads/2026/11/09-Signed-Application-11-12.pdf"
PROJECT_SITE = "https://marbleheadma.gov/wp-content/uploads/2026/11/01-Site-Plans.pdf#page=1"
PROJECT_SCOPE = "https://marbleheadma.gov/wp-content/uploads/2026/11/02-Stormwater-Report.pdf#page=5"
PROJECT_AGENDA = "https://marbleheadma.gov/event/marblehead-planning-board-meeting-10/"

DISTRICTS = {
    "168_MCMOD_1": ("MCMOD 1: Tedesco Subdistrict", "Tedesco", "27,460", 25),
    "168_MCMOD_2": ("MCMOD 2: Broughton Road Subdistrict", "Broughton Road", "7,460", 19),
}


def civic_parts(value):
    """Two ordered endpoints, or one exact civic number; never a range's start alone."""
    if not isinstance(value, str):
        return None
    match = re.fullmatch(
        r"([1-9][0-9]{0,5})(?:\s*[-–—]\s*([1-9][0-9]{0,5})|\s+([1-9][0-9]{0,5})|([A-Z]))?\s+([A-Z][A-Z0-9 .]{0,118})",
        value.strip().upper(),
    )
    if not match:
        return None
    start, hyphen_end, space_end, suffix, street = match.groups()
    end = hyphen_end or space_end
    if end and int(start) >= int(end):
        return None
    if re.search(r"\b(?:UNIT|APT|APARTMENT|SUITE)\b", street):
        return None
    number = f"{start}-{end}" if end else start + (suffix or "")
    return number, street


def exact_fee(parcel):
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    return (parcel.get("type") == "FEE" and lot == parcel.get("full_number")
            and bool(re.fullmatch(r"[0-9]{1,3}-[0-9]{1,4}[A-Z]?-[0-9]{1,4}[A-Z]?", str(lot or "")))
            and bool(re.fullmatch(r"F_[0-9]{6}_[0-9]{7}", str(loc or "")))
            and bool(civic_parts(parcel.get("assessor_site_address"))))


def state_match(attrs, parts):
    site = civic_parts(attrs.get("SITE_ADDR"))
    return bool(site and attrs.get("CITY") == "MARBLEHEAD"
                and attrs.get("ADDR_NUM") == parts[0] == site[0]
                and street_tokens(parts[1]) == street_tokens(site[1]) == street_tokens(attrs.get("FULL_STR")))


def first_pass(parcel, state):
    if not exact_fee(parcel):
        return None
    refs = [{
        "title": "Marblehead conventional zoning map, reference only", "source_url": BASE,
        "summary": "The posted Town map has not been matched as a current parcel layer. Base zoning, other local overlays and later changes are not verified.",
    }]
    hits = (state or {}).get("mapped_overlays", [])
    if hits:
        near_full = len(hits) == 1 and hits[0].get("intersection") == "most_or_all"
        district = DISTRICTS.get(hits[0].get("district_key")) if near_full else None
        refs.append({
            "title": "Adopted Marblehead §200-43 overlay and State geography",
            "source_url": MAP,
            "summary": ("The Town adopted this overlay on May 4, 2026. The Attorney General approved the Article and map except §J’s construction-delay clause. "
                        "The October 26 State compliance determination is separate. "
                        + ("The exact civic parcel is almost completely within one named State subdistrict; this is not a survey or confirmation of the local boundary."
                           if district else "A partial, very small, or split State overlap does not establish parcel-wide eligibility. Whole-site standards are withheld.")),
            "links": [{"name": "Signed October 16 Attorney General decision, Case 12316", "url": AG},
                      {"name": "Signed October 26 State compliance letter", "url": STATE}],
        })
        if district:
            _, name, lot, density = district
            use = ("Mixed use is limited to this subdistrict and requires qualifying underlying uses."
                   if name == "Tedesco" else "Mixed use is not permitted under this subdistrict’s overlay.")
            parking = " Tedesco also lists one nonresidential space per 300 sq ft." if name == "Tedesco" else ""
            refs.extend([
                {"title": f"Adopted district standards: {name}", "source_url": TEXT + "#page=3",
                 "summary": (f"Qualifying townhouse multifamily is by right, subject to §I Planning Board plan approval. {use} Table E lists "
                             f"{lot} sq ft minimum lot area, 35 ft minimum frontage, 6 ft front setback, and a 35 ft height limit. "
                             f"The district density reference is {density} dwellings per acre, not a buildable unit count. "
                             "The side/rear yard footnote lists 6 and 9 ft conditions tied to neighboring zoning, with discretionary reductions; confirm the applicable condition. "
                             "Required open land is 1 sq ft per 2 sq ft of gross floor area, in addition to required parking area. "
                             "Confirm the adopted boundary, site standards and current amendments before underwriting."),
                 "links": [{"name": "Approved Table E and footnotes", "url": TEXT + "#page=4"}]},
                {"title": "Separate parking and affordability checks", "source_url": TEXT + "#page=4",
                 "summary": ("Table F specifies two parking spaces for dwellings with at least two bedrooms." + parking
                             + " More than six dwellings triggers at least 10% affordable at or below 80% of area median income under §H.")},
            ])
    civic = civic_parts(parcel["assessor_site_address"])
    if ((parcel["parcel_number"], parcel["loc_id"]) == ("1-1-0", "F_818554_3002207")
            and civic[0] == "202-204" and street_tokens(civic[1]) == ["TEDESCO", "STREET"]):
        refs.append({
            "title": "Separate pending 202–204 Tedesco application", "source_url": PROJECT,
            "summary": "The November application names Map 1 Lot 1, not the 154 Tedesco parcel. The submitted project also includes separate properties at 299 Salem Street in Swampscott and 2 Vinnin Street in Salem. The December 8 Marblehead Planning Board agenda lists the application; the agenda and application are not an approval or zoning evidence in neighboring municipalities.",
            "links": [{"name": "Applicant site plans", "url": PROJECT_SITE},
                      {"name": "Submitted three-municipality site scope", "url": PROJECT_SCOPE},
                      {"name": "Town December 8 Planning Board meeting record", "url": PROJECT_AGENDA}],
        })
    return {"status": "local_zoning_unverified", "base_district": None, "base_concept": None,
            "map_url": BASE, "conditional_paths": [], "marblehead_references": refs,
            "geographic_layer_checks": [state] if state else []}
