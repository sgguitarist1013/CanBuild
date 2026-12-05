"""Municipal zoning snapshots matched against the selected parcel, never a road point."""
import asyncio
import json
import math
import re
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlencode, urlparse

from parcel_engine import SERVICE, STREET_TYPES, clean, exact_address_match, requested_house_number, same_street, street_tokens

import httpx
import beverly_zoning
import hingham_zoning
import natick_zoning
import needham_zoning
import concord_zoning
import malden_zoning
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
from shapely import make_valid
from shapely.errors import GEOSException
from shapely.geometry import Polygon, shape
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree

CAMBRIDGE_ZONING_ARCGIS = "https://services1.arcgis.com/WnzC35krSYGuYov4/arcgis/rest/services/Zoning_Districts/FeatureServer/0/query"
CAMBRIDGE_ZONING_SOCRATA = "https://data.cambridgema.gov/resource/yc3q-q3hf.json"
CAMBRIDGE_OVERLAY_ARCGIS = "https://services1.arcgis.com/WnzC35krSYGuYov4/arcgis/rest/services/Zoning_Overlay_Districts/FeatureServer/0/query"
CAMBRIDGE_OVERLAY_SOURCE = "https://www.cambridgema.gov/gis/gisdatadictionary/cdd/cdd_zoningoverlaydistricts"

CHICOPEE = "https://hostingdata3.tighebond.com/arcgis/rest/services/ChicopeeMA/ChicopeeDynamic/MapServer"
BOSTON = "https://gis.boston.gov/arcgis/rest/services/Basemaps/basemap_IPS/MapServer"
SOMERVILLE = "https://cos-geoportal.somervillema.gov/server/rest/services/enCodePlus"
SOMERVILLE_BUILDINGS = SOMERVILLE + "/Buildings/MapServer/0"
SOMERVILLE_PARCEL_ZONING = SOMERVILLE + "/ZoningByParcel/MapServer/0"
_SOMERVILLE_MAP_LOT = re.compile(r"[0-9]{1,3}-[A-Z]-[0-9]{1,5}[A-Z]?")
_SOMERVILLE_ZONING_FIELDS = "MBL,PolyType,ZONECODE,ZONEDESC,Permitted_Building_Types,Use_Provisions,Development_Standards,Standards_and_Measurements,Parking_and_Mobility"
SOMERVILLE_PARCEL_SCREENS = (
    ("Zoning overlay polygon layer", SOMERVILLE + "/OverlayDistricts/MapServer/0", "District"),
    ("Local historic districts", SOMERVILLE + "/LocalHistoricDistricts/MapServer/0", "LHD"),
    ("National Register properties", SOMERVILLE + "/NationalRegisterProperties/MapServer/0", None),
    ("Mapped wetlands", SOMERVILLE + "/DEPWetlands/MapServer/0", None),
    ("Mapped FEMA flood zones", SOMERVILLE + "/FEMAFloodZones/MapServer/0", "FLD_ZONE"),
    ("Transit area context", SOMERVILLE + "/TransitAreas/MapServer/0", "WALKSHED"),
)
CHELSEA = "https://services9.arcgis.com/diuwWhOq89A0FdTw/arcgis/rest/services/City_of_Chelsea_Map_Layers/FeatureServer"
EVERETT = "https://services2.arcgis.com/xJ0MjVdyImL1ajyn/arcgis/rest/services/Zoning_2019/FeatureServer/0"
EVERETT_TRIANGLE_CODE = "https://www.arcgis.com/sharing/rest/content/items/40748ac8f93344daa21a0a3023dd42f3/data"
REVERE = "https://gis.revere.org/arcgis/rest/services/RevereMA/MapServer"
REVERE_OVERLAY_REFERENCES = {
    "WTODOD": {
        "name": "Wonderland transit overlay",
        "summary": "Published overlay reference: 25,000 sq ft minimum lot, 100 ft minimum frontage, FAR up to 3.6 and up to 16 stories. The 160 ft ceiling has additional floor-area and spacing limits. Confirm design review and site plan approval before applying these limits.",
        "sources": [
            {"name": "Wonderland applicability and review", "url": "https://ecode360.com/45391745"},
            {"name": "Wonderland dimensional standards", "url": "https://ecode360.com/45391757"},
        ],
    },
    "GSSGOD": {
        "name": "Green Street smart growth overlay",
        "summary": "Published overlay reference: 10,000 sq ft minimum lot, FAR up to 1.5, and limits of 60 ft and six stories. Confirm plan approval, parking, affordability and any dimensional waivers.",
    },
    "SASGOD A": {
        "name": "Shirley Avenue smart growth overlay A",
        "summary": "Published overlay reference: 5,000 sq ft minimum lot, FAR up to 2, and limits of 60 ft and six stories. Confirm plan approval, parking, affordability and any dimensional waivers.",
    },
    "SASGOD B": {
        "name": "Shirley Avenue smart growth overlay B",
        "summary": "Published overlay reference: 5,000 sq ft minimum lot, FAR up to 2, and limits of 50 ft and five stories. Confirm plan approval, parking, affordability and any dimensional waivers.",
    },
}
REVERE_SMART_GROWTH_SOURCES = [
    {"name": "Green Street and Shirley Avenue district standards", "url": "https://ecode360.com/45392482"},
    {"name": "Smart growth housing and affordability", "url": "https://ecode360.com/45392388"},
    {"name": "Smart growth plan approval", "url": "https://ecode360.com/45392437"},
]
ATLAS = "https://services1.arcgis.com/hGdibHYSPO59RG1h/arcgis/rest/services/MBTA_Communities_3A_District_Atlas/FeatureServer"
ATLAS_SOURCE = "https://www.mass.gov/info-details/massgis-data-mbta-communities-3a-district-atlas"
MUNICIPALITIES = json.loads((Path(__file__).parent / "docs/massachusetts_municipalities.json").read_text())
SMART_GROWTH_SOURCE = "https://www.mass.gov/info-details/chapter-40r-smart-growth-zoning"
SMART_GROWTH_DISTRICTS = json.loads((Path(__file__).parent / "docs/massachusetts_40r_districts.json").read_text())

ARLINGTON = "https://services2.arcgis.com/s1Sh73K7qtP9JdrG/arcgis/rest/services/Zoning_and_Overlay_Districts/FeatureServer"
BELMONT = "https://services5.arcgis.com/HyKtfpTKzT5f04qT/arcgis/rest/services/OpenGov_Flags/FeatureServer"
BELMONT_CODE = "https://www.belmont-ma.gov/359/Zoning-By-Laws-Map"
BELMONT_MATCH = "Exact Belmont parcel zoning flag; not a district boundary"
BELMONT_BASE_CODES = ("SR A", "SR B", "SR C", "SR D", "GR", "AH", "LB I", "LB II", "LB III", "GB", "PL", "BUD")
BROOKLINE = "https://gis.brooklinema.gov/server/rest/services/Planning/FeatureServer"
LOWELL = "https://services1.arcgis.com/ee8aYF9sH8nrhkjZ/arcgis/rest/services/ZoningAxis/FeatureServer"
LOWELL_CODE = "https://code-next.communityscale.io/lowell-ma/290/adopted/"
LOWELL_BRANCH_ACT = "https://www.lowellma.gov/AgendaCenter/ViewFile/Item/31749?fileID=73166#page=1"
LOWELL_BRANCH_VOTE = "https://www.lowellma.gov/AgendaCenter/ViewFile/Minutes/_08122025-3572#page=3"
_LOWELL_BRANCH_PARCELS = {
    "F_703165_3057389": "121", "F_703123_3057394": "125",
    "F_703055_3057414": "129", "F_703009_3057406": "135",
}
LOWELL_PAWTUCKET_ACT = "https://www.lowellma.gov/AgendaCenter/ViewFile/Item/31748?fileID=73165#page=1"
LOWELL_PAWTUCKET_VOTE = "https://www.lowellma.gov/AgendaCenter/ViewFile/Minutes/_08122025-3572#page=2"
_LOWELL_AMENDMENTS = {
    **{loc: (f"{number} BRANCH STREET", "TMU", "4.2", LOWELL_BRANCH_ACT, LOWELL_BRANCH_VOTE)
       for loc, number in _LOWELL_BRANCH_PARCELS.items()},
    "F_691824_3058089": ("1190 PAWTUCKET BOULEVARD", "SMU", "4.1", LOWELL_PAWTUCKET_ACT, LOWELL_PAWTUCKET_VOTE),
}
MEDFIELD = "https://services3.arcgis.com/kW0zQLlh4tHvENK7/ArcGIS/rest/services/AxisGISDataSync/FeatureServer"
WATERTOWN = "https://services1.arcgis.com/ntZssxmSoeEqeYQc/arcgis/rest/services/OpenGov/FeatureServer"
WATERTOWN_PARCELS = WATERTOWN + "/18"
WATERTOWN_PARCEL_VERIFICATION = "Watertown municipal parcel GIS; not a legal survey"
WRENTHAM = "https://services8.arcgis.com/MkUfAWaYm2SQf4Qa/ArcGIS/rest/services"
WRENTHAM_PARCELS = WRENTHAM + "/WR4159_Parcels_04012026_M350TaxPar_Assess/FeatureServer/0"
WRENTHAM_PARCEL_VERIFICATION = "Wrentham municipal parcel GIS; not a legal survey"
WRENTHAM_WATERSHED = WRENTHAM + "/WR4159_WatershedProtectionDistrict/FeatureServer/0"
WRENTHAM_ZONE_II = WRENTHAM + "/WR4159_DEPApprovedZoneII/FeatureServer/0"
WRENTHAM_FLOODPLAIN = WRENTHAM + "/WR4159_Floodplains/FeatureServer/0"
WRENTHAM_SPECIAL_USE = WRENTHAM + "/WR4159_MMAESUDistrict/FeatureServer/0"
WRENTHAM_BASE_CODES = ("B-1", "B-2", "C-1", "C-1N", "C-1S", "C-2", "C-3", "CRSP", "CRSP-1",
                      "R-30", "R-43", "R-87", "VZ-A", "VZ-B")
NORTHAMPTON = "https://services3.arcgis.com/rXBMAZhnkewHZIaE/arcgis/rest/services/Northampton_Zoning_and_Overlays_WFL2/FeatureServer"
NEWTON = "https://gisweb.newtonma.gov/server/rest/services/Data/MapServer"
WORCESTER = "https://services1.arcgis.com/j8dqo2DJE7mVUBU1/arcgis/rest/services"
SPRINGFIELD = "https://maps.springfield-ma.gov/arcgis/rest/services/WebGIS/WebGISDynamicMap/MapServer"
WELLESLEY = "https://services6.arcgis.com/f6G5SbcwuEVmR1CW/arcgis/rest/services/Open_Data_Layers/FeatureServer"
SALEM = "https://services9.arcgis.com/nPsFhwkdebYjxn1R/arcgis/rest/services"
STOW = "https://services6.arcgis.com/bYxJFmZwD1DSkFy9/arcgis/rest/services"
NMCOG = "https://services2.arcgis.com/8sfNXBvIUURUO8wz/arcgis/rest/services/NMCOG_Zoning_Districts_v20230106/FeatureServer/131"
NMCOG_TOWNS = ("BILLERICA", "CHELMSFORD", "DRACUT", "DUNSTABLE", "LOWELL", "PEPPERELL", "TEWKSBURY", "TYNGSBOROUGH", "WESTFORD")

# New snapshot connectors can be added with verified layer IDs and fields.
SNAPSHOT_CONNECTORS = {
    "LOWELL": {
        "base": LOWELL + "/7", "field": "ZONE", "description_field": "DESC_", "updated": "2026-01-29",
        "base_fields": "ZONE,DESC_",
        "screens": [("Lowell Artist Overlay", LOWELL + "/1", "ID"),
                    ("Lowell Smart Growth Overlay", LOWELL + "/2", "Id"),
                    ("Lowell multifamily overlay", LOWELL + "/4", "Overlay"),
                    ("Lowell Historic Board districts", LOWELL + "/6", "HISTNAME")],
        "screen_label_only": True,
        "map_url": "https://gis.lowellma.gov/public/", "code_url": LOWELL_CODE,
        "priority": 2, "reason": "Downtown and transit-area multifamily and mixed-use redevelopment",
        "status": "City base and selected overlay layers; known Branch Street and Pawtucket Boulevard amendments are checked separately",
    },
    "BELMONT": {
        "base": BELMONT + "/10", "field": "zoning", "description_field": None, "updated": "2026-08-19",
        "priority": 2, "reason": "Belmont Center redevelopment and multifamily subdistricts",
        "status": "Town parcel zoning flags and selected overlay layers; district boundaries and later changes require review",
        "map_url": "https://maps.belmont-ma.gov/", "code_url": BELMONT_CODE,
        "screens": [("Town multifamily overlay", BELMONT + "/1", "zone_type"),
                    ("Town named overlay layer", BELMONT + "/6", "Overlay_Di"),
                    ("Town Center and Gateway form-based parcel layer", BELMONT + "/5", "FBC_Zone"),
                    ("Mapped local historic districts", BELMONT + "/2", "DistrictNa"),
                    ("Town-published FEMA special-flood-hazard screen", BELMONT + "/13", "FLD_ZONE")],
        "screen_where": {BELMONT + "/13": "FLD_ZONE IN ('A','AE')"},
    },
    "WRENTHAM": {
        "base": WRENTHAM + "/WR4159_Zoning_04012026_Wrentham_Zoning_20220606/FeatureServer/0",
        "field": "Name", "description_field": None, "updated": None,
        "base_where": "Name IN (" + ",".join(f"'{code}'" for code in WRENTHAM_BASE_CODES) + ")",
        "base_codes": WRENTHAM_BASE_CODES,
        "screens": [("Watershed Protection District", WRENTHAM_WATERSHED, None),
                    ("MassDEP-approved Zone II", WRENTHAM_ZONE_II, None),
                    ("Town-mapped floodplain", WRENTHAM_FLOODPLAIN, None),
                    ("Special Use District", WRENTHAM_SPECIAL_USE, None)],
        "screen_fields": "FID",
        "map_url": "https://www.wrentham.gov/331/Forms-Regulations",
        "code_url": "https://ecode360.com/35947167",
        "priority": 2, "reason": "Village, commercial, and multifamily redevelopment",
        "status": "Town-linked base and selected overlays; state multifamily layers supplement Town files",
    },
    "MEDFIELD": {
        "base": MEDFIELD + "/64", "field": "Text_", "description_field": "Text_1",
        "updated": "2026-11-30",
        "screens": [("Primary Aquifer Zone", MEDFIELD + "/59", None),
                    ("Secondary Aquifer Zone (Zone 2)", MEDFIELD + "/61", None),
                    ("Town-mapped Flood Plain", MEDFIELD + "/62", None),
                    ("Upper Spring Street Overlay District", MEDFIELD + "/57", None),
                    ("MBTA multifamily overlay: The PARC only", MEDFIELD + "/63", None)],
        "screen_fields": "OBJECTID",
        "map_url": "https://www.town.medfield.net/514/Zoning-Map",
        "code_url": "https://ecode360.com/27374011",
        "priority": 2, "reason": "Business corridor, aquifer and multifamily rules",
        "status": "Town GIS base districts and selected overlay layers; the Town MBTA layer only depicts The PARC, not all Article 21 areas",
    },
    "WATERTOWN": {
        "base": WATERTOWN + "/17", "field": "ZONE_CODE", "description_field": None,
        "updated": "2026-08-25", "screens": [("Watertown zoning overlays", WATERTOWN + "/16", "OVERLAY_CODE")],
        "map_url": "https://www.watertown-ma.gov/geographic-information-system-gis",
        "code_url": "https://ecode360.com/36825722",
        "priority": 2, "reason": "Corridor and mixed-use redevelopment",
        "status": "City GIS base and overlay layers; published layer edit date is not an ordinance amendment cutoff",
    },
    "BROOKLINE": {
        "base": BROOKLINE + "/9", "field": "ZONECLASS", "description_field": "ZONEDESC",
        "updated": None, "screens": [("Brookline zoning overlays", BROOKLINE + "/10", "ZONEDESC")],
        "map_url": "https://www.brooklinema.gov/1480/Find-Property-Information",
        "code_url": "https://www.brooklinema.gov/1479/Zoning-By-Laws-and-Guidelines",
        "priority": 2, "reason": "High-value infill and transit corridor redevelopment",
        "status": "Town interactive GIS base districts and overlays; verify current bylaw amendments and parcel-specific rules",
    },
    "ARLINGTON": {
        "base": ARLINGTON + "/1", "field": "ZoneCode", "description_field": "ZoneName",
        "updated": "2025-11-07", "repair_ring": True,
        "screens": [("Arlington zoning overlays", ARLINGTON + "/0", "OverlayDistrict")],
        "map_url": "https://www.arcgis.com/home/item.html?id=9916a97573ca40db9c817f478bf44c43",
        "priority": 2, "reason": "Multifamily and transit corridor redevelopment",
        "status": "Town GIS base districts and overlays; current bylaws and amendments require confirmation",
    },
    "NORTHAMPTON": {
        "base": NORTHAMPTON + "/2", "field": "NAME", "description_field": None,
        "updated": "2026-02-06", "screens": [("Northampton zoning overlays", NORTHAMPTON + "/1", "NAME1_")],
        "map_url": "https://www.arcgis.com/home/item.html?id=60931800fa7c4fc2880b4c593af00b7a",
        "code_url": "https://ecode360.com/13265306",
        "priority": 2, "reason": "Downtown infill and housing redevelopment",
        "status": "City GIS base districts and overlays; current ordinance and amendments require confirmation",
    },
    "NEWTON": {
        "base": NEWTON + "/24", "field": "Zoning", "description_field": None,
        "updated": None, "local_rings_only": True, "screens": [("Newton village center overlays", NEWTON + "/23", "Name")],
        "map_url": "https://www.arcgis.com/home/item.html?id=a0903a1841634b3c8b7400f31bf9a8d7",
        "priority": 2, "reason": "Village center and transit redevelopment",
        "status": "City GIS district codes and village center overlay screening; project rules pending",
    },
    "WORCESTER": {
        "base": WORCESTER + "/Zoning/FeatureServer/9", "field": "ZONE", "description_field": "NAME",
        "updated": "2025-04-28", "screens": [("Worcester zoning overlays", WORCESTER + "/Zoning_Overlays/FeatureServer/10", "NAME")],
        "map_url": "https://www.arcgis.com/home/item.html?id=318e135d47f842e2893ee44906db6749",
        "code_url": "https://www.worcesterma.gov/planning-regulatory/zoning-ordinance-map",
        "priority": 2, "reason": "Downtown housing and adaptive reuse",
        "status": "City GIS base districts and overlays; current ordinance and amendments require confirmation",
    },
    "SPRINGFIELD": {
        "base": SPRINGFIELD + "/31", "field": "ZONING", "description_field": "ZONE_NAME",
        "updated": None, "base_where": "ZONING IS NOT NULL", "split_layer": SPRINGFIELD + "/32",
        "screens": [
            ("Springfield zoning overlays", SPRINGFIELD + "/30", "NAME"),
            ("Springfield split zoning", SPRINGFIELD + "/32", "ZONE_NAME"),
        ],
        "map_url": "https://maps.springfield-ma.gov/gis/",
        "code_url": "https://www.springfield-ma.gov/planning/planning/zoning-ordinances",
        "priority": 2, "reason": "Downtown infill and mixed-use redevelopment",
        "status": "City GIS base districts, overlays and split-zone screening; project rules pending",
    },
    "SALEM": {
        "base": SALEM + "/Zoning_Districts_2024/FeatureServer/0", "field": "ZONE_CODE", "description_field": "ZONE_DES",
        "updated": "2024-07-25", "local_rings_only": True,
        "screens": [
            ("Salem smart growth subzones", SALEM + "/Zoning_SmartGrowth_Overlay_Subzones/FeatureServer/3", "Subzone_Name"),
            ("Salem coastal resiliency overlay", SALEM + "/CROD__Coastal_Resiliency_Overlay/FeatureServer/0", None),
            ("Salem waterfront industrial overlay", SALEM + "/Waterfront_Industrial_Overlay_District/FeatureServer/1", None),
            ("Salem local historic districts", SALEM + "/Salem_Local_Historic_Districts/FeatureServer/0", "NAME"),
        ],
        "map_url": "https://salemma.maps.arcgis.com/apps/instant/interactivelegend/index.html?appid=15f63e4da223424db6adfff4ab641be6",
        "code_url": "https://www.salemma.gov/933/Zoning-Ordinance-Zoning-Maps",
        "priority": 2, "reason": "Smart growth and waterfront redevelopment",
        "status": "City base layer edited July 2024, named overlays and separate flood evidence on exact civic fee parcels",
    },
    "STOW": {
        "base": STOW + "/Base_Zoning_Districts/FeatureServer/0", "field": "Zone", "description_field": "Name",
        "updated": "2022-08-04", "screens": [],
        "map_url": "https://www.arcgis.com/home/item.html?id=8de93b19c6d342129fc1200a55e7f7c5",
        "status": "Historical 2022 municipal base zoning layer; current zoning requires confirmation",
        "historical_zoning_only": True,
    },
}
for town in NMCOG_TOWNS:
    SNAPSHOT_CONNECTORS.setdefault(town, {
        "base": NMCOG, "field": "Zone_CODE", "description_field": "Zone_DESC",
        "town_field": "Town_Name", "updated": None, "screens": [],
        "map_url": "https://www.arcgis.com/home/item.html?id=a79a7b6d02c64614b548474db85e4430",
        "status": "Historical regional compilation from January 2023; current local map required",
        "historical_zoning_only": True,
    })

