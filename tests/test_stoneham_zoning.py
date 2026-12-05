import asyncio

import httpx
import pytest

import municipal_zoning as municipal
import stoneham_zoning as town
from research_pipeline import public_report
from zoning_feasibility import state_3a_geography

SITE = {"type": "FEE", "parcel_number": "284_26_2", "full_number": "284_26_2",
        "loc_id": "F_760887_2995636", "assessor_site_address": "200 FALLON RD"}


def report(site, row):
    atlas = {"source_url": municipal.ATLAS_SOURCE,
             "status": "Mapped Section 3A district intersection" if row else "No district matched in the published state atlas",
             "districts": [dict(zip(("code", "name", "parcel_overlap_pct"), row))] if row else []}
    return public_report({"parcel": site, "municipality_match": {"municipality": "Stoneham"},
                          "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
                          "zoning": {"district": "FALLON", "source_url": town.MAP,
                                     "match_method": "At least 98% selected-parcel polygon coverage"},
                          "multifamily_screen": atlas})


def test_stoneham_does_not_claim_connected_geometry_or_current_map():
    c = municipal.coverage("Stoneham")
    assert not c["base_zoning_connected"] and c["base_map_status"] == "not_connected"
    r = report(SITE, ("284Fallon_MUD", town.FALLON, 99.5))
    assert not r["ready"] and "mapped_zoning" not in r
    z = r["zoning_feasibility"]
    assert z["base_district"] is None and z["conditional_paths"] == []
    assert "indefinitely postponed Article 17" in str(z)
    assert "1.7 parking spaces per dwelling" in str(z)
    assert "former Fallon residential overlay" in str(z)
    assert "base district, not an overlay" in str(z["geographic_layer_checks"])


@pytest.mark.parametrize("code,name,pct,intersection", [
    ("284Fallon_MUD", town.FALLON, 14, "part"),
    ("284NoMain_MUROD", town.NORTH_MAIN, 5.3, "part"),
    ("284NoMain_MUROD", town.NORTH_MAIN, 1.9, "boundary_or_sliver"),
])
def test_small_state_overlap_does_not_publish_whole_site_standards(code,name,pct,intersection):
    p = {**SITE, "parcel_number": "284_17_164", "full_number": "284_17_164"}
    z = report(p, (code,name,pct))["zoning_feasibility"]
    assert z["base_district"] is None
    hit = z["geographic_layer_checks"][0]["mapped_overlays"][0]
    assert hit["intersection"] == intersection
    assert "Do not extend" in hit["effect"]
    assert "before underwriting" not in str(z["stoneham_references"])
    assert "200 Fallon Road" not in str(z)


def test_north_main_written_boundary_and_threshold_are_separate():
    p = {**SITE, "parcel_number": "284_17_156", "full_number": "284_17_156",
         "loc_id": "F_764099_3002813", "assessor_site_address": "224 MAIN ST"}
    r = report(p, ("284NoMain_MUROD", town.NORTH_MAIN, 100))
    z = r["zoning_feasibility"]
    assert "east side of Main Street between Elm and Collincote" in str(z)
    assert "eight or more dwellings" in str(z)
    assert "1.7 parking" not in str(z)
    assert not report({**p, "type": "UNIT"}, None).get("zoning_feasibility")
    atlas = {"source_url": municipal.ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
             "districts": [{"code": "284NoMain_MUROD", "name": town.FALLON, "parcel_overlap_pct": 100}]}
    assert state_3a_geography(atlas, "STONEHAM")["status"] == "unavailable"


def test_stoneham_exact_civic_rejects_suffixes_and_composites():
    a = {"CITY": "STONEHAM", "ADDR_NUM": "200", "FULL_STR": "FALLON RD", "SITE_ADDR": "200 FALLON RD",
         "MAP_PAR_ID": SITE["parcel_number"], "LOC_ID": SITE["loc_id"], "POLY_TYPE": "FEE"}
    geom = {"rings": [[[-7916000, 5231500], [-7916000, 5231520], [-7915980, 5231520],
                       [-7915980, 5231500], [-7916000, 5231500]]]}
    async def go(rows, address):
        def receive(req):
            assert "CITY = 'STONEHAM'" in req.url.params["where"]
            return httpx.Response(200, json={"spatialReference": {"wkid": 3857}, "features": rows})
        async with httpx.AsyncClient(transport=httpx.MockTransport(receive)) as c:
            return await municipal.stoneham_parcel(c, address + ", Stoneham, MA")
    row = {"attributes": a, "geometry": geom}
    assert asyncio.run(go([row], "200 Fallon Rd"))[0]["parcel_number"] == SITE["parcel_number"]
    for address in ("200 Fallon St", "200 Fallon Rd Unit 2", "200-202 Fallon Rd"):
        assert asyncio.run(go([row], address)) is None
    assert asyncio.run(go([row, row], "200 Fallon Rd")) is None
    for change in ({"SITE_ADDR": "200 202 FALLON RD"}, {"MAP_PAR_ID": "284_26_2-3"}, {"CITY": "MELROSE"}):
        assert asyncio.run(go([{**row, "attributes": {**a, **change}}], "200 Fallon Rd")) is None
