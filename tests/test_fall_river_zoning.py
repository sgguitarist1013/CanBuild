import asyncio
import httpx
import pytest
from shapely.geometry import box

import fall_river_zoning as f
from municipal_zoning import ATLAS_SOURCE, SERVICE, coverage, fall_river_lookup, fall_river_parcel, to_ground
from research_pipeline import public_report

LOT = box(0, 0, 100, 100)
PARCEL = {"type": "FEE", "parcel_number": "N-13-21", "full_number": "N-13-21",
          "loc_id": "F_748377_2717640", "assessor_site_address": "5 WATER ST"}
MATCH = "MassGIS address-verified parcel record; not a legal survey"
ATLAS = {"source_url": ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
         "districts": [{"code": "95WTOD", "name": "WTOD", "parcel_overlap_pct": 98.86}]}


def rows(props, geo=LOT):
    return [(props, geo, geo.intersection(LOT).area)]


def published(review, **changes):
    return public_report({"address": "5 Water St, Fall River, MA", "parcel": PARCEL,
                          "municipality_match": {"municipality": "Fall River"}, "verification": {"parcel": MATCH},
                          "zoning": {"district": "WTOD", "source_url": f.SOURCE,
                                     "match_method": "At least 98% selected-parcel polygon coverage"},
                          "fall_river_map": review, "multifamily_screen": ATLAS, **changes})


def test_waterfront_map_shows_conflicting_interpretation_and_separate_incentive():
    review = f.map_review(rows({"Text_": "WTOD"}), rows({"RefName": "AOD"}), rows({"HD_ZONE": "HD 1"}), LOT)
    report = published(review)
    s = report["zoning_feasibility"]
    assert not report["ready"] and "base_zoning_unit_rule" not in report
    assert report["mapped_zoning"]["district"] == s["base_district"] == "WTOD"
    assert s["geographic_overlay_check"]["mapped_overlays"][0]["name"] == "Arts Overlay District"
    hd, state = s["geographic_layer_checks"][1:]
    assert hd["mapped_overlays"][0]["name"] == "HD 1 housing incentive map reference"
    assert "incentive eligibility" in hd["scope_note"]
    assert s["fall_river_hd_amendment"]["source_url"] == f.HD_VOTE
    assert "unverified" in s["fall_river_hd_amendment"]["summary"]
    assert state["mapped_overlays"][0]["rule_url"] == f.STATE_LETTER
    assert "excludes" in state["mapped_overlays"][0]["effect"]
    assert s["conditional_paths"][0]["status"] == "requires_review"
    assert coverage("Fall River")["base_map_status"] == "municipal_snapshot"


def test_split_base_without_guessed_majority_and_no_incentive_negative():
    review = f.map_review(rows({"Text_": "B-N"}, box(0,0,99,100)) + rows({"Text_": "G"}, box(99,0,100,100)), [], [], LOT)
    r = published(review)
    assert r["zoning_feasibility"]["base_district"] is None and "mapped_zoning" not in r
    assert r["zoning_feasibility"]["geographic_layer_checks"][1]["status"] == "unavailable"
    assert not r["zoning_feasibility"]["conditional_paths"]


@pytest.mark.parametrize("overlays", [None, rows({"RefName": "UNKNOWN"}), []])
def test_missing_or_unknown_arts_never_inherits_rule(overlays):
    review = f.map_review(rows({"Text_": "WTOD"}), overlays, [], LOT)
    r = published(review)
    base, _, state = r["zoning_feasibility"]["geographic_layer_checks"]
    assert base["status"] == ("none_in_this_layer" if overlays == [] else "unavailable")
    assert state["mapped_overlays"][0]["rule_url"] == ATLAS_SOURCE
    assert "excludes" not in state["mapped_overlays"][0]["effect"]


@pytest.mark.parametrize("bad", [{"fee_matched": False}, {"source_url": "https://example.com/"}, {"district": "G"}])
def test_source_identity_must_match_for_public_mapping(bad):
    review = f.map_review(rows({"Text_": "WTOD"}), [], [], LOT)
    assert "mapped_zoning" not in published(review | bad)
    assert "mapped_zoning" not in published(review, parcel=PARCEL | {"type": "CONDO"})


@pytest.mark.parametrize("duplicate", [False, True])
def test_directional_legacy_exact_match_rejects_ambiguous_fee(duplicate):
    async def run():
        async def handle(req):
            assert str(req.url).startswith(SERVICE)
            assert "'NO EASTERN AVE'" in req.url.params["where"]
            def row(lot, loc):
                return {"attributes": {"MAP_PAR_ID": lot, "LOC_ID": loc, "POLY_TYPE": "FEE", "ADDR_NUM": "100",
                    "FULL_STR": "NO EASTERN AVE", "SITE_ADDR": "100 NO EASTERN AVE", "CITY": "FALL RIVER"},
                    "geometry": {"rings": [[[-7922000,5111000],[-7922000,5111030],[-7921970,5111030],[-7921970,5111000],[-7922000,5111000]]]}}
            features = [row("L-9-84", "F_756907_2715593")]
            if duplicate:
                features.append(row("L-9-85", "F_756908_2715593"))
            return httpx.Response(200, json={"spatialReference": {"wkid": 3857}, "features": features})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            return await fall_river_parcel(client, "100 North Eastern Avenue, Fall River, MA")
    result = asyncio.run(run())
    assert (result is None) == duplicate
    if result:
        assert result[0]["parcel_number"] == "L-9-84"


@pytest.mark.parametrize("city_offset", [0, 500])
def test_paired_fee_polygon_and_mapserver_query_without_pagination(city_offset):
    async def run():
        def shape(x=0):
            return {"rings": [[[x, 0], [x, 100], [x+100, 100], [x+100, 0], [x, 0]]]}
        async def handle(req):
            assert "resultRecordCount" not in req.url.params
            path = req.url.path.split("/")[-2]
            attrs = {"9": {"MAP_PAR_ID": "N-13-21", "LOC_ID": "F_748377_2717640", "POLY_TYPE": "FEE", "ADDR_NUM": 5},
                     "13": {"Text_": "WTOD"}, "0": {"RefName": "AOD"}, "12": {"HD_ZONE": "HD 1"}}[path]
            return httpx.Response(200, json={"spatialReference": {"wkid": 3857},
                "features": [{"attributes": attrs, "geometry": shape(city_offset if path == "9" else 0)}]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            return await fall_river_lookup(client, to_ground(LOT, 41.705), 41.705, PARCEL)
    result = asyncio.run(run())
    assert bool(result["zoning"]) == (not city_offset)
    assert result["fall_river_map"]["fee_matched"] == (not city_offset)
