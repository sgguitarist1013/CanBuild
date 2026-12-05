"""Find nearby city assessment condo leads; never verify a deed or project value."""
import asyncio
from datetime import date, timedelta
from math import asin, cos, radians, sin, sqrt
import re
from urllib.parse import urlencode

import httpx

from cambridge_parcels import ASSESSOR, ASSESSOR_SOURCE, split_address
from permit_research import CAMBRIDGE_CO_API, CAMBRIDGE_HOUSING_API
from registry import reference_pair
from la3_evidence import reviewed_transfer, hunting_finished_lead_history

PAST_ASSESSORS = "https://data.cambridgema.gov/resource/eey2-rv59.json"
MAX_ROWS = 500
TIMEOUT = httpx.Timeout(12, connect=3)
FIELDS = (
    "gisid,map_lot,bldgnum,address,unit,latitude,longitude,stateclasscode,saleprice,book_page,"
    "saledate,interior_livingarea,interior_bedrooms,interior_fullbaths,interior_halfbaths,"
    "condition_yearbuilt,finishedbasementgross,yearofassessment"
)


def _integer(raw):
    if isinstance(raw, bool) or not re.fullmatch(r"\d{1,9}", str(raw if raw is not None else "")):
        return None
    return int(raw)


def _distance(lat1, lon1, lat2, lon2):
    a, b, c, d = map(radians, (lat1, lon1, lat2, lon2))
    return 3958.76 * 2 * asin(sqrt(min(1, sin((c-a)/2)**2 + cos(a)*cos(c)*sin((d-b)/2)**2)))


def _lead(row, *, parcel, lat, lon, beds, area, cutoff, today):
    parent, key, unit = (str(row.get(k) or "").strip() for k in ("gisid", "map_lot", "unit"))
    address = str(row.get("address") or "").strip()
    if (not re.fullmatch(r"[0-9A-Za-z-]{1,40}", key) or not parent or parent == parcel
            or not key.startswith(parent + "-") or
            not unit or len(unit) > 32 or not address or len(address) > 120 or
            str(row.get("yearofassessment")) != "2027" or str(row.get("stateclasscode")) != "102"):
        return None
    y, x = float(row["latitude"]), float(row["longitude"])
    if not 42.30 < y < 42.45 or not -71.25 < x < -71.02:
        return None
    when = date.fromisoformat(row["saledate"].split("T", 1)[0])
    price, size, room_count = (_integer(row.get(k)) for k in
                              ("saleprice", "interior_livingarea", "interior_bedrooms"))
    ref = reference_pair(row.get("book_page"))
    if (not cutoff <= when <= today or not price or price < 100_000 or not size
            or abs(size-area)*100 > area*15 or room_count != beds or not ref):
        return None
    return {
        "parent_parcel": parent, "unit_parcel": key, "address": address, "unit": unit,
        "distance_miles": _distance(lat, lon, y, x), "assessor_sale_date": when.isoformat(),
        "assessor_sale_price": price, "assessor_book_page": row["book_page"],
        "assessor_living_sqft": size, "beds": room_count,
        "full_baths": _integer(row.get("interior_fullbaths")),
        "half_baths": _integer(row.get("interior_halfbaths")),
        "assessor_year_built": _integer(row.get("condition_yearbuilt")),
        "reported_finished_basement_gross_sqft": _integer(row.get("finishedbasementgross")),
        "deed_status": "unreviewed",
    }


