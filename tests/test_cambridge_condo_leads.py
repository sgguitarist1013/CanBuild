import asyncio
from datetime import date

import httpx

from cambridge_condo_leads import find


def test_city_leads_do_not_prove_sales_and_keep_units_distinct():
    def row(parcel="36-116", unit="3", **kw):
        return {"gisid": parcel, "map_lot": f"{parcel}-{unit}", "unit": unit,
                "address": "747 Cambridge St", "yearofassessment": "2027",
                "stateclasscode": "102", "latitude": "42.373",
                "longitude": "-71.093", "saledate": "2025-12-02T00:00:00.000",
                "saleprice": "1195000", "book_page": "84949/528",
                "interior_bedrooms": "2", "interior_livingarea": "1000",
                "interior_fullbaths": "2", "interior_halfbaths": "0",
                "condition_yearbuilt": "2021", "finishedbasementgross": "0", **kw}

    def respond(request):
        assert "interior_livingarea between 765 and 1035" in request.url.params["$where"]
        return httpx.Response(200, json=[
            row(), row(unit="4"), row("36-13"), row("36-117", interior_livingarea="1036"),
            row("36-118", longitude="-71.11"), row("36-119", saledate="2026-12-03"),
            row("36-120"), row("36-120", saleprice="500000"),
            row("36-121", stateclasscode="327"), row("36-122", book_page="unavailable"),
            row("36-123", latitude="NaN"),
        ])

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            result = await find(client, parcel="36-13", lat=42.3734, lon=-71.0912,
                                beds=2, area=900, today=date(2026, 12, 2))
        assert result["status"] == "assessor_leads_only"
        assert [a["unit_parcel"] for a in result["leads"]] == ["36-116-3", "36-116-4"]
        assert all(a["deed_status"] == "unreviewed" and a["half_baths"] == 0 for a in result["leads"])
        assert "sellout" not in result
    asyncio.run(check())


def test_no_partial_valuation_after_source_failure_or_truncation():
    async def check():
        for response, status in ((httpx.Response(503), "unavailable"), (
            httpx.Response(200, json=[{}] * 500), "bounded_query_incomplete"
        )):
            async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: response)) as client:
                result = await find(client, parcel="36-13", lat=42.3734, lon=-71.0912, beds=2, area=900)
            assert result["status"] == status and result["leads"] == []
    asyncio.run(check())


def test_public_concept_search_uses_distinct_parents_and_ignores_prices():
    from cambridge_condo_leads import _public_group, hunting_research_targets

    assert hunting_research_targets("36-13", "21–23 Hunting St, Cambridge, MA") == ((1, 650), (1, 700), (2, 900))
    assert hunting_research_targets("36-14", "21 Hunting St") == ()
    assert hunting_research_targets("36-13", "219 Hunting St") == ()

    def lead(lot, number, distance):
        return {"parent_parcel": lot, "unit_parcel": f"{lot}-{number}", "address": "747 Cambridge St",
                "unit": str(number), "assessor_sale_date": "2025-12-02", "assessor_living_sqft": 1000,
                "beds": 2, "full_baths": 2, "half_baths": 0, "assessor_year_built": 2021,
                "distance_miles": distance, "assessor_book_page": "84949/528",
                "assessor_sale_price": 1195000}

    rows = [lead("36-116", 3, 0.126), lead("36-116", 4, 0.128),
            lead("36-117", 1, 0.158), lead("36-118", 1, 0.31)]
    source = {"status": "assessor_leads_only", "leads": rows}
    group = _public_group(source, 2, 900)
    assert group["radius_miles"] == 0.5 and group["distinct_parent_parcels"] == 3
    assert [r["unit_parcel"] for r in group["records"]] == ["36-116-3", "36-117-1", "36-118-1"]
    assert all("assessor_sale_price" not in record and record["book"] == 84949
               and "saleprice" not in record["assessor_record_url"] for record in group["records"])
    source["leads"] = [*rows[:3], lead("36-119", 2, 0.2), rows[-1]]
    narrow = _public_group(source, 2, 900)
    assert narrow["radius_miles"] == 0.25 and len(narrow["records"]) == 3


