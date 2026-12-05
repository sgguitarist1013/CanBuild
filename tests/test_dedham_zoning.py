import pytest

import dedham_zoning as d
from municipal_zoning import ATLAS_SOURCE, coverage
from research_pipeline import public_report

MATCH = "MassGIS address-verified parcel record; not a legal survey"
Q = {"type": "FEE", "parcel_number": "149-6", "full_number": "149-6",
     "loc_id": "F_744311_2910090", "assessor_site_address": "124 QUABISH RD"}
W = {"type": "FEE", "parcel_number": "92-45", "full_number": "92-45",
     "loc_id": "F_744657_2915843", "assessor_site_address": "359 WASHINGTON ST"}
E = {"type": "FEE", "parcel_number": "162-7", "full_number": "162-7",
     "loc_id": "F_743264_2908234", "assessor_site_address": "235 ELM ST"}
MISS = {"source_url": ATLAS_SOURCE, "status": "No district matched in the published state atlas", "districts": []}


def public(parcel=Q, atlas=MISS, **changes):
    return public_report({"address": parcel["assessor_site_address"], "municipality_match": {"municipality": "Dedham"},
                          "verification": {"parcel": MATCH}, "parcel": parcel, "multifamily_screen": atlas, **changes})


def test_town_positive_overlays_survive_state_miss_without_invented_zoning_or_decision():
    p = public()
    z = p["zoning_feasibility"]
    records = z["dedham_case_references"]
    assert len(records) == 3 and records[0]["source_url"] == d.QUABISH_ZBA
    assert "RDO" in records[0]["summary"] and "Flood Plain and Wireless" in records[0]["summary"]
    assert "granted relief" in records[1]["summary"] and "not verified" in records[2]["summary"]
    assert "does not override" in z["geographic_layer_checks"][1]["scope_note"]
    assert z["base_district"] is None and not z["conditional_paths"]
    assert not p["ready"] and "mapped_zoning" not in p
    assert coverage("Dedham")["base_map_status"] == "not_connected"


def test_washington_split_does_not_become_one_mapped_district():
    p = public(W, zoning={"source_url": d.MAP, "district": "CBD",
                         "match_method": "At least 98% selected-parcel polygon coverage"})
    z = p["zoning_feasibility"]
    assert "split CBD and Single Residence B" in z["dedham_case_references"][0]["title"]
    assert "10-foot residential strip" in z["dedham_case_references"][0]["summary"]
    assert z["dedham_case_references"][1]["source_url"] == d.WASHINGTON_VOTE
    assert "were not verified" in z["dedham_case_references"][1]["summary"]
    assert not p["ready"] and "mapped_zoning" not in p


@pytest.mark.parametrize("bad", [{"type": "CONDO"}, {"full_number": "149-7"}, {"loc_id": "F_744311_2910091"},
                                {"assessor_site_address": "126 QUABISH RD"}, {"parcel_number": "149-7"}])
def test_case_does_not_leak_to_guess_neighbor_or_condo(bad):
    assert not public(Q | bad).get("zoning_feasibility", {}).get("dedham_case_references")
    assert not public(verification={"parcel": "not verified"}).get("zoning_feasibility", {}).get("dedham_case_references")


@pytest.mark.parametrize(("code", "pct", "label", "far"), [
    ("73MinDenOD", 99.03, "MFHOD-1", "0.4"), ("73HiDenOD", 99.1, "MFHOD-2", "1.0"),
    ("73MinDenOD", 97.9, None, None), ("999MFHOD", 100, None, None),
])
def test_state_map_can_link_correct_rule_but_never_establish_town_boundary_or_yield(code, pct, label, far):
    p = public(E, {"source_url": ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
                   "districts": [{"code": code, "name": "Minimum-Density Overlay District", "parcel_overlap_pct": pct}]})
    z = p["zoning_feasibility"]
    assert not z["dedham_case_references"] and z["base_district"] is None and not p["ready"]
    if label:
        rule = z["conditional_paths"][0]
        assert label in rule["name"] and f"FAR {far}" in rule["summary"]
        assert "verify the Town boundary" in rule["summary"] and "not a project or unit count" in rule["summary"]
    else:
        assert not z["conditional_paths"]
