"""Compile pinned City ArcGIS JSON geom-0, geom-1 and geom-3 from one snapshot."""
import gzip
import hashlib
import json
from collections import defaultdict
from pathlib import Path
import sys

import shapely.geometry
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from municipal_zoning import esri_polygon
from melrose_zoning import BASE, DIGESTS


def extract(directory, output):
    groups = defaultdict(list)
    counts = {}
    for layer, expected in DIGESTS.items():
        raw = (directory / f"geom-{layer}.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"Unreviewed layer {layer}; revalidate before importing")
        data = json.loads(raw)
        assert data["spatialReference"]["latestWkid"] == 3857 and not data.get("exceededTransferLimit")
        counts[layer] = len(data["features"])
        ids = set()
        for row in data["features"]:
            a = row["attributes"]
            assert a["OBJECTID"] not in ids
            ids.add(a["OBJECTID"])
            if layer == "1":
                assert a["OBJECTID"] == 1 and not a["Name"].strip()
                code = "SGD"
            else:
                code = a["ZCODE"]
                assert code in BASE and a["ZONECODE"] == "178" + code and a["TOWN_ID"] == 178
                if layer == "0":
                    assert code == "BB-1" and a["CURR_AS_OF"] == {1: 20140505, 2: 19990916}[a["OBJECTID"]]
                    code = "RCOD"
            # One exact, reviewed BA-2 self-touch with unchanged area and one polygon.
            repair = (layer == "3" and a["OBJECTID"] == 15 and code == "BA-2"
                      and a["CURR_AS_OF"] == 19990916)
            poly = esri_polygon(row["geometry"], repair_ring=repair)
            assert poly.is_valid and not poly.is_empty and poly.area > 0
            groups[code].append(poly)
    assert counts == {"0": 2, "1": 1, "3": 32}
    assert groups.keys() == BASE | {"RCOD", "SGD"}
    districts = {k: shapely.geometry.mapping(unary_union(v)) for k, v in groups.items()}
    document = {"crs": 3857, "digests": DIGESTS, "counts": counts, "districts": districts}
    output.write_bytes(gzip.compress(json.dumps(document, sort_keys=True, separators=(",", ":")).encode(), mtime=0))


if __name__ == "__main__":
    extract(Path(sys.argv[1]), Path(sys.argv[2]))