async def _find_many(client, *, parcel, lat, lon, targets, today=None):
    """Fetch one bounded City snapshot, then apply each target independently."""
    if (not isinstance(parcel, str) or not parcel or not 1 <= len(targets) <= 3
            or any(type(beds) is not int or not 1 <= beds <= 6
                   or type(area) is not int or not 300 <= area <= 5000 for beds, area in targets)
            or type(lat) not in (int, float) or type(lon) not in (int, float)
            or not 42.30 < lat < 42.45 or not -71.25 < lon < -71.02):
        raise ValueError("A verified Cambridge parcel, location, and target unit mix are required.")
    today = today or date.today()
    cutoff = today - timedelta(days=1096)
    bands = " OR ".join(
        f"(interior_bedrooms={beds} AND interior_livingarea between {(area*85+99)//100} and {area*115//100})"
        for beds, area in targets
    )
    where = (f"latitude between {lat-.008:.7f} and {lat+.008:.7f} AND "
             f"longitude between {lon-.011:.7f} and {lon+.011:.7f} AND "
             f"saledate >= '{cutoff.isoformat()}T00:00:00' AND saleprice>=100000 "
             f"AND stateclasscode='102' AND ({bands}) AND yearofassessment=2027")

    def empty(status="unavailable"):
        return [{"status": status, "source_url": ASSESSOR_SOURCE, "leads": []} for _ in targets]

    try:
        response = await client.get(ASSESSOR, params={
            "$where": where, "$select": FIELDS, "$limit": MAX_ROWS, "$order": "map_lot,bldgnum",
        }, timeout=TIMEOUT)
        response.raise_for_status()
        rows = response.json()
    except (httpx.HTTPError, ValueError, TypeError):
        return empty()
    if not isinstance(rows, list):
        return empty()
    if len(rows) >= MAX_ROWS:
        return empty("bounded_query_incomplete")

    # A duplicate account remains ambiguous even if its rows straddle two
    # size bands. Do not let either band silently select just one building.
    accounts, duplicates = {}, set()
    for row in rows:
        if isinstance(row, dict):
            key = str(row.get("map_lot") or "").strip()
            if key in accounts:
                duplicates.add(key)
            accounts[key] = row
    results = empty("assessor_leads_only")
    for target, result in zip(targets, results):
        beds, area = target
        candidates = []
        for key, row in accounts.items():
            if key in duplicates:
                continue
            try:
                item = _lead(row, parcel=parcel, lat=lat, lon=lon, beds=beds, area=area,
                             cutoff=cutoff, today=today)
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
            if item is not None and item["distance_miles"] <= .5:
                candidates.append(item)
        result["leads"] = sorted(candidates, key=lambda x: (x["distance_miles"], x["unit_parcel"]))
    return results


async def find(client, *, parcel, lat, lon, beds, area, today=None):
    """One proposed unit size; only assessor leads, not verified comparables."""
    return (await _find_many(client, parcel=parcel, lat=lat, lon=lon,
                             targets=((beds, area),), today=today))[0]


def hunting_research_targets(parcel, civic_address):
    """The documented concept sizes for this case, never a proposed program for another parcel."""
    number, street = split_address(str(civic_address or "").split(",", 1)[0])
    if parcel == "36-13" and street == ["HUNTING", "STREET"] and number in {"21", "23", "21-23"}:
        return ((1, 650), (1, 700), (2, 900))
    return ()


def _public_group(result, beds, area, *, selection_limit=4):
    grouped = {"beds": beds, "example_living_sqft": area, "status": result["status"], "records": []}
    if result["status"] != "assessor_leads_only":
        return grouped
    candidates = result["leads"]
    close_parents = {row["parent_parcel"] for row in candidates if row["distance_miles"] <= 0.25}
    radius = 0.25 if len(close_parents) >= 3 else 0.5
    seen = set()
    picked = []
    for row in candidates:
        distance = row["distance_miles"]
        parent = row["parent_parcel"]
        if distance > radius or parent in seen:
            continue
        seen.add(parent)
        if len(picked) >= selection_limit:
            continue
        picked.append(_public_row(row))
    return {**grouped, "records": picked, "radius_miles": radius, "distinct_parent_parcels": len(seen)}


