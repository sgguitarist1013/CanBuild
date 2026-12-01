"""Source-backed municipal prototypes, not parcel-level cost evidence."""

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
