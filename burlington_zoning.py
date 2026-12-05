"""Burlington Town zoning snapshots and scoped evidence; no modeled yield."""
import re

from shapely.ops import unary_union

from parcel_engine import requested_house_number, street_tokens

FEED = "https://services3.arcgis.com/MwjnYpTZ2CQCklYR/arcgis/rest/services/GeneralFeatures/FeatureServer"
SOURCE = FEED + "/310"
MAP = "https://www.burlington.org/1302/GIS-Maps-and-Apps"
CODE = "https://www.burlington.org/Archive/38"
MAPS = "https://www.burlington.org/380/Bylaws-Maps"
LETTER = "https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=72"
ART16 = "https://www.burlington.org/1393/September-2026-Zoning-Amendments"
MOTION = "https://www.burlington.org/DocumentCenter/View/21497/26-6-23-Zoning-Change-Motion---49-MTP-from-IG-to-BG"
KIMBALL = "https://www.burlington.org/1348/May-2026-Zoning-Amendments"
BASE_CODES = frozenset("BG BL BT I IG IR OS PD RC RG RO ROW".split())
LAYERS = {
    "civic": ("Town Civic Center overlay", FEED+"/315", "Civic Center"),
    "central": ("Town Central Business overlay", FEED+"/319", "Central Business"),
    "wireless": ("Town Wireless Communications overlay", FEED+"/311", "Wireless Communication"),
}
ALIASES = {"CRT":"COURT", "TPK":"TURNPIKE", "TPKE":"TURNPIKE"}


def street_key(street):
    tokens = street_tokens(street)
    if tokens:
        tokens[-1] = ALIASES.get(tokens[-1], tokens[-1])
    return tuple(tokens)


def civic_key(value):
    if not isinstance(value,str):
        return None
    parts=value.split(maxsplit=1)
    number=requested_house_number(value)
    if len(parts)!=2 or not number or parts[0].upper()!=number or not re.fullmatch(r"[1-9]\d{0,5}[A-Z]?",number):
        return None
    # Do not accept range tails or unit descriptions as one numbered street.
    if not (tokens:=street_key(parts[1])) or not re.fullmatch(r"[A-Z][A-Z0-9 .'-]*",parts[1],re.I):
        return None
    if any(t in {"UNIT","APT","APARTMENT","SUITE","STE","BLDG"} for t in tokens):
        return None
    return number, tokens


def parcel_ids(lot, loc):
    return bool(re.fullmatch(r"\d{1,3}-\d{1,5}-\d{1,3}",str(lot or "")) and
                re.fullmatch(r"M_\d{6}_\d{6}",str(loc or "")))


def exact_fee(parcel):
    return (parcel.get("type")=="FEE" and parcel.get("full_number")==parcel.get("parcel_number") and
            parcel_ids(parcel.get("parcel_number"),parcel.get("loc_id")) and
            civic_key(parcel.get("assessor_site_address")) is not None)


def same_case(parcel, lot, loc, civic):
    return (exact_fee(parcel) and parcel["parcel_number"]==lot and parcel["loc_id"]==loc and
            civic_key(parcel["assessor_site_address"])==civic_key(civic))


def disputed(parcel):
    return same_case(parcel,"56-63-0","M_223712_913599","49 MIDDLESEX TURNPIKE")


def groups(rows, parcel, label):
    if rows is None:
        return None
    out={}
    for a,g,area in rows:
        k=label(a)
        if k is None:
            return None
        if area > max(1, parcel.area*.001):
            out.setdefault(k,[]).append(g.intersection(parcel))
    return {k:unary_union(geometries).area/parcel.area for k,geometries in out.items()}


def base_label(a):
    code=a.get("zoning")
    if not isinstance(code,str) or code not in BASE_CODES:
        return None
    pd=a.get("PDName")
    if code=="PD":
        n=a.get("pdNumb")
        if not isinstance(pd,str) or not re.fullmatch(r"[A-Za-z0-9 ()&.,'’-]{1,85}",pd.strip()) or type(n) is not int or not 1<=n<=30:
            return None
        return f"PD {n}: {pd.strip()}"
    return code


