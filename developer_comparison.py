"""Internal highest-and-best-use ranking for reviewed, parcel-specific scenarios.

This consumes already reviewed evidence. It does not infer zoning, buildability,
prices, or an excluded option from the available preliminary screening model.
"""
from math import isclose, isfinite
from urllib.parse import urlsplit

USES = ("retain_renovate", "add_convert", "rebuild")
CHECKS = ("legal", "physical", "finished_value", "costs")


def _number(value):
    return type(value) in (int, float) and isfinite(value)


def _reviewed(check, parcel_number):
    if not isinstance(check, dict) or check.get("parcel_number") != parcel_number:
        return False
    if check.get("verification") != "reviewed" or not str(check.get("basis") or "").strip():
        return False
    source = check.get("source_url")
    if not isinstance(source, str):
        return False
    try:
        link = urlsplit(source)
        return link.scheme == "https" and bool(link.hostname) and not (link.username or link.password)
    except ValueError:
        return False


def _economics(row, acquisition_basis):
    """Require all-in cases tied to the same as-is basis, with reconciled profits."""
    if row.get("acquisition_basis") != acquisition_basis:
        return None
    cases = row.get("pro_forma")
    if not isinstance(cases, dict) or set(cases) != {"base", "downside"}:
        return None
    for case in cases.values():
        fields = ("gross_sellout", "total_cost", "break_even_sellout", "profit", "return_on_cost")
        if not isinstance(case, dict) or not all(_number(case.get(key)) for key in fields):
            return None
        gross, cost = case["gross_sellout"], case["total_cost"]
        if (gross < 0 or cost < acquisition_basis or case["break_even_sellout"] <= 0
                or not isclose(case["profit"], gross - cost, rel_tol=0, abs_tol=0.01)
                or not isclose(case["return_on_cost"], case["profit"] / cost, rel_tol=0, abs_tol=1e-8)):
            return None
    base, downside = cases["base"], cases["downside"]
    if (downside["gross_sellout"] > base["gross_sellout"] or downside["total_cost"] < base["total_cost"]
            or downside["profit"] > base["profit"]):
        return None
    return (base["profit"], downside["profit"], base["return_on_cost"])


def compare_uses(parcel_number, market_range, reviewed_options):
    """Return no verdict until each path has reviewed evidence or a verified exclusion."""
    result = {"status": "incomplete", "selected_use": None, "pending_paths": [],
              "discretionary_paths": [], "not_feasible_paths": []}
    if not parcel_number or not isinstance(market_range, dict):
        return result
    low, high, count = (market_range.get(k) for k in ("low", "high", "comp_count"))
    if not (_number(low) and _number(high) and high >= low > 0 and type(count) is int and count >= 3):
        return result
    basis = (low + high) / 2
    options = reviewed_options if isinstance(reviewed_options, dict) else {}
    eligible = []
    for use in USES:
        row = options.get(use)
        if not isinstance(row, dict):
            result["pending_paths"].append(use)
            continue
        evidence = row.get("evidence")
        evidence = evidence if isinstance(evidence, dict) else {}
        status = row.get("status")
        legal, physical = evidence.get("legal"), evidence.get("physical")
        verified_legal = _reviewed(legal, parcel_number)
        verified_physical = _reviewed(physical, parcel_number)
        if status == "discretionary" and verified_legal and legal.get("finding") == "discretionary":
            result["discretionary_paths"].append(use)
        elif status == "not_feasible" and (
            (verified_legal and legal.get("finding") == "prohibited")
            or (verified_physical and physical.get("finding") == "does_not_fit")
        ):
            result["not_feasible_paths"].append(use)
        elif (status == "by_right" and verified_legal and legal.get("finding") == "by_right"
              and verified_physical and physical.get("finding") == "fits"
              and all(_reviewed(evidence.get(key), parcel_number)
                      and evidence[key].get("finding") == "supported" for key in CHECKS[2:])
              and (score := _economics(row, basis)) is not None):
            if score[0] > 0:
                eligible.append((score, use))
        else:
            result["pending_paths"].append(use)
    if result["pending_paths"]:
        return result
    # Sort on base-case profit first. Ties favor the better downside and base return on cost.
    eligible.sort(key=lambda item: item[0], reverse=True)
    result.update(status="verified", selected_use=eligible[0][1] if eligible else "no_project")
    return result
