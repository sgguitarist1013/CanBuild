"""Danvers evidence: undated Town base reference, State districts and flood map."""
import re
from shapely.ops import unary_union
from braintree_zoning import same_civic

SERVICE = "https://gis.danversma.gov/danversexternal/rest/services/DanversMA_OpsLayers/MapServer"
BASE, FLOOD = SERVICE + "/23", SERVICE + "/44"
CODE = "https://www.danversma.gov/DocumentCenter/View/4593/Danvers-Zoning-Bylaws-2025"
LETTER = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=97"
DISTRICTS = {
    "71DTC-C": ("Town Center Core (DTC-C)", "§19 Table 19-1 lists both multifamily and mixed-use building types as permitted; check the Town's regulating plan for pedestrian frontage and transition buffers, and §18 building standards and site review.", 135),
    "71DTC-LW": ("Town Center Live/Work (DTC-L/W)", "§20 Table 20-1 lists multifamily building type as permitted but mixed-use building type by special permit. Its separate mixed-use development category does not erase the building-type requirement; check §18 and the local regulating plan.", 139),
    "71HSMUC": ("High Street Mixed Use Corridor (HSMUC)", "§21 Table 21-1 lists multifamily and mixed-use building types as permitted. Check the regulating plan for mapped pedestrian frontage and transition buffers and apply §18 building standards and site review.", 143),
    "71MSR": ("State Maple St Redevelopment / Town §22 reference", "The Town's Maple Street Traditional Neighborhood Development Smart Growth Overlay is a separate elective Chapter 40R path with Plan Approval, not cumulative with underlying zoning. Verify the Town boundary, subdistrict, affordability and applicable frozen cross-references.", 146),
}


FLOOD_BYLAW = CODE + "#page=195"
HOBART_MINUTES = "https://www.danversma.gov/AgendaCenter/ViewFile/Minutes/_09082026-1832"
MAPLE_MINUTES = "https://www.danversma.gov/AgendaCenter/ViewFile/Minutes/_10272026-1881"
# Map/lot and site from Town minutes, location ID from the exact MassGIS fee.
CASES = {
    ("043 405", "F_807405_3032365"): ("6 Hobart Street", "DTC-C", "Hobart and Locust Street Limited Mixed Use Subdistrict", "hobart"),
    ("043 543", "F_806847_3033030"): ("156 Maple Street", "I-1", "Maple Street Limited Mixed Use Subdistrict", "maple"),
    ("043 544", "F_806866_3033171"): ("158 Maple Street", "R-1", "Maple Street Limited Mixed Use Subdistrict", "maple"),
}


def case_reference(parcel):
    match = CASES.get((parcel.get("parcel_number"), parcel.get("loc_id")))
    if not match or not exact_fee(parcel):
        return None
    address, base, subdistrict, project = match
    if not same_civic(parcel.get("assessor_site_address"), address):
        return None
    scope = f"The Board record identifies {base} as underlying zoning and the {subdistrict} of the Town's Maple Street 40R overlay for this parcel. "
    if project == "hobart":
        return {"title": "6 Hobart Street: Planning Board site plan vote",
                "summary": scope + "The Board voted to approve changes to an existing freight-house plan on September 8, 2026. This is the recorded vote, not a signed recorded approval, certificate of occupancy, or general redevelopment permission.",
                "source_url": HOBART_MINUTES + "#page=2",
                "links": [{"name": "Recorded vote", "url": HOBART_MINUTES + "#page=4"}]}
    return {"title": "156–158 Maple Street: Planning Board permit and site plan votes",
            "summary": scope + "On October 27, 2026, the Board voted to grant special permits and site plan review for a combined two-parcel proposal. Its 30 proposed new homes are not an individual-lot yield; signed decisions, conditions, recording and occupancy were not established.",
            "source_url": MAPLE_MINUTES + "#page=3",
            "links": [{"name": "Recorded permit and site plan votes", "url": MAPLE_MINUTES + "#page=5"}]}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"\d{3} \d{3}[A-Z]?", str(lot or "")) and
                re.fullmatch(r"F_\d{6}_\d{7}", str(loc or "")))


def exact_fee(parcel):
    return (parcel.get("type") == "FEE" and parcel.get("parcel_number") == parcel.get("full_number")
            and parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))


def groups(matches, lot, classify):
    out = {}
    for attrs, geometry, _ in matches:
        key = classify(attrs)
        out.setdefault(key, []).append(geometry.intersection(lot))
    return {key: unary_union(parts).area / lot.area for key, parts in out.items()}


