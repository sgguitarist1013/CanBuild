import asyncio

from fastapi.testclient import TestClient
import httpx
import pytest

import app as server
import cambridge_parcels as city


def address(n, parcel="36-13", street="Hunting St", coordinates=(-71.0911, 42.3734)):
    return {"stnm":n, "full_addr":f"{n} {street}", "ml":parcel,
            "the_geom":{"type":"Point","coordinates":list(coordinates)}}


def geometry(point, parcel="36-13"):
    x,y=point.x,point.y
    ring=[[x-20,y-18],[x-20,y+18],[x+20,y+18],[x+20,y-18],[x-20,y-18]]
    return {"spatialReference":{"wkid":102100,"latestWkid":3857}, "features":[{
        "attributes":{"ML":parcel,"LOC_ID":"exact-lot", "POLY_TYPE":None},
        "geometry":{"rings":[ring]}}]}


def test_range_requires_exact_endpoints_and_one_map_lot():
    rows=[address("21"),address("23"),address("21","wrong","Hunting Ave")]
    assert city.select_identity(rows,"21-23",["HUNTING","STREET"])[0]=="36-13"
    assert city.select_identity(rows[:1],"21-23",["HUNTING","STREET"]) is None
    assert city.select_identity([address("21"),address("23","36-14")],
                                "21-23",["HUNTING","STREET"]) is None
    assert city.select_identity([address("21-23")],"21-23",["HUNTING","STREET"])[0]=="36-13"
    assert city.select_identity([address("21-23"),address("23","36-14")],
                                "21-23",["HUNTING","STREET"]) is None


def test_geometry_must_match_and_be_close_to_registered_address():
    def respond(req):
        if req.url.path.endswith("4ftb-8ne5.json"):
            return httpx.Response(200,json=[address("21")])
        if "Zoning_Overlay_Districts" in req.url.path:
            assert req.url.params["geometryType"] == "esriGeometryEnvelope"
            return httpx.Response(200, json={"features": []})
        if req.url.path.endswith("/query"):
            elsewhere=city.point_for(address("21",coordinates=(-71.09,42.374)))
            return httpx.Response(200,json=geometry(elsewhere))
        return httpx.Response(503,json={})
    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            assert await city.lookup(client,"21 Hunting St, Cambridge, MA") is None
    asyncio.run(check())


@pytest.mark.parametrize("slow_ordinance_source", [False, True])
def test_hunting_range_uses_cambridge_sources_without_census_or_assumed_units(monkeypatch, tmp_path, slow_ordinance_source):
    seen=[]
    pt=city.point_for(address("21"))
    def respond(req):
        seen.append(req.url.path)
        if req.url.path.endswith("4ftb-8ne5.json"):
            assert "upper(stname) like 'HUNTING%'" in req.url.params["$where"]
            return httpx.Response(200,json=[address("21"),address("23"),address("21","55-1","Hunting Ave")])
        if "Zoning_Overlay_Districts" in req.url.path:
            assert req.url.params["geometryType"] == "esriGeometryEnvelope"
            return httpx.Response(200, json={"features": []})
        if "/Buildings/" in req.url.path:
            if slow_ordinance_source:
                return httpx.Response(503)
            data = geometry(pt)
            g = data["features"][0]
            g["attributes"] = {"TYPE": "BLDG", "OBJECTID": 7315}
            return httpx.Response(200, json=data)
        if req.url.path.endswith("/query"):
            assert req.url.params["where"]=="ML='36-13'"
            return httpx.Response(200,json=geometry(pt))
        if req.url.path.endswith("4xjz-zvc9.json"):
            if "interior_livingarea" in req.url.params.get("$select", ""):
                return httpx.Response(200, json=[{
                    "yearofassessment":"2027", "map_lot":"36-13", "gisid":"36-13",
                    "address":"21-23 Hunting St", "bldgnum":"1", "stateclasscode":"109",
                    "interior_livingarea":"2040", "finishedbasementgross":"0", "unfinishedbasementgross":"920",
                }])
            return httpx.Response(200,json=[{"yearofassessment":"2027","map_lot":"36-13","landarea":"4410"}])
        raise AssertionError(req.url)
    factory=httpx.AsyncClient
    monkeypatch.setattr(server.httpx,"AsyncClient",lambda **kwargs:factory(transport=httpx.MockTransport(respond),**kwargs))
    async def zoning(*args,**kwargs):
        return {"district":"C-1","source_url":"https://www.cambridgema.gov/zoning",
                "match_method":"At least 98% selected-parcel polygon coverage"}
    async def overlays(*args,**kwargs):
        return {}
    monkeypatch.setattr(server.municipal_zoning,"cambridge_lookup",zoning)
    monkeypatch.setattr(server.municipal_zoning,"multifamily_screen",overlays)
    if slow_ordinance_source:
        cache = server.zoning_research.ResearchCache(tmp_path / "zoning.sqlite")
        async def slow_discovery(*args):
            await asyncio.Event().wait()
        monkeypatch.setattr(server.zoning_research, "cache", lambda: cache)
        monkeypatch.setattr(server.zoning_research, "discover", slow_discovery)
        monkeypatch.setattr(server, "PROPERTY_ZONING_RESEARCH_WAIT_SECONDS", 0.01)
    else:
        monkeypatch.setattr(server,"search_zoning_sources",overlays)
    result=TestClient(server.app).get("/api/property",params={"address":"21–23 Hunting Street, Cambridge, MA"}).json()
    if slow_ordinance_source:
        assert "cambridge_mapped_building_outlines" not in result
    else:
        assert result["cambridge_mapped_building_outlines"]["primary_map_outlines"] == 1
        assert result["cambridge_mapped_building_outlines"]["parcel_number"] == "36-13"
    assert len(seen)==6
    assert result["cambridge_assessor_areas"]["assessor_unfinished_basement_gross_sqft"] == 920
    assert result["parcel_record"]["parcel_number"]=="36-13"
    assert result["parcel_record"]["approximate_lot_sqft"]==4410
    assert result["parcel_record"]["address_source_url"]==city.ADDR_SOURCE
    assert result["ready"] is False
    assert result["mapped_zoning"]["district"]=="C-1"
    assert result["cambridge_overlay_map"]["status"] == "none_in_this_layer"
    assert result["base_zoning_unit_rule"]["basis"]=="no_base_residential_lot_area_per_unit"
    assert any("lawful" in label.lower() for label in result["remaining_checks"])
    assert not any(k in result for k in ("existing_building","current_valuation","developer_comparison"))


