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


def _exact_malden_public(lot, loc, civic, *, atlas=None, city="Malden", kind="FEE"):
    from research_pipeline import public_report
    return public_report({
        "address": civic, "parcel": {"parcel_number": lot, "full_number": lot, "loc_id": loc,
                                      "assessor_site_address": civic, "type": kind},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "municipality_match": {"municipality": city}, "multifamily_screen": atlas,
    })


def test_malden_signed_pleasant_parent_schedule_is_not_a_density_estimate():
    for address in ("190  PLEASANT ST", "205 PLEASANT ST", "215 PLEASANT ST"):
        public = _exact_malden_public("51-275-510", "F_771529_2980965", address)
        evidence = public["zoning_feasibility"]["malden_overlay_evidence"]
        assert evidence["source_url"].endswith("#page=15")
        assert evidence["overlay"] == "MMUD"
        assert evidence["development_reference"]["min_lot_sqft_per_dwelling"] == 400
        assert "nonresidential ground-floor use" in evidence["development_reference"]["summary"]
        assert public["ready"] is False and "base_zoning_unit_rule" not in public and "mapped_zoning" not in public
    for city, lot, loc, civic, kind in (
        ("Boston", "51-275-510", "F_771529_2980965", "190 PLEASANT ST", "FEE"),
        ("Malden", "51-275-511", "F_771529_2980965", "190 PLEASANT ST", "FEE"),
        ("Malden", "51-275-510", "F_771529_2980966", "190 PLEASANT ST", "FEE"),
        ("Malden", "51-275-510", "F_771529_2980965", "192 PLEASANT ST", "FEE"),
        ("Malden", "51-275-510", "F_771529_2980965", "190 PLEASANT ST", "ROW"),
    ):
        public = _exact_malden_public(lot, loc, civic, city=city, kind=kind)
        assert "malden_overlay_evidence" not in public.get("zoning_feasibility", {})


def test_malden_signed_md1_amendment_preserves_scope_against_state_atlas_sliver():
    atlas = {"status": "Mapped Section 3A district intersection", "source_url": municipal_zoning.ATLAS_SOURCE,
             "districts": [{"code": "165MCMOD_MD1", "name": "Multi-Family Overlay District Medium Density 1",
                            "parcel_overlap_pct": 0.8}]}
    fixtures = [
        ("185-575-513", "F_784108_2985447", "18 ROCK LN", "added"),
        ("185-575-508", "F_783935_2986426", "22 GRANITE LN", "added"),
        ("185-575-510", "F_783878_2986103", "0 STATE HIGHWAY", "added"),
        ("185-575-506", "F_783692_2985668", "0 STATE HIGHWAY", "added in part"),
        ("151-627-770", "F_781652_2985202", "474 488 BROADWAY", "removed"),
    ]
    for lot, loc, civic, expected in fixtures:
        public = _exact_malden_public(lot, loc, civic, atlas=atlas)
        screen = public["zoning_feasibility"]
        evidence = screen["malden_overlay_evidence"]
        assert evidence["change"] == expected and screen["base_district"] is None
        assert "171-25" in evidence["source_url"]
        assert screen["geographic_overlay_check"]["mapped_overlays"][0]["intersection"] == "boundary_or_sliver"
        if expected == "removed":
            assert "development_reference" not in evidence
        else:
            assert evidence["development_reference"]["min_lot_sqft_per_dwelling"] == 1200
        assert public["ready"] is False and "base_zoning_unit_rule" not in public


def test_malden_fallback_requires_one_exact_fee_record_and_valid_geometry():
    import math
    import httpx

    x = 6378137 * math.radians(-71.024)
    y = 6378137 * math.asinh(math.tan(math.radians(42.451)))
    feature = {"attributes": {
        "CITY":"MALDEN", "POLY_TYPE":"FEE", "ADDR_NUM":"18", "FULL_STR":"ROCK LN", "SITE_ADDR":"18  ROCK LN",
        "MAP_PAR_ID":"185-575-513", "LOC_ID":"F_784108_2985447", "FY":2026,
    }, "geometry":{"rings":[[[x,y],[x,y+40],[x+40,y+40],[x+40,y],[x,y]]]}}
    addr = "18 Rock Lane, Malden, MA 02148"

    async def lookup(rows, address=addr, **flags):
        def response(request):
            assert request.url.params["where"].startswith("ADDR_NUM = '18' AND CITY = 'MALDEN' AND POLY_TYPE = 'FEE' AND FULL_STR IN (")
            suffixes = request.url.params["where"].split(" IN (")[1]
            assert suffixes in {"'ROCK LANE','ROCK LN')", "'ROCK ST','ROCK STREET')"}
            return httpx.Response(200, json={"spatialReference":{"wkid":3857},"features":rows,**flags})
        async with httpx.AsyncClient(transport=httpx.MockTransport(response)) as client:
            return await municipal_zoning.malden_parcel(client,address)

    result=asyncio.run(lookup([feature]))
    assert result[0]["parcel_number"] == "185-575-513" and result[0]["type"] == "FEE"
    assert result[0]["recorded_owners"] == [] and result[1].area > 100
    assert result[2] == "18 Rock Ln, Malden, MA"
    assert asyncio.run(lookup([feature, feature])) is None
    assert asyncio.run(lookup([feature], exceededTransferLimit=True)) is None
    assert asyncio.run(lookup([feature], address="18 Rock Lane, Revere, MA")) is None
    assert asyncio.run(lookup([feature], address="18 Rock Street, Malden, MA")) is None


def test_malden_links_signed_citywide_inclusionary_basis_without_automatic_incentive_yield():
    public = _exact_malden_public("51-275-510", "F_771529_2980965", "190 PLEASANT ST")
    row = public["zoning_feasibility"]["malden_overlay_evidence"]
    assert row["inclusionary_update"]["source_url"] == malden_zoning.SIGNED_335
    assert row["incentive_reference"]["source_url"] == malden_zoning.SIGNED_335A
    assert row["inclusionary_update"]["mayor_approval_date"] == "2026-11-12"
    assert "net increase of 8" in row["inclusionary_update"]["summary"]
    assert "10% of total dwellings excluding incentive units" in row["inclusionary_update"]["summary"]
    assert "all-affordable projects by special permit" in row["incentive_reference"]["summary"]
    assert public["ready"] is False and "base_zoning_unit_rule" not in public
