"""Pin the Planning Board base GIS and independently check its Town location."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from shapely.geometry import mapping
from shapely.ops import unary_union
from municipal_zoning import esri_polygon
from swampscott_zoning import INPUT_DIGESTS,NAMES,PARTS

base,town,output=map(Path,sys.argv[1:])
for k,p in (("base",base),("town",town)):
    assert hashlib.sha256(p.read_bytes()).hexdigest()==INPUT_DIGESTS[k]
b,t=map(lambda p:json.loads(p.read_text()),(base,town))
assert all(r["spatialReference"].get("latestWkid")==3857 for r in (b,t))
assert len(t["features"])==1 and t["features"][0]["attributes"]["TOWN_ID"]==291
assert len(b["features"])==14 and not b.get("exceededTransferLimit")
polys={}
for row in b["features"]:
    name=row["attributes"]["Code"]
    g=esri_polygon(row["geometry"])
    assert g.is_valid and g.area>0 and name in NAMES.keys()|{"PDD"}
    polys.setdefault(name,[]).append(g)
assert polys.keys()==NAMES.keys()|{"PDD"}
dz={k:unary_union(v) for k,v in polys.items()}
boundary=esri_polygon(t["features"][0]["geometry"])
coverage=unary_union(list(dz.values()))
assert coverage.intersection(boundary).area/coverage.area>.994
assert coverage.intersection(boundary).area/coverage.union(boundary).area>.82
raw=json.dumps({"crs":3857,"input_digests":INPUT_DIGESTS,"count":14,
                "base":{k:mapping(v.normalize()) for k,v in dz.items()}},sort_keys=True,separators=(",",":")).encode()
blob=gzip.compress(raw,mtime=0)
part_size=200000
assert (len(blob)+part_size-1)//part_size==PARTS
for i in range(PARTS):
    output.with_suffix(f".{i}.gzpart").write_bytes(blob[i*part_size:(i+1)*part_size])
print(hashlib.sha256(raw).hexdigest())