def test_assessor_area_screen_never_mixes_basement_living_or_occupancy():
    from research_pipeline import public_report

    row = {"map_lot": "36-13", "gisid": "36-13", "bldgnum": "1", "address": "21-23 Hunting St",
           "stateclasscode": "109", "yearofassessment": "2027", "interior_livingarea": "2040",
           "finishedbasementgross": "0", "unfinishedbasementgross": "920", "interior_numunits": 0,
           "condition_yearbuilt": "1873", "assessedvalue": "1965600", "taxdistrict": "R1"}

    async def query(rows):
        async with httpx.AsyncClient(transport=httpx.MockTransport(
                lambda _: httpx.Response(200, json=rows))) as client:
            return await city.assessor_building_areas(client, "36-13", "21–23 Hunting St, Cambridge, MA")

    areas = asyncio.run(query([row]))
    assert areas["assessor_living_sqft"] == 2040
    assert areas["assessor_year_built"] == 1873
    assert areas["assessor_finished_basement_gross_sqft"] == 0
    assert areas["assessor_unfinished_basement_gross_sqft"] == 920
    assert "interior_numunits" not in areas and "zoning_gfa" not in areas
    for alternate in ([], [row, {**row, "bldgnum": "2"}], [{**row, "unit": "1"}],
                      [{**row, "address": "23 Hunting Ave"}],
                      [{**row, "gisid": "36-99"}], [{**row, "stateclasscode": "102"}]):
        assert asyncio.run(query(alternate)) is None
    report = {"parcel": {"parcel_number": "36-13", "assessor_site_address": "21–23 Hunting St"},
              "municipality_match": {"municipality": "Cambridge"},
              "verification": {"parcel": city.VERIFICATION}, "cambridge_assessor_areas": areas}
    rendered = public_report(report)
    assert "assessed_value_usd" not in rendered["cambridge_assessor_areas"] and rendered["ready"] is False
    tax = rendered["cambridge_residential_tax_reference"]
    assert tax["assessment_source_url"] == city.ASSESSOR_SOURCE
    assert tax["rate_source_url"] == city.FY27_TAX_RATE_SOURCE
    assert tax["annual_base_tax_usd"] == 13660.92
    assert tax["monthly_equivalent_usd"] == 1138.41
    commercial = asyncio.run(query([{**row, "taxdistrict": "C1"}]))
    assert city.residential_tax_reference(commercial) is None
    historic = rendered["cambridge_demolition_reference"]
    assert historic["assessor_year_built"] == 1873
    assert historic["historical_inventory"]["survey_year"] == 1964
    assert historic["possible_delay_months"] == 12
    assert "existing_building" not in rendered
    assert "historical_inventory" not in city.demolition_reference("36-99", "21-23 Hunting St", areas)
    assert "historical_inventory" not in city.demolition_reference("36-13", "21-23 Hunting Ave", areas)

    report["verification"] = {}
    assert "cambridge_residential_tax_reference" not in public_report(report)
    assert "cambridge_assessor_areas" not in public_report(report)
    assert "cambridge_demolition_reference" not in public_report(report)


@pytest.mark.anyio
async def test_cambridge_outlines_use_ground_overlap_not_neighbors_or_sheds():
    from shapely.geometry import box

    lat = 42.37
    parcel = city.to_ground(box(0, 0, 20, 20), lat)

    def outline(oid, kind, x1, x2, y1, y2):
        return {"attributes": {"OBJECTID": oid, "TYPE": kind}, "geometry": {"rings": [[
            [x1, y1], [x1, y2], [x2, y2], [x2, y1], [x1, y1],
        ]]}}

    data = {"spatialReference": {"wkid": 102100}, "features": [
        outline(1, "BLDG", 2, 10, 3, 12),
        outline(2, "BLDG", 13, 20.5, 3, 12),
        outline(3, "OUTBLDG", 15, 19, 15, 19),
        outline(4, "BLDG", -10, 0.05, 0, 3),
    ]}

    def handler(request):
        assert str(request.url).startswith(city.BUILDINGS)
        assert request.url.params["inSR"] == "3857"
        return httpx.Response(200, json=data)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await city.mapped_building_outlines(client, "36-13", parcel, lat)
        assert result["primary_map_outlines"] == 2
        assert result["outbuilding_map_outlines"] == 1
        assert result["primary_overlap_sqft_approx"] == round(city.to_ground(box(0, 0, 15, 9), lat).area)
        assert result["outlines_cross_mapped_boundary"]
        assert "dwelling_units" not in result
        data["exceededTransferLimit"] = True
        assert await city.mapped_building_outlines(client, "36-13", parcel, lat) is None
        data["exceededTransferLimit"] = False
        data["spatialReference"]["wkid"] = 4326
        assert await city.mapped_building_outlines(client, "36-13", parcel, lat) is None
