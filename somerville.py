"""Somerville Neighborhood Residence screening and assessor sale references."""
from datetime import date, timedelta
from math import asin, ceil, cos, floor, radians, sin, sqrt

import httpx

import boston
import registry
from ma_sales import candidate_point, use_group
from sale_property_type import specific_group
from municipal_zoning import SOMERVILLE

GIS = SOMERVILLE + "/ZoningByParcel/MapServer/0"
NR_TYPES = "https://online.encodeplus.com/regs/somerville-ma/doc-view.aspx?pn=0&ajax=0&secid=470"
NR_PURPOSE = "https://online.encodeplus.com/regs/somerville-ma/doc-view.aspx?pn=0&ajax=0&secid=467"
NR_CONTEXTUAL_FRONT = "https://online.encodeplus.com/regs/somerville-ma/doc-view.aspx?pn=0&ajax=0&secid=472"
NR_STANDARDS = "https://online.encodeplus.com/regs/somerville-ma/doc-view.aspx?pn=0&ajax=0&secid=475"
DEMOLITION = "https://www.somervillema.gov/citizenserve"
DEMO_RULE = "https://online.encodeplus.com/regs/somerville-ma-coo/doc-viewer.aspx?tocid=001.004.007"
DEMO_MAP = "https://www.somervillema.gov/content/demolition-review-ordinance-exempt-areas-map"
CONDO_PROCESS = "https://www.somervillema.gov/condo-conversion-process"
AFFORDABLE_OVERLAY_ORDINANCE = "https://mcclibraryfunctions.azurewebsites.us/api/ordinanceDownload/14682/1059787/pdf"
AFFORDABLE_OVERLAY_ACTION = ("https://somervillema.legistar.com/LegislationDetail.aspx"
                             "?GUID=A062D641-4702-434B-9AFC-B00169E9E478&ID=7927982")
STATE_NONCONFORMING = "https://www.mass.gov/info-details/mass-general-laws-c40a-ss-6"
STATE_FY27_FINAL = "https://malegislature.gov/Budget/FY2027/FinalBudget"
ADU_FAQ = "https://www.mass.gov/info-details/accessory-dwelling-unit-adu-faqs"
CLASSES = {"1010": "Single-family", "1040": "Two-family", "1050": "Three-family",
           "1090": "Multiple houses on one parcel"}
CODES = {"single family": "1010", "two family": "1040", "three family": "1050"}
NR_UNIT_RULE_TEXT = (
    "https://somervillema.legistar.com/View.ashx"
    "?GUID=92451B2E-15F8-4E7E-BC43-4AF8FC152038&ID=12473641&M=F"
)
NR_CAPACITY_SOURCE = NR_UNIT_RULE_TEXT + "#page=22"
SIZE_TOLERANCE = .15
INITIAL_RADIUS = .25
MINIMUM_COMPS = 3
MAX_CANDIDATES_FOR_REVIEW = 24


# Manually reviewed city map labels; do not derive frontage from a parcel's
# longest edge or from a street point, and do not feed this into legal fit.
_ASSESSOR_MAPS = {
    "17-A-6": ("9 GORHAM ST", 17, "2023-07-01", 43.5, (91.61, 99.0), 4994),
}


def assessor_map_dimensions(parcel_number, address):
    from parcel_engine import street_tokens

    entry = _ASSESSOR_MAPS.get(parcel_number)
    if entry is None:
        return None
    expected, page, issued, frontage, sides, area = entry
    if street_tokens(str(address or "").split(",", 1)[0]) != street_tokens(expected):
        return None
    pdf = ("https://somervillema-live.s3.us-east-1.amazonaws.com/s3fs-public/"
           f"storage/assessing/parcel-tax-map-{page:03d}.pdf")
    return {
        "source_url": pdf, "source_name": f"City assessor map {page}", "map_date": issued,
        "frontage_label_ft": frontage, "side_labels_ft": list(sides), "map_area_label_sqft": area,
        "shape_note": "The rear lot line is irregular.",
        "source_basis": "reviewed_assessor_map_labels_not_survey",
    }


