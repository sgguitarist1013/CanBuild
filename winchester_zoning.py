"""Exact Winchester case records and separately mapped Section 3A geography."""
import re

MAP = "https://www.winchester.us/DocumentCenter/View/11704"
CODE = "https://www.winchester.us/462/Subdivision-Regulations-and-Zoning-Bylaw"
MOD = "https://www.winchester.us/DocumentCenter/View/12178/811-MBTA-Overlay-District"
AFFORDABILITY_VOTE = "https://www.winchester.us/DocumentCenter/View/13081/FINAL-LIST-OF-CERTIFIED-VOTES#page=3"
MSMD = "https://www.winchester.us/DocumentCenter/View/12050/MSMD-Zoning-Bylaw"
LETTER = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=482"
REVIEW = "https://www.mass.gov/info-details/frequently-asked-questions-about-municipal-law"

STATE_NAMES = {
    "344MOD1": ("MOD1 [CBD]", "MOD1: Central Business District (CBD)"),
    "344MOD2": ("MOD2 [North Wedge Pond]", "MOD2: North Wedge Pond"),
    "344MOD3": ("MOD3 [GBD2]", "MOD3: General Business District 2 (GBD2)"),
    "344MOD4": ("MOD4 [Parkview]", "MOD4: Parkview"),
}

CASES = {
    ("17-198", "F_750532_2988146", "114 CHURCH ST"): (
        "114 Church Street: rezoning petition withdrawn",
        "The November 12, 2026 certified Article 39 records withdrawal of the SCI-to-RB-20 petition and no action, after required hearing procedures were not completed. There was no rezoning under this article; the vote does not independently confirm current base zoning.",
        "https://www.winchester.us/DocumentCenter/View/14582/Article-39",
    ),
    ("11-75", "F_755870_2993122", "18 RAYMOND PL"): (
        "18 Raymond Place: Town vote, district conflict unresolved",
        "The November 12, 2026 certified Article 40 passed unanimously. Its heading says RG-6.5 while the adopted motion body says General Resident RB-6.5. Signed State review and publication have not been verified. Neither label is used here as operative zoning.",
        "https://www.winchester.us/DocumentCenter/View/14583/Article-40",
    ),
}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"[1-9]\d{0,2}-[1-9]\d{0,4}", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


def exact_fee(parcel):
    return (parcel.get("type") == "FEE" and parcel.get("parcel_number") == parcel.get("full_number")
            and parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))


def state_name(code, raw):
    expected = STATE_NAMES.get(code)
    return expected[1] if expected and raw == expected[0] else None


def first_pass(parcel, state):
    refs = [{"title": "Fall 2024 Town zoning map",
             "summary": "The Town publishes this dated map as a reference. It is not a parcel-boundary lookup and does not establish the current base district or all active local overlays.",
             "source_url": MAP}]
    key = (parcel.get("parcel_number"), parcel.get("loc_id"),
           " ".join(str(parcel.get("assessor_site_address") or "").upper().split()))
    if case := CASES.get(key):
        title, summary, source = case
        refs.append({"title": title, "summary": summary, "source_url": source,
                     "links": [{"name": "Massachusetts review of municipal zoning changes", "url": REVIEW}]})
    if state and state["status"] == "mapped_intersections":
        refs.append({"title": "Town §8.11 MBTA Overlay District",
            "summary": "The 2024 Town bylaw provides a by-right path for qualifying multifamily housing, subject to site plan review. The Town later voted to amend its affordability rules in November 2025; the operative threshold is not verified here. State overlap does not establish local lot coverage or a feasible unit count.",
            "source_url": MOD,
            "links": [{"name": "Town bylaw index", "url": CODE}, {"name": "November 2025 Town vote tally", "url": AFFORDABILITY_VOTE}, {"name": "February 2025 State compliance determination", "url": LETTER}]})
    refs.append({"title": "Separate Town §8.12 Main Street Mixed-Use District",
        "summary": "The Town adopted a distinct seven-subdistrict ordinance for Main Street. No §8.12 parcel applicability or approval is verified here; do not apply those rules based on a §8.11 State map hit.",
        "source_url": MSMD})
    return {"status":"local_zoning_unverified", "base_district":None, "base_concept":None,
            "map_url":MAP, "conditional_paths":[], "winchester_references":refs,
            "geographic_layer_checks":[state] if state else []}
