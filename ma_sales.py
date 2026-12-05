"""Statewide assessor-reported local sale candidates from the MassGIS parcel layer."""
import asyncio
from datetime import date, datetime, timezone, timedelta
import math
import httpx
from municipal_zoning import esri_polygon
from sale_property_type import specific_group

SERVICE = "https://services1.arcgis.com/hGdibHYSPO59RG1h/ArcGIS/rest/services/Massachusetts_Property_Tax_Parcels/FeatureServer/0/query"
SOURCE = "https://www.mass.gov/info-details/massgis-data-property-tax-parcels"
EARTH_RADIUS_MILES = 3958.8

def residential(use):
    text=str(use or "").upper()
    return any(x in text for x in ("RESID","SINGLE","MULTI","CONDO","APARTMENT","DWELLING","TWO FAM","THREE FAM"))

def use_group(use):
    text = str(use or "").upper().replace("-", " ")
    for words, group in ((('SINGLE', 'ONE FAM'), 'single family'), (('TWO FAM',), 'two family'), (('THREE FAM',), 'three family'), (('CONDO',), 'condominium'), (('APARTMENT', 'MULTI'), 'multifamily')):
        if any(word in text for word in words):
            return group
    return 'other residential' if residential(use) else 'nonresidential'

def candidate_point(feature):
    geometry = feature.get('centroid') or feature.get('geometry') or {}
    if all(isinstance(geometry.get(k), (int, float)) for k in ('x', 'y')):
        return geometry['x'], geometry['y']
    try:
        polygon = esri_polygon(feature.get('geometry'))
    except ValueError:
        return None
    if not polygon.is_empty:
        point = polygon.centroid
        return point.x, point.y
    return None

def sift_rows(features, lon, lat, city, parcel, building, area, sold_today, radius):
    subject_lot = parcel.get("gis_area_sqft_approx")
    subject_use = specific_group((building or {}).get("use_description"), (building or {}).get("use_code"), municipality=city)
    if not subject_use or subject_use == "multiple houses":
        return []
    subject_ids = {str(id_) for id_ in (parcel.get("loc_id"), parcel.get("parcel_number")) if id_}
    candidates=[]; seen=set()
    for feature in features:
        if not isinstance(feature, dict) or not isinstance(feature.get("attributes"), dict):
            continue
        a=feature["attributes"]
        if str(a.get("CITY") or "").upper()!=str(city).upper(): continue
        if any(str(a.get(k)) in subject_ids for k in ("LOC_ID", "MAP_PAR_ID")): continue
        identifier=str(a.get("LOC_ID") or a.get("MAP_PAR_ID") or "")
        if not identifier or identifier in seen: continue
        price=a.get("LS_PRICE"); sold=str(a.get("LS_DATE") or "")
        if not isinstance(price,(int,float)) or not math.isfinite(price) or price<10000 or len(sold)!=8: continue
        try:
            sale_day=datetime.strptime(sold,'%Y%m%d').date()
        except ValueError: continue
        if not 0 <= (sold_today-sale_day).days <= 1096: continue
        # Compare like measurements: living area to living area, gross to gross.
        living=bool((building or {}).get('residential_area_sqft'))
        size=a.get('RES_AREA') if living else a.get('BLD_AREA')
        if not isinstance(area,(int,float)) or area<=0 or not isinstance(size,(int,float)) or not math.isfinite(size) or size<=0 or abs(size-area) > .15*area: continue
        use=a.get("USE_DESC")
        group = specific_group(use, a.get("USE_CODE"), municipality=city)
        if group != subject_use: continue
        lot_size=a.get("LOT_SIZE")
        lot_units=str(a.get("LOT_UNITS") or "").strip().upper()
        if isinstance(lot_size,(int,float)) and math.isfinite(lot_size) and lot_size>0:
            lot_area_sqft=round(lot_size*43560) if lot_units in {"A","AC","ACRE","ACRES"} else round(lot_size) if lot_units in {"S","SF","SQFT","SQ FT","SQUARE FEET","SQUARE FOOT"} else None
        else:
            lot_area_sqft=None
        if isinstance(subject_lot,(int,float)) and subject_lot>0:
            if not isinstance(lot_area_sqft,(int,float)) or abs(lot_area_sqft-subject_lot) > .30*subject_lot: continue
        xy=candidate_point(feature)
        if xy is None or not all(math.isfinite(v) for v in xy) or not (-180 <= xy[0] <= 180 and -90 <= xy[1] <= 90): continue
        phi=math.radians(lat); dphi=math.radians(xy[1]-lat); dl=math.radians(xy[0]-lon)
        term = math.sin(dphi/2)**2+math.cos(phi)*math.cos(math.radians(xy[1]))*math.sin(dl/2)**2
        distance = EARTH_RADIUS_MILES * 2 * math.asin(math.sqrt(min(1.0, max(0.0, term))))
        if distance > radius:
            continue
        seen.add(identifier)
        gross = a.get("BLD_AREA")
        gross = gross if isinstance(gross, (int, float)) and math.isfinite(gross) and gross > 0 else None
        candidates.append({"address":a.get("SITE_ADDR"),"sale_date":f"{sold[:4]}-{sold[4:6]}-{sold[6:]}",
            "sale_price":int(price),"gross_area_sqft":gross,"price_per_gross_sqft":round(price/gross) if gross else None,
            "comparison_area_sqft":size,"comparison_area_basis":"residential living area" if living else "assessor building area",
            "price_per_comparison_sqft":round(price/size),"arm_length_status":"Not verified; assessor last-sale record only",
            "units":a.get("UNITS"),"use_description":use,"parcel_number":a.get("MAP_PAR_ID"),
            "lot_area_sqft":lot_area_sqft,"bedrooms_reported":None,"bathrooms_reported":None,
            "property_type_group":group,"comparison_label":"Same assessor property type",
            "record_reference":("Book "+str(a.get("LS_BOOK"))+" page "+str(a.get("LS_PAGE"))) if a.get("LS_BOOK") and a.get("LS_PAGE") else None,
            "distance_miles":round(distance,2),"source_url":SOURCE,"source_name":"MassGIS assessor-reported last sale",
            "_distance":distance, "_parcel_id":identifier})
    return candidates


