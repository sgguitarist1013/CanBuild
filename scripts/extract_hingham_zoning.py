"""Extract the reviewed April 2024 Hingham base map; no overlay or current-law inference.

Run with PyMuPDF, Shapely and GDAL CLI on the exact linked Town PDF:
python scripts/extract_hingham_zoning.py INPUT.pdf static_data/hingham_2024_zoning.json.gz
"""
import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import fitz
import numpy as np
from shapely import set_precision, transform
from shapely.affinity import affine_transform
from shapely.geometry import mapping
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hingham_zoning import DISTRICTS, SOURCE_FINGERPRINT
from extract_malden_zoning import even_odd_polygon, polygonal

STYLES = {
    (230, 197, 197): "BA", (255, 130, 130): "BB", (230, 64, 64): "BR",
    (221, 207, 230): "I", (198, 178, 209): "IP", (204, 204, 204): "LIP",
    (247, 126, 219): "OP", (192, 214, 167): "OOS", (255, 255, 210): "RA",
    (255, 230, 155): "RB", (219, 205, 158): "RC", (230, 230, 101): "RD",
    (245, 202, 118): "RE", (0, 11, 255): "WB", (102, 124, 196): "WR",
}
VIEWPORT = (246234.03860049692, 2.159014177173174, -0.0000200417907489,
            892244.2132118677, 0.0000776009521959, -2.1589485547555607)


def main(source, output):
    if hashlib.sha256(Path(source).read_bytes()).hexdigest() != SOURCE_FINGERPRINT:
        raise ValueError("Unexpected Hingham source fingerprint")
    info = json.loads(subprocess.check_output(["gdalinfo", "-json", source]))
    if (info["size"] != [4800, 7200] or
            any(abs(a - b) > 1e-7 for a, b in zip(VIEWPORT, info["geoTransform"], strict=True)) or
            subprocess.check_output(["gdalsrsinfo", "-o", "epsg", source]).strip() != b"EPSG:26986"):
        raise ValueError("Unexpected Hingham geographic viewport")
    with fitz.open(source) as doc:
        if len(doc) != 1 or tuple(doc[0].rect) != (0, 0, 2304, 3456):
            raise ValueError("Unexpected PDF page bounds")
        paths = [p for p in doc[0].get_drawings(extended=True)
                 if p.get("layer") == "Zoning_2024" and p.get("fill") is not None]
    if len(paths) != 85:
        raise ValueError("Unexpected Hingham base-path count")
    x0, a, b, y0, d, e = VIEWPORT
    scale = 25 / 12  # Published raster pixels per PDF point on both axes.
    zones = {}
    for path in paths:
        if (path.get("fill_opacity") != 1 or not path.get("even_odd")
                or any(segment[0] != "l" for segment in path["items"])):
            raise ValueError("Unexpected opaque base fill")
        code = STYLES[tuple(round(c * 255) for c in path["fill"])]
        zones.setdefault(code, []).append(even_odd_polygon(path["items"]))
    if set(zones) != set(DISTRICTS):
        raise ValueError("Unexpected Hingham district set")

    result = {}
    for code, paths in zones.items():
        region = affine_transform(polygonal(unary_union(paths)),
                                  [a * scale, b * scale, d * scale, e * scale, x0, y0])
        coordinates = []
        def collect(xy):
            coordinates.extend(xy.tolist())
            return xy
        transform(region, collect)
        translated = subprocess.run(["gdaltransform", "-s_srs", "EPSG:26986", "-t_srs", "EPSG:3857"],
                                    input="".join(f"{x:.9f} {y:.9f}\n" for x, y in coordinates),
                                    text=True, capture_output=True, check=True)
        pairs = [tuple(map(float, line.split()[:2])) for line in translated.stdout.splitlines()]
        if len(pairs) != len(coordinates) or any(not (-8e6 < x < -7e6 and 5e6 < y < 6e6) for x, y in pairs):
            raise ValueError("Unexpected Hingham projected coordinates")
        projected = iter(pairs)
        def consume(xy):
            return np.asarray([next(projected) for _ in xy], dtype=float).reshape(-1, 2)
        geometry = set_precision(transform(region, consume).simplify(0.25, preserve_topology=True), 0.02)
        if geometry.is_empty or not geometry.is_valid or geometry.geom_type not in {"Polygon", "MultiPolygon"}:
            raise ValueError("Invalid Hingham projected district")
        result[code] = mapping(geometry)
    payload = json.dumps({"sha256": SOURCE_FINGERPRINT, "crs": "EPSG:3857", "districts": result},
                         sort_keys=True, separators=(",", ":")).encode()
    Path(output).write_bytes(gzip.compress(payload, mtime=0))


if __name__ == "__main__":
    main(*sys.argv[1:])
