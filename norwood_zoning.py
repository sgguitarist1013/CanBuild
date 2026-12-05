"""Town of Norwood zoning and separate local and State overlay evidence."""
import math
import re

from shapely.ops import unary_union

from braintree_zoning import same_civic

GIS = "https://services8.arcgis.com/bfUz6BW2GTtwkPut/arcgis/rest/services/AxisGISDataSync/FeatureServer/"
SOURCE, PARCEL, ADDRESS = (GIS + str(n) for n in (110, 20, 9))
MAP = "https://www.axisgis.com/norwoodma/"
CODE = "https://ecode360.com/42511353"
SPECIAL = "https://ecode360.com/42511979"
LETTER = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=315"
SPACE_CODE = "https://www.norwoodma.gov/Final%20%20Zoning%20Bylaws%20approved%20through%20May%202022.pdf#page=163"
BASE_CODES = set("S S1 S2 G A GB CB BPH HB LB O LM LMA M LSDD".split())
MCMOD = {
    "NC": ("Norwood Central", "10,000", 100, "33 ft / three stories, or 44 ft / four stories at 40 ft from the street right-of-way", 10),
    "ND": ("Norwood Depot", "5,000", 20, "44 ft / four stories", 10),
    "WG": ("Windsor Gardens", "10,000", 50, "33 ft / three stories", 20),
}
OVERLAYS = {
    **{c:(name, "Check §9.5 as a distinct overlay route; do not combine with base or any other overlay.") for c,(name,*_) in MCMOD.items()},
    "MUOD":("Mixed Use Overlay District","§9.4 is a separate mixed-use route, not Section 3A."),
    "UAMUOD":("University Avenue Mixed Use Overlay District","Check §9.4 and the University Avenue provisions; a mapped hit does not establish residential use by right."),
    "VMUOD":("Vanderbilt Mixed Use Overlay District","Check §9.4 and the Vanderbilt provisions separately."),
    "MMOD":("Medical Marijuana Overlay District","Check §7.5 for establishment-specific restrictions, not housing."),
    "MSOD":("Medical Services Overlay District","Check §9.9 for medical services separately from housing."),
    "SGASGOD":("Saint George Avenue Smart Growth Overlay District","§9.6 is a separate Chapter 40R plan approval route. It lists 2,000 sq ft lot area per multifamily dwelling before other limits; no parcel yield is inferred."),
    "GSSGOD":("Guild Street Smart Growth Overlay District","§9.7 has a distinct Chapter 40R plan approval process and affordability rules. Do not add this route to the MCMOD allowance."),
    "WCS":("Wireless Communications Services","Check §9.3 for wireless facilities, not housing."),
    "SPCO":("Norwood Space Center Mixed Use Overlay District","§9.8 describes this as an overlay despite the Town GIS Type=0 flag. It does not establish the underlying district."),
}


def parcel_ids(parcel):
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    if (parcel.get("type") == "FEE" and lot == parcel.get("full_number")
            and re.fullmatch(r"\d{1,3}_[A-Z0-9]{1,5}(?:_[A-Z0-9]{1,5}){0,3}_\d{1,5}[A-Z]?", str(lot or ""))
            and re.fullmatch(r"M_\d{6}_\d{6}", str(loc or ""))):
        return lot, loc


def town_id(value):
    if isinstance(value,str) and re.fullmatch(r"[A-Z0-9|]{7,60}",value) and value.count("|") == 7:
        return "_".join(v for v in value.split("|") if v)


def empty_review():
    return {"source_url":SOURCE,"state":"unavailable","district":None,"fee_matched":False,"overlays":None}


def map_review(rows, parcel):
    r = empty_review()
    r["fee_matched"] = True
    if rows is None:
        return r
    base,overlay = {},{}
    for attrs,g,_ in rows:
        code = attrs.get("Name")
        if not isinstance(code,str) or type(attrs.get("Type")) is not int:
            return r
        code,t = code.strip().upper(),attrs["Type"]
        if t == 0 and code in BASE_CODES:
            groups = base
        elif (t == 2 and code in OVERLAYS and code != "SPCO") or (t == 0 and code == "SPCO"):
            groups = overlay
        else:
            return r
        groups.setdefault(code,[]).append(g.intersection(parcel))
    def shares(parts):
        return {code:min(1.0,unary_union(shapes).area / parcel.area) for code,shapes in parts.items()}
    d = shares(base)
    eligible = [c for c,v in d.items() if v >= .98]
    if len(eligible) == 1 and sum(v for c,v in d.items() if c != eligible[0]) < .005:
        r.update(state="matched",district=eligible[0])
    else:
        r["state"] = "split_or_unmatched"
    r["overlays"] = shares(overlay)
    return r


