"""Natick's approved Article 24 Motion C, not a town-wide base zoning map."""

import re

MAP_URL = "https://www.natickma.gov/DocumentCenter/View/20621/Corrected-2025-FATM-Article-24-Motions"
VOTE_URL = "https://www.natickma.gov/DocumentCenter/View/20933/2025-FATM-October-23-Session-2#page=28"
APPROVAL_URL = "https://www.natickma.gov/DocumentCenter/View/21376/2025-FATM-AGO-Determination#page=6"
NOTICE_URL = "https://www.natickma.gov/DocumentCenter/View/21376/2025-FATM-AGO-Determination"

_MOTION_C = {
    "12-00000011": ("F_693394_2936735", "3 LOWELL RD", "rear_and_part_of_frontage"),
    "12-00000010": ("F_693392_2936782", "1 LENOX ST", "rear_only"),
    "12-00000009": ("F_693391_2936827", "3 LENOX ST", "rear_only"),
    "12-00000008": ("F_693390_2936905", "7 LENOX ST", "rear_only"),
    "12-00000012": ("F_693479_2936736", "254 NORTH MAIN ST", "lowell_road_frontage_only"),
}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"\d{1,3}-\d{8}", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


def adopted_map_evidence(parcel):
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    if parcel.get("type") != "FEE" or not parcel_ids(lot, loc) or parcel.get("full_number") != lot:
        return None
    row = _MOTION_C.get(lot)
    civic = " ".join(str(parcel.get("assessor_site_address") or "").upper().split())
    if not row or (loc, civic) != row[:2]:
        return None
    scope = row[2]
    if scope == "lowell_road_frontage_only":
        summary = ("The approved motion addresses only the Lowell Road frontage to the road centerline. "
                   "It labels the target Limited Commercial-II but gives it the same C-II code as the former Commercial-II district. "
                   "The frontage district is not verified from that wording.")
        target = None
    else:
        area = ("the rear and a specified part of the Lowell Road frontage to the road centerline"
                if scope == "rear_and_part_of_frontage" else "only the rear portion")
        summary = f"The approved motion changes {area} from Commercial-II (C-II) to Residential Single A (RSA)."
        target = "RSA"
    return {
        "title": "Natick Article 24 partial map amendment",
        "article": "24", "motion": "C", "vote_date": "2025-10-23",
        "approval_case": "12109", "approval_date": "2026-02-17",
        "parcel_scope": scope, "district_in_order": target,
        "summary": summary + " This does not establish the whole-parcel district, mapped acreage, or unit capacity.",
        "source_url": MAP_URL, "vote_url": VOTE_URL,
        "approval_url": APPROVAL_URL, "notice_url": NOTICE_URL,
        "approval_summary": ("The Attorney General approved Article 24 and its map on February 17, 2026. "
                             "The separate disapproved home child-care prohibitions in WCC S1, S4 and S5 are not operative."),
    }
