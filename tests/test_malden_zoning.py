"""Malden published map controls; current entitlement always stays unverified."""
import asyncio
import json
from pathlib import Path

import malden_zoning
import municipal_zoning
from shapely.geometry import Point, box


def test_malden_exact_parcel_controls_from_official_records():
    fixtures = json.loads((Path(__file__).with_name("fixtures") / "malden_map_controls.json").read_text())
    assert len(fixtures) == 5
    for fixture in fixtures:
        p = municipal_zoning.esri_polygon({"rings": fixture["rings"]})
        p = municipal_zoning.to_ground(p, 42.43)
        result = asyncio.run(municipal_zoning.lookup(None, "MALDEN", p, 42.43, {}))
        z = result["zoning"]
        assert (z or {}).get("district") == fixture["expected"], fixture["map_par_id"]
        if z:
            assert z["historical_reference"] is True
            assert z["current_amendments_verified"] is False
            assert z["source_url"] == malden_zoning.MAP_URL
        assert not result["coverage"]["base_zoning_connected"]
        assert result["coverage"]["base_map_status"] == "historical_reference"
        assert result["constraints"][0]["status"] == "unavailable"
        assert result["review"] is None


def test_full_parcel_with_margin_cannot_cross_gapped_or_overlapping_zones():
    probe = malden_zoning._screen_exact_parcel
    a = box(0,0,30,40)
    assert probe(box(5,5,25,35), {"A":a}) == "A"
    assert probe(box(3,5,25,35), {"A":a}) is None
    assert probe(box(5,5,25,35), {"A":a, "B":box(28,0,50,40)}) is None
    assert probe(Point(5,5), {"A":a}) is None


def test_unrecognized_snapshot_cannot_produce_zoning(monkeypatch):
    malden_zoning._districts.cache_clear()
    with monkeypatch.context() as patch:
        patch.setattr(malden_zoning, "DATA", Path("/missing-malden-map.gz"))
        z, status, constraints = malden_zoning.lookup_snapshot(box(1,1,3,3), 42.43)
    assert z is None and "unavailable" in status
    assert constraints[0]["status"] == "unavailable"


def test_public_report_displays_historical_reference_without_upgrading_map_or_unit_checks():
    from research_pipeline import public_report

    z = {"district": "CB", "historical_reference": True,
         "map_feed": "historical_municipal_geopdf", "source_url": malden_zoning.MAP_URL}
    report = {
        "address": "1 SALEM ST", "parcel": {"parcel_number": "75-272-209", "assessor_site_address": "1 SALEM ST"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "municipality_match": {"municipality": "Malden"}, "zoning": z,
    }
    public = public_report(report)
    assert public["ready"] is False
    assert public["historical_zoning_reference"] == {
        "district_name": "Central Business (BC in zoning code)",
        "map_date": "August 2025", "source_url": malden_zoning.MAP_URL,
    }
    assert "mapped_zoning" not in public
    assert "base_zoning_unit_rule" not in public
    assert "historical_zoning_reference" not in public_report({**report, "zoning": {**z, "source_url":"https://example.org"}})
    assert "historical_zoning_reference" not in public_report({**report, "verification": {}})