LOCAL_CONNECTORS = {"IPSWICH", "NAHANT", "MIDDLETON", "SWAMPSCOTT", "LYNNFIELD", "LYNN", "SAUGUS", "MELROSE", "WAKEFIELD", "BURLINGTON", "WALTHAM", "DANVERS", "QUINCY", "PLYMOUTH", "BARNSTABLE", "NORWOOD", "CANTON", "WEYMOUTH", "BRAINTREE", "WOBURN", "FALL RIVER", "DARTMOUTH", "BEVERLY", "WESTON", "MEDFORD", "MEDWAY", "WELLESLEY", "HINGHAM", "MARLBOROUGH", "MALDEN", "BOSTON", "SOMERVILLE", "CHICOPEE", "CHELSEA", "EVERETT", "REVERE"} | SNAPSHOT_CONNECTORS.keys() | mvpc_zoning.TOWNS.keys()
REGISTRY = {
    "MIDDLETON": {"priority": 2, "reason": "Historical base and distinct watershed, wellhead and flood layers",
                  "historical_zoning_only": True, "status": "Dated Town base map reference; independent live State and FEMA layers",
                  "map_url": middleton_zoning.MAP, "code_url": middleton_zoning.CODE},
    "IPSWICH": {"priority": 2, "reason": "Four adopted multifamily subdistricts and separate floodplain review",
                "status": "Overlay references available; current base zoning not connected", "overlay_only": True,
                "map_url": ipswich_zoning.BASE, "code_url": ipswich_zoning.VOTE},
    "NAHANT": {"priority": 2, "reason": "Adopted Bass Point multifamily overlay and separate coastal checks",
               "status": "Overlay references available; current base zoning not connected", "overlay_only": True,
               "map_url": nahant_zoning.BASE, "code_url": nahant_zoning.CODE},
    "MARBLEHEAD": {"priority": 2, "reason": "Adopted Tedesco and Broughton Road multifamily overlay",
                   "status": "State geography and separate adopted Town overlay standards; conventional base map reference only",
                   "map_url": marblehead_zoning.BASE, "code_url": marblehead_zoning.TEXT},
    "SWAMPSCOTT": {"priority": 2, "reason": "Transit multifamily and Vinnin corridor",
                   "status": "Dated Town Planning Board base GIS and separate State multifamily geography; later amendments and local overlay completeness unverified",
                   "map_url": swampscott_zoning.MAP, "code_url": swampscott_zoning.CODE},
    "PEABODY": {"priority": 2, "reason": "Exact adopted Dearborn and Brooksby multifamily parcels",
                "status": "Adopted multifamily parcel schedule and State geography; City base map link only",
                "map_url": peabody_zoning.MAP, "code_url": peabody_zoning.SCHEDULE},
    "LYNNFIELD": {"priority": 2, "reason": "Broadway and Planned Village multifamily screening",
                  "status": "Historical Town base map and distinct adopted Town and State multifamily geography",
                  "historical_zoning_only": True, "map_url": lynnfield_zoning.MAP, "code_url": lynnfield_zoning.MFOD},
    "LYNN": {"priority": 2, "reason": "Published rezoning and corridor frontage rules",
             "status": "City December 2025 base, commercial frontage and thoroughfare checks; separate State atlas",
             "map_url": lynn_zoning.MAP, "code_url": lynn_zoning.CODE},
    "SAUGUS": {"priority": 2, "reason": "Route 1 business and exact multifamily parcels",
               "status": "Town parcel-level zoning snapshot; separate Route 1, solar, and State multifamily checks",
               "map_url": saugus_zoning.MAP, "code_url": saugus_zoning.CODE},
    "STONEHAM": {"priority": 2, "reason": "Fallon Road and North Main multifamily routes",
                 "status": "Exact civic parcels and two State geographies; dated Town PDF link only",
                 "map_url": stoneham_zoning.MAP, "code_url": stoneham_zoning.CODE},
    "MELROSE": {"priority": 2, "reason": "Commuter rail and downtown development",
                "status": "Older City zoning reference; Rail Corridor and Smart Growth layers with separate State geography",
                "historical_zoning_only": True, "map_url": melrose_zoning.MAP, "code_url": melrose_zoning.CODE},
    "WAKEFIELD": {"priority":2,"reason":"Albion, Greenwood and North Avenue multifamily routes",
                  "status":"Dated Town zoning and named MOD/self-storage map exhibits; State geography separate",
                  "historical_zoning_only":True,"map_url":wakefield_zoning.MAP,"code_url":wakefield_zoning.CODE},
    "BURLINGTON": {"priority":2,"reason":"Middlesex Turnpike and mixed-use development",
                   "status":"Town GIS base snapshot and separate Civic Center, Central Business, Wireless and State multifamily layers",
                   "map_url":burlington_zoning.MAP,"code_url":burlington_zoning.CODE},
    "WINCHESTER": {"priority": 2, "reason": "Commuter rail and mixed-use corridor redevelopment",
                   "status": "Current Town base map not connected; dated reference link, exact Town votes and State overlays",
                   "map_url": winchester_zoning.MAP, "code_url": winchester_zoning.CODE},
    "WALTHAM": {"priority": 2, "reason": "Roberts and Waverley multifamily and corridor redevelopment",
                "status": "Dated August 2026 City base and Riverfront map reference, with separate State multifamily geography",
                "map_url": waltham_zoning.MAP, "code_url": waltham_zoning.CODE, "historical_zoning_only": True},
    "DANVERS": {"priority": 2, "reason": "Town Center, High Street and Maple Street redevelopment",
                "status": "Undated Town conventional map reference and separate State and flood geography; current base and local overlays unverified",
                "map_url": danvers_zoning.BASE, "code_url": danvers_zoning.CODE, "historical_zoning_only": True},
    **{city: {"priority": 2, "reason": "Merrimack Valley multifamily and mixed-use redevelopment",
              "status": "Dated regional base map and separate regional and State geography; current zoning unverified",
              "map_url": mvpc_zoning.BASE, "code_url": mvpc_zoning.CODES[city], "historical_zoning_only": True}
       for city in mvpc_zoning.TOWNS},
    "BRAINTREE": {"priority": 2, "reason": "Red Line, Greenbush and village redevelopment",
                  "status": "Town base map and separate multifamily, village, planned development, watershed and billboard layers",
                  "map_url": braintree_zoning.MAP, "code_url": braintree_zoning.CODE},
    "WOBURN": {"priority": 2, "reason": "Transit and corridor redevelopment",
               "status": "City base zoning, named overlay and groundwater polygons, with separate adopted rule checks",
               "map_url": woburn_zoning.WEBGIS, "code_url": woburn_zoning.CODE},
    "FALL RIVER": {"priority": 2, "reason": "Waterfront redevelopment and transit-oriented reuse",
                   "status": "City GIS base districts, named zoning overlays and a separate housing incentive reference",
                   "map_url": fall_river_zoning.SOURCE, "code_url": fall_river_zoning.CODE},
    "BEVERLY": {"priority": 2, "reason": "Downtown and Beverly Depot multifamily redevelopment",
                "status": "City GIS base and overlay snapshot; later ordinance changes require review",
                "map_url": beverly_zoning.MAP, "code_url": beverly_zoning.CODE},
    "WESTON": {"priority": 2, "reason": "High-value residential sites and corridor redevelopment",
               "status": "Town base-map reference through October 15, 2026; later changes and local overlays unverified",
               "map_url": weston_zoning.MAP_URL, "code_url": weston_zoning.CODE_URL,
               "historical_zoning_only": True},
    "WEYMOUTH": {"priority": 2, "reason": "Jackson Square and Southfield development",
                 "status": "Dated March 2022 official Town map; separate State and exact-case evidence",
                 "map_url": weymouth_zoning.MAP_URL, "code_url": weymouth_zoning.CODE_URL,
                 "historical_zoning_only": True},
    "QUINCY": {"priority": 2, "reason": "Rapid-transit infill and mixed-use redevelopment",
               "status": "June 2014 City base-map reference; separate City amendment and State multifamily evidence",
               "map_url": quincy_zoning.MAP_URL, "code_url": quincy_zoning.CODE_URL,
               "historical_zoning_only": True},
    "PLYMOUTH": {"priority": 2, "reason": "Coastal, transit and mixed-use districts",
                 "status": "October 2023 official inspectional base-map reference; named Town and separate State overlays",
                 "map_url": plymouth_zoning.MAP, "code_url": plymouth_zoning.CODE,
                 "historical_zoning_only": True},
    "BARNSTABLE": {"priority": 2, "reason": "Downtown Hyannis redevelopment and coastal villages",
                   "status": "Town base zoning and separate resource, well and groundwater overlays",
                   "map_url": barnstable_zoning.MAP, "code_url": barnstable_zoning.CODE},
    "NORWOOD": {"priority": 2, "reason": "Three commuter-rail districts, 40R and industrial reuse",
                "status": "Town base maps, named overlays and separate State geography",
                "map_url": norwood_zoning.MAP, "code_url": norwood_zoning.CODE},
    "CANTON": {"priority": 2, "reason": "Canton Junction transit and historic industrial redevelopment",
               "status": "Town base zoning and four named Town overlays; separate State geography",
               "map_url": canton_zoning.MAP, "code_url": canton_zoning.CODE},
    "DARTMOUTH": {"priority": 2, "reason": "40R, waterfront and mixed-use corridor development",
                 "status": "Dated June 2023 official Town map corroborated by MassGIS; four State overlay references",
                 "map_url": dartmouth_zoning.MAP_URL, "code_url": dartmouth_zoning.CODE_URL,
                 "historical_zoning_only": True},
    "MEDWAY": {"priority": 2, "reason": "Village and targeted mixed-use redevelopment",
               "status": "Dated January 8, 2026 Town GeoPDF; active local overlays not confirmed",
               "map_url": medway_zoning.MAP_URL, "code_url": medway_zoning.CODE_URL,
               "historical_zoning_only": True},
    "MEDFORD": {"priority": 2, "reason": "Square, transit and corridor redevelopment",
                "status": "Historical May 2026 Engineering GeoPDF predates the Boston Avenue zoning change",
                "map_url": medford_zoning.MAP_URL, "code_url": medford_zoning.CODE_URL,
                "historical_zoning_only": True},
    "WELLESLEY": {"priority": 2, "reason": "Residential incentive and village redevelopment",
                  "status": "Town Planning base zoning and separately checked named overlay polygons",
                  "map_url": wellesley_zoning.SOURCE, "code_url": wellesley_zoning.CODE},
    "HINGHAM": {"priority": 2, "reason": "Coastal village and transit-area redevelopment",
                "status": "Historical April 2024 Town GeoPDF; local active base zoning and overlay applicability not confirmed",
                "map_url": hingham_zoning.MAP_URL, "code_url": hingham_zoning.CODE_URL,
                "historical_zoning_only": True},
    "GRAFTON": {"priority": 2, "reason": "Transit village and separate village-mixed-use development",
                "status": "Exact Town plan approvals and State 3A geography; municipal base map not connected",
                "parcel_amendment_url": grafton_zoning.PINE_EXTENSION, "map_url": grafton_zoning.MAP,
                "code_url": grafton_zoning.CODE},
    "DEDHAM": {"priority": 2, "reason": "Station-area multifamily and village-center redevelopment",
               "status": "Exact Town case references and State multifamily map; current Town base map not connected",
               "parcel_amendment_url": dedham_zoning.JUNE_PLANNING},
    "CONCORD": {"priority": 2, "reason": "Town center and mapped multifamily redevelopment",
                "status": "Posted Article 33 overlay evidence at Concord Greene; current Town base map not connected",
                "parcel_amendment_url": concord_zoning.NOTICE_URL},
    "NEEDHAM": {"priority": 2, "reason": "Village center mixed-use redevelopment",
                "status": "Signed parcel map changes at 888 Great Plain; current Town base map not connected",
                "parcel_amendment_url": needham_zoning.TOWN_RESULTS},
    "NATICK": {"priority": 2, "reason": "West Central Corridor and residential redevelopment",
               "status": "Five exact parcels have partial Article 24 amendment references; current townwide base map not connected",
               "parcel_amendment_url": natick_zoning.NOTICE_URL},
    "MARLBOROUGH": {"priority": 2, "reason": "Mixed-use and multifamily overlay development",
                    "status": "City base and selected named overlays published in the combined zoning layer",
                    "map_url": marlborough_zoning.CITY_MAP, "code_url": marlborough_zoning.CITY_CODE},
    "CAMBRIDGE": {"priority": 1, "reason": "Multifamily and inclusionary housing capacity", "status": "District connector and C-1 conceptual rules", "map_url": "https://www.cambridgema.gov/gis/gisdatadictionary/cdd/cdd_zoningdistricts", "code_url": "https://www.cambridgema.gov/cdd/zoninganddevelopment/zoning/ordinance"},
    "SOMERVILLE": {"priority": 1, "reason": "Building type, density, and mixed-use redevelopment", "status": "Published June 2025 parcel zoning and official district-rule links; later amendments require review", "map_url": "https://map.viewprogis.com/ecp/somerville-test?widget=9efa8bb5-3de1-4ff7-86b1-f698d0d6fb0d", "code_url": "https://online.encodeplus.com/regs/somerville-ma/doc-viewer.aspx"},
    "BOSTON": {"priority": 1, "reason": "Subdistrict, overlays, and redevelopment capacity", "status": "Municipal subdistrict GIS connector; project rules require review", "map_url": "https://www.bostonplans.org/zoning/zoning-viewer", "code_url": "https://www.bostonplans.org/zoning/zoning-code"},
    "MALDEN": {"priority": 2, "reason": "Transit and downtown redevelopment",
               "status": "Historical FY2026 city GeoPDF reference; current base zoning and local overlays not confirmed",
               "map_url": malden_zoning.MAP_URL, "code_url": malden_zoning.CODE_URL,
               "historical_zoning_only": True},
    "WATERTOWN": {"priority": 2, "reason": "Corridor and mixed-use redevelopment", "status": "City base and named overlay snapshots; site-specific standards need review", "map_url": "https://www.watertown-ma.gov/zoning", "code_url": "https://ecode360.com/36825722"},
    "EVERETT": {"priority": 2, "reason": "Commercial Triangle and Lower Broadway redevelopment", "status": "Historical city zoning map available (July 2019); current district requires confirmation", "map_url": "https://www.arcgis.com/home/item.html?id=53ba373249404bae80dbb1e5366bd9b5", "code_url": "https://cityofeverett.com/city-hall/departments/planning-development/", "historical_zoning_only": True},
    "CHELSEA": {"priority": 2, "reason": "Density and conversion opportunities", "status": "City GIS snapshot from March 2023; confirm current base zoning and overlays", "map_url": "https://www.arcgis.com/home/item.html?id=ba933034c3eb41ebad0d14ba0c6ea3b1", "code_url": "https://library.municode.com/ma/chelsea/codes/code_of_ordinances"},
    "REVERE": {"priority": 2, "reason": "Transit and corridor redevelopment", "status": "City GIS base districts and overlay screening; selected transit and smart growth code references", "map_url": "https://www.revere.org/gis", "code_url": "https://ecode360.com/45390701"},
    "CHICOPEE": {"priority": 3, "reason": "Addition and nonconforming-lot reference case", "status": "Parcel zoning, constraint screening and residential A/B reference standards", "map_url": "https://chicopeema.gov/566/Geographic-Information-Systems-GIS", "code_url": "https://chicopeema.gov/383/Zoning-Ordinances"},
}


for town, snapshot in SNAPSHOT_CONNECTORS.items():
    REGISTRY[town] = {key: snapshot[key] for key in (
        "priority", "reason", "status", "map_url", "code_url", "historical_zoning_only",
    ) if key in snapshot}


def coverage(city):
    key = str(city).upper()
    entry = REGISTRY.get(key, {"status": "Municipal base zoning source not connected"})
    historical = entry.get("historical_zoning_only", False)
    connected = (key in LOCAL_CONNECTORS or key == "CAMBRIDGE") and not historical and not entry.get("overlay_only", False)
    result = {
        "municipality": city, "priority": None, **entry,
        "base_zoning_connected": connected,
        "base_map_status": "municipal_snapshot" if connected else "historical_reference" if historical else "not_connected",
        "multifamily_screen_source": ATLAS_SOURCE,
    }
    if key in SMART_GROWTH_DISTRICTS:
        result["smart_growth_inventory"] = {
            "district_names": SMART_GROWTH_DISTRICTS[key],
            "snapshot_date": "2026-02-10", "source_url": SMART_GROWTH_SOURCE,
            "scope": "Municipality inventory only; parcel coverage not evaluated",
        }
    return result


def esri_polygon(geometry, *, repair_ring=False, bounds=None):
    """Build shells/holes with a spatial index instead of repeated polygon XOR."""
    rings = (geometry or {}).get('rings', [])
    if sum(len(ring) for ring in rings) > 250000:
        raise ValueError('Municipal geometry exceeds processing limit')
    pieces = [Polygon(ring) for ring in rings if len(ring) >= 4]
    if bounds is not None:
        min_x, min_y, max_x, max_y = bounds
        # Distant parts of a dissolved citywide district cannot affect parcel overlap.
        pieces = [p for p in pieces if p.bounds[0] <= max_x and p.bounds[2] >= min_x
                  and p.bounds[1] <= max_y and p.bounds[3] >= min_y]
    if not pieces:
        return Polygon()
    for index, piece in enumerate(pieces):
        if piece.is_valid:
            continue
        # Everett's historical layer includes a self-touching ring. Accept only
        # a polygon repair that preserves its area. Retain repaired holes.
        mode = repair_ring(piece.exterior.coords) if callable(repair_ring) else repair_ring
        if mode:
            repaired = make_valid(piece)
            if (repaired.geom_type == "Polygon"
                    and math.isclose(repaired.area, piece.area, rel_tol=1e-9, abs_tol=.0001)):
                pieces[index] = repaired
                continue
            # Only a reviewed exact-ring fingerprint can authorize this path.
            # Keep every polygon part and do not expand the represented area.
            if (mode == "polygonal" and repaired.geom_type == "MultiPolygon"
                    and math.isclose(repaired.area, piece.area, rel_tol=1e-10, abs_tol=1e-8)):
                parts = list(repaired.geoms)
                pieces[index] = parts[0]
                pieces.extend(parts[1:])
                continue
        raise ValueError('Municipal geometry contains an invalid ring')
    if len(pieces) == 1:
        return pieces[0]
    tree = STRtree(pieces)
    parents = {}
    depth = {}
    for i, piece in enumerate(pieces):
        enclosing = [int(j) for j in tree.query(piece, predicate='within') if pieces[int(j)].area > piece.area]
        depth[i] = len(enclosing)
        parents[i] = min(enclosing, key=lambda j: pieces[j].area) if enclosing else None
    children = {}
    for child, parent in parents.items():
        if parent is not None and depth[child] % 2 == 1:
            children.setdefault(parent, []).append(pieces[child].exterior.coords)
    shells = []
    for i, piece in enumerate(pieces):
        if depth[i] % 2 == 0:
            shells.append(Polygon(piece.exterior.coords, [h.coords for h in piece.interiors] + children.get(i, [])))
    return unary_union(shells)


def to_ground(geometry, latitude):
    scale = 3.280839895 * math.cos(math.radians(latitude))
    return transform(lambda x, y: (x * scale, y * scale), geometry)


def esri_query_geometry(parcel, latitude):
    scale = 3.280839895 * math.cos(math.radians(latitude))
    projected = transform(lambda x, y: (x / scale, y / scale), parcel)
    rings = []
    for p in ([projected] if projected.geom_type == "Polygon" else projected.geoms):
        rings.append(list(p.exterior.coords))
        rings.extend(list(h.coords) for h in p.interiors)
    return json.dumps({"rings": rings, "spatialReference": {"wkid": 3857}})


