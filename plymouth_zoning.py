"""Exact Plymouth parcel joins and separately dated Town/State zoning geography."""
import math
import re

from shapely.ops import unary_union

from parcel_engine import street_tokens

ROOT = "https://services2.arcgis.com/5phvNdCsUqFxfh67/arcgis/rest/services/"
SOURCE = ROOT + "Zoning/FeatureServer/2"
PARCEL = ROOT + "Parcels_Polygon/FeatureServer/0"
MAP = "https://top.maps.arcgis.com/home/item.html?id=ebb98dc9c39c43e7b6fcd63bf073a437"
CODE = "https://www.plymouth-ma.gov/DocumentCenter/View/7334/Zoning-Bylaw-October-2025-PDF"
MOD = CODE + "#page=125"
TOWN_CHANGE = "https://www.plymouth-ma.gov/DocumentCenter/View/9328/Fall-2025-Town-Meeting-Book#page=191"
MAP_DATE = "2023-10-31"
BASE = set("R-20MF R-25 R-20SL R-20MD GC NC LI TC RR WF MC R-40 HC AP LI/WF D/H AC".split())
OVERLAY = ROOT + "Zoning_Overlays/FeatureServer/"
AQUIFER = ROOT + "Aquifer_Protection_WFL1/FeatureServer/"
# Each row checks a single published extent; a hit is not necessarily eligible.
LAYERS = {
    "obery": (OVERLAY+"18", "Obery Street Overlay District", "Section 206-4 adds specified municipal, office and banking uses. Underlying requirements otherwise remain; single-family dwellings on 10,000-square-foot lots are a special-permit path, not by right."),
    "smart_growth": (OVERLAY+"16", "40R Smart Growth Overlay", "Section 206-3 is distinct from Section 3A. Check the applicable 40R subdistrict and review."),
    "smart_growth_subdistricts": (OVERLAY+"3", "40R subdistrict polygons", "Check the named Town subdistrict against §206-3; a polygon does not establish development rights."),
    "historic": (OVERLAY+"5", "Historic District", "Check separate historic review before assuming demolition or construction is allowed."),
    "wastewater": (OVERLAY+"6", "Municipal Wastewater Overlay District", "Check §206-5 separately; map overlap does not establish service or capacity."),
    "five_story": (OVERLAY+"7", "Five-Story Overlay", "Geographic reference only. No five-story height allowance is established by this match."),
    "buttermilk": (OVERLAY+"4", "Buttermilk Bay Overlay", "Check the separate applicable water and dimensional rules; this is not clearance."),
    "zone_i": (AQUIFER+"4", "Aquifer Protection Area 1 / Zone I", "Check §206-1 and the applicable well protection restrictions separately."),
    "zone_ii": (AQUIFER+"2", "Aquifer Protection Area 2 / Zone II", "Check §206-1 well protection limits; a mapped intersection is not clearance."),
    "future_well": (AQUIFER+"3", "Aquifer Protection Area 2 / planned well", "Mapped planned well protection; check §206-1 before assuming a use is permitted."),
    "contributing": (AQUIFER+"1", "Aquifer Protection Area 3 / contributing area", "Check §206-1 contributing-area rules; do not apply the rules for a different zone."),
}


def parcel_ids(parcel):
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    if (parcel.get("type") == "FEE" and lot == parcel.get("full_number")
            and re.fullmatch(r"\d{3}[A-Z]?-\d{3}-\d{3}[A-Z]?-\d{3}[A-Z]?", str(lot or ""))
            and re.fullmatch(r"F_\d{6}_\d{7}", str(loc or ""))):
        return lot, loc


def civic(value):
    if not isinstance(value, str):
        return None
    m = re.fullmatch(r"([1-9]\d{0,5}[A-Z]?)\s+([A-Z0-9 .'-]+)", " ".join(value.upper().split()))
    if not m:
        return None
    street = tuple(street_tokens(m[2]))
    return (m[1], street) if street else None


