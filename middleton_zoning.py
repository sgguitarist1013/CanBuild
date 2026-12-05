"""Middleton dated Town zoning and separate live environmental checks."""
import asyncio
from functools import lru_cache
import gzip
import hashlib
import json
import math
from pathlib import Path
import re

from shapely.affinity import scale
from shapely.errors import GEOSException
from shapely.geometry import shape
from shapely.ops import unary_union

MAP = "https://middletonma.gov/DocumentCenter/View/703/Zone-Map"
CODE = "https://ecode360.com/26906150"
REVIEW = "https://middletonma.gov/813/Zoning-Bylaw-Review"
AGENDA = "https://middletonma.gov/calendar.aspx?EID=4929"
ZONEII = "https://services3.arcgis.com/iuNbZYJOrAYBrPyC/ArcGIS/rest/services/Zone_II_Wellhead_Protection_Areas/FeatureServer/5"
DEP_SOURCE = "https://www.mass.gov/info-details/massgis-data-massdep-wellhead-protection-areas-zone-ii-zone-i-iwpa"
FEMA = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28"
FEMA_SOURCE = "https://www.fema.gov/flood-maps/national-flood-hazard-layer"
FILE = Path(__file__).parent / "static_data/middleton_geopdf.json.gz"
PDF_SHA = "e12cdc82e032996f1ba05b65fbb521e88d91aa002a784813b76bb0a183de3412"
DATA_SHA = "84f4f02f95e89366de0cfe7014057fd918c6b74b86b62053335d2f0d3f716271"
BASE = frozenset({"B", "IH", "M1", "R-2", "R-A", "R1a", "R1b"})
FLOOD_ZONES = frozenset({"A", "AE", "AH", "AO", "A99", "V", "VE"})
HEARING = {("0009-0000-0059","F_776888_3051700"):"319 NORTH MAIN ST",
           ("0009-0000-0057","F_777023_3051977"):"11 ROCKAWAY RD"}


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"[0-9]{4}-[0-9]{4}-[0-9]{4}(?: [A-Z])?", str(lot or ""))
                and re.fullmatch(r"F_[0-9]{6}_[0-9]{7}", str(loc or "")))


def exact_fee(parcel):
    lot=parcel.get("parcel_number")
    return (parcel.get("type")=="FEE" and lot==parcel.get("full_number")
            and parcel_ids(lot, parcel.get("loc_id"))
            and bool(re.fullmatch(r"[1-9][0-9]{0,5}[A-Z]? [A-Z][A-Z0-9 .]{0,118}",
                                  str(parcel.get("assessor_site_address") or "").upper().strip())))


@lru_cache(maxsize=1)
def shapes():
    with gzip.open(FILE, "rb") as f:
        raw=f.read(250_001)
    if hashlib.sha256(raw).hexdigest()!=DATA_SHA:
        raise ValueError("Unexpected Middleton map asset")
    obj=json.loads(raw)
    if (obj["crs"]!=3857 or obj["map_sha256"]!=PDF_SHA or not .9998<obj["jaccard"]<.9999
            or obj["geometry"].keys()!=BASE|{"watershed"}):
        raise ValueError("Unexpected Middleton map provenance")
    data={k:shape(v) for k,v in obj["geometry"].items()}
    if any(v.is_empty or not v.is_valid or v.geom_type not in {"Polygon","MultiPolygon"} for v in data.values()):
        raise ValueError("Unexpected Middleton map geometry")
    return data


def status(ratio):
    return "most_or_all" if ratio>=.98 else "part" if ratio>=.02 else "boundary_or_sliver"


def layer(name, source, scope, hits, failed=False):
    return {"name":name,"source_url":source,"scope_note":scope,"mapped_overlays":hits,
            "status":"unavailable" if failed else "mapped_intersections" if hits else "none_in_this_layer"}


def hit(name, fraction, effect):
    return {"name":name,"intersection":status(fraction),"parcel_overlap_pct":round(100*fraction,4),
            "effect":effect,"rule_url":CODE}


def historical(projected, data=None):
    data=shapes() if data is None else data
    shares={k:g.intersection(projected).area/projected.area for k,g in data.items()}
    # A small but real second district is reported rather than rounded away.
    codes=sorted(k for k in BASE if shares[k]>=.005)
    district=codes[0] if len(codes)==1 and shares[codes[0]]>=.99 else None
    ratio=shares["watershed"]
    hs=[] if ratio<=0 else [hit("Watershed Protection Overlay District (§8.2)",ratio,
                     "Dated Town map only. Verify the operative boundary and apply the adopted rules only as applicable.")]
    return district,codes,layer("Dated Town watershed protection map",MAP,
                   "Town GeoPDF exhibit with 2023 property lines. It is not a new survey or a complete check for later amendments.",hs)