async def fetch_layer(client, url, geometry, fields='*', include_geometry=True, *, where='1=1', timeout=18, require_3857=False, envelope=False, server_limit=True):
    try:
        params = {"f": "json", "where": where, "geometry": geometry, "geometryType": "esriGeometryEnvelope" if envelope else "esriGeometryPolygon",
                  "inSR": 3857, "outSR": 3857, "spatialRel": "esriSpatialRelIntersects", "outFields": fields,
                  "returnGeometry": str(include_geometry).lower(), "resultRecordCount": 250}
        if not server_limit:
            # Some City MapServer layers reject explicit resultRecordCount; the local response cap still applies.
            params.pop("resultRecordCount")
        endpoint = url + "/query"
        request_timeout = httpx.Timeout(timeout, connect=4)
        # ArcGIS Online's public layer Query supports form POST. Keep ordinary
        # GET requests for smaller polygons and other municipal servers.
        if (len(endpoint) + len(urlencode(params)) + 1 > 4000
                and re.fullmatch(r"https://services[0-9]*\.arcgis\.com/[A-Za-z0-9]+/arcgis/rest/services/[^/?#]+/FeatureServer/[0-9]+", url, re.I)):
            response = await client.post(endpoint, data=params, timeout=request_timeout)
        else:
            response = await client.get(endpoint, params=params, timeout=request_timeout)
        response.raise_for_status()
        data = await asyncio.to_thread(response.json)
        if not isinstance(data, dict) or not isinstance(data.get("features"), list) or data.get("error") or data.get("exceededTransferLimit"):
            raise ValueError("Incomplete municipal spatial response")
        rows = data["features"]
        sr = data.get("spatialReference")
        # ArcGIS Online omits spatialReference on a successful empty result.
        if require_3857 and (rows or sr is not None) and (
                not isinstance(sr, dict) or sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100}):
            raise ValueError("Unexpected municipal map projection")
        if len(rows) >= 250 or any(not isinstance(row, dict) or not isinstance(row.get("attributes"), dict)
                                   for row in rows):
            raise ValueError("Invalid or potentially truncated municipal spatial response")
        return rows, None
    except (httpx.HTTPError, ValueError, TypeError):
        return [], "Source unavailable or response incomplete"


def lonlat_geometry(parcel, latitude):
    scale = 3.280839895 * math.cos(math.radians(latitude))
    radius = 6378137
    return transform(lambda x, y: (math.degrees(x / scale / radius), math.degrees(2 * math.atan(math.exp(y / scale / radius)) - math.pi / 2)), parcel)


async def cambridge_arcgis_rows(client, parcel, latitude, *, overlays=False):
    # Query a small envelope (bounded URL) but use the complete, unsimplified
    # returned geometry to determine the district across the exact selected lot.
    scale = 3.280839895 * math.cos(math.radians(latitude))
    envelope = ",".join(f"{position / scale:.3f}" for position in parcel.buffer(1).bounds)
    api = CAMBRIDGE_OVERLAY_ARCGIS if overlays else CAMBRIDGE_ZONING_ARCGIS
    fields = "OBJECTID,OVERLAP,Label,Name,Article" if overlays else "ZONE_TYPE"
    async with client.stream("GET", api, params={
        "f": "json", "where": "1=1", "geometry": envelope,
        "geometryType": "esriGeometryEnvelope", "inSR": 3857, "outSR": 3857,
        "spatialRel": "esriSpatialRelIntersects", "outFields": fields,
        "returnGeometry": "true", "resultRecordCount": 60,
    }, timeout=httpx.Timeout(8, connect=4)) as response:
        response.raise_for_status()
        payload = bytearray()
        async for block in response.aiter_bytes():
            if len(payload) + len(block) > 2_000_000:
                raise ValueError("Cambridge zoning exceeds bounded geometry response")
            payload.extend(block)
    data = await asyncio.to_thread(json.loads, payload)
    if not isinstance(data, dict) or data.get("error") or data.get("exceededTransferLimit"):
        raise ValueError("Cambridge zoning ArcGIS response unavailable")
    rows = data.get("features")
    if not isinstance(rows, list) or len(rows) >= 60:
        raise ValueError("Cambridge zoning ArcGIS response incomplete")
    sr = data.get("spatialReference") or {}
    name_field = "Name" if overlays else "ZONE_TYPE"
    if rows and (sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100, 102113}
                 or any(not isinstance(row.get("attributes", {}).get(name_field), str)
                        or not row["attributes"][name_field].strip()
                        or not (row.get("geometry") or {}).get("rings") for row in rows)):
        raise ValueError("Cambridge zoning ArcGIS geometry or district is missing")
    return rows


def cambridge_arcgis_match(rows, parcel, latitude):
    matches = overlap_features(rows, parcel, latitude, local_rings_only=True)
    clipped = [(attrs, geometry.intersection(parcel), area) for attrs, geometry, area in matches]
    return cambridge_zoning_result(district_match(clipped, "ZONE_TYPE", parcel.area), "city_arcgis")


async def cambridge_lookup(client, parcel, latitude):
    if parcel is None or not parcel.is_valid or parcel.area <= 0:
        return None
    try:
        rows = await cambridge_arcgis_rows(client, parcel, latitude)
        return await asyncio.to_thread(cambridge_arcgis_match, rows, parcel, latitude)
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, GEOSException):
        # Only switch sources on a transport/format/geometry failure. A valid
        # ambiguous or split-lot result is not a reason to try for a single label.
        pass
    wkt = lonlat_geometry(parcel, latitude).wkt
    response = await client.get(CAMBRIDGE_ZONING_SOCRATA, params={
        "$where": f"intersects(the_geom, '{wkt}')", "$select": "zone_type,pud_type,the_geom", "$limit": 100},
        timeout=httpx.Timeout(11, connect=4))
    response.raise_for_status()
    rows = await asyncio.to_thread(response.json)
    if not isinstance(rows, list) or len(rows) >= 100:
        raise ValueError("Incomplete Cambridge zoning response")
    return await asyncio.to_thread(cambridge_match, rows, parcel, latitude)


def cambridge_overlay_intersections(rows, parcel, latitude):
    """Classify exact-polygon overlap without treating layer coverage as law."""
    features = {}
    scale = 3.280839895 * math.cos(math.radians(latitude))
    bounds = tuple(x / scale for x in parcel.buffer(1).bounds)
    seen_ids = set()
    for row in rows:
        attr = row["attributes"]
        identifier = attr.get("OBJECTID")
        if type(identifier) is not int or identifier in seen_ids:
            raise ValueError("Overlay map row identity conflict")
        seen_ids.add(identifier)
        geometry = to_ground(esri_polygon(row["geometry"], bounds=bounds), latitude)
        if geometry.is_empty or not geometry.intersects(parcel):
            continue
        name = " ".join(attr["Name"].split())
        article = " ".join(str(attr.get("Article") or "").split())[:60]
        compound = str(attr.get("OVERLAP") or "").strip().upper() == "Y"
        if not name or len(name) > 120:
            raise ValueError("Overlay map row label invalid")
        key = name, article, compound
        if key not in features:
            features[key] = []
        features[key].append(geometry)
    output = []
    for (name, article, compound), geometries in sorted(features.items()):
        coverage = unary_union(geometries).intersection(parcel).area / parcel.area
        output.append({"name": name, "article": article, "overlapping_map_row": compound,
                       "intersection": "most_or_all" if coverage >= .98 else
                       "part" if coverage > max(1.0 / parcel.area, .001) else "boundary_or_sliver"})
    return output


async def cambridge_overlay_lookup(client, parcel, latitude):
    source = {"source_url": CAMBRIDGE_OVERLAY_SOURCE}
    if parcel is None or not parcel.is_valid or parcel.area <= 0:
        return {**source, "status": "unavailable", "intersections": []}
    try:
        rows = await cambridge_arcgis_rows(client, parcel, latitude, overlays=True)
        hits = await asyncio.to_thread(cambridge_overlay_intersections, rows, parcel, latitude)
        return {**source, "status": "mapped_intersections" if hits else "none_in_this_layer",
                "intersections": hits}
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError, GEOSException):
        return {**source, "status": "unavailable", "intersections": []}


def cambridge_zoning_result(district, feed):
    if not district:
        return None
    return {"district": district, "source_url": REGISTRY['CAMBRIDGE']['map_url'], "map_feed": feed,
        "source_checked_at": datetime.now(timezone.utc).isoformat(), "match_method": "At least 98% selected-parcel polygon coverage",
        "current_amendments_verified": False, "snapshot_note": "Municipal zoning GIS; overlays and amendments require separate review."}


def cambridge_match(rows, parcel, latitude):
    scale = 3.280839895 * math.cos(math.radians(latitude))
    radius = 6378137
    matches = []
    for row in rows:
        if not row.get('the_geom'):
            continue
        projected = transform(lambda x, y: (radius * math.radians(x) * scale, radius * math.log(math.tan(math.pi / 4 + math.radians(y) / 2)) * scale), shape(row['the_geom']))
        clipped = projected.intersection(parcel)
        if clipped.area > max(1, parcel.area * .001):
            matches.append((row, clipped, clipped.area))
    return cambridge_zoning_result(district_match(matches, 'zone_type', parcel.area), "city_socrata")


def overlap_features(features, parcel, latitude, *, repair_ring=False, local_rings_only=False):
    matches = []
    scale = 3.280839895 * math.cos(math.radians(latitude))
    bounds = tuple(coordinate / scale for coordinate in parcel.bounds) if local_rings_only else None
    for feature in features:
        geometry = to_ground(esri_polygon(feature.get("geometry"), repair_ring=repair_ring, bounds=bounds), latitude)
        if geometry.is_empty:
            continue
        overlap = geometry.intersection(parcel).area
        # Boundary touches and tiny GIS slivers do not establish a zoning district.
        if overlap > max(1, parcel.area * .001):
            matches.append((feature.get("attributes") or {}, geometry, overlap))
    return matches



def mapped_building_footprints(features, parcel, latitude, source_error=None):
    """Only count complete city-map shapes on the selected parcel, never lawful uses."""
    if source_error or parcel is None or not parcel.is_valid or parcel.area <= 0:
        return None
    buildings = {}
    crossing = {}
    try:
        for feature in features:
            object_id = feature["attributes"].get("OBJECTID")
            raw = feature.get("geometry")
            if type(object_id) is not int or not raw or object_id in buildings or object_id in crossing:
                return None
            geometry = to_ground(esri_polygon(raw), latitude)
            if geometry.is_empty or not geometry.is_valid or geometry.area <= 0:
                return None
            overlap = geometry.intersection(parcel).area
            if overlap >= .98 * geometry.area:
                buildings[object_id] = geometry
            elif overlap > 1:
                crossing[object_id] = geometry
        if not buildings and not crossing:
            return None
        on_lot = unary_union(list(buildings.values())).intersection(parcel).area
        result = {"source_url": SOMERVILLE_BUILDINGS, "footprint_count": len(buildings),
                  "crossing_footprints": len(crossing), "approximate_footprint_sqft": round(on_lot),
                  "footprint_sqft_each": sorted((round(g.intersection(parcel).area) for g in buildings.values()), reverse=True)}
        # Follow the actual mapped polygons, not the footprint boxes or historic
        # dimension labels. Minor crossings tolerated for counting must not
        # become parcel-edge distances. Never convert this to zoning setbacks.
        if len(buildings) == 2 and parcel.geom_type == "Polygon":
            first, second = buildings.values()
            separate_crossings = all(g.distance(other) >= 1 for g in (first, second) for other in crossing.values())
            if all(g.geom_type == "Polygon" for g in (first, second)) and separate_crossings:
                gap = first.distance(second)
                if gap >= 1:
                    placement = {
                        "basis": "municipal_footprints_selected_parcel_screening_only",
                        "separation_ft_approx": round(gap),
                    }
                    edge = min(g.distance(parcel.boundary) for g in (first, second))
                    if not crossing and edge >= 1 and all(parcel.contains_properly(g) for g in (first, second)):
                        placement.update(nearest_parcel_edge_ft_approx=round(edge),
                                         footprints_pct_of_mapped_parcel=round(100 * on_lot / parcel.area))
                    result["mapped_placement"] = placement
        return result
    except (GEOSException, ValueError, TypeError, AttributeError):
        return None


def district_match(matches, field, area):
    groups = {}
    for attrs, geom, _ in matches:
        label = attrs.get(field)
        if label:
            groups.setdefault(str(label), []).append(geom)
    portions = {label: unary_union(polys).area for label, polys in groups.items()}
    # Caller passes clipped geometries; retain exact union coverage, not summed duplicate rows.
    complete = [label for label, portion in portions.items() if portion / area >= .98]
    return complete[0] if len(complete) == 1 and all(label == complete[0] or portion / area <= .01 for label, portion in portions.items()) else None


def reference_review(district, parcel):
    rules = {
        "ResA": {"section": "275-52", "min_lot_sqft": 10000, "front_ft": 25, "side_ft": 6, "rear_ft": 25, "height_ft": 40, "frontage_ft": 100},
        "ResB": {"section": "275-53", "min_lot_sqft": 7500, "front_ft": 25, "side_ft": 6, "rear_ft": 20, "height_ft": 40, "frontage_ft": 75},
    }.get(district)
    if not rules:
        return None
    area = parcel.get("gis_area_sqft_approx")
    return {"status": "Residential reference standards identified; approval unresolved", "reviewed_on": "2026-11-06",
        "source_url": "https://ecode360.com/15068550", "section": "§ " + rules["section"], "standards": rules,
        "lot_area_status": "Below district minimum; investigate lawful nonconforming lot status" if area and area < rules["min_lot_sqft"] else "Reported area meets district minimum; frontage and legal lot status still require review" if area else "Lot area unavailable",
        "conditions": "Front-yard averaging and porch exceptions may apply. A ground-story rear projection may reach 15 ft from the rear lot line under the district footnote. These exceptions are not automatically applied.",
        "next_step": "Obtain a survey showing the proposed addition, front/side/rear lot lines and current setbacks. Ask Chicopee Building Department to review §§ 275-22 and 275-37 and confirm any later amendments.",
        "limitations": "Single-family principal-building reference only. No permit, legal nonconformity, frontage, overlay, structural or amendment determination. No buildable area is calculated."}



def somerville_street(address):
    """Use the requested street even when Census substitutes another street type."""
    match = re.fullmatch(r"(.+?)(?:,\s*|\s+)Somerville(?:,\s*|\s+)(?:MA|Massachusetts)(?:(?:,\s*|\s+)\d{5}(?:-\d{4})?)?", address.strip(), re.I)
    if not match:
        return None
    return re.split(r"\s+(?:#|unit\s+|apt\.?\s+)|,", match[1], maxsplit=1, flags=re.I)[0].strip()


MASSGIS_EXACT_ADDRESS = "https://www.mass.gov/info-details/massgis-data-property-tax-parcels"


_EXACT_CIVIC_BOUNDS = {
    "IPSWICH": (42.600, 42.760, -70.980, -70.735),
    "NAHANT": (42.401, 42.452, -70.968, -70.889),
    "MIDDLETON": (42.565, 42.67, -71.073, -70.957),
    "MARBLEHEAD": (42.46, 42.53, -70.91, -70.78),
    "SWAMPSCOTT": (42.448, 42.503, -70.950, -70.872),
    "PEABODY": (42.482, 42.586, -71.047, -70.900),
    "LYNNFIELD": (42.493, 42.584, -71.085, -70.975),
    "LYNN": (42.435, 42.521, -71.022, -70.910),
    "SAUGUS": (42.425, 42.512, -71.060, -70.970),
    "STONEHAM": (42.445, 42.512, -71.125, -71.055),
    "MELROSE": (42.425, 42.480, -71.095, -71.02),
    "WAKEFIELD": (42.450, 42.555, -71.115, -71.015),
    "BURLINGTON": (42.457, 42.546, -71.26, -71.16),
    "WINCHESTER": (42.435, 42.485, -71.19, -71.10),
    "WALTHAM": (42.333, 42.443, -71.31, -71.15),
    "DANVERS": (42.53, 42.62, -71.01, -70.87),
    "SALEM": (42.47, 42.56, -70.98, -70.82),
    "HAVERHILL": (42.72, 42.88, -71.19, -70.97),
    "LAWRENCE": (42.67, 42.74, -71.20, -71.10),
    "ANDOVER": (42.59, 42.72, -71.28, -71.09),
    "QUINCY": (42.19, 42.34, -71.10, -70.91),
    "PLYMOUTH": (41.75, 42.03, -70.90, -70.49),
    "WESTON": (42.30, 42.43, -71.36, -71.24),
    "BRAINTREE": (42.16, 42.25, -71.055, -70.955),
    "WOBURN": (42.44, 42.54, -71.20, -71.10),
    "FALL RIVER": (41.63, 41.86, -71.23, -71.00),
    "GRAFTON": (42.11, 42.27, -71.75, -71.62),
    "DEDHAM": (42.20, 42.31, -71.22, -71.13),
    "BARNSTABLE": (41.54, 41.79, -70.49, -70.18),
    "NORWOOD": (42.12, 42.24, -71.25, -71.15),
    "CANTON": (42.10, 42.24, -71.18, -71.05),
    "WEYMOUTH": (42.13, 42.265, -70.99, -70.91),
    "DARTMOUTH": (41.49, 41.75, -71.11, -70.88),
    "MEDWAY": (42.10, 42.22, -71.51, -71.34),
    "MEDFORD": (42.38, 42.45, -71.18, -71.06),
    "WELLESLEY": (42.26, 42.35, -71.35, -71.20),
    "HINGHAM": (42.15, 42.34, -70.99, -70.78),
    "MALDEN": (42.40, 42.46, -71.10, -71.00),
    "FRAMINGHAM": (42.22, 42.40, -71.55, -71.33),
    "NEEDHAM": (42.23, 42.34, -71.29, -71.18),
    "NATICK": (42.23, 42.36, -71.44, -71.26),
    "CONCORD": (42.39, 42.52, -71.47, -71.27),
    "BEVERLY": (42.53, 42.62, -70.95, -70.78),
    "MARLBOROUGH": (42.28, 42.42, -71.64, -71.47),
}


def _massgis_civic_street(address, city):
    match = re.fullmatch(rf"(.+?)(?:,\s*|\s+){re.escape(city)}(?:,\s*|\s+)(?:MA|Massachusetts)(?:(?:,\s*|\s+)\d{{5}}(?:-\d{{4}})?)?",
                         address.strip(), re.I)
    return match[1] if match else None


def wellesley_street(address):
    return _massgis_civic_street(address, "WELLESLEY")


def burlington_street(address):
    return _massgis_civic_street(address, "BURLINGTON")


async def burlington_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "BURLINGTON")


def melrose_street(address):
    return _massgis_civic_street(address, "MELROSE")


async def melrose_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "MELROSE")


def wakefield_street(address):
    return _massgis_civic_street(address, "WAKEFIELD")


async def wakefield_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "WAKEFIELD")


def swampscott_street(address):
    return _massgis_civic_street(address, "SWAMPSCOTT")


async def swampscott_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "SWAMPSCOTT")


def middleton_street(address):
    return _massgis_civic_street(address, "MIDDLETON")


async def middleton_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "MIDDLETON")


def ipswich_street(address):
    return _massgis_civic_street(address, "IPSWICH")


async def ipswich_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "IPSWICH")


def nahant_street(address):
    return _massgis_civic_street(address, "NAHANT")


async def nahant_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "NAHANT")


def marblehead_street(address):
    return _massgis_civic_street(address, "MARBLEHEAD")


async def marblehead_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "MARBLEHEAD")


def peabody_street(address):
    return _massgis_civic_street(address, "PEABODY")


async def peabody_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "PEABODY")


def lynnfield_street(address):
    return _massgis_civic_street(address, "LYNNFIELD")


async def lynnfield_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "LYNNFIELD")


def lynn_street(address):
    return _massgis_civic_street(address, "LYNN")


async def lynn_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "LYNN")


def saugus_street(address):
    return _massgis_civic_street(address, "SAUGUS")


async def saugus_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "SAUGUS")


def stoneham_street(address):
    return _massgis_civic_street(address, "STONEHAM")


async def stoneham_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "STONEHAM")


def winchester_street(address):
    return _massgis_civic_street(address, "WINCHESTER")


async def winchester_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "WINCHESTER")


def waltham_street(address):
    return _massgis_civic_street(address, "WALTHAM")


async def waltham_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "WALTHAM")


def danvers_street(address):
    return _massgis_civic_street(address, "DANVERS")


async def danvers_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "DANVERS")


def salem_street(address):
    return _massgis_civic_street(address, "SALEM")


async def salem_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "SALEM")


def mvpc_fallbacks():
    from functools import partial
    return tuple((city.title(), partial(_massgis_civic_street, city=city),
                  partial(_massgis_civic_parcel, city=city),
                  "MassGIS address-verified parcel record; not a legal survey", MASSGIS_EXACT_ADDRESS)
                 for city in mvpc_zoning.TOWNS)


async def wellesley_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "WELLESLEY")


def weston_street(address):
    return _massgis_civic_street(address, "WESTON")


async def weston_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "WESTON")


def quincy_street(address):
    return _massgis_civic_street(address, "QUINCY")


async def quincy_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "QUINCY")


def plymouth_street(address):
    return _massgis_civic_street(address, "PLYMOUTH")


async def plymouth_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "PLYMOUTH")


def barnstable_street(address):
    return barnstable_zoning.civic_street(address)


async def barnstable_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "BARNSTABLE")


def norwood_street(address):
    return _massgis_civic_street(address, "NORWOOD")


