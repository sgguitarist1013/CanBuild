from copy import deepcopy

from developer_comparison import compare_uses


PARCEL = "test-1"
MARKET = {"low": 9, "high": 11, "comp_count": 3}


def check(finding):
    return {"parcel_number": PARCEL, "verification": "reviewed", "finding": finding,
            "basis": "Synthetic reviewed fixture", "source_url": "https://example.gov/review/1"}


def case(gross, cost):
    return {"gross_sellout": gross, "total_cost": cost, "break_even_sellout": cost + 1,
            "profit": gross - cost, "return_on_cost": (gross - cost) / cost}


def by_right(base, down):
    return {"status": "by_right", "acquisition_basis": 10,
            "evidence": {"legal": check("by_right"), "physical": check("fits"),
                         "finished_value": check("supported"), "costs": check("supported")},
            "pro_forma": {"base": case(base, 20), "downside": case(down, 25)}}


def excluded():
    return {"status": "not_feasible", "evidence": {"legal": check("prohibited")}}


def test_base_profit_first_downside_breaks_ties_and_discretionary_never_wins():
    options = {"retain_renovate": by_right(40, 20), "add_convert": by_right(40, 23),
               "rebuild": {**by_right(100, 95), "status": "discretionary"}}
    options["rebuild"]["evidence"]["legal"]["finding"] = "discretionary"
    result = compare_uses(PARCEL, MARKET, options)
    assert result["status"] == "verified"
    assert result["selected_use"] == "add_convert"
    assert result["discretionary_paths"] == ["rebuild"]
    options["retain_renovate"]["pro_forma"]["base"] = case(42, 20)
    assert compare_uses(PARCEL, MARKET, options)["selected_use"] == "retain_renovate"


def test_no_project_requires_complete_evidence_and_no_positive_base_profit():
    options = {"retain_renovate": by_right(19, 18), "add_convert": excluded(), "rebuild": excluded()}
    assert compare_uses(PARCEL, MARKET, options)["selected_use"] == "no_project"
    del options["rebuild"]
    result = compare_uses(PARCEL, MARKET, options)
    assert result["selected_use"] is None and result["pending_paths"] == ["rebuild"]


def test_neighbor_costs_bad_basis_inverted_downside_and_bad_arithmetic_block_ranking():
    base = {"retain_renovate": by_right(40, 35), "add_convert": excluded(), "rebuild": excluded()}
    for target, key, value in (
        (("evidence", "costs"), "parcel_number", "other-parcel"),
        (("evidence", "legal"), "source_url", "https://user:secret@example.gov/test"),
        ((), "acquisition_basis", 20),
        (("pro_forma", "base"), "profit", 50),
        (("pro_forma",), "downside", case(45, 28)),
    ):
        options = deepcopy(base)
        row = options["retain_renovate"]
        for part in target:
            row = row[part]
        row[key] = value
        assert compare_uses(PARCEL, MARKET, options)["pending_paths"] == ["retain_renovate"]
