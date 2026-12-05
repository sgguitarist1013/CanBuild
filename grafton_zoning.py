"""Grafton's five compliance areas, local texts and independently matched cases."""
import re

from braintree_zoning import same_civic

MAP = "https://www.grafton-ma.gov/DocumentCenter/View/18357/Grafton-Zoning-Map-2025"
CODE = "https://grafton-ma.gov/DocumentCenter/View/19255/_ZBL_ATM-FTM-Oct-20-2025---FINAL-NoRedline"
LETTER = "https://www.grafton-ma.gov/DocumentCenter/View/14215/Grafton-District-Approval-Letter-9-30-24-SIGNED#page=2"
SUBMISSION = "https://www.grafton-ma.gov/DocumentCenter/View/16726/Grafton-MBTA-District-Compliance-Application-Submission-#page=4"
PINE = "https://www.grafton-ma.gov/DocumentCenter/View/3728/Decision---July-9-2021-PDF#page=1"
PINE_MOD = "https://www.grafton-ma.gov/DocumentCenter/View/13899/DECISION-August-27-2024pdf#page=1"
PINE_EXTENSION = "https://www.grafton-ma.gov/DocumentCenter/View/21542#page=1"
MILLENNIUM = "https://www.grafton-ma.gov/DocumentCenter/View/13616/DECISION-August-14-2024pdf#page=1"
PROJECT_LIST = "https://www.grafton-ma.gov/279/Decisions-Rendered-Projects-Under-Constr"
DISTRICTS = {
    "110M1_NGTVA":("MCMOD 1 · North Grafton Transit Village A", "The Town submission relies on the existing transit village subzone A. Its project records and Section 3A geography are separate."),
    "110M2_VMUSG":("MCMOD 2 · South Grafton Village Mixed Use", "The Town bylaw applies §§14.3–14.6 only in this subdistrict. Underlying dimensional standards still apply."),
    "110M3_FSGA":("MCMOD 3 · Fisherville Smart Growth A", "The Town relies on the existing Fisherville Smart Growth Overlay A. Its Chapter 40R plan approval is separate from the State Section 3A atlas."),
    "110M4_NGTVB":("MCMOD 4 · North Grafton Transit Village B", "The Town relies on existing transit village subzone B. Chapter 40R plan or project approval is separate from the State Section 3A map."),
    "110M5_VMUGW":("MCMOD 5 · Grafton Gateway Village Mixed Use", "The Town relies on existing VMU-GW standards, not the changed affordability language for subdistrict 2."),
}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"\d{3}\.\d-\d{4}-\d{4}\.[A-Z0-9]", str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


def civic_street(address):
    match = re.fullmatch(r"(.+?)(?:,\s*|\s+)(?:(?:North|South)\s+)?Grafton(?:,\s*|\s+)"
                         r"(?:MA|Massachusetts)(?:(?:,\s*|\s+)\d{5}(?:-\d{4})?)?", address.strip(), re.I)
    return match[1] if match else None


def first_pass(parcel, state_layer, atlas):
    local = {"name":"Current Grafton Town zoning","source_url":MAP,"status":"unavailable","mapped_overlays":[],
             "scope_note":"The Town map is a dated reference. Current base zoning and local boundaries are not independently verified."}
    refs, checks = [], [local]
    if state_layer:
        checks.append(state_layer)
        if state_layer.get("status") == "mapped_intersections":
            for row in atlas["districts"]:
                if row["code"] not in DISTRICTS:
                    continue
                name, description = DISTRICTS[row["code"]]
                share = row["parcel_overlap_pct"]
                if share < 2:
                    refs.append({"title": f"{name}: small State map overlap",
                                 "summary":f"The published State geography intersects approximately {share:g}% of the mapped parcel. Do not apply its standards to this site.",
                                 "source_url":SUBMISSION})
                    continue
                refs.append({"title":name,
                             "summary":f"State atlas overlap approximately {share:g}%. {description} This does not confirm the local boundary or project eligibility.",
                             "source_url":SUBMISSION})
                if row["code"] == "110M2_VMUSG":
                    refs.append({
                        "title":"South Grafton affordability: Town and State texts differ",
                        "summary":("The October 2025 Town text applies §14.6 at eight or more dwellings and describes 20% affordable, "
                                   "rounded down, up to 80% AMI. The September 2024 State letter reviewed 20% ownership and "
                                   "25% rental. Verify which provisions govern the proposed tenure before underwriting. "
                                   "These provisions are specific to MCMOD 2, not the other four areas."),
                        "source_url":CODE+"#page=202",
                        "links":[{"name":"Signed State review","url":LETTER}],
                    })
            if any(row["code"] in DISTRICTS and row["parcel_overlap_pct"] >= 2 for row in atlas["districts"]):
                refs.append({
                    "title":"State compliance is not a project clearance",
                    "summary":"The signed State letter cautions about water-supply special permits, traffic controls and discretionary review. None was tested for this property; district-wide capacity is not parcel yield.",
                    "source_url":LETTER,
                })
    ident = (parcel.get("parcel_number"),parcel.get("loc_id"))
    civic = parcel.get("assessor_site_address")
    if ident == ("005.0-0000-0005.0","F_606406_2915964") and same_civic(civic,"8 PINE ST"):
        refs.append({
            "title":"8 Pine Street: recorded plan and Town-reported deadlines",
            "summary":("PA 2021-01 concerns the specific mixed-use plan at Map 5 Lot 5. The Town lists 317 multifamily units, "
                       "including 80 affordable, plus 11,400 sq ft of retail. The signed 2025 Town letter says the modified "
                       "plan has a June 9, 2027 commencement deadline and July 9, 2029 temporary Phase I occupancy certificate "
                       "deadline. These are not actual construction, occupancy, or capacity for a different project."),
            "source_url":PINE_EXTENSION,
            "links":[{"name":"Original plan approval","url":PINE},{"name":"Recorded modification","url":PINE_MOD},
                     {"name":"Town project status list","url":PROJECT_LIST}],
        })
    if ident == ("005.0-0000-0001.H","F_605498_2915352") and same_civic(civic,"5 MILLENNIUM DR"):
        refs.append({
            "title":"5 Millennium Drive: Chapter 40R PA 2024-01",
            "summary":("The 2024 Town decision approves a specific 233-rental plan at Map 5 Lot 1H under §13, including 47 "
                       "affordable rentals up to 80% AMI. It references a lot-line adjustment from 9 Millennium. "
                       "Recording, construction and occupancy were not independently verified; this is not parcel yield."),
            "source_url":MILLENNIUM,
            "links":[{"name":"Approval conditions","url":MILLENNIUM.replace("#page=1","#page=16")}],
        })
    if ident == ("005.0-0000-0001.I","F_605225_2914706") and same_civic(civic,"9 MILLENNIUM DR"):
        refs.append({
            "title":"9 Millennium Drive: adjacent lot-line and easement context",
            "summary":("PA 2024-01 describes an endorsed lot-line plan moving a portion from 9 to 5 Millennium and identifies "
                       "sewer and driveway easements. The multifamily plan site named in the decision is 5 Millennium, not "
                       "the remaining 9 Millennium parcel. This is not a finding of current easement rights or development approval here."),
            "source_url":MILLENNIUM.replace("#page=1","#page=9"),
        })
    return {"status":"local_zoning_unverified","base_district":None,"base_concept":None,"map_url":MAP,
            "conditional_paths":[],"grafton_references":refs,
            "geographic_overlay_check":local,"geographic_layer_checks":checks}
