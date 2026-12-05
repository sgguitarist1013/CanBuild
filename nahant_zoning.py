"""Nahant exact fee evidence; adopted law, State atlas and coastal hazards stay separate."""
import math
import re

from shapely.affinity import scale
from shapely.errors import GEOSException
from shapely.ops import unary_union

from parcel_engine import street_tokens

BASE = "https://nahant.org/wp-content/uploads/2022/12/Nahant_Zoning_with_parcel_boundary_2_17_2010.pdf"
CODE = "https://nahant.org/wp-content/uploads/2023/01/ZONING-BYLAWS-2025_.pdf"
MAP = "https://nahant.org/wp-content/uploads/2025/09/NahantZoningMap_WithMOD.pdf"
AG = "https://massago.hylandcloud.com/231publicaccess/api/Document/AUxChZd9xMqTYAdc3ssKkcTnscM%C3%89KZD6HFYo9z5SwSGgiH8XWq6bk%C3%81KHXg%C3%810wjcNcLjS08L%C3%81RxLlHC8%C3%89Z%C3%89qhuJ4%3D/"
STATE = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=269"
ATLAS_DISTRICT = ("196MOD", "Multi-family Overlay District")
FEMA = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28"
FEMA_SOURCE = "https://www.fema.gov/flood-maps/national-flood-hazard-layer"
FLOOD_SCOPE = ("Current FEMA special flood hazard geography, separate from the July 16, 2014 Essex County "
               "panels and study named in Town §10. Compare the effective panel and amendments before applying local rules.")


def civic_parts(value):
    """Return raw-number query key, exact civic number and street; reject vacant '0'."""
    if not isinstance(value, str):
        return None
    m = re.fullmatch(
        r"([1-9][0-9]{0,5})(?:\s*[-–—]\s*([1-9][0-9]{0,5})|\s*([A-Z]))?\s+([A-Z][A-Z0-9 .]{0,117})",
        value.strip().upper(),
    )
    if not m:
        return None
    first, end, suffix, street = m.groups()
    if (end and int(end) <= int(first)) or re.search(r"\b(?:UNIT|APT|APARTMENT|SUITE)\b", street):
        return None
    number = f"{first}-{end}" if end else first
    return number, number + (suffix or ""), street


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"[0-9]{1,3}-0-[0-9]{1,4}", str(lot or ""))
                and re.fullmatch(r"M_[0-9]{6}_[0-9]{6}", str(loc or "")))


def exact_fee(parcel):
    lot = parcel.get("parcel_number")
    return (parcel.get("type") == "FEE" and lot == parcel.get("full_number")
            and parcel_ids(lot, parcel.get("loc_id"))
            and bool(civic_parts(parcel.get("assessor_site_address"))))


def state_match(a, parts):
    site = civic_parts(a.get("SITE_ADDR"))
    return bool(site and a.get("CITY") == "NAHANT" and a.get("ADDR_NUM") == parts[0] == site[0]
                and parts[1] == site[1]
                and street_tokens(parts[2]) == street_tokens(site[2]) == street_tokens(a.get("FULL_STR")))


def flood_result(projected, rows, error, esri_polygon):
    out = {"name": "FEMA special flood hazard areas", "source_url": FEMA_SOURCE,
           "scope_note": FLOOD_SCOPE, "status": "unavailable", "mapped_overlays": []}
    if error:
        return out
    try:
        groups = {}
        for row in rows:
            a = row["attributes"]
            zone = a.get("FLD_ZONE")
            if (a.get("SFHA_TF") != "T" or a.get("DFIRM_ID") != "25009C"
                    or zone not in {"A", "AE", "AH", "AO", "A99", "AR", "V", "VE"}):
                raise ValueError("Unexpected Nahant flood data")
            g = esri_polygon(row["geometry"])
            if (g.is_empty or not g.is_valid or g.geom_type not in {"Polygon", "MultiPolygon"}
                    or not all(math.isfinite(v) for v in g.bounds)):
                raise ValueError("Unexpected flood polygon")
            clipped = projected.intersection(g)
            if clipped.area > 0:
                groups.setdefault(zone, []).append(clipped)
        hits = []
        for zone, geometries in sorted(groups.items()):
            share = min(1, unary_union(geometries).area / projected.area)
            hits.append({"name": f"FEMA Zone {zone}", "parcel_overlap_pct": round(100*share,4),
                         "intersection": "most_or_all" if share >= .98 else "part" if share >= .02 else "boundary_or_sliver",
                         "rule_url": CODE + "#page=88",
                         "effect": "Compare the effective panel with the Town's incorporated map and check any applicable development permit."})
        out.update(status="mapped_intersections" if hits else "none_in_this_layer", mapped_overlays=hits)
    except (GEOSException, TypeError, AttributeError, KeyError, ValueError):
        pass
    return out


