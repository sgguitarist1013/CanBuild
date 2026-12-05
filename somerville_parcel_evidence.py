"""Reviewed exact-parcel records shown as context, never used to verify legal occupancy."""

from copy import deepcopy

from parcel_engine import street_tokens


_EVIDENCE = {
    "17-A-6": {
        "address": "9 Gorham Street",
        "kind": "historical_marketing_layout",
        "as_of_year": 2022,
        "main_advertised_units": 2,
        "rear_advertised_units": 1,
        "source_url": "https://jmulkerinrealty.com/listing/72983492/9-gorham-street-somerville-ma-02144/",
    },
    "51-E-20": {
        "address": "24 Berkeley Street",
        "kind": "stamped_appeal_decision",
        "case_id": "ZP26-000037",
        "decision_on": "2026-07-01",
        "disposition": "appeal_denied_permits_upheld",
        "applications": ["B25-001643", "B25-001644"],
        "source_url": ("https://s3.amazonaws.com/somervillema-live/s3fs-public/2026-08/"
                       "BerkeleySt24_ZP26-000037_AppealDecisionStamped_20260701.pdf#page=5"),
    },
}


def reviewed_parcel_evidence(parcel):
    """Require the verified civic match and its precise, reviewed City parcel."""
    lot = parcel.get("parcel_number")
    row = _EVIDENCE.get(lot) if isinstance(lot, str) else None
    civic = str(parcel.get("assessor_site_address") or "").split(",", 1)[0]
    if not row or street_tokens(civic) != street_tokens(row["address"]):
        return None
    return deepcopy(row)
