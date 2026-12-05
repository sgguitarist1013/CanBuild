"""Extract the dated Quincy City map's colored zoning shapes via GDAL."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from shapely import make_valid, set_precision
from shapely.geometry import mapping, shape
from shapely.ops import unary_union

from extract_malden_zoning import polygonal

DIGEST = "91d8bd9788adbb20d00e7cc8a6d0b499af20ce7cf1f90c5cb141712854773591"
LAYER = "Layers_Zoning_shp"
LABELS = dict(zip("FEA4A4 CDFCEA B2AE79 48B984 00DFFD 837EB9 FDA768 FEFAC2 C2FEC2 777777 810000 016300 BF9A42".split(),
                  "BUS-A BUS-B BUS-C IND-A IND-B OS PUD QCZD-10 QCZD-15 RES-A RES-B RES-C RES-D".split(), strict=True))


def extract(source):
    if hashlib.sha256(Path(source).read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Quincy City source fingerprint changed")
    info = json.loads(subprocess.check_output(["gdalinfo", "-json", source]))
    if info["size"] != [5400, 5400] or 'PROJCRS["NAD83 / Massachusetts Mainland (ftUS)"' not in info["coordinateSystem"]["wkt"]:
        raise ValueError("Quincy main map georeference changed")
    rows = json.loads(subprocess.check_output([
        "ogr2ogr", "-f", "GeoJSON", "/vsistdout/", source, "-dialect", "OGRSQL",
        "-sql", f"SELECT *, OGR_STYLE FROM {LAYER}", "-t_srs", "EPSG:3857",
    ]))["features"]
    shapes = {}
    for row in rows:
        if row["properties"]["OGR_STYLE"] == "PEN(c:#000000)":
            continue
        style = re.fullmatch(r"PEN\(c:#000000\);BRUSH\(fc:#([0-9A-F]{6})\)", row["properties"]["OGR_STYLE"])
        if not style or style[1] not in LABELS:
            raise ValueError("Unexpected zoning symbol in the Quincy PDF")
        polygon = polygonal(make_valid(shape(row["geometry"])))
        if not polygon.is_empty:
            shapes.setdefault(LABELS[style[1]], []).append(polygon)
    if set(shapes) != set(LABELS.values()) or sum(map(len, shapes.values())) != 309:
        raise ValueError("Quincy colored polygon count changed")
    districts = {}
    for code, pieces in shapes.items():
        geom = set_precision(unary_union(pieces).simplify(.35, preserve_topology=True), .02)
        if geom.is_empty or not geom.is_valid or geom.geom_type not in {"Polygon", "MultiPolygon"}:
            raise ValueError(f"Invalid historical Quincy geometry {code}")
        districts[code] = mapping(geom)
    return {"sha256": DIGEST, "crs": "EPSG:3857", "districts": districts}


if __name__ == "__main__":
    src, dst = sys.argv[1:]
    Path(dst).write_bytes(gzip.compress(json.dumps(extract(src), sort_keys=True, separators=(",", ":")).encode(), mtime=0))