async def norwood_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "NORWOOD")


def canton_street(address):
    return _massgis_civic_street(address, "CANTON")


async def canton_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "CANTON")


def braintree_street(address):
    return _massgis_civic_street(address, "BRAINTREE")


async def braintree_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "BRAINTREE")


def woburn_street(address):
    return _massgis_civic_street(address, "WOBURN")


async def woburn_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "WOBURN")


def fall_river_street(address):
    return _massgis_civic_street(address, "FALL RIVER")


async def fall_river_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "FALL RIVER")


def weymouth_street(address):
    return _massgis_civic_street(address, "WEYMOUTH")


async def weymouth_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "WEYMOUTH")


def dartmouth_street(address):
    return dartmouth_zoning.civic_street(address)


async def dartmouth_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "DARTMOUTH")


def medway_street(address):
    return _massgis_civic_street(address, "MEDWAY")


async def medway_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "MEDWAY")


def medford_street(address):
    return _massgis_civic_street(address, "MEDFORD")


async def medford_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "MEDFORD")


def hingham_street(address):
    return _massgis_civic_street(address, "HINGHAM")


async def hingham_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "HINGHAM")


def malden_street(address):
    return _massgis_civic_street(address, "MALDEN")


def beverly_street(address):
    return _massgis_civic_street(address, "BEVERLY")


async def beverly_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "BEVERLY")


def grafton_street(address):
    return grafton_zoning.civic_street(address)


async def grafton_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "GRAFTON")


def dedham_street(address):
    return _massgis_civic_street(address, "DEDHAM")


async def dedham_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "DEDHAM")


def concord_street(address):
    return _massgis_civic_street(address, "CONCORD")


async def concord_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "CONCORD")


def needham_street(address):
    return _massgis_civic_street(address, "NEEDHAM")


async def needham_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "NEEDHAM")


def natick_street(address):
    return _massgis_civic_street(address, "NATICK")


async def natick_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "NATICK")


def framingham_street(address):
    return _massgis_civic_street(address, "FRAMINGHAM")


def marlborough_street(address):
    return _massgis_civic_street(address, "MARLBOROUGH")


async def marlborough_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "MARLBOROUGH")


async def malden_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "MALDEN")


async def framingham_parcel(client, address):
    return await _massgis_civic_parcel(client, address, "FRAMINGHAM")


async def _massgis_civic_parcel(client, address, city):
    """Return a unique exact FEE parcel in a reviewed municipality, not a geocoder point."""
    if city not in _EXACT_CIVIC_BOUNDS:
        return None
    local_street = {"DARTMOUTH": dartmouth_street, "GRAFTON": grafton_street, "BARNSTABLE": barnstable_street}.get(city)
    line = local_street(address) if local_street else _massgis_civic_street(address, city)
    if city == "MEDWAY":
        if not (parts := medway_zoning.civic_parts(line)):
            return None
        number, _, street = parts
    elif city == "NAHANT":
        if not (parts := nahant_zoning.civic_parts(line)):
            return None
        number, _, street = parts
    elif city in {"IPSWICH", "MARBLEHEAD"}:
        if not (parts := (ipswich_zoning if city == "IPSWICH" else marblehead_zoning).civic_parts(line)):
            return None
        number, street = parts
    else:
        number = requested_house_number(line)
        if not number or not re.fullmatch(r"[1-9]\d{0,5}[A-Z]?", number):
            return None
        street = line.split(maxsplit=1)[1]
    tokens = street_tokens(street)
    if not tokens:
        return None
    variants = {" ".join(tokens), clean(street)}
    variants.update(" ".join([*tokens[:-1], short]) for short, long in STREET_TYPES.items() if tokens[-1] == long)
    if city == "SAUGUS" and tokens[0] == "R" and len(tokens) >= 3:
        # MassGIS uses ADDR_NUM=39, FULL_STR=FOREST ST but SITE_ADDR=39 R FOREST ST.
        # The narrower exact SITE_ADDR check below still requires the R when requested.
        variants.add(" ".join(tokens[1:]))
        variants.update(" ".join([*tokens[1:-1], short]) for short, long in STREET_TYPES.items() if tokens[-1] == long)
    if city == "BURLINGTON":
        if not (key := burlington_zoning.civic_key(line)):
            return None
        canonical = key[1]
        variants.add(" ".join(canonical))
        variants.update(" ".join((*canonical[:-1], short)) for short, long in burlington_zoning.ALIASES.items()
                        if canonical[-1] == long)
    if city == "QUINCY" and len(tokens) >= 3 and tokens[-1] in {"EXT", "EXTENSION"}:
        long = STREET_TYPES.get(tokens[-2], tokens[-2])
        for short in {long} | {s for s, t in STREET_TYPES.items() if long == t}:
            variants.update(" ".join([*tokens[:-2], short, tail]) for tail in ("EXT", "EXTENSION"))
    if city == "FALL RIVER" and tokens == ["NORTH", "EASTERN", "AVENUE"]:
        variants.add("NO EASTERN AVE")
    if city == "BARNSTABLE":
        variants = barnstable_zoning.variants(street)
    pattern = r"[A-Z0-9 .()]{1,120}" if city == "BARNSTABLE" else r"[A-Z0-9 ]{1,120}"
    street_filter = ",".join(f"'{value}'" for value in sorted(variants) if re.fullmatch(pattern, value))
    if not street_filter:
        return None
    response = await client.get(SERVICE, params={
        "f": "json", "where": (f"ADDR_NUM = '{number}' AND CITY = '{city}' AND POLY_TYPE = 'FEE' "
                               f"AND FULL_STR IN ({street_filter})"),
        "outFields": "MAP_PAR_ID,LOC_ID,POLY_TYPE,ADDR_NUM,FULL_STR,SITE_ADDR,CITY,FY,LOT_SIZE,LOT_UNITS",
        "outSR": 3857, "returnGeometry": "true", "resultRecordCount": 100,
    }, timeout=httpx.Timeout(8, connect=3))
    response.raise_for_status()
    data = response.json()
    features, sr = data.get("features"), data.get("spatialReference") or {}
    if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(features, list)
            or len(features) >= 100 or sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100}
            or any(not isinstance(f, dict) or not isinstance(f.get("attributes"), dict) for f in features)):
        return None
    fee = [f for f in features if f["attributes"].get("POLY_TYPE") == "FEE"]
    if city == "BARNSTABLE":
        matches = [f for f in fee if barnstable_zoning.state_match(f["attributes"], address)]
    elif city == "BURLINGTON":
        matches = [f for f in fee if f["attributes"].get("CITY") == city
                   and str(f["attributes"].get("ADDR_NUM")) == number
                   and burlington_zoning.civic_key(f["attributes"].get("SITE_ADDR")) == key]
    elif city == "QUINCY":
        key = quincy_zoning.civic(line)
        matches = [f for f in fee if key and f["attributes"].get("CITY") == city
                   and str(f["attributes"].get("ADDR_NUM")) == number
                   and quincy_zoning.civic(f["attributes"].get("SITE_ADDR")) == key]
    elif city == "IPSWICH":
        matches = [f for f in fee if ipswich_zoning.state_match(f["attributes"], parts)]
    elif city == "NAHANT":
        matches = [f for f in fee if nahant_zoning.state_match(f["attributes"], parts)]
    elif city == "MARBLEHEAD":
        matches = [f for f in fee if marblehead_zoning.state_match(f["attributes"], parts)]
    elif city in {"LYNN", "LYNNFIELD", "PEABODY", "SAUGUS", "SWAMPSCOTT", "MIDDLETON"}:
        matches = [f for f in fee if f["attributes"].get("CITY") == city
                   and str(f["attributes"].get("ADDR_NUM")) == number
                   and braintree_zoning.same_civic(f["attributes"].get("SITE_ADDR"), line)]
    elif city == "MEDWAY":
        matches = [f for f in fee if f["attributes"].get("CITY") == city
                   and str(f["attributes"].get("ADDR_NUM")) == number
                   and medway_zoning.same_civic(f["attributes"].get("SITE_ADDR"), line)]
    else:
        matches = [f for f in fee if exact_address_match(f["attributes"], number, street, city)]
    if city in ({"CANTON", "DANVERS", "GRAFTON", "NORWOOD", "WALTHAM", "WEYMOUTH", "SALEM", "WINCHESTER", "WAKEFIELD", "MELROSE", "STONEHAM"} | mvpc_zoning.TOWNS.keys()):
        matches = [f for f in matches if braintree_zoning.same_civic(f["attributes"].get("SITE_ADDR"), line)]
    if city == "PLYMOUTH":
        matches = [f for f in matches if plymouth_zoning.civic(line)
                   and plymouth_zoning.civic(f["attributes"].get("SITE_ADDR")) == plymouth_zoning.civic(line)]
    if city == "BEVERLY":
        # The state's separate 28 R Bartlett parcel shares the plain-house
        # ADDR_NUM and FULL_STR fields; don't let it become 28 Bartlett.
        matches = [f for f in matches if beverly_zoning.same_civic(f["attributes"].get("SITE_ADDR"), line)]
    if city == "BRAINTREE":
        matches = [f for f in matches if braintree_zoning.same_civic(f["attributes"].get("SITE_ADDR"), line)]
        # Duplicate assessor rows may represent one fee parcel, but only collapse
        # exact civic/ID and topologically identical geometry matches.
        if len(matches) > 1:
            a = matches[0]["attributes"]
            keys = ("MAP_PAR_ID", "LOC_ID", "CITY", "POLY_TYPE", "FY")
            try:
                first = esri_polygon(matches[0].get("geometry"))
                if (first.is_empty or not first.is_valid or not all(
                    all(f["attributes"].get(k) == a.get(k) for k in keys)
                    and first.equals(esri_polygon(f.get("geometry"))) for f in matches[1:]
                )):
                    return None
            except (GEOSException, ValueError, TypeError, AttributeError):
                return None
            matches = matches[:1]
    if len(matches) != 1:
        return None
    feature = matches[0]
    a = feature["attributes"]
    lot, loc = a.get("MAP_PAR_ID"), a.get("LOC_ID")
    if city == "WESTON":
        if not weston_zoning.parcel_ids(lot, loc):
            return None
    elif city == "BEVERLY":
        if not beverly_zoning.parcel_ids({"type": "FEE", "parcel_number": lot, "full_number": lot, "loc_id": loc}):
            return None
    elif city == "QUINCY":
        if not quincy_zoning.parcel_ids(lot, loc):
            return None
    elif city == "PLYMOUTH":
        if not plymouth_zoning.parcel_ids({"type":"FEE","parcel_number":lot,"full_number":lot,"loc_id":loc}):
            return None
    elif city == "BARNSTABLE":
        if not barnstable_zoning.parcel_ids({"type":"FEE","parcel_number":lot,"full_number":lot,"loc_id":loc}):
            return None
    elif city == "NORWOOD":
        if not norwood_zoning.parcel_ids({"type":"FEE","parcel_number":lot,"full_number":lot,"loc_id":loc}):
            return None
    elif city == "CANTON":
        if not canton_zoning.parcel_ids({"type": "FEE", "parcel_number": lot, "full_number": lot, "loc_id": loc}):
            return None
    elif city == "BRAINTREE":
        if not braintree_zoning.parcel_ids({"type": "FEE", "parcel_number": lot, "full_number": lot, "loc_id": loc}):
            return None
    elif city == "WOBURN":
        if not woburn_zoning.parcel_ids({"type": "FEE", "parcel_number": lot, "full_number": lot, "loc_id": loc}):
            return None
    elif city == "FALL RIVER":
        if not fall_river_zoning.parcel_ids({"type": "FEE", "parcel_number": lot, "full_number": lot, "loc_id": loc}):
            return None
    elif city == "GRAFTON":
        if not grafton_zoning.parcel_ids(lot, loc):
            return None
    elif city == "DEDHAM":
        if not dedham_zoning.parcel_ids(lot, loc):
            return None
    elif city == "CONCORD":
        if not concord_zoning.parcel_ids(lot, loc):
            return None
    elif city == "NEEDHAM":
        if not needham_zoning.parcel_ids(lot, loc):
            return None
    elif city == "NATICK":
        if not natick_zoning.parcel_ids(lot, loc):
            return None
    elif city == "WEYMOUTH":
        if not weymouth_zoning.parcel_ids(lot, loc):
            return None
    elif city == "DARTMOUTH":
        if not dartmouth_zoning.parcel_ids(lot, loc):
            return None
    elif city == "MEDWAY":
        if not medway_zoning.parcel_ids(lot, loc):
            return None
    elif city == "MEDFORD":
        if not medford_zoning.parcel_ids(lot, loc):
            return None
    elif city == "WELLESLEY":
        if not wellesley_zoning.parcel_ids(lot, loc):
            return None
    elif city == "HINGHAM":
        if not hingham_zoning.parcel_ids(lot, loc):
            return None
    elif city == "MARLBOROUGH":
        if not marlborough_zoning.parcel_ids({"parcel_number": lot, "loc_id": loc}):
            return None
    elif city == "BURLINGTON":
        if not burlington_zoning.parcel_ids(lot, loc):
            return None
    elif city == "SWAMPSCOTT":
        if not swampscott_zoning.parcel_ids(lot, loc):
            return None
    elif city == "IPSWICH":
        if not ipswich_zoning.parcel_ids(lot,loc):
            return None
    elif city == "NAHANT":
        if not nahant_zoning.parcel_ids(lot, loc):
            return None
    elif city == "MIDDLETON":
        if not middleton_zoning.parcel_ids(lot,loc):
            return None
    elif city == "MARBLEHEAD":
        if not marblehead_zoning.exact_fee({
                "type": "FEE", "parcel_number": lot, "full_number": lot, "loc_id": loc,
                "assessor_site_address": a.get("SITE_ADDR")}):
            return None
    elif city == "PEABODY":
        if not peabody_zoning.parcel_ids(lot, loc):
            return None
    elif city == "LYNNFIELD":
        if not lynnfield_zoning.parcel_ids(lot, loc):
            return None
    elif city == "LYNN":
        if not lynn_zoning.parcel_ids(lot, loc):
            return None
    elif city == "SAUGUS":
        if not saugus_zoning.parcel_ids(lot, loc):
            return None
    elif city == "MELROSE":
        if not melrose_zoning.parcel_ids(lot, loc):
            return None
    elif city == "WAKEFIELD":
        if not wakefield_zoning.parcel_ids(lot, loc):
            return None
    elif city == "STONEHAM":
        if not stoneham_zoning.parcel_ids(lot, loc):
            return None
    elif city == "WINCHESTER":
        if not winchester_zoning.parcel_ids(lot, loc):
            return None
    elif city == "WALTHAM":
        if not waltham_zoning.parcel_ids(lot, loc):
            return None
    elif city == "DANVERS":
        if not danvers_zoning.parcel_ids(lot, loc):
            return None
    elif city == "SALEM":
        if not salem_zoning.parcel_ids(lot, loc):
            return None
    elif city in mvpc_zoning.TOWNS:
        if not mvpc_zoning.parcel_ids(city, lot, loc):
            return None
    elif (not re.fullmatch(r"\d{1,3}-\d{1,3}-\d{1,5}[A-Z]?", str(lot or ""))
            or not re.fullmatch(r"F_\d{6}_\d{7}", str(loc or ""))):
        return None
    try:
        geometry = esri_polygon(feature.get("geometry"))
    except (GEOSException, ValueError, TypeError):
        return None
    if geometry.is_empty or not geometry.is_valid or geometry.geom_type not in {"Polygon", "MultiPolygon"}:
        return None
    min_x, min_y, max_x, max_y = geometry.bounds
    south, north, west, east = _EXACT_CIVIC_BOUNDS[city]
    if not all(math.isfinite(v) for v in geometry.bounds) or not all(
            south < math.degrees(math.atan(math.sinh(y / 6378137))) < north
            and west < math.degrees(x / 6378137) < east
            for x,y in ((min_x,min_y), (max_x,max_y))):
        return None
    point = geometry.representative_point()
    lat, lon = math.degrees(math.atan(math.sinh(point.y / 6378137))), math.degrees(point.x / 6378137)
    polygon = to_ground(geometry, lat)
    if not 100 < polygon.area <= 1_000_000_000:
        return None
    civic = str(a["SITE_ADDR"]).strip()
    parcel = {"parcel_number": lot, "full_number": lot, "loc_id": loc, "type": "FEE",
              "assessor_site_address": civic, "fiscal_year": a.get("FY"), "recorded_owners": [],
              "polygon_area_sqft_unrounded": polygon.area, "polygon_area_sqft_approx": round(polygon.area),
              "gis_area_sqft_approx": round(polygon.area), "area_source": "MassGIS polygon, approximate"}
    label = " ".join(civic.title().split())
    if city == "BARNSTABLE":
        return parcel, polygon, f"{label}, MA", lon, lat
    return parcel, polygon, f"{label}, {city.title()}, MA", lon, lat


def watertown_street(address):
    match = re.fullmatch(r"(.+?)(?:,\s*|\s+)Watertown(?:,\s*|\s+)(?:MA|Massachusetts)(?:(?:,\s*|\s+)\d{5}(?:-\d{4})?)?",
                         address.strip(), re.I)
    return match[1] if match else None


async def watertown_parcel(client, address):
    """Use a unique exact civic address in the City parcel layer, not a road point."""
    line = watertown_street(address)
    number = requested_house_number(line)
    if not number or not re.fullmatch(r"\d{1,5}[A-Z]?", number):
        return None
    street = line.split(maxsplit=1)[1]
    response = await client.get(WATERTOWN_PARCELS + "/query", params={
        "f": "json", "where": f"streetNo = '{number}' AND TOWN_ID = 314 AND POLY_TYPE = 'FEE'",
        "outFields": "MAP_PAR_ID,LOC_ID,POLY_TYPE,TOWN_ID,streetNo,streetName",
        "outSR": 3857, "returnGeometry": "true", "resultRecordCount": 150,
    }, timeout=httpx.Timeout(8, connect=3))
    response.raise_for_status()
    data = response.json()
    features, sr = data.get("features"), data.get("spatialReference") or {}
    if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(features, list)
            or len(features) >= 150 or sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100}):
        return None
    matches = [f for f in features if (a := f.get("attributes") or {}).get("streetNo") == number
               and a.get("TOWN_ID") == 314 and a.get("POLY_TYPE") == "FEE" and same_street(a.get("streetName"), street)]
    if len(matches) != 1:
        return None
    feature, attrs = matches[0], matches[0]["attributes"]
    loc_id, parcel_id = attrs.get("LOC_ID"), attrs.get("MAP_PAR_ID")
    if (not re.fullmatch(r"M_\d{6}_\d{6}", loc_id or "")
            or not re.fullmatch(r"[0-9A-Z]+ [0-9A-Z]+ [0-9A-Z]+", parcel_id or "")):
        return None
    geometry = esri_polygon(feature.get("geometry"))
    if geometry.is_empty or not geometry.is_valid:
        return None
    point = geometry.representative_point()
    lat = math.degrees(math.atan(math.sinh(point.y / 6378137)))
    lon = math.degrees(point.x / 6378137)
    if not (42.34 < lat < 42.40 and -71.22 < lon < -71.13):
        return None
    polygon = to_ground(geometry, lat)
    if not 100 < polygon.area <= 1_000_000_000:
        return None
    label = f"{number} {attrs['streetName'].title()}, Watertown, MA"
    parcel = {"parcel_number": parcel_id, "loc_id": loc_id, "assessor_site_address": label,
              "recorded_owners": [], "polygon_area_sqft_unrounded": polygon.area,
              "polygon_area_sqft_approx": round(polygon.area), "gis_area_sqft_approx": round(polygon.area),
              "area_source": "Watertown municipal GIS polygon, approximate"}
    return parcel, polygon, label, lon, lat


def wrentham_street(address):
    match = re.fullmatch(r"(.+?)(?:,\s*|\s+)Wrentham(?:,\s*|\s+)(?:MA|Massachusetts)(?:(?:,\s*|\s+)\d{5}(?:-\d{4})?)?",
                         address.strip(), re.I)
    return match[1] if match else None