def _public_row(row):
    book, page = reference_pair(row["assessor_book_page"])
    key = row["unit_parcel"]
    fields = ("parent_parcel", "unit_parcel", "address", "unit", "assessor_sale_date",
              "assessor_living_sqft", "beds", "full_baths", "half_baths", "assessor_year_built")
    state_sale = reviewed_transfer("Cambridge", key, row["address"], row["assessor_sale_date"],
                                   row["assessor_sale_price"], unit=row["unit"])
    return {**{field: row[field] for field in fields},
                   **({"la3_sale_context": state_sale} if state_sale else {}),
                   "distance_miles": round(row["distance_miles"], 3), "book": book, "page": page,
                   "assessor_record_url": ASSESSOR + "?" + urlencode({
                       "$where": f"map_lot='{key}' AND yearofassessment=2027",
                       "$select": ("map_lot,gisid,address,unit,book_page,saledate,interior_livingarea,"
                                   "interior_bedrooms,interior_fullbaths,interior_halfbaths,condition_yearbuilt"),
                   })}


def _civic(value):
    number, street = split_address(str(value or "").split(",", 1)[0])
    return number, tuple(street or ())


async def _project_rows(client, api, parcel_field, lots, select, *, fiscal_history=False):
    where = parcel_field + " IN (" + ",".join(f"'{lot}'" for lot in sorted(lots)) + ")"
    if fiscal_history:
        where += " AND yearofassessment between 2022 and 2026"
    try:
        async with asyncio.timeout(5):
            response = await client.get(api, params={"$where": where, "$select": select, "$limit": 241})
            response.raise_for_status()
            data = response.json()
            if isinstance(data, list) and len(data) < 241 and all(isinstance(row, dict) for row in data):
                return data
    except (TimeoutError, httpx.HTTPError, ValueError, TypeError):
        pass
    return []


def _project_context(lead, housing, occupancy):
    """Affirmative index evidence only: no proof of legal use, sale eligibility or scope of a unit."""
    lot, sale = lead["parent_parcel"], lead["assessor_sale_date"]
    address = _civic(lead["address"])
    if not all(address):
        return None
    # At this reviewed mixed-scope parent, the City's 35/37 occupancy index
    # cites the other structure's permit. A nominal civic match or a matching
    # year and dwelling count cannot establish the specific finished product.
    if lot == "40-14":
        return None
    projects = [r for r in housing if r.get("map_lot") == lot and _civic(r.get("address")) == address]
    starts = [r for r in projects if r.get("permit_type") == "New Construction"
              and _integer(r.get("prior_residential_units")) == 0]
    if len(starts) != 1:
        return None
    start = starts[0]
    project, order, year = (_integer(start.get(k)) for k in ("project_id", "permit_order", "year_permitted"))
    if not project or not order or not year or not 1996 <= year <= int(sale[:4]):
        return None
    steps = [r for r in projects if _integer(r.get("project_id")) == project]
    orders = [_integer(r.get("permit_order")) for r in steps]
    if not all(orders) or len(orders) != len(set(orders)):
        return None
    found = []
    for r in occupancy:
        if (r.get("mbl") != lot or _civic(r.get("full_address")) != address
                or r.get("permit_type") != "Certificate of Occupancy" or r.get("status") != "Complete"
                or r.get("insp_temporary") not in (None, False) or r.get("is_related_to_bldg_permit") is not True):
            continue
        scope = {"Floors/Units": "floors_or_units", "Entire Building": "entire_building"}.get(r.get("type_cert_occ"))
        ident, permit, units = (_integer(r.get(k)) for k in ("id", "bldg_permit_number", "num_residential_units"))
        try:
            issued = date.fromisoformat(str(r.get("issue_date")).split("T")[0])
            permit_date = date.fromisoformat(str(r.get("bldg_permit_issue_date")).split("T")[0])
        except ValueError:
            continue
        if not ident or not permit or not units or not scope or not (
            permit_date.year == year and permit_date <= issued and issued.isoformat() <= sale
        ):
            continue
        # Reconcile against the last same-project stage visible by certificate year,
        # not the sum of unit counts across demolition, construction and amendments.
        stages = [step for step in steps if (_integer(step.get("permit_order")) or 0) >= order
                  and year <= (_integer(step.get("year_permitted")) or 0) <= issued.year]
        final_stage = max(stages, key=lambda step: _integer(step["permit_order"]))
        if _integer(final_stage.get("permitted_residential_units")) != units:
            continue
        found.append({"status": "city_indexes_linked", "certificate_scope": scope,
                      "certificate_issue_date": issued.isoformat(),
                      "city_index_residential_units": units, "linked_building_permit": permit,
                      "project_source_url": CAMBRIDGE_HOUSING_API + "?" + urlencode(
                          {"$where": f"map_lot='{lot}' AND project_id={project}"}),
                      "occupancy_source_url": CAMBRIDGE_CO_API + "?" + urlencode({"$where": f"id='{ident}'"})})
    return found[0] if len(found) == 1 else None