def nr_base_unit_rule():
    """Base code type reference, not a parcel yield or existing occupancy count."""
    return {
        "basis": "principal_building_type",
        "building_type": "Detached triple-decker",
        "maximum_units_in_this_building_type": 3,
        "source_url": NR_CAPACITY_SOURCE,
        "type_list_url": NR_TYPES,
        "section": "§3.1.11(d)",
        "building_placement_reference": {
            "basis": "adopted_ordinance_2023_23_baseline",
            "principal_buildings_per_lot": 1,
            "accessory_buildings_per_lot": 1,
            "prior_triple_decker_neighbor_rule": "deleted_in_23_1198",
            "source_url": NR_UNIT_RULE_TEXT + "#page=3",
            "nonconforming_work_source_url": STATE_NONCONFORMING,
            "state_alteration_reference": {
                "basis": "2026_chapter_137_section_43_reference_not_entitlement",
                "effective_date": "2026-07-01",
                "source_url": STATE_NONCONFORMING,
                "enacted_text_url": STATE_FY27_FINAL,
            },
        },
        "local_backyard_cottage_reference": {
            "maximum_dwelling_units_in_building_type": 1,
            "maximum_floor_plate_sqft": 576,
            "maximum_main_massing_width_ft": 24,
            "maximum_main_massing_depth_ft": 32,
            "maximum_stories": 1.5,
            "primary_front_setback_min_ft": 60,
            "side_setback_min_ft": 3,
            "building_separation_min_ft": 10,
            "placement_url": NR_UNIT_RULE_TEXT + "#page=25",
            "massing_url": NR_UNIT_RULE_TEXT + "#page=26",
            "design_url": NR_UNIT_RULE_TEXT + "#page=27",
        },
        "dimensional_reference": {
            "basis": "adopted_ordinance_2023_23_baseline",
            "minimum_lot_width_no_driveway_or_side_or_rear_access_ft": 34,
            "minimum_lot_width_front_driveway_ft": 36,
            "default_front_setback_min_ft": 10,
            "default_front_setback_max_ft": 20,
            "side_setback_no_driveway_or_side_or_rear_access_ft": 5,
            "sum_side_setbacks_no_driveway_or_side_or_rear_access_ft": 10,
            "side_setback_front_driveway_ft": 3,
            "sum_side_setbacks_front_driveway_ft": 12,
            "rear_setback_min_ft": 20,
            "building_separation_min_ft": 10,
            "max_lot_coverage_percent": 60,
            "minimum_green_score": 0.35,
            "main_massing_max_width_ft": 30,
            "main_massing_max_depth_ft": 50,
            "max_stories": 3,
            "source_url": NR_UNIT_RULE_TEXT + "#page=21",
            "massing_url": NR_CAPACITY_SOURCE,
            "contextual_front_setback_url": NR_CONTEXTUAL_FRONT,
        },
    }


def assessor_class(building):
    use = str((building or {}).get("use_description") or "").lower()
    if "multiple houses" in use or "multi hses" in use:
        return "1090"
    return CODES.get(use_group(use))


def parcel_area_sqft(feature):
    """Calculate a screening lot area from the selected parcel polygon geometry."""
    try:
        from shapely.ops import transform
        from municipal_zoning import esri_polygon
        polygon = esri_polygon(feature.get("geometry"))
        if polygon.is_empty or polygon.geom_type not in {"Polygon", "MultiPolygon"}:
            return None
        latitude = radians(polygon.centroid.y)
        radius_m = 6_371_008.8
        projected = transform(lambda x, y, z=None: (radius_m * radians(x) * cos(latitude),
                                                     radius_m * radians(y)), polygon)
        area = projected.area * 10.7639104167
        return round(area) if area > 0 else None
    except (TypeError, ValueError, AttributeError):
        return None