async def wrentham_parcel(client, address):
    """Use the Town layer for exact civic geometry only; its assessor join is historical."""
    line = wrentham_street(address)
    number = requested_house_number(line)
    if not number or not re.fullmatch(r"\d{1,5}[A-Z]?", number):
        return None
    street = line.split(maxsplit=1)[1]
    requested_tokens = street_tokens(street)
    response = await client.get(WRENTHAM_PARCELS + "/query", params={
        "f": "json", "where": f"ADDR_NUM = '{number}' AND TOWN_ID = 350 AND POLY_TYPE = 'FEE'",
        "outFields": "MAP_PAR_ID,LOC_ID,POLY_TYPE,TOWN_ID,ADDR_NUM,FULL_STR,SITE_ADDR,CITY",
        "outSR": 3857, "returnGeometry": "true", "resultRecordCount": 150,
    }, timeout=httpx.Timeout(8, connect=3))
    response.raise_for_status()
    data = response.json()
    features, sr = data.get("features"), data.get("spatialReference") or {}
    if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(features, list)
            or len(features) >= 150 or sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100}
            or any(not isinstance(f, dict) or not isinstance(f.get("attributes"), dict) for f in features)):
        return None
    matches = []
    for f in features:
        a = f["attributes"]
        if (a.get("ADDR_NUM") == number and a.get("TOWN_ID") == 350 and a.get("CITY") == "WRENTHAM"
                and a.get("POLY_TYPE") == "FEE" and requested_tokens
                and street_tokens(a.get("FULL_STR")) == requested_tokens
                and (site := str(a.get("SITE_ADDR") or "").split(maxsplit=1))
                and len(site) == 2 and site[0] == number and street_tokens(site[1]) == requested_tokens):
            matches.append(f)
    if len(matches) != 1:
        return None
    feature = matches[0]
    attrs = feature["attributes"]
    loc_id, parcel_id = attrs.get("LOC_ID"), attrs.get("MAP_PAR_ID")
    if (not re.fullmatch(r"[FM]_\d{6}_\d{6,7}", str(loc_id or ""))
            or not re.fullmatch(r"[A-Z]-\d{2}(?:_[0-9A-Z]+){3}", str(parcel_id or ""))
            or not isinstance(feature.get("geometry"), dict)
            or not isinstance(feature["geometry"].get("rings"), list)):
        return None
    try:
        geometry = esri_polygon(feature["geometry"])
    except (GEOSException, ValueError, TypeError):
        return None
    if geometry.is_empty or not geometry.is_valid:
        return None
    min_x, min_y, max_x, max_y = geometry.bounds
    if not all(math.isfinite(v) and abs(v) < 20037509 for v in geometry.bounds) or not all(
            41.99 < math.degrees(math.atan(math.sinh(y / 6378137))) < 42.13
            and -71.45 < math.degrees(x / 6378137) < -71.10
            for x, y in [(min_x, min_y), (max_x, max_y)]):
        return None
    point = geometry.representative_point()
    lat = math.degrees(math.atan(math.sinh(point.y / 6378137)))
    lon = math.degrees(point.x / 6378137)
    polygon = to_ground(geometry, lat)
    if not 100 < polygon.area <= 1_000_000_000:
        return None
    label = f"{attrs['SITE_ADDR'].strip().title()}, Wrentham, MA"
    parcel = {"parcel_number": parcel_id, "loc_id": loc_id, "assessor_site_address": label,
              "recorded_owners": [], "polygon_area_sqft_unrounded": polygon.area,
              "polygon_area_sqft_approx": round(polygon.area), "gis_area_sqft_approx": round(polygon.area),
              "area_source": "Wrentham municipal GIS polygon, approximate"}
    return parcel, polygon, label, lon, lat


async def somerville_parcel(client, address):
    """Match one parcel to an exact city GIS street address, without assuming tax ownership."""
    street_line = somerville_street(address)
    number = requested_house_number(street_line)
    if not number:
        return None
    street = street_line.split(maxsplit=1)[1]
    pairs = [("AddNum", "Street"), ("AddNum2", "Street2"), ("AddNum3", "Street3")]
    url = SOMERVILLE_PARCEL_ZONING
    params = {
        "f": "json", "where": " OR ".join(f"{field} = '{number}'" for field, _ in pairs),
        "outFields": "MBL,PolyType,AddNum,Street,AddNum2,Street2,AddNum3,Street3",
        "outSR": 3857, "returnGeometry": "true", "resultRecordCount": 250,
    }
    response = await client.get(url + "/query", params=params, timeout=httpx.Timeout(10, connect=4))
    response.raise_for_status()
    data = response.json()
    if data.get("error") or data.get("exceededTransferLimit") or not isinstance(data.get("features"), list):
        return None
    matches = {}
    for feature in data["features"]:
        attrs = feature.get("attributes") or {}
        parcel_id = attrs.get("MBL")
        if attrs.get("PolyType") != "PARCEL" or not parcel_id:
            continue
        for house_field, street_field in pairs:
            if str(attrs.get(house_field)).strip().upper() != number or not same_street(attrs.get(street_field), street):
                continue
            geometry = esri_polygon(feature.get("geometry"))
            if not geometry.is_empty:
                matches.setdefault(parcel_id, (attrs[street_field], []))[1].append(geometry)
            break
    if len(matches) != 1:
        return None
    parcel_id, (street, geometries) = next(iter(matches.items()))
    geometry = unary_union(geometries)
    point = geometry.representative_point()
    lat = math.degrees(math.atan(math.sinh(point.y / 6378137)))
    lon = math.degrees(point.x / 6378137)
    polygon = to_ground(geometry, lat)
    area = round(polygon.area)
    parcel = {"parcel_number": parcel_id, "assessor_site_address": f"{number} {street}, Somerville, MA",
              "gis_area_sqft_approx": area, "polygon_area_sqft_approx": area,
              "area_source": "Somerville municipal GIS polygon, approximate", "recorded_owners": []}
    return parcel, polygon, f"{number} {street}, Somerville, MA", lon, lat, url

async def somerville_exact_zoning_rows(client, parcel):
    """Read all City zoning pieces for this map/lot, never neighboring addresses."""
    parcel_id = parcel.get("parcel_number") if isinstance(parcel, dict) else None
    if not isinstance(parcel_id, str) or not _SOMERVILLE_MAP_LOT.fullmatch(parcel_id):
        return [], "City zoning requires an exact parcel identifier"
    try:
        resp = await client.get(SOMERVILLE_PARCEL_ZONING + "/query", params={
            "f": "json", "where": f"MBL = '{parcel_id}'", "outFields": _SOMERVILLE_ZONING_FIELDS,
            "outSR": 3857, "returnGeometry": "true", "resultRecordCount": 30,
        }, timeout=httpx.Timeout(10, connect=4))
        resp.raise_for_status()
        body = resp.json()
        rows, sr = body.get("features"), body.get("spatialReference") or {}
        if (body.get("error") or body.get("exceededTransferLimit") or not isinstance(rows, list) or len(rows) >= 30
                or (rows and sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100, 102113})):
            raise ValueError("Incomplete exact City zoning response")
        labels = set()
        for row in rows:
            attrs = row["attributes"]
            if (attrs.get("MBL") != parcel_id or attrs.get("PolyType") != "PARCEL"
                    or not isinstance(attrs.get("ZONECODE"), str) or not attrs["ZONECODE"].strip()
                    or not (row.get("geometry") or {}).get("rings")):
                raise ValueError("Invalid exact City zoning row")
            labels.add(attrs["ZONECODE"])
        if len(labels) > 1:
            return [], "City map lists multiple zoning districts for this parcel; single district withheld"
        return rows, None
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError):
        return [], "City parcel zoning source unavailable or response incomplete"


async def belmont_exact_zoning_rows(client, geometry, parcel):
    """A municipal parcel join, independently keyed to the address-verified parcel."""
    loc, lot = parcel.get("loc_id"), parcel.get("parcel_number")
    if (not re.fullmatch(r"[FM]_\d{6}_\d{7}", str(loc or ""))
            or not re.fullmatch(r"\d{1,3}-\d{1,5}(?:-[0-9A-Z]{1,5})?", str(lot or ""))):
        return [], "Town zoning flag requires exact LOC_ID and map lot"
    rows, error = await fetch_layer(client, BELMONT + "/10", geometry,
        "loc_id,map_par_id,poly_type,zoning", False,
        where=f"loc_id = '{loc}' AND map_par_id = '{lot}' AND poly_type = 'FEE'", timeout=8)
    if error:
        return [], error
    if len(rows) != 1:
        return [], "No unique Town zoning flag matches the verified parcel"
    a = rows[0]["attributes"]
    if (a.get("loc_id"), a.get("map_par_id"), a.get("poly_type")) != (loc, lot, "FEE"):
        return [], "Town zoning flag did not verify both parcel identifiers"
    if a.get("zoning") not in BELMONT_BASE_CODES:
        return [], "Town parcel flag does not identify a reviewed base district"
    return rows, None


def lowell_adopted_map_change(parcel):
    """Keep exact municipal amendment evidence independent of map geometry and district."""
    loc = parcel.get("loc_id")
    if not isinstance(loc, str) or loc not in _LOWELL_AMENDMENTS or parcel.get("parcel_number") != loc:
        return None
    address, district, item, ordinance, vote = _LOWELL_AMENDMENTS[loc]
    segment = str(parcel.get("assessor_site_address") or "").split(",", 1)[0].strip()
    if street_tokens(segment) != street_tokens(address):
        return None
    return {"adopted_district": district, "adoption_date": "2025-08-12", "council_item": item,
            "ordinance_url": ordinance, "council_vote_url": vote, "map_url": LOWELL + "/7"}


async def plymouth_lookup(client, selected, latitude, parcel):
    town = plymouth_zoning
    report = {"coverage":coverage("PLYMOUTH"),"zoning":None,"constraints":[],"review":None,
              "plymouth_map":town.empty_review(),"status":"Exact Plymouth Town parcel or map unavailable"}
    if not (ids := town.parcel_ids(parcel)):
        return report
    lot,_=ids
    try:
        response=await client.get(town.PARCEL+"/query",params={
            "f":"json","where":f"parcels_polygon_MAP_PAR_ID = '{lot}'","outSR":3857,"returnGeometry":"true",
            "outFields":"parcels_polygon_MAP_PAR_ID,parcels_polygon_POLY_TYPE,CAMA_Street,CAMA_StreetName,CAMA_CondoUnit",
        },timeout=httpx.Timeout(9,connect=4))
        response.raise_for_status()
        data=response.json()
        rows,sr=data.get("features"),data.get("spatialReference") or {}
        if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(rows,list)
                or len(rows)!=1 or sr.get("latestWkid",sr.get("wkid")) not in {3857,102100}):
            return report
        attrs=rows[0]["attributes"]
        if not town.town_match(attrs,parcel):
            return report
        local=to_ground(esri_polygon(rows[0]["geometry"]),latitude)
        if not (selected.is_valid and selected.area>0 and local.is_valid and local.area>0
                and local.intersection(selected).area>=.98*max(local.area,selected.area)):
            report["status"]="Plymouth and MassGIS fee parcel boundaries do not reconcile"
            return report
        factor=3.280839895*math.cos(math.radians(latitude))
        envelope=",".join(f"{v/factor:.3f}" for v in selected.buffer(2).bounds)
        async def query(url,field):
            features,error=await fetch_layer(client,url,envelope,f"{field},OBJECTID" if field else "OBJECTID",timeout=10,
                                             envelope=True,require_3857=True,server_limit=False)
            if error or any(not f.get("geometry",{}).get("rings") for f in features):
                return None
            try:
                return await asyncio.to_thread(overlap_features,features,selected,latitude,
                                               local_rings_only=True,repair_ring=True)
            except (GEOSException,ValueError,TypeError,KeyError,AttributeError):
                return None
        base,*checks=await asyncio.gather(query(town.SOURCE,"CODE"),
            *(query(url,"SubDistrict_Name" if key=="smart_growth_subdistricts" else None)
              for key,(url,_,_) in town.LAYERS.items()))
        mapped=town.map_review(base,dict(zip(town.LAYERS,checks)),selected)
    except (httpx.HTTPError,GEOSException,ValueError,TypeError,KeyError,AttributeError):
        return report
    report["plymouth_map"]=mapped
    if district := mapped["district"]:
        report["status"]="Exact parcel matched a dated Plymouth Town base map"
        report["zoning"]={"district":district,"source_url":town.SOURCE,"map_feed":"historical_town_polygon",
            "source_checked_at":datetime.now(timezone.utc).isoformat(),"source_updated_at":town.MAP_DATE,
            "historical_reference":True,"match_method":"At least 98% selected-parcel polygon coverage",
            "current_amendments_verified":False,
            "regulatory_links":[{"name":"Plymouth zoning bylaw","url":town.CODE},{"name":"Town Inspectional map","url":town.MAP}],
            "snapshot_note":"October 2023 GIS reference only. Current base rules, later map amendments and legal capacity are not verified."}
    elif mapped["state"]=="split_or_unmatched":
        report["status"]="A unique district could not be established from the dated Plymouth Town polygons"
    return report


async def barnstable_lookup(client, selected, latitude, parcel):
    town = barnstable_zoning
    report = {"coverage":coverage("BARNSTABLE"),"zoning":None,"constraints":[],"review":None,
              "barnstable_map":town.empty_review(),"status":"Exact Barnstable Town parcel or map unavailable"}
    if not (ids := town.parcel_ids(parcel)):
        return report
    _,loc=ids
    try:
        response=await client.get(town.PARCEL+"/query",params={
            "f":"json","where":f"LOC_ID = '{loc}'","outSR":3857,"returnGeometry":"true",
            "outFields":"LOC_ID,MAPPAR,PARCEL_ID,SITE_ADDR,ADDR_NUM,GIS_VILLAGE,GIS_ZONING,GIS_ZONING_SPLIT",
        },timeout=httpx.Timeout(9,connect=4))
        response.raise_for_status()
        data=response.json()
        rows,sr=data.get("features"),data.get("spatialReference") or {}
        if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(rows,list)
                or len(rows)!=1 or sr.get("latestWkid",sr.get("wkid")) not in {3857,102100}):
            return report
        attrs=rows[0]["attributes"]
        if not town.town_match(attrs,parcel):
            return report
        local=to_ground(esri_polygon(rows[0]["geometry"]),latitude)
        if not (selected.is_valid and selected.area>0 and local.is_valid and local.area>0
                and local.intersection(selected).area>=.98*max(local.area,selected.area)):
            report["status"]="Barnstable and MassGIS fee parcel boundaries do not reconcile"
            return report
        factor=3.280839895*math.cos(math.radians(latitude))
        envelope=",".join(f"{v/factor:.3f}" for v in selected.buffer(2).bounds)
        async def query(url,field):
            features,error=await fetch_layer(client,url,envelope,f"{field},OBJECTID",timeout=10,
                                             envelope=True,require_3857=True,server_limit=False)
            if error or any(not f.get("geometry",{}).get("rings") for f in features):
                return None
            try:
                return await asyncio.to_thread(overlap_features,features,selected,latitude,
                                               local_rings_only=True,repair_ring=True)
            except (GEOSException,ValueError,TypeError,KeyError,AttributeError):
                return None
        base,*checks=await asyncio.gather(query(town.SOURCE,"ZONING_DISTRICT"),
            *(query(url,field) for url,field,_,_ in town.LAYERS.values()))
        mapped=town.map_review(base,dict(zip(town.LAYERS,checks)),selected,attrs)
    except (httpx.HTTPError,GEOSException,ValueError,TypeError,KeyError,AttributeError):
        return report
    report["barnstable_map"]=mapped
    if district := mapped["district"]:
        report["status"]="Barnstable Town zoning polygon and parcel flag agree"
        report["zoning"]={"district":district,"source_url":town.SOURCE,"map_feed":"town_base_polygon",
            "source_checked_at":datetime.now(timezone.utc).isoformat(),
            "match_method":"At least 98% selected-parcel polygon coverage","current_amendments_verified":False,
            "regulatory_links":[{"name":"Barnstable code","url":town.CODE},{"name":"Published May 2026 Town map","url":town.MAP}],
            "snapshot_note":"Town polygon and parcel flag agree. Later amendments and project-specific rules remain separate."}
    elif mapped["state"]=="flag_conflict":
        report["status"]="Barnstable Town zoning polygon and parcel field disagree; base withheld"
    elif mapped["state"]=="split_or_unmatched":
        report["status"]="A unique base district could not be established from Barnstable Town polygons"
    return report


async def norwood_lookup(client, selected, latitude, parcel):
    """Cross-check the official civic record and both Town fee-geometry sources."""
    town = norwood_zoning
    report = {"coverage": coverage("NORWOOD"), "zoning": None, "constraints": [], "review": None,
              "norwood_map": town.empty_review(), "status": "Exact Norwood Town parcel or map unavailable"}
    if not (ids := town.parcel_ids(parcel)):
        return report
    lot, loc = ids

    async def row(url, where, fields):
        response = await client.get(url + "/query", params={
            "f": "json", "where": where, "outFields": fields, "returnGeometry": "true", "outSR": 3857,
        }, timeout=httpx.Timeout(9, connect=4))
        response.raise_for_status()
        data = response.json()
        rows, sr = data.get("features"), data.get("spatialReference") or {}
        if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(rows, list)
                or len(rows) != 1 or sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100}):
            return None
        return rows[0]

    try:
        fee_row, address_row = await asyncio.gather(
            row(town.PARCEL, f"MA_Loc_ID = '{loc}' AND Type = 'PARCEL'",
                "MA_Map_Par_ID,MA_Loc_ID,Full_Num,Parcel_Num,Type"),
            row(town.ADDRESS, f"GisFullNumber = '{loc}'", "PropertyAddress,GisFullNumber,ParcelNumber"),
        )
        if fee_row is None or address_row is None:
            return report
        f,a = fee_row["attributes"],address_row["attributes"]
        parcel_label = f.get("Parcel_Num")
        if ((f.get("MA_Loc_ID"),f.get("Full_Num"),f.get("Type"),a.get("GisFullNumber")) != (loc,loc,"PARCEL",loc)
                or town.town_id(f.get("MA_Map_Par_ID")) != lot or not parcel_label
                or a.get("ParcelNumber") != parcel_label
                or not town.same_civic(a.get("PropertyAddress"),parcel.get("assessor_site_address"))):
            return report
        if not selected.is_valid or selected.area <= 0:
            return report
        for r in (fee_row,address_row):
            town_geom = to_ground(esri_polygon(r["geometry"]),latitude)
            if not (town_geom.is_valid and town_geom.area > 0
                    and town_geom.intersection(selected).area >= .98 * max(town_geom.area,selected.area)):
                report["status"] = "Norwood and MassGIS fee parcel boundaries do not reconcile"
                return report
        factor = 3.280839895 * math.cos(math.radians(latitude))
        envelope = ",".join(f"{v / factor:.3f}" for v in selected.buffer(2).bounds)
        features,error = await fetch_layer(client,town.SOURCE,envelope,"Name,Type,OBJECTID",timeout=9,
                                           envelope=True,require_3857=True)
        rows = None if error or any(not f.get("geometry",{}).get("rings") for f in features) else await asyncio.to_thread(
            overlap_features,features,selected,latitude,local_rings_only=True,repair_ring=True)
        mapped = town.map_review(rows,selected)
    except (httpx.HTTPError,GEOSException,ValueError,TypeError,KeyError,AttributeError):
        return report
    report["norwood_map"] = mapped
    if district := mapped["district"]:
        report["status"] = "Norwood Town base zoning polygon matches the selected parcel"
        report["zoning"] = {"district":district,"source_url":town.SOURCE,
            "source_checked_at":datetime.now(timezone.utc).isoformat(),
            "match_method":"At least 98% selected-parcel polygon coverage", "map_feed":"town_base_polygon",
            "current_amendments_verified":False,
            "regulatory_links":[{"name":"Norwood zoning districts","url":town.CODE}],
            "snapshot_note":"Town GIS topology shows a single base code. Adopted amendments and exact project rules remain separate."}
    elif mapped["state"] == "split_or_unmatched":
        report["status"] = "A unique base district could not be established from Norwood Town polygons"
    return report


async def canton_lookup(client, selected, latitude, parcel):
    """Read Town layers only after exact civic and symmetric State/Town parcel agreement."""
    town = canton_zoning
    report = {"coverage": coverage("CANTON"), "zoning": None, "constraints": [], "review": None,
              "canton_map": town.empty_review(), "status": "Exact Canton Town parcel or map unavailable"}
    if not (ids := town.parcel_ids(parcel)):
        return report
    lot, loc = ids
    try:
        response = await client.get(town.PARCEL + "/query", params={
            "f": "json", "where": f"LOC_ID = '{loc}' AND MAP_PAR_ID = '{lot}' AND POLY_TYPE = 'FEE'",
            "outFields": "LOC_ID,MAP_PAR_ID,POLY_TYPE,ADDRESS,Full_Num", "returnGeometry": "true", "outSR": 3857,
        }, timeout=httpx.Timeout(8, connect=3))
        response.raise_for_status()
        data = response.json()
        rows, sr = data.get("features"), data.get("spatialReference") or {}
        if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(rows, list)
                or len(rows) != 1 or sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100}):
            return report
        attrs = rows[0]["attributes"]
        if ((attrs.get("LOC_ID"), attrs.get("MAP_PAR_ID"), attrs.get("POLY_TYPE"), attrs.get("Full_Num")) != (loc, lot, "FEE", loc)
                or not town.same_civic(attrs.get("ADDRESS"), parcel.get("assessor_site_address"))):
            return report
        local = to_ground(esri_polygon(rows[0]["geometry"]), latitude)
        if not (selected.is_valid and selected.area > 0 and local.is_valid and local.area > 0
                and local.intersection(selected).area >= .98 * max(local.area, selected.area)):
            report["status"] = "Canton and MassGIS fee parcel boundaries do not reconcile"
            return report
        factor = 3.280839895 * math.cos(math.radians(latitude))
        envelope = ",".join(f"{v / factor:.3f}" for v in selected.buffer(2).bounds)

        async def query(url, field):
            features, error = await fetch_layer(client, url, envelope, f"{field},OBJECTID", timeout=9,
                                                envelope=True, require_3857=True, server_limit=False)
            if error or any(not r.get("geometry", {}).get("rings") for r in features):
                return None
            try:
                return await asyncio.to_thread(overlap_features, features, selected, latitude,
                                               local_rings_only=True, repair_ring=True)
            except (GEOSException, ValueError, TypeError, AttributeError):
                return None

        base, overlay = await asyncio.gather(query(town.SOURCE, "ZONE_"), query(town.OVERLAY, "OVERLAY_ZONE"))
        mapped = town.map_review(base, overlay, selected)
    except (httpx.HTTPError, GEOSException, ValueError, TypeError, KeyError, AttributeError):
        return report
    report["canton_map"] = mapped
    if district := mapped["district"]:
        report["status"] = "Canton Town base zoning polygon matches the selected parcel"
        report["zoning"] = {"district": district, "source_url": town.SOURCE,
            "source_checked_at": datetime.now(timezone.utc).isoformat(),
            "match_method": "At least 98% selected-parcel polygon coverage",
            "map_feed": "town_base_polygon", "current_amendments_verified": False,
            "regulatory_links": [{"name": "Canton printed zoning map (October 2026)", "url": town.MAP},
                                 {"name": "Canton zoning bylaw", "url": town.CODE}],
            "snapshot_note": "Town GIS checked against its separately published October 2026 map legend. Later amendments and project rules remain separate."}
    elif mapped["state"] == "split_or_unmatched":
        report["status"] = "A unique base district could not be established from Canton Town polygons"
    return report


