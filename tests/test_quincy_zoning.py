import asyncio

import httpx
from shapely.geometry import box

import quincy_zoning as q
from municipal_zoning import ATLAS_SOURCE, coverage, quincy_parcel
from research_pipeline import public_report

SITE = {"type": "FEE", "parcel_number": "5077-6-", "full_number": "5077-6-",
        "loc_id": "F_789017_2920164", "assessor_site_address": "954 HANCOCK ST"}
WEST = {"type": "FEE", "parcel_number": "3066-28-C", "full_number": "3066-28-C",
        "loc_id": "F_788909_2912723", "assessor_site_address": "12 INTERVALE ST",
        "gis_area_sqft_approx": 4439}


def report(parcel=SITE, *, atlas=None, code="RES-D"):
    return public_report({"municipality_match": {"municipality": "Quincy"}, "parcel": parcel,
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "multifamily_screen": atlas, "zoning": {"district": code, "source_url": q.MAP_URL,
           "map_feed": "historical_municipal_geopdf", "historical_reference": True}})


def test_historical_symbols_and_border_precision():
    assert set(q._districts()) == set(q.DISTRICTS) and len(q.DISTRICTS) == 13
    lot = box(0, 0, 10, 10)
    mr = box(-20, -20, 80, 80)
    assert q.match_geometry(lot, {"RES-D": mr, "OS": box(20, 20, 30, 30)}) == "RES-D"
    assert q.match_geometry(lot, {"RES-D": mr, "OS": box(11, 0, 30, 30)}) is None
    assert q.match_geometry(lot, {"RES-D": box(-5, -5, 9.6, 15)}) is None


def test_exact_historical_parcel_shows_adoption_but_does_not_assign_current_zoning():
    r = report()
    assert not r["ready"] and "mapped_zoning" not in r
    assert r["historical_zoning_reference"]["district_name"] == "Residence D"
    z = r["zoning_feasibility"]
    assert z["base_district"] is None and z["conditional_paths"] == []
    assert "2024-041" in z["quincy_references"][0]["summary"]
    assert report({**SITE, "assessor_site_address": "954A Hancock St"})["zoning_feasibility"]["quincy_references"] == []
    assert coverage("Quincy")["base_map_status"] == "historical_reference"


def test_state_overlap_below_lot_minimum_and_unknown_flood_is_separate():
    atlas = {"status": "Mapped Section 3A district intersection", "source_url": ATLAS_SOURCE,
             "districts": [{"code": "243WQZD", "name": "West Quincy Zoning District", "parcel_overlap_pct": 100, "modeled_units": 50}]}
    r = report(WEST, atlas=atlas, code="IND-A")
    z = r["zoning_feasibility"]
    assert not r["ready"] and "mapped_zoning" not in r
    refs = z["quincy_references"]
    assert "325 sq ft" in refs[0]["summary"] and "below the 10,000" in refs[0]["summary"]
    assert "No parcel yield" in refs[0]["summary"]
    assert z["geographic_layer_checks"][1]["status"] == "unavailable"
    assert z["geographic_layer_checks"][-1]["mapped_overlays"][0]["name"] == "West Quincy Zoning District"
    atlas["districts"][0]["parcel_overlap_pct"] = 96
    assert "partial or competing" in report(WEST, atlas=atlas)["zoning_feasibility"]["quincy_references"][0]["summary"]


def test_extension_aliases_are_exact_and_duplicate_fees_fail():
    assert q.civic("200 Newport Ave Extension") == q.civic("200 Newport Avenue Ext")
    assert q.civic("200 Newport Ave Extension") != q.civic("200 Newport Avenue Ext 1")
    assert q.civic("200 Newport Ave Extension") != q.civic("200 Newport Avenue")
    records = [{"attributes": {"MAP_PAR_ID": "5077-6-", "LOC_ID": SITE["loc_id"], "POLY_TYPE": "FEE",
        "CITY": "QUINCY", "ADDR_NUM": "954", "SITE_ADDR": "954 HANCOCK ST", "FULL_STR": "HANCOCK ST"}}] * 2
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(200, json={
            "spatialReference": {"wkid": 3857}, "features": records}))) as client:
            return await quincy_parcel(client, "954 Hancock Street, Quincy, MA")
    assert asyncio.run(run()) is None


def test_repair_is_limited_to_reviewed_west_geometry_and_keeps_holes():
    import pytest
    from municipal_zoning import atlas_intersections, to_ground
    rings = [[(0, 0), (5, 0), (4, 2), (6, 2), (5, 0), (10, 0), (10, 10), (0, 10), (0, 0)]]
    lot = to_ground(box(0, 0, 10, 10), 42)
    row = {"attributes": {"MUNI": "Quincy", "ZONECOD": "243WQZD", "ZONENAM": "West Quincy Zoning District"},
           "geometry": {"rings": rings}}
    hit = atlas_intersections([row], lot, 42, "QUINCY")["243WQZD"][0][1]
    assert hit.area / lot.area == pytest.approx(.98) and len(hit.interiors) == 1
    row["attributes"]["ZONECOD"] = "243NQZD"
    with pytest.raises(ValueError, match="invalid ring"):
        atlas_intersections([row], lot, 42, "QUINCY")