def buildout(parcel, building):
    building = building or {}
    multi_house = assessor_class(building) == "1090"
    year = building.get("year_built")
    checks = ["Confirm measured frontage, setbacks, lot coverage, and building placement.",
              "Check overlays, current amendments, and any affordability requirements for the selected building type."]
    if multi_house:
        checks.insert(0, "The assessor reports multiple houses. Verify the legal building and dwelling count and any nonconforming rights before assuming what can be retained or replaced.")
    if isinstance(year, int) and 0 < year <= date.today().year - 75:
        checks.append("The reported construction year triggers an age check for demolition review. Confirm the building age and review process with Somerville before assuming demolition.")
    return {
        "title": "Neighborhood Residence buildout screen",
        "summary": "Screen a detached house, duplex, or detached triple-decker. Somerville’s NR code describes one to three homes in the principal residential building, depending on the building type.",
        "district_unit_range": "1–3 principal-building homes",
        "lot_area_sqft": parcel.get("gis_area_sqft_approx"),
        "existing_units": building.get("units"),
        "checks": checks,
        "accessory_option": "The district also lists a backyard cottage as an accessory building type. Check accessory dwelling eligibility and site fit separately.",
        "limit": "The unit range describes base district building types. Parcel fit, net new units, and buildable floor area need a site and permit review.",
        "sources": [{"name": "Somerville §3.1.3 · NR purpose", "url": NR_PURPOSE},
                    {"name": "Somerville §3.1.6 · NR building types", "url": NR_TYPES},
                    {"name": "Somerville §3.1.17 · Development standards", "url": NR_STANDARDS},
                    {"name": "City permit and demolition review", "url": DEMOLITION}],
    }


async def query(client, params):
    response = await client.get(GIS + "/query", params={"f": "json", **params}, timeout=httpx.Timeout(12, connect=4))
    response.raise_for_status()
    data = response.json()
    if data.get("error") or not isinstance(data.get("features"), list):
        raise ValueError("Somerville GIS query unavailable")
    return data


async def subject_building(client, parcel_number):
    code = str(parcel_number).replace("'", "''")
    data = await query(client, {"where": f"MBL = '{code}' AND PolyType = 'PARCEL'",
        "outFields": "MBL,TaxParMBL,PCC,LIVING_AREA,GROSS_AREA,YEAR,STORIES,BEDROOM,BATH,DEMOREVEXMPT,AV_PID,BOOK_PAGE,SALE_DATE,SALE_PRICE,AHOVERLAY",
        "returnGeometry": "false", "resultRecordCount": 2})
    rows = [row["attributes"] for row in data["features"] if row.get("attributes", {}).get("MBL") == parcel_number]
    if len(rows) != 1 or rows[0].get("TaxParMBL") != parcel_number or data.get("exceededTransferLimit"):
        return None
    row = rows[0]
    return {"residential_area_sqft": row.get("LIVING_AREA"), "building_area_sqft": row.get("GROSS_AREA"),
            "use_description": CLASSES.get(row.get("PCC")), "use_code": row.get("PCC"), "year_built": row.get("YEAR"), "stories": row.get("STORIES"),
            "bedrooms_reported": row.get("BEDROOM"), "bathrooms_reported": row.get("BATH"),
            "demolition_map_flag": row.get("DEMOREVEXMPT"), "card_pid": row.get("AV_PID"),
            "affordable_overlay_map_flag": row.get("AHOVERLAY"),
            "municipal_transfer": municipal_transfer(row)}


def municipal_transfer(row):
    reference = registry.reference_pair(row.get("BOOK_PAGE"))
    sold = boston.sale_date(row.get("SALE_DATE"))
    price = row.get("SALE_PRICE")
    if reference and sold and type(price) is int and price > 0:
        return {"book": reference[0], "page": reference[1], "price_reported": price,
                "reported_sale_date": sold.isoformat(), "source_url": GIS}
    return None


def demolition_screen(municipal_building, today=None):
    """Describe the exact city map flag and reported age; make no legal finding."""
    if not municipal_building:
        return None
    year = municipal_building.get("year_built")
    year_now = (today or date.today()).year
    flag = str(municipal_building.get("demolition_map_flag") or "").strip().casefold()
    if type(year) is not int or not 1600 <= year <= year_now:
        year = None
    if flag not in {"yes", "no"} and year is None:
        return None
    return {"reported_build_year": year, "age_screen": (
                "check" if year is not None and year_now - year >= 75 else "unresolved"),
            "mapped_exemption": {"yes": "mapped_exempt", "no": "not_mapped_exempt"}.get(flag, "unresolved"),
            "source_url": GIS, "map_url": DEMO_MAP, "rule_url": DEMO_RULE}


