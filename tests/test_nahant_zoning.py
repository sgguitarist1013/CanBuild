import asyncio

import httpx
from shapely.geometry import box

import municipal_zoning as muni
import nahant_zoning as nahant
import zoning_feasibility as feasibility


def test_civic_suffix_and_range_are_exact():
    a = {"SITE_ADDR": "65 A BASS POINT RD", "ADDR_NUM": "65", "CITY": "NAHANT", "FULL_STR": "BASS POINT RD"}
    assert nahant.state_match(a, nahant.civic_parts("65A Bass Point Road"))
    assert not nahant.state_match(a, nahant.civic_parts("65 Bass Point Road"))
    assert not nahant.state_match(a, nahant.civic_parts("65B Bass Point Road"))
    b = {**a, "SITE_ADDR": "43-47  SEA VIEW AV", "ADDR_NUM": "43-47", "FULL_STR": "SEA VIEW AV"}
    assert nahant.state_match(b, nahant.civic_parts("43–47 Sea View Avenue"))
    assert not nahant.state_match(b, nahant.civic_parts("43 Sea View Avenue"))
    assert not nahant.civic_parts("0 Sea Breeze Ln")
    assert not nahant.civic_parts("47-43 Sea View Avenue")
    assert not nahant.civic_parts("65 Bass Point Rd Unit A")


def test_unique_fee_service_checks_full_identity_and_massgis_crs():
    def row(address, lot, loc):
        return {"attributes": {"SITE_ADDR": address, "ADDR_NUM": "65", "FULL_STR": "BASS POINT RD",
                               "CITY": "NAHANT", "POLY_TYPE": "FEE", "MAP_PAR_ID": lot, "LOC_ID": loc, "FY": 2027},
                "geometry": {"rings": [[[-7896400, 5223900], [-7896400, 5223925], [-7896380, 5223925],
                                        [-7896380, 5223900], [-7896400, 5223900]]]}}
    regular = row("65  BASS POINT RD", "19-0-59", "M_246537_907722")
    suffix = row("65 A BASS POINT RD", "19-0-60", "M_246556_907703")
    rows = [regular, suffix]
    seen = []
    def handler(req):
        seen.append(req)
        assert "ADDR_NUM = '65' AND CITY = 'NAHANT' AND POLY_TYPE = 'FEE'" in req.url.params["where"]
        return httpx.Response(200, json={"spatialReference": {"wkid":3857}, "features": rows})
    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            for addr, expected in [("65 Bass Point Rd", regular), ("65 A Bass Point Rd", suffix), ("65A Bass Point Rd", suffix)]:
                pick = await muni.nahant_parcel(client, addr+", Nahant, MA")
                assert pick[0]["loc_id"] == expected["attributes"]["LOC_ID"]
            rows.append(suffix)
            assert not await muni.nahant_parcel(client, "65A Bass Point Rd, Nahant, MA")
            assert not await muni.nahant_parcel(client, "0 Sea Breeze Ln, Nahant, MA")
            assert len(seen)==4
    asyncio.run(check())


def test_overlay_geography_is_not_entitlement_or_base_map():
    parcel = {"type":"FEE","parcel_number":"19-0-59","full_number":"19-0-59","loc_id":"M_246537_907722",
              "assessor_site_address":"65  BASS POINT RD"}
    def state(share, code="196MOD"):
        return feasibility.state_3a_geography(
            {"source_url":muni.ATLAS_SOURCE,"status":"Mapped Section 3A district intersection",
             "districts":[{"code":code,"name":"Multi-family Overlay District","parcel_overlap_pct":share}]}, "NAHANT")
    z = nahant.first_pass(parcel, state(2.9005))
    assert z["base_district"] is None and z["base_concept"] is None and not z["conditional_paths"]
    assert z["geographic_layer_checks"][0]["mapped_overlays"][0]["intersection"] == "part"
    assert state(.4)["mapped_overlays"][0]["intersection"] == "boundary_or_sliver"
    assert state(99, "999MOD")["status"] == "unavailable"
    assert "84-unit district-wide total including built or permitted" in z["nahant_references"][2]["summary"]
    assert "128 additional" in z["nahant_references"][2]["summary"]
    assert muni.coverage("Nahant")["base_map_status"] == "not_connected"
    assert nahant.first_pass({**parcel,"assessor_site_address":"0 Sea Breeze Ln"}, state(84)) is None
    record = {"parcel_record":{"match":"point_only"}}
    assert feasibility.first_pass("NAHANT",record,[],premise=parcel) is None


def test_historical_amendment_requires_both_ids_and_civic():
    p = {"type":"FEE","parcel_number":"24-0-48","full_number":"24-0-48","loc_id":"M_246595_909066",
         "assessor_site_address":"96 NAHANT RD"}
    assert "Life Saving Station" in str(nahant.first_pass(p,None))
    assert "Life Saving Station" not in str(nahant.first_pass({**p,"loc_id":"M_246595_909065"},None))
    assert "Life Saving Station" not in str(nahant.first_pass({**p,"assessor_site_address":"96A NAHANT RD"},None))


def test_current_coastal_shapes_union_and_fail_closed():
    rows=[{"attributes":{"FLD_ZONE":"VE","SFHA_TF":"T","DFIRM_ID":"25009C"},"geometry":box(0,0,3,10)},
          {"attributes":{"FLD_ZONE":"VE","SFHA_TF":"T","DFIRM_ID":"25009C"},"geometry":box(2,0,5,10)},
          {"attributes":{"FLD_ZONE":"AE","SFHA_TF":"T","DFIRM_ID":"25009C"},"geometry":box(9.9,0,10.3,10)}]
    p=box(0,0,10,10)
    cr=nahant.flood_result(p,rows,False,lambda x:x)
    assert cr["status"]=="mapped_intersections"
    assert {h["name"]:h["parcel_overlap_pct"] for h in cr["mapped_overlays"]}=={"FEMA Zone VE":50,"FEMA Zone AE":1}
    assert nahant.flood_result(p,[],False,lambda x:x)["status"]=="none_in_this_layer"
    assert nahant.flood_result(p,[],True,lambda x:x)["status"]=="unavailable"
    rows[0]["attributes"]["DFIRM_ID"]="25017C"
    assert nahant.flood_result(p,rows,False,lambda x:x)["status"]=="unavailable"
