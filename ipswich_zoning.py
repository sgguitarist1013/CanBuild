"""Ipswich signed parcel schedule, separate State geography, and flood conflict."""
import re

import essex_flood
from parcel_engine import street_tokens

BASE = "https://www.ipswichma.gov/DocumentCenter/View/1019/Zoning-Map"
CODE = "https://www.ipswichma.gov/DocumentCenter/View/18214/Ipswich-Protective-Zoning-Bylaw-As-Amended-Through-October-2023"
VOTE = "https://www.ipswichma.gov/DocumentCenter/View/17959/Record-of-Action---ATM-05-13-2025"
FLOOD = "https://www.ipswichma.gov/DocumentCenter/View/17960/2025-06-16-Special-Town-Meeting-Minutes"
AG = "https://massago.hylandcloud.com/231publicaccess/api/Document/Abk4Sck1XNwgFRMEY9kqREn%C3%81m519kmzN3h4eMWfnTQA4NmXLfzfhTG5PHJc9iKOSUKeASKJP7KhWa7a4XHCTync%3D/"
FLOOD_AG = "https://massago.hylandcloud.com/231publicaccess/api/Document/AbFMffqdkBoqA07p3AHrMu1nEr5WCsWUe6vRbXM%C3%89PeUznBwFarul5PBDePFzOz92V%C3%8995E1Pmelrzxh4ZD4YBFOU%3D/"
STATE = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=181"
FLOOD_SCOPE = ("Current FEMA special flood hazard geography. The Town separately incorporates July 8, 2025 Essex County "
               "FIRM and study in §IX.D. Check the effective panel, any later amendments and local permit rules.")
SUBDISTRICTS = {
    "144MOD1": ("MOD-1", 22, 45, 5, 80),
    "144MOD2": ("MOD-2", 20, 45, 5, 80),
    "144MOD3": ("MOD-3", 15, 37, 30, 40),
    "144MOD4": ("MOD-4", 22, 45, 5, 80),
}

# Adopted May 13, 2025 Article 18 §IX.V.B.1, physical page 18. Exact base
# records only. Survey/subdivision changes need independent identity evidence.
SCHEDULE = {
    "144MOD1": {"41B":"216", "42A":"185 185A 186 196A 198 199 201 202"},
    "144MOD2": {"41B":"171 212 213 215 217 242A 244 246 259-264 271-281 283 285-289 292-295 326 327",
                "41D":"1 3 4 28 32 32A 36-39 39A 39B 143-145 149-152",
                "42A":"194 238 246 248 249", "42C":"49"},
    "144MOD3": {"41C":"80D", "41D":"79A 80 80A 80B", "53B":"45 47A"},
    "144MOD4": {"41B":"277 291 295 295A 296-298 298A",
                "42A":"177-184 200 203-211 211A 212 214-219 223-236 240-244 245A 258 259 261 274 285"},
}


def civic_parts(s):
    if not isinstance(s, str):
        return None
    m = re.fullmatch(r"([1-9][0-9]{0,5})(?:\s*[-–—]\s*([1-9][0-9]{0,5})|([A-Z]))?\s+([A-Z][A-Z0-9 .]{0,118})",
                     s.strip().upper())
    if not m:
        return None
    a,b,suffix,street=m.groups()
    if (b and int(b)<=int(a)) or re.search(r"\b(?:UNIT|APT|APARTMENT|SUITE)\b",street):
        return None
    return (f"{a}-{b}" if b else a+(suffix or ""), street)


def parcel_ids(lot,loc):
    return bool(re.fullmatch(r"[0-9]{1,3}[A-Z]? +[0-9]{3}[A-Z]? +[0-9]{1,5}[A-Z]?",str(lot or ""))
                and re.fullmatch(r"F_[0-9]{6}_[0-9]{7}",str(loc or "")))


def exact_fee(p):
    lot=p.get("parcel_number")
    return (p.get("type")=="FEE" and lot==p.get("full_number") and parcel_ids(lot,p.get("loc_id"))
            and bool(civic_parts(p.get("assessor_site_address"))))


def state_match(a,parts):
    site=civic_parts(a.get("SITE_ADDR"))
    return bool(site and a.get("CITY")=="IPSWICH" and a.get("ADDR_NUM")==parts[0]==site[0]
                and street_tokens(parts[1])==street_tokens(site[1])==street_tokens(a.get("FULL_STR")))


def schedule(lot):
    m=re.fullmatch(r"([0-9]{1,3}[A-Z]?) +(\d{3})([A-Z]?) +0",lot)
    if not m:
        return []
    sheet,n,suffix=m.groups()
    lot_id=str(int(n))+suffix
    def matches(token):
        if "-" not in token:
            return token==lot_id
        lo,hi=map(int,token.split("-"))
        return not suffix and lo<=int(n)<=hi
    return [key for key,sheets in SCHEDULE.items() if any(matches(t) for t in sheets.get(sheet,"").split())]


