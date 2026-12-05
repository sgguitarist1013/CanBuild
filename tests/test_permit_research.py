import httpx
import pytest

import permit_research as permits


@pytest.mark.anyio
async def test_boston_permits_use_selected_assessor_parcel():
    async def handler(request):
        assert "WHERE parcel_id = 303029000" in request.url.params["sql"]
        return httpx.Response(200, json={"success": True, "result": {"records": [
            {"permitnumber": "E1", "parcel_id": "303029000", "permittypedescr": "Electrical", "issued_date": "2025-01-01"},
            {"permitnumber": "COO1", "parcel_id": "303029000", "permittypedescr": "Certificate of Occupancy", "issued_date": "2015-02-11"},
            {"permitnumber": "COO2", "parcel_id": "303029001", "permittypedescr": "Certificate of Occupancy"},
        ]}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await permits.search(client, "Boston", "1 Lewis Wharf", "0303029000")
        invalid = await permits.search(client, "Boston", "1 Lewis Wharf", "1 OR 1=1")
    assert result["status"] == "found"
    assert [r["permit_id"] for r in result["records"]] == ["COO1", "E1"]
    assert invalid["status"] == "needs_identity"


@pytest.mark.anyio
async def test_cambridge_permits_confirm_map_lot_and_limit_links_to_official_host():
    async def handler(request):
        assert request.url.params["$where"] == "mbl='101-200'"
        return httpx.Response(200, json=[
            {"id": "7", "mbl": "101-200", "permit_type": "Roof", "specific_url": {"url": "https://unrelated.example/permit"}},
            {"id": "8", "mbl": "101-201", "permit_type": "Demolition"},
        ])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await permits.search(client, "Cambridge", "95 Magazine St", "101-200")
    assert [r["permit_id"] for r in result["records"]] == ["7"]
    assert result["records"][0]["source_url"] == permits.CAMBRIDGE_DATA


@pytest.mark.anyio
async def test_somerville_historical_permits_exclude_other_house_numbers_and_street_types():
    async def handler(request):
        if request.url.host != "data.somervillema.gov":
            return httpx.Response(503)
        if "nneb-s3f7" in request.url.path:
            assert "017-A-00006-%" in request.url.params["$where"]
            return httpx.Response(200, json=[
                {"application_address": "9 Gorham St, Somerville", "application_number": "CO-X",
                 "application_type": "Occupancy", "parcel_number": "017-A-00006-000000"},
                {"application_address": "9 Gorham St, Somerville", "application_number": "wrong-parcel",
                 "parcel_number": "017-A-00007-000000"},
                {"application_address": "13 Gorham St, Somerville", "application_number": "wrong-number",
                 "parcel_number": "017-A-00006-000000"},
            ])
        assert request.url.params["$where"] == "upper(address) like '9 GORHAM%'"
        return httpx.Response(200, json=[
            {"address": "9 Gorham St", "id": "ET20-000006", "work": "Emergency sewer repair"},
            {"address": "9 Gorham Pl", "id": "wrong-street"},
            {"address": "90 Gorham St", "id": "wrong-number"},
        ])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await permits.search(client, "Somerville", "9 GORHAM STREET, Somerville, MA", "17-A-6")
    assert [r["permit_id"] for r in result["records"]] == ["CO-X", "ET20-000006"]
    assert result["records"][0]["record_kind"] == "City application index"
    assert "not a complete building file" in result["coverage_note"]
    assert result["historical_coverage"]["historical_index_earliest_observed_issue_date"] == "2014-05-21"
    assert result["historical_coverage"]["occupancy_index_earliest_observed_application_date"] == "2014-05-22"
    assert result["historical_coverage"]["archive_guide_url"] == permits.SOMERVILLE_ARCHIVE_GUIDE



@pytest.mark.anyio
async def test_somerville_keeps_successful_source_when_other_is_unavailable():
    def handler(request):
        return httpx.Response(503) if "nneb-s3f7" in request.url.path else httpx.Response(200, json=[])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await permits.search(client, "Somerville", "9 Gorham St, Somerville", "17-A-6")
    assert result["status"] == "partial"
    assert [row["status"] for row in result["coverage_sources"]] == ["unavailable", "no_matches"]


@pytest.mark.anyio
async def test_targeted_occupancy_lookup_requires_both_ids_and_real_issuance():
    common = {"application_type": "Certificate of Occupancy", "status": "Issued",
              "issue_date": "2026-10-30", "application_address": "1004 Broadway, Somerville",
              "parcel_number": "012-C-00001-000000"}
    def handler(request):
        where = request.url.params["$where"]
        assert "012-C-00001-%" in where and "application_type='Certificate of Occupancy'" in where
        return httpx.Response(200, json=[
            dict(common, application_number="CO26-000032"),
            dict(common, application_number="CO26-000034", status="Approved/Waiting for Payment"),
            dict(common, application_number="CO26-000035", issue_date=None),
            dict(common, application_number="CO26-000033", application_address="1006 Broadway, Somerville"),
            dict(common, application_number="CO26-000036", parcel_number="012-C-00002-000000"),
            dict(common, application_number="CO26-000037", parcel_number="012-C-00001-000001",
                 application_address="10 Corinthian Road, Somerville"),
            dict(common, application_number="CO26-000038", issue_date="2099-01-01",
                 application_address="12 Corinthian Road, Somerville"),
        ])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        report = await permits.somerville_occupancy_index(client, "1004 Broadway", "12-C-1")
        no_exact = await permits.somerville_occupancy_index(client, "8 Corinthian Road", "12-C-1")
    assert [r["id"] for r in report["entries"]] == ["CO26-000032", "CO26-000034", "CO26-000035"]
    assert [r["classification"] for r in report["entries"]] == ["issued_index_entry", "not_confirmed_issued", "not_confirmed_issued"]
    assert "lawful_existing_use" not in report
    siblings = report["other_addresses_on_same_city_parcel"]
    assert [r["id"] for r in siblings] == ["CO26-000033", "CO26-000038"]
    assert [r["classification"] for r in siblings] == ["issued_index_entry", "not_confirmed_issued"]
    assert no_exact == {"status": "no_matches", "entries": []}


@pytest.mark.anyio
async def test_exact_somerville_permits_keep_estimated_costs_and_cottage_scope_separate():
    common = {"application_address": "27 Gorham St, Somerville",
              "application_type": "Building Permit", "parcel_number": "017-A-00011-000000",
              "status": "Issued", "issue_date": "2026-09-04", "amount_paid": "350"}
    def row(id, description, cost, **matching):
        return {**common, **matching, "application_number": id, "estimated_construction_cost": cost,
                "project_description_or_business_name": description}
    def handler(request):
        assert "estimated_construction_cost" in request.url.params["$select"]
        assert "application_amount" in request.url.params["$select"]
        return httpx.Response(200, json=[
            row("B26-001172", "Mansard work on the main building", "300000", application_amount="7900.50"),
            row("B26-001173", "Foundation permit. See construction permit B26-001172.", "10000"),
            row("B26-001174", "Construct a backyard cottage, see foundation-only permit B26-001175.",
                "200000", status="Under Review", issue_date=None),
            row("B26-001175", "Foundation permit - backyard cottage with B26-001174.", "10000"),
            row("B26-001176", "Foundation only. See B26-001172 or B26-001174.", "12000"),
            row("B26-001177", "Remodel", "-1000", application_amount="12x"),
            row("B26-001189", "Remodel", "150000", status="Approved/Waiting for Payment",
                application_amount="4000"),
            row("B26-001190", "Remodel", "90000", status="Withdrawn", application_amount="2400"),
            row("B26-001178", "Remodel", "12000", parcel_number=""),
            row("B26-001179", "Remodel", "12000", parcel_number="017-A-00012-000000"),
            row("B26-001180", "Remodel", "12000", application_type="Electrical Permit"),
            row("B26-001181", "Remodel", "12000"),
            row("B26-001181", "Remodel", "7000"),
        ])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        records, limited = await permits.somerville_applications(client, "27 Gorham Street", "17-A-11")
        unscoped, _ = await permits.somerville_applications(client, "27 Gorham Street", "")
    assert not limited
    assert all("construction_evidence" not in rec for rec in unscoped)
    permits_by_id = {rec["permit_id"]: rec for rec in records}
    evidence = lambda id: permits_by_id[id]["construction_evidence"]
    assert evidence("B26-001172")["declared_estimate"] == 300000
    assert permits_by_id["B26-001172"]["application_fee_reference"] == {
        "basis": "city_application_amount_not_payment", "amount_usd": 7900.50,
    }
    assert "application_number=B26-001172" in permits_by_id["B26-001172"]["source_url"]
    assert permits_by_id["B26-001189"]["city_index_issuance"] == "not_confirmed_issued"
    assert permits_by_id["B26-001189"]["issued_on"] is not None
    assert permits_by_id["B26-001189"]["application_fee_reference"]["amount_usd"] == 4000
    assert all("application_fee_reference" not in permits_by_id[id] for id in
               ("B26-001177", "B26-001178", "B26-001180", "B26-001181", "B26-001190"))
    assert evidence("B26-001173")["related_construction_application"] == "B26-001172"
    assert evidence("B26-001174")["declared_estimate"] == 200000
    assert permits_by_id["B26-001174"]["issued_on"] is None
    assert evidence("B26-001175") == {
        "scope": "foundation_only", "basis": "city_declared_estimated_construction_cost",
        "declared_estimate": 10000, "related_construction_application": "B26-001174",
    }
    assert "related_construction_application" not in evidence("B26-001176")
    assert "B26-001179" not in permits_by_id
    assert all("construction_evidence" not in permits_by_id[id] for id in
               ("B26-001177", "B26-001178", "B26-001180", "B26-001181"))


@pytest.mark.anyio
async def test_somerville_forward_foundation_link_requires_unambiguous_same_parcel():
    common = {"application_address": "37 Kingston St, Somerville", "application_type": "Building Permit",
              "parcel_number": "017-J-00009-000000", "status": "Issued", "issue_date": "2026-09-04"}

    def row(id, description, cost=20000, **changes):
        return {**common, **changes, "application_number": id,
                "project_description_or_business_name": description, "estimated_construction_cost": cost}

    def handler(request):
        return httpx.Response(200, json=[
            row("B24-002311", "Foundation permit only: New cottage at the rear of the main building/lot."),
            row("B25-001494", "New construction of cottage, see B24-002311 for Foundation", 350000),
            row("B25-001467", "SEE B25-001494. New cottage.", 350000, status="Withdrawn"),
            row("B25-001500", "Construct main building, see B24-002311 for Foundation", 550000,
                parcel_number="017-J-00009-000001"),
            row("B25-001501", "Backyard cottage foundation only. See B25-001502."),
            row("B25-001502", "New cottage"),
            row("B25-001503", "New cottage, see B25-001501 for the Foundation"),
            row("B25-001504", "Foundation: Main structure"),
            row("B25-001505", "Addition. Unrelated record: B25-001504."),
        ])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        records, _ = await permits.somerville_applications(client, "37 Kingston Street", "17-J-9")
    by_id = {r["permit_id"]: r for r in records}
    def evidence(id):
        return by_id[id]["construction_evidence"]
    assert evidence("B24-002311")["related_construction_application"] == "B25-001494"
    assert evidence("B25-001494")["scope"] == "reported_work"
    assert evidence("B25-001494")["declared_estimate"] == 350000
    assert "construction_evidence" not in by_id["B25-001467"]
    assert evidence("B25-001501")["scope"] == "foundation_only"
    assert "related_construction_application" not in evidence("B25-001501")
    assert evidence("B25-001504")["scope"] == "foundation_only"
    assert "related_construction_application" not in evidence("B25-001504")


@pytest.mark.anyio
async def test_somerville_stickney_shared_site_scope_and_inactive_estimates():
    common = {"application_address": "15 Stickney Ave, Somerville", "application_type": "Building Permit",
              "parcel_number": "060-D-00020-000000", "status": "Closed", "issue_date": "2025-04-28"}

    def row(pid, description, estimate, **changes):
        return {**common, **changes, "application_number": pid,
                "project_description_or_business_name": description, "estimated_construction_cost": estimate}

    def handler(_request):
        return httpx.Response(200, json=[
            row("B24-001150", "Build new (2) duplex units.", "603000"),
            row("B24-002097", "FOUNDATION AND SITE WORK PERMIT. BUILDING PERMIT B24-001150.", "100000", status="Issued"),
            row("B25-000182", "Construction of accessory dwelling unit, cottage house. See foundation permit B24-002097.", "245000"),
            row("B24-001040", "Demolish and rebuild both buildings.", "800000", status="Denied", issue_date=None),
            row("B25-001942", "Unit C pump installation", "7243", status="Withdrawn"),
            row("B26-000001", "See foundation permit B24-002097.", "40000", parcel_number="060-D-00020-000003"),
        ])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        records, limited = await permits.somerville_applications(client, "15 Stickney Avenue", "60-D-20")
    assert not limited
    by_id = {record["permit_id"]: record for record in records}
    site = by_id["B24-002097"]["construction_evidence"]
    assert site["scope"] == "foundation_and_site_work"
    assert site["related_construction_applications"] == ["B24-001150", "B25-000182"]
    assert "related_construction_application" not in site
    assert site["declared_estimate"] == 100000
    assert by_id["B25-000182"]["construction_evidence"]["declared_estimate"] == 245000
    routine = [permits.record(f"G26-000{i:03d}", "Gas Fitting / Residential",
                              "15 Stickney Ave", "2026-04-20", "Closed", permits.SOMERVILLE_CURRENT,
                              "Install fittings for new construction and foundation work.")
               for i in range(12)]
    visible = {row["permit_id"] for row in permits.prioritize(records + routine)}
    assert {"B24-002097", "B24-001150", "B25-000182"} <= visible
    for inactive in ("B24-001040", "B25-001942"):
        assert "construction_evidence" not in by_id[inactive]


@pytest.mark.anyio
async def test_occupancy_index_shows_city_scope_and_flags_restrictions_without_verifying_units():
    common = {"application_type": "Certificate of Occupancy", "status": "Issued",
              "issue_date": "2026-05-05", "application_address": "156 Albion St, Somerville",
              "parcel_number": "034-D-00007-000000"}

    def row(id, description, **changes):
        return {**common, **changes, "application_number": id,
                "project_description_or_business_name": description}

    def handler(request):
        assert "project_description_or_business_name" in request.url.params["$select"]
        return httpx.Response(200, json=[
            row("CO26-000011", "CO for the three family; partial suspension. First floor and basement suspended."),
            row("CO26-000092", "CO for the Backyard Cottage", issue_date="2026-08-14"),
            row("CO26-000110", "Main building for Units A & B", status="Approved", issue_date=None),
            row("CO26-000120", "Duplicate row one"),
            row("CO26-000120", "Different scope", status="Approved", issue_date=None),
            row("CO26-000121", "Separate address", application_address="156R Albion St"),
        ])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        report = await permits.somerville_occupancy_index(client, "156 Albion Street", "34-D-7")
    a, b, c, d = report["entries"]
    assert a["classification"] == "issued_index_entry" and a["restriction_mentioned"] is True
    assert b["city_scope_excerpt"] == "CO for the Backyard Cottage" and b["restriction_mentioned"] is False
    assert b["source_url"] == permits.SOMERVILLE_CURRENT_API + "?application_number=CO26-000092"
    assert c["classification"] == "not_confirmed_issued"
    assert d["classification"] == "conflicting_index_entries" and not d.get("city_scope_excerpt")
    assert all("residential_units_on_certificate" not in e for e in report["entries"])


@pytest.mark.anyio
async def test_cambridge_typed_scope_preserves_index_vs_applicant_evidence():
    co = {"id":"1188383", "mbl":"36-116", "full_address":"747 Cambridge St, Cambridge, MA",
          "permit_type":"Certificate of Occupancy", "status":"Complete", "issue_date":"2025-11-04",
          "num_residential_units":"7", "bldg_permit_number":"115390",
          "type_cert_occ":"Floors/Units", "insp_temporary": True}
    alteration = {"id":"23574", "mbl":"36-13", "full_address":"23 Hunting St, Cambridge, MA",
          "permit_type":"Building: Alteration and Addition", "status":"Active", "issue_date":"2018-10-17",
          "current_number_of_dwelling":"2", "total_cost":"9250", "isd_approved_description":"Replace side steps"}

    def handler(request):
        assert request.url.host == "data.cambridgema.gov"
        where = request.url.params["$where"]
        if "qwvv-deed" in request.url.path:
            if "36-116" in where:
                return httpx.Response(200, json=[co, {**co, "id":"2", "status":"In Review"},
                    {**co, "id":"3", "full_address":"749 Cambridge St"},
                    {**co, "id":"4", "mbl":"36-13"}, {**co, "id":"5", "issue_date":"2199-01-01"},
                    {**co, "id":"6"}, {**co, "id":"6", "num_residential_units":"6"}])
            return httpx.Response(200, json=[])
        if "qu2z-8suj" in request.url.path:
            return httpx.Response(200, json=[alteration, {**alteration, "id":"9", "full_address":"29 Hunting St"}])
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        control = await permits.search(client, "Cambridge", "747 Cambridge St", "36-116")
        subject = await permits.search(client, "Cambridge", "21–23 Hunting Street", "36-13")
    assert control["status"] == subject["status"] == "partial"
    items = {r["id"]: r for r in control["occupancy_index"]["entries"]}
    assert set(items) == {"1188383", "2", "5", "6"}
    assert items["1188383"]["city_index_residential_units"] == 7
    assert items["1188383"]["linked_building_permit"] == "115390"
    assert items["1188383"]["certificate_scope"] == "floors_or_units"
    assert items["1188383"]["temporary_index_flag"] is True
    assert all("certificate_scope" not in items[id] for id in ("2", "5", "6"))
    assert all("city_index_residential_units" not in items[id] for id in ("2", "5", "6"))
    assert items["6"]["classification"] == "conflicting_index_entries"
    assert subject["occupancy_index"]["status"] == "no_matches"
    (alt,) = subject["cambridge_alteration_index"]["entries"]
    assert alt["address"] == "23 Hunting St" and alt["approved_work"] == "Replace side steps"
    assert alt["applicant_reported_existing_dwellings"] == 2 and alt["declared_estimate"] == 9250
    assert "city_index_residential_units" not in alt


@pytest.mark.anyio
async def test_cambridge_housing_rows_do_not_combine_separate_civic_scopes():
    a = {"project_id":"909", "permit_order":"2", "map_lot":"36-13", "address":"21 Hunting St",
         "year_permitted":"2023", "permit_type":"New Construction",
         "prior_residential_units":"1", "permitted_residential_units":"2"}
    b = {**a, "permit_order":"1", "address":"23 Hunting St", "permit_type":"Addition/Alteration",
         "prior_residential_units":"2", "permitted_residential_units":"1"}

    def handler(request):
        assert request.url.params["$where"] == "map_lot='36-13'"
        return httpx.Response(200, json=[a, b, {**b, "map_lot":"36-17", "permit_order":"3"},
              {**b, "address":"25 Hunting St", "permit_order":"4"},
              {**b, "year_permitted":"2199", "permit_order":"5"},
              {**b, "permit_order":"6", "permitted_residential_units":"0"},
              {**b, "permit_order":"6", "permitted_residential_units":"5"}])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        parcel = await permits.cambridge_housing_index(client, "21-23 Hunting Street", "36-13")
        one = await permits.cambridge_housing_index(client, "21 Hunting Street", "36-13")
    assert parcel["status"] == "found" and one["status"] == "found"
    assert [(r["address"], r["prior_units_in_city_row"], r["permitted_units_in_city_row"])
            for r in parcel["entries"]] == [("21 Hunting St", 1, 2), ("23 Hunting St", 2, 1)]
    assert [r["address"] for r in one["entries"]] == ["21 Hunting St"]
    assert "current_legal_units" not in parcel
    assert parcel["indexed_permit_sequences"] == one["indexed_permit_sequences"] == []
    assert all("project_id%3D909" in r["source_url"] for r in parcel["entries"])


@pytest.mark.anyio
@pytest.mark.parametrize("change", [None, "disconnected", "missing_order", "reversed_year", "foreign_civic"])
async def test_cambridge_two_permits_form_only_a_complete_linked_sequence(change):
    first = {"project_id": "909", "permit_order": "1", "map_lot": "36-13",
             "address": "23 Hunting St", "year_permitted": "2023", "permit_type": "Addition/Alteration",
             "prior_residential_units": "2", "permitted_residential_units": "1"}
    second = dict(first, permit_order="2", address="21 Hunting St",
                  permit_type="New Construction", prior_residential_units="1", permitted_residential_units="2")
    if change == "disconnected":
        second["prior_residential_units"] = "2"
    elif change == "missing_order":
        second["permit_order"] = "3"
    elif change == "reversed_year":
        second["year_permitted"] = "2022"
    elif change == "foreign_civic":
        second["address"] = "25 Hunting St"
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda _: httpx.Response(200, json=[second, first])
    )) as client:
        report = await permits.cambridge_housing_index(client, "21-23 Hunting Street", "36-13")
        single = await permits.cambridge_housing_index(client, "23 Hunting Street", "36-13")
    assert report["indexed_permit_sequences"] == ([] if change else [
        {"project_id": 909, "basis": "linked_city_permit_rows_not_occupancy", "reported_units_by_stage": [2, 1, 2]}])
    assert single["indexed_permit_sequences"] == []
    assert "current_legal_units" not in report


