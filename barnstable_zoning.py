"""Barnstable's verified village parcel identity and bounded Town zoning sources."""
import math
import re

from parcel_engine import clean, STREET_TYPES, street_tokens
from shapely.ops import unary_union

GIS = "https://gis.townofbarnstable.us/arcgis/rest/services/ViewPermitTOBgis/ViewPermit_MapService/MapServer/"
SOURCE, PARCEL = GIS+"5", GIS+"26"
MAP = "https://www.barnstable.gov/Departments/GIS/Zoning_Maps/Town-Wide-Zoning-Map-(Last-Updated-05-01-2026)-.pdf"
CODE = "https://ecode360.com/31772702"
DOWNTOWN = "https://ecode360.com/42606460"
SPRING = "https://barnstable.gov/BoardsCommittees/TownCouncil/Minutes/2026/03-26-2026_Mins.pdf#page=11"
PENDING = "https://barnstable.gov/BoardsCommittees/TownCouncil/Minutes/2026/11-05-26_mins_(002).pdf"
BASE = set("B|BA|CBD - CB|CBD - CRNB|CBD - CV|CBD - LBSB|CVD|DH|DMS|DN|DV|HB|HC|HH|HO|IND|INDltd|MAH|MB-A1|MB-A2|MB-B|MMVD|R-2C|RAH|RB|RC|RC-1|RC-2|RD-1|RF|RF-1|RF-2|RG|S&D|SD-1|TC|UB|VB-A|WBVBD".split("|"))
VILLAGES = {"BARNSTABLE":"BA","CENTERVILLE":"CE","COTUIT":"CT","HYANNIS":"HY",
            "MARSTONS MILLS":"MM","OSTERVILLE":"OS","WEST BARNSTABLE":"WB"}
QUALIFIERS = {**VILLAGES,"CENT.":"CE","OST.":"OS"}
LAYERS = {
    "resource":(GIS+"6","district_name","Town Resource Protection Overlay",
                {"RPOD":("Resource Protection Overlay District","https://ecode360.com/6558462",
                         "Section 240-36 includes separate resource and water-quality rules. This is not environmental clearance.")}),
    "water":(GIS+"20","district_type","Town groundwater and well protection",
             {"GP":("Groundwater Protection Overlay District","https://ecode360.com/6558420",
                    "Check §240-35 separately from base zoning. This is not a determination about wells or project clearance."),
              "WP":("Well Protection Overlay District","https://ecode360.com/6558420",
                    "Check the §240-35 well protection provisions and site location; this is not the separate Aquifer Protection overlay.")}),
}


def request_parts(address):
    places = "|".join(sorted(VILLAGES,key=len,reverse=True))
    m = re.fullmatch(rf"(.+?)(?:,\s*|\s+)({places})(?:,\s*|\s+)(?:MA|Massachusetts)"
                     r"(?:(?:,\s*|\s+)\d{{5}}(?:-\d{{4}})?)?",address.strip(),re.I)
    return (m[1], None if m[2].upper()=="BARNSTABLE" else VILLAGES[m[2].upper()]) if m else (None,None)


def civic_street(address):
    return request_parts(address)[0]


def parcel_ids(parcel):
    lot,loc=parcel.get("parcel_number"),parcel.get("loc_id")
    if (parcel.get("type")=="FEE" and lot==parcel.get("full_number")
            and re.fullmatch(r"\d{3}_\d{3}(?:_\d{3})?",str(lot or ""))
            and re.fullmatch(r"F_\d{6}_\d{7}",str(loc or ""))):
        return lot,loc


def civic(value):
    if not isinstance(value,str):
        return None
    # Only verified local qualifiers may be normalized; unknown punctuation is
    # not stripped into a different street, range or condo address.
    m = re.fullmatch(r"([1-9]\d{0,5}[A-Z]?)\s+([A-Z0-9.' -]+?)(?:\s+\(([A-Z. ]+)\))?(?:,\s*([A-Z ]+))?",
                     " ".join(value.upper().split()))
    if not m:
        return None
    n,s,parent,tail=m.groups()
    if (parent and parent not in QUALIFIERS) or (tail and tail not in VILLAGES):
        return None
    a,b=QUALIFIERS.get(parent),VILLAGES.get(tail)
    if a and b and a!=b:
        return None
    tokens=tuple(street_tokens(s))
    return (n,tokens,a or b) if tokens else None


def variants(street):
    tokens=street_tokens(street)
    if not tokens:
        return set()
    forms={" ".join(tokens),clean(street)}
    forms.update(" ".join([*tokens[:-1],short]) for short,long in STREET_TYPES.items() if tokens[-1]==long)
    forms={v for v in forms if re.fullmatch(r"[A-Z0-9 ]{1,100}",v)}
    return forms | {f"{v} ({q})" for v in forms for q in QUALIFIERS}


def state_match(attrs, address):
    line, village = request_parts(address)
    req, got = civic(line),civic(attrs.get("SITE_ADDR"))
    if not req or not got or not got[2] or req[2] or attrs.get("CITY")!="BARNSTABLE":
        return False
    return (req[:2]==got[:2] and str(attrs.get("ADDR_NUM"))==got[0]
            and (village is None or got[2]==village))


