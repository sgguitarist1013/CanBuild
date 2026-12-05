from urllib.parse import parse_qs, urlsplit

import pytest

from cambridge_parcels import VERIFICATION
from construction_references import cambridge_new_construction_reference
from research_pipeline import public_report


@pytest.mark.parametrize("civic", ["21 Hunting Street", "23 Hunting St", "21–23 Hunting St, Cambridge, MA"])
def test_one_webster_project_distinguishes_permit_filing_address_work_scope_and_occupancy_index(civic):
    r = cambridge_new_construction_reference("36-13", civic)["mixed_scope_permit_reference"]
    assert r["parent_parcel"] == "40-14" and .4 <= r["distance_miles_approx"] < .5
    assert "Do not add" in r["cost_notice"]
    assert "original certificates" in r["index_notice"]
    assert "total_usd" not in r and "estimated_cost" not in r
    expected = [
        ("33", "renovation", "170886", "33", 500000, "1186480", "BLDC-170886-2022", "matches_scope_index"),
        ("35", "renovation", "170895", "35", 300000, "1190133", "171360", "conflicting_scope_reference"),
        ("37", "new_detached_dwelling", "171360", "35", 650000, "1204129", "BLDC-170895-2022", "conflicting_scope_reference"),
    ]
    assert len(r["scopes"]) == len(expected)
    for s, (number, kind, permit_id, filed, amount, co_id, co_building, status) in zip(r["scopes"], expected):
        permit, co = s["permit"], s["occupancy_index"]
        assert s["scope_kind"] == kind and s["address"] == number + " Webster Ave"
        assert permit["filed_address"] == filed + " Webster Ave"
        assert permit["declared_usd"] == amount and permit["issued_on"] == "2022-06-24"
        assert co["indexed_address"] == s["address"]
        assert co["link_status"] == status and co["recorded_permit_reference"] == co_building
        assert co["id"] == co_id
        assert parse_qs(urlsplit(permit["source_url"]).query)["$where"] == [f"id='{permit_id}'"]
        assert parse_qs(urlsplit(co["source_url"]).query)["$where"] == [f"id='{co_id}'"]


@pytest.mark.parametrize(("lot", "civic"), [
    ("36-17", "15 Hunting St"), ("40-14", "35 Webster Ave"), ("36-13", "23 Hunting Ct"),
    ("36-13", "23 Hunting St #2"), ("36-13", "23 Hunting St Unit 2"), ("36-13", "31 Hunting St"),
])
def test_webster_evidence_only_applies_to_exact_verified_subject(lot, civic):
    assert "mixed_scope_permit_reference" not in cambridge_new_construction_reference(lot, civic)


def test_webster_costs_are_public_reference_not_underwriting_or_sale_evidence():
    report = {
        "address": "21-23 Hunting St, Cambridge, MA",
        "municipality_match": {"municipality": "Cambridge"},
        "parcel": {"parcel_number": "36-13", "assessor_site_address": "21-23 Hunting St"},
    }
    assert "market_cost_reference" not in public_report(report)
    report["verification"] = {"parcel": VERIFICATION}
    result = public_report(report)
    assert result["market_cost_reference"]["mixed_scope_permit_reference"]["parent_parcel"] == "40-14"
    assert not result["ready"]
    assert "as_is_market_range" not in result and "approved_units" not in result
    assert "recommended_scenario" not in result
