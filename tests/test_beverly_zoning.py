
import pytest
from shapely.geometry import box

import beverly_zoning as b
from municipal_zoning import coverage
from research_pipeline import public_report

MASSGIS = "MassGIS address-verified parcel record; not a legal survey"
P = {"type":"FEE", "parcel_number":"5-371", "full_number":"5-371",
     "loc_id":"F_823093_3023431", "assessor_site_address":"28 BARTLETT ST"}
LOT = box(0,0,100,100)


def matches(a, p=LOT):
    return a,p,p.intersection(LOT).area


def overlay(cat="MBTA", kind="LOCAL", label="MBTA COMMUNITIES OVERLAY DISTRICT", p=LOT):
    return [matches({"CATEGORY":cat,"CLASSIFICATION":kind,"NAME_SITE":label}, p)]


def published(code, review, **changes):
    return public_report({
        "address":"28 Bartlett St, Beverly, MA", "parcel":P,
        "municipality_match":{"municipality":"Beverly"}, "verification":{"parcel":MASSGIS},
        "zoning":{"source_url":b.SOURCE,"district":code,"match_method":"At least 98% selected-parcel polygon coverage"},
        "beverly_map":review, **changes,
    })


@pytest.mark.parametrize("code,cap,area", [("RMD",8,"8,000"),("RHD",9,"6,000")])
def test_exact_beverly_base_and_overlay_rules_do_not_compute_yield(code,cap,area):
    review=b.map_review([matches({"ZONE_":code})],overlay()+overlay("NHL","NATIONAL REGISTER","FISH FLAKE HILL"),LOT)
    report=published(code,review)
    s=report["zoning_feasibility"]
    assert not report["ready"] and "base_zoning_unit_rule" not in report
    assert report["mapped_zoning"]["district"] == s["base_district"] == code
    assert s["geographic_overlay_check"]["mapped_overlays"][0]["name"] == "MBTA Communities Overlay District"
    assert s["geographic_layer_checks"][1]["mapped_overlays"][0]["name"].endswith("(National Register)")
    d=s["beverly_overlay_dimensions"]["summary"]
    assert area in d and f"cap of {cap} dwellings" in d and "not this parcel’s yield" in d
    assert coverage("Beverly")["base_map_status"] == "municipal_snapshot"


def test_split_partial_unknown_and_address_conflict_never_infer_capacity():
    split=b.map_review([matches({"ZONE_":"RMD"},box(0,0,99,100)),matches({"ZONE_":"RHD"},box(99,0,100,100))],overlay(),LOT)
    assert split["district"] is None
    assert "mapped_zoning" not in published("RMD",split)
    for ovs in (overlay(p=box(0,0,98,100)),overlay("UNKNOWN"),None,overlay("MBTA",p=box(99,0,100,100))):
        rev=b.map_review([matches({"ZONE_":"RMD"})],ovs,LOT)
        s=published("RMD",rev)["zoning_feasibility"]
        assert "beverly_overlay_dimensions" not in s
        if ovs is None or ovs[0][0]["CATEGORY"] == "UNKNOWN":
            assert s["geographic_overlay_check"]["status"] == "unavailable"
    assert b.same_civic("28 Bartlett Street","28 BARTLETT ST")
    assert b.same_civic("11 Fossa Terrace","11 FOSSA TERR")
    assert not b.same_civic("3 ESSEX ST","1 ESSEX ST")
    assert not b.same_civic("28 BARTLETT ST 1","28 BARTLETT ST")
    assert not b.same_civic("28 R BARTLETT ST","28 BARTLETT ST")


def test_city_mmu_does_not_turn_into_state_3a_or_override_no_fee_match():
    rev=b.map_review([matches({"ZONE_":"CC"})],overlay("MMU"),LOT)
    s=published("CC",rev)["zoning_feasibility"]
    assert "activated ground-floor" in s["geographic_overlay_check"]["mapped_overlays"][0]["effect"]
    assert "beverly_overlay_dimensions" not in s
    for change in ({"fee_matched":False},{"source_url":"https://example.com/31"},{"district":"RMD"}):
        assert "mapped_zoning" not in published("CC",rev|change)
    assert "mapped_zoning" not in published("CC",rev,verification={"parcel":"not verified"})