def town_match(attrs, parcel):
    ids=parcel_ids(parcel)
    requested,actual=civic(parcel.get("assessor_site_address")),civic(attrs.get("SITE_ADDR"))
    if not ids or not requested or not actual or not requested[2]:
        return False
    lot,loc=ids
    tag=lot.replace("_","")
    return ((attrs.get("LOC_ID"),attrs.get("MAPPAR"),attrs.get("PARCEL_ID"))==(loc,tag,tag)
            and actual[:2]==requested[:2] and (actual[2] is None or actual[2]==requested[2])
            and attrs.get("GIS_VILLAGE")==requested[2] and str(attrs.get("ADDR_NUM"))==requested[0])


def empty_review():
    return {"source_url":SOURCE,"fee_matched":False,"state":"unavailable","district":None,"layers":{}}


def _shares(rows, geometry, field, labels):
    if rows is None:
        return None
    out={}
    for attrs,g,_ in rows:
        raw=attrs.get(field)
        code=raw.strip() if isinstance(raw,str) else None
        if code not in labels:
            return None
        out.setdefault(code,[]).append(g.intersection(geometry))
    return {k:min(1.0,unary_union(v).area/geometry.area) for k,v in out.items()}


def map_review(base,layers,geometry,attrs):
    r=empty_review()
    r["fee_matched"]=True
    districts=_shares(base,geometry,"ZONING_DISTRICT",BASE)
    if districts is not None:
        eligible=[c for c,v in districts.items() if v>=.98]
        if len(eligible)==1 and sum(v for c,v in districts.items() if c!=eligible[0]) < .005:
            code=eligible[0]
            flag=str(attrs.get("GIS_ZONING") or "").strip()
            if flag==code and not attrs.get("GIS_ZONING_SPLIT"):
                r.update(state="matched",district=code)
            else:
                r.update(state="flag_conflict",polygon_district=code,parcel_flag=flag or None)
        else:
            r["state"]="split_or_unmatched"
    r["layers"]={k:_shares(layers.get(k),geometry,field,options) for k,(_,field,_,options) in LAYERS.items()}
    return r


def first_pass(zone,review,state_layer):
    if review.get("source_url")!=SOURCE:
        return None
    fee=review.get("fee_matched") is True
    district=zone.get("district") if (fee and review.get("state")=="matched" and zone.get("source_url")==SOURCE
                                     and zone.get("district")==review.get("district") and review.get("district") in BASE) else None
    checks,refs=[],[]
    for key,(url,_,name,labels) in LAYERS.items():
        data=(review.get("layers") or {}).get(key)
        valid=(fee and isinstance(data,dict) and set(data)<=labels.keys()
               and all(type(p) in (float,int) and math.isfinite(p) and 0<p<=1 for p in data.values()))
        matches=[{"name":labels[c][0],"rule_url":labels[c][1],"effect":labels[c][2],
                  "intersection":"most_or_all" if p>=.98 else "part" if p>=.02 else "boundary_or_sliver"}
                 for c,p in sorted(data.items())] if valid else []
        checks.append({"name":name,"source_url":url,
                       "status":"mapped_intersections" if matches else "none_in_this_layer" if valid else "unavailable",
                       "mapped_overlays":matches,
                       "scope_note":"Named Town layer only. Aquifer Protection, historic and flood reviews are separate and not cleared here."})
    if fee and review.get("state")=="flag_conflict" and review.get("polygon_district") in BASE:
        recorded=review.get("parcel_flag")
        label=recorded if isinstance(recorded,str) and re.fullmatch(r"[A-Za-z0-9 &-]{1,24}",recorded) else "unconfirmed or split"
        refs.append({"title":"Town map and parcel field need reconciliation",
                     "summary":f"The zoning polygon shows {review['polygon_district']}; the separate parcel flag is {label}. No base district is assigned from conflicting sources.",
                     "source_url":SOURCE})
    if district in {"DMS","DN","DV"}:
        refs.extend([
            {"title":"Downtown Hyannis adopted rules",
             "summary":"Check the district-specific use, form, parking and review requirements in §240-24.1. No site fit or unit count is verified.",
             "source_url":DOWNTOWN},
            {"title":"March 2026 Downtown Village boundary order",
             "summary":"The Council adopted Map 5 as amended, not the original proposal to repeal the Downtown Village district.",
             "source_url":SPRING},
            {"title":"Downtown proposals are not adopted rules",
             "summary":"The November 5 Council vote continued items 2027-007, 2027-008 and 2027-009 to December 17, 2026. The proposed height, front setbacks and boundary changes are separate from current zoning.",
             "source_url":PENDING},
        ])
    return {"status":"zoning_concept_only" if district else "local_zoning_unverified","base_district":district,
            "base_concept":None,"map_url":SOURCE,"conditional_paths":[],"barnstable_references":refs,
            "geographic_overlay_check":checks[0],"geographic_layer_checks":checks+([state_layer] if state_layer else [])}