async def braintree_lookup(client, selected, latitude, parcel):
    """City FEE geometry must independently corroborate the selected MassGIS parcel."""
    w = braintree_zoning
    report = {"coverage": coverage("BRAINTREE"), "zoning": None, "constraints": [], "review": None,
              "braintree_map": w.empty_review(), "status": "Exact Braintree Town parcel or map unavailable"}
    identity = w.parcel_ids(parcel)
    if not identity:
        return report
    lot, loc = identity
    civic = parcel.get("assessor_site_address")
    try:
        response = await client.get(w.PARCEL + "/query", params={
            "f": "json", "where": f"LOC_ID = '{loc}' AND MAP_PAR_ID = '{lot}' AND POLY_TYPE = 'FEE'",
            "outFields": "LOC_ID,MAP_PAR_ID,POLY_TYPE,SITE_ADDR,CITY", "returnGeometry": "true", "outSR": 3857,
        }, timeout=httpx.Timeout(7, connect=3))
        response.raise_for_status()
        data = response.json()
        rows, sr = data.get("features"), data.get("spatialReference") or {}
        if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(rows, list)
                or len(rows) != 1 or sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100}):
            return report
        a = rows[0]["attributes"]
        if not civic or (a.get("LOC_ID"), a.get("MAP_PAR_ID"), a.get("POLY_TYPE"), a.get("CITY")) != (loc, lot, "FEE", "BRAINTREE") or not w.same_civic(a.get("SITE_ADDR"), civic):
            return report
        local = to_ground(esri_polygon(rows[0]["geometry"]), latitude)
        if not (selected.is_valid and selected.area > 0 and local.is_valid and local.area > 0
                and local.intersection(selected).area >= .98 * max(local.area, selected.area)):
            report["status"] = "City and MassGIS fee parcel boundaries do not reconcile"
            return report
        scale = 3.280839895 * math.cos(math.radians(latitude))
        envelope = ",".join(f"{value / scale:.3f}" for value in selected.buffer(2).bounds)

        async def query(url, fields):
            features, error = await fetch_layer(client, url, envelope, fields, timeout=8,
                                                envelope=True, require_3857=True)
            if error or any(not r.get("geometry", {}).get("rings") for r in features):
                return None
            try:
                return await asyncio.to_thread(overlap_features, features, selected, latitude,
                                               local_rings_only=True, repair_ring=url == w.SOURCE)
            except (GEOSException, ValueError, TypeError, AttributeError):
                return None

        base, *overlays = await asyncio.gather(query(w.SOURCE, "LAYER,OBJECTID"),
            *(query(url, f"{field},OBJECTID" if field else "OBJECTID")
              for url, field, _, _ in w.LAYERS.values()))
        mapped = w.map_review(base, dict(zip(w.LAYERS, overlays)), selected)
    except (httpx.HTTPError, GEOSException, ValueError, TypeError, KeyError, AttributeError):
        return report
    report["braintree_map"] = mapped
    if district := mapped["district"]:
        report["status"] = "Braintree Town base zoning polygon matches the selected parcel"
        report["zoning"] = {"district": district, "source_url": w.SOURCE,
            "source_checked_at": datetime.now(timezone.utc).isoformat(),
            "match_method": "At least 98% selected-parcel polygon coverage",
            "map_feed": "city_base_and_separate_overlays", "current_amendments_verified": False,
            "regulatory_links": [{"name": "Braintree zoning ordinance", "url": w.CODE}],
            "snapshot_note": "Braintree Town GIS match. Later amendments and project-specific rules remain separate."}
    elif mapped["state"] == "split_or_unmatched":
        report["status"] = "A unique base district could not be established from Braintree Town polygons"
    return report


async def woburn_lookup(client, selected, latitude, parcel):
    """City FEE geometry must independently corroborate the selected MassGIS parcel."""
    w = woburn_zoning
    report = {"coverage": coverage("WOBURN"), "zoning": None, "constraints": [], "review": None,
              "woburn_map": w.empty_review(), "status": "Exact Woburn City parcel or map unavailable"}
    identity = w.parcel_ids(parcel)
    if not identity:
        return report
    lot, loc = identity
    civic = clean(parcel.get("assessor_site_address"))
    try:
        response = await client.get(w.PARCEL + "/query", params={
            "f": "json", "where": f"LOC_ID = '{loc}' AND MAP_PAR_ID = '{lot}' AND POLY_TYPE = 'FEE'",
            "outFields": "LOC_ID,MAP_PAR_ID,POLY_TYPE,SITE_ADDR,CITY", "returnGeometry": "true", "outSR": 3857,
        }, timeout=httpx.Timeout(7, connect=3))
        response.raise_for_status()
        data = response.json()
        rows, sr = data.get("features"), data.get("spatialReference") or {}
        if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(rows, list)
                or len(rows) != 1 or sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100}):
            return report
        a = rows[0]["attributes"]
        if not civic or (a.get("LOC_ID"), a.get("MAP_PAR_ID"), a.get("POLY_TYPE"), clean(a.get("SITE_ADDR")), a.get("CITY")) != (loc, lot, "FEE", civic, "WOBURN"):
            return report
        local = to_ground(esri_polygon(rows[0]["geometry"]), latitude)
        if not (selected.is_valid and selected.area > 0 and local.is_valid and local.area > 0
                and local.intersection(selected).area >= .98 * max(local.area, selected.area)):
            report["status"] = "City and MassGIS fee parcel boundaries do not reconcile"
            return report
        scale = 3.280839895 * math.cos(math.radians(latitude))
        envelope = ",".join(f"{value / scale:.3f}" for value in selected.buffer(2).bounds)

        async def query(url, fields):
            features, error = await fetch_layer(client, url, envelope, fields, timeout=8,
                                                envelope=True, require_3857=True)
            if error or any(not r.get("geometry", {}).get("rings") for r in features):
                return None
            try:
                return await asyncio.to_thread(overlap_features, features, selected, latitude,
                                               local_rings_only=True, repair_ring=url == w.SOURCE)
            except (GEOSException, ValueError, TypeError, AttributeError):
                return None

        base, overlays, ground = await asyncio.gather(
            query(w.SOURCE, "ZoningAnno,OBJECTID_1"), query(w.OVERLAY, "ZoningAnno,OBJECTID"),
            query(w.GROUND, "zone,OBJECTID"),
        )
        mapped = w.map_review(base, overlays, ground, selected)
    except (httpx.HTTPError, GEOSException, ValueError, TypeError, KeyError, AttributeError):
        return report
    report["woburn_map"] = mapped
    if district := mapped["district"]:
        report["status"] = "Woburn City base zoning polygon matches the selected parcel"
        report["zoning"] = {"district": district, "source_url": w.SOURCE,
            "source_checked_at": datetime.now(timezone.utc).isoformat(),
            "match_method": "At least 98% selected-parcel polygon coverage",
            "map_feed": "city_base_and_separate_overlays", "current_amendments_verified": False,
            "regulatory_links": [{"name": "Woburn zoning ordinance", "url": w.CODE}],
            "snapshot_note": "Woburn City GIS match. Later amendments and project-specific rules remain separate."}
    elif mapped["state"] == "split_or_unmatched":
        report["status"] = "A unique base district could not be established from Woburn City polygons"
    return report


async def fall_river_lookup(client, selected, latitude, parcel):
    """City FEE geometry must independently corroborate the selected MassGIS parcel."""
    f = fall_river_zoning
    report = {"coverage": coverage("FALL RIVER"), "zoning": None, "constraints": [], "review": None,
              "fall_river_map": f.empty_review(), "status": "Exact Fall River City parcel or map unavailable"}
    identity = f.parcel_ids(parcel)
    if not identity:
        return report
    lot, loc = identity
    civic = requested_house_number(parcel.get("assessor_site_address") or "")
    try:
        response = await client.get(f.PARCEL + "/query", params={
            "f": "json", "where": f"LOC_ID = '{loc}' AND MAP_PAR_ID = '{lot}' AND POLY_TYPE = 'FEE'",
            "outFields": "LOC_ID,MAP_PAR_ID,POLY_TYPE,ADDR_NUM", "returnGeometry": "true", "outSR": 3857,
        }, timeout=httpx.Timeout(7, connect=3))
        response.raise_for_status()
        data = response.json()
        rows, sr = data.get("features"), data.get("spatialReference") or {}
        if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(rows, list)
                or len(rows) != 1 or sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100}):
            return report
        a = rows[0]["attributes"]
        if not civic or (a.get("LOC_ID"), a.get("MAP_PAR_ID"), a.get("POLY_TYPE"), str(a.get("ADDR_NUM"))) != (loc, lot, "FEE", civic):
            return report
        local = to_ground(esri_polygon(rows[0]["geometry"]), latitude)
        if not (selected.is_valid and selected.area > 0 and local.is_valid and local.area > 0
                and local.intersection(selected).area >= .98 * max(local.area, selected.area)):
            report["status"] = "City and MassGIS fee parcel boundaries do not reconcile"
            return report
        scale = 3.280839895 * math.cos(math.radians(latitude))
        envelope = ",".join(f"{value / scale:.3f}" for value in selected.buffer(2).bounds)

        async def query(url, fields):
            features, error = await fetch_layer(client, url, envelope, fields, timeout=8,
                                                envelope=True, require_3857=True, server_limit=False)
            if error or any(not r.get("geometry", {}).get("rings") for r in features):
                return None
            try:
                return await asyncio.to_thread(overlap_features, features, selected, latitude,
                                               local_rings_only=True, repair_ring=url == f.SOURCE)
            except (GEOSException, ValueError, TypeError, AttributeError):
                return None

        base, overlays, incentives = await asyncio.gather(
            query(f.SOURCE, "Text_,OBJECTID"), query(f.OVERLAY, "RefName,OBJECTID"), query(f.INCENTIVE, "HD_ZONE,OBJECTID"),
        )
        mapped = f.map_review(base, overlays, incentives, selected)
    except (httpx.HTTPError, GEOSException, ValueError, TypeError, KeyError, AttributeError):
        return report
    report["fall_river_map"] = mapped
    if district := mapped["district"]:
        report["status"] = "Fall River City base zoning polygon matches the selected parcel"
        report["zoning"] = {"district": district, "source_url": f.SOURCE,
            "source_checked_at": datetime.now(timezone.utc).isoformat(),
            "match_method": "At least 98% selected-parcel polygon coverage",
            "map_feed": "city_base_and_separate_overlays", "current_amendments_verified": False,
            "regulatory_links": [{"name": "Fall River zoning ordinance", "url": f.CODE}],
            "snapshot_note": "Fall River City GIS match. Later amendments and project-specific rules remain separate."}
    elif mapped["state"] == "split_or_unmatched":
        report["status"] = "A unique base district could not be established from Fall River City polygons"
    return report


async def beverly_lookup(client, selected, latitude, parcel):
    """Reconcile City fee geometry and read independent base/overlay layers."""
    b = beverly_zoning
    report = {"coverage": coverage("BEVERLY"), "zoning": None, "constraints": [], "review": None,
              "beverly_map": b.empty_review(), "status": "Exact Beverly City parcel or zoning layer unavailable"}
    identity = b.parcel_ids(parcel)
    if not identity:
        return report
    lot, loc = identity
    try:
        params = {"f": "json", "where": f"TOWN_ID = 30 AND LOC_ID = '{loc}' AND MAP_PAR_ID = '{lot}' AND POLY_TYPE = 'FEE'",
                  "outFields": "LOC_ID,MAP_PAR_ID,POLY_TYPE,TOWN_ID,ASSESSOR_ADD", "returnGeometry": "true",
                  "outSR": 3857, "resultRecordCount": 3}
        response = await client.get(b.PARCEL + "/query", params=params, timeout=httpx.Timeout(7, connect=3))
        response.raise_for_status()
        data = response.json()
        rows, sr = data.get("features"), data.get("spatialReference") or {}
        if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(rows, list)
                or len(rows) != 1 or sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100}):
            return report
        a = rows[0]["attributes"]
        if (a.get("LOC_ID"), a.get("MAP_PAR_ID"), a.get("POLY_TYPE"), str(a.get("TOWN_ID"))) != (loc, lot, "FEE", "30"):
            return report
        if not b.same_civic(a.get("ASSESSOR_ADD"), parcel.get("assessor_site_address")):
            report["status"] = "City and MassGIS parcel address labels differ; City zoning withheld"
            return report
        local = to_ground(esri_polygon(rows[0]["geometry"]), latitude)
        if not (selected.is_valid and selected.area > 0 and local.is_valid and local.area > 0
                and local.intersection(selected).area >= .98 * max(local.area, selected.area)):
            report["status"] = "City and MassGIS fee parcel boundaries do not reconcile"
            return report
        scale = 3.280839895 * math.cos(math.radians(latitude))
        envelope = ",".join(f"{x / scale:.3f}" for x in local.buffer(2).bounds)
        async def query(url, fields, repair=False):
            features, error = await fetch_layer(client, url, envelope, fields, timeout=8, envelope=True, require_3857=True)
            if error or any(not f.get("geometry", {}).get("rings") for f in features):
                return None
            try:
                return await asyncio.to_thread(overlap_features, features, local, latitude,
                                               local_rings_only=True, repair_ring=repair)
            except (GEOSException, ValueError, TypeError, AttributeError):
                return None
        base, overlays = await asyncio.gather(query(b.SOURCE, "ZONE_,TYPE,OBJECTID", True),
                                             query(b.OVERLAY, "CATEGORY,NAME_SITE,CLASSIFICATION,OBJECTID"))
        mapped = b.map_review(base, overlays, local)
    except (httpx.HTTPError, GEOSException, ValueError, TypeError, KeyError, AttributeError):
        return report
    report["beverly_map"] = mapped
    if district := mapped["district"]:
        report["status"] = "Beverly City base zoning polygon matches the selected parcel"
        report["zoning"] = {"district": district, "source_url": b.SOURCE, "source_updated_at": b.UPDATED,
            "source_checked_at": datetime.now(timezone.utc).isoformat(),
            "match_method": "At least 98% selected-parcel polygon coverage", "map_feed": "city_base_and_separate_overlays",
            "current_amendments_verified": False, "regulatory_links": [{"name": "Beverly zoning ordinance", "url": b.CODE}],
            "snapshot_note": "Beverly City map data last edited August 2025; verify later amendments and project rules."}
    elif mapped["state"] == "split_or_unmatched":
        report["status"] = "A unique base district could not be established from Beverly City polygons"
    return report


async def marlborough_lookup(client, selected, latitude, parcel):
    """Confirm local map/lot geometry before intersecting the combined layer."""
    identity = marlborough_zoning.parcel_ids(parcel)
    unavailable = {"source_url": marlborough_zoning.SOURCE, "state": "unavailable",
                   "overlays": [], "district": None}
    report = {"coverage": coverage("MARLBOROUGH"), "zoning": None, "constraints": [], "review": None,
              "marlborough_map": unavailable, "status": "Exact City parcel or zoning layer unavailable"}
    if not identity:
        return report
    lot, loc = identity
    try:
        params = {"f": "json", "where": f"LOC_ID = '{loc}' AND MAP_PAR_ID = '{lot}' AND POLY_TYPE = 'FEE'",
                  "outFields": "LOC_ID,MAP_PAR_ID,POLY_TYPE,TOWN_ID", "returnGeometry": "true",
                  "outSR": 3857, "resultRecordCount": 3}
        response = await client.get(marlborough_zoning.PARCEL_SOURCE + "/query", params=params,
                                    timeout=httpx.Timeout(7, connect=3))
        response.raise_for_status()
        data = response.json()
        rows, sr = data.get("features"), data.get("spatialReference") or {}
        if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(rows, list)
                or len(rows) != 1 or sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100}):
            return report
        attr = rows[0]["attributes"]
        if (attr.get("LOC_ID"), attr.get("MAP_PAR_ID"), attr.get("POLY_TYPE"), str(attr.get("TOWN_ID"))) != (loc, lot, "FEE", "170"):
            return report
        local = to_ground(esri_polygon(rows[0].get("geometry")), latitude)
        if not (local.is_valid and local.area > 0 and selected.is_valid and selected.area > 0
                and local.intersection(selected).area >= .95 * max(local.area, selected.area)):
            report["status"] = "City parcel polygon does not reconcile with the verified parcel"
            return report
        geometry = esri_query_geometry(local, latitude)
        features, error = await fetch_layer(client, marlborough_zoning.SOURCE, geometry,
                                             fields="CODE,BASE_ZONE,ZONING_USE", timeout=8)
        if error:
            return report
        if any(not row.get("geometry", {}).get("rings") for row in features):
            return report
        matches = await asyncio.to_thread(overlap_features, features, local, latitude, local_rings_only=True)
        review = marlborough_zoning.map_review(matches, local)
    except (httpx.HTTPError, GEOSException, ValueError, TypeError, KeyError, AttributeError):
        return report
    report["marlborough_map"] = review
    district = review["district"]
    if district:
        report["status"] = "City combined zoning layer and selected parcel matched"
        report["zoning"] = {"district": district, "source_url": marlborough_zoning.SOURCE,
            "source_checked_at": datetime.now(timezone.utc).isoformat(), "source_updated_at": "2026-07-30",
            "match_method": "At least 98% selected-parcel polygon coverage", "map_feed": "city_combined_layer",
            "current_amendments_verified": False,
            "snapshot_note": "Marlborough combined map checked against the exact City parcel. Confirm later changes and overlays outside this layer.",
            "regulatory_links": [{"name": "Marlborough zoning ordinance", "url": marlborough_zoning.CITY_CODE}]}
    elif review["state"] == "base_attribute_conflict":
        report["status"] = "Conflicting or unknown base district labels in the City map"
    else:
        report["status"] = "A single base district is not established by the City map"
    return report


