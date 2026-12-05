"""Canton Town GIS and independently published Section 3A evidence."""
import math
import re

from shapely.ops import unary_union

from braintree_zoning import same_civic

GIS = "https://ws.town.canton.ma.us/arcgis/rest/services/Individuals/"
SOURCE = GIS + "Zoning/MapServer/1"
OVERLAY = GIS + "Zoning/MapServer/0"
PARCEL = GIS + "AxisGIS/MapServer/3"
MAP = "https://www.town.canton.ma.us/DocumentCenter/View/13955/Zoning_36x55_2026"
CODE = "https://www.town.canton.ma.us/DocumentCenter/View/13243/Town-of-Canton-Zoning-By-Laws-2026"
LETTER = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=78"
BASE_CODES = set("SRAA SRA SRB SRC GR B CB I LI LIB LIC PROSD".split())
JUNCTION = "Canton Junction Overlay District"
GROUND = "Groundwater Protection Zone"
ZONE_II = "Zone II PWS Well Head Area"
SOLAR = "Large Scale Ground Mounted Solar Photovoltaic"
LABELS = {
    JUNCTION: ("Optional multifamily route. State atlas subdistricts are geographic references; they do not create another allowance.", CODE+"#page=149"),
    GROUND: ("Check the substantive Groundwater Protection Overlay District requirements; this layer is separate from Zone II.", CODE),
    ZONE_II: ("Town-mapped public water supply wellhead area; not a housing allowance or regulatory clearance.", CODE),
    SOLAR: ("Check solar-specific siting standards; this is not a housing overlay.", CODE),
}


def parcel_ids(parcel):
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    if (parcel.get("type") == "FEE" and lot == parcel.get("full_number")
            and re.fullmatch(r"\d{1,3}_\d{1,5}(?:-\d{1,5})?_\d{1,4}", str(lot or ""))
            and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or ""))):
        return lot, loc


def empty_review():
    return {"source_url": SOURCE, "state": "unavailable", "district": None, "fee_matched": False, "overlays": None}


def shares(rows, parcel, field, labels):
    if rows is None:
        return None
    groups = {}
    for attrs, geom, _ in rows:
        raw = attrs.get(field)
        code = raw.strip() if isinstance(raw, str) else None
        if code not in labels:
            return None
        groups.setdefault(code, []).append(geom.intersection(parcel))
    return {code: min(1.0, unary_union(parts).area / parcel.area) for code,parts in groups.items()}


def map_review(base, overlay, parcel):
    r = empty_review()
    r["fee_matched"] = True
    d = shares(base, parcel, "ZONE_", BASE_CODES)
    if d is not None:
        eligible = [c for c,v in d.items() if v >= .98]
        if len(eligible) == 1 and sum(v for c,v in d.items() if c != eligible[0]) < .005:
            r.update(state="matched", district=eligible[0])
        else:
            r["state"] = "split_or_unmatched"
    r["overlays"] = shares(overlay, parcel, "OVERLAY_ZONE", LABELS)
    return r


def _overlays(review):
    values = review.get("overlays")
    if (review.get("fee_matched") is True and isinstance(values, dict) and set(values) <= LABELS.keys()
            and all(type(p) in (float,int) and math.isfinite(p) and 0 < p <= 1 for p in values.values())):
        return values
    return None


def first_pass(zone, review, state_layer, atlas, lot_area):
    if review.get("source_url") != SOURCE:
        return None
    fee = review.get("fee_matched") is True
    district = zone.get("district") if (fee and zone.get("source_url") == SOURCE and review.get("state") == "matched"
                                        and zone.get("district") == review.get("district") and review.get("district") in BASE_CODES) else None
    values = _overlays(review)
    checks = []
    for name,(effect,url) in LABELS.items():
        pct = (values or {}).get(name)
        hits = [{"name": name,"rule_url":url,"effect":effect,
                 "intersection":"most_or_all" if pct >= .98 else "part" if pct >= .02 else "boundary_or_sliver"}] if pct else []
        checks.append({"name":f"Town map: {name}","source_url":OVERLAY,
                       "status":"unavailable" if values is None else "mapped_intersections" if hits else "none_in_this_layer",
                       "mapped_overlays":hits,
                       "scope_note":"Named Town layer only. Floodplain and separate local overlay maps were not checked."})
    references, paths = [], []
    town = (values or {}).get(JUNCTION, 0) * 100
    state = [row for row in atlas["districts"] if row["code"] in {"50-CJOD1","50-CJOD2"}
             and row["parcel_overlap_pct"] >= 2] if state_layer and state_layer["status"] == "mapped_intersections" else []
    if town >= 2 or state:
        state_detail = "; ".join(f"{row['code']} {row['parcel_overlap_pct']:.2f}%" for row in state) or "no verified match"
        local_detail = f"{town:.2f}%" if values is not None else "unavailable"
        agrees = town >= 98 and len(state) == 1 and state[0]["parcel_overlap_pct"] >= 98
        references.append({
            "title":"Canton Junction: Town boundary and State geography",
            "summary":f"Town overlap: {local_detail}. State atlas: {state_detail}. " +
                      ("Both maps cover nearly all of the verified parcel. This does not establish site eligibility."
                       if agrees else "Do not assume the full parcel qualifies or apply overlay dimensions parcel-wide."),
            "source_url":LETTER,
        })
        if agrees:
            below = type(lot_area) in (int,float) and math.isfinite(lot_area) and 0 < lot_area < 43560
            paths.append({
                "name":"Canton Junction multifamily screen",
                "status":"requires_review",
                "summary":("Section 9.10 is an elective alternative to base zoning. Qualifying multifamily is allowed by right "
                           "with ZBA site-plan review. The Town table lists a one-acre minimum lot, 30% common open land, "
                           "30-ft front and 20-ft side/rear setbacks, and a minimum (not maximum) of 50 ft / four stories. "
                           "Parking is 1.5 spaces per dwelling, rounded up; 10+ units trigger 10% affordability, rounded "
                           "down, at up to 80% AMI. No parcel unit count is inferred."
                           + (" This parcel's approximate mapped area is below one acre; do not assume this lot qualifies on its own." if below else "")),
                "source_url":CODE+"#page=149",
            })
            if values.get(GROUND, 0) >= .02:
                references.append({
                    "title":"Groundwater rules still apply",
                    "summary":"Under §9.10.4, qualifying by-right Canton Junction work still meets substantive groundwater requirements; the separate groundwater special permit is waived. This does not determine flood exposure or satisfy other permits.",
                    "source_url":CODE+"#page=149",
                })
        references.append({
            "title":"State compliance is not a project approval",
            "summary":"EOHLC separately cautioned about applying discretionary site-plan, special flood hazard, and performance standards to by-right multifamily. District modeling is not a parcel unit count, and flood exposure was not checked.",
            "source_url":LETTER,
        })
    if review.get("state") == "split_or_unmatched":
        references.append({
            "title":"No single base district verified",
            "summary":"Town map overlaps or gaps prevent a single parcel-wide district. Section 2.5's possible 50-foot extension depends on a pre-existing recorded lot and its frontage; it was not assumed.",
            "source_url":CODE+"#page=29",
        })
    return {"status":"zoning_concept_only" if district else "local_zoning_unverified", "base_district":district,
            "base_concept":None,"map_url":SOURCE,"conditional_paths":paths,"canton_references":references,
            "geographic_overlay_check":checks[0],"geographic_layer_checks":checks+([state_layer] if state_layer else [])}
