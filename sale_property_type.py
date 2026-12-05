"""Conservative assessor use classes for like-for-like sale screening."""

import re

# Massachusetts DOR Property Type Classification Codes, §§10–11:
# https://www.mass.gov/info-details/property-coding-and-sales-reporting
DOR_GROUPS = {
    "101": "single family", "102": "condominium", "104": "two family",
    "105": "three family", "109": "multiple houses",
    "111": "four to eight units", "112": "more than eight units",
}

_DESCRIPTION_GROUPS = {
    "single family": r"(?:single|one|1) (?:fam|family)(?: (?:res|residential|dwelling|residence))?",
    "two family": r"(?:two|2) (?:fam|family)(?: (?:res|residential|dwelling|residence))?|duplex",
    "three family": r"(?:three|3) (?:fam|family)(?: (?:res|residential|dwelling|residence))?|triplex",
    "condominium": r"(?:residential )?(?:condo|condominium)(?: (?:res|residential|unit))?",
    "multiple houses": r"(?:multiple|multi) (?:houses|hses)(?: on (?:one|1|a) (?:parcel|lot))?",
    "four to eight units": r"(?:apartments? )?4 (?:to )?8 units?(?: apartments?)?",
    "more than eight units": r"(?:apartments? )?(?:more than 8|9 or more) units?(?: apartments?)?",
}


def specific_group(description=None, code=None, *, municipality=None):
    text = " ".join(re.sub(r"[^a-z0-9]+", " ", str(description or "").casefold()).split())
    code = str(code or "").strip()
    # Local extensions are not nationally or statewide standardized. The
    # city's published PCC uses a terminal zero on these exact known values.
    if str(municipality or "").casefold() == "somerville" and code in {"1010", "1020", "1040", "1050", "1090"}:
        code = code[:3]
    by_code = DOR_GROUPS.get(code)
    by_description = next((group for group, pattern in _DESCRIPTION_GROUPS.items()
                           if re.fullmatch(pattern, text)), None)
    # A conflicting explicit description is not proof of use. A generic label
    # can coexist with a standard DOR code, but an explicit mixed or non-
    # residential description cannot be silently mapped into a housing class.
    if re.search(r"\b(?:mixed|commercial|industrial|vacant|retail|office|parking|garage)\b", text):
        return None
    if by_code and by_description and by_code != by_description:
        return None
    if code and re.fullmatch(r"\d{3}", code) and not by_code:
        return None
    return by_code or by_description