async def coastal_screen(client, lot, latitude, fetch_layer, esri_polygon):
    factor = 3.280839895 * math.cos(math.radians(latitude))
    if lot.is_empty or not lot.is_valid or lot.area <= 0 or not 2 < factor < 3:
        raise ValueError("Invalid Nahant fee polygon")
    projected = scale(lot, xfact=1/factor, yfact=1/factor, origin=(0, 0))
    box = ",".join(f"{v:.3f}" for v in projected.buffer(.35).bounds)
    rows, error = await fetch_layer(client, FEMA, box, "FLD_ZONE,SFHA_TF,DFIRM_ID",
                                    timeout=11, where="SFHA_TF='T'", envelope=True, require_3857=True)
    return flood_result(projected, rows, error, esri_polygon)


def first_pass(parcel, state, coastal=None):
    if not exact_fee(parcel):
        return None
    refs = [{"title": "Nahant conventional zoning map, reference only", "source_url": BASE,
             "summary": "The 2010 Town map is historical. Current base zoning and other local overlays are not verified."}]
    hits = (state or {}).get("mapped_overlays", [])
    if len(hits) == 1 and hits[0].get("district_key") == ATLAS_DISTRICT[0]:
        refs.extend([
            {"title": "Adopted Nahant §16 multifamily district", "source_url": CODE + "#page=109",
             "summary": "Town Meeting adopted the bylaw and map on November 19, 2025. The Attorney General approved both articles. "
                        "The State compliance geography added abutting rights-of-way. A State overlap, even if it covers most of a lot, "
                        "does not show site eligibility or make the entire lot subject to the overlay.",
             "links": [{"name": "Signed February 23, 2026 Attorney General decision, Case 12130", "url": AG},
                       {"name": "Separate January 22, 2026 State compliance letter", "url": STATE},
                       {"name": "Town overlay map exhibit", "url": MAP}]},
            {"title": "District standards only, no parcel yield", "source_url": CODE + "#page=111",
             "summary": "Qualifying multifamily is by right up to 16 dwellings per acre, with Planning Board site plan review, "
                        "subject to the 84-unit district-wide total including built or permitted dwellings. Remaining capacity is not verified. "
                        "A separate ZBA special permit route allows up to 25 dwellings per acre with at least 25% affordable and a "
                        "128-unit district-wide total, not 128 additional units. District dimensions include a 5-acre minimum lot, "
                        "75 ft frontage, 25/10/20 ft front/side/rear setbacks, 2.5 stories and 30 ft height, and 0.45 FAR. "
                        "These standards are not a statement that this parcel qualifies."},
        ])
    _, number, street = civic_parts(parcel["assessor_site_address"])
    if ((parcel["parcel_number"], parcel["loc_id"], number) == ("24-0-48", "M_246595_909066", "96")
            and street_tokens(street) == ["NAHANT", "ROAD"]):
        refs.append({"title": "Exact historical Life Saving Station amendment", "source_url": CODE + "#page=24",
                     "summary": "Article 18 rezoned this exact property from NR to B-1 in 2009, with Attorney General approval in January 2010. "
                                "This dated amendment is not confirmation of current zoning or a rule for nearby parcels."})
    layers = []
    if isinstance(coastal, dict) and coastal.get("source_url") == FEMA_SOURCE:
        layers.append(coastal)
        if coastal.get("mapped_overlays"):
            refs.append({"title": "Separate Nahant §10 floodplain review", "source_url": CODE + "#page=88",
                         "summary": "The Town lists development permit review under §10 and names the July 16, 2014 Essex County "
                                    "flood maps and study. Check the mapped portion and effective panel; this does not establish local jurisdiction across the lot."})
    if state:
        layers.append(state)
    return {"status": "local_zoning_unverified", "base_district": None, "base_concept": None,
            "map_url": BASE, "conditional_paths": [], "nahant_references": refs, "geographic_layer_checks": layers}
