"""A source-linked zoning screen, independent of financial release gates."""
from municipal_zoning import CAMBRIDGE_OVERLAY_SOURCE, SOMERVILLE_PARCEL_SCREENS

SOM_OVERLAY = SOMERVILLE_PARCEL_SCREENS[0][1]
CAM_MULTI = "https://www.cambridgema.gov/cdd/projects/zoning/multifamilyhousing"
CAM_AHO = "https://www.cambridgema.gov/cdd/housing/housingdevelopment/aho"
SOM_AH = ("https://online.encodeplus.com/regs/somerville-ma/doclibrary.aspx"
          "?id=97ec2981-fdc2-407a-b6fb-8b75157f0a29#page=2")
CAM_HARVARD = "https://library.municode.com/ma/cambridge/codes/zoning_ordinance?nodeId=ZOOR_ART20.000OVDI_20.50HASQ"


def first_pass(municipality, public, raw_constraints):
    record = public.get("parcel_record") or {}
    zone = public.get("mapped_zoning") or {}
    if record.get("match") != "verified_address" or not zone.get("district"):
        return None
    rule = public.get("base_zoning_unit_rule") or {}
    basis = rule.get("basis")
    district = zone["district"].strip().upper()
    concept = None
    paths = []
    layer = {"status": "not_checked", "mapped_overlays": []}
    if municipality == "CAMBRIDGE":
        mapped = public.get("cambridge_overlay_map") or {}
        state = mapped.get("status")
        layer.update(name="Cambridge zoning overlay layer", source_url=CAMBRIDGE_OVERLAY_SOURCE,
                     status=state if state in {"mapped_intersections", "none_in_this_layer", "unavailable"} else "not_checked")
        for hit in mapped.get("intersections", []) if state == "mapped_intersections" else []:
            item = {k: hit[k] for k in ("name", "article", "intersection") if k in hit}
            if (str(hit.get("name")).strip().lower() in {"harvard square", "harvard square overlay district"}
                    and hit.get("intersection") in {"part", "most_or_all"}):
                item.update(effect="Article 20.50 can change dimensional limits and trigger additional development review.",
                            rule_url=CAM_HARVARD)
            layer["mapped_overlays"].append(item)
        paths.append({"name": "100% Affordable Housing Overlay · §11.207",
                      "summary": "Separate citywide rules for permanently affordable projects. It can change dimensional and review standards; do not apply its allowances to a market-rate concept.",
                      "source_url": CAM_AHO})
        if district in {"C-1", "RESIDENCE C-1"} and basis == "no_base_residential_lot_area_per_unit":
            concept = {"summary": "Multifamily housing is allowed by the base district, generally up to four stories and 45 ft. No residential lot-area-per-unit cap. Setbacks, open space, design and the inclusionary threshold still matter.",
                       "source_url": CAM_MULTI}
            paths.append({"name": "Six-story inclusionary path",
                          "summary": "Separate base-code path requires a lot of at least 5,000 sq ft and inclusionary compliance." +
                                     (" Both available lot-area estimates are below 5,000 sq ft." if
                                      rule.get("approximate_lot_area_screen") == "below_threshold" else ""),
                          "source_url": CAM_MULTI})
    elif municipality == "SOMERVILLE":
        rows = [r for r in raw_constraints if r.get("source_url") == SOM_OVERLAY]
        state = rows[0].get("status") if len(rows) == 1 else None
        layer.update(name="Somerville zoning overlay polygon layer", source_url=SOM_OVERLAY,
                     status={"mapped intersection": "mapped_intersections",
                             "no mapped intersection": "none_in_this_layer"}.get(state, "unavailable"))
        if state == "mapped intersection":
            labels = [x[:120] for x in rows[0].get("labels", []) if isinstance(x, str) and x.strip()]
            layer["mapped_overlays"] = [{"name": x, "intersection": "possible_boundary"} for x in labels[:20]]
        if district in {"NR", "NEIGHBORHOOD RESIDENCE"} and basis == "principal_building_type":
            concept = {"summary": "A detached triple-decker is a base building type, up to three stories and three units in that building type. That is neither a parcel-wide cap nor proof of existing units or room for redevelopment.",
                       "source_url": rule["source_url"]}
            paths.append({"name": "Affordable Housing overlay · §8.1",
                          "summary": "A separate path in Neighborhood Residence for projects where all dwellings qualify as affordable. It can change building types, unit limits and dimensions; it does not increase market-rate capacity." +
                                     (" The City parcel layer also flags it separately from the polygon check." if
                                      (public.get("affordable_overlay_screen") or {}).get("status") == "parcel_layer_flag" else ""),
                          "source_url": SOM_AH})
    elif municipality == "ARLINGTON" and basis == "arlington_b5_base_lot_area_per_unit":
        concept = {"summary": "The base townhouse or apartment rule uses 550 sq ft of land per dwelling, with separate lot and frontage minimums. The multifamily overlay can change that calculation.",
                   "source_url": rule["source_url"]}
        s = rule.get("screen")
        layer.update(name="Arlington multifamily overlay check", source_url=rule["overlay_rules_url"],
                     status="unavailable" if s == "overlay_unresolved" else
                     "mapped_intersections" if s in {"mapped_multifamily_overlay", "other_mapped_overlay"} else "none_in_this_layer")
        if s == "mapped_multifamily_overlay":
            layer["mapped_overlays"] = [{"name": "Multifamily overlay",
                                          "effect": "If the project qualifies and elects this path, the B5 lot-area divisor does not apply.",
                                          "rule_url": rule["overlay_rules_url"]}]
    return {"status": "zoning_concept_only", "base_district": zone["district"],
            "map_url": zone["source_url"], "base_concept": concept,
            "geographic_overlay_check": layer, "conditional_paths": paths}