async def coastal_screen(client, lot, latitude, fetch_layer, esri_polygon):
    return await essex_flood.coastal_screen(client, lot, latitude, fetch_layer, esri_polygon,
                                          scope=FLOOD_SCOPE, rule_url=FLOOD+"#page=3")


def unavailable_coastal(esri_polygon):
    return essex_flood.flood_result(None,[],True,esri_polygon,scope=FLOOD_SCOPE,rule_url=FLOOD+"#page=3")


def first_pass(p,state,coastal=None):
    if not exact_fee(p):
        return None
    refs=[{"title":"Ipswich conventional zoning map, reference only","source_url":BASE,
           "summary":"The October 2016 map does not verify the current base district or later changes."}]
    hits=(state or {}).get("mapped_overlays",[])
    scheduled=schedule(p["parcel_number"])
    estes=((p["parcel_number"],p["loc_id"])==("42A 186 0","F_834028_3072629")
           and (c:=civic_parts(p["assessor_site_address"])) and c[0]=="6" and street_tokens(c[1])==["ESTES","STREET"])
    match=(scheduled[0] if len(scheduled)==1 and len(hits)==1
           and hits[0].get("intersection")=="most_or_all" and hits[0].get("district_key")==scheduled[0] else None)
    if scheduled or hits:
        detail=("The adopted lot schedule names "+", ".join(SUBDISTRICTS[s][0] for s in scheduled)+". "
                if scheduled else "The exact assessor lot does not independently match the adopted schedule. ")
        refs.append({"title":"Adopted Ipswich §IX.V multifamily overlay","source_url":VOTE+"#page=18",
                     "summary":"Town Meeting adopted Article 18 on May 13, 2025. "+detail
                               + ("The State map and one scheduled subdistrict agree for most of this parcel. This does not verify site eligibility."
                                  if match else "The schedule and State geography do not establish one matching whole-lot path. Dimensional standards are withheld."),
                     "links":[{"name":"Signed December 19, 2025 Attorney General decision, Case 11860","url":AG},
                              {"name":"Separate January 29, 2026 State compliance determination","url":STATE}]})
    if estes:
        refs.append({"title":"6 Estes: excluded from the State capacity model","source_url":STATE.replace("page=181","page=182"),
                     "summary":"The State removed this specific parcel’s land area and modeled units because §IX.D floodplain rules could "
                               "limit by-right development. The adopted Town schedule names MOD-1; the model exclusion is neither "
                               "a local rezoning nor a permit decision. No site capacity is shown."})
    if match:
        name,density,height,space,coverage=SUBDISTRICTS[match]
        if match=="144MOD4":
            use=("MOD-4 requires mixed use with a nonresidential ground-floor component in the principal building. Any ground-floor residential portion must be less than half of usable space and subordinate. "
                 "Section H lists 10% affordability at 80% area median income for mixed-use rental and ownership, with at least one affordable unit above nine.")
        else:
            use=("Qualifying multifamily is by right subject to site plan review. The Planning Board can impose reasonable terms under the adopted rules.")
        dims=(" District minimum lot area is 10,000 sq ft and maximum building area is 8,000 sq ft per story."
              if match=="144MOD3" else "")
        refs.append({"title":f"Adopted district standards: {name}","source_url":VOTE+"#page=19",
                     "summary":f"{use} The district lists {density} dwellings per acre rounded down, 3 stories/{height} ft, "
                               f"{space}% minimum open space and {coverage}% maximum building coverage.{dims} "
                               "These are district standards, not a parcel yield."})
        if match!="144MOD4":
            refs.append({"title":"Affordability: verify the seven-unit boundary","source_url":VOTE+"#page=22",
                         "summary":"Town §IX.V.H lists 15% at 80% area median income for ownership, with at least one affordable dwelling "
                                   "at seven or more units. The State letter summarizes this as over seven. Do not underwrite a seven-unit threshold "
                                   "from that summary. Rental projects have a separate 10% standard at 60% area median income, at least one above nine.",
                         "links":[{"name":"State summary for comparison","url":STATE.replace("page=181","page=182")}]})
    layers=[]
    if isinstance(coastal,dict) and coastal.get("source_url")==essex_flood.FEMA_SOURCE:
        layers.append(coastal)
    if estes or (isinstance(coastal,dict) and coastal.get("source_url")==essex_flood.FEMA_SOURCE and coastal.get("mapped_overlays")):
        refs.append({"title":"Separate Ipswich §IX.D floodplain permit review","source_url":FLOOD+"#page=6",
                     "summary":"June 2025 Article 2 requires permits for development in the local Floodplain Overlay District. "
                               "Confirm the local boundary and effective maps; FEMA clipping does not establish buildability.",
                     "links":[{"name":"Signed October 24, 2025 Attorney General decision, Case 11966","url":FLOOD_AG}]})
    if state:
        layers.append(state)
    return {"status":"local_zoning_unverified","base_district":None,"base_concept":None,"map_url":BASE,
            "conditional_paths":[],"ipswich_references":refs,"geographic_layer_checks":layers}
