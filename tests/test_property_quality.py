from datetime import date, timedelta
import json
import math

import httpx
import pytest
from shapely.geometry import box, mapping

from data_quality import review_building
from ma_sales import search
from municipal_zoning import district_match, esri_polygon, lookup, reference_review, to_ground, cambridge_lookup, lonlat_geometry, multifamily_screen

@pytest.fixture
def anyio_backend():
    return 'asyncio'


def test_zero_units_remains_an_unresolved_observation():
    building = {"units": 0, "use_description": "Single Family Residential"}
    warnings = review_building(building)
    assert building['units'] is None
    assert building['reported_units'] == 0
    assert building['use_classification_units'] == 1
    assert building['unit_count_status'] == 'conflict'
    assert warnings


@pytest.mark.parametrize('raw,expected,status', [(2, 2, 'assessor reported'), (0, None, 'not reported'), (None, None, 'not reported'), (-1, None, 'not reported')])
def test_units_without_residential_classification(raw, expected, status):
    building = {'units': raw, 'use_description': 'Office'}
    review_building(building)
    assert building['units'] == expected
    assert building['unit_count_status'] == status


def test_zoning_coverage_unions_duplicates_and_rejects_split_parcels():
    parcel = box(0, 0, 100, 100)
    assert district_match([({'zone': 'A'}, parcel, parcel.area)] * 2, 'zone', parcel.area) == 'A'
    split = [({'zone': 'A'}, box(0, 0, 60, 100), 6000), ({'zone': 'B'}, box(60, 0, 100, 100), 4000)]
    assert district_match(split, 'zone', parcel.area) is None


def test_esri_polygon_keeps_holes_and_disjoint_parts():
    geometry = {'rings': [list(box(0, 0, 10, 10).exterior.coords), list(box(2, 2, 4, 4).exterior.coords), list(box(20, 20, 22, 22).exterior.coords)]}
    assert esri_polygon(geometry).area == 100


@pytest.mark.anyio
async def test_municipal_zoning_uses_parcel_overlap_not_a_street_point():
    latitude = 42
    parcel = to_ground(box(0, 0, 100, 100), latitude)
    def handler(request):
        geometry = json.loads(request.url.params['geometry'])
        assert request.url.params['geometryType'] == 'esriGeometryPolygon'
        assert geometry['spatialReference']['wkid'] == 3857
        if '/4/query' in str(request.url):
            assert request.url.params['returnGeometry']=='true'
            rows=[{'attributes': {'ZoneCode': 'ResB'}, 'geometry': {'rings': [list(box(0, 0, 100, 100).exterior.coords)]}}]
        else:
            assert request.url.params['returnGeometry']=='false'
            rows=[]
        return httpx.Response(200, json={'features': rows})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await lookup(client, 'CHICOPEE', parcel, latitude, {'gis_area_sqft_approx': 7200})
    assert result['zoning']['district'] == 'ResB'
    assert result['zoning']['current_amendments_verified'] is False
    assert result['review']['standards']['rear_ft'] == 20
    assert 'nonconforming' in result['review']['lot_area_status']
    assert all(c['status'] == 'no mapped intersection' for c in result['constraints'])


@pytest.mark.anyio
async def test_unavailable_municipal_service_is_not_clearance():
    def handler(request):
        return httpx.Response(503)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await lookup(client, 'BOSTON', box(0, 0, 100, 100), 42, {})
    assert result['zoning'] is None
    assert all(c['status'] == 'unavailable' for c in result['constraints'])


@pytest.mark.anyio
@pytest.mark.parametrize("variant", ["live_case", "legacy_case", "use_rows", "same_name_split", "field_conflict"])
async def test_boston_zoning_uses_full_article_and_subdistrict_identity(variant):
    latitude = 42
    whole = box(0, 0, 100, 100)
    attrs = {"article": "51", "zoning_district": "Allston/Brighton Neighborhood",
             "zoning_subdistrict": "3F-5000", "max_far": .8, "rear_setback": 30,
             "condition_text": "Any other Dwelling or Use"}
    if variant == "legacy_case":
        attrs = {"Article": "51", "Zoning_District": "Allston/Brighton Neighborhood",
                 "Zoning_Subdistrict": "3F-5000", "Max_FAR": .8, "Rear_Setback": 30,
                 "Condition_Text": "Any other Dwelling or Use"}
    def feature(values, geometry=whole):
        return {"attributes": values, "geometry": {"rings": [list(geometry.exterior.coords)]}}
    rows = [feature(attrs)]
    if variant == "use_rows":
        rows.append(feature(dict(attrs, rear_setback=40, condition_text="Semi-attached dwelling")))
    if variant == "same_name_split":
        rows = [feature(attrs, box(0, 0, 60, 100)),
                feature(dict(attrs, article="56", zoning_district="Different Neighborhood"), box(60, 0, 100, 100))]
    if variant == "field_conflict":
        attrs["Zoning_Subdistrict"] = "MFR-2"
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda req: httpx.Response(200, json={"features": rows if req.url.path.endswith("/28/query") else []})
    )) as client:
        result = await lookup(client, "Boston", to_ground(whole, latitude), latitude, {})
    if variant in {"same_name_split", "field_conflict"}:
        assert result["zoning"] is None
    else:
        zoning = result["zoning"]
        assert (zoning["article"], zoning["district"]) == ("51", "3F-5000")
        assert zoning["current_amendments_verified"] is False
        assert zoning["reference_standards"]["Maximum FAR"] == .8
        if variant == "use_rows":
            assert "Rear setback" not in zoning["reference_standards"]
            assert zoning["reference_conditions"] is None
        else:
            assert zoning["reference_standards"]["Rear setback"] == 30
    assert all(c["status"] == "no mapped intersection" for c in result["constraints"])