def test_condo_endpoint_rechecks_municipal_parcel_before_search(monkeypatch):
    import app as server
    from fastapi.testclient import TestClient

    visited = []

    async def lookup(_client, address):
        visited.append(address)
        return {"parcel_number": "36-14"}, None, "21-23 Hunting St, Cambridge, MA", -71.091, 42.373

    monkeypatch.setattr(server.cambridge_parcels, "lookup", lookup)
    client = TestClient(server.app)
    endpoint = "/api/cambridge/nearby-condo-research"
    assert client.get(endpoint, params={"parcel": "36-13", "address": "21-23 Hunting Rd"}).json()["status"] == "not_configured"
    assert not visited
    result = client.get(endpoint, params={"parcel": "36-13", "address": "21-23 Hunting St"}).json()
    assert result["status"] == "unavailable" and not result["groups"]
    assert visited == ["21-23 Hunting St, Cambridge, MA"]


def test_crosswalk_requires_matching_civic_lot_chronology_and_final_unit_count():
    from cambridge_condo_leads import _project_context

    lead = {"parent_parcel": "36-116", "address": "747 Cambridge Street",
            "assessor_sale_date": "2025-12-02", "assessor_year_built": 1873}
    initial = {"map_lot": "36-116", "address": "747 Cambridge St", "project_id": "825",
               "permit_order": "1", "year_permitted": "2021", "permit_type": "New Construction",
               "prior_residential_units": "0", "permitted_residential_units": "6"}
    amended = {**initial, "permit_order": "2", "year_permitted": "2024",
               "permit_type": "Application to Modify Building Plans", "permitted_residential_units": "7"}
    co = {"mbl": "36-116", "full_address": "747 Cambridge St, Cambridge, MA",
          "permit_type": "Certificate of Occupancy", "status": "Complete", "is_related_to_bldg_permit": True,
          "type_cert_occ": "Floors/Units", "id": "1188383", "bldg_permit_number": "115390",
          "num_residential_units": "7", "issue_date": "2025-11-04T00:00:00.000",
          "bldg_permit_issue_date": "2021-10-18T00:00:00.000"}
    evidence = _project_context(lead, [initial, amended], [co])
    assert evidence["city_index_residential_units"] == 7
    assert evidence["certificate_scope"] == "floors_or_units"
    assert evidence["linked_building_permit"] == 115390
    assert "project_id%3D825" in evidence["project_source_url"]
    assert "1188383" in evidence["occupancy_source_url"]
    for update in ({"num_residential_units": "6"}, {"mbl": "36-14"}, {"full_address": "749 Cambridge St"},
                   {"insp_temporary": True}, {"issue_date": "2025-12-03"}, {"status": "Pending"},
                   {"type_cert_occ": "Temporary"}, {"bldg_permit_issue_date": "2024-05-02"}):
        assert _project_context(lead, [initial, amended], [{**co, **update}]) is None
    assert _project_context(lead, [initial, amended, initial], [co]) is None
    assert _project_context(lead, [initial, amended], [co, {**co, "id": "123"}]) is None
    assert _project_context(lead, [amended], [co]) is None


