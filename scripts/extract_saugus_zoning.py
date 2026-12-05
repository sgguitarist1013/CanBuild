"""Compile a reviewed Town AxisGIS export, without color digitization or repairs."""
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

from shapely.geometry import mapping
from shapely.ops import unary_union

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from municipal_zoning import esri_polygon
from saugus_zoning import BASE, OVERLAYS, COUNTS, DIGESTS


def extract(directory, output):
    parts = defaultdict(list)
    for layer, digest in DIGESTS.items():
        raw = (directory / f"axis-geom-{layer}.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"Unreviewed Saugus layer {layer}")
        data = json.loads(raw)
        assert data["spatialReference"]["latestWkid"] == 3857 and not data.get("exceededTransferLimit")
        assert len(data["features"]) == COUNTS[layer]
        seen = set()
        for row in data["features"]:
            a = row["attributes"]
            assert a["FID"] not in seen
            seen.add(a["FID"])
            if layer == "88":
                assert a["zonecode"].startswith("262")
                key = a["zonecode"][3:]
                assert key in BASE
            else:
                key = a["Name"] if layer == "86" else layer
                assert key in OVERLAYS
            geom = esri_polygon(row["geometry"])
            assert geom.is_valid and not geom.is_empty and geom.area > 0
            parts[key].append(geom)
    assert parts.keys() == BASE | OVERLAYS.keys()
    shapes = {k:unary_union(v) for k,v in parts.items()}
    assert all(g.is_valid and not g.is_empty for g in shapes.values())
    doc = {"crs":3857,"digests":DIGESTS,"counts":COUNTS,"districts":{k:mapping(g) for k,g in shapes.items()}}
    output.write_bytes(gzip.compress(json.dumps(doc,sort_keys=True,separators=(",",":")).encode(),mtime=0))


if __name__ == "__main__":
    extract(Path(sys.argv[1]),Path(sys.argv[2]))