async def search(client, lon, lat, city, parcel, building, limit=5):
    if not city or not parcel:
        return {"status": "A verified parcel and municipality are required", "candidates": [], "source_url": SOURCE}
    if not all(isinstance(n, (int, float)) and math.isfinite(n) for n in (lon, lat)) or not (-75 < lon < -69 and 40 < lat < 44):
        return {"status": "Verified Massachusetts parcel coordinates are required", "candidates": [], "source_url": SOURCE}
    area = (building or {}).get("residential_area_sqft") or (building or {}).get("building_area_sqft")
    if not isinstance(area, (int, float)) or not math.isfinite(area) or not 0 < area <= 10_000_000:
        return {"status": "A supported building area is required to find similar sales",
                "candidates": [], "source_url": SOURCE}
    group = specific_group((building or {}).get("use_description"), (building or {}).get("use_code"), municipality=city)
    if not group or group == "multiple houses":
        status = ("Whole-parcel comparison requires the combined measurements and use of every building"
                  if group == "multiple houses" else "The specific assessor residential property type is not established")
        return {"status": status, "candidates": [], "source_url": SOURCE}
    sold_today = date.today()
    since = (sold_today - timedelta(days=1096)).strftime("%Y%m%d")
    city_clause = str(city).replace(chr(39), chr(39) * 2)
    area_field = "RES_AREA" if (building or {}).get("residential_area_sqft") else "BLD_AREA"
    # Push a conservative area filter into the service before its row limit.
    # Retain the exact 15% check when parsing the returned measurements.
    low, high = math.floor(area * .85), math.ceil(area * 1.15)
    params = {"f": "json", "where": f"CITY = '{city_clause}' AND LS_PRICE > 0 AND LS_DATE >= '{since}' AND {area_field} >= {low} AND {area_field} <= {high}",
              "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
              "outFields": "OBJECTID,MAP_PAR_ID,LOC_ID,SITE_ADDR,CITY,LS_DATE,LS_PRICE,LS_BOOK,LS_PAGE,BLD_AREA,RES_AREA,UNITS,YEAR_BUILT,USE_DESC,USE_CODE,LOT_SIZE,LOT_UNITS",
              # The public parcel service returns separate centroids without large parcel rings.
              "returnGeometry": "false", "returnCentroid": "true", "outSR": 4326,
              "resultRecordCount": 500, "orderByFields": "LS_DATE DESC,OBJECTID ASC"}
    candidates = {}
    checked_radii = []
    incomplete = False
    try:
        async with asyncio.timeout(24):
            for radius in (.25, .5, 1, 3):
                angle = radius / EARTH_RADIUS_MILES
                dy = math.degrees(angle)
                dx = math.degrees(math.asin(math.sin(angle) / math.cos(math.radians(lat))))
                envelope = ",".join(str(x) for x in (lon-dx, lat-dy, lon+dx, lat+dy))
                response = await client.get(SERVICE, params={**params, "geometry": envelope},
                                            timeout=httpx.Timeout(18, connect=4))
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict) or data.get("error") or not isinstance(data.get("features"), list):
                    raise ValueError("MassGIS sales query failed")
                checked_radii.append(radius)
                incomplete |= bool(data.get("exceededTransferLimit"))
                for sale in sift_rows(data["features"], lon, lat, city, parcel, building, area, sold_today, radius):
                    key = sale.pop("_parcel_id")
                    # Keep a near match already seen even when the wider service
                    # result reaches its recency-sorted row limit.
                    candidates.setdefault(key, sale)
                if not data.get("exceededTransferLimit") and len(candidates) >= 3:
                    break
    except (httpx.HTTPError, ValueError, TimeoutError):
        incomplete = True
    # Always order using unrounded distance; rounded ties can put farther homes first.
    selected = sorted(candidates.values(), key=lambda c: (c["_distance"], -int(c["sale_date"].replace("-", ""))))[:max(3, limit)]
    for sale in selected:
        sale.pop("_distance")
    status = f"{len(selected)} local assessor-reported sale candidate(s)" if selected else "No sufficiently similar recent local sale records found"
    if incomplete:
        status = (f"{len(selected)} local assessor-reported candidate(s); search was incomplete"
                  if selected else "MassGIS sale records could not be fully checked")
    return {"status": status, "candidates": selected, "count": len(selected),
            "source_url": SOURCE, "checked_at": datetime.now(timezone.utc).isoformat(),
            "expanded": len(checked_radii) > 1, "searched_radii_miles": checked_radii,
            "radius_miles": checked_radii[-1] if checked_radii else None, "truncated": incomplete,
            "method": "Same municipality and assessor property type. Start at 0.25 mile, then check 0.5, 1 and at most 3 miles when there are fewer than three leads in a complete search. Require comparable area within 15% and similar lot area when a subject lot size is available. MassGIS does not report bedrooms or bathrooms.",
            "limitations": "MassGIS assessor-reported last sales are leads, not verified sales comps. Verify deed, transaction terms, condition, units, measurements and adjustments before relying on them. This is not an appraisal."}