def live(projected, rows, error, esri_polygon, *, flood=False):
    if flood:
        name,source="FEMA special flood hazard areas",FEMA_SOURCE
        scope="Current FEMA geography only. Compare the effective panel and study to the July 8, 2025 Essex County FIRM and FIS incorporated in §8.1."
    else:
        name,source="MassDEP approved Zone II wellhead areas",DEP_SOURCE
        scope="Live State wellhead geography. §8.7 uses the Town's on-file boundary based on Zone II; this is not verification of that legal boundary."
    if error:
        return layer(name,source,scope,[],True)
    try:
        groups={}
        for row in rows:
            attrs=row["attributes"]
            if flood:
                zone=attrs.get("FLD_ZONE")
                if attrs.get("SFHA_TF")!="T" or zone not in FLOOD_ZONES:
                    raise ValueError("Unexpected FEMA attribute")
                key=f"FEMA Zone {zone}"
            else:
                number=attrs.get("ZII_NUM")
                if type(number) is not int or not 0<number<10000:
                    raise ValueError("Unexpected MassDEP Zone II identity")
                key="MassDEP Zone II"
            geom=esri_polygon(row["geometry"])
            if (geom.is_empty or not geom.is_valid or geom.area<=0
                    or not all(math.isfinite(v) for v in geom.bounds)
                    or geom.geom_type not in {"Polygon","MultiPolygon"}):
                raise ValueError("Unexpected live geometry")
            clipped=geom.intersection(projected)
            if clipped.area>0:
                groups.setdefault(key,[]).append(clipped)
        effect=("Check the effective FEMA panel, local flood permit and any floodway or base-elevation requirements."
                if flood else "Check the Town's §8.7 boundary and performance standards. An overlap does not expand permitted uses.")
        hits=[hit(k,min(1,unary_union(gs).area/projected.area),effect) for k,gs in sorted(groups.items())]
    except (GEOSException,ValueError,TypeError,KeyError,AttributeError):
        return layer(name,source,scope,[],True)
    return layer(name,source,scope,hits)


async def screen(client, lot, latitude, fetch_layer, esri_polygon):
    factor=3.280839895*math.cos(math.radians(latitude))
    if lot.is_empty or not lot.is_valid or lot.area<=0 or not 2<factor<3:
        raise ValueError("Invalid Middleton fee polygon")
    p=scale(lot,xfact=1/factor,yfact=1/factor,origin=(0,0))
    box=",".join(f"{v:.3f}" for v in p.buffer(.35).bounds)
    tasks=(fetch_layer(client,ZONEII,box,"ZII_NUM",timeout=9,require_3857=True,envelope=True),
           fetch_layer(client,FEMA,box,"FLD_ZONE,SFHA_TF,DFIRM_ID,SOURCE_CIT",timeout=13,
                       require_3857=True,envelope=True,
                       where="SFHA_TF='T'"),
           asyncio.to_thread(historical,p))
    dep,flood,hist=await asyncio.gather(*tasks,return_exceptions=True)
    out={"source_url":MAP,"district":None,"candidates":[],"layers":[],"map_available":False}
    if not isinstance(hist,Exception):
        out["district"],out["candidates"],water=hist
        out.update(map_available=True,layers=[water])
    else:
        out["layers"].append(layer("Dated Town watershed protection map",MAP,"Town reference unavailable.",[],True))
    for value,is_flood in ((dep,False),(flood,True)):
        rows,error=([],True) if isinstance(value,Exception) else value
        out["layers"].append(live(p,rows,error,esri_polygon,flood=is_flood))
    return out


def first_pass(parcel, mapped, state):
    if not exact_fee(parcel) or not isinstance(mapped,dict) or mapped.get("source_url")!=MAP:
        return None
    district=mapped.get("district")
    candidates=mapped.get("candidates",[])
    if district in BASE:
        match=f"The dated map shows {district} on nearly all of the selected parcel."
    elif mapped.get("map_available") and len(candidates)>1:
        match=f"The dated map crosses {', '.join(candidates)}; a single base district is withheld."
    else:
        match="No single historical base district is verified."
    refs=[{"title":"Middleton historical base zoning reference","source_url":MAP,
           "summary":match+" The Town map notes a May 2016 revision and January 2023 property lines. It does not verify current base zoning, later amendments, or a unit count.",
           "links":[{"name":"Town zoning bylaw review and draft changes","url":REVIEW}]}]
    layers=mapped.get("layers",[])
    if len(layers)==3:
        water,dep,flood=layers
        if wh:=water["mapped_overlays"]:
            text=("§8.2.4 lists 40,000 sq ft per structure, not per dwelling, 10% maximum building coverage and at least 75% land free of specified improvements. "
                  "Underlying frontage, width and height apply independently. Verify the operative overlay boundary."
                  if wh[0]["intersection"]=="most_or_all" else
                  "The older map overlaps only part of the parcel. Do not use this evidence to apply watershed dimensions across the entire site.")
            refs.append({"title":"Separate §8.2 watershed standards","summary":text,"source_url":CODE})
        if dep["mapped_overlays"]:
            refs.append({"title":"Separate §8.7 groundwater review","source_url":CODE,
                         "summary":"Adopted in 2021. New construction, reconstruction, expansions and new or expanded uses may be subject to groundwater standards. "
                                   "The impervious-area rule uses the portion of the lot in the overlay and the greater of 15% or 2,500 sq ft, with a stormwater compliance exception. "
                                   "Confirm the filed boundary and applicable permits, not a blanket cap or site-fit conclusion."})
        if flood["mapped_overlays"]:
            refs.append({"title":"Separate §8.1 floodplain permit review","source_url":CODE,
                         "summary":"The 2025 amendment references the July 8, 2025 Essex County FIRM and study. Development within the official overlay requires permit review. A mapped hazard hit does not establish jurisdiction across the full lot or a building elevation."})
    identity=(parcel["parcel_number"],parcel["loc_id"])
    if HEARING.get(identity)==str(parcel["assessor_site_address"]).strip().upper():
        refs.append({"title":"Separate October 22 zoning hearing notice","source_url":AGENDA,
                     "summary":"The Town notice pairs 319 North Main Street and 11 Rockaway Road. It does not establish the decision, approval, allowed uses or site capacity."})
    return {"status":"local_zoning_unverified","base_district":None,"base_concept":None,
            "map_url":MAP,"conditional_paths":[],"middleton_references":refs,
            "geographic_layer_checks":[*layers,*([state] if state else [])]}
