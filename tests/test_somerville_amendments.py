import httpx
import pytest

from research_pipeline import public_report
from somerville_amendments import CASES, lookup, parse_status


@pytest.fixture
def anyio_backend():
    return "asyncio"


def ledger(status, rows, file_number="26-1336"):
    actions = "".join(
        f'<tr class="rgRow"><td>{day}</td><td>1</td><td>{body}</td><td>{action}</td><td>Pass</td></tr>'
        for day, body, action in rows
    )
    return (f'<span id="test_lblFile2">{file_number}</span><span id="test_lblStatus2">{status}</span>'
            '<div>Enactment date: 11/24/2026</div>'
            f'<div id="test_pageHistory"><table>{actions}</table></div>').encode()


def test_tabled_not_enacted_even_if_date_header_is_populated():
    data = ledger("Tabled", [("11/24/2026", "City Council", "Laid on the table"),
                              ("11/19/2026", "Land Use Committee", "Recommended to be approved as amended")])
    got = parse_status(data, "26-1336")
    assert got["status"] == "Tabled by City Council" and got["last_action_date"] == "2026-11-24"


def test_separates_council_vote_from_mayoral_approval_and_rejects_wrong_file():
    rows = [("11/24/2026", "City Council", "Ordinance ordained")]
    assert parse_status(ledger("Approved, Awaiting Mayoral Review", rows), "26-1336")["status"].startswith("Council approved")
    assert parse_status(ledger("Ordained", rows), "26-1336")["status"] == "Procedural status requires review"
    rows.append(("11/27/2026", "City Council", "Mayoral Approval"))
    assert parse_status(ledger("Ordained", rows), "26-1336")["status"] == "Council and mayoral approval recorded"
    with pytest.raises(ValueError):
        parse_status(ledger("Ordained", rows), "26-1579")


@pytest.mark.anyio
async def test_partial_source_failure_does_not_discard_success():
    def handler(request):
        if request.url.params.get("ID") == "8203334":
            return httpx.Response(200, content=ledger("Tabled", [("11/24/2026", "City Council", "Laid on the table")]))
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await lookup(client)
    assert len(result["cases"]) == len(CASES)
    assert [row["status"] for row in result["cases"]].count("Official status unavailable") == len(CASES)-1
    assert not any("effective_date" in row for row in result["cases"])


def test_only_verified_mapped_somerville_nr_offers_amendment_check():
    report = {"municipality_match":{"municipality":"Somerville"},
              "verification":{"parcel":"Somerville municipal parcel GIS; not a legal survey"},
              "parcel":{"assessor_site_address":"9 GORHAM ST","parcel_number":"17-A-6"},
              "zoning":{"source_url":"https://example.gov","district":"NR",
                        "match_method":"At least 98% selected-parcel polygon coverage"}}
    projected = public_report(report)
    assert projected["municipal_amendments_available"]
    assert not projected["ready"]
    rule = projected["base_zoning_unit_rule"]
    assert rule["basis"] == "principal_building_type"
    assert rule["maximum_units_in_this_building_type"] == 3
    assert "dwelling_units_per_lot" not in rule
    dims = rule["dimensional_reference"]
    assert dims["basis"] == "adopted_ordinance_2023_23_baseline"
    assert dims["minimum_lot_width_no_driveway_or_side_or_rear_access_ft"] == 34
    assert dims["minimum_lot_width_front_driveway_ft"] == 36
    assert dims["max_stories"] == 3
    assert "minimum_lot_depth_ft" not in dims  # the adopted table strikes that row
    assert dims["source_url"].endswith("#page=21")
    assert dims["massing_url"].endswith("#page=22")
    assert "redevelopment" not in projected and "zoning_potential" not in projected
    report["zoning"]["district"] = "UR"
    assert "municipal_amendments_available" not in public_report(report)
    assert "base_zoning_unit_rule" not in public_report(report)


def test_generic_approved_requires_both_ordered_actions():
    rows = [("05/14/2026", "City Council", "Ordinance ordained")]
    assert parse_status(ledger("Approved", rows, "26-0204"), "26-0204")["status"] == "Procedural status requires review"
    premature = rows + [("05/13/2026", "City Council", "Mayoral Approval")]
    assert parse_status(ledger("Approved", premature, "26-0204"), "26-0204")["status"] == "Procedural status requires review"
    approved = rows + [("05/20/2026", "City Council", "Mayoral Approval")]
    assert parse_status(ledger("Approved", approved, "26-0204"), "26-0204")["status"] == "Council and mayoral approval recorded"


