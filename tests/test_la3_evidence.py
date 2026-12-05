import pytest

import registry
from la3_evidence import SOURCE, reviewed_transfer, subject_history
from research_pipeline import public_report


def test_subject_private_sale_classification_never_includes_a_purchase_basis():
    record, = subject_history("Cambridge", "36-13", "23 Hunting Street, Cambridge, MA")
    assert record["status"] == "private_off_market"
    assert record["classification_code"] == "U"
    assert record["sale_date"] == "2025-10-24" and record["source_url"] == SOURCE
    assert "sale_price" not in record and "deed_status" not in record


@pytest.mark.parametrize("city,parcel,address,date,price,unit", [
    ("Somerville", "36-13", "21–23 Hunting St", "2025-10-24", 2465209, None),
    ("Cambridge", "36-14", "21–23 Hunting St", "2025-10-24", 2465209, None),
    ("Cambridge", "36-13", "23 Hunting Ct", "2025-10-24", 2465209, None),
    ("Cambridge", "36-13", "21–23 Hunting St", "2025-10-23", 2465209, None),
    ("Cambridge", "36-13", "21–23 Hunting St", "2025-10-24", 2465210, None),
    ("Cambridge", "36-13", "23 Hunting St Unit 2", "2025-10-24", 2465209, None),
    ("Cambridge", "36-116", "747 Cambridge St Unit 3", "2025-12-02", 1195000, None),
    ("Cambridge", "36-116-3", "747 Cambridge St", "2025-12-02", 1195000, None),
    ("Cambridge", "36-116-3", "747 Cambridge St #2", "2025-12-02", 1195000, "3"),
    ("Cambridge", "36-14-2", "145 Willow St", "2025-04-11", 1100000, "2"),
])
def test_near_address_different_asset_or_different_transaction_never_inherits_flag(city, parcel, address, date, price, unit):
    assert reviewed_transfer(city, parcel, address, date, price, unit=unit) is None


def test_exact_unit_and_historical_duplicate_report_years_do_not_prove_arm_length_or_value():
    unit = reviewed_transfer("Cambridge", "36-116-3", "747 Cambridge St #3", "2025-12-02", 1195000)
    assert unit["status"] == "no_non_arm_length_flag_reported"
    assert "arm_length_verified" not in unit
    historical, = subject_history("Somerville", "17-A-6", "9 Gorham Street, Somerville, MA")
    assert historical["fiscal_years"] == [2024, 2025]
    assert historical["sale_date"] == "2022-07-29"
    assert subject_history("Somerville", "17-A-6", "9R Gorham St") == []


def test_known_state_exclusion_precedes_other_sale_sources(monkeypatch):
    checked = []
    def fake_check(*params):
        checked.append(params)
        return {"status": "verified"}
    monkeypatch.setattr(registry, "check", fake_check)
    outgoing = registry.sale_report("Cambridge", {"candidates": [{
        "address": "21-23 Hunting St", "parcel_number": "36-13", "sale_date": "2025-10-24",
        "sale_price": 2465209, "record_reference": "84782/331", "arm_length_status": "City sale flag Q",
    }]})
    assert not checked and not outgoing["candidates"] and not outgoing["pending_registry_review"]
    excluded, = outgoing["state_excluded_references"]
    assert excluded["state_report"]["status"] == "private_off_market"
    assert "sale_price" not in excluded


def test_partial_report_does_not_trust_input_state_flags_or_unverified_address():
    report = {"parcel": {"parcel_number": "36-13", "assessor_site_address": "21-23 Hunting St, Cambridge, MA"},
              "municipality_match": {"municipality": "Cambridge"},
              "state_transfer_history": [{"status": "injected"}]}
    assert "state_transfer_history" not in public_report(report)
    report["verification"] = {"parcel": "MassGIS address-verified parcel record; not a legal survey"}
    value = public_report(report)
    assert value["state_transfer_history"][0]["status"] == "private_off_market"
    assert "as_is_market_range" not in value and value["ready"] is False