def test_known_webster_cross_references_do_not_promote_a_renovation_to_new_build():
    from cambridge_condo_leads import _project_context

    lead = {"parent_parcel": "40-14", "address": "35 Webster Ave", "assessor_sale_date": "2026-05-26"}
    housing = {"map_lot": "40-14", "address": "35 Webster Ave", "project_id": "1", "permit_order": "1",
               "year_permitted": "2022", "permit_type": "New Construction", "prior_residential_units": "0",
               "permitted_residential_units": "1"}
    co = {"mbl": "40-14", "full_address": "35 Webster Ave, Cambridge, MA",
          "permit_type": "Certificate of Occupancy", "status": "Complete", "is_related_to_bldg_permit": True,
          "type_cert_occ": "Entire Building", "id": "1190133", "bldg_permit_number": "171360",
          "num_residential_units": "1", "issue_date": "2025-12-08T00:00:00.000",
          "bldg_permit_issue_date": "2022-04-19T00:00:00.000"}
    assert _project_context(lead, [housing], [co]) is None
    # Otherwise identical City rows would pass the generic date/year and unit rules.
    assert _project_context({**lead, "parent_parcel": "40-15"}, [{**housing, "map_lot": "40-15"}],
                            [{**co, "mbl": "40-15"}])["status"] == "city_indexes_linked"


def test_city_crosswalk_failure_leaves_assessor_research_intact():
    from cambridge_condo_leads import _add_project_context

    record = {"parent_parcel": "36-14", "address": "145 Willow St",
              "assessor_sale_date": "2024-04-05"}
    seen = set()

    def respond(request):
        seen.add(request.url.path)
        assert "'36-14'" in request.url.params["$where"]
        assert "36-14-1" not in request.url.params["$where"]
        return httpx.Response(503)

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            await _add_project_context(client, [{"records": [record, record]}])

    asyncio.run(check())
    assert len(seen) == 2 and "city_new_construction_context" not in record

def test_parking_hearing_cannot_be_transferred_to_neighbor_or_another_unit():
    from cambridge_condo_leads import willow_parking_hearing

    exact = {"parent_parcel": "36-14", "unit_parcel": "36-14-1", "unit": "1",
             "address": "145 Willow Street", "assessor_sale_date": "2024-04-05",
             "book": 82641, "page": 125}
    occupancy = {"linked_building_permit": 148371}
    evidence = willow_parking_hearing(exact, occupancy)
    assert evidence["status"] == "hearing_context_only"
    assert evidence["parking_testimony_url"].endswith("#page=149")
    assert evidence["plan_label_conflict_url"].endswith("#page=7")
    assert "parking_included" not in evidence and "deed_verified" not in evidence
    for change in ({"parent_parcel":"36-13"}, {"unit_parcel":"36-14-3"}, {"unit":"3"},
                   {"address":"145 Willow Ave"}, {"assessor_sale_date":"2024-04-04"},
                   {"page":126}):
        assert willow_parking_hearing({**exact, **change}, occupancy) is None
    assert willow_parking_hearing(exact, {"linked_building_permit": 241678}) is None

def test_mixed_use_hearing_stays_with_the_exact_condo_sale():
    from cambridge_condo_leads import cambridge_747_hearing
    lead = {"parent_parcel":"36-116", "unit_parcel":"36-116-3", "unit":"3",
            "address":"747 Cambridge St", "assessor_sale_date":"2025-12-02", "book":84949, "page":528}
    context = {"linked_building_permit":115390}
    evidence = cambridge_747_hearing(lead, context)
    assert evidence["status"] == "mixed_use_hearing_context_only"
    assert "assessor_living_sqft" not in evidence and "deed_verified" not in evidence
    for change in ({"unit_parcel":"36-116-2"}, {"unit":"2"}, {"address":"749 Cambridge St"},
                   {"page":529}, {"assessor_sale_date":"2025-11-24"}):
        assert cambridge_747_hearing({**lead,**change},context) is None
    assert cambridge_747_hearing(lead, {"linked_building_permit":258903}) is None

