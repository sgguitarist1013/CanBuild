"""Exact Cambridge civic address -> municipal parcel geometry, not occupancy."""
import asyncio
from decimal import Decimal, ROUND_HALF_UP
from math import atan, cos, degrees, isfinite, pi, radians, sinh, log, tan
import re

import httpx
from shapely.errors import GEOSException
from shapely.geometry import Point
from shapely.ops import unary_union

from municipal_zoning import esri_polygon, to_ground
from parcel_engine import DIRECTIONS, ORDINALS, requested_house_number, street_tokens

ADDR = "https://data.cambridgema.gov/resource/4ftb-8ne5.json"
ADDR_SOURCE = "https://data.cambridgema.gov/Planning/Cambridge-Address-Points/4ftb-8ne5"
PARCEL = "https://services1.arcgis.com/WnzC35krSYGuYov4/arcgis/rest/services/FY2027_Parcels/FeatureServer/0/query"
PARCEL_SOURCE = "https://www.cambridgema.gov/gis/gisdatadictionary/assessing/fy2027/assessing_parcelsfy2027"
ASSESSOR = "https://data.cambridgema.gov/resource/4xjz-zvc9.json"
ASSESSOR_SOURCE = "https://data.cambridgema.gov/Assessing/Cambridge-Property-Database-FY2027/4xjz-zvc9"
AREA_SOURCE = "Cambridge FY2027 assessor export"
BUILDINGS = "https://services1.arcgis.com/WnzC35krSYGuYov4/ArcGIS/rest/services/Buildings/FeatureServer/0/query"
BUILDINGS_SOURCE = "https://www.cambridgema.gov/gis/gisdatadictionary/basemap/basemap_buildings"
FY27_TAX_RATE_SOURCE = "https://www.cambridgema.gov/departments/finance/propertytaxinformation"
DEMOLITION_SOURCE = "https://www.cambridgema.gov/historic/districtshistoricproperties/demolitionreview"
_HUNTING_INVENTORY_IMAGE = ("https://cdash.cambridgema.gov/files/large/"
                            "d1eb317eff31170e4ff8a3f127896c4566405ba1.jpg")
VERIFICATION = "Cambridge municipal parcel GIS; not a legal survey"
RADIUS = 6378137
TIMEOUT = httpx.Timeout(8, connect=3)


def requested_street(address):
    match = re.fullmatch(r"(.+?)(?:,\s*|\s+)Cambridge(?:,\s*|\s+)(?:MA|Massachusetts)"
                         r"(?:(?:,\s*|\s+)\d{5}(?:-\d{4})?)?", address.strip(), re.I)
    if not match:
        return None
    return re.split(r"\s+(?:#|unit\s+|apt\.?\s+)|,", match[1], maxsplit=1, flags=re.I)[0].strip()


def split_address(label):
    house = requested_house_number(label)
    m = re.match(r"^\s*\d+[A-Za-z]?(?:\s*[-–—]\s*\d+[A-Za-z]?)?\s+(\S.*)$", label or "")
    return (house, street_tokens(m[1])) if house and m else (None, [])


def point_for(row):
    shape = row.get("the_geom") or {}
    if shape.get("type") != "Point":
        return None
    xy = shape.get("coordinates") or []
    if (len(xy) != 2 or any(type(v) not in {int, float} or not isfinite(v) for v in xy)
            or not -71.25 < xy[0] < -71.02 or not 42.30 < xy[1] < 42.45):
        return None
    lon, lat = xy
    return Point(RADIUS * radians(lon), RADIUS * log(tan(pi / 4 + radians(lat) / 2)))


