"""Reproduce public Town of Medway January 8, 2026 townwide base geometry.

Requires GDAL CLI and the app's Shapely. Uses only the Town GeoPDF:
python scripts/extract_medway_zoning.py Zoning2026.pdf static_data/medway_jan2026_zoning.json.gz
"""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from shapely import make_valid, set_precision
from shapely.geometry import mapping, shape
from shapely.ops import unary_union

from extract_malden_zoning import polygonal

DIGEST = "0ccedae3d2edd4d7769376923bb2268e240af5db0922e03414de6f8264dd640e"
LAYER = "Map_Frame_5_Town-Wide_Zoning_AR1_Dissolve_Merge"
# Labels on the exact pinned Town map. Last two shapes are both OGVC.
CODES = ("AR1", "AR2", "AR3", "BI", "CB", "EI", "ER", "NC", "OGBP", "VC", "VR", "WI", "OGN", "OGVC", "OGVC")
TRANSFORM = (201282.8844022693, 3.6752161023444, 0.0001837111639287,
             881473.8496925611, 0.000090253445566, -3.67549800289344)


def extract(source):
    if hashlib.sha256(Path(source).read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Medway official PDF fingerprint changed")
    info = json.loads(subprocess.check_output(["gdalinfo", "-json", source]))
    if (info["size"] != [3456, 2592] or 'PROJCRS["NAD83 / Massachusetts Mainland"' not in info["coordinateSystem"]["wkt"]
            or any(abs(a-b) > 1e-7 for a,b in zip(TRANSFORM, info["geoTransform"], strict=True))):
        raise ValueError("Medway main map viewport changed")
    rows = json.loads(subprocess.check_output([
        "ogr2ogr", "-f", "GeoJSON", "/vsistdout/", source, LAYER, "-t_srs", "EPSG:3857",
    ]))["features"]
    shapes = {}
    for code, row in zip(CODES, rows, strict=True):
        obj = polygonal(make_valid(shape(row["geometry"])))
        if obj.geom_type not in {"Polygon", "MultiPolygon"} or obj.is_empty:
            raise ValueError(f"Unexpected Medway polygon {code}")
        shapes.setdefault(code, []).append(obj)
    districts = {}
    for code, group in shapes.items():
        obj = set_precision(unary_union(group).simplify(.30, preserve_topology=True), .02)
        if obj.is_empty or not obj.is_valid or obj.geom_type not in {"Polygon", "MultiPolygon"}:
            raise ValueError(f"Unusable Medway polygon {code}")
        districts[code] = mapping(obj)
    return {"crs": "EPSG:3857", "sha256": DIGEST, "districts": districts}


if __name__ == "__main__":
    src, dst = sys.argv[1:]
    blob = gzip.compress(json.dumps(extract(src), sort_keys=True, separators=(",", ":")).encode(), mtime=0)
    Path(dst).write_bytes(blob)
    print(len(blob))
