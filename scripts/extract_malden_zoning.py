"""Build the reviewed, historical Malden GeoPDF snapshot (offline only).

Requires PyMuPDF, Shapely and GDAL CLI with PROJ. Supply the exact official PDF:
https://www.cityofmalden.org/DocumentCenter/View/10358/FY2026_Zoning_Mappdf
Unexpected source versions must be reviewed, never silently refreshed.
"""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import fitz
import numpy as np
from shapely import make_valid, set_precision, transform
from shapely.affinity import affine_transform
from shapely.geometry import Polygon, box, mapping
from shapely.ops import unary_union

DIGEST = "1795b8b0196c1a8cf2b61acb415c81fae4e9ad86adeb02f1660351075646193a"
# Colors for this specific source. The opaque PDF RGB can differ slightly from the legend's printed chip.
STYLES = {
    (181,53,53):"CB", (255,190,232):"HB", (160,141,232):"I1", (185,139,223):"I2", (181,109,53):"NB",
    (30,160,170):"RQ1", (242,221,157):"RQ3", (255,255,224):"RA",
    (255,215,0):"RB", (255,165,0):"RC", (168,0,0):"RO",
}
# The crosshatched RQ2 boundary is read from its vector clip, not the tiled hatch marks.
# Mask it as unsupported until an independent RQ2 control is verified.
LEGEND_AND_CARTOUCHE = box(1440, 1328, 2570, 1692)


def polygonal(g):
    if g.geom_type in {"Polygon", "MultiPolygon"}:
        return g
    return unary_union([p for p in getattr(g, "geoms", ()) if p.geom_type in {"Polygon", "MultiPolygon"}])


def even_odd_polygon(items):
    """Close PDF subpaths; XOR their interiors as specified by this source."""
    rings, ring = [], []
    for item in items:
        kind, *points = item
        if kind not in {"l", "c"}:
            raise ValueError("Unexpected vector segment")
        points = [tuple(p) for p in points]
        if ring and points[0] != ring[-1]:
            rings.append(ring)
            ring = []
        if not ring:
            ring = [points[0]]
        if kind == "l":
            ring.append(points[1])
        else:
            p0,p1,p2,p3 = points
            for j in range(1, 13):
                t = j / 12
                u = 1 - t
                ring.append(tuple(u**3*a+3*u*u*t*b+3*u*t*t*c+t**3*d for a,b,c,d in zip(p0,p1,p2,p3)) if j < 12 else p3)
    if ring:
        rings.append(ring)
    result = Polygon()
    for r in rings:
        if len(r) >= 3:
            result = result.symmetric_difference(polygonal(make_valid(Polygon(r))))
    return polygonal(result)


def main(source, output):
    if hashlib.sha256(Path(source).read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Unexpected Malden source fingerprint")
    info = json.loads(subprocess.check_output(["gdalinfo", "-json", source]))
    if info["size"] != [2592, 1728] or "NAD83 / Massachusetts Mainland (ftUS)" not in info["coordinateSystem"]["wkt"]:
        raise ValueError("Unexpected Malden PDF geographic viewport")
    x0, a, b, y0, d, e = info["geoTransform"]
    page = fitz.open(source)[0]
    drawings = page.get_drawings(extended=True)
    zones = {}
    # Exact clip for this source revision, verified against its legend and paint order.
    rq2 = drawings[43]
    if rq2["type"] != "clip" or rq2["level"] != 5 or len(rq2["items"]) != 28:
        raise ValueError("Expected RQ2 mask not found")
    masked = even_odd_polygon(rq2["items"]).union(LEGEND_AND_CARTOUCHE)
    for path in drawings:
        seqno = path.get("seqno")
        if not isinstance(seqno, int) or not 1 <= seqno <= 135 or not path["fill"]:
            continue
        if not path["even_odd"]:
            raise ValueError("Unexpected base map fill rule")
        district = STYLES[tuple(round(c*255) for c in path["fill"])]
        g = even_odd_polygon(path["items"])
        zones.setdefault(district, []).append(g)
    if zones.keys() != set(STYLES.values()):
        raise ValueError("Base map path set changed")
    # RQ1 was painted before RQ3; where the two overlap, preserve uncertainty.
    # For any overlap between separately labeled base districts, preserve both
    # rather than guessing a paint order. The runtime rejects ambiguous parcels.
    in_order = {code: polygonal(unary_union(gs).difference(masked)) for code,gs in zones.items()}

    # Vectorized reprojection via one CLI call. Final projection is the same
    # Web Mercator used by the statewide tax-parcel polygon.
    coordinates = []
    def collect(xy):
        coordinates.extend(xy.tolist())
        return xy
    feet = {code: affine_transform(g, [a,b,d,e,x0,y0]) for code,g in in_order.items()}
    for g in feet.values():
        transform(g, collect)
    point_input = "".join(f"{x:.9f} {y:.9f}\n" for x,y in coordinates)
    converted = subprocess.run(["gdaltransform","-s_srs","EPSG:2249","-t_srs","EPSG:3857"],
                               input=point_input,text=True,capture_output=True,check=True)
    pairs = [tuple(map(float,line.split()[:2])) for line in converted.stdout.splitlines()]
    if len(pairs) != len(coordinates) or any(not (-8e6<x<-7e6 and 5e6<y<6e6) for x,y in pairs):
        raise ValueError("Unexpected Malden projected coordinates")
    projected = iter(pairs)
    def consume(xy):
        return np.asarray([next(projected) for _ in xy], dtype=float).reshape(-1, 2)
    result = {code: mapping(set_precision(transform(g, consume), 0.02))
              for code,g in feet.items() if not g.is_empty}
    payload = json.dumps({"sha256":DIGEST,"crs":"EPSG:3857","districts":result},
                         sort_keys=True,separators=(",",":")).encode()
    Path(output).write_bytes(gzip.compress(payload, mtime=0))


if __name__ == "__main__":
    main(*sys.argv[1:])