def select_identity(rows, number, requested_tokens):
    matches = {}
    permitted = {number, *number.split("-")}
    for row in rows:
        label = row.get("full_addr")
        n, street = split_address(label)
        advertised = re.sub(r"\s*[-–—]\s*", "-", str(row.get("stnm") or "").upper().strip())
        if n not in permitted or n != advertised or street != requested_tokens:
            continue
        parcel_id = row.get("ml")
        p = point_for(row)
        if (not isinstance(parcel_id, str) or not re.fullmatch(r"[0-9]{1,4}-[0-9]{1,5}[A-Z]?", parcel_id)
                or p is None):
            return None
        matches.setdefault(n, []).append((parcel_id, label, p))
    # An official compound address is sufficient on its own. If exact
    # endpoints exist too, they must agree. Without a compound record, require both.
    if number not in matches and any(n not in matches for n in number.split("-")):
        return None
    records = [m for key in permitted for m in matches.get(key, [])]
    ids = {r[0] for r in records}
    if len(ids) != 1:
        return None
    return ids.pop(), matches[number][0][1] if number in matches else None, [r[2] for r in records]


async def assessor_lot_area(client, parcel_id):
    try:
        response = await client.get(ASSESSOR, params={
            "$select":"map_lot,landarea,yearofassessment",
            "$where":f"map_lot='{parcel_id}' AND yearofassessment=2027", "$limit":20,
        }, timeout=TIMEOUT)
        response.raise_for_status()
        rows = response.json()
        if (not isinstance(rows, list) or not rows or len(rows) >= 20 or
                any(r.get("map_lot") != parcel_id or str(r.get("yearofassessment")) != "2027" for r in rows)):
            return None
        areas = {float(row["landarea"]) for row in rows}
        if len(areas) == 1 and 0 < (area := areas.pop()) <= 1_000_000_000:
            return area
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError):
        return None


async def parcel_geometry(client, parcel_id):
    response = await client.get(PARCEL, params={
        "f":"json", "where":f"ML='{parcel_id}'", "outFields":"ML,LOC_ID,POLY_TYPE",
        "returnGeometry":"true", "outSR":3857, "resultRecordCount":5,
    }, timeout=TIMEOUT)
    response.raise_for_status()
    data = response.json()
    features = data.get("features")
    sr = data.get("spatialReference") or {}
    if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(features, list)
            or sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100, 102113}
            or len(features) != 1):
        return None
    feature = features[0]
    attrs = feature.get("attributes") or {}
    if attrs.get("ML") != parcel_id or str(attrs.get("POLY_TYPE") or "").upper() not in {"", "PARCEL"}:
        return None
    polygon = esri_polygon(feature.get("geometry"))
    return (polygon, attrs.get("LOC_ID")) if not polygon.is_empty and polygon.is_valid else None


async def lookup(client, address):
    requested = requested_street(address)
    if not requested:
        return None
    number, street = split_address(requested)
    if not number or not re.fullmatch(r"[0-9]{1,5}[A-Z]?(?:-[0-9]{1,5}[A-Z]?)?", number) or not street:
        return None
    numbers = sorted({number, *number.split("-")})
    values = ",".join(f"'{x}'" for x in numbers)
    heads = {street[0]}
    heads.update(alias for alias, canonical in (DIRECTIONS | ORDINALS | {
        "MT": "MOUNT", "MASS": "MASSACHUSETTS",
    }).items() if canonical == street[0])
    # This source-side prefix only narrows the result set. The full normalized
    # street, civic number, map-lot and geometry are checked independently.
    street_filter = " OR ".join(f"upper(stname) like '{head}%'" for head in sorted(heads))
    response = await client.get(ADDR, params={
        "$select":"stnm,full_addr,ml,the_geom",
        "$where":f"upper(stnm) in ({values}) AND ({street_filter})", "$limit":250,
    }, timeout=TIMEOUT)
    response.raise_for_status()
    rows = response.json()
    if not isinstance(rows, list) or len(rows) >= 250:
        return None
    identity = select_identity(rows, number, street)
    if not identity:
        return None
    parcel_id, city_label, points = identity
    mapped, assessed = await asyncio.gather(parcel_geometry(client, parcel_id), assessor_lot_area(client, parcel_id))
    if not mapped:
        return None
    web_polygon, loc_id = mapped
    # Doorway points can be slightly off a mapped lot edge. Join by exact city
    # map/lot and reject a spatially inconsistent match, using <=30 ft at ground.
    if any(web_polygon.distance(p) > 12 for p in points):
        return None
    p = web_polygon.representative_point()
    lat, lon = degrees(atan(sinh(p.y / RADIUS))), degrees(p.x / RADIUS)
    polygon = to_ground(web_polygon, lat)
    if not 100 < polygon.area <= 1_000_000_000:
        return None
    label = f"{city_label or requested}, Cambridge, MA"
    parcel = {"parcel_number": parcel_id, "loc_id": loc_id, "assessor_site_address": label,
              "recorded_owners": [], "polygon_area_sqft_unrounded": polygon.area,
              "polygon_area_sqft_approx": round(polygon.area),
              "gis_area_sqft_approx": round(assessed if assessed is not None else polygon.area),
              "area_source": AREA_SOURCE if assessed is not None else "Cambridge GIS polygon area, approximate",
              "assessor_lot_area_sqft_unrounded": assessed}
    if assessed is not None:
        parcel["fiscal_year"] = 2027
    return parcel, polygon, label, lon, lat


