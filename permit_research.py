"""Read-only, source-linked municipal permit history."""
import asyncio
from datetime import date
import re
from urllib.parse import urlencode, urlsplit

import httpx

from cambridge_parcels import split_address as cambridge_address
from parcel_engine import street_tokens
import somerville_decisions

BOSTON_DATA = "https://data.boston.gov/dataset/approved-building-permits"
BOSTON_SQL = "https://data.boston.gov/api/3/action/datastore_search_sql"
BOSTON_TABLE = "6ddcd912-32a0-43df-9908-63574f8c7e77"
CAMBRIDGE_DATA = "https://data.cambridgema.gov/d/3wsm-e5jx"
CAMBRIDGE_API = "https://data.cambridgema.gov/resource/3wsm-e5jx.json"
CAMBRIDGE_CO_API = "https://data.cambridgema.gov/resource/qwvv-deed.json"
CAMBRIDGE_CO_DATA = "https://data.cambridgema.gov/d/qwvv-deed"
CAMBRIDGE_ALTERATIONS_API = "https://data.cambridgema.gov/resource/qu2z-8suj.json"
CAMBRIDGE_ALTERATIONS_DATA = "https://data.cambridgema.gov/d/qu2z-8suj"
CAMBRIDGE_HOUSING_API = "https://data.cambridgema.gov/resource/6nxj-uqfe.json"
CAMBRIDGE_HOUSING_DATA = "https://data.cambridgema.gov/d/6nxj-uqfe"
CAMBRIDGE_ELECTRICAL_API = "https://data.cambridgema.gov/resource/hvtc-3ab9.json"
CAMBRIDGE_ELECTRICAL_DATA = "https://data.cambridgema.gov/d/hvtc-3ab9"
SOMERVILLE_CURRENT = "https://data.somervillema.gov/d/nneb-s3f7"
SOMERVILLE_CURRENT_API = "https://data.somervillema.gov/resource/nneb-s3f7.json"
SOMERVILLE_DATA = "https://data.somervillema.gov/d/vxgw-vmky"
SOMERVILLE_API = "https://data.somervillema.gov/resource/vxgw-vmky.json"
SOMERVILLE_ARCHIVE_GUIDE = ("https://somervillepubliclibrary.org/books-movies-music-etc/"
                           "local-history-collection/researching-homes-at-the-library/")
SOMERVILLE_HISTORICAL_COVERAGE = {
    # Verified with min(issue_date) on the City's historical permit extract
    # and min(application_date) on the City's current occupancy entries.
    "historical_index_earliest_observed_issue_date": "2014-05-21",
    "occupancy_index_earliest_observed_application_date": "2014-05-22",
    "observed_on": "2026-12-01",
    "archive_guide_url": SOMERVILLE_ARCHIVE_GUIDE,
}

SOURCES = {
    "BOSTON": (BOSTON_DATA, "https://www.boston.gov/departments/inspectional-services/how-find-historical-permit-records",
               "The city publishes approved building permits issued after December 15, 2009."),
    "CAMBRIDGE": (CAMBRIDGE_DATA, "https://www.cambridgema.gov/inspection/codesandmaps/recordsandarchives",
                  "The city’s Permit Finder combines multiple permit types and is updated on a published schedule."),
    "SOMERVILLE": (SOMERVILLE_CURRENT, "https://www.somervillema.gov/citizenserve",
                   "City application index and historical permits are not a complete building file or proof of legal occupancy."),
}


def coverage(city):
    source = SOURCES.get(city.upper())
    if not source:
        return None
    return {"source_url": source[0], "official_lookup_url": source[1], "coverage_note": source[2]}


def permit_date(value):
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return None


def compact(value, limit):
    return " ".join(str(value or "").split())[:limit]


def record(identifier, permit_type, address, issued, status, source, description=None):
    return {
        "permit_id": compact(identifier, 80), "permit_type": compact(permit_type, 110),
        "address": compact(address, 180), "issued_on": permit_date(issued),
        "reported_status": compact(status, 80), "description": compact(description, 350),
        "source_url": source,
    }


