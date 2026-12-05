"""Offline extraction of exact City of Medford May 2026 public GeoPDF."""
import gzip,hashlib,json,subprocess,sys
from collections import defaultdict
from pathlib import Path
import fitz
import numpy as np
from shapely import make_valid,set_precision,transform
from shapely.affinity import affine_transform
from shapely.geometry import mapping
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_malden_zoning import even_odd_polygon, polygonal

digest = "a3972049e52406bc5548c829c9ccf49ad6648e1421eec8823dbb379e46a87e02"
transform_pdf=(747138.6080837676,8.912088958461904,0.0002037287561041,2991096.2216131208,-0.0006223003419272,-8.911675384297512)
labels={
 (245,152,113):"APT1", (255,170,0):"APT2", (255,190,190):"C1", (230,0,0):"C2", (255,211,127):"GR",
 (204,204,204):"I", (233,214,255):"MACD-Commercial", (208,253,216):"MACD-MX-1", (254,235,215):"MACD-MX-2",
 (195,221,254):"MACD-MX-3", (168,150,255):"MUZ", (214,157,188):"O", (255,0,197):"O2", (112,168,0):"ROS",
 (255,255,190):"SF1", (255,255,0):"SF2", (0,38,115):"SSNCD-Commercial", (205,245,122):"SSNCD-MR",
 (115,178,255):"SSNCD-MX-1", (85,255,0):"SSNCD-MX-2", (223,115,255):"MS-1",
 (122,245,202):"MS-2", (169,0,230):"MS-3", (168,168,0):"MS-4",
}

def read(source):
 if hashlib.sha256(Path(source).read_bytes()).hexdigest()!=digest:raise ValueError("Medford source changed")
 info=json.loads(subprocess.check_output(["gdalinfo","-json",source]))
 wkt=info["coordinateSystem"]["wkt"]
 if (info["size"] != [3168,2448] or "NAD83 / Massachusetts Mainland (ftUS)" not in wkt
     or any(abs(a-b)>1e-7 for a,b in zip(transform_pdf,info["geoTransform"],strict=True))):
  raise ValueError("Medford viewport changed")
 with fitz.open(source) as doc:
  if len(doc)!=1 or tuple(doc[0].rect)!=(0,0,3168,2448):raise ValueError("Medford page changed")
  fills=[p for p in doc[0].get_drawings(extended=True) if p.get("layer")=="Zoning_2025" and p.get("fill") is not None]
 if len(fills)!=14839:raise ValueError("Medford opaque fills changed")
 groups=defaultdict(list)
 for p in fills:
  if p.get("fill_opacity")!=1 or not p["even_odd"] or any(seg[0]!="l" for seg in p["items"]):
   raise ValueError("Unexpected fill geometry")
  rgb=tuple(round(c*255) for c in p["fill"])
  g=even_odd_polygon(p["items"])
  if not g.is_empty:groups[labels[rgb]].append(g)
 if len(groups)!=24:raise ValueError("Missing base label")
 x0,a,b,y0,d,e=transform_pdf
 return {code:affine_transform(polygonal(unary_union(geoms)),[a,b,d,e,x0,y0]) for code,geoms in groups.items()}

def serialize(gs, projection, simplify):
 res={}
 for code,g in gs.items():
  coords=[]
  def collect(xy):
   coords.extend(xy.tolist())
   return xy
  transform(g,collect)
  if projection=="EPSG:2249":
   pairs=coords
  else:
   std=subprocess.run(["gdaltransform","-s_srs","EPSG:2249","-t_srs",projection],
       input="".join(f"{x:.9f} {y:.9f}\n" for x,y in coords),text=True,capture_output=True,check=True)
   pairs=[tuple(map(float,row.split()[:2])) for row in std.stdout.splitlines()]
  if len(pairs)!=len(coords):raise ValueError("Partial geometry")
  p=iter(pairs)
  def consume(xy):
   return np.asarray([next(p) for _ in xy],dtype=float).reshape(-1,2)
  g=polygonal(make_valid(transform(g,consume)))
  if simplify:g=g.simplify(simplify,preserve_topology=True)
  g=set_precision(g,.02)
  if not g.is_valid or g.is_empty or g.geom_type not in {"Polygon","MultiPolygon"}:raise ValueError(code)
  res[code]=mapping(g)
  print(code,round(g.area),flush=True)
 return res
if __name__=="__main__":
 source,output=sys.argv[1:]
 pos=read(source)
 payload={"sha256":digest,"crs":"EPSG:3857","districts":serialize(pos,"EPSG:3857",0.25)}
 Path(output).write_bytes(gzip.compress(json.dumps(payload,sort_keys=True,separators=(",",":")).encode(),mtime=0))
 print("bytes",Path(output).stat().st_size,flush=True)