def map_review(base, overlays, lot, parcel):
    shares=groups(base,lot,base_label)
    label,share=next(iter(shares.items())) if shares and len(shares)==1 else (None,0)
    matched=label if label!="ROW" and share>=.98 and not disputed(parcel) else None
    layers={}
    for key,(name,url,attr) in LAYERS.items():
        def layer_label(a):
            return attr if a.get("ZONEDESC")==attr and parcel_ids(a.get("MAP_PAR_ID"),a.get("LOC_ID")) else None
        hits=groups(overlays.get(key),lot,layer_label)
        scope="Published Town polygon only. An intersection is not project eligibility and does not establish whether other overlays apply."
        layers[key]={"name":name,"source_url":url,"scope_note":scope,
            "status":"unavailable" if hits is None else "mapped_intersections" if hits else "none_in_this_layer",
            "mapped_overlays":[{"name":name.removeprefix("Town "),"intersection":"most_or_all" if s>=.98 else "part",
                "effect":scope,"rule_url":MAPS} for s in (hits or {}).values()]}
    return {"source_url":SOURCE,"fee_matched":True,"district":matched,"layers":layers,
            "state":"source_conflict" if disputed(parcel) else "matched" if matched else
                "unavailable" if shares is None else "split_or_unmatched",
            "base_shares":[{"district":k,"approximate_pct":round(v*100,1)} for k,v in sorted((shares or {}).items())]}


def first_pass(zone, mapped, state, parcel):
    refs=[]
    if disputed(parcel):
        refs.append({"title":"49 Middlesex Turnpike: Town map and rezoning record need reconciliation",
            "summary":"The Town GIS shows General Industrial (IG). Article 16 proposed General Business (BG) and received a favorable Planning Board recommendation. The Town's motion exhibit does not certify the vote or State approval and publication. Neither district is applied here as current zoning.",
            "source_url":ART16,"links":[{"name":"Town parcel-specific motion exhibit","url":MOTION},{"name":"Town GIS base layer","url":SOURCE}]})
    elif zone:
        refs.append({"title":"Town zoning map snapshot",
            "summary":"The municipal GIS shows the mapped district. The layer was edited October 5, 2026, but that is not a bylaw effective date. Later amendments and project rules are not verified here.",
            "source_url":MAP})
    elif mapped["base_shares"]:
        refs.append({"title":"No unique Town base match",
            "summary":"The parcel map does not verify a single usable district across this lot.",
            "source_url":SOURCE})
    if same_case(parcel,"31-130-0","M_227054_916799","8 KIMBALL COURT"):
        refs.append({"title":"8 Kimball Court: wireless petition",
            "summary":"The Town records an unfavorable Planning Board recommendation in April 2026. This is not a certified Town Meeting disposition or a new overlay designation.",
            "source_url":KIMBALL})
    if state and state["status"]=="mapped_intersections":
        refs.extend([
            {"title":"§8.6 MBTA Communities Multi-Family Overlay, State-reviewed pathway",
             "summary":"The September 2025 determination relied on §8.6.2 allowing qualifying multifamily without other Town special permits. It also reviewed at least 15% deed-restricted affordability at up to 80% of area median income for projects of at least four homes. Check later amendments, local applicability and all site requirements before underwriting; no unit count follows from a map hit.",
             "source_url":LETTER},
        ])
    if same_case(parcel,"42-99-0","M_225719_915542","1 LITTLES BROOK COURT"):
        refs.append({"title":"1 Littles Brook Court: State excluded modeled capacity",
            "summary":"The September 2025 State letter identifies this parcel and removed its units from the district compliance model because it appeared to lack frontage and access on a Burlington way. The mapped overlap does not resolve access or current site feasibility.",
            "source_url":LETTER})
    return {"status":"zoning_concept_only" if zone else "local_zoning_unverified",
        "base_district":zone.get("district"),"map_url":SOURCE,"base_concept":None,
        "conditional_paths":[],"burlington_references":refs,
        "geographic_layer_checks":list(mapped["layers"].values())+([state] if state else [])}
