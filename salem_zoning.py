"""Exact Salem fee parcels, with separately sourced districts, flood and decisions."""
import re

from shapely.ops import unary_union

from parcel_engine import street_tokens

GIS = "https://services9.arcgis.com/nPsFhwkdebYjxn1R/arcgis/rest/services"
SOURCE = GIS + "/Zoning_Districts_2024/FeatureServer/0"
MAP = "https://salemma.maps.arcgis.com/apps/instant/interactivelegend/index.html?appid=15f63e4da223424db6adfff4ab641be6"
CODE = "https://www.salemma.gov/933/Zoning-Ordinance-Zoning-Maps"
CROD_RULE = "https://publicinput.com/Customer/File/Full/95fe98b8-1019-4bbd-aa61-b591f297bb48"
VIEWER = "https://salemma.maps.arcgis.com/apps/webappviewer/index.html?id=00eedbfdb4514e968c04c46de3dcf5b0"
B5_LETTER = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=339"
CASES_URL = "https://www.salemma.gov/DocumentCenter/View/"
FEMA_RULE = "https://www.salemma.gov/gis-and-maps/pages/c-rod-information-page"
LAYERS = {
    "coastal": ("Coastal Resiliency Overlay District", GIS + "/CROD__Coastal_Resiliency_Overlay/FeatureServer/0",
                "FID", CROD_RULE, "Shows the City's projected 2070 coastal overlay boundary, not effective FEMA flood zones."),
    "fema": ("City FEMA flood hazard layer", GIS + "/FEMA_Flood_Zones/FeatureServer/0",
             "FLD_ZONE,SFHA_TF,V_DATUM", FEMA_RULE, "Separate FEMA map evidence, not the City's 2070 projection. Verify the effective panel and applicable §8.1 requirements."),
    "smart": ("Smart Growth Overlay subzones", GIS + "/Zoning_SmartGrowth_Overlay_Subzones/FeatureServer/3",
              "Subzone_Name", CODE, "A mapped subzone does not confer plan approval or a unit count."),
    "waterfront": ("Waterfront Industrial Overlay District", GIS + "/Waterfront_Industrial_Overlay_District/FeatureServer/1",
                   "OBJECTID", CODE, "Separate industrial waterfront restrictions; verify the project use and required approvals."),
    "historic": ("Local historic districts", GIS + "/Salem_Local_Historic_Districts/FeatureServer/0",
                 "NAME", CODE, "Separate historic review may apply. The map does not establish clearance."),
    "entrance": ("Entrance Corridor map reference", GIS + "/Draft_Zoning_Map_WFL1/FeatureServer/6",
                 "OBJECTID", CODE, "The City viewer links this reference layer. Confirm the operative boundary and current §8.2 before relying on it."),
}
CASES = {
    ("34-0455", "M_250185_918339", "30", "LEAVITT STREET"): ("January 15, 2026", "8889", "The board reviewed a City project in Residential Conservation and C-ROD under §8.9."),
    ("33-0646", "M_250303_917836", "23", "GLENDALE STREET"): ("February 27, 2025", "6502", "C-ROD site plan review concerned a boatyard shed, not residential development."),
    ("25-0653", "M_249399_918361", "45", "JEFFERSON AVENUE"): ("April 24, 2026", "9275", "The project decision cites Industrial zoning, C-ROD and Entrance Corridor, with separate site-plan and stormwater review."),
    ("15-0321", "M_248532_918835", "59", "BOSTON STREET"): ("September 21, 2026", "10083", "The project decision identifies split B2/R3, Entrance Corridor and C-ROD for a pediatric office renovation and site improvements."),
    ("34-0408", "M_250266_919002", "201", "DERBY STREET"): ("December 4, 2026", "10434", "The Board approved conditioned site-plan and C-ROD review for the combined 57 Wharf UCB/UCC and 201 Derby proposal, including 18 proposed dwellings. This does not assign those dwellings to 201 Derby alone or verify the general State-model trigger for another B5 project."),
    ("41-0278", "M_250754_919310", "10", "BLANEY STREET"): ("November 6, 2026", "10319", "The ferry-terminal decision itself names Map 41 Lot 278, not 258 as listed in the index. Its Industrial designation is for the reviewed project and does not remove other mapped base districts on the fee parcel."),
}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"\d{2}-\d{4}", str(lot or "")) and re.fullmatch(r"M_\d{6}_\d{6}", str(loc or "")))


def exact_fee(parcel):
    return (parcel.get("type") == "FEE" and parcel.get("parcel_number") == parcel.get("full_number")
            and parcel_ids(parcel.get("parcel_number"), parcel.get("loc_id")))


def text_label(s):
    return isinstance(s, str) and re.fullmatch(r"[\w .,'’&():/–-]{1,100}", s) is not None