async def wellesley_lookup(client, selected, latitude, parcel):
    """Resolve the exact Town fee polygon, then measure separate base and overlay layers."""
    w = wellesley_zoning
    report = {"coverage": coverage("WELLESLEY"), "zoning": None, "constraints": [], "review": None,
              "status": "Exact Wellesley parcel or zoning layer unavailable"}
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    if parcel.get("type") != "FEE" or parcel.get("full_number") != lot or not w.parcel_ids(lot, loc):
        return report
    report["wellesley_map"] = w.map_review(None, None, selected)

    def civic_key(s):
        parts = str(s or "").strip().split(maxsplit=1)
        if len(parts) == 2 and re.fullmatch(r"[1-9][0-9]*[A-Z]?", parts[0], re.I):
            return parts[0].upper(), tuple(street_tokens(parts[1]))
        return None

    try:
        response = await client.get(w.PARCEL_SOURCE + "/query", params={
            "f": "json", "where": f"MapBlockLot = '{lot}' AND LocationID = '{loc}' AND PolyType = 'FEE'",
            "outFields": "MapBlockLot,LocationID,PolyType,PropertyAddress", "outSR": 3857,
            "returnGeometry": "true", "resultRecordCount": 3,
        }, timeout=httpx.Timeout(8, connect=3))
        response.raise_for_status()
        data = response.json()
        rows, sr = data.get("features"), data.get("spatialReference") or {}
        if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(rows, list)
                or len(rows) != 1 or sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100}):
            return report
        attr = rows[0]["attributes"]
        address_key = civic_key(parcel.get("assessor_site_address"))
        if ((attr.get("MapBlockLot"), attr.get("LocationID"), attr.get("PolyType")) != (lot, loc, "FEE")
                or not address_key or civic_key(attr.get("PropertyAddress")) != address_key):
            return report
        local = to_ground(esri_polygon(rows[0].get("geometry")), latitude)
        if not (local.is_valid and selected.is_valid and min(local.area, selected.area) > 0
                and local.intersection(selected).area >= .95 * max(local.area, selected.area)):
            report["status"] = "Town parcel polygon does not reconcile with the verified parcel"
            return report
        geometry = esri_query_geometry(local, latitude)
        layers = await asyncio.gather(
            fetch_layer(client, w.SOURCE, geometry, fields="ZoningCode", timeout=8, require_3857=True),
            fetch_layer(client, w.OVERLAY_SOURCE, geometry, fields="DISTRICT", timeout=8, require_3857=True),
        )

        def parse_layer(layer, field):
            try:
                features, error = layer
                if error or any(not row.get("geometry", {}).get("rings") for row in features):
                    return None
                # Use the explicit returned polygon, not the query's intersection flag.
                return [(row["attributes"].get(field), to_ground(esri_polygon(row["geometry"]), latitude))
                        for row in features]
            except (GEOSException, ValueError, TypeError, KeyError, AttributeError):
                return None

        review = w.map_review(parse_layer(layers[0], "ZoningCode"), parse_layer(layers[1], "DISTRICT"), local)
    except (httpx.HTTPError, GEOSException, ValueError, TypeError, KeyError, AttributeError):
        return report
    report["wellesley_map"] = review
    if district := review["district"]:
        report["status"] = "Town base map and selected Town parcel matched"
        report["zoning"] = {"district": district, "source_url": w.SOURCE,
            "source_checked_at": datetime.now(timezone.utc).isoformat(), "source_updated_at": w.MAP_EDIT_DATE,
            "match_method": "At least 98% selected-parcel polygon coverage", "map_feed": "town_base_polygon",
            "current_amendments_verified": False,
            "snapshot_note": "Wellesley Town base map matched the selected parcel. Check later changes and project-specific rules.",
            "regulatory_links": [{"name": "Wellesley zoning bylaw", "url": w.CODE}]}
    else:
        report["status"] = "A single Wellesley base district is unavailable or not established by the Town map"
    return report


async def danvers_lookup(client, lot, latitude, parcel):
    town = danvers_zoning
    result = {"coverage": coverage("DANVERS"), "zoning": None, "constraints": [], "review": None,
              "status": "Danvers current base and local overlays unverified"}
    if not town.exact_fee(parcel) or not lot.is_valid or lot.is_empty or not lot.area > 0:
        return result
    factor = 3.280839895 * math.cos(math.radians(latitude))
    envelope = ",".join(f"{v/factor:.3f}" for v in lot.buffer(1).bounds)
    async def query(url, fields, where):
        rows, error = await fetch_layer(client, url, envelope, fields, where=where,
            timeout=9, envelope=True, require_3857=True, server_limit=False)
        if error or any(not f.get("geometry", {}).get("rings") for f in rows):
            return None
        try:
            return await asyncio.to_thread(overlap_features, rows, lot, latitude, local_rings_only=True)
        except (GEOSException, ValueError, TypeError, KeyError, AttributeError):
            return None
    base, flood = await asyncio.gather(query(town.BASE, "TYPE,DESCRIPT", "OBJECTID > 0"),
                                       query(town.FLOOD, "FLD_ZONE,SFHA_TF", "FID >= 0"))
    mapped = town.conventional(base, lot)
    result["danvers_map"] = {**mapped, "source_url": town.BASE, "flood": town.flood_layer(flood, lot)}
    return result


async def burlington_lookup(client, lot, latitude, parcel):
    town = burlington_zoning
    result = {"coverage":coverage("BURLINGTON"),"zoning":None,"constraints":[],"review":None,
              "status":"No unique Burlington Town base zoning polygon verified"}
    if not town.exact_fee(parcel) or not lot.is_valid or lot.is_empty or lot.area<=0:
        return result
    factor=3.280839895*math.cos(math.radians(latitude))
    envelope=",".join(f"{v/factor:.3f}" for v in lot.buffer(1).bounds)

    async def query(url,fields):
        rows,error=await fetch_layer(client,url,envelope,fields,timeout=8,envelope=True,
                                     require_3857=True,server_limit=False)
        if error or any(not f.get("geometry",{}).get("rings") for f in rows):
            return None
        try:
            return await asyncio.to_thread(overlap_features,rows,lot,latitude,local_rings_only=True)
        except (GEOSException,ValueError,TypeError,KeyError,AttributeError):
            return None

    base,*overlay=await asyncio.gather(query(town.SOURCE,"OBJECTID,zoning,Zoning_Des,PDName,pdNumb"),
        *(query(url,"OBJECTID,ZONEDESC,MAP_PAR_ID,LOC_ID") for _,url,_ in town.LAYERS.values()))
    view=town.map_review(base,dict(zip(town.LAYERS,overlay)),lot,parcel)
    result["burlington_map"]=view
    if district:=view["district"]:
        result["status"]="Burlington Town base polygon snapshot matched"
        result["zoning"]={"district":district,"source_url":town.SOURCE,"map_feed":"town_base_polygon",
            "source_updated_at":"2026-10-05","match_method":"At least 98% selected-parcel polygon coverage",
            "current_amendments_verified":False,
            "snapshot_note":"Town GIS layer edit date only; current legal effect and later amendments are not established."}
    elif view["state"]=="source_conflict":
        result["status"]="Town map and parcel-specific rezoning record need reconciliation"
    return result


async def salem_lookup(client, lot, latitude, parcel):
    city = salem_zoning
    result = {"coverage": coverage("SALEM"), "zoning": None, "constraints": [], "review": None,
              "status": "No unique Salem City base polygon verified"}
    if not city.exact_fee(parcel) or not lot.is_valid or lot.is_empty or not lot.area > 0:
        return result
    factor=3.280839895*math.cos(math.radians(latitude))
    envelope=",".join(f"{v/factor:.3f}" for v in lot.buffer(1).bounds)
    async def query(url, fields):
        rows,error=await fetch_layer(client,url,envelope,fields,timeout=9,envelope=True,require_3857=True)
        if error or any(not f.get("geometry",{}).get("rings") for f in rows):
            return None
        try:
            # The City C-ROD FID 1 shore ring self-touches without changing
            # area. Do not enable repairs for other City layers or features.
            repair = url == city.LAYERS["coastal"][1] and len(rows) == 1 and rows[0]["attributes"].get("FID") == 1
            return await asyncio.to_thread(overlap_features,rows,lot,latitude,local_rings_only=True,repair_ring=repair)
        except (GEOSException,ValueError,TypeError,KeyError,AttributeError):
            return None
    base,*layers=await asyncio.gather(query(city.SOURCE,"ZONE_CODE"),
                                     *(query(url,field) for _,url,field,_,_ in city.LAYERS.values()))
    mapped=city.map_review(base,dict(zip(city.LAYERS,layers)),lot)
    result["salem_map"]=mapped
    if district:=mapped["district"]:
        result["status"]="Salem City base polygon snapshot matched"
        result["zoning"]={"district":district,"source_url":city.SOURCE,"map_feed":"city_arcgis",
            "source_updated_at":"2024-07-25","match_method":"At least 98% selected-parcel polygon coverage",
            "current_amendments_verified":False,
            "snapshot_note":"City base polygon snapshot edited July 2024. Later amendments and project-specific eligibility remain separate.",
            "regulatory_links":[{"name":"Salem zoning ordinance","url":city.CODE}]}
    return result


async def mvpc_lookup(client, city, parcel, latitude, identity):
    result = {"coverage": coverage(city), "zoning": None, "constraints": [], "review": None,
              "status": "Dated regional zoning is unavailable or not uniquely matched"}
    if not mvpc_zoning.exact_fee(city, identity) or not parcel.is_valid or parcel.is_empty or not 0 < parcel.area:
        return result
    factor = 3.280839895 * math.cos(math.radians(latitude))
    envelope = ",".join(f"{x / factor:.3f}" for x in parcel.buffer(1).bounds)
    where = f"(UPPER(TOWN) = '{city}' OR TOWNNUM = {mvpc_zoning.TOWNS[city]})"
    base, overlay = await asyncio.gather(
        fetch_layer(client, mvpc_zoning.BASE, envelope, "OBJECTID,TOWN,TOWNNUM,TOWNZONE,ZONE_NAME,CURR_AS_OF",
                    where=where, timeout=8, envelope=True, require_3857=True, server_limit=False),
        fetch_layer(client, mvpc_zoning.OVERLAYS, envelope, "TOWN,TOWNNUM,OVCODE",
                    where=where, timeout=8, envelope=True, require_3857=True, server_limit=False))
    bounds = tuple(x / factor for x in parcel.buffer(1).bounds)
    def ground(raw, attrs):
        repair = (city, attrs.get("OBJECTID"), attrs.get("TOWNZONE")) in mvpc_zoning.BASE_RING_REPAIR
        return to_ground(esri_polygon(raw, repair_ring=repair, bounds=bounds), latitude)
    result["mvpc_layer"] = mvpc_zoning.overlay_layer(city, parcel, overlay[0], ground, unavailable=bool(overlay[1]))
    if not base[1]:
        try:
            result["zoning"] = mvpc_zoning.base_match(city, parcel, base[0], ground)
        except (GEOSException, TypeError, ValueError, KeyError, AttributeError):
            pass
    if result["zoning"]:
        result["status"] = "Dated regional base-map match; current zoning unverified"
    return result


async def lookup(client, city, parcel_geometry, latitude, parcel):
    city = str(city).upper()
    if parcel_geometry is None or city not in LOCAL_CONNECTORS:
        return {"coverage": coverage(city), "zoning": None, "constraints": [], "review": None}
    if city == "IPSWICH":
        r = {"coverage": coverage(city), "zoning": None, "constraints": [], "review": None,
             "status": "Current Ipswich base zoning unverified"}
        if ipswich_zoning.exact_fee(parcel):
            try:
                r["ipswich_coastal"] = await ipswich_zoning.coastal_screen(
                    client, parcel_geometry, latitude, fetch_layer, esri_polygon)
            except (httpx.HTTPError, GEOSException, ValueError, TypeError, KeyError):
                r["ipswich_coastal"] = ipswich_zoning.unavailable_coastal(esri_polygon)
        return r
    if city == "NAHANT":
        r = {"coverage": coverage(city), "zoning": None, "constraints": [], "review": None,
             "status": "Current Nahant base zoning unverified"}
        if nahant_zoning.exact_fee(parcel):
            try:
                r["nahant_coastal"] = await nahant_zoning.coastal_screen(
                    client, parcel_geometry, latitude, fetch_layer, esri_polygon)
            except (httpx.HTTPError, GEOSException, ValueError, TypeError, KeyError):
                r["nahant_coastal"] = nahant_zoning.flood_result(None, [], True, esri_polygon)
        return r
    if city == "MIDDLETON":
        r = {"coverage": coverage(city), "zoning": None, "constraints": [], "review": None,
             "status": "Current Middleton base zoning unverified"}
        if middleton_zoning.exact_fee(parcel):
            try:
                r["middleton_map"] = await middleton_zoning.screen(
                    client, parcel_geometry, latitude, fetch_layer, esri_polygon)
            except (OSError, GEOSException, ValueError, TypeError, KeyError):
                pass
        return r
    if city == "SWAMPSCOTT":
        r = {"coverage": coverage(city), "zoning": None, "constraints": [], "review": None,
             "status": "No unique Town Planning Board base district verified"}
        if swampscott_zoning.exact_fee(parcel):
            try:
                local=await asyncio.to_thread(swampscott_zoning.screen, parcel_geometry, latitude)
            except (OSError, GEOSException, ValueError, TypeError, KeyError):
                return r
            r["swampscott_map"] = local
            if district:=local["district"]:
                r["zoning"] = {"district":district,"source_url":swampscott_zoning.SOURCE,
                               "map_feed":"town_planning_snapshot","source_updated_at":swampscott_zoning.SNAPSHOT,
                               "match_method":"At least 98% selected-parcel polygon coverage",
                               "snapshot_note":"Town Planning Board GIS snapshot; later changes and adopted boundaries not confirmed."}
        return r
    if city == "LYNNFIELD":
        r = {"coverage": coverage(city), "zoning": None, "constraints": [], "review": None,
             "status": "Current Lynnfield base district unverified"}
        if lynnfield_zoning.exact_fee(parcel):
            try:
                r["lynnfield_map"] = await asyncio.to_thread(lynnfield_zoning.screen, parcel_geometry, latitude)
            except (OSError, GEOSException, ValueError, TypeError, KeyError):
                pass
        return r
    if city == "LYNN":
        r = {"coverage": coverage(city), "zoning": None, "constraints": [], "review": None,
             "status": "City zoning parcel identity or geometry unverified"}
        if lynn_zoning.exact_fee(parcel):
            try:
                detail = await lynn_zoning.screen(client, parcel_geometry, latitude, parcel, esri_polygon)
            except (OSError, GEOSException, ValueError, TypeError, KeyError):
                return r
            r["lynn_map"] = detail
            if district := detail["district"]:
                r["zoning"] = {"district": district, "source_url": lynn_zoning.SOURCE,
                               "map_feed": "city_exact_parcel", "source_updated_at": lynn_zoning.VINTAGE,
                               "match_method": "At least 98% selected-parcel polygon coverage",
                               "snapshot_note": "City December 2025 map; later adopted amendments and design approval not verified."}
                r["status"] = "City zoning parcel matched"
        return r
    if city == "SAUGUS":
        r = {"coverage": coverage(city), "zoning": None, "constraints": [], "review": None,
             "status": "No unique Town zoning polygon supported"}
        if saugus_zoning.exact_fee(parcel):
            try:
                r["saugus_map"] = await asyncio.to_thread(saugus_zoning.screen, parcel_geometry, latitude)
            except (OSError, GEOSException, ValueError, TypeError, KeyError):
                return r
            if district := r["saugus_map"]["district"]:
                r["zoning"] = {"district": district, "source_url": saugus_zoning.SOURCE,
                               "map_feed": "town_axisgis_snapshot", "source_updated_at": saugus_zoning.VINTAGE,
                               "match_method": "At least 98% selected-parcel polygon coverage",
                               "snapshot_note": "Town GIS snapshot; adopted boundaries, later amendments and project approval are not established."}
        return r
    if city == "MELROSE":
        r = {"coverage": coverage(city), "zoning": None, "constraints": [], "review": None,
             "status": "Current Melrose base district unverified"}
        if melrose_zoning.exact_fee(parcel):
            try:
                r["melrose_map"] = await asyncio.to_thread(
                    melrose_zoning.screen, parcel_geometry, 3.280839895 * math.cos(math.radians(latitude)))
            except (OSError, GEOSException, ValueError, TypeError, KeyError):
                return r
            if district := r["melrose_map"]["district"]:
                r["zoning"] = {"district": district, "source_url": melrose_zoning.MAP,
                               "map_feed": "historical_city_polygon", "historical_reference": True,
                               "current_amendments_verified": False,
                               "match_method": "At least 98% selected-parcel polygon coverage",
                               "snapshot_note": "Older City GIS geography, not verified current zoning."}
        return r
    if city == "WAKEFIELD":
        w=wakefield_zoning
        r={"coverage":coverage(city),"zoning":None,"constraints":[],"review":None,
           "status":"Current Wakefield base district unverified"}
        if w.exact_fee(parcel):
            try:
                r["wakefield_map"]=await asyncio.to_thread(w.screen,parcel_geometry,
                    3.280839895*math.cos(math.radians(latitude)))
            except (OSError,GEOSException,ValueError,TypeError,KeyError):
                return r
            if district:=r["wakefield_map"]["district"]:
                r["zoning"]={"district":district,"source_url":w.MAP,"source_updated_at":"2022-05-16",
                    "map_feed":"historical_town_polygon","historical_reference":True,
                    "current_amendments_verified":False,"match_method":"At least 98% selected-parcel polygon coverage",
                    "snapshot_note":"Wakefield's dated Town exhibit only; verify local boundaries and later amendments."}
        return r
    if city == "WALTHAM":
        w = waltham_zoning
        r = {"coverage":coverage(city),"zoning":None,"constraints":[],"review":None,
             "status":"A unique current Waltham City zoning district is not verified"}
        if w.exact_fee(parcel):
            try:
                r["waltham_map"] = await asyncio.to_thread(w.screen, parcel_geometry,
                    3.280839895*math.cos(math.radians(latitude)))
            except (OSError, GEOSException, ValueError, TypeError, KeyError):
                return r
            if district := r["waltham_map"]["district"]:
                r["zoning"] = {"district":district, "source_url":w.MAP, "source_updated_at":w.MAP_DATE,
                    "map_feed":"historical_city_polygon", "historical_reference":True,
                    "current_amendments_verified":False, "match_method":"At least 98% selected-parcel coverage",
                    "snapshot_note":"Dated Waltham City reference only. Current base zoning, active overlays and local amendments remain unverified."}
        return r
    if city == "BURLINGTON":
        return await burlington_lookup(client, parcel_geometry, latitude, parcel)
    if city == "DANVERS":
        return await danvers_lookup(client, parcel_geometry, latitude, parcel)
    if city == "SALEM":
        return await salem_lookup(client, parcel_geometry, latitude, parcel)
    if city in mvpc_zoning.TOWNS:
        return await mvpc_lookup(client, city, parcel_geometry, latitude, parcel)
    if city == "WEYMOUTH":
        zone, status, layers = await asyncio.to_thread(weymouth_zoning.lookup_reference, parcel_geometry, latitude, parcel)
        return {"zoning": zone, "status": status, "constraints": [], "review": None, "weymouth_layers": layers}
    if city == "DARTMOUTH":
        zone, status, layers = await asyncio.to_thread(dartmouth_zoning.lookup_reference, parcel_geometry, latitude, parcel)
        return {"zoning": zone, "status": status, "constraints": [], "review": None, "dartmouth_layers": layers}
    if city == "QUINCY":
        zone, status, layers = await asyncio.to_thread(quincy_zoning.lookup_snapshot, parcel_geometry, latitude, parcel)
        return {"coverage": coverage(city), "zoning": zone, "status": status, "constraints": layers, "review": None}
    if city == "PLYMOUTH":
        return await plymouth_lookup(client, parcel_geometry, latitude, parcel)
    if city == "BARNSTABLE":
        return await barnstable_lookup(client, parcel_geometry, latitude, parcel)
    if city == "NORWOOD":
        return await norwood_lookup(client, parcel_geometry, latitude, parcel)
    if city == "CANTON":
        return await canton_lookup(client, parcel_geometry, latitude, parcel)
    if city == "BRAINTREE":
        return await braintree_lookup(client, parcel_geometry, latitude, parcel)
    if city == "WOBURN":
        return await woburn_lookup(client, parcel_geometry, latitude, parcel)
    if city == "FALL RIVER":
        return await fall_river_lookup(client, parcel_geometry, latitude, parcel)
    if city == "BEVERLY":
        return await beverly_lookup(client, parcel_geometry, latitude, parcel)
    if city == "WELLESLEY":
        return await wellesley_lookup(client, parcel_geometry, latitude, parcel)
    if city == "MARLBOROUGH":
        return await marlborough_lookup(client, parcel_geometry, latitude, parcel)
    historical_source = {"HINGHAM": hingham_zoning, "MALDEN": malden_zoning, "MEDFORD": medford_zoning,
                         "MEDWAY": medway_zoning, "WESTON": weston_zoning}.get(city)
    if historical_source:
        zoning, status, constraints = await asyncio.to_thread(historical_source.lookup_snapshot, parcel_geometry, latitude)
        return {"coverage": coverage(city), "zoning": zoning, "status": status,
                "constraints": constraints, "review": None}
    snapshot = SNAPSHOT_CONNECTORS.get(city)
    if snapshot:
        base, field, updated = snapshot["base"], snapshot["field"], snapshot["updated"]
        screens = snapshot["screens"]
    elif city == "CHICOPEE":
        base, field, updated = CHICOPEE + "/4", "ZoneCode", "2025-01-01"
        screens = [("Zoning overlays", CHICOPEE + "/105", "OverlayDistrictName"), ("Historic districts", CHICOPEE + "/99", "HISTORIC_N"), ("Mapped resource buffers", CHICOPEE + "/102", None), ("Mapped floodplain", CHICOPEE + "/107", "FLD_ZONE")]
    elif city == "BOSTON":
        base, field, updated = BOSTON + "/28", "boston_zoning_identity", None
        screens = [("Planned development areas", BOSTON + "/41", None), ("Groundwater conservation", BOSTON + "/35", None), ("Interim planning overlays", BOSTON + "/38", None)]
    elif city == "REVERE":
        base, field, updated = REVERE + "/62", "zone_name", None
        screens = [("Revere zoning overlays", REVERE + "/20", "longname")]
    elif city == "EVERETT":
        base, field, updated = EVERETT, "Zoning2018", "2019-07-18"
        screens = []
    elif city == "CHELSEA":
        base, field, updated = CHELSEA + "/12", "ZONE_CODE", "2023-03-13"
        screens = [
            ("Airport overlay", CHELSEA + "/7", None),
            ("Floodplain overlay", CHELSEA + "/8", None),
            ("Gerrish Avenue smart growth overlay", CHELSEA + "/9", None),
            ("Mixed-use overlay", CHELSEA + "/13", None),
            ("Mapped FEMA flood hazards", CHELSEA + "/14", "FLD_ZONE"),
        ]
    else:
        base, field, updated = SOMERVILLE_PARCEL_ZONING, "ZONECODE", "2025-06-17"
        screens = SOMERVILLE_PARCEL_SCREENS
    geometry = esri_query_geometry(parcel_geometry, latitude)
    town_field = snapshot.get("town_field") if snapshot else None
    where = f"UPPER({town_field}) = '{city}'" if town_field else (snapshot or {}).get("base_where", "1=1")
    if city == "SOMERVILLE":
        base_query = somerville_exact_zoning_rows(client, parcel)
    elif city == "BELMONT":
        base_query = belmont_exact_zoning_rows(client, geometry, parcel)
    else:
        base_query = fetch_layer(client, base, geometry, fields=(snapshot or {}).get("base_fields", "*"), where=where)
    queries = [base_query]
    queries.extend(fetch_layer(client, url, geometry,
                               fields=(label or "OBJECTID") if city == "BELMONT" or (snapshot or {}).get("screen_label_only") else (snapshot or {}).get("screen_fields", "*"),
                               include_geometry=False, where=(snapshot or {}).get("screen_where", {}).get(url, "1=1"))
                   for _, url, label in screens)
    if city == "SOMERVILLE":
        queries.append(fetch_layer(client, SOMERVILLE_BUILDINGS, geometry, fields="OBJECTID"))
    results = await asyncio.gather(*queries)
    building_footprints = None
    if city == "SOMERVILLE":
        building_rows, building_error = results.pop()
        building_footprints = await asyncio.to_thread(
            mapped_building_footprints, building_rows, parcel_geometry, latitude, building_error)
    features, error = results[0]
    if city == "BOSTON" and not error:
        try:
            features = _boston_zoning_features(features)
        except ValueError:
            features, error = [], "Boston zoning response lacks an unambiguous article and district"
    if town_field:
        features = [f for f in features if str((f.get("attributes") or {}).get(town_field)).upper() == city]
    # Features without a district code cannot contribute to a district match.
    features = [f for f in features if (f.get("attributes") or {}).get(field)]
    if snapshot and snapshot.get("base_codes"):
        features = [f for f in features if f["attributes"][field] in snapshot["base_codes"]]
    matches, district = [], None
    repair_ring = city == "EVERETT" or bool(snapshot and snapshot.get("repair_ring"))
    attrs = None
    if city == "BELMONT":
        if features and not error:
            attrs = features[0]["attributes"]
            district = attrs[field]
    else:
        try:
            matches = await asyncio.to_thread(
                overlap_features, features, parcel_geometry, latitude, repair_ring=repair_ring,
                local_rings_only=bool(snapshot and snapshot.get("local_rings_only")),
            )
            clipped = [(a, g.intersection(parcel_geometry), n) for a, g, n in matches]
            district = district_match(clipped, field, parcel_geometry.area)
        except (GEOSException, ValueError, TypeError):
            # Base district geometry and the attributes-only overlay screens are independent.
            error = "Base zoning geometry could not be validated"
    constraints = []
    for (name, url, label), (rows, failure) in zip(screens, results[1:]):
        # The server performs the parcel intersection. Screening needs attributes only;
        # fetching an entire citywide buffer polygon can stall a small web instance.
        hits = [row.get('attributes') or {} for row in rows]
        constraints.append({"name": name, "status": "unavailable" if failure else "mapped intersection" if hits else "no mapped intersection",
            "labels": list(dict.fromkeys(str(a.get(label)) for a in hits if label and a.get(label))), "source_url": url, "note": "Server-side parcel screening includes boundary touches. Absence of a mapped feature is not regulatory clearance."})
        if snapshot and url == snapshot.get("split_layer") and (failure or hits):
            district = None
            error = "Split zoning screen unavailable; base district withheld" if failure else "Parcel intersects mapped split zoning; single district withheld"
        if city == "REVERE":
            codes = dict.fromkeys(a.get("zonetype") for a in hits)
            constraints[-1]["rule_references"] = [
                {"code": code, "sources": REVERE_SMART_GROWTH_SOURCES, **REVERE_OVERLAY_REFERENCES[code]}
                for code in codes if code in REVERE_OVERLAY_REFERENCES
            ]
    amendment_map_code = None
    amendment = lowell_adopted_map_change(parcel) if city == "LOWELL" else None
    if amendment and (error or district != amendment["adopted_district"]):
        # Do not pass the conflicting map district to the generic recommendation engine.
        if not error and isinstance(district, str) and re.fullmatch(r"[A-Z0-9-]{1,16}", district):
            amendment_map_code = district
        district = None
        error = ("Lowell map conflicts with the Council-adopted district extension"
                 if amendment_map_code else "Lowell map could not corroborate the Council-adopted district extension")
    zoning = None
    if district:
        if attrs is None:
            attrs = next(a for a, _, _ in matches if a.get(field) == district)
        zoning = {"district": attrs["zoning_subdistrict"] if city == "BOSTON" else district,
            "source_url": base, "source_checked_at": datetime.now(timezone.utc).isoformat(),
            "source_updated_at": updated, "match_method": "At least 98% selected-parcel polygon coverage", "current_amendments_verified": False,
            "snapshot_note": "Published municipal GIS snapshot; confirm amendments and full overlay coverage before design.",
            "article": attrs.get("Article"), "zoning_district": attrs.get("Zoning_District"), "amendment_date_reported": attrs.get("Latest_Amendment_Effective_Date")}
        if snapshot:
            description = snapshot["description_field"]
            zoning["district_description"] = attrs.get(description) if description else None
            if snapshot.get("historical_zoning_only"):
                zoning["historical_reference"] = True
                zoning["snapshot_note"] = snapshot["status"] + "."
            if snapshot.get("amendments_through"):
                zoning["amendment_date_reported"] = snapshot["amendments_through"]
                zoning["snapshot_note"] = f"City viewer reports amendments through {snapshot['amendments_through']}. Confirm later changes and project requirements."
            if snapshot.get("code_url"):
                zoning["regulatory_links"] = [{"name": f"{city.title()} zoning resources", "url": snapshot["code_url"]}]
        if city == "BELMONT":
            zoning.update(match_method=BELMONT_MATCH, map_feed="town_parcel_flag",
                          snapshot_note="Town zoning flag for the exact address-verified tax parcel. It cannot resolve a split district, overlay eligibility, or later amendments.")
        if city == 'BOSTON':
            matched_rows = [a for a, _, _ in matches if a[field] == district]
            zoning.update(article=attrs["article"], zoning_district=attrs["zoning_district"],
                          amendment_date_reported=_boston_shared(matched_rows, "latest_amendment_effective_date"))
            # Geometry can repeat for different use-specific rows. Do not
            # pick the first dimensional condition as though it governs.
            zoning['reference_standards'] = {}
            for label, key in (
                ('Maximum FAR', 'max_far'), ('Maximum height', 'max_height'), ('Front setback', 'front_setback'),
                ('Side setback', 'side_setback'), ('Rear setback', 'rear_setback')
            ):
                value = _boston_shared(matched_rows, key)
                if value is not None:
                    zoning['reference_standards'][label] = value
            zoning['reference_conditions'] = (_boston_shared(matched_rows, "condition_text")
                                              or _boston_shared(matched_rows, "additional_restrictions_or_foot"))
        if city == 'REVERE':
            zoning["snapshot_note"] = "Revere municipal GIS snapshot. Confirm the current zoning atlas, amendments and project requirements with the city."
            zoning["regulatory_links"] = [
                {"name": "Revere use regulations", "url": "https://ecode360.com/45391024"},
                {"name": "Revere dimensional regulations", "url": "https://ecode360.com/45391923"},
            ]
        if city == 'EVERETT':
            zoning["historical_reference"] = True
            zoning["district_description"] = attrs.get("ZoningName")
            zoning["snapshot_note"] = "Historical Everett city map from July 2019. Confirm the current district, overlays and amendments with the city."
            if district == "EDD":
                zoning["reference_conditions"] = "The published Section 33 excerpt describes a mixed-use path with a commercial-space requirement and site plan review. Confirm the current text and whether it applies to this parcel."
                zoning["regulatory_links"] = [{"name": "City-published Section 33 excerpt", "url": EVERETT_TRIANGLE_CODE}]
        if city == 'CHELSEA':
            zoning['district_description'] = attrs.get('ZONE_NAME')
            zoning['snapshot_note'] = 'City GIS layer last edited in March 2023. Confirm current zoning and later overlays against the city ordinance.'
            zoning['regulatory_links'] = [{'name': 'Chelsea zoning ordinance', 'url': REGISTRY[city]['code_url']}]
        if city == 'SOMERVILLE':
            zoning['map_feed'] = 'city_exact_parcel'
            zoning['district_description'] = attrs.get('ZONEDESC')
            zoning['amendment_date_reported'] = '2025-05-22'
            zoning['snapshot_note'] = 'Municipal layer updated June 17, 2025 and reports amendments through May 22, 2025. Later amendments require confirmation.'
            zoning['regulatory_links'] = [{'name':label,'url':attrs[key]} for label,key in (
                ('Permitted building types','Permitted_Building_Types'),('Allowed uses','Use_Provisions'),('Development standards','Development_Standards'),
                ('Standards and measurements','Standards_and_Measurements'),('Parking and mobility','Parking_and_Mobility'))
                if isinstance(attrs.get(key),str) and urlparse(attrs[key]).scheme=='https' and urlparse(attrs[key]).hostname=='online.encodeplus.com']
    return {"coverage": coverage(city), "zoning": zoning, "constraints": constraints,
        "mapped_building_footprints": building_footprints,
        "amendment_map_code": amendment_map_code,
        "status": error or ("Parcel crosses zoning boundaries or GIS coverage is incomplete" if matches and not district else "No zoning polygon matched" if not district else "Municipal parcel zoning flag matched" if city == "BELMONT" else "Municipal GIS snapshot matched"),
        "review": reference_review(district, parcel) if city == "CHICOPEE" else None}