def prioritize(records):
    material = re.compile(r"addition|alteration|new construction|occupancy|demolition|zoning appeal|conversion|long form|back\s?yard cottage|foundation|gut renovation", re.I)
    # Keep independently linked scopes visible, even if newer trade records
    # repeat "new construction" or "foundation" in a work description.
    def relevance(row):
        evidence = row.get("construction_evidence") or {}
        if evidence.get("related_construction_applications"):
            return 0
        if evidence or "occupancy" in row["permit_type"].casefold():
            return 1
        return 2 if material.search(row["permit_type"] + " " + row["description"]) else 3

    rows = sorted(records, key=lambda row: row["issued_on"] or "", reverse=True)
    rows.sort(key=relevance)
    return rows[:8]


async def rows(client, url, params):
    response = await client.get(url, params=params, timeout=httpx.Timeout(9, connect=4))
    response.raise_for_status()
    data = response.json()
    if url == BOSTON_SQL:
        if not isinstance(data, dict) or not data.get("success"):
            raise ValueError("Boston permit source unavailable")
        data = data.get("result", {}).get("records")
    if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
        raise ValueError("Permit records unavailable")
    return data


async def boston_permits(client, parcel):
    if not re.fullmatch(r"\d{10}", parcel):
        return None, "Boston permit matching needs a ten-digit city assessor parcel ID."
    sql = (
        f'SELECT permitnumber, permittypedescr, description, issued_date, status, address, parcel_id FROM "{BOSTON_TABLE}" '
        f'WHERE parcel_id = {int(parcel)} ORDER BY issued_date DESC NULLS LAST LIMIT 51'
    )
    data = await rows(client, BOSTON_SQL, {"sql": sql})
    found = [record(r.get("permitnumber"), r.get("permittypedescr"), r.get("address"),
                    r.get("issued_date"), r.get("status"), BOSTON_DATA, r.get("description"))
             for r in data if str(r.get("parcel_id")) == str(int(parcel)) and r.get("permitnumber")]
    return found, "Matched by Boston assessor parcel ID."


def cambridge_link(value):
    if not isinstance(value, dict):
        return CAMBRIDGE_DATA
    url = value.get("url")
    if not isinstance(url, str):
        return CAMBRIDGE_DATA
    parsed = urlsplit(url)
    if parsed.scheme == "https" and parsed.netloc == "data.cambridgema.gov" and re.fullmatch(r"/resource/[a-z0-9]{4}-[a-z0-9]{4}\.json", parsed.path):
        return url
    return CAMBRIDGE_DATA


async def cambridge_permits(client, parcel):
    if not re.fullmatch(r"[0-9]+[A-Za-z]?-[0-9]+[A-Za-z]?", parcel):
        return None, "Cambridge permit matching needs a city map and lot identifier."
    data = await rows(client, CAMBRIDGE_API, {"$select": "full_address,permit_type,id,mbl,issue_date,status,specific_url",
        "$where": f"mbl='{parcel}'", "$order": "issue_date DESC NULL LAST,id DESC", "$limit": 51})
    found = [record(r.get("id"), r.get("permit_type"), r.get("full_address"), r.get("issue_date"),
                    r.get("status"), cambridge_link(r.get("specific_url")))
             for r in data if r.get("mbl") == parcel and r.get("id")]
    return found, "Matched by Cambridge map and lot."


def _cambridge_typed_identity(address, parcel):
    n, st = cambridge_address(address.split(",", 1)[0])
    if n and st and re.fullmatch(r"[0-9]+[A-Za-z]?-[0-9]+[A-Za-z]?", parcel):
        return {n, *n.split("-")}, st
    return None


def _cambridge_typed_address(row, parcel, identity, kind):
    if row.get("mbl") != parcel or row.get("permit_type") != kind:
        return None
    addr = compact(row.get("full_address"), 180).split(",", 1)[0]
    n, st = cambridge_address(addr)
    return addr if n in identity[0] and st == identity[1] else None


def _cambridge_whole_number(value, upper):
    value = str(value)
    return int(value) if re.fullmatch(r"[0-9]{1,10}", value) and 0 < int(value) <= upper else None


