"""Swampscott Planning Board zoning snapshot and separately sourced overlay paths."""
from functools import lru_cache
import gzip
import hashlib
import json
import math
from pathlib import Path
import re

from shapely.affinity import scale
from shapely.geometry import shape

MAP = "https://swampscottma.gov/DocumentCenter/View/7637/Zoning-Map-no-GIS"
SOURCE = "https://services5.arcgis.com/IR7R3NBd0Da8tqev/arcgis/rest/services/Planning_Board_Parcel_Size_Distribution_Analysis_WFL1/FeatureServer/0"
CODE = "https://www.swampscottma.gov/DocumentCenter/View/344/Swampscott-Zoning-by-Laws-Version-5-21-25"
MCMOD = CODE + "#page=111"
SMART = "https://code.communityscale.io/swampscott-ma/zoning/#4.6.0.0"
DESIGN = "https://www.swampscottma.gov/1277/Vinnin-Square-Design-Guidelines"
DRAFT = "https://www.swampscottma.gov/1637/December-2026-Zoning-Bylaw-Changes"
STATE = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=414"
MALL = "https://tv.swampscottma.gov/internetchannel/show/3671?channel=4&seekto=1935"
SNAPSHOT = "2025-11-10"
FILE = Path(__file__).parent/"static_data/swampscott_town_base"
PARTS = 4
INPUT_DIGESTS = {"base":"84fa4f6128ff2390a07ef9cd7266d71bc1110c627ea007972fcd1bc2bed1da1c",
                 "town":"fdec44a46baeb124a1168786608e25aaa5f0fcdc34c243eb28522eca1731a2f1"}
CONTENT_DIGEST = "9ddaf672a90ac5bdeebb4e3d4ddac382c32cc39de7bcf4997bb83c2ea3de60dd"
NAMES = {**{f"A{i}":f"Residence A-{i}" for i in range(1,5)},
         **{f"B{i}":f"Business B-{i}" for i in range(1,5)}, "I":"Industrial"}
ATLAS = {"291EssexSt":("Essex St Overlay","Essex Street Overlay",35),
         "291VinningSq_OV1":("Vinnin Square Overlay 1","Vinnin Square Overlay (State area 1)",25),
         "291VinningSq_OV2":("Vinnin Square Overlay 2","Vinnin Square Overlay (State area 2)",25)}
RING_REPAIR = {
    "291VinningSq_OV1":{
        "b688d8e4e45bcba6954415ad08d032c2252a52a04f168992db5e53050b44937e":"polygon",
        "5a2e36375b733d60ddf9c2538f2c43499bd9d86b31ea140fbd33bd78b8caaf91":"polygonal",
        "a1f944a5596a2af3bd7d14fa8b460161df17ad9125c9212d9788385d2311d865":"polygonal",
    },
    "291VinningSq_OV2":{
        "ddeaccf0382afdba573b4ffa6a4d4ac628c86c905f1d930a3c71ce4f6d7b2f31":"polygonal",
    }
}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"[0-9]{1,2}-[0-9]{1,4}[A-Z]?",str(lot or ""))
                and re.fullmatch(r"F_[0-9]{6}_[0-9]{7}",str(loc or "")))


def exact_fee(p):
    return (p.get("type")=="FEE" and p.get("parcel_number")==p.get("full_number")
            and parcel_ids(p.get("parcel_number"),p.get("loc_id")))


def atlas_key(code,name):
    row=ATLAS.get(code)
    if row and row[0]==name:
        return row
    return None


def repair_known_ring(code, ring):
    digest=hashlib.sha256(json.dumps([list(x) for x in ring],separators=(",",":")).encode()).hexdigest()
    return RING_REPAIR.get(code,{}).get(digest)


@lru_cache(maxsize=1)
def shapes():
    raw=gzip.decompress(b"".join(FILE.with_suffix(f".{i}.gzpart").read_bytes() for i in range(PARTS)))
    if hashlib.sha256(raw).hexdigest()!=CONTENT_DIGEST:
        raise ValueError("Unexpected Swampscott map bytes")
    j=json.loads(raw)
    if (j["crs"]!=3857 or j["input_digests"]!=INPUT_DIGESTS or j["count"]!=14
            or j["base"].keys()!=NAMES.keys()|{"PDD"}):
        raise ValueError("Unexpected Swampscott map metadata")
    loaded={k:shape(g) for k,g in j["base"].items()}
    if any(g.geom_type not in {"Polygon","MultiPolygon"} or not g.is_valid or g.area<=0 for g in loaded.values()):
        raise ValueError("Invalid Swampscott map geometry")
    return loaded


