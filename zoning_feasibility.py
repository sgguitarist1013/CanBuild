"""A source-linked zoning screen, independent of financial release gates."""
import re
import hingham_zoning
import needham_zoning
import concord_zoning
import beverly_zoning
import marlborough_zoning
import medford_zoning
import medway_zoning
import dartmouth_zoning
import weymouth_zoning
import dedham_zoning
import grafton_zoning
import fall_river_zoning
import woburn_zoning
import braintree_zoning
import canton_zoning
import norwood_zoning
import barnstable_zoning
import plymouth_zoning
import quincy_zoning
import mvpc_zoning
import salem_zoning
import danvers_zoning
import waltham_zoning
import winchester_zoning
import wakefield_zoning
import melrose_zoning
import stoneham_zoning
import saugus_zoning
import lynn_zoning
import lynnfield_zoning
import peabody_zoning
import marblehead_zoning
import middleton_zoning
import nahant_zoning
import ipswich_zoning
import swampscott_zoning
import burlington_zoning
import weston_zoning
import wellesley_zoning
from municipal_zoning import (ATLAS_SOURCE, BELMONT, BELMONT_CODE, BOSTON, BROOKLINE, CAMBRIDGE_OVERLAY_SOURCE, CHELSEA, CHICOPEE,
                              LOWELL, LOWELL_CODE, MEDFIELD, NEWTON, REVERE, SNAPSHOT_CONNECTORS, SOMERVILLE_PARCEL_SCREENS,
                              WATERTOWN, WRENTHAM_FLOODPLAIN, WRENTHAM_SPECIAL_USE, WRENTHAM_WATERSHED,
                              WRENTHAM_ZONE_II)

SOM_OVERLAY = SOMERVILLE_PARCEL_SCREENS[0][1]
CAM_MULTI = "https://www.cambridgema.gov/cdd/projects/zoning/multifamilyhousing"
CAM_AHO = "https://www.cambridgema.gov/cdd/housing/housingdevelopment/aho"
SOM_AH = ("https://online.encodeplus.com/regs/somerville-ma/doclibrary.aspx"
          "?id=97ec2981-fdc2-407a-b6fb-8b75157f0a29#page=2")
