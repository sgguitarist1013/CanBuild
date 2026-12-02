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


_CERT_TEXT = """Certificate of Use and/or Occupancy
City of Somerville
CO23-000082
Issue Date: 07/07/2023
Map: 15        Block: E        Lot: 10
Address: 118 COLLEGE AVE        Owner: Not Published
Use: SEVEN (7) RESIDENTIAL DWELLING UNITS        Use Group: R-2 Residential
"""


def test_certificate_needs_explicit_count_and_exact_address_and_parcel():
    from parcel_engine import street_tokens
    subject = street_tokens("118 College Avenue")
    fields = s.certificate_fields(_CERT_TEXT, subject, "15-E-10")
    assert fields == {"certificate_id": "CO23-000082", "issued_on": "2023-07-07",
                      "residential_units_on_certificate": 7}
    assert s.certificate_fields(_CERT_TEXT, subject, "15-E-11") is None
    assert s.certificate_fields(_CERT_TEXT, street_tokens("124 College Avenue"), "15-E-10") is None
    assert s.certificate_fields(_CERT_TEXT.replace("SEVEN (7)", "SEVEN (8)"), subject, "15-E-10") is None
    assert s.certificate_fields(_CERT_TEXT.replace("07/07/2023", "07/07/2024"), subject, "15-E-10") is None
    assert s.certificate_fields(_CERT_TEXT.replace("DWELLING UNITS", "BEDROOMS"), subject, "15-E-10") is None
    assert s.certificate_fields(_CERT_TEXT + _CERT_TEXT, subject, "15-E-10") is None


@pytest.mark.anyio
async def test_extracted_fields_do_not_cross_parcel_identity_through_archive_cache(monkeypatch):
    from parcel_engine import street_tokens
    subject = street_tokens("118 College Avenue")
    url = "https://www.somervillema.gov/sites/default/files/test.pdf"
    case = {"address": "118 College Ave", "case_id": "ZP23-000032", "decision_urls": [],
            "certificate_documents": [{"source_url": url}]}

    async def current(*args):
        return [], False

    async def archive(*args):
        return [case], False

    async def read(client, doc, street, parcel):
        if fields := s.certificate_fields(_CERT_TEXT, street, parcel):
            doc.update(fields)

    monkeypatch.setattr(s, "current_lookup", current)
    monkeypatch.setattr(s, "archive_lookup", archive)
    monkeypatch.setattr(s, "add_certificate_fields", read)
    good = await s.lookup(None, "118 College Avenue", "15-E-10")
    bad = await s.lookup(None, "118 College Avenue", "15-E-11")
    assert good["cases"][0]["certificate_documents"][0]["residential_units_on_certificate"] == 7
    assert bad["cases"][0]["certificate_documents"] == [{"source_url": url}]
    assert not any("legal" in k or "approved" in k for k in good["cases"][0]["certificate_documents"][0])


@pytest.mark.anyio
async def test_city_outage_uses_fresh_exact_positive_links_only(tmp_path, monkeypatch):
    import json
    from datetime import date, timedelta
    from parcel_engine import street_tokens

    path = tmp_path / "cached-links.json"
    monkeypatch.setattr(s, "CERT_LINKS", path)
    url = "https://s3.amazonaws.com/somervillema-live/s3fs-public/test.pdf"
    data = {"source_url": s.CITY, "scope": "explicit_certificate_links_only",
            "captured_on": date.today().isoformat(), "cases": [
                {"address": "118 College Avenue", "case_id": "ZP23-000032", "decision_urls": [],
                 "certificate_documents": [{"source_url": url}]},
                {"address": "118 College Place", "case_id": "Bad 018", "decision_urls": [],
                 "certificate_documents": [{"source_url": url}]},
            ]}
    path.write_text(json.dumps(data))

    async def unavailable(*args):
        raise ValueError("source unavailable")

    async def empty(*args):
        return [], False

    async def read(client, doc, subject, parcel):
        if fields := s.certificate_fields(_CERT_TEXT, subject, parcel):
            doc.update(fields)

    monkeypatch.setattr(s, "current_lookup", unavailable)
    monkeypatch.setattr(s, "archive_lookup", empty)
    monkeypatch.setattr(s, "add_certificate_fields", read)
    positive = await s.lookup(None, "118 College Avenue", "15-E-10")
    assert positive["sources"][0]["status"] == "unavailable"
    assert positive["sources"][2]["captured_on"] == data["captured_on"]
    assert [c["case_id"] for c in positive["cases"]] == ["ZP23-000032"]
    assert positive["cases"][0]["certificate_documents"][0]["residential_units_on_certificate"] == 7
    negative = await s.lookup(None, "9 Gorham Street", "17-A-6")
    assert negative["sources"][0]["status"] == "unavailable"
    assert len(negative["sources"]) == 2 and not negative["cases"]
    bad_parcel = await s.lookup(None, "118 College Avenue", "15-E-11")
    assert bad_parcel["cases"][0]["certificate_documents"] == [{"source_url": url}]
    monkeypatch.setattr(s, "current_lookup", empty)
    live = await s.lookup(None, "118 College Avenue", "15-E-10")
    assert live["sources"][0]["status"] == "no_matches" and not live["cases"]
    tomorrow = date.today() + timedelta(days=s.CERT_LINKS_MAX_AGE_DAYS + 1)
    assert s.fallback_certificate_links(street_tokens("118 College Ave"), tomorrow) == (None, [])


@pytest.mark.anyio
async def test_legacy_outage_has_exact_dated_document_links_but_no_occupancy(monkeypatch):
    async def current(*args):
        return [], False

    async def offline(*args):
        raise httpx.ReadTimeout("City archive timed out")

    monkeypatch.setattr(s, "current_lookup", current)
    monkeypatch.setattr(s, "archive_lookup", offline)
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(404))) as client:
        positive = await s.lookup(client, "38 GORHAM STREET, Somerville, MA")
        for address in ("9 Gorham Street", "9R Gorham Street", "38 Gorham Place"):
            negative = await s.lookup(client, address)
            assert [x["status"] for x in negative["sources"]] == ["no_matches", "unavailable"]
            assert negative["cases"] == []
        monkeypatch.setattr(s, "archive_lookup", current)
        live = await s.lookup(client, "38 Gorham St")
        assert [x["status"] for x in live["sources"]] == ["no_matches", "no_matches"]
        assert live["cases"] == []

    assert [x["status"] for x in positive["sources"]] == ["no_matches", "unavailable", "found"]
    assert positive["sources"][-1]["captured_on"]
    assert positive["cases"] == [{
        "address": "38 Gorham St", "case_id": "ZBA2009-49", "source_url": s.ARCHIVE,
        "decision_urls": ["https://somervillema-live.s3.us-east-1.amazonaws.com/s3fs-public/"
                          "d6archive/sites/default/files/documents/old_rnd/GorhamSt%2038.pdf"],
        "certificate_documents": [],
    }]
