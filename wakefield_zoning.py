"""Dated georeferenced Wakefield zoning, not a survey or entitlement."""
import gzip
import json
from functools import lru_cache
from pathlib import Path
import re

from shapely.affinity import scale
from shapely.geometry import shape

MAP = "https://www.wakefieldma.gov/DocumentCenter/View/1325/Wakefield-Zoning-Maps-PDF"
CODE = "https://www.wakefieldma.gov/DocumentCenter/View/2639/Zoning-Recodification-Bylaw-Town-Meeting-November-2026-PDF"
CLERK = "https://www.wakefieldma.gov/DocumentCenter/View/2650/Zoning-Recodification-Bylaw-Letter-PDF"
LATER = "https://www.wakefieldma.gov/DocumentCenter/View/3080/Regular-Town-Meeting-Voters-Booklet-November-16-2026#page=9"
STATE = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=431"
FILE = Path(__file__).parent / "static_data/wakefield_geopdf.json.gz"
FINGERPRINT = "50449b8af91aa399d61c888af3589e2ecbd7d008127c21d1357427d3f3938c6e"
BASE = frozenset("SR GR SSR B LB NB I LI".split())
MOD = {
    "ANC":("Albion Neighborhood Commercial (MOD-NC)", "30 homes per acre maximum before other constraints, 20 ft minimum frontage, 20% minimum open space and 50% maximum lot coverage. The table distinguishes residential-only height of 2 stories/28 ft from mixed use at 3 stories/40 ft."),
    "GNC":("Greenwood Neighborhood Commercial (MOD-NC)", "30 homes per acre maximum before other constraints, 20 ft minimum frontage, 20% minimum open space and 50% maximum lot coverage. The table distinguishes residential-only height of 2 stories/28 ft from mixed use at 3 stories/40 ft."),
    "HRR":("High Rise Residential (MOD - HRR)", "33 homes per acre maximum before other constraints, 70 ft minimum frontage, 20% minimum open space, 30% maximum lot coverage and 10 stories/120 ft. The State found some HRR land overlaps the floodplain; check flood review separately."),
    "IL":("Industrial Lofts (MOD-IL)", "50 homes per acre maximum before other constraints, 35 ft minimum frontage, 20% minimum open space, 60% maximum lot coverage and 5 stories/57 ft."),
    "NMU":("North Ave Mixed Use (MOD-NMU)", "30 homes per acre maximum before other constraints, 20 ft minimum frontage, 20% minimum open space, 50% maximum lot coverage and 3 stories/40 ft. The use table does not allow MOD apartments alone; the State mandatory mixed-use rules apply."),
}


def atlas_name(code,name):
    if isinstance(code,str) and code.startswith("305MOD-") and (key:=code[7:]) in MOD:
        official=MOD[key][0]
        if name=="MBTA Communities Overlay District - "+official:
            return official


def parcel_ids(lot,loc):
    return bool(re.fullmatch(r"[0-9][0-9A-Z][0-9A-Z]?-[0-9A-Z]{2,4}-[0-9A-Z]{1,6}",str(lot or ""))
                and re.fullmatch(r"F_\d{6}_\d{7}",str(loc or "")))


def exact_fee(p):
    return (p.get("type")=="FEE" and p.get("parcel_number")==p.get("full_number")
            and parcel_ids(p.get("parcel_number"),p.get("loc_id")))


@lru_cache(maxsize=1)
def shapes():
    with gzip.open(FILE,"rt") as f:
        d=json.load(f)
    if (d.get("sha256")!=FINGERPRINT or d.get("crs")!="EPSG:3857"
            or not .9997<=d.get("boundary_jaccard",0)<=1 or not 0<=d.get("boundary_error_m",99)<=1
            or d["districts"].keys()!=BASE | MOD.keys() | {"SSFOD"}):
        raise ValueError("Unexpected Wakefield map metadata")
    g={k:shape(v) for k,v in d["districts"].items()}
    if any(v.is_empty or not v.is_valid or v.geom_type not in {"Polygon","MultiPolygon"} for v in g.values()):
        raise ValueError("Invalid Wakefield map geometry")
    return g