def groups(rows, lot, label):
    if rows is None:
        return None
    found = {}
    for a, g, _ in rows:
        name = label(a)
        if name is False:
            return None
        if name is not None:
            found.setdefault(name, []).append(g.intersection(lot))
    return {k: min(1.0, unary_union(geoms).area / lot.area) for k, geoms in found.items()}


def classify(key, attrs):
    if key == "fema":
        # Only the mapped special flood hazard area, not shaded or unshaded X.
        flag = attrs.get("SFHA_TF")
        if flag == "F":
            return None
        code = attrs.get("FLD_ZONE")
        return ("FEMA zone " + code) if flag == "T" and text_label(code) else False
    if key in {"smart", "historic"}:
        name = attrs.get("Subzone_Name" if key == "smart" else "NAME")
        return name if text_label(name) else False
    return LAYERS[key][0]


def map_review(base, layers, lot):
    shares = groups(base, lot, lambda a: a["ZONE_CODE"] if isinstance(a.get("ZONE_CODE"), str)
                    and re.fullmatch(r"[A-Z0-9-]{1,12}", a["ZONE_CODE"]) else False)
    district = None
    if shares and len(shares) == 1:
        name, share = next(iter(shares.items()))
        if share >= .98:
            district = name
    result = {"source_url": SOURCE, "district": district, "state": "matched" if district else
              "unavailable" if shares is None else "split_or_unmatched", "fee_matched": True,
              "base_shares": [{"district": k, "approximate_pct": round(v*100, 1)} for k,v in sorted((shares or {}).items())],
              "layers": {}}
    for key, (name, url, _, rule, scope) in LAYERS.items():
        matches = groups(layers.get(key), lot, lambda a: classify(key, a))
        result["layers"][key] = {"name": name, "source_url": url, "scope_note": scope,
            "status": "unavailable" if matches is None else "mapped_intersections" if matches else "none_in_this_layer",
            "mapped_overlays": [{"name": label, "intersection": "most_or_all" if share >= .98 else "part",
                                "effect": scope, "rule_url": rule} for label, share in sorted((matches or {}).items())]}
    return result


def case_reference(parcel):
    if not exact_fee(parcel):
        return None
    civic = str(parcel.get("assessor_site_address") or "").upper().split(maxsplit=1)
    if len(civic)!=2:
        return None
    case = CASES.get((parcel["parcel_number"],parcel["loc_id"],civic[0]," ".join(street_tokens(civic[1]))))
    if case:
        dated, code, description = case
        return {"title": "Exact City Planning Board decision",
                "summary": f"{dated}. {description} This is evidence for that proposal only.",
                "source_url": CASES_URL+code}


def first_pass(zone, review, state, parcel):
    layers = review["layers"]
    refs = []
    if ref := case_reference(parcel):
        refs.append(ref)
    if zone:
        refs.append({"title": "Base map date",
                     "summary": "City polygon snapshot edited July 25, 2024. Verify later amendments and current project rules.",
                     "source_url": MAP})
    if not zone and review["base_shares"]:
        districts = ", ".join(f"{r['district']} ({r['approximate_pct']:g}%)" for r in review["base_shares"])
        refs.append({"title": "City base polygons do not identify one district",
                     "summary": f"Approximate mapped lot coverage: {districts}. Do not use the largest share as a lot-wide district.",
                     "source_url": SOURCE})
    if layers["coastal"]["status"] == "mapped_intersections":
        refs.append({"title": "Coastal flood design and review",
                     "summary": "For projects subject to §8.9, dwellings and most mechanical and electrical equipment must be above the projected 2070 flood elevation. Height is measured from that elevation; covered projects need C-ROD site plan review and sometimes separate §9.5 review. Existing-building thresholds and exemptions depend on the work. A parcel intersection is not a survey or a design elevation.",
                     "source_url": CROD_RULE,
                     "links": [{"name": "City projected water elevation viewer", "url":VIEWER}]})
        if zone.get("district") == "B5" or any(r["district"]=="B5" for r in review["base_shares"]):
            refs.append({"title": "Central Business (B5) applicability not established",
                         "summary": "Section 8.9 requires State approval of a compliance application that includes C-ROD in its model. The 2023 B5 approval predates C-ROD. The two map hits alone do not establish whether the trigger was met.",
                         "source_url": CROD_RULE,"links":[{"name":"Earlier State B5 approval","url":B5_LETTER}]})
    return {"status": "zoning_concept_only" if zone else "local_zoning_unverified",
            "base_district": zone.get("district"), "map_url": SOURCE, "base_concept": None,
            "conditional_paths": [], "geographic_overlay_check": layers["coastal"],
            "geographic_layer_checks": list(layers.values())+([state] if state else []),
            "salem_references": refs}