async def cambridge_typed_index(client, address, parcel, *, certificate):
    identity = _cambridge_typed_identity(address, parcel)
    source = CAMBRIDGE_CO_DATA if certificate else CAMBRIDGE_ALTERATIONS_DATA
    empty = {"status": "needs_identity", "entries": [], "source_url": source}
    if not identity:
        return empty
    api = CAMBRIDGE_CO_API if certificate else CAMBRIDGE_ALTERATIONS_API
    kind = "Certificate of Occupancy" if certificate else "Building: Alteration and Addition"
    fields = ("num_residential_units,bldg_permit_number,type_cert_occ,insp_temporary" if certificate else
              "isd_approved_description,current_number_of_dwelling,total_cost")
    try:
        data = await rows(client, api, {"$select": "id,full_address,mbl,permit_type,issue_date,status," + fields,
            "$where": f"mbl='{parcel}'", "$order": "issue_date DESC NULL LAST,id DESC", "$limit": 51})
    except (httpx.HTTPError, TypeError, ValueError):
        return {**empty, "status": "unavailable"}
    unique = {}
    for row in data:
        addr = _cambridge_typed_address(row, parcel, identity, kind)
        identifier = str(row.get("id") or "")
        if not addr or not re.fullmatch(r"[0-9]{1,12}", identifier):
            continue
        issued = permit_date(row.get("issue_date"))
        status = compact(row.get("status"), 80)
        source_link = api + "?" + urlencode({"$where": f"id='{identifier}'"})
        is_issued = bool(issued and issued <= date.today().isoformat()
                         and (status.casefold() == "complete" if certificate else status.casefold() in {"active", "complete"}))
        result = {"id": identifier, "address": addr, "date": issued, "status": status, "source_url": source_link,
            "classification": "issued_index_entry" if is_issued else "not_confirmed_issued"}
        if is_issued and certificate:
            result["city_index_residential_units"] = _cambridge_whole_number(row.get("num_residential_units"), 10000)
            scope = {"entire building": "entire_building", "floors/units": "floors_or_units"}.get(
                compact(row.get("type_cert_occ"), 80).casefold())
            if scope:
                result["certificate_scope"] = scope
            if row.get("insp_temporary") is True:
                result["temporary_index_flag"] = True
            pid = compact(row.get("bldg_permit_number"), 40)
            if re.fullmatch(r"[A-Za-z0-9-]{1,40}", pid):
                result["linked_building_permit"] = pid
        elif is_issued:
            result["approved_work"] = compact(row.get("isd_approved_description"), 350)
            result["applicant_reported_existing_dwellings"] = _cambridge_whole_number(row.get("current_number_of_dwelling"), 10000)
            raw_cost = str(row.get("total_cost") or "")
            if re.fullmatch(r"[0-9]{1,10}(?:\.00)?", raw_cost):
                result["declared_estimate"] = _cambridge_whole_number(raw_cost.split(".")[0], 1_000_000_000)
        if identifier in unique and unique[identifier] != result:
            result = {"id": identifier, "status": "", "date": None,
                      "classification": "conflicting_index_entries", "source_url": source_link}
        unique[identifier] = result
    if len(data) >= 51:
        return {**empty, "status": "limited"}
    return {**empty, "status": "found" if unique else "no_matches", "entries": list(unique.values())[:8]}


