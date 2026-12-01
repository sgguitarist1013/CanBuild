import httpx
import pytest

import somerville_decisions as s


def test_records_must_use_official_document_hosts_and_paths():
    assert s.decision_url("/sites/default/files/decision.pdf", s.CITY)
    assert s.decision_url("https://s3.amazonaws.com/somervillema-live/s3fs-public/2024-01/a b.pdf", s.CITY).endswith("a%20b.pdf")
    assert not s.decision_url("https://s3.amazonaws.com/someone-else/s3fs-public/decision.pdf", s.CITY)
    assert not s.decision_url("https://www.somervillema.gov/sites/default/files/%2e%2e/not-a-decision.pdf", s.CITY)
    assert not s.decision_url("https://www.somervillema.gov@elsewhere.test/sites/default/files/decision.pdf", s.CITY)


@pytest.mark.anyio
async def test_combines_exact_addresses_without_promoting_decision_to_occupancy(monkeypatch):
    monkeypatch.setattr(s, "_archive_cache", None)
    def row(n, st, case_id):
        return (f'<tr><td class="views-field-field-street-name">{st}</td>'
                f'<td class="views-field-field-street-number">{n}</td>'
                f'<td class="views-field-field-case-number">{case_id}</td>'
                '<td class="views-field-field-decision-file"><a href="/sites/default/files/decision.pdf">Decision</a></td></tr>')
    html = ('<div class="view-id-reports_and_decisions"><input name="combine" value="GORHAM">'
            '<input name="field_street_number_value" value="9"><table><tbody>'
            + row(9, "Gorham Street", "P&amp;Z 22-019") + row(90, "Gorham Street", "Bad 90")
            + row(9, "Gorham Pl", "Bad 9") + '</tbody></table></div>')
    archive = ('<title>Reports &amp; Decisions</title><table><thead><tr><th>Street</th><th>Number</th>'
               '<th>Case Number</th><th>First Hearing Date</th><th>Reports</th><th>Decisions</th></tr></thead>'
               '<tbody><tr><td>Gorham St</td><td>9</td><td>ZBA2008-01</td><td></td><td></td><td>'
               '<a href="/s3fs-public/Test%20Decision.pdf">Decision</a></td></tr></tbody></table>')
    def handler(request):
        if request.url.host == "www.somervillema.gov":
            assert request.url.params['combine'] == 'GORHAM'
            assert request.url.params['field_street_number_value'] == '9'
            return httpx.Response(200, text=html, headers={"content-type": "text/html"})
        return httpx.Response(200, text=archive, headers={"content-type": "text/html"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await s.lookup(client, "9 GORHAM ST, Somerville, MA")
    assert [r["case_id"] for r in result["cases"]] == ["P&Z 22-019", "ZBA2008-01"]
    assert [r["status"] for r in result["sources"]] == ["found", "found"]
    assert "not an occupancy certificate" in result["notice"]


@pytest.mark.anyio
async def test_different_search_filters_are_unavailable_not_no_matches(monkeypatch):
    monkeypatch.setattr(s, "_archive_cache", None)
    def handler(request):
        if request.url.host == "www.somervillema.gov":
            return httpx.Response(200, text='<div class="view-id-reports_and_decisions"></div>',
                                  headers={"content-type": "text/html"})
        return httpx.Response(503)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await s.lookup(client, "9 Gorham St")
    assert [r["status"] for r in result["sources"]] == ["unavailable", "unavailable"]
    assert not result["cases"]