def sale_candidates(features, lon, lat, parcel, building, today):
    subject_class = assessor_class(building)
    living = building.get("residential_area_sqft")
    subject_area = living or building.get("building_area_sqft")
    area_field = "LIVING_AREA" if living else "GROSS_AREA"
    area_basis = "assessor living area" if living else "assessor gross building area"
    subject_beds, subject_baths = building["bedrooms_reported"], building["bathrooms_reported"]
    rows = {}
    for feature in features:
        row = feature.get("attributes") or {}
        pid, code = row.get("MBL"), row.get("PCC")
        if not pid or pid != row.get("TaxParMBL") or pid == parcel.get("parcel_number") or row.get("SALE_VALID") != "Q" or code not in CLASSES:
            continue
        sold, price, size = boston.sale_date(row.get("SALE_DATE")), row.get("SALE_PRICE"), row.get(area_field)
        beds, baths = row.get("BEDROOM"), row.get("BATH")
        if (not sold or not 0 <= (today - sold).days <= 1096 or not row.get("AddNum") or not row.get("Street")
                or not isinstance(price, (int, float)) or price < 10000
                or not isinstance(size, (int, float)) or abs(size - subject_area) > SIZE_TOLERANCE * subject_area
                or not isinstance(beds, (int, float)) or beds <= 0 or abs(beds - subject_beds) > 1
                or not isinstance(baths, (int, float)) or baths <= 0 or abs(baths - subject_baths) > 1):
            continue
        point = candidate_point(feature)
        if not point:
            continue
        dx, dy = radians(point[0] - lon), radians(point[1] - lat)
        hav = sin(dy / 2)**2 + cos(radians(lat)) * cos(radians(point[1])) * sin(dx / 2)**2
        distance = 2 * 3958.8 * asin(sqrt(min(1, hav)))
        lot_area = parcel_area_sqft(feature)
        subject_lot = parcel.get("gis_area_sqft_approx")
        if isinstance(subject_lot, (int, float)) and subject_lot > 0:
            if not isinstance(lot_area, (int, float)) or abs(lot_area-subject_lot) > .30*subject_lot:
                continue
        record = {"address": f"{row['AddNum']} {row['Street']}", "sale_date": sold.isoformat(), "sale_price": price,
            "parcel_number": pid, "use_description": CLASSES[code],
            "property_type_group": specific_group(CLASSES[code], code, municipality="Somerville"), "comparison_area_sqft": size,
            "comparison_area_basis": area_basis, "price_per_comparison_sqft": round(price / size),
            "distance_miles": distance, "size_difference_pct": round((size - subject_area) / subject_area * 100),
            "bedrooms_reported": beds, "bathrooms_reported": baths,
            "lot_area_sqft": lot_area, "record_reference": row.get("BOOK_PAGE"),
            "source_url": GIS, "source_name": "Somerville municipal GIS sales", "arm_length_status": "City sale flag Q",
            "comparison_label": "Same assessor class" if code == subject_class else "Similar residential sale · different assessor class"}
        if pid not in rows or rows[pid]["sale_date"] < record["sale_date"]:
            rows[pid] = record
    return sorted(rows.values(), key=lambda item: (item["distance_miles"], abs(item["size_difference_pct"])))