@pytest.mark.anyio
async def test_tracks_2023_baseline_separately_from_pending_elevation_change():
    actions = {
        "23-1198": ("Ordained", [
            ("11/21/2023", "City Council", "Ordinance ordained"),
            ("11/30/2023", "City Council", "Mayoral Approval"),
        ]),
        "26-1259": ("Approved, Awaiting Mayoral Review", [
            ("11/24/2026", "City Council", "Ordinance ordained"),
        ]),
    }
    number_by_id = {"6366045": "23-1198", "8203321": "26-1259"}

    def handler(request):
        assert request.url.host == "somervillema.legistar.com"
        number = number_by_id.get(request.url.params.get("ID"))
        if not number:
            return httpx.Response(404)
        return httpx.Response(200, content=ledger(*actions[number], file_number=number))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        report = await lookup(client)
    cases = {row["file_number"]: row for row in report["cases"]}
    baseline = cases["23-1198"]
    pending = cases["26-1259"]
    assert baseline["status"] == "Council and mayoral approval recorded"
    assert baseline["last_action_date"] == "2023-11-30"
    assert pending["status"] == "Council approved; mayoral review not confirmed"
    assert pending["last_action_date"] == "2026-11-24"
    assert "do not establish effective zoning or parcel rights" in report["notice"]
    assert not any("effective_date" in row for row in cases.values())


def test_dormer_scope_requires_adoption_and_the_exact_reviewed_attachment():
    from somerville_amendments import DORMER_TEXT

    votes = [("06/25/2026", "City Council", "Ordinance ordained"),
             ("06/29/2026", "City Council", "Mayoral Approval")]
    link = b'<a href="View.ashx?M=F&ID=15487493&GUID=B0CC163C-062E-4A93-AB6E-8D88005D84C3">Redline</a>'
    recorded = ledger("Ordained", votes, "26-0287")
    reviewed = parse_status(recorded + link, "26-0287")["reviewed_text"]
    assert reviewed["source_url"] == DORMER_TEXT
    assert "not permitted story counts" in reviewed["summary"]
    assert "backyard cottages" in reviewed["summary"]
    assert "reviewed_text" not in parse_status(recorded, "26-0287")
    assert "reviewed_text" not in parse_status(recorded + link.replace(b"15487493", b"15487494"), "26-0287")
    assert "reviewed_text" not in parse_status(
        ledger("Approved, Awaiting Mayoral Review", votes[:1], "26-0287") + link, "26-0287")


@pytest.mark.parametrize("case", ["confirmed", "council_only", "wrong_council_date", "different_attachment", "offsite"])
def test_ground_story_removal_needs_both_votes_and_exact_reviewed_redline(case):
    from somerville_amendments import GROUND_STORY_TEXT

    council = "11/25/2026" if case == "wrong_council_date" else "11/24/2026"
    votes = [(council, "City Council", "Ordinance ordained"),
             ("12/03/2026", "City Council", "Mayoral Approval")]
    url = GROUND_STORY_TEXT
    if case == "different_attachment":
        url = url.replace("16161916", "16161917")
    if case == "offsite":
        url = url.replace("somervillema.legistar.com", "example.org")
    status = "Approved"
    if case == "council_only":
        status, votes = "Approved, Awaiting Mayoral Review", votes[:1]
    parsed = parse_status(ledger(status, votes, "26-1259") + f'<a href="{url}">Redline</a>'.encode(), "26-1259")
    if case == "confirmed":
        assert parsed["reviewed_text"]["source_url"] == GROUND_STORY_TEXT + "#page=6"
        summary = parsed["reviewed_text"]["summary"]
        assert "two-foot minimum" in summary and "does not add units or stories" in summary
        assert "accessibility" in summary and "flood" in summary
    else:
        assert "reviewed_text" not in parsed
    assert "effective_date" not in parsed and "parcel_eligibility" not in parsed


def test_nr_base_adopted_redline_does_not_restore_deleted_neighbor_rule():
    from somerville import nr_base_unit_rule

    rule = nr_base_unit_rule()
    baseline = rule["building_placement_reference"]
    assert baseline["prior_triple_decker_neighbor_rule"] == "deleted_in_23_1198"
    assert baseline["source_url"].endswith("#page=3")
    assert baseline["principal_buildings_per_lot"] == baseline["accessory_buildings_per_lot"] == 1
    assert rule["maximum_units_in_this_building_type"] == 3
    assert "existing_units" not in rule and "eligible" not in baseline and "max_units_per_lot" not in baseline


def test_state_alteration_reference_updates_stale_zoning_link_without_parcel_eligibility():
    from somerville import nr_base_unit_rule

    reference = nr_base_unit_rule()["building_placement_reference"]
    rule = reference["state_alteration_reference"]
    assert rule == {
        "basis": "2026_chapter_137_section_43_reference_not_entitlement",
        "effective_date": "2026-07-01",
        "source_url": "https://www.mass.gov/info-details/mass-general-laws-c40a-ss-6",
        "enacted_text_url": "https://malegislature.gov/Budget/FY2027/FinalBudget",
    }
    assert reference["nonconforming_work_source_url"] == rule["source_url"]
    assert "eligible" not in rule and "maximum_units" not in rule