async def cambridge_housing_index(client, address, parcel):
    """Housing-unit-changing permit history. Individual rows are not additive."""
    identity = _cambridge_typed_identity(address, parcel)
    empty = {"status": "needs_identity", "entries": [], "source_url": CAMBRIDGE_HOUSING_DATA}
    if not identity:
        return empty
    try:
        data = await rows(client, CAMBRIDGE_HOUSING_API, {
            "$select": ("project_id,permit_order,address,map_lot,year_permitted,permit_type,"
                        "prior_residential_units,permitted_residential_units,project_description"),
            "$where": f"map_lot='{parcel}'", "$order": "year_permitted DESC,project_id,permit_order",
            "$limit": 51,
        })
    except (httpx.HTTPError, TypeError, ValueError):
        return {**empty, "status": "unavailable"}
    if len(data) >= 51:
        return {**empty, "status": "limited"}

    def unit(value):
        value = str(value)
        return int(value) if re.fullmatch(r"[0-9]{1,4}", value) else None

    found, conflicts = {}, set()
    incomplete_projects = set()
    for row in data:
        if row.get("map_lot") != parcel:
            continue
        project = _cambridge_whole_number(row.get("project_id"), 1_000_000_000)
        if project is None:
            continue
        civic = compact(row.get("address"), 180).split(",", 1)[0]
        n, st = cambridge_address(civic)
        if n not in identity[0] or st != identity[1]:
            incomplete_projects.add(project)
            continue
        order = _cambridge_whole_number(row.get("permit_order"), 1_000_000)
        year = _cambridge_whole_number(row.get("year_permitted"), date.today().year)
        if order is None or year is None or year < 1996:
            incomplete_projects.add(project)
            continue
        key = (project, order)
        entry = {"project_id": project, "permit_order": order, "address": civic, "year": year,
                "permit_type": compact(row.get("permit_type"), 110),
                "work_description": compact(row.get("project_description"), 350),
                "prior_units_in_city_row": unit(row.get("prior_residential_units")),
                "permitted_units_in_city_row": unit(row.get("permitted_residential_units")),
                "source_url": CAMBRIDGE_HOUSING_API + "?" + urlencode(
                    {"$where": f"map_lot='{parcel}' AND project_id={project} AND permit_order={order}"})}
        if key in found and found[key] != entry:
            conflicts.add(key)
            incomplete_projects.add(project)
        found[key] = entry
    entries = [row for key, row in found.items() if key not in conflicts][:8]
    sequences = []
    for project in sorted({row["project_id"] for row in entries} - incomplete_projects):
        stages = sorted((row for row in entries if row["project_id"] == project), key=lambda r: r["permit_order"])
        if (not 2 <= len(stages) <= 4
                or len(stages) != sum(key[0] == project for key in found)
                or [row["permit_order"] for row in stages] != list(range(1, len(stages) + 1))
                or any(row["prior_units_in_city_row"] is None or row["permitted_units_in_city_row"] is None
                       for row in stages)
                or any(previous["permitted_units_in_city_row"] != next_row["prior_units_in_city_row"]
                       or previous["year"] > next_row["year"] for previous, next_row in zip(stages, stages[1:]))):
            continue
        sequences.append({"project_id": project, "basis": "linked_city_permit_rows_not_occupancy",
                          "reported_units_by_stage": [stages[0]["prior_units_in_city_row"],
                                                      *(row["permitted_units_in_city_row"] for row in stages)]})
    return {**empty, "status": "found" if entries else "conflicting" if conflicts else "no_matches",
            "entries": entries, "indexed_permit_sequences": sequences}


async def cambridge_electrical_index(client, address, parcel):
    """Retain completed, building-linked service work as trade evidence only."""
    identity = _cambridge_typed_identity(address, parcel)
    empty = {"status": "needs_identity", "entries": [], "source_url": CAMBRIDGE_ELECTRICAL_DATA}
    if not identity:
        return empty
    try:
        data = await rows(client, CAMBRIDGE_ELECTRICAL_API, {
            "$select": ("id,full_address,mbl,permit_type,issue_date,status,building_permit,new_service,"
                        "estimated_value,proposed_work_description"),
            "$where": f"mbl='{parcel}' AND building_permit=true AND new_service=true",
            "$order": "issue_date DESC NULL LAST,id DESC", "$limit": 51,
        })
    except (httpx.HTTPError, TypeError, ValueError):
        return {**empty, "status": "unavailable"}
    if len(data) >= 51:
        return {**empty, "status": "limited"}
    found, conflicts = {}, set()
    for row in data:
        civic = _cambridge_typed_address(row, parcel, identity, "Electrical")
        identifier = str(row.get("id") or "")
        if not civic or not re.fullmatch(r"[0-9]{1,12}", identifier):
            continue
        issued = permit_date(row.get("issue_date"))
        work = compact(row.get("proposed_work_description"), 350)
        entry = None
        if (row.get("building_permit") is True and row.get("new_service") is True
                and compact(row.get("status"), 80).casefold() == "complete"
                and issued and issued <= date.today().isoformat() and work):
            amount = str(row.get("estimated_value") or "")
            estimated = (_cambridge_whole_number(amount.split(".")[0], 1_000_000_000)
                         if re.fullmatch(r"[0-9]{1,10}(?:\.00)?", amount) else None)
            entry = {"id": identifier, "address": civic, "issued_on": issued,
                     "applicant_trade_scope": work, "declared_electrical_estimate": estimated,
                     "source_url": CAMBRIDGE_ELECTRICAL_API + "?" + urlencode({"$where": f"id='{identifier}'"})}
        if identifier in found and found[identifier] != entry:
            conflicts.add(identifier)
        found[identifier] = entry
    entries = [r for k, r in found.items() if r is not None and k not in conflicts][:5]
    return {**empty, "status": "found" if entries else "conflicting" if conflicts else "no_matches",
            "entries": entries}