@pytest.mark.anyio
async def test_polygon_sales_candidates_use_same_area_and_property_type():
    sold = (date.today() - timedelta(days=90)).strftime('%Y%m%d')
    attrs = {'CITY': 'CHICOPEE', 'LOC_ID': 'candidate', 'MAP_PAR_ID': '2', 'SITE_ADDR': 'Test St', 'LS_DATE': sold, 'LS_PRICE': 300000, 'RES_AREA': 1200, 'BLD_AREA': 2400, 'USE_DESC': 'Single Family Residential'}
    def feature(changes):
        return {'attributes': dict(attrs, **changes), 'geometry': {'rings': [list(box(-72.6001, 42.1499, -72.5999, 42.1501).exterior.coords)]}}
    rows = [feature({}), feature({'LOC_ID': 'multifamily', 'USE_DESC': 'Two Family Residential'}), feature({'LOC_ID': 'future', 'LS_DATE': (date.today()+timedelta(days=1)).strftime('%Y%m%d')}), feature({'LOC_ID': 'missing', 'RES_AREA': None}), feature({'LOC_ID': 'subject'})]
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, json={'features': rows}))) as client:
        result = await search(client, -72.6, 42.15, 'CHICOPEE', {'loc_id': 'subject'}, {'residential_area_sqft': 1204, 'building_area_sqft': 2412, 'use_description': 'Single Family Residential'})
    assert len(result['candidates']) == 1
    candidate = result['candidates'][0]
    assert candidate['property_type_group'] == 'single family'
    assert candidate['bedrooms_reported'] is candidate['bathrooms_reported'] is None
    assert candidate['comparison_area_sqft'] == 1200
    assert candidate['comparison_area_basis'] == 'residential living area'
    assert candidate['gross_area_sqft'] == 2400
    assert candidate['price_per_comparison_sqft'] == 250
    assert candidate['price_per_gross_sqft'] == 125


