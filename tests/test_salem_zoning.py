import asyncio

import httpx
from shapely.geometry import box

import municipal_zoning as municipal
from research_pipeline import public_report
import salem_zoning as city

FEE = {"type": "FEE", "full_number": "41-0278", "parcel_number": "41-0278",
       "loc_id": "M_250754_919310", "assessor_site_address": "10 BLANEY STREET"}
LOT = box(0, 0, 100, 100)


def row(a, geom=LOT):
    return a, geom, geom.area


def assemble(base, layers, parcel=FEE, atlas=None, verify=True):
    review = city.map_review(base, layers, LOT)
    z = ({"district": review["district"], "source_url": city.SOURCE,
          "match_method": "At least 98% selected-parcel polygon coverage"} if review["district"] else None)
    return public_report({"municipality_match": {"municipality": "Salem"}, "parcel": parcel,
                "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey" if verify else "unverified"},
                "zoning": z, "salem_map": review, "multifamily_screen": atlas})


def test_dated_base_screen_withholds_split_even_with_signed_project():
    r = assemble([row({"ZONE_CODE": "I"}, box(0, 0, 84, 100)),
                  row({"ZONE_CODE": "B1"}, box(84, 0, 92, 100))],
                 {"coastal": [row({}, box(0, 0, 90, 100))], "fema": []})
    assert not r["ready"] and "mapped_zoning" not in r
    screen = r["zoning_feasibility"]
    assert screen["base_district"] is None and screen["conditional_paths"] == []
    assert "Lot 278" in screen["salem_references"][0]["summary"]
    assert "I (84%)" in screen["salem_references"][1]["summary"]
    assert "projected 2070 flood elevation" in screen["salem_references"][2]["summary"]
    assert screen["geographic_overlay_check"]["mapped_overlays"][0]["intersection"] == "part"
    assert city.case_reference({**FEE,"assessor_site_address":"10A Blaney Street"}) is None
    assert city.case_reference({**FEE,"parcel_number":"41-0258","full_number":"41-0258"}) is None


def test_b5_coastal_trigger_and_fema_geographies_are_separate():
    atlas = {"source_url": municipal.ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
             "districts": [{"code": "258B5", "name": "Central Business District", "parcel_overlap_pct": 100,
                            "modeled_units": 1100}]}
    r = assemble([row({"ZONE_CODE":"B5"})], {"coastal":[row({})],
                    "fema":[row({"SFHA_TF":"T","FLD_ZONE":"AE"},box(0,0,20,100)),
                            row({"SFHA_TF":"F","FLD_ZONE":"X"},box(20,0,100,100))]}, atlas=atlas)
    assert r["mapped_zoning"]["district"] == "B5" and not r["ready"]
    z = r["zoning_feasibility"]
    assert z["base_district"] == "B5" and z["conditional_paths"] == []
    assert z["salem_references"][-1]["title"] == "Central Business (B5) applicability not established"
    assert [o["name"] for o in z["geographic_layer_checks"][1]["mapped_overlays"]] == ["FEMA zone AE"]
    assert z["geographic_layer_checks"][1]["mapped_overlays"][0]["intersection"] == "part"
    assert z["geographic_layer_checks"][-1]["mapped_overlays"][0]["name"] == "Central Business District"
    assert "modeled_units" not in str(z)


def test_base_and_layer_unknown_and_unverified_identity_stay_separate():
    assert city.map_review([row({"ZONE_CODE":"B5"},box(0,0,97.99,100))], {}, LOT)["district"] is None
    split = [row({"ZONE_CODE":"B5"}),row({"ZONE_CODE":"R2"},box(0,0,1,100))]
    assert city.map_review(split, {}, LOT)["district"] is None
    unknown = city.map_review(None, {"fema":[row({"SFHA_TF": None,"FLD_ZONE":"AE"})], "coastal":[]}, LOT)
    assert unknown["state"] == "unavailable"
    assert unknown["layers"]["fema"]["status"] == "unavailable"
    assert unknown["layers"]["coastal"]["status"] == "none_in_this_layer"
    assert "zoning_feasibility" not in assemble([row({"ZONE_CODE":"I"})], {}, verify=False)
    assert municipal.coverage("SALEM")["base_map_status"] == "municipal_snapshot"


def test_salem_requires_fee_identity_and_rejects_duplicate_records():
    attr = {"MAP_PAR_ID": "35-0023", "LOC_ID": "M_249594_919306", "POLY_TYPE": "FEE",
            "CITY":"SALEM","ADDR_NUM":"50","FULL_STR":"WASHINGTON STREET","SITE_ADDR":"50 WASHINGTON STREET"}
    def handle(req):
        assert "'WASHINGTON STREET'" in req.url.params["where"]
        return httpx.Response(200,json={"spatialReference":{"wkid":3857},"features":[{"attributes":attr}]*2})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as c:
            return await municipal.salem_parcel(c,"50 Washington St, Salem, MA")
    assert asyncio.run(run()) is None


def test_derby_december_decision_only_for_the_exact_named_fee_site():
    fee = {"type":"FEE","parcel_number":"34-0408","full_number":"34-0408",
           "loc_id":"M_250266_919002","assessor_site_address":"201 DERBY STREET"}
    ref = city.case_reference(fee)
    assert ref["source_url"].endswith("/10434")
    assert "December 4, 2026" in ref["summary"] and "combined 57 Wharf UCB/UCC and 201 Derby" in ref["summary"]
    assert "does not assign those dwellings to 201 Derby alone" in ref["summary"]
    assert city.case_reference({**fee,"assessor_site_address":"57 WHARF STREET"}) is None
    assert city.case_reference({**fee,"loc_id":"M_250266_919003"}) is None
