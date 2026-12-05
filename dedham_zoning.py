"""Dedham bylaw and dated case references; neither is a live Town boundary map."""

import re

MAP = "https://www.dedhamma.gov/your-government/zoning-board-of-appeals/zoning-map"
CODE = "https://ecode360.com/43998410"
QUABISH_ZBA = "https://www.dedhamma.gov/Home/Components/Calendar/Event/10189/17?locale=en&npage=27&toggle=allpast"
JUNE_PLANNING = "https://www.dedhamma.gov/Home/Components/Calendar/Event/12526/2689"
MAY_PLANNING = "https://www.dedhamma.gov/Home/Components/News/News/5617/"
WASHINGTON_VOTE = ("https://nextdoor.com/agency-post/ma/dedham/town-of-dedham/"
                   "at-its-september-23-meeting-the-dedham-planning-board-voted-to-approve-521364963/")
STATE_CODES = {"73MinDenOD": ("MFHOD-1", "0.4", "50%"), "73HiDenOD": ("MFHOD-2", "1.0", "80%")}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"\d{1,4}-\d{1,5}[A-Z]?", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


def exact_records(parcel):
    if parcel.get("type") != "FEE" or parcel.get("parcel_number") != parcel.get("full_number"):
        return []
    key = (parcel.get("parcel_number"), parcel.get("loc_id"),
           " ".join(str(parcel.get("assessor_site_address") or "").upper().split()))
    if key == ("149-6", "F_744311_2910090", "124 QUABISH RD"):
        return [
            {"title": "Town case: RDO and three local overlays",
             "summary": ("The July 2025 ZBA hearing record identifies Map 149, Lot 6 as Research, Development and Office "
                         "(RDO), with the Multi-Family Housing, Flood Plain and Wireless overlays. This is a parcel-specific "
                         "case record. It does not verify current boundaries or identify the MFHOD subdistrict."),
             "source_url": QUABISH_ZBA},
            {"title": "Multifamily use and separate relief",
             "summary": ("The May 2026 Planning Board recap describes the proposed multifamily use as by right. "
                         "Site plan review still applies. The ZBA agenda lists separate requests involving height, a retaining "
                         "wall and floodplain work. The requests do not establish granted relief or clear the site for development."),
             "source_url": MAY_PLANNING},
            {"title": "380-unit proposal, not a parcel yield",
             "summary": ("The June 24, 2026 Planning Board agenda lists a draft Certificate of Action "
                         "for the 380-unit proposal. The final decision and its conditions are not verified."),
             "source_url": JUNE_PLANNING},
        ]
    if key == ("92-45", "F_744657_2915843", "359 WASHINGTON ST"):
        return [{
            "title": "Town case: split CBD and Single Residence B",
            "summary": ("The June 24, 2026 hearing record describes Map 92, Lot 45 as partly Central Business "
                        "and partly Single Residence B. The mixed-use proposal requested special permits, including use of "
                        "a 10-foot residential strip for parking. It does not establish a single base district, a granted permit "
                        "or what could be built on this parcel."),
            "source_url": JUNE_PLANNING,
        }, {
            "title": "Town-reported September 23 approval vote",
            "summary": ("The Town reported that the Planning Board voted to approve the mixed-use project on September 23, "
                        "2026. The signed decision, specific conditions and any recording or building permit were not verified. "
                        "The vote is project-specific, not a zoning allowance for another design."),
            "source_url": WASHINGTON_VOTE,
        }]
    return []


def first_pass(parcel, state_layer, atlas):
    local = {"name": "Dedham local zoning and overlays", "status": "unavailable", "source_url": MAP,
             "scope_note": "Current Town boundaries are not verified. A State atlas miss does not rule out a local overlay.",
             "mapped_overlays": []}
    references = exact_records(parcel)
    if references and state_layer and state_layer["status"] == "none_in_this_layer":
        state_layer = {**state_layer, "scope_note": ("The State map and Town case records are separate. "
                                                    "No State match does not override the Town record.")}
    rows = (atlas or {}).get("districts", []) if isinstance(atlas, dict) else []
    paths = []
    if (state_layer and state_layer.get("status") == "mapped_intersections" and len(state_layer["mapped_overlays"]) == 1
            and isinstance(rows, list) and len(rows) == 1 and parcel.get("type") == "FEE"
            and rows[0].get("code") in STATE_CODES
            and rows[0].get("parcel_overlap_pct", 0) >= 98):
        label, far, coverage = STATE_CODES[rows[0]["code"]]
        paths.append({
            "name": label + " bylaw reference",
            "status": "requires_review",
            "summary": (f"The State atlas indicates this subdistrict; verify the Town boundary and any later changes. "
                        f"Section 280-14.6 lists FAR {far}, {coverage} maximum coverage, 45 ft maximum height and "
                        "a 43,560 sq ft minimum lot. Multifamily use may be by right if eligible, with site plan review "
                        "and one off-street space per dwelling. Rental projects must provide 10% affordable units at up to "
                        "80% of area median income. These are rules to check, not a project or unit count."),
            "source_url": CODE,
        })
    return {"status": "local_zoning_unverified", "base_district": None, "map_url": None,
            "base_concept": None, "conditional_paths": paths, "dedham_case_references": references,
            "geographic_overlay_check": local, "geographic_layer_checks": [local] + ([state_layer] if state_layer else [])}
