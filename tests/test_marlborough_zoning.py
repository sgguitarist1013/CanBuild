import httpx
import pytest
from shapely.geometry import box

import marlborough_zoning as m
from municipal_zoning import lookup, to_ground
from research_pipeline import public_report


AMES = {"parcel_number": "100-15", "loc_id": "M_193020_897955", "assessor_site_address": "343 Forest St"}
CITY_HALL = {"parcel_number": "70-136", "loc_id": "M_196063_899568", "assessor_site_address": "140 Main St"}


def feature(code, base, polygon, label=None):
    return {"attributes": {"CODE": code, "BASE_ZONE": base, "ZONING_USE": label},
            "geometry": {"rings": [list(polygon.exterior.coords)]}}


def clip(code, base, polygon, label=None):
    return feature(code, base, polygon, label)["attributes"], polygon, 0


def test_overlap_unions_duplicate_ames_shapes_and_preserves_independent_vote():
    lot = box(0, 0, 100, 100)
    review = m.map_review([clip("AVD", "A-3", lot)] * 2, lot)
    assert review["state"] == "matched" and review["district"] == "A-3"
    assert review["overlays"] == [{"code": "AVD", "name": "Ames Village Overlay District",
                                  "intersection": "most_or_all", "coverage_pct_approx": 100.0}]
    decision = m.ames_decision(AMES, review)
    assert "denied" in decision["summary"] and "26 MISC 000280" in decision["follow_up"]["summary"]
    assert "not been verified" in decision["follow_up"]["summary"]
    for parcel in (CITY_HALL, {**AMES, "loc_id": "M_193020_897956"}, {**AMES, "assessor_site_address": "345 Forest St"}):
        assert m.ames_decision(parcel, review) is None


def test_split_or_conflicting_code_cannot_be_overridden_by_overlay():
    lot = box(0, 0, 100, 100)
    split = m.map_review([clip("AVD", "A-3", box(0, 0, 30, 100)),
                          clip("B", "B", box(30, 0, 100, 100))], lot)
    assert split["district"] is None and split["state"] == "split_or_incomplete"
    assert split["overlays"][0]["intersection"] == "part"
    conflict = m.map_review([clip("A-2", "A-3", lot), clip("AVD", "A-3", lot)], lot)
    assert conflict["district"] is None and conflict["state"] == "base_attribute_conflict"
    assert "codes disagree" in m.combined_overlay_check(conflict)["scope_note"]


def test_results_way_subdistricts_remain_distinct_and_base_not_counted_twice():
    lot = box(0, 0, 100, 100)
    rows = [clip("RWMUOD", "I", box(0, 0, 50, 100), "INDUSTRIAL - RESULTS WAY MIXED USE OVERLAY 1"),
            clip("RWMUOD", "I", box(50, 0, 100, 100), "INDUSTRIAL - RESULTS WAY MIXED USE OVERLAY 2")]
    review = m.map_review(rows, lot)
    assert review["district"] == "I"
    assert [r["name"].split()[-1] for r in review["overlays"]] == ["1", "2"]
    assert sum(r["coverage_pct_approx"] for r in review["overlays"]) == 100


@pytest.mark.anyio
@pytest.mark.parametrize("case", ["exact", "duplicate_parcel", "moved_parcel", "wrong_town", "invalid_zoning", "source_unavailable"])
async def test_connector_requires_reconciled_local_geometry_and_exact_city_ids(case):
    lot = box(-7968770, 5210740, -7968700, 5210930)
    latitude = 42.332
    seen = []
    def handle(request):
        seen.append(request.url.path)
        params = request.url.params
        if request.url.path.endswith("/155/query"):
            assert "LOC_ID = 'M_193020_897955'" in params["where"] and "MAP_PAR_ID = '100-15'" in params["where"]
            p = box(-7968700, 5210740, -7968630, 5210930) if case == "moved_parcel" else lot
            row = {"attributes": {"MAP_PAR_ID": "100-15", "LOC_ID": "M_193020_897955", "POLY_TYPE": "FEE",
                                  "TOWN_ID": 171 if case == "wrong_town" else 170},
                   "geometry": {"rings": [list(p.exterior.coords)]}}
            return httpx.Response(200, json={"features": [row] * (2 if case == "duplicate_parcel" else 1),
                                            "spatialReference": {"wkid": 3857}})
        assert request.url.path.endswith("/52/query") and params["geometryType"] == "esriGeometryPolygon"
        if case == "source_unavailable":
            return httpx.Response(503)
        return httpx.Response(200, json={"features": [{"attributes": {"CODE": "AVD"}}] if case == "invalid_zoning"
                                        else [feature("AVD", "A-3", lot)] * 2})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        result = await lookup(client, "Marlborough", to_ground(lot, latitude), latitude, AMES)
    if case == "exact":
        assert result["zoning"]["district"] == "A-3"
        assert result["coverage"]["base_zoning_connected"]
    else:
        assert result["zoning"] is None and result["marlborough_map"]["state"] == "unavailable"
    assert len(seen) == (1 if case in {"duplicate_parcel", "moved_parcel", "wrong_town"} else 2)


def test_public_report_without_exact_source_does_not_promote_ames_or_base():
    lot = box(0, 0, 100, 100)
    data = {"parcel": AMES, "municipality_match": {"municipality": "Marlborough"},
            "zoning": {"district": "A-3", "source_url": m.SOURCE,
                       "match_method": "At least 98% selected-parcel polygon coverage"},
            "marlborough_map": m.map_review([clip("AVD", "A-3", lot)], lot)}
    assert not public_report(data).get("zoning_feasibility")
    data["verification"] = {"parcel": "MassGIS address-verified parcel record; not a legal survey"}
    valid = public_report(data)
    assert valid["mapped_zoning"]["district"] == "A-3"
    profile = valid["zoning_feasibility"]
    assert "12,500" in profile["base_dimensions"]["summary"] and "90-unit limit" in profile["geographic_overlay_check"]["mapped_overlays"][0]["effect"]
    assert profile["marlborough_ames_decision"]["source_url"] == m.AMES_DECISION
    assert valid["ready"] is False and "as_is_market_range" not in valid
    data.pop("marlborough_map")
    unsupported = public_report(data)
    assert not unsupported.get("mapped_zoning") and not unsupported.get("zoning_feasibility")