CAM_HARVARD = "https://library.municode.com/ma/cambridge/codes/zoning_ordinance?nodeId=ZOOR_ART20.000OVDI_20.50HASQ"
CAM_MAPS = "https://www.cambridgema.gov/cdd/zoninganddevelopment/zoning/maps"
CAM_OVERLAY_DISTRICTS = "https://library.municode.com/ma/cambridge/codes/zoning_ordinance?nodeId=ZOOR_ART20.000OVDI"
CAM_CENTRAL = "https://www.cambridgema.gov/cdd/zoninganddevelopment/advcomms/centraladvcomm"
CAM_ECCE = "https://library.municode.com/ma/cambridge/ordinances/zoning_ordinance?nodeId=1372470"
CAM_OVERLAY_REFERENCES = {
    ("harvard square", "20.50"): (
        "Article 20.50 can change dimensional limits and trigger additional development review.", CAM_HARVARD),
    ("harvard square overlay district", "20.50"): (
        "Article 20.50 can change dimensional limits and trigger additional development review.", CAM_HARVARD),
    ("basement housing", "20.600"): (
        "Some existing multifamily buildings can seek a special permit for new basement units. A map match is not permission; building and use criteria must be met.", CAM_MAPS),
    ("central square", "20.300"): (
        "Central Square has additional development-review and design rules. The Advisory Committee reviews and comments on applicable proposals.", CAM_CENTRAL),
    ("central square / mass and main", "20.307"): (
        "Both areas are mapped. Central Square review still matters; the Mass and Main mixed-income path can change dimensional standards only subject to its special-permit and affordability rules.", CAM_OVERLAY_DISTRICTS),
    ("eastern cambridge housing overlay (echo)", "20.40"): (
        "ECHO can change residential development rules and permitted heights; check the separate height map and underlying district before using a height or floor-area number.", CAM_OVERLAY_DISTRICTS),
    ("east cambridge community enhancement (ecce)", "20.1200"): (
        "The Planning Board can grant project-specific dimensional changes through an ECCE special permit; this is not a by-right increase.", CAM_ECCE),
    ("echo / ecce", "20.1200"): (
        "Both overlays are mapped. A project subject to an ECCE overlay special permit does not use the ECHO provisions; do not combine the two allowances.", CAM_ECCE),
    ("prospect street", "20.200"): (
        "Additional dimensional and review standards can apply along Prospect Street. Check the project and frontage before relying on the base envelope.", CAM_OVERLAY_DISTRICTS),
}
CITY_OVERLAY_LAYERS = {
    "HINGHAM": ((hingham_zoning.FLOOD_URL, "Town Part B floodplain district"),
                (hingham_zoning.OVERLAY_URL, "Town Part C multifamily overlay")),
    "BOSTON": ((BOSTON + "/41", "Planned development areas"), (BOSTON + "/35", "Groundwater conservation overlay"),
               (BOSTON + "/38", "Interim planning overlays")),
    "CHELSEA": ((CHELSEA + "/7", "Airport overlay"), (CHELSEA + "/8", "Floodplain overlay"),
                (CHELSEA + "/9", "Gerrish Avenue smart growth overlay"), (CHELSEA + "/13", "Mixed-use overlay")),
    "CHICOPEE": ((CHICOPEE + "/105", "Zoning overlays"),),
    "REVERE": ((REVERE + "/20", "Revere zoning overlays"),),
    **{town: tuple((url, name) for name, url, _ in config["screens"] if
                  url != config.get("split_layer") and (town == "BELMONT" or "local historic" not in name.lower()))
       for town, config in SNAPSHOT_CONNECTORS.items()
       if not config.get("historical_zoning_only") and town != "ARLINGTON"},
}
BELMONT_MOZ = "https://www.belmont-ma.gov/DocumentCenter/View/12801/Section_9--Final-As-Amended-Through--03-03-2025"
BELMONT_BCOD = "https://www.belmont-ma.gov/DocumentCenter/View/11207/Section-10-BCOD-FINAL2"
BELMONT_CGOD = "https://www.belmont-ma.gov/DocumentCenter/View/11204/Section-10A-CGOD-FINAL"
BELMONT_LAYER_RULES = {
    "CENTER GATEWAY": (
        "Section 10A provides a separate commercial and hotel-oriented path. Check its use table and review requirements rather than applying the Belmont Center rules.",
        BELMONT_CGOD),
    "CUSHING SQUARE": (
        "Check Section 8 and the Cushing Square guidelines for project-specific uses and review.", BELMONT_CODE),
    "OAKLEY NEIGHBORHOOD SMART GROWTH": (
        "Check Section 6C for the separate Smart Growth standards and approval process.", BELMONT_CODE),
}
LOWELL_DIMENSIONS = LOWELL_CODE + "#5.1"
LOWELL_BASE_REFERENCES = {
    "UMU": ("The Urban Mixed-Use district has a separate residential row in §5.1: 3,400 sq ft minimum lot, 1,000 sq ft of lot per dwelling, and 55 ft of frontage before footnotes and overlays. Verify the use and project review; this is not a unit count.", LOWELL_DIMENSIONS),
    "DMU": ("The Downtown Mixed-Use row in §5.1 lists a maximum FAR of 4 and 25 ft minimum frontage for permitted uses. Check site-specific overlays, allowed uses, and any available FAR relief rather than estimating units from the base row.", LOWELL_DIMENSIONS),
    "TMU": ("The Traditional Mixed-Use row in §5.1 for other residential dwellings lists a 6,000 sq ft minimum lot, 2,500 sq ft of lot per dwelling, 80 ft minimum frontage before footnotes, and limits of 45 ft and four stories. Verify the use category, overlays, and site fit.", LOWELL_DIMENSIONS),
}
LOWELL_MULTIFAMILY = {
    "MFOH": ("Multifamily Overlay – High-Rise (MFOH)", "9.7", "no minimum lot area per dwelling in the overlay table", "200 ft and 15 stories"),
    "MFOM": ("Multifamily Overlay – Mid-Rise (MFOM)", "9.8", "200 sq ft of lot area per dwelling", "85 ft and seven stories"),
    "MFON": ("Multifamily Overlay – Neighborhood (MFON)", "9.9", "800 sq ft of lot area per dwelling", "35 ft and three stories"),
}
CITY_LAYER_REFERENCES = {
    LOWELL + "/1": ("Lowell Artist Overlay",
        "Artist live/work requires a special permit under §9.2. Qualifying older-building conversions have separate unit-size and parking standards; in DMU, a special permit may allow penthouse FAR relief.",
        LOWELL_CODE + "#9.2"),
    LOWELL + "/2": ("Downtown Lowell Smart Growth district",
        "Section 9.6 provides a separate Chapter 40R plan-approval path. Check the use, affordability and design requirements before relying on it.",
        LOWELL_CODE + "#9.6"),
    LOWELL + "/6": ("Lowell Historic Board district",
        "Check Historic Board review for the proposed exterior work, demolition or new construction. This mapped boundary is not an approval.",
        "https://www.lowellma.gov/559/Historic-Board"),
    BELMONT + "/1": ("Multifamily Housing Overlay",
        "Section 9 uses different standards by subdistrict. An eligible project may elect this path and requires Design and Site Plan Review; a map hit does not set a unit count.",
        BELMONT_MOZ),
    BELMONT + "/5": ("Center and Gateway form-based parcel layer",
        "Check the adopted regulating plans in Sections 10 and 10A. A mapped parcel label may reflect a boundary touch and does not establish the applicable subdistrict or project rights.",
        BELMONT_CODE),
    BELMONT + "/2": ("Local historic districts",
        "Check whether the specific work needs historic district review.", BELMONT_CODE),
    BELMONT + "/13": ("Mapped FEMA A or AE zone",
        "Section 2.4 links these mapped zones to the Town floodplain overlay. Confirm the applicable boundary and elevations.",
        "https://www.belmont-ma.gov/DocumentCenter/View/12786/section_2---Final-As-Amended-Through--03-03-2025"),
    WRENTHAM_WATERSHED: ("Watershed Protection District",
        "Article V limits uses and can change review for qualifying work. Check the proposed use and applicable approval path.",
        "https://ecode360.com/35947697"),
    WRENTHAM_ZONE_II: ("MassDEP-approved Zone II",
        "Article XV covers more than the mapped Zone II layer and adds groundwater rules to the base district. Confirm the local boundary and review impervious area for the specific project.",
        "https://ecode360.com/35948254"),
    WRENTHAM_FLOODPLAIN: ("Town-mapped floodplain",
        "Article XVI adds floodplain rules. Confirm current flood boundaries, the work scope and which review path applies.",
        "https://ecode360.com/35948258"),
    WRENTHAM_SPECIAL_USE: ("Special Use District",
        "Article XX governs designated special uses. This overlay does not create a general housing allowance.",
        "https://ecode360.com/35948672"),
    MEDFIELD + "/59": ("Primary Aquifer Zone",
        "Section 300-16.6 has separate residential paths for single-family lots of at least 40,000 sq ft and for residential uses allowed in the base district and connected to Town sewer. Confirm which path applies.",
        "https://ecode360.com/27374751"),
    MEDFIELD + "/61": ("Secondary Aquifer Zone (Zone 2)",
        "Under §300-16.7, exceeding the greater of 15% or 2,500 sq ft of impervious area requires an approved recharge system. Check the project scope and the other groundwater rules.",
        "https://ecode360.com/27374618"),
    MEDFIELD + "/62": ("Town-mapped Flood Plain",
        "Check Article 10 for the adopted floodplain boundary and any review required for the proposed work.",
        "https://ecode360.com/27374306"),
    MEDFIELD + "/63": ("MBTA multifamily overlay: The PARC",
        "Article 21 allows qualifying multifamily by right with site plan review. The PARC has its own dimensions, parking and affordability rules. This layer does not check Downtown Core or Maple and Pleasant.",
        "https://ecode360.com/46024162"),
    BOSTON + "/35": ("Boston Article 32",
        "Projects that trigger Article 32 must address groundwater recharge and certify no adverse groundwater impact. Check the actual excavation or addition scope.",
        "https://www.bostonplans.org/planning-zoning/zoning-initiatives/adopted/updating-the-groundwater-conservation-overlay-dist"),
    NEWTON + "/23": ("Village Center Overlay District",
        "Newton allows eligible projects to use the overlay or base zoning. Check the mapped tier and project rules before applying overlay allowances.",
        "https://www.newtonma.gov/government/planning/zoning/village-center-overlay-district-vcod"),
}
BROOKLINE_RULES = {
    "COOLIDGE CORNER DESIGN OVERLAY": (
        "Section 5.09 can require design review for qualifying work or substantial demolition. Check the project scope, exceptions and which approval path applies.",
        "https://ecode360.com/36313447"),
    "TRANSIT PARKING OVERLAY DISTRICT (TPOD)": (
        "Section 6.02 has use-specific parking rules. The November 2026 proposal to eliminate residential minimums was not moved; do not assume zero parking is allowed.",
        "https://ecode360.com/41671633"),
    "MBTA-CA MULTIFAMILY OVERLAY DISTRICT": (
        "The overlay provides an as-of-right path for qualifying multifamily housing. Check the subzone, applicable form standards, affordability and site plan review; no unit count is implied.",
        "https://www.brooklinema.gov/1479/Zoning-By-Laws-and-Guidelines"),
}