async def sales(client, lon, lat, parcel, building):
    building = building or {}
    code = assessor_class(building)
    living = building.get("residential_area_sqft")
    area = living or building.get("building_area_sqft")
    beds, baths = building.get("bedrooms_reported"), building.get("bathrooms_reported")
    if code == "1090":
        return {"status": "Whole-parcel comparison requires all buildings", "candidates": [], "source_url": GIS}
    if not code or any(not isinstance(value, (int, float)) or value <= 0 for value in (area, beds, baths)):
        return {"status": "Size-matched sales require reported area, bedrooms and bathrooms", "candidates": [], "source_url": GIS}
    today = date.today()
    cutoff = (today - timedelta(days=1096)).isoformat()
    area_field = "LIVING_AREA" if living else "GROSS_AREA"
    low, high = ceil(area * (1 - SIZE_TOLERANCE)), floor(area * (1 + SIZE_TOLERANCE))
    params = {
        "where": (f"SALE_VALID = 'Q' AND SALE_PRICE >= 10000 AND SALE_DATE >= timestamp '{cutoff} 00:00:00'"
                  f" AND PCC = '{code}' AND {area_field} BETWEEN {low} AND {high}"
                  f" AND BEDROOM BETWEEN {max(1, beds-1)} AND {beds+1} AND BATH BETWEEN {max(1, baths-1)} AND {baths+1}"),
        "outSR": 4326,
        "outFields": "MBL,TaxParMBL,AddNum,Street,PCC,SALE_VALID,SALE_PRICE,SALE_DATE,LIVING_AREA,GROSS_AREA,BEDROOM,BATH,BOOK_PAGE",
        "returnGeometry": "true", "geometryPrecision": 6, "resultRecordCount": 500, "orderByFields": "SALE_DATE DESC",
    }
    # Query the quarter-mile neighborhood first. Do not stop at three
    # source rows: an assessor lead is not a deed-verified comparable.
    def verified(row):
        return registry.check("Somerville", row["address"], registry.reference_pair(row["record_reference"]),
                              row["sale_price"]).get("status") == "verified"

    def verified_count(rows):
        return sum(verified(row) for row in rows)

    def local_query(radius):
        dx, dy = radius / (69 * cos(radians(lat))), radius / 69
        return {**params, "geometry": f"{lon-dx},{lat-dy},{lon+dx},{lat+dy}",
                "geometryType": "esriGeometryEnvelope", "inSR": 4326,
                "spatialRel": "esriSpatialRelIntersects"}

    matches = []
    selected_radius = INITIAL_RADIUS
    for radius in (INITIAL_RADIUS, .5, None):
        data = await query(client, local_query(radius) if radius is not None else params)
        records = [row for row in sale_candidates(data["features"], lon, lat, parcel, building, today)
                   if row["comparison_label"] == "Same assessor class"]
        matches = [row for row in records if radius is None or row["distance_miles"] <= radius]
        selected_radius = radius or (matches[-1]["distance_miles"] if matches else .5)
        if not data.get("exceededTransferLimit") and verified_count(matches) >= MINIMUM_COMPS:
            break
    # Preserve every reviewed match; cap the queue of unverified leads, not
    # the set of verified sales from which the valuation chooses.
    confirmed, leads = [], []
    for row in matches:
        (confirmed if verified(row) else leads).append(row)
    leads.sort(key=lambda row: (row["distance_miles"] > .25, row["distance_miles"] > .5,
                                -date.fromisoformat(row["sale_date"]).toordinal(), row["distance_miles"]))
    matches = [*confirmed, *leads[:MAX_CANDIDATES_FOR_REVIEW]]
    for record in matches:
        record["distance_miles"] = round(record["distance_miles"], 3)
    exact_count = sum(record["comparison_label"] == "Same assessor class" for record in matches)
    return {"status": f"{len(matches)} local sale reference(s) matched on size, beds and baths" if matches else "No local sales matched the size and room criteria",
            "candidates": matches, "count": len(matches), "same_class_count": exact_count, "source_url": GIS,
            "expanded": radius != INITIAL_RADIUS, "radius_miles": round(selected_radius, 3),
            "truncated": bool(data.get("exceededTransferLimit")),
            "method": "Somerville and the same assessor property type only. Within 15% of subject living or gross area using the same measurement, within one bedroom and one bathroom, lot within 30% when parcel geometry is available, and city sale flag Q in the last three years. Start at a quarter mile. Expand to a half mile, then the rest of the municipality only if fewer than three deed-verified matches are present.",
            "limitations": "Assessor counts, recorded sales and building areas require verification. These references do not establish market value or completed-project sellout."}