def test_hunting_checks_newer_project_scope_before_cutting_four_cards(monkeypatch):
    import cambridge_condo_leads as c

    async def find_many(_client, *, targets, **kwargs):
        return [{"status":"assessor_leads_only", "leads":[]} for _ in targets]

    observed = []
    def grouping(_g, beds, area, *, selection_limit):
        observed.append(selection_limit)
        return {"records":[{"distance_miles": k / 100, "label": k} for k in range(1,8)],
                "radius_miles": .25, "distinct_parent_parcels": 7, "status":"assessor_leads_only"}

    async def scopes(_client, groups):
        for g in groups:
            g["records"][5]["city_new_construction_context"] = {"status":"city_indexes_linked"}

    monkeypatch.setattr(c, "_find_many", find_many)
    monkeypatch.setattr(c, "_public_group", grouping)
    monkeypatch.setattr(c, "_add_project_context", scopes)
    async def unavailable_vintage(_client, *, today):
        return None
    monkeypatch.setattr(c, "assessor_sale_date_vintage", unavailable_vintage)
    j = asyncio.run(c.hunting_public_research(None,"36-13","21-23 Hunting St",42.38,-71.1))
    assert j["assessor_snapshot_vintage"] is None and j["status"] == "research_only"
    assert observed == [12] * 3
    assert all(g["radius_miles"] == .25 and g["distinct_parent_parcels"] == 7 for g in j["groups"])
    assert all([r["label"] for r in g["records"]] == [6,1,2,3] for g in j["groups"])


def test_correctly_scoped_assessor_snapshot_date_fails_closed():
    from cambridge_condo_leads import assessor_sale_date_vintage

    today = date(2026, 12, 4)
    async def check():
        for response, expected in (
            (httpx.Response(200, json=[{"newest_reported_sale_date": "2026-02-04T00:00:00.000"}]), "2026-02-04"),
            (httpx.Response(200, json=[{"newest_reported_sale_date": "2026-12-05"}]), None),
            (httpx.Response(200, json=[{"newest_reported_sale_date": "unknown"}]), None),
            (httpx.Response(200, json=[{}]), None),
            (httpx.Response(200, json=[]), None),
            (httpx.Response(503), None),
        ):
            def respond(request):
                assert request.url.params["$select"] == "max(saledate) AS newest_reported_sale_date"
                where = request.url.params["$where"]
                assert "yearofassessment=2027" in where and "stateclasscode='102'" in where
                assert "saleprice>=100000" in where and "saledate < '2026-12-05T00:00:00'" in where
                return response
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                actual = await assessor_sale_date_vintage(client, today=today)
            assert (actual and actual["citywide_latest_reported_date"]) == expected
    asyncio.run(check())

def test_prior_assessor_snapshot_does_not_turn_the_sale_into_verified_comparable():
    from cambridge_condo_leads import prior_assessed_transfer, inclusionary_project_context
    lead = {"parent_parcel":"81-20","unit_parcel":"81-20-204","unit":"204","address":"305 Webster Ave",
            "assessor_sale_date":"2024-11-12","book":83461,"page":582}
    prior = {"gisid":"81-20","map_lot":"81-20-204","unit":"204","address":"305 Webster Ave",
             "yearofassessment":"2025","stateclasscode":"102","saledate":"2021-02-23T00:00:00.000",
             "saleprice":"540300","book_page":"77038/148"}
    noise = [{**prior,"yearofassessment":"2026","book_page":"83461/582"},
             {**prior,"yearofassessment":"2024","gisid":"None"},
             {**prior,"yearofassessment":"2023","address":"307 Webster Ave"},
             {**prior,"yearofassessment":"2022","saleprice":"0"}]
    output = prior_assessed_transfer(lead, [prior,*noise])
    assert output["prior_date_reported"] == "2021-02-23"
    assert (output["prior_book"], output["prior_page"]) == (77038,148)
    assert all(term not in str(output) for term in ("540300","saleprice","deed_verified"))
    assert prior_assessed_transfer(lead, noise) is None
    assert prior_assessed_transfer(lead, [prior, prior]) is None
    assert inclusionary_project_context(lead)["recorded_date_reported"] == "2017-08-11"
    assert inclusionary_project_context({**lead,"address":"307 Webster Ave"}) is None
    assert inclusionary_project_context({**lead,"parent_parcel":"81-107","address":"1043-1065 Cambridge Street"})[
        "recorded_date_reported"] == "2022-05-04"


