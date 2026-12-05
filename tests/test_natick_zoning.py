import asyncio

import pytest

from municipal_zoning import coverage, natick_parcel, natick_street
from natick_zoning import APPROVAL_URL, MAP_URL, NOTICE_URL
from research_pipeline import public_report

MASSGIS = "MassGIS address-verified parcel record; not a legal survey"
PARCELS = (
    ("12-00000011", "F_693394_2936735", "3 LOWELL RD", "rear_and_part_of_frontage", "RSA"),
    ("12-00000010", "F_693392_2936782", "1 LENOX ST", "rear_only", "RSA"),
    ("12-00000009", "F_693391_2936827", "3 LENOX ST", "rear_only", "RSA"),
    ("12-00000008", "F_693390_2936905", "7 LENOX ST", "rear_only", "RSA"),
    ("12-00000012", "F_693479_2936736", "254 NORTH MAIN ST", "lowell_road_frontage_only", None),
)


def published(lot, loc, civic, *, fields=None, town="Natick", verification=MASSGIS):
    return public_report({
        "address": civic, "municipality_match": {"municipality": town},
        "verification": {"parcel": verification},
        "parcel": {"parcel_number": lot, "full_number": lot, "loc_id": loc,
                   "assessor_site_address": civic, "type": "FEE", **(fields or {})},
        "zoning": {"district": "C-II", "source_url": MAP_URL,
                   "match_method": "At least 98% selected-parcel polygon coverage"},
    })


@pytest.mark.parametrize("lot,loc,civic,scope,target", PARCELS)
def test_natick_signed_motion_c_is_partial_only(lot, loc, civic, scope, target):
    result = published(lot, loc, civic)
    screen = result["zoning_feasibility"]
    order = screen["natick_amendment"]
    assert order["parcel_scope"] == scope and order["district_in_order"] == target
    assert order["approval_case"] == "12109"
    assert order["approval_url"] == APPROVAL_URL and order["notice_url"] == NOTICE_URL
    assert "unit capacity" in order["summary"]
    assert screen["geographic_overlay_check"]["status"] == "unavailable"
    assert screen["base_district"] is None and screen["base_concept"] is None
    assert "mapped_zoning" not in result and result["ready"] is False
    if target is None:
        assert "same C-II code" in order["summary"]


@pytest.mark.parametrize("fields", [
    {"type": "ROW"}, {"loc_id": "F_693391_2936827"}, {"full_number": "12-00000011-2"},
    {"assessor_site_address": "5 LOWELL RD"}, {"parcel_number": "12-00000013"},
])
def test_natick_does_not_inherit_nearby_or_non_fee_amendment(fields):
    assert "natick_amendment" not in published(*PARCELS[0][:3], fields=fields).get("zoning_feasibility", {})


def test_natick_requires_exact_municipality_and_verification_without_promoting_coverage():
    for kwargs in ({"town": "Wellesley"}, {"verification": "unverified"}):
        assert "natick_amendment" not in published(*PARCELS[0][:3], **kwargs).get("zoning_feasibility", {})
    assert coverage("Natick")["base_map_status"] == "not_connected"
    assert natick_street("254 North Main Street, Natick, MA 01760") == "254 North Main Street"
    assert natick_street("254 North Main Street, Wellesley, MA") is None
    assert asyncio.run(natick_parcel(None, "Lowell Road, Natick, MA")) is None