def screen(lot,factor,data=None):
    if lot.is_empty or not lot.is_valid or not lot.area>0 or not 2<factor<3:
        raise ValueError("Invalid Wakefield parcel geometry")
    area=scale(lot,xfact=1/factor,yfact=1/factor,origin=(0,0))
    data=shapes() if data is None else data
    shares={k:v.intersection(area).area/area.area for k,v in data.items()}
    candidates=[k for k in BASE if shares[k]>.005]
    chosen=candidates[0] if len(candidates)==1 and shares[candidates[0]]>=.98 else None

    def layer(name,page,keys):
        detail=[]
        for k in keys:
            ratio=shares[k]
            if ratio<=0:
                continue
            ss=k=="SSFOD"
            rule=("The adopted §9.8 permits self-storage only by separate special permit in this overlay. It supplies no residential allowance."
                  if ss else
                  "Dated Town exhibit. Compare local geography with the separate State atlas, not proof of project approval.")
            detail.append({"name":"Self-Storage Facility Overlay District" if ss else MOD[k][0],
                "intersection":"most_or_all" if ratio>=.98 else "part" if ratio>=.02 else "boundary_or_sliver",
                "effect":rule,"rule_url":CODE+("#page=96" if ss else "#page=98")})
        return {"name":name,"source_url":MAP+f"#page={page}",
            "status":"mapped_intersections" if detail else "none_in_this_layer",
            "scope_note":"Dated municipal map exhibit only. Other overlays and later amendments are not verified.",
            "mapped_overlays":detail}

    return {"source_url":MAP,"district":chosen,"state":"historical_match" if chosen else "split_or_unmatched",
        "town_mod":layer("October 2024 Town MBTA Communities Overlay reference",9,MOD),
        "self_storage":layer("Town Self-Storage Facility Overlay reference",6,("SSFOD",))}


def first_pass(mapped,state):
    mapped=mapped or {}
    local=mapped.get("town_mod")
    refs=[{"title":"May 2022 Town base zoning reference",
        "summary":((f"The dated Town exhibit shows {mapped['district']} at this parcel. " if mapped.get("district")
                   else "No single base district is supported by the dated Town map. " if mapped.get("state")=="split_or_unmatched"
                   else "Town map geometry unavailable for this parcel. ")
                  +"The April 2026 Clerk notice says Article 11 preserved the zoning map. This does not verify current base zoning or all active overlays."),
        "source_url":MAP,"links":[{"name":"Clerk notice and April 2026 partial State approval","url":CLERK}]}]
    local_hits=(local or {}).get("mapped_overlays",[])
    state_hits=(state or {}).get("mapped_overlays",[])
    if local_hits or state_hits:
        refs.append({"title":"Separate Town §9.9 multifamily pathway",
            "summary":"If it applies, §9.9 is an opt-in route, not a way to combine base and overlay standards. Qualifying multifamily is by right, subject to Zoning Board of Appeals site plan review. Separately mapped overlays, frontage, flood risk and other project rules still need verification.",
            "source_url":CODE+"#page=98","links":[{"name":"March 2025 State compliance review","url":STATE}]})
        if (len(local_hits)==len(state_hits)==1
                and local_hits[0]["name"]==state_hits[0]["name"]
                and all(h["intersection"]=="most_or_all" for h in [local_hits[0],state_hits[0]])):
            name=local_hits[0]["name"]
            rule=next((text for label,text in MOD.values() if name==label),None)
            if rule:
                refs.append({"title":f"Conditional §9.9 standards: {name}",
                    "summary":rule+" These are bylaw standards, not estimated buildable units or confirmed eligibility.",
                    "source_url":CODE+"#page=99"})
        else:
            refs.append({"title":"Overlay coverage needs parcel-specific review",
                "summary":"The Town and State checks do not both show the same single subdistrict over nearly all the parcel. Do not apply one set of dimensions across the lot.",
                "source_url":MAP+"#page=9"})
        refs.append({"title":"Separate affordability tests",
            "summary":"Published §9.9.11 lists at least 10% affordable at up to 80% AMI from eight homes, at least one affordable home, and rounding fractions of .5 or more up. The November 2026 warrant separately proposed rounding and payment-in-lieu changes under the general affordability provisions; their operative effect is not verified here. Do not use the general 18% proposal to replace the MOD rule.",
            "source_url":CODE+"#page=102","links":[{"name":"November 2026 Town Meeting voter booklet","url":LATER}]})
    return {"status":"local_zoning_unverified","base_district":None,"base_concept":None,
        "map_url":MAP,"conditional_paths":[],"wakefield_references":refs,
        "geographic_layer_checks":[l for l in (local,mapped.get("self_storage"),state) if l]}
