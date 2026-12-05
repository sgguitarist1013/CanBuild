import asyncio
import json
from pathlib import Path

import pytest
from shapely.geometry import shape

import hingham_zoning as local
import municipal_zoning as municipalities
from app import coverage
from research_pipeline import public_report

MASSGIS = "MassGIS address-verified parcel record; not a legal survey"
FIXTURES = json.loads((Path(__file__).with_name("fixtures") / "hingham_map_controls.json").read_text())


def published(parcel, zoning=None, *, city="Hingham", verification=MASSGIS):
    return public_report({"address": parcel["assessor_site_address"], "parcel": parcel, "zoning": zoning,
                          "municipality_match": {"municipality": city}, "verification": {"parcel": verification}})


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda f: f["parcel"]["assessor_site_address"])
def test_exact_parcel_map_reference_rejects_slivers_and_never_publishes_operative_zoning(fixture):
    parcel, latitude, expected = (fixture[k] for k in ("parcel", "lat", "expected"))
    geom = municipalities.to_ground(shape(fixture["geometry"]), latitude)
    result = asyncio.run(municipalities.lookup(None, "Hingham", geom, latitude, parcel))
    snapshot = result["zoning"]
    assert (snapshot or {}).get("district") == expected
    assert result["coverage"]["base_map_status"] == "historical_reference"
    assert [layer["status"] for layer in result["constraints"]] == ["unavailable", "unavailable"]
    public = published(parcel, snapshot)
    screen = public["zoning_feasibility"]
    assert not public["ready"] and not screen["base_district"]
    for field in ("mapped_zoning", "base_zoning_unit_rule", "as_is_market_range"):
        assert field not in public
    assert [(layer["source_url"], layer["status"]) for layer in screen["geographic_layer_checks"]] == [
        (local.FLOOD_URL, "unavailable"), (local.OVERLAY_URL, "unavailable")]
    if expected:
        assert public["historical_zoning_reference"] == {
            "district_name": local.DISTRICTS[expected], "map_date": "April 2024", "source_url": local.MAP_URL,
        }
    else:
        assert "historical_zoning_reference" not in public
    if parcel["assessor_site_address"] == "230 NORTH STREET":
        vote = screen["hingham_town_vote"]
        assert vote["status"] == "ag_approved_publication_unverified"
        assert "Statutory posting or publication has not been independently verified" in vote["summary"]
        assert vote["approval_case"] == "12303" and vote["approval_date"] == "2026-08-14"
        assert "Historic Districts Commission" in vote["site_review"]["summary"]
        assert vote["source_url"] == local.VOTE_URL and vote["status_source_url"] == local.AG_APPROVAL
        # A point match would have given the old district despite an actual near-line conflict.
        assert local._districts()["OOS"].covers(shape(fixture["geometry"]).centroid)
        assert local._districts()["BA"].intersection(shape(fixture["geometry"])).area > 0
    else:
        assert "hingham_town_vote" not in screen


def test_no_vote_inheritance_or_synthetic_current_hingham_zoning():
    baseline = FIXTURES[0]["parcel"]
    impostor = {"district": "BA", "match_method": "At least 98% selected-parcel polygon coverage",
                "source_url": local.MAP_URL, "historical_reference": False}
    assert "mapped_zoning" not in published(baseline, impostor)
    for field, value in (("parcel_number", baseline["parcel_number"][:-1]),
                         ("full_number", "not the parent"), ("loc_id", "F_819635_2913707"),
                         ("assessor_site_address", "232 NORTH STREET"), ("type", "ROW")):
        assert "hingham_town_vote" not in published({**baseline, field: value}).get("zoning_feasibility", {})
    for kwargs in ({"city": "Boston"}, {"verification": "not verified"}):
        assert "hingham_town_vote" not in published(baseline, **kwargs).get("zoning_feasibility", {})


def test_hingham_counts_only_as_historical_and_fallback_is_civic():
    matrix = coverage()
    row = next(r for r in matrix["municipalities"] if r["municipality"].upper() == "HINGHAM")
    assert row["base_map_status"] == "historical_reference" and not row["base_zoning_connected"]
    assert sum(matrix["base_map_counts"].values()) == 351
    assert municipalities.hingham_street("230 North Street, Hingham, MA 02043") == "230 North Street"
    assert municipalities.hingham_street("230 North Street, Hull, MA") is None
    assert asyncio.run(municipalities.hingham_parcel(None, "North Street, Hingham, MA")) is None