async def cambridge_history(client, report, address, parcel):
    general, occupancy, alterations, housing, electrical = await asyncio.gather(
        cambridge_permits(client, parcel),
        cambridge_typed_index(client, address, parcel, certificate=True),
        cambridge_typed_index(client, address, parcel, certificate=False),
        cambridge_housing_index(client, address, parcel),
        cambridge_electrical_index(client, address, parcel),
        return_exceptions=True,
    )
    if isinstance(general, Exception):
        found, match, state = [], "", "unavailable"
    else:
        found, match = general
        state = "needs_identity" if found is None else "found" if found else "no_matches"
    occupancy, alterations, housing, electrical = (
        {"status": "unavailable", "entries": [], "source_url": source}
        if isinstance(item, Exception) else item
        for item, source in zip((occupancy, alterations, housing, electrical),
                               (CAMBRIDGE_CO_DATA, CAMBRIDGE_ALTERATIONS_DATA, CAMBRIDGE_HOUSING_DATA,
                                CAMBRIDGE_ELECTRICAL_DATA))
    )
    checked = {x["status"] for x in (occupancy, alterations, housing, electrical)}
    if state != "found" and (checked & {"found", "limited"} or
                              (state == "unavailable" and checked & {"no_matches"})):
        state = "partial"
    seen = {(r["permit_type"], r["permit_id"]): r for r in found or []}
    return {**report, "status": state, "records": prioritize(list(seen.values())),
            "match_note": match, "checked_on": date.today().isoformat(),
            "occupancy_index": occupancy, "cambridge_alteration_index": alterations,
            "cambridge_housing_index": housing, "cambridge_electrical_index": electrical}


async def somerville_permits(client, address):
    street = street_tokens(address.split(",", 1)[0])
    if len(street) < 2 or not re.fullmatch(r"[0-9]+[A-Z]?", street[0]):
        return None, "Somerville permit matching needs a street number and street name."
    # Broad street prefix allows the source to use its own suffix abbreviation.
    # An exact normalized street address is still required for every returned row.
    prefix = " ".join(street[:2]).replace("'", "''")
    data = await rows(client, SOMERVILLE_API, {"$select": "address,type,id,issue_date,status,work",
        "$where": f"upper(address) like '{prefix}%'", "$order": "issue_date DESC,id DESC", "$limit": 51})
    found = [record(r.get("id"), r.get("type"), r.get("address"), r.get("issue_date"),
                    r.get("status"), SOMERVILLE_DATA, r.get("work"))
             for r in data if street_tokens(str(r.get("address") or "").split(",", 1)[0]) == street and r.get("id")]
    return found, len(data) >= 51


def somerville_parcel_prefix(parcel):
    m = re.fullmatch(r"(\d{1,3})-([A-Z])-(\d{1,5})", parcel.upper())
    return f"{int(m[1]):03d}-{m[2]}-{int(m[3]):05d}" if m else None


async def somerville_applications(client, address, parcel):
    street = street_tokens(address.split(",", 1)[0])
    if len(street) < 2 or not re.fullmatch(r"[0-9]+[A-Z]?", street[0]):
        return None
    parcel_prefix = somerville_parcel_prefix(parcel)
    street_prefix = " ".join(street[:2]).replace("'", "''")
    where = f"upper(application_address) like '{street_prefix}%'"
    if parcel_prefix:
        where += f" OR upper(parcel_number) like '{parcel_prefix}-%'"
    data = await rows(client, SOMERVILLE_CURRENT_API, {
        "$select": "application_number,application_type,application_subtype,status,issue_date,application_address,parcel_number,project_description_or_business_name,estimated_construction_cost,application_amount",
        "$where": where, "$order": "application_date DESC,application_number DESC", "$limit": 51,
    })
    found = []
    construction = {}
    duplicates = set()
    for row in data:
        city_address = row.get("application_address")
        if not isinstance(city_address, str) or street_tokens(city_address.split(",", 1)[0]) != street:
            continue
        row_parcel = compact(row.get("parcel_number"), 40).upper()
        if parcel_prefix and row_parcel and not row_parcel.startswith(parcel_prefix + "-"):
            continue
        if identifier := row.get("application_number"):
            item = record(identifier, " / ".join(x for x in (
                compact(row.get("application_type"), 55), compact(row.get("application_subtype"), 55)) if x),
                city_address, row.get("issue_date"), row.get("status"), SOMERVILLE_CURRENT,
                row.get("project_description_or_business_name"))
            item["record_kind"] = "City application index"
            item["city_index_issuance"] = "not_confirmed_issued"
            found.append(item)
            # Property-specific cost evidence requires both address and mapped parcel.
            if (parcel_prefix and row_parcel.startswith(parcel_prefix + "-")
                    and row.get("application_type") == "Building Permit"
                    and re.fullmatch(r"B\d{2}-\d{6}", item["permit_id"])):
                pid = item["permit_id"]
                if pid in construction:
                    duplicates.add(pid)
                construction[pid] = (item, row)
    attach_somerville_construction_evidence(construction, duplicates)
    return found, len(data) >= 51