@pytest.mark.anyio
async def test_cambridge_completed_service_scope_is_not_occupancy_or_whole_project_cost():
    row = {"id": "1155841", "full_address": "23 Hunting St, Cambridge, MA 02141",
           "mbl": "36-13", "permit_type": "Electrical", "issue_date": "2025-03-18", "status": "Complete",
           "building_permit": True, "new_service": True, "estimated_value": "32000",
           "proposed_work_description": "wire new single family home to code"}
    def handler(request):
        assert "mbl='36-13'" in request.url.params["$where"]
        return httpx.Response(200, json=[
            row, row, {**row, "id": "5", "mbl": "36-31"},
            {**row, "id": "6", "full_address": "25 Hunting St"}, {**row, "id": "7", "status": "Active"},
            {**row, "id": "8", "building_permit": "true"}, {**row, "id": "9", "permit_type": "Gas"},
            {**row, "id": "10", "issue_date": "2099-01-01"}, {**row, "id": "11"},
            {**row, "id": "11", "status": "Cancelled"},
        ])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await permits.cambridge_electrical_index(client, "21-23 Hunting St", "36-13")
        mismatch = await permits.cambridge_electrical_index(client, "21 Hunting St", "36-13")
    assert result["status"] == "found"
    assert result["entries"] == [{
        "id": "1155841", "address": "23 Hunting St", "issued_on": "2025-03-18",
        "applicant_trade_scope": "wire new single family home to code",
        "declared_electrical_estimate": 32000,
        "source_url": permits.CAMBRIDGE_ELECTRICAL_API + "?%24where=id%3D%271155841%27",
    }]
    assert mismatch["entries"] == []


