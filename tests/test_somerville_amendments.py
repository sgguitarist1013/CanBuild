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
    assert public_report(report)["municipal_amendments_available"]
    assert not public_report(report)["ready"]
    report["zoning"]["district"] = "UR"
    assert "municipal_amendments_available" not in public_report(report)


def test_generic_approved_requires_both_ordered_actions():
    rows = [("05/14/2026", "City Council", "Ordinance ordained")]
    assert parse_status(ledger("Approved", rows, "26-0204"), "26-0204")["status"] == "Procedural status requires review"
    premature = rows + [("05/13/2026", "City Council", "Mayoral Approval")]
    assert parse_status(ledger("Approved", premature, "26-0204"), "26-0204")["status"] == "Procedural status requires review"
    approved = rows + [("05/20/2026", "City Council", "Mayoral Approval")]
    assert parse_status(ledger("Approved", approved, "26-0204"), "26-0204")["status"] == "Council and mayoral approval recorded"
