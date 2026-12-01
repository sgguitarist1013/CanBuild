"""Source-backed municipal references, not parcel-level cost evidence."""

from copy import deepcopy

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


_SOMERVILLE_RENOVATION = {
    "source_url": "https://s3.amazonaws.com/somervillema-live/s3fs-public/official-bond-statement.pdf",
    "source_name": "City of Somerville bond statement: Major Building Permits",
    "basis": "historical_approximate_permit_value",
    "projects": [
        {"address": "20 Gorham St", "year": 2023, "usd": 763712,
         "scope": "Second- and third-floor renovation with dormer addition"},
        {"address": "557 Somerville Ave", "year": 2023, "usd": 514300,
         "scope": "Gut renovation of a three-family home"},
        {"address": "63 Putnam St", "year": 2023, "usd": 573000,
         "scope": "Rehabilitation of a two-family home into two duplex condos"},
        {"address": "207 Morrison Ave", "year": 2021, "usd": 610700,
         "scope": "Gut renovation of two units including basement excavation"},
    ],
}


def somerville_renovation_permit_reference():
    return deepcopy(_SOMERVILLE_RENOVATION)