def attach_somerville_construction_evidence(construction, duplicates):
    """Report declared scope, not costs paid, sums, or dwelling counts."""
    scopes = {}
    descriptions = {}
    today = date.today().isoformat()
    for pid, (item, row) in construction.items():
        if pid in duplicates or re.match(r"^(?:withdrawn|denied|rejected|void(?:ed)?|cancel(?:l)?ed)\b",
                                        compact(row.get("status"), 80), re.I):
            continue
        status = compact(row.get("status"), 80).casefold()
        issue_date = item.get("issued_on")
        item["city_index_issuance"] = (
            "issued_index_entry" if issue_date and issue_date <= today and status in {"issued", "closed"}
            else "not_confirmed_issued"
        )
        item["source_url"] = SOMERVILLE_CURRENT_API + "?" + urlencode({"application_number": pid})
        raw_fee = str(row.get("application_amount") or "")
        if re.fullmatch(r"\d{1,9}(?:\.\d{1,2})?", raw_fee) and float(raw_fee) > 0:
            item["application_fee_reference"] = {
                "basis": "city_application_amount_not_payment",
                "amount_usd": float(raw_fee),
            }
        description = compact(row.get("project_description_or_business_name"), 2400)
        descriptions[pid] = description.upper()
        if re.match(r"^(?:(?:back\s?yard cottage )?foundation)\s+(?:and|&)\s+site work\b", description, re.I):
            scope = "foundation_and_site_work"
        elif re.match(r"^(?:(?:back\s?yard cottage )?foundation\s+only\b|foundation\s+permit\b|foundation\s*:)", description, re.I):
            scope = "foundation_only"
        elif re.match(r"^(?:interior )?(?:gut )?demo(?:lition)? only\b", description, re.I):
            scope = "demolition_only"
        else:
            scope = "reported_work"
        scopes[pid] = scope
        evidence = {"scope": scope, "basis": "city_declared_estimated_construction_cost"}
        raw = str(row.get("estimated_construction_cost") or "")
        if re.fullmatch(r"\d{1,9}(?:\.\d{1,2})?", raw) and float(raw) > 0:
            evidence["declared_estimate"] = float(raw)
        if "declared_estimate" in evidence or scope != "reported_work":
            item["construction_evidence"] = evidence

    def refs_for(pid):
        return set(re.findall(r"\bB\d{2}-\d{6}\b", descriptions[pid])) - {pid}

    def full_parcel(pid):
        return compact(construction[pid][1].get("parcel_number"), 40).upper()

    foundation_scopes = {"foundation_only", "foundation_and_site_work"}
    forward = {}
    for parent, scope in scopes.items():
        if scope != "reported_work":
            continue
        refs = refs_for(parent)
        if len(refs) != 1:
            continue
        child = next(iter(refs))
        if scopes.get(child) not in foundation_scopes or full_parcel(child) != full_parcel(parent):
            continue
        # A reference from the main application must expressly identify the
        # other application as foundation work, not merely mention its ID.
        token = re.escape(child)
        if re.search(rf"\bFOUNDATION(?:[- ]ONLY)? (?:PERMIT )?{token}\b|"
                     rf"\b{token} FOR (?:THE )?FOUNDATION\b", descriptions[parent]):
            forward.setdefault(child, set()).add(parent)

    for child, scope in scopes.items():
        if scope not in foundation_scopes:
            continue
        refs = refs_for(child)
        if len(refs) > 1:
            continue
        candidates = forward.get(child, set()) | refs
        if scope == "foundation_and_site_work" and len(candidates) > 1:
            if all(scopes.get(parent) == "reported_work" and full_parcel(child) == full_parcel(parent)
                   for parent in candidates):
                construction[child][0]["construction_evidence"]["related_construction_applications"] = sorted(candidates)
        elif len(candidates) == 1:
            parent = next(iter(candidates))
            if scopes.get(parent) == "reported_work" and full_parcel(child) == full_parcel(parent):
                construction[child][0]["construction_evidence"]["related_construction_application"] = parent


