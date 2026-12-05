"""Extract a dated reference from the Town's legend-verified official GeoPDF."""
import gzip
import hashlib
import json
import re
from pathlib import Path
import subprocess
import sys

from shapely import make_valid
from shapely.geometry import Polygon, shape
from shapely.ops import unary_union

from extract_dartmouth_zoning import encode, polygonal

DIGEST = "d201055a48bbfe6d7a4a6ede3db67bb04b2680f30183f6f2239fe88b57d941da"
COLORS = dict(zip(
    "FFF7B3 FFFF00 BAA400 FFAE00 CCFFCC FA9898 FCCCCC FEEAEA 9DB1C7 52D1FF BE7DFA E4CDFA FBEAFE".split(),
    "R-2 R-3 R-4 NCD POS B-1 B-2 POP HT MSD I-1 I-2 PIP".split(), strict=True,
))


def read_features(pdf, *options):
    cmd = ["ogr2ogr", "-f", "GeoJSON", "/vsistdout/", pdf, *options, "-t_srs", "EPSG:4326"]
    return json.loads(subprocess.check_output(cmd))["features"]


def extract(pdf):
    if hashlib.sha256(Path(pdf).read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Town map edition changed")
    rows = read_features(pdf, "-sql", "SELECT OGR_STYLE FROM Layers_New_Group_Layer_ZoningCombined2023")
    if len(rows) != 3180:
        raise ValueError("Unexpected Weymouth map layer")
    groups = {code: [] for code in COLORS.values()}
    for row in rows:
        g = row.get("geometry")
        if not g or g["type"] not in {"Polygon", "MultiPolygon"}:
            continue
        color = re.search(r"BRUSH\(fc:#([0-9A-F]{6})\)", row["properties"].get("OGR_STYLE") or "")
        if color and color[1] in COLORS:
            p = polygonal(make_valid(shape(g)))
            if not p.is_empty:
                groups[COLORS[color[1]]].append(p)
    overlays = {}
    for name, layer in (("groundwater", "GrndWaterProtArea"), ("watershed", "WatershedProtectArea")):
        feature, = read_features(pdf, "Layers_" + layer)
        ring = shape(feature["geometry"])
        if ring.geom_type != "LineString" or not ring.is_ring:
            raise ValueError("Not a closed Town overlay ring")
        overlays[name] = encode(Polygon(ring))
    return {
        "pdf_sha256": DIGEST, "crs": "EPSG:3857", "overlays": overlays,
        "districts": {k: encode(unary_union(v)) for k,v in groups.items()},
    }


if __name__ == "__main__":
    pdf, output = sys.argv[1:]
    Path(output).write_bytes(gzip.compress(json.dumps(extract(pdf), sort_keys=True, separators=(",", ":")).encode(), mtime=0))