def city_layer_checks(municipality, constraints):
    """Publish only configured zoning layers, with independent availability."""
    layers = []
    for url, name in CITY_OVERLAY_LAYERS.get(municipality, ()):
        rows = [r for r in constraints if r.get("source_url") == url]
        row = rows[0] if len(rows) == 1 else {}
        status = {"mapped intersection": "mapped_intersections",
                  "no mapped intersection": "none_in_this_layer"}.get(row.get("status"), "unavailable")
        hits = []
        if status == "mapped_intersections":
            labels = list(dict.fromkeys(x.strip() for x in row.get("labels", [])
                         if isinstance(x, str) and 0 < len(x.strip()) <= 120))
            label, effect, rule_url = CITY_LAYER_REFERENCES.get(url, (name, None, None))
            for hit in labels[:12] or [label]:
                context = {"name": hit, "intersection": "possible_boundary"}
                named = BROOKLINE_RULES.get(hit.upper()) if url == BROOKLINE + "/10" else None
                if url == BELMONT + "/1" and re.fullmatch(r"[1-5][AB]?", hit):
                    context["name"] = "Multifamily subdistrict " + hit
                if url == BELMONT + "/6":
                    named = BELMONT_LAYER_RULES.get(hit.upper())
                if url == BELMONT + "/5" and re.fullmatch(r"FB[1-4]: .+", hit):
                    named = ("This is a Belmont Center form-based label from the Town parcel layer; confirm the boundary and building type on the adopted §10 regulating plan before applying standards.",
                             BELMONT_BCOD)
                if url == LOWELL + "/4" and hit.upper() in LOWELL_MULTIFAMILY:
                    context["name"], section, density, height = LOWELL_MULTIFAMILY[hit.upper()]
                    named = (f"Section {section} lists by-right housing uses. For qualifying projects with a majority of gross building area residential, the table lists {density} and a ceiling of {height}. Confirm boundary, yards, parking, other overlays, and review first.",
                             LOWELL_CODE + "#" + section)
                if url == WATERTOWN + "/16" and hit.upper() == "TODO":
                    context["name"] = "Transit Oriented Development Overlay (TODO)"
                    named = ("Section 5.09 provides a by-right path for qualifying multifamily or mixed-use projects, subject to site plan review. Check flood exclusions and required active frontage separately.",
                             "https://ecode360.com/45979793")
                if named:
                    context.update(effect=named[0], rule_url=named[1])
                elif effect:
                    context.update(effect=effect, rule_url=rule_url)
                hits.append(context)
        layers.append({"name": name, "source_url": url, "status": status, "mapped_overlays": hits})
    return layers


def cambridge_mapped_overlay_effect(hit):
    if hit.get("intersection") not in {"part", "most_or_all"}:
        return {}
    article = re.fullmatch(r"(?:section\s+)?(20\.\d+)", str(hit.get("article") or "").strip().lower())
    if not article:
        return {}
    key = (" ".join(str(hit.get("name") or "").lower().split()), article[1])
    detail = CAM_OVERLAY_REFERENCES.get(key)
    return {"effect": detail[0], "rule_url": detail[1]} if detail else {}


def wrentham_3a_check(atlas):
    out = {"name": "Wrentham MBTA multifamily districts · state atlas",
           "source_url": ATLAS_SOURCE, "status": "unavailable", "mapped_overlays": []}
    if not isinstance(atlas, dict) or atlas.get("source_url") != ATLAS_SOURCE:
        return out
    if atlas.get("status") == "No district matched in the published state atlas":
        out["status"] = "none_in_this_layer"
        return out
    if atlas.get("status") != "Mapped Section 3A district intersection":
        return out
    names = {"350MCMFODE": "Elysium Street", "350MCMFODL": "Ledgeview Way"}
    rule = "https://www.wrentham.gov/DocumentCenter/View/5342/25-11-03---TM-Warrant---final?bidId=#page=3"
    rows = atlas.get("districts")
    if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
        return out
    codes = set()
    hits = []
    for row in rows:
        code, share = row.get("code"), row.get("parcel_overlap_pct")
        if code not in names or code in codes or type(share) not in (int, float) or not 0 <= share <= 100:
            return out
        codes.add(code)
        hits.append({"name": names[code] + " multifamily overlay",
                     "intersection": "most_or_all" if share >= 98 else "part",
                     "effect": "Article 22 provides a by-right route with site plan review for qualifying multifamily. "
                               "Confirm the adopted boundary and project fit; a mapped intersection does not set a unit count.",
                     "rule_url": rule})
    out.update(status="mapped_intersections", mapped_overlays=hits)
    return out