def test_exact_outer_renovation_sale_stays_separate_from_close_leads_and_pricing():
    from cambridge_condo_leads import _reviewed_renovation_leads
    lead = {
        "parent_parcel": "25-96", "unit_parcel": "25-96-2", "unit": "2", "address": "99 Fifth St",
        "assessor_sale_date": "2024-11-20", "assessor_living_sqft": 578, "beds": 1,
        "full_baths": 1, "half_baths": 0, "assessor_year_built": 1920, "distance_miles": .451,
        "assessor_book_page": "83493/170", "assessor_sale_price": 685000,
    }
    report = {"status": "assessor_leads_only", "leads": [lead]}
    record, = _reviewed_renovation_leads(report, set())
    assert record["distance_miles"] == .451
    assert record["city_renovation_context"]["permit_alias"] == "120 Thorndike St"
    assert record["city_renovation_context"]["whole_building_index_date"] == "2024-11-12"
    assert record["city_renovation_context"]["unit_card_url"].endswith("207556")
    assert "685000" not in str(record) and "city_new_construction_context" not in record
    assert not _reviewed_renovation_leads(report, {"25-96-2"})
    for change in ({"unit": "1"}, {"parent_parcel": "25-97"}, {"assessor_book_page": "83493/171"},
                   {"assessor_living_sqft": 581}, {"distance_miles": .501}):
        assert not _reviewed_renovation_leads({**report, "leads": [{**lead, **change}]}, set())


def test_city_combined_search_has_one_request_and_keeps_band_boundaries():
    from cambridge_condo_leads import _find_many

    queries = []

    def row(key, beds, size):
        return {"gisid": key, "map_lot": key+"-1", "unit": "1", "address": "100 Test St",
                "yearofassessment": "2027", "stateclasscode": "102", "latitude": "42.373",
                "longitude": "-71.093", "saledate": "2025-12-02", "saleprice": "900000",
                "book_page": "84949/528", "interior_bedrooms": str(beds),
                "interior_livingarea": str(size)}

    def respond(req):
        queries.append(req.url.params["$where"])
        return httpx.Response(200, json=[
            row("1-1",1, 560), row("1-2", 1, 650), row("1-3", 1, 805), row("1-4", 2, 900),
            row("1-5", 1, 560), row("1-5", 1, 805), row("1-6", 2, 700), row("1-7", 1, 806),
        ])

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            groups = await _find_many(client, parcel="36-13", lat=42.3734, lon=-71.0912,
                                      targets=((1, 650), (1, 700), (2, 900)), today=date(2026, 12, 2))
        assert len(queries) == 1 and queries[0].count(" OR ") == 2
        assert [(g["status"], [r["unit_parcel"] for r in g["leads"]]) for g in groups] == [
            ("assessor_leads_only", ["1-1-1", "1-2-1"]),
            ("assessor_leads_only", ["1-2-1", "1-3-1"]),
            ("assessor_leads_only", ["1-4-1"]),
        ]

    asyncio.run(check())


def test_hunting_does_not_use_a_truncated_combined_snapshot():
    import cambridge_condo_leads as c

    queries = []

    def respond(req):
        query = req.url.params["$where"]
        queries.append(query)
        return httpx.Response(200, json=[{}] * c.MAX_ROWS)

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            result = await c.hunting_public_research(client, "36-13", "21-23 Hunting St", 42.3734, -71.0912)
        assert len(queries) == 2
        assert sum("interior_livingarea between" in query for query in queries) == 1
        assert result["assessor_snapshot_vintage"] is None
        assert result["status"] == "unavailable"
        assert [g["status"] for g in result["groups"]] == ["bounded_query_incomplete"] * 3
        assert all(not g["records"] for g in result["groups"])

    asyncio.run(check())