@pytest.mark.anyio
@pytest.mark.parametrize("mode, expected_radii", [
    ("tight", [.25]), ("expand", [.25, .5]), ("partial", [.25]), ("truncated", [.25, .5]),
])
async def test_sales_queries_tightest_ring_first_and_preserves_close_matches(mode, expected_radii):
    sold = (date.today() - timedelta(days=90)).strftime('%Y%m%d')
    asked = []
    attrs = {"CITY": "CAMBRIDGE", "LS_DATE": sold, "LS_PRICE": 500000, "RES_AREA": 900,
             "USE_DESC": "Condominium", "LOT_SIZE": 4000, "LOT_UNITS": "SF"}

    def feature(identifier, lat, **fields):
        return {"attributes": dict(attrs, LOC_ID=identifier, MAP_PAR_ID=identifier, SITE_ADDR=identifier, **fields),
                "centroid": {"x": -71.1, "y": lat}}

    def handler(request):
        params = request.url.params
        assert "RES_AREA >= 765 AND RES_AREA <= 1035" in params["where"]
        assert params["geometryType"] == "esriGeometryEnvelope"
        _, ymin, _, ymax = map(float, params["geometry"].split(","))
        radius = round(math.radians((ymax - ymin) / 2) * 3958.8, 2)
        asked.append(radius)
        assert "USE_CODE" in params["outFields"] and "BEDROOMS" not in params["outFields"]
        if radius == .25:
            rows = [feature("close-one", 42.370), feature("close-two", 42.371),
                    feature("outside-first-ring", 42.376),
                    feature("not-a-condo", 42.3701, USE_DESC="Single Family Residential"),
                    feature("ambiguous-use", 42.3702, USE_DESC="Residential"),
                    feature("conflicting-use", 42.3703, USE_CODE="101")]
            if mode in {"tight", "truncated"}:
                rows.append(feature("close-three", 42.372))
            return httpx.Response(200, json={"features": rows, "exceededTransferLimit": mode == "truncated"})
        if mode == "partial":
            return httpx.Response(503)
        assert radius == .5
        # A capped tighter ring still expands. Wider snapshots cannot erase close matches.
        return httpx.Response(200, json={"features": [feature("outside-first-ring", 42.376),
                                                       feature("another-within-half", 42.374)]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await search(client, -71.1, 42.37, "CAMBRIDGE", {"loc_id": "subject", "gis_area_sqft_approx": 4000},
                              {"residential_area_sqft": 900, "use_description": "Condominium"})
    assert result["searched_radii_miles"] == expected_radii
    assert asked == (expected_radii + [.5] if mode == "partial" else expected_radii)
    assert [row["address"] for row in result["candidates"][:2]] == ["close-one", "close-two"]
    assert result["truncated"] is (mode in {"partial", "truncated"})
    assert "median_sale_price" not in result
    assert all(row["property_type_group"] == "condominium" for row in result["candidates"])
    assert all("_distance" not in row for row in result["candidates"])


def test_unknown_district_has_no_invented_rules():
    assert reference_review('Commercial', {'gis_area_sqft_approx': 7200}) is None


@pytest.mark.anyio
async def test_cambridge_matches_the_whole_parcel():
    parcel = box(0, 0, 100, 100)
    def handler(request):
        if request.url.host == "services1.arcgis.com":
            return httpx.Response(503)
        assert 'POLYGON' in request.url.params['$where']
        assert 'POINT' not in request.url.params['$where']
        return httpx.Response(200,json=[{'zone_type':'C-1','the_geom':mapping(lonlat_geometry(parcel,42))}])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await cambridge_lookup(client,parcel,42)
    assert result['district'] == 'C-1'
    assert result['map_feed'] == 'city_socrata'
    assert result['current_amendments_verified'] is False


@pytest.mark.anyio
async def test_somerville_uses_current_city_map_host_and_safe_rule_links():
    parcel = to_ground(box(0,0,100,100),42)
    def handler(request):
        assert request.url.host == 'cos-geoportal.somervillema.gov'
        rows=[]
        if '/ZoningByParcel/' in str(request.url):
            assert 'COMMITMENT_OWNER' not in request.url.params['outFields']
            rows=[{'attributes':{'MBL':'17-A-6','PolyType':'PARCEL','ZONECODE':'MR4','ZONEDESC':'Mid Rise 4','Permitted_Building_Types':'https://online.encodeplus.com/regs/somerville-ma/doc-viewer.aspx#secid-470','Use_Provisions':'https://untrusted.example/rules'},'geometry':{'rings':[list(box(0,0,100,100).exterior.coords)]}}]
        return httpx.Response(200,json={'features':rows,'spatialReference':{'wkid':3857}})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result=await lookup(client,'SOMERVILLE',parcel,42,{'parcel_number':'17-A-6'})
    assert result['zoning']['district']=='MR4'
    assert result['zoning']['source_updated_at']=='2025-06-17'
    assert len(result['zoning']['regulatory_links'])==1


@pytest.mark.anyio
async def test_constraint_screening_does_not_download_large_geometry():
    def handler(request):
        if '/4/query' in str(request.url):
            return httpx.Response(200,json={'features':[]})
        assert request.url.params['returnGeometry']=='false'
        return httpx.Response(200,json={'features':[{'attributes':{'OverlayDistrictName':'Test overlay'}}]})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result=await lookup(client,'CHICOPEE',box(0,0,100,100),42,{})
    assert all(c['status']=='mapped intersection' for c in result['constraints'])
    assert result['constraints'][0]['labels']==['Test overlay']


def test_geometry_size_limit_is_enforced():
    with pytest.raises(ValueError,match='processing limit'):
        esri_polygon({'rings':[[[0,0]]*250001]})


@pytest.mark.anyio
@pytest.mark.parametrize("district_width,atlas_id,units", [
    (100, "M_100_200", 24),
    (97.99, "M_100_200", None),
    (100, "M_100_201", None),
])
async def test_atlas_capacity_requires_full_district_and_exact_parcel(district_width, atlas_id, units):
    parcel = to_ground(box(0, 0, 100, 100), 42)
    paths = []

    def handler(request):
        paths.append(request.url.path)
        where = request.url.params['where']
        assert "UPPER(MUNI) = 'WATERTOWN'" in where
        if request.url.path.endswith('/0/query'):
            attrs = {'MUNI': 'Watertown', 'ZONECOD': '314WSQ2_TODO', 'ZONENAM': 'Transit district'}
            geometry = box(0, 0, district_width, 100)
        else:
            assert "LOC_ID = 'M_100_200'" in where
            attrs = {'MUNI': 'Watertown', 'ZONECOD': '314WSQ2_TODO', 'LOC_ID': atlas_id, 'F_L_M__': 24}
            geometry = box(0, 0, 100, 100)
        return httpx.Response(200, json={'features': [
            {'attributes': attrs, 'geometry': {'rings': [list(geometry.exterior.coords)]}},
        ]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await multifamily_screen(client, 'Watertown', parcel, 42, 'M_100_200', include_model=True)
    assert result['districts'][0]['name'] == 'Transit district'
    assert result['local_rule_review']['district_references'][0]['district'] == 'WSQ2'
    assert result['modeled_units'] == units
    assert len(paths) == (1 if district_width < 98 else 2)


@pytest.mark.anyio
async def test_atlas_incomplete_response_is_not_an_outside_district_result():
    response = {'features': [], 'exceededTransferLimit': True}
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(200, json=response))) as client:
        result = await multifamily_screen(client, 'Chelsea', box(0, 0, 100, 100), 42, 'F_100_200')
    assert result['status'] == 'State atlas temporarily unavailable'
    assert result['modeled_units'] is None


@pytest.mark.anyio
async def test_everett_triangle_stays_a_historical_reference():
    parcel = to_ground(box(0, 0, 100, 100), 42)
    def handler(request):
        assert request.url.path.endswith('/Zoning_2019/FeatureServer/0/query')
        return httpx.Response(200, json={'features': [{
            'attributes': {'Zoning2018': 'EDD', 'ZoningName': 'Commercial Triangle Economic Development District'},
            'geometry': {'rings': [list(box(0, 0, 100, 100).exterior.coords)]},
        }]})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await lookup(client, 'Everett', parcel, 42, {})
    assert result['zoning']['district'] == 'EDD'
    assert result['zoning']['historical_reference'] is True
    assert result['zoning']['current_amendments_verified'] is False
    assert result['zoning']['regulatory_links'][0]['name'] == 'City-published Section 33 excerpt'
    assert result['coverage']['base_zoning_connected'] is False
    assert result['review'] is None


def test_everett_repair_preserves_area_and_rejects_bow_tie():
    touching = {'rings': [[(0, 0), (5, 0), (3, 0), (10, 0), (10, 10), (0, 10), (0, 0)]]}
    with pytest.raises(ValueError):
        esri_polygon(touching)
    assert esri_polygon(touching, repair_ring=True).equals(box(0, 0, 10, 10))
    bow_tie = {'rings': [[(0, 0), (10, 10), (10, 0), (0, 10), (0, 0)]]}
    with pytest.raises(ValueError):
        esri_polygon(bow_tie, repair_ring=True)


def test_watertown_overlay_references_keep_active_frontage_and_district_rules_separate():
    from municipal_zoning import watertown_overlay_review
    review = watertown_overlay_review([
        {"code": "314WSQ2_TODO"},
        {"code": "314WSQ2_TODO_Active_Frontage"},
    ])
    assert review["active_frontage_mapped"]
    assert review["district_references"] == [{
        "district": "WSQ2", "stories": "4+", "flat_roof_ft": 66,
        "pitched_roof_ft": 72, "minimum_open_space_pct": 10,
    }]
    assert not watertown_overlay_review([{"code": "314WSQ3_TODO"}])["active_frontage_mapped"]
    assert watertown_overlay_review([{"code": "314UNKNOWN"}]) is None


@pytest.mark.anyio
@pytest.mark.parametrize("valid_base", [True, False])
async def test_revere_uses_city_layers_and_keeps_overlay_references_separate(valid_base):
    parcel = to_ground(box(0, 0, 100, 100), 42)
    def handler(request):
        assert request.url.host == "gis.revere.org"
        if request.url.path.endswith("/62/query"):
            assert request.url.params["returnGeometry"] == "true"
            ring = list(box(0, 0, 100, 100).exterior.coords) if valid_base else [
                (0, 0), (100, 100), (100, 0), (0, 100), (0, 0),
            ]
            rows = [{"attributes": {"zone_name": "GB"}, "geometry": {"rings": [ring]}}]
        else:
            assert request.url.path.endswith("/20/query")
            assert request.url.params["returnGeometry"] == "false"
            rows = [{"attributes": {"zonetype": "SASGOD B", "longname": "Shirley Avenue B"}}]
        return httpx.Response(200, json={"features": rows})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await lookup(client, "Revere", parcel, 42, {})
    if valid_base:
        assert result["zoning"]["district"] == "GB"
        assert result["zoning"]["current_amendments_verified"] is False
    else:
        assert result["zoning"] is None
        assert result["status"] == "Base zoning geometry could not be validated"
    assert result["constraints"][0]["status"] == "mapped intersection"
    references = result["constraints"][0]["rule_references"]
    assert [ref["code"] for ref in references] == ["SASGOD B"]
    assert any("45392482" in source["url"] for source in references[0]["sources"])
    assert "50 ft" in references[0]["summary"]
    assert result["review"] is None


@pytest.mark.anyio
async def test_regional_map_requires_matching_town_and_stays_historical():
    parcel = to_ground(box(0, 0, 100, 100), 42)

    def handler(request):
        assert request.url.path.endswith("/131/query")
        assert request.url.params["where"] == "UPPER(Town_Name) = 'DRACUT'"
        geometry = {"rings": [list(box(0, 0, 100, 100).exterior.coords)]}
        return httpx.Response(200, json={"features": [
            {"attributes": {"Town_Name": "Dracut", "Zone_CODE": "R1"}, "geometry": geometry},
            {"attributes": {"Town_Name": "Lowell", "Zone_CODE": "DMU"}, "geometry": geometry},
        ]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await lookup(client, "Dracut", parcel, 42, {})
    assert result["zoning"]["district"] == "R1"
    assert result["zoning"]["historical_reference"]
    assert not result["zoning"]["current_amendments_verified"]
    assert not result["coverage"]["base_zoning_connected"]



@pytest.mark.anyio
async def test_newton_distant_corrupt_ring_does_not_block_selected_parcel():
    parcel = to_ground(box(0, 0, 100, 100), 42)
    near = list(box(0, 0, 100, 100).exterior.coords)
    far = [(200, 200), (300, 300), (300, 200), (200, 300), (200, 200)]

    def handler(request):
        rows = [{"attributes": {"Zoning": "BU2/VC2"}, "geometry": {"rings": [near, far]}}] if request.url.path.endswith("/24/query") else []
        return httpx.Response(200, json={"features": rows})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await lookup(client, "Newton", parcel, 42, {})
    assert result["zoning"]["district"] == "BU2/VC2"


@pytest.mark.anyio
@pytest.mark.parametrize("split_status", ["clear", "intersection", "unavailable"])
async def test_springfield_single_district_requires_split_zone_screen(split_status):
    parcel = to_ground(box(0, 0, 100, 100), 42)

    def handler(request):
        if request.url.path.endswith("/31/query"):
            assert request.url.params["where"] == "ZONING IS NOT NULL"
            rows = [
                {"attributes": {"ZONING": "B1", "ZONE_NAME": "Business A"},
                 "geometry": {"rings": [list(box(0, 0, 100, 100).exterior.coords)]}},
                {"attributes": {"ZONING": None},
                 "geometry": {"rings": [[(0, 0), (100, 100), (0, 100), (100, 0), (0, 0)]]}},
            ]
        elif request.url.path.endswith("/32/query") and split_status == "unavailable":
            return httpx.Response(503)
        elif request.url.path.endswith("/32/query") and split_status == "intersection":
            rows = [{"attributes": {"ZONE_NAME": "Residence B"}}]
        else:
            rows = []
        return httpx.Response(200, json={"features": rows})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await lookup(client, "Springfield", parcel, 42, {})
    assert (result["zoning"] or {}).get("district") == ("B1" if split_status == "clear" else None)
    assert result["constraints"][1]["status"] == {
        "clear": "no mapped intersection", "intersection": "mapped intersection", "unavailable": "unavailable",
    }[split_status]


@pytest.mark.anyio
async def test_somerville_municipal_fallback_uses_requested_street():
    from municipal_zoning import somerville_parcel

    geometry = {"rings": [list(box(-7917000, 5215000, -7916980, 5215020).exterior.coords)]}

    def handler(request):
        assert request.url.host == "cos-geoportal.somervillema.gov"
        assert "AddNum = '50'" in request.url.params["where"]
        return httpx.Response(200, json={"features": [
            {"attributes": {"MBL": "wrong", "PolyType": "PARCEL", "AddNum": "50", "Street": "PROSPECT PL"}, "geometry": geometry},
            {"attributes": {"MBL": "82-D-26A", "PolyType": "PARCEL", "AddNum2": "50", "Street2": "PROSPECT ST"}, "geometry": geometry},
        ]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        parcel, polygon, address, lon, lat, _ = await somerville_parcel(client, "50 Prospect Street, Somerville, MA, 02143")
    assert address == "50 PROSPECT ST, Somerville, MA"
    assert parcel["parcel_number"] == "82-D-26A"
    assert parcel["recorded_owners"] == []
    assert polygon.area > 0 and -72 < lon < -71 and 42 < lat < 43


@pytest.mark.anyio
@pytest.mark.parametrize("case", ["exact", "duplicate", "wrong_street", "partial_response"])
async def test_watertown_city_parcel_requires_one_exact_complete_match(case):
    from municipal_zoning import watertown_parcel, WATERTOWN_PARCELS
    geometry = {"rings": [list(box(-7924500, 5215500, -7924470, 5215530).exterior.coords)]}
    feature = {"attributes": {"MAP_PAR_ID": "1002 2 0", "LOC_ID": "M_226002_901717", "streetNo": "1",
                              "streetName": "MAIN STREET", "POLY_TYPE": "FEE", "TOWN_ID": 314}, "geometry": geometry}
    neighbor = {"attributes": dict(feature["attributes"], streetName="MAIN PLACE"), "geometry": geometry}
    rows = [neighbor, feature] if case != "wrong_street" else [neighbor]
    if case == "duplicate":
        rows.append(feature)

    def handler(request):
        assert str(request.url).split("?")[0] == WATERTOWN_PARCELS + "/query"
        assert request.url.params["where"] == "streetNo = '1' AND TOWN_ID = 314 AND POLY_TYPE = 'FEE'"
        assert request.url.params["outSR"] == "3857"
        return httpx.Response(200, json={"features": rows, "spatialReference": {"wkid": 3857},
                                         "exceededTransferLimit": case == "partial_response"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        match = await watertown_parcel(client, "1 Main St, Watertown, MA")
    if case == "exact":
        parcel, polygon, label, lon, lat = match
        assert label == "1 Main Street, Watertown, MA"
        assert parcel["parcel_number"] == "1002 2 0" and parcel["recorded_owners"] == []
        assert polygon.area > 100 and -71.22 < lon < -71.13 and 42.34 < lat < 42.40
    else:
        assert match is None


@pytest.mark.anyio
async def test_somerville_wetland_flood_and_register_queries_use_parcel_geometry():
    seen = set()

    def handler(request):
        layer = request.url.path.split("/")[-4]
        seen.add(layer)
        params = request.url.params
        assert params["geometryType"] == "esriGeometryPolygon"
        assert params["spatialRel"] == "esriSpatialRelIntersects"
        if layer == "FEMAFloodZones":
            return httpx.Response(200, json={"features": [{"attributes": {"FLD_ZONE": "AE"}}]})
        if layer == "DEPWetlands":
            return httpx.Response(200, json={"features": [{"bogus": True}]})
        return httpx.Response(200, json={"features": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await lookup(client, "Somerville", box(0, 0, 100, 100), 42, {})
    assert {"FEMAFloodZones", "DEPWetlands", "NationalRegisterProperties"} <= seen
    constraints = {row["name"]: row for row in result["constraints"]}
    assert constraints["Mapped FEMA flood zones"]["status"] == "mapped intersection"
    assert constraints["Mapped wetlands"]["status"] == "unavailable"
    assert constraints["National Register properties"]["status"] == "no mapped intersection"


def test_mapped_buildings_count_only_complete_gis_footprints_on_parcel():
    from municipal_zoning import mapped_building_footprints

    def row(identifier, geom):
        return {"attributes": {"OBJECTID": identifier}, "geometry": {"rings": [list(geom.exterior.coords)]}}

    lat = 42
    parcel = to_ground(box(0, 0, 100, 100), lat)
    rows = [row(1, box(5, 5, 15, 15)), row(2, box(20, 20, 25, 25)),
            row(3, box(95, 70, 105, 80)), row(4, box(100, 50, 110, 60))]
    result = mapped_building_footprints(rows, parcel, lat)
    assert result["footprint_count"] == 2
    assert result["crossing_footprints"] == 1
    assert len(result["footprint_sqft_each"]) == 2
    assert "dwelling_unit_count" not in result
    assert mapped_building_footprints(rows + [rows[0]], parcel, lat) is None
    assert mapped_building_footprints(rows, parcel, lat, "unavailable") is None
    assert result["mapped_placement"]["separation_ft_approx"] == 17
    assert "nearest_parcel_edge_ft_approx" not in result["mapped_placement"]
    placement = mapped_building_footprints(rows[:2], parcel, lat)["mapped_placement"]
    assert placement["basis"] == "municipal_footprints_selected_parcel_screening_only"
    assert placement["separation_ft_approx"] == 17
    assert placement["nearest_parcel_edge_ft_approx"] == 12
    assert placement["footprints_pct_of_mapped_parcel"] == 1
    for nearby in (row(2, box(15, 5, 23, 13)), row(2, box(15.01, 5, 23, 13))):
        assert "mapped_placement" not in mapped_building_footprints([rows[0], nearby], parcel, lat)
    for nearby in (row(2, box(-.1, 20, 22, 35)), row(2, box(0, 25, 25, 35))):
        result = mapped_building_footprints([rows[0], nearby], parcel, lat)
        assert "nearest_parcel_edge_ft_approx" not in result["mapped_placement"]
    assert "mapped_placement" not in mapped_building_footprints([
        row(1, box(.1, 20, 15, 30)), rows[1], row(3, box(-10, 21, 1, 25))], parcel, lat)



@pytest.mark.anyio
async def test_cambridge_arcgis_clips_actual_polygons_and_does_not_override_ambiguity():
    from municipal_zoning import cambridge_lookup, to_ground

    parcel = to_ground(box(0, 0, 100, 100), 42)
    feeds = []

    def feature(code, bounds):
        return {"attributes": {"ZONE_TYPE": code},
                "geometry": {"rings": [list(box(*bounds).exterior.coords)]}}

    rows = [feature("C-1", (-10, -10, 110, 110)), feature("C-2", (110, -10, 200, 110))]

    def handler(request):
        feeds.append(request.url.host)
        assert request.url.host == "services1.arcgis.com"
        assert request.url.params["geometryType"] == "esriGeometryEnvelope"
        assert request.url.params["returnGeometry"] == "true"
        assert "maxAllowableOffset" not in request.url.params
        return httpx.Response(200, json={"spatialReference": {"wkid": 102100, "latestWkid": 3857},
                                        "features": rows})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await cambridge_lookup(client, parcel, 42)
        assert result["district"] == "C-1" and result["map_feed"] == "city_arcgis"
        rows[:] = [feature("C-1", (0, 0, 51, 100)), feature("C-2", (51, 0, 100, 100))]
        assert await cambridge_lookup(client, parcel, 42) is None
    assert feeds == ["services1.arcgis.com", "services1.arcgis.com"]


@pytest.mark.anyio
async def test_cambridge_overlay_distinguishes_full_partial_and_boundary_from_unavailable():
    from shapely.geometry import box
    from municipal_zoning import cambridge_overlay_lookup, to_ground

    def row(id, name, bounds, overlap="N"):
        return {"attributes": {"OBJECTID": id, "Name": name, "Article": "Section 20.50", "OVERLAP": overlap},
                "geometry": {"rings": [list(box(*bounds).exterior.coords)]}}

    data = {"spatialReference": {"wkid": 102100, "latestWkid": 3857}, "features": [
        row(1, "Whole overlay", (980, 980, 1040, 1040)),
        row(2, "Partial overlay", (990, 990, 1010, 1030), overlap="Y"),
        row(3, "Boundary overlay", (1020, 990, 1030, 1030)),
        row(4, "Nearby overlay", (1021, 990, 1030, 1030)),
    ]}
    response = data

    def handler(req):
        assert "Zoning_Overlay_Districts" in req.url.path
        assert req.url.params["geometryType"] == "esriGeometryEnvelope"
        return httpx.Response(200, json=response)

    parcel = to_ground(box(1000, 1000, 1020, 1020), 42.37)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        selected = await cambridge_overlay_lookup(client, parcel, 42.37)
        response = {**data, "exceededTransferLimit": True}
        truncated = await cambridge_overlay_lookup(client, parcel, 42.37)
        response = {**data, "features": data["features"] + [data["features"][0]]}
        duplicates = await cambridge_overlay_lookup(client, parcel, 42.37)
        response = {**data, "features": []}
        empty = await cambridge_overlay_lookup(client, parcel, 42.37)
    assert selected["status"] == "mapped_intersections"
    assert [(r["name"], r["intersection"], r["overlapping_map_row"]) for r in selected["intersections"]] == [
        ("Boundary overlay", "boundary_or_sliver", False),
        ("Partial overlay", "part", True),
        ("Whole overlay", "most_or_all", False),
    ]
    assert truncated["status"] == duplicates["status"] == "unavailable"
    assert empty["status"] == "none_in_this_layer"



@pytest.mark.anyio
@pytest.mark.parametrize("mode", ["exact", "wrong", "split", "partial", "bad_sr", "truncated"])
async def test_somerville_zoning_requires_full_exact_parcel_rows_before_geometry_match(mode):
    from municipal_zoning import SOMERVILLE_PARCEL_ZONING

    latitude = 42.4
    world = box(0, 0, 100, 100)

    def row(zone, geometry, parcel_id="17-A-6"):
        return {"attributes": {"MBL": parcel_id, "PolyType": "PARCEL", "ZONECODE": zone},
                "geometry": {"rings": [list(geometry.exterior.coords)]}}

    def handler(request):
        if str(request.url).split("?")[0] != SOMERVILLE_PARCEL_ZONING + "/query":
            return httpx.Response(200, json={"features": []})
        params = request.url.params
        assert params["where"] == "MBL = '17-A-6'"
        assert "geometry" not in params and params["resultRecordCount"] == "30"
        # The split portion can lie outside selected or outdated parcel geometry.
        rows = {"exact": [row("NR", world)],
                "wrong": [row("NR", world, "17-A-7")],
                "split": [row("NR", world), row("UR", box(100, 0, 103, 100))],
                "partial": [row("NR", box(0, 0, 95, 100))]}.get(mode, [row("NR", world)])
        return httpx.Response(200, json={"features": rows, "exceededTransferLimit": mode == "truncated",
                                        "spatialReference": {"wkid": 4326 if mode == "bad_sr" else 3857}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await lookup(client, "SOMERVILLE", to_ground(world, latitude), latitude, {"parcel_number": "17-A-6"})
    if mode == "exact":
        assert result["zoning"]["district"] == "NR"
        assert result["zoning"]["map_feed"] == "city_exact_parcel"
        assert result["zoning"]["match_method"] == "At least 98% selected-parcel polygon coverage"
        assert result["zoning"]["current_amendments_verified"] is False
    else:
        assert result["zoning"] is None and len(result["constraints"]) == 6


@pytest.mark.anyio
@pytest.mark.parametrize("case", ["exact", "duplicate", "wrong_street", "wrong_town", "partial_response", "unit", "bad_crs"])
async def test_wrentham_town_parcel_requires_one_exact_civic_match(case):
    from municipal_zoning import wrentham_parcel, WRENTHAM_PARCELS
    geometry = {"rings": [list(box(-7935200, 5170000, -7935170, 5170030).exterior.coords)]}
    feature = {"attributes": {"MAP_PAR_ID": "J-09_1_1_0", "LOC_ID": "F_692783_2848250",
                              "ADDR_NUM": "78", "FULL_STR": "ELYSIUM ST", "SITE_ADDR": "78 ELYSIUM ST",
                              "CITY": "WRENTHAM", "POLY_TYPE": "FEE", "TOWN_ID": 350,
                              "OWNER1": "historical owner", "FY": 2020}, "geometry": geometry}
    if case == "wrong_street":
        feature["attributes"]["SITE_ADDR"] = "78 ELYSIUM CT"
    if case == "wrong_town":
        feature["attributes"]["TOWN_ID"] = 349

    def handler(request):
        assert str(request.url).split("?")[0] == WRENTHAM_PARCELS + "/query"
        assert request.url.params["where"] == "ADDR_NUM = '78' AND TOWN_ID = 350 AND POLY_TYPE = 'FEE'"
        assert "OWNER1" not in request.url.params["outFields"]
        return httpx.Response(200, json={"features": [feature] * (2 if case == "duplicate" else 1),
                                         "spatialReference": {"wkid": 4326 if case == "bad_crs" else 3857},
                                         "exceededTransferLimit": case == "partial_response"})

    street = "78 Elysium Street" + (" Unit 1" if case == "unit" else "")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        match = await wrentham_parcel(client, street + ", Wrentham, MA")
    if case == "exact":
        parcel, polygon, label, _, _ = match
        assert label == "78 Elysium St, Wrentham, MA" and polygon.area > 100
        assert parcel["parcel_number"] == "J-09_1_1_0" and parcel["recorded_owners"] == []
        assert "fiscal_year" not in parcel
    else:
        assert match is None


@pytest.mark.anyio
@pytest.mark.parametrize("width,expected", [(100, "Mapped Section 3A district intersection"), (0, "State atlas geometry could not be validated")])
async def test_state_atlas_default_only_queries_geography_and_fails_closed(width, expected):
    parcel = to_ground(box(0, 0, 100, 100), 42)

    def handler(request):
        assert request.url.path.endswith("/0/query")
        assert request.url.params["outFields"] == "MUNI,ZONECOD,ZONENAM,DATE_"
        geom = {"rings": [list(box(0, 0, width, width).exterior.coords)]} if width else {"rings": []}
        return httpx.Response(200, json={"features": [{
            "attributes": {"MUNI": "Lexington", "ZONECOD": "LEX01", "ZONENAM": "Hartwell", "DU_CAP": 222}, "geometry": geom}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await multifamily_screen(client, "Lexington", parcel, 42, "M_100_200")
    assert result["status"] == expected
    assert result["modeled_units"] is None and "district_cap_reported" not in str(result)


def test_state_atlas_repairs_only_reviewed_nr_ring_and_preserves_hole():
    from municipal_zoning import atlas_intersections

    ring = [(0, 0), (5, 0), (4, 2), (6, 2), (5, 0), (10, 0), (10, 10), (0, 10), (0, 0)]
    # Detached malformed part cannot affect the lot. The locally relevant repair
    # retains the hole touching the exterior at one point, not a footprint fill.
    remote = [(50, 50), (60, 60), (60, 50), (50, 60), (50, 50)]
    parcel = to_ground(box(0, 0, 10, 10), 42)
    row = {"attributes": {"MUNI": "Somerville", "ZONECOD": "274NR", "ZONENAM": "Neighborhood Residential"},
           "geometry": {"rings": [ring, remote]}}
    matched = atlas_intersections([row], parcel, 42, "SOMERVILLE")
    clipped = matched["274NR"][0][1]
    assert clipped.area / parcel.area == pytest.approx(.98)
    assert len(clipped.interiors) == 1
    row["geometry"]["rings"] = [ring]
    for name, town, code in (("Lexington", "LEXINGTON", "274NR"), ("Somerville", "SOMERVILLE", "274UR")):
        row["attributes"].update(MUNI=name, ZONECOD=code)
        with pytest.raises(ValueError, match="invalid ring"):
            atlas_intersections([row], parcel, 42, town)
    row["attributes"].update(MUNI="Somerville", ZONECOD="274NR")
    row["geometry"]["rings"] = [[(0, 0), (10, 10), (10, 0), (0, 10), (0, 0)]]
    with pytest.raises(ValueError, match="invalid ring"):
        atlas_intersections([row], parcel, 42, "SOMERVILLE")