def _boston_zoning_features(rows):
    """Boston's ArcGIS field case has changed; bind coverage to the full identity."""
    output = []
    for row in rows:
        normalized = {}
        for key, value in row["attributes"].items():
            key = key.lower()
            if key in normalized and normalized[key] != value:
                raise ValueError("Conflicting Boston zoning attributes")
            normalized[key] = value
        keys = ("article", "zoning_district", "zoning_subdistrict")
        values = [normalized.get(key) for key in keys]
        if (any(not isinstance(value, str) or not value.strip() for value in values)
                or not isinstance(row.get("geometry"), dict) or not row["geometry"].get("rings")):
            raise ValueError("Incomplete Boston zoning identity")
        normalized.update(zip(keys, (" ".join(value.split()) for value in values)))
        normalized["boston_zoning_identity"] = json.dumps([normalized[key].casefold() for key in keys])
        output.append({**row, "attributes": normalized})
    return output


def _boston_shared(rows, field):
    first = rows[0].get(field)
    return first if all(row.get(field) == first for row in rows) else None


def watertown_overlay_review(districts):
    """Attach reviewed code references to the city's named 3A subdistricts."""
    rows = [re.fullmatch(r"314(WSQ[123])_TODO(_Active_Frontage)?", row["code"]) for row in districts]
    matched = [row for row in rows if row]
    if not matched:
        return None
    active = any(row.group(2) for row in matched)
    standards = {
        "WSQ1": ("3+", 53, 59, 15),
        "WSQ2": ("4+", 66, 72, 10),
        "WSQ3": ("5+", 82, 88, 5),
    }
    references = []
    for district in sorted({row.group(1) for row in matched}):
        stories, flat, pitched, open_space = standards[district]
        references.append({
            "district": district, "stories": stories, "flat_roof_ft": flat,
            "pitched_roof_ft": pitched, "minimum_open_space_pct": open_space,
        })
    return {
        "title": "Watertown Square multifamily overlay review",
        "summary": "Section 5.09 allows qualifying multifamily and mixed-use development by right, subject to site plan review and applicable design and affordability requirements.",
        "active_frontage_mapped": active,
        "next_step": (
            "Ask Watertown Planning which frontage must carry ground-floor active use, how the overlay applies to the full lot, and which dimensional and affordability rules govern the proposal."
            if active else
            "Ask Watertown Planning to confirm the current overlay boundary, frontage designations, roof form, lot dimensions and affordability requirements."
        ),
        "limitations": "Section 5.08 table values are district references. A plus story is subject to roof and step-back rules. Section 5.09 generally limits the overlay to the mapped portion unless the zoning officer determines more than half the lot is in it. Verify current maps and amendments before estimating units.",
        "district_references": references,
        "sources": [
            {"name": "§ 5.09 Transit Oriented Development Overlay", "url": "https://ecode360.com/37104096"},
            {"name": "§ 5.08 Watertown Square dimensional and design rules", "url": "https://ecode360.com/37104064"},
            {"name": "§ 5.07 Affordable housing", "url": "https://ecode360.com/37104007"},
            {"name": "§ 9.03 Site plan review", "url": "https://ecode360.com/37103499"},
            {"name": "Watertown zoning amendments", "url": "https://watertown-ma.gov/current-zoning-amendments"},
        ],
    }


def atlas_intersections(rows, parcel, latitude, city, *, envelope=False):
    groups = {}
    for row in rows:
        attrs = row["attributes"]
        code = attrs.get("ZONECOD")
        if (not isinstance(code, str) or not code.strip() or str(attrs.get("MUNI")).upper() != city
                or not isinstance(attrs.get("ZONENAM"), (str, type(None)))):
            raise ValueError("Unexpected State district attributes")
        geometry = row.get("geometry")
        if (city, code) in {("SOMERVILLE", "274NR"), ("QUINCY", "243WQZD")}:
            # The reviewed dissolved NR and West Quincy features have self-touching rings.
            # Limit reconstruction to parcel-relevant rings, and use the existing
            # area-preserving Polygon-only repair. Do not repair unknown districts.
            scale = 3.280839895 * math.cos(math.radians(latitude))
            bounds = tuple(coordinate / scale for coordinate in parcel.bounds)
            shape_ = to_ground(esri_polygon(geometry, repair_ring=True, bounds=bounds), latitude)
        elif (city == "SWAMPSCOTT" and envelope and code in {"291VinningSq_OV1","291VinningSq_OV2"}
              and swampscott_zoning.atlas_key(code, attrs.get("ZONENAM"))):
            # Only exact reviewed ring fingerprints can be repaired.
            # Unknown invalid rings near the query parcel still fail closed.
            factor = 3.280839895 * math.cos(math.radians(latitude))
            bounds = tuple(coordinate / factor for coordinate in parcel.buffer(1).bounds)
            shape_ = to_ground(esri_polygon(geometry, bounds=bounds,
                repair_ring=lambda ring: swampscott_zoning.repair_known_ring(code, ring)), latitude)
            if shape_.is_empty and (geometry or {}).get("rings"):
                continue
        elif city == "MELROSE" and code == "178BD" and attrs.get("ZONENAM") == "BD" and envelope:
            # A reviewed BD ring self-touches. Do not repair it into invented geometry.
            # Only parcel-relevant rings can affect the answer; withhold if one is invalid.
            factor = 3.280839895 * math.cos(math.radians(latitude))
            bounds = tuple(coordinate / factor for coordinate in parcel.buffer(1).bounds)
            shape_ = to_ground(esri_polygon(geometry, bounds=bounds), latitude)
            if shape_.is_empty and (geometry or {}).get("rings"):
                continue
        else:
            shape_ = to_ground(esri_polygon(geometry), latitude)
        if shape_.is_empty or not shape_.is_valid:
            raise ValueError("Unexpected State district geometry")
        if shape_.distance(parcel) > 1:
            # Envelope results can fall outside the real parcel. An unrelated polygon
            # is otherwise unexpected when the request itself was an exact polygon.
            if envelope:
                continue
            raise ValueError("Unexpected State district geometry")
        clipped = shape_.intersection(parcel)
        if clipped.area > max(1, parcel.area * .001):
            groups.setdefault(code, []).append((attrs, clipped))
    return groups


async def multifamily_screen(client, city, polygon, latitude, loc_id, *, include_model=False):
    """Keep the state compliance model separate from base zoning and permitted yield."""
    city = city.upper()
    result = {"status": "Parcel geometry unavailable", "districts": [], "modeled_units": None, "source_url": ATLAS_SOURCE}
    if polygon is None or polygon.is_empty or not re.fullmatch(r"[A-Z .'-]+", city):
        return result

    where = "UPPER(MUNI) = '" + city.replace("'", "''") + "' AND STATUS = 'Compliant'"
    # Detailed parcel polygons can cause ArcGIS form POST timeouts. Query a
    # bounded envelope for these cases and still intersect full polygons locally.
    envelope = city in ({"BURLINGTON", "CONCORD", "DANVERS", "GRAFTON", "PLYMOUTH", "QUINCY", "SALEM", "WALTHAM", "WINCHESTER", "WAKEFIELD", "MELROSE", "STONEHAM", "SAUGUS", "LYNN", "LYNNFIELD", "PEABODY", "SWAMPSCOTT", "MARBLEHEAD", "MIDDLETON", "NAHANT", "IPSWICH"} | mvpc_zoning.TOWNS.keys()) and not include_model
    if envelope:
        scale = 3.280839895 * math.cos(math.radians(latitude))
        geometry = ",".join(f"{position / scale:.3f}" for position in polygon.buffer(1).bounds)
    else:
        geometry = esri_query_geometry(polygon, latitude)
    rows, error = await fetch_layer(
        client, ATLAS + "/0", geometry, "MUNI,ZONECOD,ZONENAM,DATE_" + (",DU_CAP" if include_model else ""),
        where=where, timeout=8, **({"envelope": True, "require_3857": True} if envelope else {}),
    )
    if error:
        return {**result, "status": "State atlas temporarily unavailable"}
    try:
        by_code = await asyncio.to_thread(atlas_intersections, rows, polygon, latitude, city, envelope=envelope)
    except (GEOSException, ValueError, TypeError, AttributeError):
        return {**result, "status": "State atlas geometry could not be validated"}
    if not by_code:
        return {**result, "status": "No district matched in the published state atlas"}

    shares = {}
    for code, group in by_code.items():
        attrs = group[0][0]
        share = unary_union([geometry for _, geometry in group]).area / polygon.area
        shares[code] = share
        date = attrs.get("DATE_")
        result["districts"].append({
            "code": code, "name": " ".join((attrs.get("ZONENAM") or code).split()),
            "parcel_overlap_pct": round(min(100, 100 * share), 4) if city in {"SAUGUS", "LYNNFIELD", "PEABODY", "SWAMPSCOTT", "MARBLEHEAD", "NAHANT", "IPSWICH"} else round(100 * share, 1),
            "municipal_submission_date": datetime.fromtimestamp(date / 1000, timezone.utc).date().isoformat() if date else None,
        })
        if include_model:
            result["districts"][-1]["district_cap_reported"] = attrs.get("DU_CAP")
    result["status"] = "Mapped Section 3A district intersection"
    if city == "WATERTOWN":
        review = watertown_overlay_review(result["districts"])
        if review:
            result["local_rule_review"] = review
    if city == "WRENTHAM":
        # The district/parcel model does not establish a lawful or feasible
        # yield for either Wrentham subdistrict.
        return result
    if not include_model:
        return result
    district = result["districts"][0]
    # Withhold the model if the parcel spans multiple districts, has shifted, or lacks an exact ID.
    if len(by_code) != 1 or shares[district["code"]] < .98 or not re.fullmatch(r"[FM]_\d+_\d+", str(loc_id)):
        return result
    rows, error = await fetch_layer(
        client, ATLAS + "/1", geometry, "LOC_ID,MUNI,ZONECOD,F_L_M__",
        where=where + f" AND LOC_ID = '{loc_id}'", timeout=8,
    )
    if error or len(rows) != 1:
        return result
    attrs = rows[0].get("attributes") or {}
    if (attrs.get("LOC_ID"), str(attrs.get("MUNI")).upper(), attrs.get("ZONECOD")) != (loc_id, city, district["code"]):
        return result
    try:
        matches = await asyncio.to_thread(overlap_features, rows, polygon, latitude)
    except (GEOSException, ValueError, TypeError):
        return result
    units = attrs.get("F_L_M__")
    if matches and matches[0][2] >= .98 * max(polygon.area, matches[0][1].area):
        if type(units) in (int, float) and math.isfinite(units) and units >= 0 and int(units) == units:
            result["modeled_units"] = int(units)
    return result
