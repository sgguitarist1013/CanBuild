#!/usr/bin/env python3
"""Extract the published Wakefield GeoPDF (GDAL + Shapely, offline)."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from shapely import make_valid
from shapely.geometry import GeometryCollection, Polygon, mapping, shape
from shapely.ops import unary_union

SHA = "50449b8af91aa399d61c888af3589e2ecbd7d008127c21d1357427d3f3938c6e"
LAYERS = {
    1: "2022_Zoning_Corrected_20241003_pdf_Zoning_GDB_ZoningDistricts",
    6: "Layers_Self-Storage_Facility_Overlay_District",
    9: "Layers_Wakefield_MBTAcommDistricts_20241231",
}
EXPECTED = {
    1: {"FFFFD4": ("SR",1), "FFFF73": ("GR",8), "8AE659": ("SSR",1), "FFBEBE": ("B",18),
        "FFDBE8": ("LB",2), "D1A142": ("NB",3), "E8B5FF": ("I",4), "9C75FF": ("LI",1)},
    6: {"BEFFE8": ("SSFOD",1)},
    9: {"FFEABE": ("ANC",1), "FFBEBE": ("GNC",1), "FFBEE8": ("HRR",1),
        "D3FFBE": ("IL",1), "BEE8FF": ("NMU",1)},
}


def extract(pdf, townline, output):
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != SHA:
        raise ValueError("Unexpected published Wakefield PDF edition")
    source=json.loads(townline.read_text())
    if (source.get("spatialReference",{}).get("latestWkid")!=26986 or len(source.get("features",[]))!=1
            or source["features"][0]["attributes"].get("TOWN_ID")!=305):
        raise ValueError("Expected the official Wakefield Townline in Massachusetts Mainland meters")
    rings=source["features"][0]["geometry"]["rings"]
    if len(rings)!=1:
        raise ValueError("Expected one Wakefield municipal outline")
    boundary=Polygon(rings[0])
    if not boundary.is_valid or not 20_000_000<boundary.area<21_500_000:
        raise ValueError("Unexpected Townline geometry")
    with TemporaryDirectory() as directory:
        temp=Path(directory)
        output_fills=[]
        for page,layer in LAYERS.items():
            file=temp/f"ref-{page}.json"
            subprocess.run(["ogr2ogr","-f","GeoJSON",str(file),f"PDF:{page}:{pdf}",
                "-sql",f'SELECT *, OGR_STYLE AS style FROM "{layer}"'],check=True)
            rows=json.loads(file.read_text())["features"]
            expected=EXPECTED[page]
            fills=[]
            counts={key:0 for key in expected}
            for i,r in enumerate(rows):
                g=shape(r["geometry"])
                if g.geom_type=="LineString":
                    continue
                if g.geom_type!="Polygon":
                    raise ValueError("Unexpected published fill type")
                color=re.search(r"BRUSH\(fc:#([A-F0-9]{6})\)",r["properties"]["style"])
                if not color or color[1] not in expected:
                    raise ValueError("Unknown printed legend fill")
                c=color[1]
                counts[c]+=1
                if not g.is_valid:
                    # The sole reviewed industrial ring touches itself at a vertex.
                    if (page,i,c)!=(1,36,"E8B5FF") or abs(g.area-175212.7251607426)>.01:
                        raise ValueError("Unexpected invalid published fill")
                    fix=make_valid(g)
                    if fix.geom_type!="Polygon" or abs(fix.area-g.area)>1e-6:
                        raise ValueError("Reviewed ring repair changed area or geometry type")
                    g=fix
                if not g.is_valid or not boundary.buffer(1.5).covers(g):
                    raise ValueError("Published fill out of the Town bounds")
                fills.append((expected[c][0],g))
            if counts!={c:n for c,(_,n) in expected.items()} or len(rows)!={1:40,6:2,9:10}[page]:
                raise ValueError("Unexpected printed layer feature counts")
            painted=GeometryCollection()
            groups={}
            # Reverse paint order. SR is the background, not 100% of the lot
            # when another colored district was printed on top of it.
            for key,g in reversed(fills) if page==1 else fills:
                groups.setdefault(key,[]).append(g.difference(painted) if page==1 else g)
                if page==1:
                    painted=unary_union([painted,g])
            if page==1:
                dice=boundary.intersection(painted).area/boundary.union(painted).area
                error=boundary.boundary.hausdorff_distance(painted.boundary)
                if dice<.9997 or error>1.0 or not 13_170_000<unary_union(groups["SR"]).area<13_215_000:
                    raise ValueError("Published map did not align with official Townline")
            output_fills.extend((page,key,g) for key,g in fills)
        src=temp/"zones.json"
        src.write_text(json.dumps({"type":"FeatureCollection","features":[
            {"type":"Feature","geometry":mapping(g),"properties":{"name":key,"page":page}} for page,key,g in output_fills]}))
        target=temp/"webmercator.json"
        subprocess.run(["ogr2ogr","-f","GeoJSON",str(target),str(src),"-s_srs","EPSG:26986",
                       "-t_srs","EPSG:3857","-lco","COORDINATE_PRECISION=9"],check=True)
        rows=json.loads(target.read_text())["features"]
        if len(rows)!=44 or any(not shape(r["geometry"]).is_valid for r in rows):
            raise ValueError("Unexpected projected fill geometry")
        # Paint again in output CRS rather than reproject a pre-clipped
        # polygon whose coincident boundaries might separate after projection.
        painted=GeometryCollection()
        districts={}
        for r in reversed(rows):
            key=r["properties"]["name"]
            g=shape(r["geometry"])
            if r["properties"]["page"]==1:
                visible=g.difference(painted)
                painted=unary_union([painted,g])
            else:
                visible=g
            districts.setdefault(key,[]).append(visible)
        merged={key:unary_union(gs) for key,gs in districts.items()}
        if len(merged)!=14 or any(g.is_empty or not g.is_valid or g.geom_type not in
                                   {"Polygon","MultiPolygon"} for g in merged.values()):
            raise ValueError("Unexpected projected district geometry")
        d={"sha256":SHA,"crs":"EPSG:3857","boundary_jaccard":round(dice,9),
           "boundary_error_m":round(error,6),"districts":{key:mapping(g) for key,g in merged.items()}}
        output.write_bytes(gzip.compress(json.dumps(d,separators=(",",":"),sort_keys=True).encode(),mtime=0))


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    for n in ["official_pdf","official_townline_json","generated_map"]:
        args.add_argument(n,type=Path)
    a=args.parse_args()
    extract(a.official_pdf,a.official_townline_json,a.generated_map)
