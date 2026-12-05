"""Build pinned City frontage shapes from original ArcGIS layer 9 and 10 responses."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shapely.geometry import mapping
from shapely.ops import unary_union
from lynn_zoning import LAYER_DIGESTS
from municipal_zoning import esri_polygon

directory, output = map(Path, sys.argv[1:])
counts = {"9": 171, "10": 3}
layers = {}
for key, digest in LAYER_DIGESTS.items():
    raw = (directory / f"geom-{key}.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest
    source = json.loads(raw)
    assert source["spatialReference"].get("latestWkid") == 3857
    rows = source["features"]
    assert len(rows) == counts[key] and not source.get("exceededTransferLimit")
    geometries = [esri_polygon(row["geometry"]) for row in rows]
    assert all(g.is_valid and not g.is_empty and g.area > 0 for g in geometries)
    merged = unary_union(geometries).normalize()
    assert merged.is_valid and merged.geom_type in {"Polygon", "MultiPolygon"}
    layers[key] = mapping(merged)
raw = json.dumps({"source_digests": LAYER_DIGESTS, "counts": counts, "layers": layers},
                 separators=(",", ":"), sort_keys=True).encode()
output.write_bytes(gzip.compress(raw, mtime=0))
print(hashlib.sha256(raw).hexdigest())