async def whole_parcel_sales_screen(client, parcel, polygon, latitude, subject_card_task, today=None):
    """Review local multi-building sale leads without feeding prices into valuation."""
    import asyncio
    from municipal_zoning import lonlat_geometry
    from somerville_assessor import comparison_profile, retrieve_card

    source = {"source_url": GIS, "radius_miles": 1.0}
    if polygon is None or not polygon.is_valid or polygon.is_empty:
        return {**source, "status": "needs_subject"}
    center = lonlat_geometry(polygon, latitude).centroid
    today = today or date.today()
    cutoff = (today - timedelta(days=1096)).isoformat()
    limit = 25
    radius = source["radius_miles"]
    dx, dy = radius / (68 * cos(radians(center.y))), radius / 68
    async def municipal_rows():
        return await query(client, {
            "where": ("PolyType = 'PARCEL' AND PCC = '1090' AND SALE_VALID = 'Q'"
                      f" AND SALE_PRICE >= 10000 AND SALE_DATE >= timestamp '{cutoff} 00:00:00'"),
            "outFields": "MBL,TaxParMBL,AddNum,Street,PCC,SALE_DATE,SALE_VALID,SALE_PRICE,AV_PID,BOOK_PAGE",
            "outSR": 4326, "returnGeometry": "true", "resultRecordCount": limit,
            "geometry": f"{center.x-dx},{center.y-dy},{center.x+dx},{center.y+dy}",
            "inSR": 4326, "geometryType": "esriGeometryEnvelope",
            "spatialRel": "esriSpatialRelIntersects",
        })

    data, subject = await asyncio.gather(municipal_rows(), asyncio.shield(subject_card_task))
    subject_profile = comparison_profile(subject)
    subject_buildings = (subject or {}).get("buildings") or []
    subject_area = sum(b["living_sqft"] for b in subject_buildings)
    subject_lot = parcel.get("gis_area_sqft_approx")
    if (subject_area <= 0 or type(subject_lot) not in (float, int) or subject_lot <= 0):
        return {**source, "status": "needs_subject"}
    if data.get("exceededTransferLimit") or len(data["features"]) >= limit:
        return {**source, "status": "limited"}
    leads = {}
    ambiguous = set()
    for f in data["features"]:
        raw = f.get("attributes") or {}
        pid = raw.get("MBL")
        point = candidate_point(f)
        sold = boston.sale_date(raw.get("SALE_DATE"))
        price = raw.get("SALE_PRICE")
        if (not pid or pid != raw.get("TaxParMBL") or raw.get("PCC") != "1090"
                or raw.get("SALE_VALID") != "Q" or type(price) not in (float, int) or price < 10_000
                or not sold or not 0 <= (today - sold).days <= 1096
                or pid == parcel.get("parcel_number") or not point
                or not raw.get("AddNum") or not raw.get("Street")):
            continue
        dx, dy = radians(point[0] - center.x), radians(point[1] - center.y)
        h = sin(dy / 2)**2 + cos(radians(center.y)) * cos(radians(point[1])) * sin(dx / 2)**2
        distance = 2 * 3958.8 * asin(sqrt(max(0, min(1, h))))
        if distance > source["radius_miles"]:
            continue
        if pid in leads:
            ambiguous.add(pid)
            continue
        leads[pid] = (distance, f"{raw['AddNum']} {raw['Street']}", pid, raw.get("AV_PID"),
                      parcel_area_sqft(f), sold, registry.reference_pair(raw.get("BOOK_PAGE")))
    ordered = sorted(entry for pid, entry in leads.items() if pid not in ambiguous)
    screened, rejected, pending = 0, [], []
    async def check(lead):
        distance, address, pid, card_pid, lot, sold, reference = lead
        card = await retrieve_card(client, pid, address, card_pid)
        if not card:
            return None
        profile = comparison_profile(card)
        # A top-coded room field can't erase a conclusive area mismatch.
        candidate_area = sum(b["living_sqft"] for b in card["buildings"])
        delta = (candidate_area - subject_area) / subject_area
        if len(card["buildings"]) != len(subject_buildings):
            reason = "different_building_count"
        elif abs(delta) > SIZE_TOLERANCE:
            reason = "outside_living_area_tolerance"
        elif not lot:
            return None
        elif abs(lot - subject_lot) > .30 * subject_lot:
            reason = "outside_lot_area_tolerance"
        elif not profile or not subject_profile:
            return None
        elif (abs(profile["reported_beds"] - subject_profile["reported_beds"]) > 1
                or abs(profile["reported_full_baths"] - subject_profile["reported_full_baths"]) > 1
                or abs(profile["reported_half_baths"] - subject_profile["reported_half_baths"]) > 1):
            reason = "different_room_counts"
        else:
            return {"reason": "needs_deed_and_condition", "address": address,
                    "source_url": card["source_url"], "distance_miles": round(distance, 3),
                    "assessor_living_sqft": candidate_area, "assessor_sale_date": sold.isoformat(),
                    "assessor_deed_reference": (f"{reference[0]}/{reference[1]}" if reference else None)}
        return {"reason": reason, "address": address, "source_url": card["source_url"],
                "distance_miles": round(distance, 3),
                "living_area_difference_pct": round(delta * 100, 1)}
    budget = 6
    reviews = await asyncio.gather(*(check(lead) for lead in ordered[:budget]), return_exceptions=True)
    further_review = max(0, len(ordered) - budget) + len(ambiguous)
    for review in reviews:
        if not isinstance(review, dict):
            further_review += 1
        elif review["reason"] == "needs_deed_and_condition":
            screened += 1
            pending.append(review)
            further_review += 1
        else:
            screened += 1
            rejected.append(review)
    return {**source, "status": "checked", "indexed_leads": len(leads),
            "screened_cards": screened, "further_review": further_review,
            "nearest_exclusion": rejected[0] if rejected else None, "matching_leads": pending[:4]}


