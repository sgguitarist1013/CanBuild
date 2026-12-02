"""Source-backed municipal references, not parcel-level cost evidence."""

from copy import deepcopy
from urllib.parse import urlencode

_SOMERVILLE = {
    "source_url": "https://s3.amazonaws.com/somervillema-live/s3fs-public/financial-feasibility-analysis-2025.pdf#page=16",
    "source_name": "Somerville financial feasibility analysis, Figures 3–4",
    "published": "June 2025",
    "interview_period": "January–May 2025",
    "applies_to": "new construction prototypes only",
    "hard_cost_per_sqft": [
        {"type": "Wood frame (ownership prototype)", "usd": 250},
        {"type": "Wood frame", "usd": 293},
        {"type": "Wood frame over podium", "usd": 411},
        {"type": "Steel frame", "usd": 558},
    ],
    "soft_cost_pct_of_hard": 20,
}


def somerville_new_construction_reference():
    return deepcopy(_SOMERVILLE)


_CITY_PERMIT_API = "https://data.somervillema.gov/resource/nneb-s3f7.json"

_SOMERVILLE_RENOVATION = {
    "source_url": "https://s3.amazonaws.com/somervillema-live/s3fs-public/official-bond-statement.pdf",
    "source_name": "City of Somerville bond statement: Major Building Permits",
    "basis": "historical_approximate_permit_value",
    "projects": [
        {"address": "20 Gorham St", "year": 2023, "usd": 763712,
         "scope": "Second- and third-floor renovation with dormer addition",
         "permit_id": "B23-000787", "issued_on": "2023-08-23"},
        {"address": "557 Somerville Ave", "year": 2023, "usd": 514300,
         "scope": "Gut renovation of a three-family home"},
        {"address": "63 Putnam St", "year": 2023, "usd": 573000,
         "scope": "Rehabilitation of a two-family home into two duplex condos"},
        {"address": "207 Morrison Ave", "year": 2021, "usd": 610700,
         "scope": "Gut renovation of two units including basement excavation",
         "permit_id": "B21-001796", "issued_on": "2021-11-03",
         "scope_limit": "The declaration covers the entire renovation and does not isolate excavation cost."},
        {"address": "19 Gorham St", "year": 2021, "usd": 521700,
         "scope": "Whole-house two-family remodel and new two-story rear addition",
         "permit_id": "B21-000569", "issued_on": "2021-07-29",
         "scope_limit": "An addition plus a remodel is not a same-footprint renovation budget."},
    ],
}


def somerville_renovation_permit_reference(parcel_number=None):
    reference = deepcopy(_SOMERVILLE_RENOVATION)
    for row in reference["projects"]:
        if permit_id := row.get("permit_id"):
            row["permit_source_url"] = _CITY_PERMIT_API + "?" + urlencode({"application_number": permit_id})
    if parcel_number == "17-A-6":
        # Verified centroids of exact City parcels. No municipality-wide distance claims.
        distances = {"B21-000569": 0.0236, "B21-001796": 0.3355}
        for row in reference["projects"]:
            if row.get("permit_id") in distances:
                row["distance_miles"] = distances[row["permit_id"]]
    return reference


_CAMBRIDGE_HUNTING_REFERENCE = {
    "source_url": "https://data.cambridgema.gov/d/qu2z-8suj",
    "source_name": "Cambridge building alteration and addition records",
    "basis": "historical_permit_declared_scope_values",
    "projects": [
        {"address": "15 Hunting St", "year": 2025, "usd": 865000,
         "scope": "Interior gut renovation of six existing units, including building systems and fire protection",
         "scope_limit": "Exterior and window work are excluded. This is not final cost.",
         "permit_id": "1154179", "issued_on": "2025-05-14"},
        {"address": "15 Hunting St", "year": 2025, "usd": 360000,
         "scope": "Exterior work, decks and first-floor-unit expansion into the existing basement",
         "scope_limit": "The permit points to 1154179 for all interior work. It does not isolate the cost of basement work.",
         "permit_id": "1169070", "issued_on": "2025-07-03"},
    ],
    "notice": ("Two declared scopes at the same nearby project, not two independent cost examples. "
               "Neither is an all-in project cost or a price for building at this address."),
}


def cambridge_renovation_permit_reference(parcel_number, civic_address):
    from cambridge_parcels import split_address

    n, name = split_address(str(civic_address or "").split(",", 1)[0])
    if parcel_number != "36-13" or n not in {"21-23", "21", "23"} or name != ["HUNTING", "STREET"]:
        return None
    reference = deepcopy(_CAMBRIDGE_HUNTING_REFERENCE)
    for row in reference["projects"]:
        row["permit_source_url"] = ("https://data.cambridgema.gov/resource/qu2z-8suj.json?"
                                    + urlencode({"$where": f"id='{row['permit_id']}'"}))
    return reference
