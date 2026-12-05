"""Rebuild the Town's historical base and watershed layers from the exact GeoPDF."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

import fitz
from shapely.geometry import Polygon, mapping, shape
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from municipal_zoning import esri_polygon

SHA = "e12cdc82e032996f1ba05b65fbb521e88d91aa002a784813b76bb0a183de3412"
PALETTE = dict(zip("AA66CD FFFFBE C7D79E E69800 73B273 F57A7A AEBBEC".split(),
                   "IH R1a R1b R-2 R-A B M1".split(), strict=True))
COUNTS = dict(zip(PALETTE.values(), (1,1,2,3,1,5,5), strict=True))

def convert(doc, args):
    return json.loads(subprocess.run(["ogr2ogr", "-f", "GeoJSON", "/vsistdout/", *args],
                                    input=doc, check=True, capture_output=True).stdout)

def build(pdf, townline):
    assert hashlib.sha256(pdf.read_bytes()).hexdigest()==SHA
    info=json.loads(subprocess.check_output(["gdalinfo","-json",str(pdf)]))
    assert info["size"]==[5400,5400] and "Massachusetts Mainland (ftUS)" in info["coordinateSystem"]["wkt"]
    source=json.loads(townline.read_text())
    assert source["spatialReference"]["latestWkid"]==2249 and len(source["features"])==1
    f=source["features"][0]
    assert f["attributes"]=={"TOWN":"MIDDLETON","TOWN_ID":184}
    b=esri_polygon(f["geometry"])
    assert b.is_valid and 403_800_000<b.area<404_000_000
    rows=convert(None,[str(pdf),"-sql","SELECT OGR_STYLE AS style FROM Layers_PlanningPolys"])["features"]
    groups={k:[] for k in COUNTS}
    assert len(rows)==22
    for row in rows:
        g=shape(row["geometry"])
        if g.geom_type=="LineString":
            continue
        assert g.geom_type=="Polygon" and g.is_valid and g.area>0
        code=PALETTE[re.search(r"BRUSH\(fc:#([A-F0-9]{6})\)",row["properties"]["style"])[1]]
        groups[code].append(g)
    assert {k:len(v) for k,v in groups.items()}==COUNTS
    base={k:unary_union(gs) for k,gs in groups.items()}
    total=unary_union(list(base.values()))
    jaccard=b.intersection(total).area/b.union(total).area
    assert .9998<jaccard<.9999 and sum(g.area for g in base.values())-total.area<1
    with fitz.open(pdf) as doc:
        assert len(doc)==1 and tuple(doc[0].rect)==(0,0,2592,2592)
        p=doc[0]; draws=p.get_drawings(extended=True); words=p.get_text("blocks")
    def color(d):
        return "".join(f"{round(c*255):02X}" for c in d.get("fill") or ())
    legend=[d for d in draws if d.get("layer")=="Other 2" and color(d) in PALETTE]
    assert len(legend)==len(PALETTE)
    for d in legend:
        _,y0,x1,y1=d["rect"]
        adjacent=[w[4].strip() for w in words if 0<w[0]-x1<23 and abs((w[1]+w[3]-y0-y1)/2)<3]
        assert adjacent==[PALETTE[color(d)]]
    x0,dx,rx,y0,ry,dy=info["geoTransform"]
    def geo(pt):
        x,y=pt.x*(5400/2592),pt.y*(5400/2592)
        return x0+dx*x+rx*y,y0+ry*x+dy*y
    fills=[d for d in draws if d.get("layer")=="PlanningPolys" and color(d) in PALETTE]
    assert len(fills)==18
    for d in fills:
        x1,y1,x2,y2=d["rect"]
        bounds=(*geo(fitz.Point(x1,y2)),*geo(fitz.Point(x2,y1)))
        assert min(max(abs(x-y) for x,y in zip(bounds,g.bounds,strict=True))
                   for g in groups[PALETTE[color(d)]])<.75
    [clip]=[d for d in draws if d["type"]=="clip" and d.get("level")==2 and d.get("layer")=="Watershed_poly"]
    items=clip["items"]
    assert len(items)==122 and all(k=="l" for k,_,_ in items)
    assert all(items[i][2]==items[(i+1)%len(items)][1] for i in range(len(items)))
    catchment=Polygon([geo(a) for _,a,_ in items])
    assert catchment.is_valid and 36_660_000<catchment.area<36_665_000
    assert catchment.intersection(b).area/catchment.area>.9999
    obj={"type":"FeatureCollection","features":[{"type":"Feature","properties":{"key":k},"geometry":mapping(g.normalize())}
                                                   for k,g in sorted({**base,"watershed":catchment}.items())]}
    web=convert(json.dumps(obj).encode(),["/vsistdin/","-s_srs","EPSG:2249","-t_srs","EPSG:3857",
                                          "-lco","COORDINATE_PRECISION=5"])
    shapes={f["properties"]["key"]:shape(f["geometry"]).normalize() for f in web["features"]}
    assert shapes.keys()==COUNTS.keys()|{"watershed"} and all(g.is_valid and not g.is_empty for g in shapes.values())
    payload={"crs":3857,"map_sha256":SHA,"jaccard":round(jaccard,9),
             "geometry":{k:mapping(g) for k,g in shapes.items()}}
    return json.dumps(payload,sort_keys=True,separators=(",",":")).encode()

if __name__=="__main__":
    source,townline,output=map(Path,sys.argv[1:])
    data=build(source,townline)
    output.write_bytes(gzip.compress(data,mtime=0))
    print(hashlib.sha256(data).hexdigest(),len(data),output.stat().st_size)
