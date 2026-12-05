import pytest

from framingham_zoning import CLARK_ORDER, EAGLE_ORDER
from research_pipeline import public_report

MASSGIS = "MassGIS address-verified parcel record; not a legal survey"


def record(lot, loc, civic, **changes):
    return {"parcel_number": lot, "full_number": lot, "loc_id": loc,
            "assessor_site_address": civic, "type": "FEE", **changes}


def report(parcel, city="Framingham", verification=MASSGIS):
    return public_report({"address": parcel["assessor_site_address"], "parcel": parcel,
                          "verification": {"parcel": verification},
                          "municipality_match": {"municipality": city},
                          "existing_building": {"assessor_zoning": "B"}})


@pytest.mark.parametrize("lot,loc,civic,scope,code,url", [
    ("103-23-6171", "F_682676_2933111", "33 DINSMORE AVE", "remainder_of_parcel", "B", EAGLE_ORDER),
    ("103-22-1218", "F_682115_2932285", "31 VALENTINE RD", "part_of_parcel", "B", EAGLE_ORDER),
    ("122-18-8290", "F_681892_2928201", "1 CLARKS HILL LN", "named_parcel", "PRD", CLARK_ORDER),
])
def test_signed_city_orders_preserve_scope_without_counting_units(lot, loc, civic, scope, code, url):
    published = report(record(lot, loc, civic))
    screen = published["zoning_feasibility"]
    a = screen["framingham_amendment"]
    assert (a["parcel_scope"], a["district_in_order"], a["source_url"]) == (scope, code, url)
    assert screen["base_district"] is None and published["ready"] is False
    assert "mapped_zoning" not in published and "base_zoning_unit_rule" not in published
    if scope == "part_of_parcel":
        assert "only part" in a["summary"]
    if code == "PRD":
        assert "Special Reuse Permit" in a["review_reference"]["summary"]


def test_inexact_neighbor_unverified_address_or_placeholder_cannot_inherit_framingham_order():
    examples = [
        report(record("129-27-3816", "F_682310_2927860", "10 CLARKS HILL LN")),
        report(record("129-17-7723", "F_681729_2927733", "EVERIT AVE")),
        report(record("122-18-8290", "F_682310_2927860", "1 CLARKS HILL LN")),
        report(record("103-22-1218", "F_682115_2932285", "33 VALENTINE RD")),
        report(record("103-22-1218", "F_682115_2932285", "31 VALENTINE RD") | {"type":"ROW"}),
        report(record("103-22-1218", "F_682115_2932285", "31 VALENTINE RD"), city="Malden"),
        report(record("103-22-1218", "F_682115_2932285", "31 VALENTINE RD"), verification="not verified"),
    ]
    assert all("framingham_amendment" not in row.get("zoning_feasibility", {}) for row in examples)


def test_exact_framingham_fallback_is_city_scoped_and_rejects_no_number():
    from municipal_zoning import framingham_street
    import asyncio
    from municipal_zoning import framingham_parcel

    assert framingham_street("33 Dinsmore Avenue, Framingham, MA 01702") == "33 Dinsmore Avenue"
    assert framingham_street("33 Dinsmore Avenue, Malden, MA") is None
    assert asyncio.run(framingham_parcel(None,"Everitt Avenue, Framingham, MA")) is None
