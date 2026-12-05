import asyncio

import httpx
import pytest
from shapely.geometry import box

import medway_zoning as local
from municipal_zoning import SERVICE, coverage, medway_parcel, medway_street
from research_pipeline import public_report

MASSGIS = "MassGIS address-verified parcel record; not a legal survey"
PARCEL = {"parcel_number": "41-006", "full_number": "41-006", "loc_id": "M_207890_878152",
          "assessor_site_address": "1 RICHARD RD", "type": "FEE"}


def report(*, town="Medway", verification=MASSGIS, fields=None, district="AR3"):
    return public_report({
        "address": "1 RICHARD RD", "municipality_match": {"municipality": town},
        "verification": {"parcel": verification},
        "parcel": {**PARCEL, **(fields or {})},
        "zoning": {"district": district, "source_url": local.MAP_URL, "historical_reference": True,
                   "map_feed": "historical_municipal_geopdf"},
    })


def test_medway_map_reference_is_not_current_zoning_or_clearance():
    out = report()
    historic = out["historical_zoning_reference"]
    panel = out["zoning_feasibility"]
    assert historic["source_url"] == local.MAP_URL and historic["map_date"] == "January 8, 2026"
    assert historic["district_name"] == "Agricultural Residential III (AR-III)"
    assert panel["base_district"] is panel["base_concept"] is None
    assert panel["geographic_overlay_check"]["status"] == "unavailable"
    assert panel["geographic_overlay_check"]["mapped_overlays"] == []
    assert panel["medway_code_reference"]["fall_vote_url"] == local.FALL_VOTE_URL
    assert out["ready"] is False and "mapped_zoning" not in out
    assert coverage("Medway")["base_map_status"] == "historical_reference"


@pytest.mark.parametrize("kwargs", [{"town": "Medford"}, {"verification": "unverified"},
                                    {"fields": {"type": "ROW"}}, {"fields": {"full_number": "32-090"}},
                                    {"fields": {"loc_id": "F_208375_0876582"}}, {"district": "unknown"}])
def test_dated_medway_reference_requires_exact_fees_and_known_code(kwargs):
    assert "historical_zoning_reference" not in report(**kwargs)


def test_thin_margin_split_coincidence_and_all_fourteen_pinned_shapes():
    assert len(local._districts()) == 14
    p = box(0, 0, 100, 100)
    assert local._match(p, {"VR": box(0, 0, 98, 100)}) == "VR"
    assert local._match(p, {"VR": box(0, 0, 97.9999, 100)}) is None
    assert local._match(p, {"VR": box(0, 0, 99, 100), "VC": box(90, 0, 100, 100)}) is None
    assert local._match(p, {"VR": box(0, 0, 60, 100), "VC": box(60, 0, 100, 100)}) is None


def test_legacy_address_number_does_not_drop_letter_suffix():
    row = {"attributes": {"MAP_PAR_ID": "60-122", "LOC_ID": "M_208375_876582", "POLY_TYPE": "FEE",
                           "SITE_ADDR": "155 A VILLAGE ST", "ADDR_NUM": "155", "FULL_STR": "VILLAGE ST",
                           "CITY": "MEDWAY", "FY": 2026},
           "geometry": {"rings": [[[-7950000, 5180000], [-7950000, 5180010], [-7949990, 5180010],
                                   [-7949990, 5180000], [-7950000, 5180000]]]}}
    # Get the actual projected test point, but make this synthetic square.
    import math
    x = 6378137 * math.radians(-71.40)
    y = 6378137 * math.asinh(math.tan(math.radians(42.15)))
    row["geometry"]["rings"] = [[[x,y],[x,y+15],[x+15,y+15],[x+15,y],[x,y]]]

    async def run(address, features):
        def respond(request):
            assert str(request.url).startswith(SERVICE)
            pred = request.url.params["where"]
            assert "CITY = 'MEDWAY'" in pred and "ADDR_NUM = '155'" in pred and "'VILLAGE ST'" in pred
            return httpx.Response(200, json={"spatialReference": {"wkid": 3857}, "features": features})
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            return await medway_parcel(client, address)

    assert medway_street("155 VillaGe Street, Medway, Massachusetts") == "155 VillaGe Street"
    assert medway_street("155 Village Street, Medfield, MA") is None
    assert asyncio.run(run("155 Village Street, Medway, MA", [row])) is None
    assert asyncio.run(run("155 A Village Street, Medway, MA", [row]))[0]["parcel_number"] == "60-122"
    assert asyncio.run(run("155A Village Street, Medway, MA", [row, row])) is None
    assert not local.same_civic("155 A VILLAGE ST", "155 Village Street")
