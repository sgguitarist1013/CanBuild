import asyncio

import httpx
import pytest
from shapely.geometry import box

import dartmouth_zoning as town
from municipal_zoning import SERVICE, coverage, dartmouth_parcel, dartmouth_street
from research_pipeline import public_report

VERIFICATION = "MassGIS address-verified parcel record; not a legal survey"
SITE = {"type": "FEE", "parcel_number": "163_63", "full_number": "163_63",
        "loc_id": "F_783191_2693446", "assessor_site_address": "813 STATE RD"}


def fixture(*, town_name="Dartmouth", ok=VERIFICATION, fields=None, ref_fields=None):
    return public_report({
        "address": "813 STATE RD", "municipality_match": {"municipality": town_name},
        "verification": {"parcel": ok}, "parcel": {**SITE, **(fields or {})},
        "zoning": {"district": "GB", "historical_reference": True,
                   "map_feed": "historical_municipal_geopdf", "source_url": town.MAP_URL},
        "dartmouth_layers": {
            "source_url": town.STATE_MAP, "parcel_number": SITE["parcel_number"],
            "loc_id": SITE["loc_id"], "map_date_confirmed": False, "overlaps_pct": {"LP": 99, "FC": 0.7},
            **(ref_fields or {}),
        },
    })


def test_dartmouth_keeps_exact_map_reference_approval_and_overlays_distinct():
    result = fixture()
    z = result["zoning_feasibility"]
    assert result["historical_zoning_reference"]["district_name"] == "General Business (GB)"
    assert result["historical_zoning_reference"]["map_date"] == "June 6, 2023"
    assert result["ready"] is False and "mapped_zoning" not in result
    assert z["base_district"] is z["base_concept"] is None and not z["conditional_paths"]
    assert z["dartmouth_agenda_reference"]["source_url"].endswith("_12072026-5973")
    assert "not a decision" in z["dartmouth_agenda_reference"]["summary"]
    local, lp, fc, wf, mo = z["geographic_layer_checks"]
    assert local["status"] == "unavailable"
    assert lp["mapped_overlays"][0]["intersection"] == "most_or_all"
    assert fc["mapped_overlays"][0]["intersection"] == "boundary_or_sliver"
    assert wf["status"] == mo["status"] == "none_in_this_layer"
    assert "current legal applicability are not verified" in lp["scope_note"]
    assert coverage("Dartmouth")["base_map_status"] == "historical_reference"


@pytest.mark.parametrize("fields", [{"type": "ROW"}, {"loc_id": "F_783191_2693447"}, {"full_number": "163_64"},
                                    {"parcel_number": "163_64"}, {"assessor_site_address": "810 STATE RD"}])
def test_dartmouth_agenda_record_never_leaks_to_neighbor_or_non_fee(fields):
    assert not fixture(fields=fields).get("zoning_feasibility", {}).get("dartmouth_agenda_reference")


@pytest.mark.parametrize("ref", [{"loc_id": "F_783191_2693447"}, {"map_date_confirmed": True},
                                {"overlaps_pct": {"LP": True}}, {"overlaps_pct": {"evil": 100}},
                                {"source_url": "https://example.com"}])
def test_unjustified_overlay_input_never_publishes_an_intersection(ref):
    assert len(fixture(ref_fields=ref)["zoning_feasibility"]["geographic_layer_checks"]) == 1


def test_dartmouth_geometric_threshold_requires_exact_single_district():
    base, overlays = town._snapshot()
    assert len(base) == 14 and set(overlays) == set(town.OVERLAYS)
    lot = box(0, 0, 100, 100)
    assert town._base_match(lot, {"GB": box(0,0,98,100)}) == "GB"
    assert town._base_match(lot, {"GB": box(0,0,97.999,100)}) is None
    assert town._base_match(lot, {"GB": box(0,0,100,100), "GR": box(98.99,0,100,100)}) is None
    assert dartmouth_street("9 Roller Coaster Way, North Dartmouth, MA 02747") == "9 Roller Coaster Way"
    assert dartmouth_street("9 Roller Coaster Way, Dartmouth, NH") is None


def test_exact_civic_lookup_refuses_two_fee_parcels_at_208_elm():
    import math
    x,y=6378137*math.radians(-70.94),6378137*math.asinh(math.tan(math.radians(41.585)))
    def row(lot, loc):
        return {"attributes": {"MAP_PAR_ID": lot, "LOC_ID": loc, "POLY_TYPE": "FEE", "ADDR_NUM": "208",
                               "FULL_STR": "ELM ST", "SITE_ADDR": "208 ELM ST", "CITY": "DARTMOUTH", "FY": 2026},
                "geometry": {"rings": [[[x,y],[x,y+20],[x+20,y+20],[x+20,y],[x,y]]]}}
    one = row("112_8","F_808529_2674174")
    two = row("112_9","F_808489_2674404")
    async def run(features):
        def respond(request):
            assert str(request.url).startswith(SERVICE)
            assert "CITY = 'DARTMOUTH'" in request.url.params["where"]
            return httpx.Response(200,json={"spatialReference":{"wkid":3857},"features":features})
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            return await dartmouth_parcel(client,"208 Elm Street, South Dartmouth, MA")
    assert asyncio.run(run([one]))[0]["parcel_number"] == "112_8"
    assert asyncio.run(run([one,two])) is None