LEXINGTON_BYLAW = "https://www.lexingtonma.gov/DocumentCenter/View/17385/2026-Zoning-Booklet-ATM-pdf?bidId=#page=86"
LEXINGTON_PLAN_REVIEW = "https://www.lexingtonma.gov/1867/Village-Multi-Family-Site-Plan-Review"


def state_3a_geography(atlas, municipality=None):
    """Project only the State's geographic evidence, never modeled capacity."""
    if not isinstance(atlas, dict) or atlas.get("source_url") != ATLAS_SOURCE:
        return None
    out = {"name": "State Section 3A multifamily map", "source_url": ATLAS_SOURCE,
           "status": "unavailable", "mapped_overlays": [],
           "scope_note": "Checks districts in the published State compliance map only. No hit does not rule out local multifamily zoning."}
    status = atlas.get("status")
    rows = atlas.get("districts")
    if status == "No district matched in the published state atlas" and rows == []:
        out["status"] = "none_in_this_layer"
        return out
    if status != "Mapped Section 3A district intersection" or not isinstance(rows, list) or not 0 < len(rows) <= 20:
        return out
    seen = set()
    hits = []
    for row in rows:
        if not isinstance(row, dict):
            return out
        code, name, share = row.get("code"), row.get("name"), row.get("parcel_overlap_pct")
        winchester_name = (winchester_zoning.state_name(code, name)
                           if municipality == "WINCHESTER" and isinstance(code, str) else None)
        if (not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9._:/() -]{1,80}", code)
                or code in seen or not isinstance(name, str)
                or (not winchester_name if municipality == "WINCHESTER"
                    else not re.fullmatch(r"[\w .()'’&,:/–-]{1,120}", name))
                or type(share) not in (int, float) or not 0 < share <= 100):
            return out
        seen.add(code)
        label = winchester_name or (("Multifamily subdistrict " + name) if re.fullmatch(r"\d{1,3}[A-Z]?", name) else name)
        intersection = "most_or_all" if share >= 98 else "part"
        effect = ("The State map records a compliant district. Check the local bylaw and map for permitted uses, "
                  "project standards, and review. This does not establish base zoning or a unit count.")
        rule_url = ATLAS_SOURCE
        if municipality == "SAUGUS":
            if not (district_key := saugus_zoning.atlas_subdistrict(code, name)):
                return out
            if share < 2:
                intersection = "boundary_or_sliver"
            effect = "State compliance geography only. Compare the exact Town Article XXIII parcel schedule before applying this subdistrict's rules."
            rule_url = saugus_zoning.CODE + "#page=146"
        elif municipality == "SWAMPSCOTT":
            if not (entry := swampscott_zoning.atlas_key(code,name)):
                return out
            district_key, label = code, entry[1]
            if share < 2:
                intersection = "boundary_or_sliver"
            effect = "State-compliance geography only. Confirm the Town boundary and do not infer a unit count or add rights from another district."
            rule_url = swampscott_zoning.MCMOD
        elif municipality == "IPSWICH":
            if code not in ipswich_zoning.SUBDISTRICTS or ipswich_zoning.SUBDISTRICTS[code][0] != name:
                return out
            district_key = code
            if share < 2:
                intersection = "boundary_or_sliver"
            effect = "Compare this State geography to the adopted exact lot schedule and separate flood rules. No site eligibility or unit count is established."
            rule_url = ipswich_zoning.VOTE + "#page=18"
        elif municipality == "NAHANT":
            if (code, name) != nahant_zoning.ATLAS_DISTRICT:
                return out
            district_key = code
            if share < 2:
                intersection = "boundary_or_sliver"
            effect = "State compliance geography includes abutting rights-of-way. Check the adopted Town map; no parcel eligibility or unit count is established."
            rule_url = nahant_zoning.CODE + "#page=109"
        elif municipality == "MARBLEHEAD":
            if (entry := marblehead_zoning.DISTRICTS.get(code)) is None or entry[0] != name:
                return out
            district_key = code
            if share < 2:
                intersection = "boundary_or_sliver"
            effect = "State compliance geography only. Check the adopted Town map for the local boundary; this does not establish parcel eligibility or a unit count."
            rule_url = marblehead_zoning.MAP
        elif municipality == "PEABODY":
            if not (district_key := peabody_zoning.atlas_key(code, name)):
                return out
            if share < 2:
                intersection = "boundary_or_sliver"
            effect = "State compliance geography only. The parcel must separately match the exact adopted City schedule; no eligibility from this layer alone."
            rule_url = peabody_zoning.SCHEDULE
        elif municipality == "LYNNFIELD":
            if not (district_key := lynnfield_zoning.atlas_key(code, name)):
                return out
            if share < 2:
                intersection = "boundary_or_sliver"
            effect = "Separate State compliance geography only. Check the October 2024 adopted Town map and do not apply this alone across the parcel."
            rule_url = lynnfield_zoning.MFOD
        elif municipality == "LYNN":
            if lynn_zoning.ATLAS.get(code) != name:
                return out
            label = name
            if share < 2:
                intersection = "boundary_or_sliver"
            effect = "Earlier State compliance geography, not an additional City overlay. Apply the City map and text, not this label."
            rule_url = lynn_zoning.STATE
        elif municipality == "LEXINGTON":
            effect = ("Current §7.5 requires the entire lot to be inside the Town overlay, an election to use it, and Planning Board site plan review. "
                      + ("This partial State map overlap does not establish that the entire lot qualifies."
                         if intersection == "part" else "The State map does not establish the local boundary or subdistrict class."))
            rule_url = LEXINGTON_BYLAW
        elif municipality == "STONEHAM":
            path = stoneham_zoning.PATHS.get(code)
            if not path or path[0] != name:
                return out
            label, rule_url, rule = path
            if share < 2:
                intersection = "boundary_or_sliver"
            effect = ("State Section 3A geography only. " + rule +
                      " This does not establish local boundary, frontage, eligibility or unit count.")
            if intersection != "most_or_all":
                effect += " Do not extend the mapped intersection or standards to the whole parcel."
        elif municipality == "MELROSE":
            path = melrose_zoning.atlas_path(code, name)
            if not path:
                return out
            label, rule = path
            if share < 2:
                intersection = "boundary_or_sliver"
            effect = "State Section 3A geography only. " + rule + " An overlap does not establish project eligibility or a unit count."
            rule_url = melrose_zoning.STATE
        elif municipality == "WAKEFIELD":
            if not (label:=wakefield_zoning.atlas_name(code,name)):
                return out
            if share < 2:
                intersection = "boundary_or_sliver"
            effect = ("State §3A geography only. Check the separate Town MOD map and §9.9 standards. This does not establish development rights or a unit count.")
            rule_url = wakefield_zoning.STATE
        elif municipality == "BURLINGTON":
            if code not in {"48A","48B"} or name != ("Subdistrict " + code[-1]):
                return out
            if share < 2:
                intersection = "boundary_or_sliver"
            effect = ("State §3A map geography only. Verify local §8.6 boundaries, frontage, access and current project standards. "
                      "A mapped overlap does not establish unit rights or capacity.")
            rule_url = burlington_zoning.LETTER
        elif municipality == "WINCHESTER":
            if share < 2:
                intersection = "boundary_or_sliver"
            effect = ("State §3A geography only. "
                      + ("The overlap covers only part of the parcel. " if intersection != "most_or_all"
                         else "The State map substantially covers the parcel. ")
                      + "Check the written Town §8.11 boundary and standards; this does not establish local eligibility or a unit count.")
            rule_url = winchester_zoning.MOD
        elif municipality == "WALTHAM" and share < 2:
            intersection = "boundary_or_sliver"
            effect = ("Small State map overlap. Waltham §8.811 gives the written City boundary priority; do not apply the overlay across the site.")
            rule_url = waltham_zoning.CODE
        elif municipality == "MALDEN" and share < 2:
            intersection = "boundary_or_sliver"
            effect = ("A small State map overlap does not establish the governing local district or site eligibility. "
                      "Check the signed City parcel schedule and any later map amendments.")
        elif municipality == "PLYMOUTH" and {"239Plaza": "Subdistrict 3: Pinehills", "239PH": "Subdistrict 4: Plaza Way"}.get(code, "").casefold() == name.casefold():
            town_name = "Subdistrict 3: Plaza Way" if code == "239Plaza" else "Subdistrict 4: Pinehills"
            effect = (f"State atlas label: {name}. Town amendment maps identify this geography as {town_name}. "
                      "Do not apply parcel-wide dimensions or unit counts from the State label.")
            rule_url = plymouth_zoning.MOD
        elif municipality == "PLYMOUTH":
            effect = ("Section 206-6 is an elective Town route with development plan approval. Water and wastewater service, "
                      "flood review and other project-specific rules require separate verification. No unit count is established.")
            rule_url = plymouth_zoning.MOD
        elif municipality == "SOMERVILLE" and code == "274NR":
            effect = ("The State atlas shows the Neighborhood Residence district used for Section 3A compliance. "
                      "It is not the separate Affordable Housing Overlay or a parcel-wide dwelling limit.")
        hits.append({"name": label, "intersection": intersection, "effect": effect, "rule_url": rule_url})
        if municipality in {"SAUGUS", "LYNNFIELD", "PEABODY", "SWAMPSCOTT", "MARBLEHEAD", "NAHANT", "IPSWICH"}:
            hits[-1]["district_key"] = district_key
        if municipality == "IPSWICH":
            hits[-1]["parcel_overlap_pct"] = share
    out.update(status="mapped_intersections", mapped_overlays=hits)
    return out