def willow_parking_hearing(lead, context):
    """Scoping evidence for one exact condo; no conclusion on deeded rights."""
    if (lead.get("parent_parcel") != "36-14" or lead.get("unit_parcel") != "36-14-1"
            or lead.get("unit") != "1" or _civic(lead.get("address")) != ("145", ("WILLOW", "STREET"))
            or lead.get("assessor_sale_date") != "2024-04-05"
            or (lead.get("book"), lead.get("page")) != (82641, 125)
            or context.get("linked_building_permit") != 148371):
        return None
    city = "https://www.cambridgema.gov/-/media/files/inspectionalservicesdepartment/bza/"
    return {
        "status": "hearing_context_only", "original_case": "BZA-117337",
        "amended_case": "BZA-221566",
        "original_source_url": city + "2021transcripts/62421.pdf#page=84",
        "parking_testimony_url": city + "2023transcripts/062923.pdf#page=149",
        "amended_vote_url": city + "2023transcripts/062923.pdf#page=155",
        "plan_label_conflict_url": (
            "https://www.cambridgema.gov/citycalendar/-/media/4A986B0B0F7B453AAC98519CD9484B08.ashx#page=7"
        ),
    }


def cambridge_747_hearing(lead, context):
    """Separate project-level compliance votes from a verified condo transfer."""
    if (lead.get("parent_parcel"), lead.get("unit_parcel"), lead.get("unit"),
            _civic(lead.get("address")), lead.get("assessor_sale_date"),
            lead.get("book"), lead.get("page"), context.get("linked_building_permit")) != (
            "36-116", "36-116-3", "3", ("747", ("CAMBRIDGE", "STREET")), "2025-12-02", 84949, 528, 115390):
        return None
    return {
        "status": "mixed_use_hearing_context_only",
        "zoning_vote_url": "https://www.cambridgema.gov/-/media/files/inspectionalservicesdepartment/bza/2023transcripts/121423.pdf#page=27",
        "state_hearing_url": "https://www.mass.gov/doc/architectural-access-board-minutes-82624/download#page=2",
    }


async def _add_project_context(client, groups):
    leads = [r for group in groups for r in group["records"]
             if re.fullmatch(r"[0-9]+[A-Za-z]?-[0-9]+[A-Za-z]?", r["parent_parcel"])]
    lots = {r["parent_parcel"] for r in leads}
    if not lots:
        return
    housing, occupancy = await asyncio.gather(
        _project_rows(client, CAMBRIDGE_HOUSING_API, "map_lot", lots,
                      "map_lot,address,project_id,permit_order,year_permitted,permit_type,"
                      "prior_residential_units,permitted_residential_units"),
        _project_rows(client, CAMBRIDGE_CO_API, "mbl", lots,
                      "id,mbl,full_address,permit_type,status,insp_temporary,is_related_to_bldg_permit,type_cert_occ,"
                      "bldg_permit_number,bldg_permit_issue_date,issue_date,num_residential_units"),
    )
    for lead in leads:
        context = _project_context(lead, housing, occupancy)
        if context:
            lead["city_new_construction_context"] = context
            parking = willow_parking_hearing(lead, context)
            if parking:
                lead["city_parking_hearing_context"] = parking
            mixed_use = cambridge_747_hearing(lead, context)
            if mixed_use:
                lead["mixed_use_hearing_context"] = mixed_use


