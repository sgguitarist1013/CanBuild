import asyncio
import httpx
import pytest
from shapely.geometry import box

import woburn_zoning as w
from municipal_zoning import ATLAS_SOURCE, coverage, woburn_lookup, to_ground
from research_pipeline import public_report

LOT = box(0, 0, 100, 100)
P = {"type": "FEE", "parcel_number": "100107", "full_number": "100107",
     "loc_id": "F_752185_3013960", "assessor_site_address": "100 ATLANTIC AVE"}


def rows(v, key="ZoningAnno", geom=LOT):
    return [({key: v}, geom, geom.intersection(LOT).area)]


def publish(review, p=P, zone="I-P2", **kw):
    atlas = {"source_url": ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
             "districts": [{"code": "347100Atl", "name": "100 Atlantic Ave", "parcel_overlap_pct": 99.5}]}
    return public_report({"address": p["assessor_site_address"], "municipality_match": {"municipality": "Woburn"},
                          "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
                          "parcel": p, "zoning": {"district": zone, "source_url": w.SOURCE,
                                                 "match_method": "At least 98% selected-parcel polygon coverage"},
                          "woburn_map": review, "multifamily_screen": atlas, **kw})


def test_atlantic_separates_signed_section_34_model_limit_and_proposal():
    r = publish(w.map_review(rows("I-P2"), rows("CWCOD") + rows("MBTAOD"), rows("3", "zone"), LOT))
    z = r["zoning_feasibility"]
    assert z["base_district"] == r["mapped_zoning"]["district"] == "I-P2"
    assert not r["ready"] and "base_zoning_unit_rule" not in r and "as_is_market_range" not in r
    assert "1.5 off-street" in z["conditional_paths"][0]["summary"]
    aff, site, project = z["woburn_case_references"]
    assert "15% deed-restricted" in aff["summary"] and aff["source_url"] == w.STATE_LETTER
    assert "six acres" in site["summary"] and site["source_url"] == w.STATE_CONDITIONS
    assert "595 rentals" in project["summary"] and "No transfer" in project["summary"]
    assert project["source_url"] == w.ATLANTIC_PROJECT
    assert z["geographic_layer_checks"][1]["mapped_overlays"][0]["name"] == "Groundwater protection zone 3"
    assert "do not add development rights" in z["geographic_layer_checks"][2]["scope_note"]
    assert coverage("Woburn")["base_map_status"] == "municipal_snapshot"


@pytest.mark.parametrize("lot", ["250801", "200101"])
def test_other_routes_do_not_inherit_section_34_from_atlas_or_wrong_code(lot):
    p = P | {"parcel_number": lot, "full_number": lot, "loc_id": "F_752818_3008158", "assessor_site_address": "194 MISHAWUM RD"}
    r = publish(w.map_review(rows("O-P"), rows("TOD" if lot == "250801" else "SGOD-WM"), [], LOT), p, "O-P")
    z = r["zoning_feasibility"]
    assert z["geographic_overlay_check"]["status"] == "mapped_intersections"
    assert not z["woburn_case_references"] and not z["conditional_paths"]


def test_tbrod_renames_mapped_code_but_keeps_industrial_base_and_separate_path():
    r = publish(w.map_review(rows("I-G"), rows("TBOD"), [], LOT),
                P | {"parcel_number": "540531", "full_number": "540531", "loc_id": "F_760528_2998292",
                     "assessor_site_address": "300 BEGAN WAY"}, "I-G")
    z = r["zoning_feasibility"]
    assert z["base_district"] == "I-G"
    assert "12% affordable" in z["conditional_paths"][0]["summary"]
    assert not z["woburn_case_references"]


def test_split_or_unknown_local_mappings_do_not_claim_entitlement_or_map_clearance():
    review = w.map_review(rows("B-D", geom=box(0,0,99,100)) + rows("S-I", geom=box(99,0,100,100)),
                          rows("UNKNOWN"), None, LOT)
    r = publish(review, P | {"assessor_site_address": "102 ATLANTIC AVE"}, "B-D")
    z = r["zoning_feasibility"]
    assert not z["base_district"] and "mapped_zoning" not in r
    assert not z["conditional_paths"] and not z["woburn_case_references"]
    assert z["geographic_overlay_check"]["status"] == "unavailable"
    assert z["geographic_layer_checks"][1]["status"] == "unavailable"
    for corrupt in ({"fee_matched": False}, {"source_url": w.OVERLAY}, {"district": "B-D"}):
        clean = w.map_review(rows("I-P2"), rows("MBTAOD"), [], LOT)
        assert "mapped_zoning" not in publish(clean | corrupt)


@pytest.mark.parametrize(("address", "offset", "should"), [("100 ATLANTIC AVE ", 0, True),
                                                            ("100 ATLANTIC AVE R", 0, False),
                                                            ("100 ATLANTIC AVE ", 500, False)])
def test_paired_fee_identity_civic_text_and_geometry(address, offset, should):
    async def run():
        def shape(x=0):
            return {"rings": [[[x,0],[x,100],[x+100,100],[x+100,0],[x,0]]]}
        async def handle(req):
            endpoint = str(req.url).split("/query")[0]
            attrs = {w.PARCEL: {"LOC_ID": P["loc_id"], "MAP_PAR_ID": P["parcel_number"], "POLY_TYPE": "FEE",
                                "SITE_ADDR": address, "CITY": "WOBURN", "ZONING": "TBOD"},
                     w.SOURCE: {"ZoningAnno": "I-P2"}, w.OVERLAY: {"ZoningAnno": "MBTAOD"}, w.GROUND: {"zone": "3"}}
            return httpx.Response(200, json={"spatialReference": {"wkid": 3857},
                "features": [{"attributes": attrs[endpoint], "geometry": shape(offset if endpoint == w.PARCEL else 0)}]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            return await woburn_lookup(client, to_ground(LOT, 42.5), 42.5, P)
    r = asyncio.run(run())
    assert bool(r["zoning"]) == should
    if should:
        assert r["zoning"]["district"] == "I-P2"