_FAMILY_NUMBER = {"single": 1, "one": 1, "1": 1, "two": 2, "2": 2,
                  "three": 3, "3": 3, "four": 4, "4": 4}
_FAMILY_TYPE = "(" + "|".join(_FAMILY_NUMBER) + r")[- ]family"
_PRIOR_OCCUPANCY = re.compile(
    r"(?:certificate of occupancy|c of o) for (?:an? )?existing " + _FAMILY_TYPE + r"(?: (?:home|dwelling))?\.?", re.I,
)
_CONVERTED_OCCUPANCY = re.compile(
    r"(?:rehab|convert) (?:an? )?" + _FAMILY_TYPE + r" (?:to|into) (?:an? )?" +
    _FAMILY_TYPE + r"(?: (?:home|dwelling))?\.?", re.I,
)


def _somerville_occupancy_chronology(entries):
    """Identify unambiguous City index wording; never adjudicate legal use."""
    if (len(entries) != 2 or any(e["classification"] != "issued_index_entry" or e.get("restriction_mentioned")
                                 or not e.get("date") for e in entries)):
        return None
    a, b = sorted(entries, key=lambda e: e["date"])
    if a["date"] >= b["date"]:
        return None
    original = _PRIOR_OCCUPANCY.fullmatch(a.get("city_scope_excerpt", ""))
    change = _CONVERTED_OCCUPANCY.fullmatch(b.get("city_scope_excerpt", ""))
    if not original or not change:
        return None
    before, after = (_FAMILY_NUMBER[k.casefold()] for k in change.groups())
    if before == after or before != _FAMILY_NUMBER[original[1].casefold()]:
        return None
    return {"basis": "dated_city_index_descriptions_only", "earlier_id": a["id"],
            "later_id": b["id"], "earlier_households_in_description": before,
            "later_households_in_description": after}


async def somerville_occupancy_index(client, address, parcel):
    """Search certificate entries directly rather than rely on the recent permit slice."""
    prefix = somerville_parcel_prefix(parcel)
    street = street_tokens(address.split(",", 1)[0])
    if not prefix or len(street) < 2 or not re.fullmatch(r"[0-9]+[A-Z]?", street[0]):
        return {"status": "needs_identity", "entries": []}
    data = await rows(client, SOMERVILLE_CURRENT_API, {
        "$select": "application_number,application_type,status,issue_date,application_address,parcel_number,project_description_or_business_name",
        "$where": f"upper(parcel_number) like '{prefix}-%' AND application_type='Certificate of Occupancy'",
        "$order": "issue_date DESC NULL LAST,application_number DESC", "$limit": 51,
    })
    unique, other, exact_parent_keys = {}, {}, set()
    today = date.today().isoformat()
    for r in data:
        addr = compact(r.get("application_address"), 180)
        key = compact(r.get("parcel_number"), 40).upper()
        civic = street_tokens(addr.split(",", 1)[0])
        if (r.get("application_type") != "Certificate of Occupancy"
                or not key.startswith(prefix + "-") or len(civic) < 2
                or not re.fullmatch(r"[0-9]+[A-Z]?", civic[0])):
            continue
        exact = civic == street
        if exact:
            exact_parent_keys.add(key)
        identifier = compact(r.get("application_number"), 80)
        if not re.fullmatch(r"CO[0-9]{2}-[0-9]+", identifier):
            continue
        status = compact(r.get("status"), 80)
        issued = permit_date(r.get("issue_date"))
        entry = {"id": identifier, "status": status, "date": issued, "address": addr,
                 "classification": "issued_index_entry" if (status.casefold() == "issued" and issued
                                                            and issued <= today) else "not_confirmed_issued",
                 "source_url": SOMERVILLE_CURRENT_API + "?" + urlencode({"application_number": identifier})}
        description = compact(r.get("project_description_or_business_name"), 6000)
        if description:
            entry["city_scope_excerpt"] = description[:350] + ("…" if len(description) > 350 else "")
            entry["restriction_mentioned"] = bool(re.search(
                r"\bsuspend(?:ed|s|ing)?\b|\bsuspension\b|\btemporary certificate\b|\bconditional occupancy\b", description, re.I))
        index = unique if exact else other.setdefault(key, {})
        previous = index.get(identifier)
        if previous is not None and previous != entry:
            entry = {"id": identifier, "status": "", "date": None,
                     "classification": "conflicting_index_entries", "source_url": entry["source_url"]}
        index[identifier] = entry
    result = {"status": "limited" if len(data) >= 51 else "found" if unique else "no_matches",
              "entries": list(unique.values())[:8]}
    # A separate civic address can have a distinct building and approval on a
    # shared parent. No sibling inference from a prefix, ambiguous full parcel,
    # truncated results, or an exact address with no certificate entry.
    if result["status"] == "found" and len(exact_parent_keys) == 1:
        full_key = next(iter(exact_parent_keys))
        if full_key == prefix + "-000000":
            related = other.get(full_key, {})
            for identifier in unique.keys() & related.keys():
                entry = unique[identifier]
                unique[identifier] = {"id": identifier, "status": "", "date": None,
                                      "classification": "conflicting_index_entries", "source_url": entry["source_url"]}
            result["entries"] = list(unique.values())[:8]
            siblings = [r for k, r in related.items() if k not in unique and r.get("address")]
            if siblings:
                result["other_addresses_on_same_city_parcel"] = siblings[:8]
            else:
                chronology = _somerville_occupancy_chronology(list(unique.values()))
                if chronology:
                    result["reported_scope_change"] = chronology
    return result