@pytest.mark.anyio
async def test_somerville_occupancy_uses_two_exact_issued_dated_scopes_only():
    common = {"application_type": "Certificate of Occupancy", "status": "Issued",
              "application_address": "233 POWDER HOUSE BLVD, SOMERVILLE MASSACHUSETTS 02144",
              "parcel_number": "008-A-00045-000000"}
    older = {**common, "application_number": "CO23-000146", "issue_date": "2023-09-21",
             "project_description_or_business_name": "Certificate of Occupancy for existing 2 family"}
    newer = {**common, "application_number": "CO25-000179", "issue_date": "2026-04-27",
             "project_description_or_business_name": "Rehab a two family to a single family home"}
    sibling = {**newer, "application_number": "CO25-000180", "application_address": "233R POWDER HOUSE BLVD"}
    subsets = ([newer, older],
               [newer, older, sibling],
               [newer, {**older, "parcel_number": "008-A-00045-000001"}],
               [newer, {**older, "issue_date": newer["issue_date"]}],
               [newer, {**older, "status": "Approved"}],
               [newer, {**older, "project_description_or_business_name": "Certificate of Occupancy for existing 3 family"}],
               [older, {**newer, "project_description_or_business_name": "Temporary certificate. Rehab a two family to a single family home"}],
               [newer, older, {**older, "status": "Revoked"}],
               [newer, older, *[{} for _ in range(49)]])

    for i, records in enumerate(subsets):
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(200, json=records))) as client:
            report = await permits.somerville_occupancy_index(client, "233 Powder House Blvd", "8-A-45")
        if i == 0:
            assert report["reported_scope_change"] == {
                "basis": "dated_city_index_descriptions_only", "earlier_id": "CO23-000146",
                "later_id": "CO25-000179", "earlier_households_in_description": 2,
                "later_households_in_description": 1,
            }
            assert len(report["entries"]) == 2 and "legal_occupancy" not in report
        else:
            assert "reported_scope_change" not in report, i
