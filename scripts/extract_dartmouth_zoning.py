"""Build a Dartmouth reference from the official PDF and bounded MassGIS WFS captures.

Arguments: Town PDF, State base GeoJSON, overlay capture directory, output gzip.
The captures are the WFS 2.0.0 GetFeature responses (EPSG:4326, application/json);
the four overlay files must have names overlay-LP/FC/WF/MO.json.
"""
import gzip
import hashlib
import json
from math import asinh, radians, tan
from pathlib import Path
import subprocess
import sys

import numpy as np
from shapely import make_valid, set_precision, transform
from shapely.geometry import mapping, shape
from shapely.ops import unary_union

DIGEST = "74fcf4bcb899837ad89b743bcb82c5d29088e9554a431f998b77c8b7d228a603"
LAYER = "Layers_Zoning_Districts"
CODES = {"BC-MU", "GB", "GI", "GR", "LB", "LI", "MI", "NB", "OI", "OP", "SR-A", "SR-B", "SR-C", "VB"}
OVERLAYS = {"LP": 1, "FC": 2, "WF": 1, "MO": 2}
BASE = "GISDATA.M72_ZONING_POLY"


def polygonal(g):
    if g.geom_type in {"Polygon", "MultiPolygon"}:
        return g
    return unary_union([p for p in getattr(g, "geoms", ()) if p.geom_type in {"Polygon", "MultiPolygon"}])


def feature_rows(path, dataset, count):
    raw = json.loads(Path(path).read_text())
    rows = raw["features"]
    if (raw.get("numberMatched") != count or len(rows) != count
            or raw.get("crs", {}).get("properties", {}).get("name") != "urn:ogc:def:crs:EPSG::4326"
            or not all(str(r.get("id", "")).startswith(dataset + ".") for r in rows)):
        raise ValueError(f"{dataset}: unverified response")
    return rows


def verified_polygon(r):
    g = polygonal(make_valid(shape(r["geometry"])))
    if g.is_empty or not g.is_valid:
        raise ValueError("Empty or invalid MassGIS source polygon")
    x,y,X,Y = g.bounds
    if not (-71.11 < x <= X < -70.88 and 41.49 < y <= Y < 41.75):
        raise ValueError("Map geography outside Dartmouth")
    return g


def encode(g):
    p = transform(g, lambda coords: np.array([(6378137*radians(x), 6378137*asinh(tan(radians(y)))) for x,y in coords]))
    p = polygonal(make_valid(p))
    p = set_precision(p.simplify(.65, preserve_topology=True), .02)
    if p.is_empty or not p.is_valid:
        raise ValueError("Missing projected geometry")
    return mapping(p)


def extract(town_pdf, base_file, directory):
    if hashlib.sha256(Path(town_pdf).read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Official Dartmouth Town PDF changed")
    pdf = json.loads(subprocess.check_output([
        "ogr2ogr", "-f", "GeoJSON", "/vsistdout/", town_pdf, LAYER, "-t_srs", "EPSG:4326",
    ]))
    if len(pdf["features"]) != 357:
        raise ValueError("Dartmouth main Town map layer changed")
    base = {}
    for r in feature_rows(base_file, BASE, 22):
        base.setdefault(r["properties"]["zone_distr"], []).append(verified_polygon(r))
    state = {code: unary_union(polys) for code,polys in base.items()}
    if set(state) != CODES:
        raise ValueError("Unexpected Dartmouth base zones")
    town = {code: [] for code in CODES}
    for r in pdf["features"]:
        if r["geometry"]["type"] not in {"Polygon", "MultiPolygon"}:
            continue
        rendered = polygonal(make_valid(shape(r["geometry"])))
        if rendered.is_empty or rendered.area < 1e-10:
            continue  # Ignore degenerate stipple/display marks, not district fills.
        p = verified_polygon(r)
        scores = sorted((p.intersection(g).area/p.area,c) for c,g in state.items() if p.intersects(g))
        if scores and scores[-1][0] >= .95:
            town[scores[-1][1]].append(p)
    matches = {}
    for code in sorted(CODES):
        town_fill = unary_union(town[code])
        overlap = polygonal(make_valid(town_fill.intersection(state[code])))
        if overlap.is_empty or min(overlap.area/town_fill.area, overlap.area/state[code].area) < .98:
            raise ValueError(f"{code} Town/State agreement changed")
        matches[code] = encode(overlap)
    overlays = {}
    for name,count in OVERLAYS.items():
        dataset = f"GISDATA.M72_ZONING_{name}_OL_POLY"
        rows = feature_rows(Path(directory)/f"overlay-{name}.json",dataset,count)
        overlays[name] = encode(unary_union([verified_polygon(row) for row in rows]))
    return {"pdf_sha256": DIGEST, "crs": "EPSG:3857", "districts": matches, "overlays": overlays}


if __name__ == "__main__":
    pdf, base_file, directory, output = sys.argv[1:]
    payload = extract(pdf,base_file,directory)
    compressed = gzip.compress(json.dumps(payload,sort_keys=True,separators=(",",":")).encode(),mtime=0)
    Path(output).write_bytes(compressed)
    print(len(compressed))