async def mapped_building_outlines(client, parcel_id, parcel, latitude):
    """Measure City basemap outlines, never lawful buildings or open space."""
    if (not re.fullmatch(r"[0-9]{1,4}-[0-9]{1,5}[A-Z]?", parcel_id or "")
            or parcel.is_empty or not parcel.is_valid or not 42.30 < latitude < 42.45):
        return None
    scale = 3.280839895 * cos(radians(latitude))
    envelope = ",".join(str(round(v / scale, 3)) for v in parcel.buffer(1).bounds)
    try:
        resp = await client.get(BUILDINGS, params={
            "f": "json", "where": "TYPE IN ('BLDG','OUTBLDG')", "geometry": envelope,
            "geometryType": "esriGeometryEnvelope", "inSR": 3857, "outSR": 3857,
            "spatialRel": "esriSpatialRelIntersects", "outFields": "OBJECTID,TYPE",
            "returnGeometry": "true", "resultRecordCount": 80,
        }, timeout=httpx.Timeout(5, connect=2))
        resp.raise_for_status()
        data = resp.json()
        features = data.get("features")
        sr = data.get("spatialReference") or {}
        if (data.get("error") or data.get("exceededTransferLimit") or not isinstance(features, list)
                or not features or len(features) >= 80
                or sr.get("latestWkid", sr.get("wkid")) not in {3857, 102100, 102113}):
            return None
        seen, main, outbuildings = set(), [], []
        clipped = False
        for feature in features:
            attrs = feature.get("attributes") or {}
            identifier, kind = attrs.get("OBJECTID"), attrs.get("TYPE")
            if type(identifier) is not int or identifier in seen or kind not in {"BLDG", "OUTBLDG"}:
                return None
            seen.add(identifier)
            shape = to_ground(esri_polygon(feature.get("geometry")), latitude)
            if shape.is_empty or not shape.is_valid or shape.area <= 0:
                return None
            overlap = parcel.intersection(shape)
            # Do not assign slivers or predominantly neighboring outlines to the site.
            if overlap.area < 10:
                continue
            if shape.area - overlap.area >= 10:
                clipped = True
            if overlap.area / shape.area >= 0.90:
                (main if kind == "BLDG" else outbuildings).append(overlap)
        if not main:
            return None
        area = unary_union(main).area
        if not 0 < area <= parcel.area + 0.001:
            return None
        return {"parcel_number": parcel_id, "source_url": BUILDINGS_SOURCE,
                "primary_map_outlines": len(main), "outbuilding_map_outlines": len(outbuildings),
                "primary_overlap_sqft_approx": round(area),
                "outlines_cross_mapped_boundary": clipped}
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, GEOSException):
        return None