def town_match(attrs, parcel):
    ids = parcel_ids(parcel)
    expected = civic(parcel.get("assessor_site_address"))
    return bool(ids and expected and attrs.get("parcels_polygon_MAP_PAR_ID") == ids[0]
                and attrs.get("parcels_polygon_POLY_TYPE") in {None, "", "FEE"}
                and attrs.get("CAMA_CondoUnit") in {None, ""}
                and civic(f"{attrs.get('CAMA_Street') or ''} {attrs.get('CAMA_StreetName') or ''}") == expected)


def empty_review():
    return {"source_url": SOURCE, "fee_matched": False, "district": None, "state": "unavailable", "layers": {}}


def _shares(rows, geometry, key):
    if rows is None:
        return None
    clips = {}
    allowed = BASE if key == "base" else {"Court Street", "Coastal", "Coastal Renovation"}
    for attrs, shape, _ in rows:
        code = (attrs.get("CODE") if key == "base" else attrs.get("SubDistrict_Name")
                if key == "smart_growth_subdistricts" else LAYERS[key][1])
        if key in {"base", "smart_growth_subdistricts"} and (not isinstance(code, str) or code not in allowed):
            return None
        clip = shape.intersection(geometry)
        if clip.area > 0:
            clips.setdefault(code, []).append(clip)
    return {label: min(1, unary_union(shapes).area / geometry.area) for label, shapes in clips.items()}


def map_review(base, layers, geometry):
    review = empty_review()
    districts = _shares(base, geometry, "base")
    review["fee_matched"] = True
    if districts is not None:
        eligible = [code for code, share in districts.items() if share >= .98]
        if len(eligible) == 1 and sum(s for k, s in districts.items() if k != eligible[0]) < .005:
            review.update(state="dated_match", district=eligible[0])
        else:
            review["state"] = "split_or_unmatched"
    review["layers"] = {key: _shares(layers.get(key), geometry, key) for key in LAYERS}
    return review


def first_pass(review, state_layer):
    fee = review.get("source_url") == SOURCE and review.get("fee_matched") is True
    checks, refs = [], []
    for key, (url, name, effect) in LAYERS.items():
        data = (review.get("layers") or {}).get(key)
        allowed = {"Court Street", "Coastal", "Coastal Renovation"} if key == "smart_growth_subdistricts" else {name}
        valid = (fee and isinstance(data, dict) and set(data) <= allowed
                 and all(type(s) in (int, float) and math.isfinite(s) and 0 < s <= 1 for s in data.values()))
        hits = [{"name": label, "intersection": "most_or_all" if s >= .98 else "part" if s >= .02 else "boundary_or_sliver",
                 "effect": effect, "rule_url": CODE} for label, s in sorted(data.items())] if valid else []
        checks.append({"name": name, "source_url": url, "mapped_overlays": hits,
                       "status": "mapped_intersections" if hits else "none_in_this_layer" if valid else "unavailable",
                       "scope_note": ("January 2026 Town aquifer layer; no blanket environmental clearance." if url.startswith(AQUIFER)
                                      else "October 2023 Town GIS snapshot only; later boundary changes and project applicability are not cleared.")})
    if fee and review.get("state") == "split_or_unmatched":
        refs.append({"title": "No single Town base district established", "source_url": SOURCE,
                     "summary": "The October 2023 Town GIS snapshot splits the lot or does not cover it sufficiently; no single base district or dimensional rule is assigned."})
    if state_layer:
        checks.append(state_layer)
        if any("State atlas label" in hit.get("effect", "") for hit in state_layer.get("mapped_overlays", [])):
            refs.append({"title": "Plymouth Section 3A labels need reconciliation", "source_url": TOWN_CHANGE,
                         "summary": "The Town identifies Subdistrict 3 as Plaza Way and Subdistrict 4 as Pinehills. The State atlas reverses the names on those geometries. Compare the Town amendment maps before applying the local subdistrict rules."})
    return {"status": "local_zoning_unverified", "base_district": None, "base_concept": None, "map_url": MAP,
            "conditional_paths": [], "plymouth_references": refs, "geographic_overlay_check": checks[0],
            "geographic_layer_checks": checks}