def first_pass(zone, review, state_layer, atlas):
    if review.get("source_url") != SOURCE:
        return None
    fee = review.get("fee_matched") is True
    district = zone.get("district") if (fee and zone.get("source_url") == SOURCE and review.get("state") == "matched"
                                        and zone.get("district") == review.get("district") and review.get("district") in BASE_CODES) else None
    local = {"name":"Norwood Town zoning overlays","source_url":SOURCE,"status":"unavailable","mapped_overlays":[],
             "scope_note":"The named Town zoning layer only. A miss does not rule out floodplain, superseding amendments, or other restrictions."}
    rows = review.get("overlays")
    if (fee and isinstance(rows,dict) and set(rows) <= OVERLAYS.keys()
            and all(type(v) in (int,float) and math.isfinite(v) and 0 < v <= 1 for v in rows.values())):
        local["mapped_overlays"] = [{"name":OVERLAYS[c][0],"effect":OVERLAYS[c][1],
                                     "rule_url":SPACE_CODE if c == "SPCO" else SPECIAL,
                                     "intersection":"most_or_all" if pct >= .98 else "part" if pct >= .02 else "boundary_or_sliver"}
                                    for c,pct in sorted(rows.items())]
        local["status"] = "mapped_intersections" if rows else "none_in_this_layer"
    else:
        rows = {}
    paths,refs = [],[]
    town = {c:p for c,p in rows.items() if c in MCMOD and p >= .02}
    state = {x["code"][3:]:x["parcel_overlap_pct"]/100 for x in atlas["districts"]
             if x["code"] in {"220NC","220ND","220WG"} and x["parcel_overlap_pct"] >= 2
             } if state_layer and state_layer["status"] == "mapped_intersections" else {}
    if town or state:
        def label(matches):
            return ", ".join(f"{MCMOD[c][0]} {pct:.2%}" for c,pct in sorted(matches.items())) or "no verified substantial overlap"
        agrees = (len(town) == len(state) == 1 and set(town) == set(state)
                  and min(*town.values(),*state.values()) >= .98)
        refs.append({"title":"Norwood multifamily: Town and State boundaries",
                     "summary":f"Town: {label(town)}. State: {label(state)}. " +
                     ("Both sources cover nearly all of this parcel in the same subdistrict; confirm eligibility and the site plan."
                      if agrees else "Do not apply a parcel-wide MCMOD dimensional screen on this evidence."),
                     "source_url":LETTER})
        if agrees:
            name,area,front,height,open_space = MCMOD[next(iter(town))]
            paths.append({"name":f"{name} multifamily screen","status":"requires_review",
                          "summary":f"Section 9.5 lists {area} sq ft minimum lot area, {front} ft frontage, {height}, "
                                    f"and {open_space}% minimum open space. Table coverage is 80% maximum with no FAR limit. "
                                    "Qualifying multifamily is a by-right use with site-plan review; dimensional waivers are separate. No unit yield is inferred.",
                          "source_url":SPECIAL})
            refs.append({"title":"Major Project review is separate",
                         "summary":"The State compliance letter relies on Town counsel that qualifying §9.5 multifamily is not subject to the separate §7.4 Major Project special permit. Site-plan review and other applicable rules still require checking.",
                         "source_url":LETTER})
    if "SPCO" in rows and rows["SPCO"] >= .02:
        refs.append({"title":"Space Center overlay is not underlying zoning",
                     "summary":"Section 9.8 describes the 83 Morse district across an older multi-parcel description. Its footprint and provisions do not give this parcel an underlying district or the entire district's capacity.",
                     "source_url":SPACE_CODE})
    return {"status":"zoning_concept_only" if district else "local_zoning_unverified","base_district":district,
            "base_concept":None,"map_url":SOURCE,"conditional_paths":paths,"norwood_references":refs,
            "geographic_overlay_check":local,"geographic_layer_checks":[local]+([state_layer] if state_layer else [])}