def prior_assessed_transfer(lead, rows):
    """Use an exact former snapshot as a warning, never as sale verification."""
    prior = {}
    seen = set()
    current_ref = (lead.get("book"), lead.get("page"))
    civic = _civic(lead.get("address"))
    current_date = lead["assessor_sale_date"]
    for r in rows:
        if (r.get("map_lot") != lead["unit_parcel"] or r.get("gisid") != lead["parent_parcel"]
                or _civic(r.get("address")) != civic or r.get("unit") != lead["unit"]
                or _integer(r.get("stateclasscode")) != 102):
            continue
        year = _integer(r.get("yearofassessment"))
        if year not in range(2022, 2027):
            continue
        if year in seen:
            return None
        seen.add(year)
        try:
            date_text = date.fromisoformat(str(r.get("saledate")).split("T", 1)[0]).isoformat()
        except ValueError:
            continue
        price = _integer(r.get("saleprice"))
        ref = reference_pair(r.get("book_page"))
        if date_text >= current_date or not price or price < 100_000 or not ref or ref == current_ref:
            continue
        if ref in prior and prior[ref] != date_text:
            return None
        prior[ref] = date_text
    if not prior:
        return None
    ref, when = max(prior.items(), key=lambda row: (row[1], row[0]))
    fields = "map_lot,gisid,address,unit,yearofassessment,stateclasscode,saledate,book_page"
    return {"status": "older_assessor_transfer", "prior_date_reported": when,
            "source_url": PAST_ASSESSORS + "?" + urlencode({
                "$where": f"map_lot='{lead['unit_parcel']}' AND (yearofassessment between 2022 and 2026)",
                "$select": fields}),
            "prior_book": ref[0], "prior_page": ref[1]}


def inclusionary_project_context(lead):
    """Report a documented project covenant, never infer this unit's status."""
    parent, address = lead["parent_parcel"], _civic(lead["address"])
    if parent == "81-20" and address == ("305", ("WEBSTER", "AVENUE")):
        return {"status": "known_project_covenant_only", "recorded_date_reported": "2017-08-11",
                "source_url": "https://www.cambridgema.gov/-/media/files/cdd/housing/trust/2021/8%2C-d-%2C25%2C-d-%2C2021/20210825trustmeetingmaterials.pdf#page=6"}
    if parent == "81-107" and address == ("1043-1065", ("CAMBRIDGE", "STREET")):
        return {"status": "known_project_covenant_only", "recorded_date_reported": "2022-05-04",
                "source_url": "https://www.cambridgema.gov/-/media/files/cdd/housing/trust/2024/11%2C-d-%2C21%2C-d-%2C2024/trust_materials_11_21_2024.pdf#page=9"}
    return None


async def _add_transfer_and_covenant_context(client, groups):
    leads = [r for g in groups if g.get("beds") == 1 for r in g["records"]
             if isinstance(r.get("unit_parcel"), str) and re.fullmatch(r"[0-9A-Za-z-]{1,40}", r["unit_parcel"])]
    if not leads:
        return
    fields = "map_lot,gisid,address,unit,yearofassessment,stateclasscode,saledate,book_page,saleprice"
    history = await _project_rows(client, PAST_ASSESSORS, "map_lot",
                                  {r["unit_parcel"] for r in leads}, fields, fiscal_history=True)
    for lead in leads:
        prior = prior_assessed_transfer(lead, history)
        if prior:
            lead["historical_transfer_context"] = prior
        inclusionary = inclusionary_project_context(lead)
        if inclusionary:
            lead["inclusionary_project_context"] = inclusionary


