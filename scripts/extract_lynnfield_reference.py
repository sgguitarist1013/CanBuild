"""Rebuild the Lynnfield source maps with GDAL/Poppler and no manual georeferencing."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from shapely.geometry import Polygon, mapping, shape
from shapely.ops import unary_union
from lynnfield_zoning import INPUT_DIGESTS, COUNTS, BASE
from municipal_zoning import esri_polygon

base, pdf, atlas, output = map(Path, sys.argv[1:])
for k,p in (("base",base),("local",pdf)):
    assert hashlib.sha256(p.read_bytes()).hexdigest()==INPUT_DIGESTS[k]
web=json.loads(base.read_text())
table=web["operationalLayers"][0]["featureCollection"]["layers"][0]
assert table["layerDefinition"]["extent"]["spatialReference"]["latestWkid"] == 3857
rows=table["featureSet"]["features"]
assert len(rows)==COUNTS["base"]
b={}
for r in rows:
    k=r["attributes"]["Zoning_Cod"]
    g=esri_polygon(r["geometry"])
    assert k in BASE and g.is_valid and g.area > 0
    b.setdefault(k,[]).append(g)
assert b.keys()==BASE

a={r["attributes"]["ZONECOD"].removeprefix("164MFOD-"):esri_polygon(r["geometry"])
   for r in json.loads(atlas.read_text())["features"]}
local={}
with tempfile.TemporaryDirectory() as folder:
    for key,layer in {"BN":"NewGBDistrict","BS":"NewLIDistrict","PVDD":"New40RDistrict"}.items():
        intermediate=Path(folder)/f"{key}.json"
        pkg=f"Map_Frame_Map_New_Group_Layer_{layer}_SummarizeWithin"
        subprocess.run(["ogr2ogr","-f","GeoJSON",str(intermediate),str(pdf),pkg,"-s_srs","EPSG:26986",
                        "-t_srs","EPSG:3857","-lco","RFC7946=NO"],check=True)
        exported=[shape(v["geometry"]) for v in json.loads(intermediate.read_text())["features"]]
        assert len(exported)==COUNTS[key] and all(g.geom_type=="LineString" for g in exported)
        rings=[g for g in exported if g.is_ring]
        assert len(rings)==1 and all(g in rings or len(g.coords)==2 for g in exported)
        g=Polygon(rings[0].coords)
        assert g.is_valid and g.area>0 and a[key].is_valid and g.intersection(a[key]).area/g.union(a[key]).area>.99
        local[key]=mapping(g.normalize())
raw=json.dumps({"crs":3857,"input_digests":INPUT_DIGESTS,"counts":COUNTS,"local":local,
                "base":{k:mapping(unary_union(gs).normalize()) for k,gs in b.items()}},
               sort_keys=True,separators=(",",":")).encode()
output.write_bytes(gzip.compress(raw,mtime=0))
print(hashlib.sha256(raw).hexdigest())