async def assessor_building_areas(client, parcel_id, civic_address):
    """Exact single assessor row only. Measurements are not zoning GFA."""
    if not isinstance(parcel_id, str) or not re.fullmatch(r"[0-9]{1,4}-[0-9]{1,5}[A-Z]?", parcel_id):
        return None
    identity = split_address(str(civic_address or "").split(",", 1)[0])
    if not identity[0] or not identity[1]:
        return None
    try:
        r = await client.get(ASSESSOR, params={
            "$select": ("map_lot,gisid,bldgnum,address,unit,yearofassessment,stateclasscode,"
                        "interior_livingarea,finishedbasementgross,unfinishedbasementgross,condition_yearbuilt,"
                        "assessedvalue,taxdistrict"),
            "$where": f"map_lot='{parcel_id}' AND gisid='{parcel_id}' AND yearofassessment=2027",
            "$limit": 2,
        }, timeout=httpx.Timeout(5, connect=2))
        r.raise_for_status()
        rows = r.json()
        if not isinstance(rows, list) or len(rows) != 1:
            return None
        row = rows[0]
        # Parent lots only: never represent one condo account or one of
        # several buildings as the total. Exclude mixed/nonresidential classes.
        if (row.get("map_lot") != parcel_id or row.get("gisid") != parcel_id
                or str(row.get("yearofassessment")) != "2027" or str(row.get("bldgnum")) != "1"
                or str(row.get("unit") or "").strip()
                or split_address(row.get("address")) != identity
                or str(row.get("stateclasscode")) not in {"101", "104", "105", "109"}):
            return None

        def integer(field, minimum=0):
            text = str(row.get(field, ""))
            return int(text) if re.fullmatch(r"\d{1,8}", text) and int(text) >= minimum else None

        living = integer("interior_livingarea", 1)
        if living is None:
            return None
        year = integer("condition_yearbuilt", 1600)
        value = integer("assessedvalue", 1) if row.get("taxdistrict") == "R1" else None
        return {
            "parcel_number": parcel_id, "source_url": ASSESSOR_SOURCE, "fiscal_year": 2027,
            **({"assessor_year_built": year} if year is not None and year <= 2027 else {}),
            "assessor_living_sqft": living,
            **({"assessed_value_usd": value} if value is not None else {}),
            "assessor_finished_basement_gross_sqft": integer("finishedbasementgross"),
            "assessor_unfinished_basement_gross_sqft": integer("unfinishedbasementgross"),
        }
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        return None


def residential_tax_reference(assessed):
    """FY27 tax component at prior use and value, not a bill or a pro forma."""
    value = (assessed or {}).get("assessed_value_usd")
    if ((assessed or {}).get("source_url") != ASSESSOR_SOURCE
            or assessed.get("fiscal_year") != 2027
            or type(value) is not int or not 0 < value < 100_000_000):
        return None
    rate = Decimal("6.95")
    annual = Decimal(value) * rate / 1000

    def usd(amount):
        return float(amount.quantize(Decimal(".01"), rounding=ROUND_HALF_UP))

    return {"fiscal_year": 2027, "assessed_value_usd": value, "rate_per_thousand_usd": float(rate),
            "annual_base_tax_usd": usd(annual), "monthly_equivalent_usd": usd(annual / 12),
            "assessment_source_url": ASSESSOR_SOURCE, "rate_source_url": FY27_TAX_RATE_SOURCE}


def demolition_reference(parcel_id, civic_address, assessed=None):
    """Public procedure and source context only; no extant-building or permit finding."""
    result = {"source_url": DEMOLITION_SOURCE, "review_older_than_years": 50,
              "possible_delay_months": 12}
    if (assessed and assessed.get("parcel_number") == parcel_id and
            assessed.get("source_url") == ASSESSOR_SOURCE and assessed.get("fiscal_year") == 2027):
        year = assessed.get("assessor_year_built")
        if type(year) is int and 1600 <= year <= 2027:
            result.update(assessor_year_built=year, assessment_url=ASSESSOR_SOURCE)
    street = split_address(str(civic_address or "").split(",", 1)[0])
    if parcel_id == "36-13" and street == ("21-23", ["HUNTING", "STREET"]):
        result["historical_inventory"] = {
            "source_url": _HUNTING_INVENTORY_IMAGE,
            "survey_year": 1964,
            "catalog_year_note": 1873,
            "historical_type": "residential double",
        }
    return result
