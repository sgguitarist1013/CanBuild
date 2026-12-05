"""Concord's posted Section 3A changes, scoped to corroborated map evidence."""

import math
import re

NOTICE_URL = "https://concordma.gov/DocumentCenter/View/63339#page=1"
APPROVAL_URL = "https://concordma.gov/DocumentCenter/View/63339#page=3"
BYLAW_URL = "https://concordma.gov/DocumentCenter/View/1394/Zoning-Bylaw---Full-Document#page=68"
MAP_URL = "https://concordma.gov/1467/Zoning-Map"

_PARENT = ("3809-101-71", "F_687283_2991627")


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"\d{4}(?:-\d{1,4}){0,2}", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


def greene_parent(parcel):
    """A verified civic account maps to one shared fee parent, not a unit footprint."""
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    civic = " ".join(str(parcel.get("assessor_site_address") or "").upper().split())
    return (parcel.get("type") == "FEE" and lot == parcel.get("full_number") and
            (lot, loc) == _PARENT and bool(re.fullmatch(r"[1-9]\d{2,3} CONCORD GREENE", civic)))


def overlay_evidence(atlas, state_layer, parcel):
    if not greene_parent(parcel) or (state_layer or {}).get("status") != "mapped_intersections":
        return None
    rows = (atlas or {}).get("districts")
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        return None
    row = rows[0]
    share = row.get("parcel_overlap_pct")
    if (row.get("code") != "67BAA4" or row.get("name") != "Subdistrict 4 - Baker Ave Area"
            or row.get("municipal_submission_date") != "2026-05-19"
            or type(share) not in (int, float) or not math.isfinite(share) or not 98 <= share <= 100):
        return None
    return {
        "title": "Concord Article 33: Baker Avenue overlay",
        "summary": ("The posted amendment adds Concord Greene to Subdistrict 4. The State map covers most of the shared "
                    "condominium parent parcel, not a separate development lot for this unit. This does not establish who can redevelop it."),
        "source_url": NOTICE_URL, "approval_url": APPROVAL_URL, "approval_case": "12257",
        "development_reference": {
            "summary": ("The published Subdistrict 4 standards include up to 3 floors and 15 homes per acre, a 20,000 sq ft minimum lot, "
                        "40% maximum lot coverage, and 20% required open space. Primary street and rear setbacks are 20 ft; side and secondary street setbacks are 15 ft. These are standards, not an approved project or unit count."),
            "source_url": BYLAW_URL,
        },
        "affordability_reference": {
            "summary": ("Section 7.11.5 lists 20% affordability for projects with at least 10 units, with provisions for lower "
                        "percentages if EOHLC finds the higher requirement infeasible in writing. Do not assume a percentage for this site."),
            "source_url": BYLAW_URL,
        },
        "review_reference": {
            "summary": ("Eligible multifamily uses require Planning Board site plan review. Under §7.11.7, the §7.2 floodplain standards "
                        "are reviewed in that process rather than waived. Actual floodplain applicability and condominium rights are not verified."),
            "source_url": BYLAW_URL,
        },
    }