def first_pass(municipality, public, raw_constraints, atlas=None, *, local_amendment=None,
               malden_overlay=None, framingham_amendment=None, marlborough_map=None,
               premise=None, hingham_exact=False, wellesley_map=None, medford_exact=False,
               weston_exact=False, medway_exact=False, natick_amendment=None, concord_exact=False, beverly_map=None, needham_exact=False,
               dartmouth_exact=False, dartmouth_layers=None, fall_river_map=None, dedham_exact=False, woburn_map=None, braintree_map=None,
               weymouth_exact=False, weymouth_layers=None, canton_map=None, norwood_map=None, grafton_exact=False, barnstable_map=None, plymouth_map=None, quincy_exact=False, mvpc_layer=None, salem_map=None, danvers_map=None, waltham_map=None, burlington_map=None, wakefield_map=None, melrose_map=None, saugus_map=None, lynn_map=None, lynnfield_map=None, swampscott_map=None, middleton_map=None, nahant_coastal=None, ipswich_coastal=None):
    record = public.get("parcel_record") or {}
    zone = public.get("mapped_zoning") or {}
    if record.get("match") != "verified_address":
        return None
    state_layer = state_3a_geography(atlas, municipality)
    if municipality == "BURLINGTON":
        if not isinstance(burlington_map, dict) or burlington_map.get("source_url") != burlington_zoning.SOURCE:
            return None
        return burlington_zoning.first_pass(zone,burlington_map,state_layer,premise or {})
    if municipality == "MELROSE":
        if not melrose_zoning.exact_fee(premise or {}):
            return None
        mapped = (melrose_map if isinstance(melrose_map, dict)
                  and melrose_map.get("source_url") == melrose_zoning.MAP else None)
        return melrose_zoning.first_pass(mapped, state_layer, premise)
    if municipality == "WAKEFIELD":
        if not wakefield_zoning.exact_fee(premise or {}):
            return None
        mapped=(wakefield_map if isinstance(wakefield_map,dict) and
                wakefield_map.get("source_url")==wakefield_zoning.MAP else None)
        return wakefield_zoning.first_pass(mapped,state_layer)
    if municipality == "SWAMPSCOTT":
        if not swampscott_zoning.exact_fee(premise or {}):
            return None
        local=(swampscott_map if isinstance(swampscott_map,dict)
               and swampscott_map.get("source_url")==swampscott_zoning.SOURCE else None)
        return swampscott_zoning.first_pass(zone,local,state_layer,premise)
    if municipality == "IPSWICH":
        return ipswich_zoning.first_pass(premise or {}, state_layer, ipswich_coastal)
    if municipality == "NAHANT":
        return nahant_zoning.first_pass(premise or {}, state_layer, nahant_coastal)
    if municipality == "MIDDLETON":
        return middleton_zoning.first_pass(premise or {},middleton_map,state_layer)
    if municipality == "MARBLEHEAD":
        return marblehead_zoning.first_pass(premise or {}, state_layer)
    if municipality == "PEABODY":
        return peabody_zoning.first_pass(premise or {}, state_layer)
    if municipality == "LYNNFIELD":
        if not lynnfield_zoning.exact_fee(premise or {}):
            return None
        local = (lynnfield_map if isinstance(lynnfield_map, dict)
                 and lynnfield_map.get("source_url") == lynnfield_zoning.WEBMAP else None)
        return lynnfield_zoning.first_pass(local, state_layer, premise)
    if municipality == "LYNN":
        if not lynn_zoning.exact_fee(premise or {}):
            return None
        local = (lynn_map if isinstance(lynn_map, dict) and lynn_map.get("source_url") == lynn_zoning.SOURCE else None)
        return lynn_zoning.first_pass(zone, local, state_layer)
    if municipality == "SAUGUS":
        p = premise or {}
        if not saugus_zoning.exact_fee(p):
            return None
        local = (saugus_map if isinstance(saugus_map, dict)
                 and saugus_map.get("source_url") == saugus_zoning.SOURCE else None)
        return saugus_zoning.first_pass(zone, local, state_layer, p)
    if municipality == "STONEHAM":
        p = premise or {}
        if not stoneham_zoning.exact_fee(p):
            return None
        return stoneham_zoning.first_pass(p, state_layer)
    if municipality == "WINCHESTER":
        if not winchester_zoning.exact_fee(premise or {}):
            return None
        return winchester_zoning.first_pass(premise, state_layer)
    if municipality == "WALTHAM" and waltham_zoning.exact_fee(premise or {}):
        mapped = (waltham_map if isinstance(waltham_map, dict)
                  and waltham_map.get("source_url") == waltham_zoning.MAP else None)
        return waltham_zoning.first_pass(state_layer, atlas, mapped)
    if municipality == "DANVERS" and isinstance(danvers_map, dict) and danvers_map.get("source_url") == danvers_zoning.BASE:
        return danvers_zoning.first_pass(danvers_map, state_layer, atlas, premise or {})
    if municipality == "SALEM" and isinstance(salem_map, dict) and salem_map.get("source_url") == salem_zoning.SOURCE:
        return salem_zoning.first_pass(zone, salem_map, state_layer, premise or {})
    if municipality in mvpc_zoning.TOWNS and isinstance(mvpc_layer, dict) and mvpc_layer.get("source_url") == mvpc_zoning.OVERLAYS:
        return mvpc_zoning.first_pass(municipality, mvpc_layer, state_layer, atlas)
    if municipality == "QUINCY" and quincy_exact:
        return quincy_zoning.first_pass(premise or {}, state_layer, atlas, record.get("approximate_lot_sqft"))
    if municipality == "PLYMOUTH":
        return plymouth_zoning.first_pass(plymouth_map or {}, state_layer)
    if municipality == "BARNSTABLE" and isinstance(barnstable_map, dict):
        return barnstable_zoning.first_pass(zone, barnstable_map, state_layer)
    if municipality == "NORWOOD" and isinstance(norwood_map, dict):
        return norwood_zoning.first_pass(zone, norwood_map, state_layer, atlas)
    if municipality == "CANTON" and isinstance(canton_map, dict):
        return canton_zoning.first_pass(zone, canton_map, state_layer, atlas, record.get("approximate_lot_sqft"))
    if municipality == "BRAINTREE" and isinstance(braintree_map, dict):
        return braintree_zoning.first_pass(zone, braintree_map, state_layer, premise or {})
    if municipality == "WOBURN" and isinstance(woburn_map, dict):
        return woburn_zoning.first_pass(zone, woburn_map, state_layer, premise or {})
    if municipality == "FALL RIVER" and isinstance(fall_river_map, dict):
        return fall_river_zoning.first_pass(zone, fall_river_map, state_layer)
    if municipality == "BEVERLY" and isinstance(beverly_map, dict):
        return beverly_zoning.first_pass(zone, beverly_map, state_layer)
    if municipality == "CONCORD" and concord_exact:
        local = {"name": "Concord local zoning overlays", "status": "unavailable",
                 "mapped_overlays": [], "source_url": concord_zoning.MAP_URL,
                 "scope_note": "Other local overlays and parcel floodplain applicability are not verified."}
        screen = {"status": "local_zoning_unverified", "base_district": None, "map_url": None,
                  "base_concept": None, "conditional_paths": [], "geographic_overlay_check": local,
                  "geographic_layer_checks": [local] + ([state_layer] if state_layer else [])}
        if approved := concord_zoning.overlay_evidence(atlas, state_layer, premise or {}):
            screen["concord_overlay_approval"] = approved
        return screen
    if municipality == "GRAFTON" and grafton_exact:
        return grafton_zoning.first_pass(premise or {}, state_layer, atlas)
    if municipality == "DEDHAM" and dedham_exact:
        return dedham_zoning.first_pass(premise or {}, state_layer, atlas)
    if municipality == "NEEDHAM" and needham_exact:
        return needham_zoning.first_pass(premise or {}, state_layer)
    if municipality == "NATICK" and natick_amendment:
        local = {"name": "Natick local zoning overlays", "status": "unavailable",
                 "mapped_overlays": [], "source_url": natick_amendment["notice_url"],
                 "note": "The approved partial map amendment does not establish local overlay applicability."}
        return {"status": "adopted_parcel_map_reference", "base_district": None, "map_url": None,
                "base_concept": None, "conditional_paths": [], "geographic_overlay_check": local,
                "geographic_layer_checks": [local] + ([state_layer] if state_layer else []),
                "natick_amendment": natick_amendment}
    if municipality == "WESTON" and weston_exact:
        local = {"name": "Weston local zoning overlays", "status": "unavailable",
                 "mapped_overlays": [], "source_url": weston_zoning.CODE_URL,
                 "note": "Dated Town base-map shading does not establish active overlay applicability."}
        screen = {"status": "local_zoning_unverified", "base_district": None, "map_url": None,
                  "base_concept": None, "conditional_paths": [], "geographic_overlay_check": local,
                  "geographic_layer_checks": [local] + ([state_layer] if state_layer else [])}
        if approved := weston_zoning.overlay_evidence(atlas, state_layer, premise or {}):
            screen["weston_overlay_approval"] = approved
        return screen
    if municipality == "WEYMOUTH" and weymouth_exact:
        return weymouth_zoning.first_pass(state_layer, atlas, weymouth_layers, premise or {})
    if municipality == "DARTMOUTH" and dartmouth_exact:
        return dartmouth_zoning.first_pass(state_layer, dartmouth_layers, premise or {})
    if municipality == "MEDWAY" and medway_exact:
        return medway_zoning.first_pass(state_layer)
    if municipality == "MEDFORD" and medford_exact:
        return medford_zoning.first_pass(public.get("historical_zoning_reference"), state_layer)
    if municipality == "WELLESLEY" and isinstance(wellesley_map, dict):
        return wellesley_zoning.first_pass(zone, wellesley_map, premise=premise or {}, state_layer=state_layer)
    if municipality == "MARLBOROUGH" and marlborough_map:
        return marlborough_zoning.first_pass(zone, marlborough_map, premise=premise or {}, state_layer=state_layer)
    if municipality != "FRAMINGHAM":
        framingham_amendment = None
    if municipality != "MALDEN":
        malden_overlay = None
    if municipality == "HINGHAM" and hingham_exact:
        # This connector has not audited the operative local overlay maps.
        # Do not accept intersections or clearances from the historical base PDF.
        checks = city_layer_checks(municipality, ())
        if state_layer:
            checks.append(state_layer)
        screen = {"status": "local_zoning_unverified", "base_district": None, "map_url": None,
                  "base_concept": None, "conditional_paths": [],
                  "geographic_overlay_check": checks[0], "geographic_layer_checks": checks}
        if vote := hingham_zoning.town_vote(premise or {}):
            screen["hingham_town_vote"] = vote
        return screen
    if municipality == "WRENTHAM" and state_layer:
        state_layer = wrentham_3a_check(atlas)
    state_paths = []
    if municipality == "LEXINGTON" and state_layer and state_layer["mapped_overlays"]:
        state_paths.append({"name": "Lexington Town overlay review",
            "summary": "Confirm the current local overlay class and lot boundary, then check site plan review, applicable dimensions, parking, and affordability. An older project approval or zoning freeze does not establish rights for a new project.",
            "source_url": LEXINGTON_PLAN_REVIEW})
    if not zone.get("district"):
        # Keep local checks visible on exact Lowell parcels even after a failed base query.
        # Other towns retain the State-only flow until their local source paths are audited.
        checks = city_layer_checks(municipality, raw_constraints) if municipality == "LOWELL" else []
        local_sources = {c["source_url"] for c in checks if c["status"] != "unavailable"}
        if not local_sources and not local_amendment:
            checks = []
        if state_layer:
            checks.append(state_layer)
        if not checks and (malden_overlay or framingham_amendment):
            checks.append({"status": "not_checked", "mapped_overlays": []})
        if not checks:
            return None
        screen = {"status": "overlay_geography_only", "base_district": None,
                  "map_url": None, "base_concept": None, "conditional_paths": state_paths,
                  "geographic_overlay_check": checks[0], "geographic_layer_checks": checks}
        if framingham_amendment:
            screen.update(status="adopted_parcel_map_reference", framingham_amendment=framingham_amendment)
        if malden_overlay:
            screen.update(status="adopted_local_overlay_reference", malden_overlay_evidence=malden_overlay)
        if municipality == "LOWELL" and local_amendment:
            mapped = local_amendment["mapped_district"]
            # A concordant code without a verified polygon is not a map conflict.
            mapped = (mapped if isinstance(mapped, str) and re.fullmatch(r"[A-Z0-9-]{1,16}", mapped)
                      and mapped != local_amendment["adopted_district"] else None)
            screen.update(status="base_map_conflict" if mapped else "map_amendment_unconfirmed",
                          base_map_amendment={**local_amendment, "mapped_district": mapped})
        return screen
    rule = public.get("base_zoning_unit_rule") or {}
    basis = rule.get("basis")
    district = zone["district"].strip().upper()
    concept = None
    paths = state_paths
    layer = {"status": "not_checked", "mapped_overlays": []}
    if municipality == "CAMBRIDGE":
        mapped = public.get("cambridge_overlay_map") or {}
        state = mapped.get("status")
        layer.update(name="Cambridge zoning overlay layer", source_url=CAMBRIDGE_OVERLAY_SOURCE,
                     status=state if state in {"mapped_intersections", "none_in_this_layer", "unavailable"} else "not_checked")
        for hit in mapped.get("intersections", []) if state == "mapped_intersections" else []:
            item = {k: hit[k] for k in ("name", "article", "intersection") if k in hit}
            item.update(cambridge_mapped_overlay_effect(hit))
            layer["mapped_overlays"].append(item)
        paths.append({"name": "100% Affordable Housing Overlay · §11.207",
                      "summary": "Separate citywide rules for permanently affordable projects. It can change dimensional and review standards; do not apply its allowances to a market-rate concept.",
                      "source_url": CAM_AHO})
        if district in {"C-1", "RESIDENCE C-1"} and basis == "no_base_residential_lot_area_per_unit":
            concept = {"summary": "Multifamily housing is allowed by the base district, generally up to four stories and 45 ft. No residential lot-area-per-unit cap. Setbacks, open space, design and the inclusionary threshold still matter.",
                       "source_url": CAM_MULTI}
            paths.append({"name": "Six-story inclusionary path",
                          "summary": "Separate base-code path requires a lot of at least 5,000 sq ft and inclusionary compliance." +
                                     (" Both available lot-area estimates are below 5,000 sq ft." if
                                      rule.get("approximate_lot_area_screen") == "below_threshold" else ""),
                          "source_url": CAM_MULTI})
    elif municipality == "SOMERVILLE":
        rows = [r for r in raw_constraints if r.get("source_url") == SOM_OVERLAY]
        state = rows[0].get("status") if len(rows) == 1 else None
        layer.update(name="Somerville zoning overlay polygon layer", source_url=SOM_OVERLAY,
                     status={"mapped intersection": "mapped_intersections",
                             "no mapped intersection": "none_in_this_layer"}.get(state, "unavailable"))
        if state == "mapped intersection":
            labels = [x[:120] for x in rows[0].get("labels", []) if isinstance(x, str) and x.strip()]
            layer["mapped_overlays"] = [{"name": x, "intersection": "possible_boundary"} for x in labels[:20]]
        if district in {"NR", "NEIGHBORHOOD RESIDENCE"} and basis == "principal_building_type":
            concept = {"summary": "A detached triple-decker is a base building type, up to three stories and three units in that building type. That is neither a parcel-wide cap nor proof of existing units or room for redevelopment.",
                       "source_url": rule["source_url"]}
            paths.append({"name": "Affordable Housing overlay · §8.1",
                          "summary": "A separate path in Neighborhood Residence for projects where all dwellings qualify as affordable. It can change building types, unit limits and dimensions; it does not increase market-rate capacity." +
                                     (" The City parcel layer also flags it separately from the polygon check." if
                                      (public.get("affordable_overlay_screen") or {}).get("status") == "parcel_layer_flag" else ""),
                          "source_url": SOM_AH})
    elif municipality == "ARLINGTON" and basis == "arlington_b5_base_lot_area_per_unit":
        concept = {"summary": "The base townhouse or apartment rule uses 550 sq ft of land per dwelling, with separate lot and frontage minimums. The multifamily overlay can change that calculation.",
                   "source_url": rule["source_url"]}
        s = rule.get("screen")
        layer.update(name="Arlington multifamily overlay check", source_url=rule["overlay_rules_url"],
                     status="unavailable" if s == "overlay_unresolved" else
                     "mapped_intersections" if s in {"mapped_multifamily_overlay", "other_mapped_overlay"} else "none_in_this_layer")
        if s == "mapped_multifamily_overlay":
            layer["mapped_overlays"] = [{"name": "Multifamily overlay",
                                          "effect": "If the project qualifies and elects this path, the B5 lot-area divisor does not apply.",
                                          "rule_url": rule["overlay_rules_url"]}]
    elif municipality == "WATERTOWN" and district in {"WSQ1", "WSQ2", "WSQ3", "NMU"}:
        concept = {"summary": "Section 5.08 sets district-specific uses, height and site standards for Watertown Square and Neighborhood Mixed Use. Check the transit overlay separately; the base district alone does not establish a by-right path.",
                   "source_url": "https://ecode360.com/37102801"}
    if municipality == "LOWELL" and district in LOWELL_BASE_REFERENCES:
        summary, source_url = LOWELL_BASE_REFERENCES[district]
        concept = {"summary": summary, "source_url": source_url}
    if municipality == "BELMONT":
        concept = {"summary": "The Town flags this exact tax parcel with a district. This is not a survey or a split-zoning check. Start with the Town's use and dimensional tables; check the separate adopted overlays before assuming what can be built.",
                   "source_url": BELMONT_CODE}
    if municipality == "MEDFIELD":
        if zone["district"] == "MSH":
            concept = {"summary": "The State Hospital District has separate permitted uses, subzones, affordability and plan approval under Article 20. The base district does not establish a project capacity.",
                       "source_url": "https://ecode360.com/36301159"}
        else:
            concept = {"summary": "Use the base district with the Town use and dimensional tables. Check separately for overlays not in this map, including the two other Article 21 subdistricts.",
                       "source_url": "https://ecode360.com/27374011"}
    checks = city_layer_checks(municipality, raw_constraints)
    if municipality == "WRENTHAM":
        concept = {"summary": "Use the Town's base district standards and check the separate overlays. "
                              "The MBTA map describes a different review path, not an increase in base zoning.",
                   "source_url": "https://ecode360.com/35947433"}
    if state_layer:
        # Keep city checks first; a State layer does not replace local overlays.
        if not checks and layer["status"] != "not_checked":
            checks.append(layer)
        checks.append(state_layer)
    return {"status": "zoning_concept_only", "base_district": zone["district"],
            "map_url": zone["source_url"], "base_concept": concept,
            "geographic_overlay_check": checks[0] if checks else layer, "conditional_paths": paths,
            "geographic_layer_checks": checks}