def reviewed_renovation_context(lead):
    """Exact reviewed unit reference, not a priced comp or new build."""
    if (lead.get("parent_parcel"), lead.get("unit_parcel"), lead.get("unit"),
            _civic(lead.get("address")), lead.get("assessor_sale_date"),
            lead.get("assessor_living_sqft"), lead.get("beds"),
            reference_pair(lead.get("assessor_book_page"))) != (
        "25-96", "25-96-2", "2", ("99", ("FIFTH", "STREET")), "2024-11-20", 578, 1, (83493, 170)
    ):
        return None
    alterations = "https://data.cambridgema.gov/resource/qu2z-8suj.json?"
    return {
        "status": "reviewed_renovation_reference_only",
        "permit_alias": "120 Thorndike St",
        "whole_building_index_date": "2024-11-12",
        "alteration_source_url": alterations + urlencode({"$where": "id='232831' AND mbl='25-96'"}),
        "occupancy_source_url": CAMBRIDGE_CO_API + "?" + urlencode({"$where": "id='1141704' AND mbl='25-96'"}),
        "unit_card_url": "https://www.cambridgema.gov/propertydatabase/207556",
        "later_work_source_url": alterations + urlencode({"$where": "id='1153888' AND mbl='25-96'"}),
    }


def _reviewed_renovation_leads(result, already_shown):
    """Allow a source-backed wider lead without displacing tighter records."""
    if result["status"] != "assessor_leads_only":
        return []
    references = []
    for lead in result["leads"]:
        if lead.get("unit_parcel") in already_shown or not 0 <= lead["distance_miles"] <= .5:
            continue
        context = reviewed_renovation_context(lead)
        if context:
            references.append({**_public_row(lead), "city_renovation_context": context})
    return references[:2]


async def assessor_sale_date_vintage(client, *, today):
    """Newest reported date in the citywide source query, not market coverage."""
    params = {
        "$select": "max(saledate) AS newest_reported_sale_date",
        "$where": ("yearofassessment=2027 AND stateclasscode='102' AND saleprice>=100000 "
                   f"AND saledate < '{(today + timedelta(days=1)).isoformat()}T00:00:00'"),
    }
    try:
        async with asyncio.timeout(4):
            response = await client.get(ASSESSOR, params=params, timeout=TIMEOUT)
            response.raise_for_status()
            rows = response.json()
        if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
            return None
        value = rows[0].get("newest_reported_sale_date")
        if not isinstance(value, str):
            return None
        newest = date.fromisoformat(value.split("T", 1)[0])
        if not date(1900, 1, 1) <= newest <= today:
            return None
    except (httpx.HTTPError, TimeoutError, ValueError, TypeError):
        return None
    return {"fiscal_year": 2027, "citywide_latest_reported_date": newest.isoformat(),
            "source_url": ASSESSOR + "?" + urlencode(params)}


async def hunting_public_research(client, parcel, civic_address, lat, lon):
    targets = hunting_research_targets(parcel, civic_address)
    if not targets:
        return {"status": "unavailable", "parcel_number": parcel,
                "source_url": ASSESSOR_SOURCE, "groups": []}
    today = date.today()
    groups, vintage = await asyncio.gather(
        _find_many(client, parcel=parcel, lat=lat, lon=lon, targets=targets, today=today),
        assessor_sale_date_vintage(client, today=today),
    )
    # Consult a bounded set of additional records inside the same chosen
    # ring before capping the display; closer existing condos must not use
    # every slot if a nearby, City-supported new-build lead is available.
    public_groups = [_public_group(g, *target, selection_limit=12) for g, target in zip(groups, targets)]
    await asyncio.gather(_add_project_context(client, public_groups),
                         _add_transfer_and_covenant_context(client, public_groups))
    for group, source in zip(public_groups, groups):
        group["records"].sort(key=lambda lead: "city_new_construction_context" not in lead)
        group["records"] = group["records"][:4]
        renovation_references = _reviewed_renovation_leads(
            source, {r.get("unit_parcel") for r in group["records"]},
        )
        if renovation_references:
            group["reviewed_renovation_references"] = renovation_references
    return {"status": "research_only" if any(g["status"] == "assessor_leads_only" for g in groups) else "unavailable",
            "parcel_number": parcel, "source_url": ASSESSOR_SOURCE,
            "groups": public_groups, "assessor_snapshot_vintage": vintage,
            "independent_state_transfer_leads": hunting_finished_lead_history()}
