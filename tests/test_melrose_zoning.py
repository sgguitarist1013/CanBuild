import asyncio
import math
import json
from pathlib import Path

import httpx
import pytest
from shapely.geometry import box

import melrose_zoning as town
import municipal_zoning as municipal
from research_pipeline import public_report
from zoning_feasibility import state_3a_geography

FIXTURES = json.loads((Path(__file__).parent / "fixtures/melrose_fee_controls.json").read_text())


def test_city_reference_scope():
    assert len(town.shapes()) == 17
    c = municipal.coverage("Melrose")
    assert c["base_map_status"] == "historical_reference" and not c["base_zoning_connected"]


@pytest.mark.parametrize("row", FIXTURES, ids=[r["attributes"]["SITE_ADDR"] for r in FIXTURES])
def test_exact_city_controls(row):
    parcel = municipal.esri_polygon(row["geometry"])
    result = town.screen(municipal.to_ground(parcel, 42.46), 3.280839895 * math.cos(math.radians(42.46)))
    districts = {"562": ("UR-D", None, None), "1": ("I-A", None, "most_or_all"),
                 "25": ("UR-A", None, None), "102": ("BB-1", "most_or_all", None),
                 "78": ("UR-A", None, "part")}
    base, corridor, growth = districts[row["attributes"]["ADDR_NUM"]]
    assert result["district"] == base
    for layer, expected in zip(result["city_layers"], (corridor, growth)):
        assert [r["intersection"] for r in layer["mapped_overlays"]] == ([expected] if expected else [])


def test_exact_schedule_does_not_convert_to_yield_and_mixed_use_not_stacked():
    site = {"type": "FEE", "parcel_number": "B2-0-21", "full_number": "B2-0-21",
            "loc_id": "F_771922_2985822", "assessor_site_address": "1 WASHINGTON ST"}
    state = {"source_url": municipal.ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
             "districts": [{"code": "178SGD", "name": "SGD", "parcel_overlap_pct": 99.1},
                           {"code": "178BA-1", "name": "BA-1", "parcel_overlap_pct": .9}]}
    raw = {"municipality_match": {"municipality": "Melrose"},
           "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
           "parcel": site, "zoning": {"district": "I-A", "source_url": town.MAP, "historical_reference": True},
           "melrose_map": {"source_url": town.MAP, "district": "I-A",
                           "city_layers": [{"mapped_overlays": [{"name": town.OVERLAYS["SGD"][0],
                                                                  "intersection": "most_or_all"}]}]},
           "multifamily_screen": state}
    r = public_report(raw)
    assert not r["ready"] and "mapped_zoning" not in r
    z = r["zoning_feasibility"]
    assert z["base_district"] is None and z["conditional_paths"] == []
    assert "half-acre minimum site" in str(z["melrose_references"])
    assert "1.25" in str(z["melrose_references"])
    assert "mandatory mixed-use" in str(z["geographic_layer_checks"][-1])
    assert z["geographic_layer_checks"][-1]["mapped_overlays"][1]["intersection"] == "boundary_or_sliver"
    for patch in ({"loc_id": "F_771922_2985823"}, {"parcel_number": "B2-0-25", "full_number": "B2-0-25"}):
        out = public_report({**raw, "parcel": {**site, **patch}})
        assert "half-acre minimum site" not in str(out)
    assert not public_report({**raw, "parcel": {**site, "type": "UNIT"}}).get("zoning_feasibility")
    wrong = {**state, "districts": [{"code": "178SGD", "name": "URD", "parcel_overlap_pct": 100}]}
    assert state_3a_geography(wrong, "MELROSE")["status"] == "unavailable"


def test_bad_bd_geometry_affects_only_relevant_check():
    bad = {"attributes": {"MUNI": "Melrose", "ZONECOD": "178BD", "ZONENAM": "BD"},
           "geometry": {"rings": [[(8, 8), (9, 9), (8, 9), (9, 8), (8, 8)]]}}
    assert municipal.atlas_intersections([bad], municipal.to_ground(box(0, 0, 1, 1), 42.46),
                                         42.46, "MELROSE", envelope=True) == {}
    with pytest.raises(ValueError, match="invalid ring"):
        municipal.atlas_intersections([bad], municipal.to_ground(box(8, 8, 9, 9), 42.46),
                                       42.46, "MELROSE", envelope=True)


def test_strict_civic_rejects_duplicate_wrong_unit_and_composite():
    row = FIXTURES[0]
    async def go(rows, a):
        def respond(req):
            assert "CITY = 'MELROSE'" in req.url.params["where"]
            return httpx.Response(200, json={"spatialReference": {"wkid": 3857}, "features": rows})
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            return await municipal.melrose_parcel(client, a + ", Melrose, MA")
    assert asyncio.run(go([row], "562 Main St"))[0]["parcel_number"] == "C8-0-80"
    assert asyncio.run(go([row, row], "562 Main St")) is None
    assert asyncio.run(go([row], "562 Main St Unit 2")) is None
    for patch in [{"SITE_ADDR": "562-566 MAIN ST"}, {"MAP_PAR_ID": "C8-0-80-81"}, {"CITY": "MALDEN"}]:
        replaced = {**row, "attributes": {**row["attributes"], **patch}}
        assert asyncio.run(go([replaced], "562 Main St")) is None