async def somerville_history(client, report, address, parcel):
    indexes = list(await asyncio.gather(somerville_applications(client, address, parcel),
                                   somerville_permits(client, address),
                                   somerville_occupancy_index(client, address, parcel),
                                   somerville_decisions.lookup(client, address, parcel), return_exceptions=True))
    planning = indexes.pop()
    if isinstance(planning, Exception):
        planning = None
    occupancy = indexes.pop()
    if isinstance(occupancy, Exception):
        occupancy = {"status": "unavailable", "entries": []}
    source_states = []
    combined = []
    for title, source, result in zip(("Current application index", "Historical permit index"),
                                     (SOMERVILLE_CURRENT, SOMERVILLE_DATA), indexes):
        if isinstance(result, Exception):
            state = "unavailable"
        elif result is None or result[0] is None:
            state = "needs_identity"
        else:
            found = result[0]
            state = ("limited" if result[1] is True else "found" if found else "no_matches")
            combined.extend(found)
        source_states.append({"name": title, "status": state, "source_url": source})
    unique = {}
    for item in combined:
        unique.setdefault(item["permit_id"].casefold(), item)
    states = {row["status"] for row in source_states}
    status = ("found" if unique else "unavailable" if states == {"unavailable"}
              else "needs_identity" if states == {"needs_identity"}
              else "partial" if states & {"limited", "unavailable", "needs_identity"} else "no_matches")
    planning_available = planning and any(source["status"] in {"found", "no_matches", "limited"}
                                          for source in planning["sources"])
    if ((status in {"unavailable", "no_matches"} and occupancy["entries"])
            or (status == "unavailable" and planning_available)
            or (status == "no_matches" and planning and planning["cases"])):
        status = "partial"
    return {**report, "status": status, "records": prioritize(list(unique.values())),
            "coverage_sources": source_states, "occupancy_index": {**occupancy, "source_url": SOMERVILLE_CURRENT},
            "planning_decisions": planning,
            "historical_coverage": dict(SOMERVILLE_HISTORICAL_COVERAGE),
            "checked_on": date.today().isoformat(),
            "match_note": "Street address checked; parcel IDs cross-checked in the current index when available."}


async def search(client, city, address, parcel):
    city = city.upper()
    report = coverage(city)
    if report is None:
        return {"status": "unsupported", "records": []}
    if city == "BOSTON":
        found, match = await boston_permits(client, parcel)
    elif city == "CAMBRIDGE":
        return await cambridge_history(client, report, address, parcel)
    else:
        return await somerville_history(client, report, address, parcel)
    if found is None:
        return {**report, "status": "needs_identity", "records": [], "match_note": match}
    # A permit can appear more than once in a city extract.
    unique = {}
    for row in found:
        unique.setdefault((row["permit_type"], row["permit_id"]), row)
    return {**report, "status": "found" if unique else "no_matches", "records": prioritize(list(unique.values())),
            "match_note": match, "checked_on": date.today().isoformat()}
