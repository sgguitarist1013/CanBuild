"""Independent, on-demand FEMA special flood hazard geography for Essex County."""
import math

from shapely.affinity import scale
from shapely.errors import GEOSException
from shapely.ops import unary_union

FEMA = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28"
FEMA_SOURCE = "https://www.fema.gov/flood-maps/national-flood-hazard-layer"

def flood_result(projected, rows, error, esri_polygon, *, scope, rule_url):
    out = {"name": "FEMA special flood hazard areas", "source_url": FEMA_SOURCE,
           "scope_note": scope, "status": "unavailable", "mapped_overlays": []}
    if error:
        return out
    try:
        groups = {}
        for row in rows:
            a = row["attributes"]
            zone = a.get("FLD_ZONE")
            if (a.get("SFHA_TF") != "T" or a.get("DFIRM_ID") != "25009C"
                    or zone not in {"A", "AE", "AH", "AO", "A99", "AR", "V", "VE"}):
                raise ValueError("Unexpected Essex flood data")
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
                         "rule_url": rule_url,
                         "effect": "Compare the effective panel with the Town's incorporated map and check any applicable development permit."})
        out.update(status="mapped_intersections" if hits else "none_in_this_layer", mapped_overlays=hits)
    except (GEOSException, TypeError, AttributeError, KeyError, ValueError):
        pass
    return out


async def coastal_screen(client, lot, latitude, fetch_layer, esri_polygon, *, scope, rule_url):
    factor = 3.280839895 * math.cos(math.radians(latitude))
    if lot.is_empty or not lot.is_valid or lot.area <= 0 or not 2 < factor < 3:
        raise ValueError("Invalid Essex fee polygon")
    projected = scale(lot, xfact=1/factor, yfact=1/factor, origin=(0, 0))
    box = ",".join(f"{v:.3f}" for v in projected.buffer(.35).bounds)
    rows, error = await fetch_layer(client, FEMA, box, "FLD_ZONE,SFHA_TF,DFIRM_ID",
                                    timeout=11, where="SFHA_TF='T'", envelope=True, require_3857=True)
    return flood_result(projected, rows, error, esri_polygon, scope=scope, rule_url=rule_url)