# Reviewed Middlesex South Recorded Land index entries, not deed-image or
# market-condition reviews. Keep these out of the valuation registry.
_CONTEXT_DEEDS = {
    ("12-B-33", registry.address_key("53 Paulina St"), (84894, 222)):
        ("2025-11-18", 1400000, 141540),
    ("11-G-10", registry.address_key("1097 Broadway"), (84255, 501)):
        ("2025-06-20", 1759200, 70634),
    ("11-D-28", registry.address_key("23 Packard Ave"), (82934, 50)):
        ("2024-06-26", 1700000, 68734),
}
_CONTEXT_DEED_SOURCE = "https://www.masslandrecords.com/MiddlesexSouth/D/Default.aspx"


def context_deed(pid, address, reference, assessor_date, assessor_price):
    evidence = _CONTEXT_DEEDS.get((pid, registry.address_key(address), reference))
    if evidence is None or evidence[:2] != (assessor_date, assessor_price):
        return None
    return {"status": "index_matched", "recorded_date": evidence[0],
            "consideration": evidence[1], "document_number": evidence[2],
            "source_url": _CONTEXT_DEED_SOURCE}


async def nearby_multifamily_context(client, parcel, polygon, latitude, subject_card_task, today=None):
    """Find close size matches in a separate, non-valuation single-building cohort."""
    import asyncio
    from municipal_zoning import lonlat_geometry
    from somerville_assessor import comparison_profile, retrieve_card

    source = {"source_url": GIS, "status": "unavailable", "entries": []}
    if polygon is None or not polygon.is_valid or polygon.is_empty:
        return source
    subject = await asyncio.shield(subject_card_task)
    target = comparison_profile(subject)
    lot = parcel.get("gis_area_sqft_approx")
    if (not target or target["living_sqft"] <= 0 or len(subject["buildings"]) < 2
            or type(lot) not in (int, float) or not 0 < lot < 1e9):
        return source
    center = lonlat_geometry(polygon, latitude).centroid
    today = today or date.today()
    start = (today - timedelta(days=1096)).isoformat()
    minimum = ceil(target["living_sqft"] * .85)
    maximum = floor(target["living_sqft"] * 1.15)
    radius, limit = .5, 101
    # A bounding square is applied server-side; exact center distance below
    # determines whether a lead falls inside the two display rings.
    dx, dy = radius / (68 * cos(radians(center.y))), radius / 68
    data = await query(client, {
        "where": ("PolyType = 'PARCEL' AND PCC IN ('1040','1050') AND SALE_VALID = 'Q'"
                  f" AND SALE_PRICE >= 10000 AND SALE_DATE >= timestamp '{start} 00:00:00'"
                  f" AND LIVING_AREA BETWEEN {minimum} AND {maximum}"),
        "outFields": "MBL,TaxParMBL,AddNum,Street,PCC,SALE_DATE,SALE_PRICE,SALE_VALID,AV_PID,BOOK_PAGE",
        "geometry": f"{center.x-dx},{center.y-dy},{center.x+dx},{center.y+dy}", "inSR": 4326,
        "geometryType": "esriGeometryEnvelope", "spatialRel": "esriSpatialRelIntersects",
        "outSR": 4326, "returnGeometry": "true", "resultRecordCount": limit,
    })
    if data.get("exceededTransferLimit") or len(data["features"]) >= limit:
        return {**source, "status": "limited"}
    leads, duplicates = {}, set()
    for item in data["features"]:
        raw = item.get("attributes") or {}
        pid, code = raw.get("MBL"), raw.get("PCC")
        if (not pid or pid != raw.get("TaxParMBL") or pid == parcel.get("parcel_number")
                or code not in {"1040", "1050"} or raw.get("SALE_VALID") != "Q"):
            continue
        if pid in leads:
            duplicates.add(pid)
            continue
        point, size = candidate_point(item), parcel_area_sqft(item)
        sold = boston.sale_date(raw.get("SALE_DATE"))
        reference = registry.reference_pair(raw.get("BOOK_PAGE"))
        if (not point or not size or abs(size - lot) > .30 * lot or not sold
                or not 0 <= (today - sold).days <= 1096 or not reference
                or not raw.get("AddNum") or not raw.get("Street")):
            continue
        x, y = radians(point[0] - center.x), radians(point[1] - center.y)
        h = sin(y / 2)**2 + cos(radians(center.y)) * cos(radians(point[1])) * sin(x / 2)**2
        miles = 2 * 3958.8 * asin(sqrt(max(0, min(1, h))))
        if miles <= radius:
            leads[pid] = (miles, pid, f"{raw['AddNum']} {raw['Street']}", raw.get("AV_PID"),
                          code, sold, reference, size, raw.get("SALE_PRICE"))
    ordered = sorted(row for pid, row in leads.items() if pid not in duplicates)[:10]

    async def review(lead):
        miles, pid, address, card_pid, code, sold, reference, size, reported_price = lead
        card = await retrieve_card(client, pid, address, card_pid, allow_single=True)
        profile = comparison_profile(card)
        if not card:
            return "card_unavailable"
        if (len(card["buildings"]) != 1 or not profile
                or not minimum <= profile["living_sqft"] <= maximum
                or abs(profile["reported_beds"] - target["reported_beds"]) > 1
                or abs(profile["reported_full_baths"] - target["reported_full_baths"]) > 2):
            return None
        deed = context_deed(pid, address, reference, sold.isoformat(), reported_price)
        return {"address": address.title(), "distance_miles": round(miles, 3),
                **({"context_deed": deed} if deed else {}),
                "assessor_class": CLASSES[code], "assessor_living_sqft": profile["living_sqft"],
                "mapped_lot_sqft_approx": round(size), "beds_reported": profile["reported_beds"],
                "full_baths_reported": profile["reported_full_baths"],
                "half_baths_reported": profile["reported_half_baths"], "assessor_sale_date": sold.isoformat(),
                "inside_quarter_mile": miles <= .25,
                "book": reference[0], "page": reference[1], "source_url": card["source_url"]}

    checked = await asyncio.gather(*(review(row) for row in ordered), return_exceptions=True)
    entries = [row for row in checked if isinstance(row, dict)]
    first_ring = [row for row in entries if row["inside_quarter_mile"]]
    incomplete = (len(leads) - len(duplicates) > len(ordered)
                  or any(isinstance(row, Exception) or row == "card_unavailable" for row in checked))
    return {**source, "status": "checked", "entries": (first_ring if len(first_ring) >= 3 else entries)[:4],
            "radius_miles": .25 if len(first_ring) >= 3 else .5, "card_review_incomplete": incomplete}