def screen(parcel,latitude,data=None):
    if parcel.is_empty or not parcel.is_valid or parcel.area<=0 or not 42<latitude<43:
        raise ValueError("Invalid Swampscott parcel")
    factor=3.280839895*math.cos(math.radians(latitude))
    lot=scale(parcel,xfact=1/factor,yfact=1/factor,origin=(0,0))
    src=shapes() if data is None else data
    shares={k:g.intersection(lot).area/lot.area for k,g in src.items()}
    candidates=sorted(k for k,v in shares.items() if v>.005)
    zone=candidates[0] if len(candidates)==1 and candidates[0] in NAMES and shares[candidates[0]]>=.98 else None
    return {"source_url":SOURCE,"district":zone,"state":"matched" if zone else "split_or_unverified",
            "candidates":candidates}


def first_pass(zone, detail, state, p):
    mapped=detail or {}
    district=zone.get("district") if zone.get("source_url")==SOURCE else None
    valid=district in NAMES and mapped.get("state")=="matched" and mapped.get("district")==district
    candidates=[k for k in mapped.get("candidates",[]) if k in NAMES or k=="PDD"]
    synopsis=(f"The Town Planning Board’s November 2025 GIS shows {district} ({NAMES[district]})."
              if valid else ("The Town GIS shows "+", ".join(candidates)+"; no single exact base district is verified.")
              if candidates else "No single Planning Board GIS district is verified for this parcel.")
    refs=[{"title":"Swampscott Planning Board base-zoning snapshot","source_url":SOURCE,
           "summary":synopsis+" The GIS date is not an adoption date. Other overlays and later changes are not fully checked.",
           "links":[{"name":"Dated Town zoning map","url":MAP},{"name":"Town published bylaw","url":CODE}]}]
    if (p.get("parcel_number"),p.get("loc_id"))==("17-9","F_816209_3001724"):
        refs.append({"title":"Separate Swampscott Mall project record","source_url":MALL,
                     "summary":"The Town’s January 2026 Planning Board record identifies the Mall project across B3 and B4. A project review does not establish new project rights or a uniform parcel district.",
                     "links":[{"name":"B4 Vinnin Square Design Guidelines","url":DESIGN}]})
    if district=="B4" and valid:
        refs.append({"title":"Separate B4 design guidelines","source_url":DESIGN,
                     "summary":"The Town identifies adopted design guidelines for the Vinnin Square B4 district. This is not a map of all local overlays."})
    if p.get("parcel_number")=="17-29":
        refs.append({"title":"Separate Vinnin Square 40R document","source_url":SMART,
                     "summary":"The written §4.6 identifies map 17 parcel 29. Confirm the current Town boundary and approved plan separately. Do not combine this route with §4.13."})
    hits=(state or {}).get("mapped_overlays",[])
    if hits:
        refs.append({"title":"Separate State multifamily geography","source_url":STATE,
                     "summary":"The State map is a geographic screening reference. The two State Vinnin areas share one local §4.13 Vinnin route and are not separate densities. Confirm the applicable Town boundary; State geography does not establish parcel-wide development rights.",
                     "links":[{"name":"Town adopted multifamily text","url":MCMOD}]})
        material=[row for row in hits if row.get("intersection")!="boundary_or_sliver"]
        if len(material)==1 and material[0].get("intersection")=="most_or_all":
            code=material[0].get("district_key")
            if code in ATLAS:
                density=ATLAS[code][2]
                refs.append({"title":"Published §4.13 rule reference, eligibility not verified","source_url":CODE+"#page=114",
                             "summary":f"The Town's published subdistrict maximum is {density} dwellings per acre if the Town confirms the boundary and the project qualifies. Underlying dimensions still apply unless expressly changed. Site plan review and separate parking and affordability rules apply. No site yield or approved units are calculated."})
        else:
            refs.append({"title":"Partial or boundary-only State intersection","source_url":CODE+"#page=114",
                         "summary":"Whole-parcel overlay standards withheld; mapped overlap does not establish site eligibility."})
    refs.append({"title":"December 2026 proposed amendments","source_url":DRAFT,
                 "summary":"The December 7 Town Meeting warrant proposes recodification and a separate Commuter Rail Smart Growth district. Not treated here as adopted law."})
    return {"status":"mapped_local_zoning" if valid else "local_zoning_unverified",
            "base_district":district if valid else None,"base_concept":None,"map_url":MAP,
            "conditional_paths":[],"swampscott_references":refs,
            "geographic_layer_checks":[state] if state else []}
