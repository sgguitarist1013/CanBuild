"""Rebuild the Aug. 4, 2026 Waltham City reference polygons from the official PDF."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

import fitz  # PyMuPDF, extraction-only
from shapely import make_valid, set_precision
from shapely.affinity import affine_transform
from shapely.geometry import Polygon, mapping, shape
from shapely.ops import unary_union

from extract_malden_zoning import polygonal

DIGEST = "b3fcc5bf31d33451f8582f7abff3efb3fbcdbcbc6fda8fb8533a37a01267c0e4"
SCALE = 800 / 72  # printed 1 in = 800 US survey feet
PAGE = 2592
PALETTE = dict(zip(
    [(137,205,102),(245,122,182),(158,215,194),(225,225,225),(211,255,190),
     (255,127,127),(205,102,102),(115,178,255),(207,244,252),(255,255,0),
     (255,250,184),(224,199,112),(255,190,232),(230,152,0),(194,158,215),(255,235,175)],
    "BA BB BC C CR HR1 HR2 I LC RA1 RA2 RA3 RA4 RB RC RD".split(), strict=True))


def vectors(pdf, layer):
    return json.loads(subprocess.check_output(["ogr2ogr", "-f", "GeoJSON", "/vsistdout/",
        pdf, "Layers_Map_Frame_" + layer], stderr=subprocess.DEVNULL))["features"]


def extent_gap(a, b):
    return max(abs(x-y) for x, y in zip(a, b, strict=True))


def extract(pdf, boundary_path):
    if hashlib.sha256(Path(pdf).read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Waltham City PDF fingerprint changed")
    with fitz.open(pdf) as doc:
        page = doc[0]
        if len(doc) != 1 or tuple(page.rect) != (0, 0, PAGE, PAGE):
            raise ValueError("Unexpected City map page")
        draws = page.get_drawings(extended=True)
        legend_words = page.get_text("blocks")
    def color(d):
        return tuple(round(channel*255) for channel in d.get("fill") or [])
    fill = [(tuple(d["rect"]), color(d)) for d in draws
            if d.get("layer") == "Zoning Districts" and d.get("fill") is not None]
    legend = [(tuple(d["rect"]), color(d)) for d in draws
              if d.get("layer") == "Legend" and color(d) in PALETTE]
    for bbox, rgb in legend:
        x0, y0, x1, y1 = bbox
        adjacent = [word[4].strip() for word in legend_words
                    if 0 < word[0]-x1 < 14 and abs((word[1]+word[3]-y0-y1)/2) < 2]
        if len(adjacent) != 1 or not adjacent[0].endswith(f"({PALETTE[rgb]})"):
            raise ValueError("Symbol and adjacent label did not reconcile")
    if len(legend) != 16 or len(fill) != 169:
        raise ValueError("Unexpected number of City map symbols")
    boundary_json = json.loads(Path(boundary_path).read_text())
    if boundary_json.get("crs", {}).get("properties", {}).get("name") != "EPSG:2249" or len(boundary_json["features"]) != 1:
        raise ValueError("City GIS boundary must be in EPSG:2249")
    b = shape(boundary_json["features"][0]["geometry"])
    [page_boundary] = vectors(pdf, "boundary_polygon")
    a = polygonal(make_valid(shape(page_boundary["geometry"])))
    sx = (b.bounds[0]+b.bounds[2]-(a.bounds[0]+a.bounds[2])*SCALE)/2
    sy = (b.bounds[1]+b.bounds[3]-(a.bounds[1]+a.bounds[3])*SCALE)/2
    matrix = (SCALE,0,0,SCALE,sx,sy)
    projected = affine_transform(a, matrix)
    jaccard = projected.intersection(b).area / projected.union(b).area
    delta = projected.hausdorff_distance(b)
    if delta > 1.25 or jaccard < .9999:
        raise ValueError(f"City boundary alignment did not verify {delta}, {jaccard}")
    groups = defaultdict(list)
    unmatched = set(range(len(fill)))
    for row in vectors(pdf, "Zoning_Districts"):
        raw = shape(row["geometry"])
        lo_x,lo_y,hi_x,hi_y = raw.bounds
        target = (lo_x,PAGE-hi_y,hi_x,PAGE-lo_y)
        matches = [i for i in unmatched if extent_gap(target, fill[i][0]) < .15]
        if len(matches) != 1:
            raise ValueError("City PDF vector could not be matched to one color")
        i = matches[0]
        unmatched.remove(i)
        g = polygonal(make_valid(raw))
        if g.is_empty or abs(g.area-raw.area) > max(.01, g.area*.0003):
            raise ValueError("City vector geometry changed after validity repair")
        groups[PALETTE[fill[i][1]]].append(g)
    if unmatched or set(groups) != set(PALETTE.values()):
        raise ValueError("City map zoning groups changed")
    outline = []
    for row in vectors(pdf, "RiverFrontOverlay"):
        g = shape(row["geometry"])
        if g.geom_type == "LineString" and g.is_ring and len(g.coords) > 20:
            outline.append(g)
    if len(outline) != 1 or len(outline[0].coords) != 256:
        raise ValueError("Expected one separately mapped Riverfront outline")
    groups["Riverfront"] = [Polygon(outline[0].coords)]
    rows = []
    for key, regions in sorted(groups.items()):
        g = affine_transform(unary_union(regions),matrix)
        if g.is_empty or not g.is_valid or g.geom_type not in {"Polygon","MultiPolygon"}:
            raise ValueError("Unverified combined outline")
        rows.append({"type":"Feature","properties":{"zone":key},"geometry":mapping(g)})
    payload=json.dumps({"type":"FeatureCollection","features":rows}).encode()
    geojson = json.loads(subprocess.run(["ogr2ogr","-f","GeoJSON","/vsistdout/","/vsistdin/",
        "-s_srs","EPSG:2249","-t_srs","EPSG:3857"],input=payload,capture_output=True,check=True).stdout)
    shapes = {}
    for row in geojson["features"]:
        g = set_precision(shape(row["geometry"]).simplify(.15,preserve_topology=True), .01)
        if g.is_empty or not g.is_valid or g.geom_type not in {"Polygon","MultiPolygon"}:
            raise ValueError("Invalid projected City geometry")
        shapes[row["properties"]["zone"]] = mapping(g)
    return {"sha256":DIGEST,"crs":"EPSG:3857",
            "alignment_error_ft":round(delta,4),"boundary_overlap":round(jaccard,8),
            "districts":shapes}


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("pdf");p.add_argument("city_boundary_epsg2249");p.add_argument("output")
    a=p.parse_args()
    payload=extract(a.pdf,a.city_boundary_epsg2249)
    Path(a.output).write_bytes(gzip.compress(json.dumps(payload,sort_keys=True,separators=(",",":")).encode(),mtime=0))