def conventional(matches, lot):
    if matches is None:
        return {"state": "unavailable"}
    def classify(a):
        code, name = a.get("TYPE"), a.get("DESCRIPT")
        if not (isinstance(code, str) and re.fullmatch(r"[A-Z][A-Z0-9-]{0,9}", code)
                and isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9 .&/-]{1,80}", name)):
            return None
        return code, name
    by_code = groups(matches, lot, classify)
    if len(by_code) != 1 or None in by_code:
        return {"state": "split_or_unmatched"}
    (district, name), share = next(iter(by_code.items()))
    if share < .98:
        return {"state": "split_or_unmatched"}
    return {"state": "historical_match", "district": district, "district_description": name}


def flood_layer(matches, lot):
    layer = {"name": "Town FIRM flood-hazard reference", "source_url": FLOOD, "status": "unavailable",
             "mapped_overlays": [],
             "scope_note": "Federal flood geography shown by the Town. Edition and local floodplain zoning are separate; no elevation, clearance or design requirement is established."}
    if matches is None:
        return layer
    def classify(a):
        if a.get("SFHA_TF") == "F":
            return False
        zone = a.get("FLD_ZONE")
        if a.get("SFHA_TF") != "T" or not isinstance(zone, str) or not re.fullmatch(r"[AV][A-Z0-9-]{0,9}", zone):
            return None
        return zone
    clipped = groups(matches, lot, classify)
    if None in clipped:
        return layer
    for zone, share in sorted((k, v) for k, v in clipped.items() if k is not False):
        layer["mapped_overlays"].append({"name": f"Special Flood Hazard Area: Zone {zone}",
            "intersection": "most_or_all" if share >= .98 else "part",
            "effect": "Confirm effective FEMA map and local floodplain rules before design or underwriting.",
            "rule_url": "https://msc.fema.gov/portal/home"})
    if layer["mapped_overlays"]:
        layer["status"] = "mapped_intersections"
    elif matches:
        layer["status"] = "none_in_this_layer"
    return layer


def first_pass(mapped, state_layer, atlas, parcel=None):
    refs = []
    if mapped.get("state") == "historical_match":
        refs.append({"title": "Undated Town conventional map reference",
            "summary": f"{mapped['district']} ({mapped['district_description']}). The Town GIS layer omits newer districts; this is not verified current base zoning.",
            "source_url": BASE})
    elif mapped.get("state") == "split_or_unmatched":
        refs.append({"title": "Undated Town conventional map reference",
            "summary": "No single conventional district meets the parcel overlap check. Do not use the map to select a current district.",
            "source_url": BASE})
    hits = (atlas or {}).get("districts", []) if state_layer and state_layer.get("status") == "mapped_intersections" else []
    if hits:
        refs.append({"title": "Signed State Section 3A compliance",
            "summary": "State compliance geography is not a Town regulating plan, local approval, legal occupancy or a unit count."
                       + (" More than one State district intersects the parcel; do not apply one district's rules to the entire site."
                          if len(hits) > 1 else ""),
            "source_url": LETTER})
    for row in hits:
        if row.get("code") in DISTRICTS:
            label, detail, page = DISTRICTS[row["code"]]
            refs.append({"title": label, "summary": detail, "source_url": f"{CODE}#page={page}"})
    if case := case_reference(parcel or {}):
        refs.append(case)
    flood = mapped.get("flood")
    if flood and flood.get("status") == "mapped_intersections":
        refs.append({"title": "Town §31 Floodplain Overlay review",
            "summary": "Section 31 uses the July 8, 2025 Essex County FEMA map and requires a permit for development in the overlay. Confirm that effective panel and exact boundary: the Town GIS flood reference has no verified edition.",
            "source_url": FLOOD_BYLAW})
    refs.append({"title": "Local overlay checks still open",
        "summary": "The Town's historic and Zone II public GIS layers are lines, not parcel-area polygons. They cannot confirm or clear applicable historic or groundwater rules; check the separate adopted maps and §27.",
        "source_url": CODE})
    return {"status": "local_zoning_unverified", "base_district": None, "base_concept": None,
            "map_url": BASE, "conditional_paths": [], "danvers_references": refs,
            "geographic_layer_checks": [layer for layer in (mapped.get("flood"), state_layer) if layer]}
