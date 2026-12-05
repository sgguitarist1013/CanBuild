import asyncio

import httpx
import pytest

from somerville_assessor import parse_card, retrieve_card


def section(n, living, occupancy, year, part=1):
    return f"""
    <div id="accordion"><fieldset><legend><span id="sec{n}_lblHeading">Building {n} : Section {part}</span></legend>
    <span id="sec{n}_lblBldArea">{living}</span><span id="sec{n}_lblYearBuilt">{year}</span>
    <table><tr><td>Occupancy</td><td>{occupancy}</td></tr></table>
    </fieldset></div>
    """


HEAD = """
<span id="MainContent_lblMblu">17/ A/ 6/ / </span>
<span id="MainContent_lblLocation">9 GORHAM ST</span>
"""
BODY = HEAD + section(1, "2,722", 2, 1910) + section(2, "1,141", 1, 1990)
ARGS = ("17-A-6", "9 Gorham Street, Somerville, MA", 3921)


def test_exact_property_card_reports_both_buildings_without_approval():
    result = parse_card(BODY, *ARGS)
    assert result["buildings"] == [
        {"number": 1, "living_sqft": 2722, "reported_occupancy": 2, "reported_year": 1910},
        {"number": 2, "living_sqft": 1141, "reported_occupancy": 1, "reported_year": 1990},
    ]
    assert result["source_url"].endswith("?pid=3921")
    assert "verified_existing_use" not in result


@pytest.mark.parametrize("html,address,parcel", [
    (BODY, "19 Gorham Street", "17-A-6"),
    (BODY, "9 Gorham Street", "17-A-60"),
    (BODY.replace("A/ 6/ /", "A/ 6/ 1/"), "9 Gorham Street", "17-A-6"),
    (HEAD + section(1, "2722", 2, 1910), "9 Gorham Street", "17-A-6"),
    (BODY + section(2, "300", 1, 1990, part=2), "9 Gorham Street", "17-A-6"),
])
def test_unmatched_incomplete_or_multisection_card_is_not_used(html, address, parcel):
    assert parse_card(html, parcel, address, 3921) is None


def test_card_uses_only_fixed_municipal_portal_and_rejects_redirect():
    def handler(request):
        assert request.url.host == "gis.vgsi.com"
        assert request.url.params["pid"] == "3921"
        return httpx.Response(302, headers={"location": "https://example.test/"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            assert await retrieve_card(client, *ARGS) is None
            assert await retrieve_card(client, *ARGS[:2], "3921?override=yes") is None

    asyncio.run(run())


def test_whole_property_rooms_require_each_building_to_report_an_exact_count():
    from somerville_assessor import comparison_profile

    def card_section(n, sf, occ, built, beds, baths):
        return section(n, sf, occ, built).replace("</table>", f"""
          <tr><td>Total Bedrooms:</td><td>{beds}</td></tr>
          <tr><td>Total Bthrms:</td><td>{baths}</td></tr>
          <tr><td>Total Half Baths:</td><td>0</td></tr>
          </table>""")

    first = card_section(1, "2722", 2, 1910, "5 Bedrooms", 2)
    second = card_section(2, "1141", 1, 1990, "1 Bedroom", 2)
    card = parse_card(HEAD + first + second, *ARGS)
    assert comparison_profile(card) == {"living_sqft": 3863, "reported_beds": 6,
                                       "reported_full_baths": 4, "reported_half_baths": 0}
    invalid = parse_card(HEAD + first + second.replace("1 Bedroom", "9+ Bedrooms"), *ARGS)
    assert len(invalid["buildings"]) == 2 and comparison_profile(invalid) is None
    assert comparison_profile(parse_card(BODY, *ARGS)) is None


TAX = """
<span id="MainContent_lblUseCode">1090</span>
<span id="MainContent_lblGenAssessment">$1,763,700</span>
<table id="MainContent_grdCurrentValueAsmt">
<tr><th>Valuation Year</th><th>Improvements</th><th>Land</th><th>Total</th></tr>
<tr><td>2026</td><td>$918,400</td><td>$845,300</td><td>$1,763,700</td></tr>
</table>
"""


def test_current_assessor_table_can_supply_same_year_historical_base_tax():
    from somerville_assessor import residential_tax_reference

    reference = residential_tax_reference(parse_card(BODY + TAX, *ARGS))
    assert reference["fiscal_year"] == 2026 and reference["historical"]
    assert reference["annual_base_tax_usd"] == 19365.43
    assert reference["monthly_equivalent_usd"] == 1613.79


@pytest.mark.parametrize("before,after", [
    ("2026", "2027"), ("1090", "3010"), ("$845,300", "$845,301"),
    ("lblGenAssessment", "fake"), ("Valuation Year", "Prior Year"),
])
def test_tax_reference_fails_closed_without_same_year_residential_assessment(before, after):
    from somerville_assessor import residential_tax_reference

    card = parse_card(BODY + TAX.replace(before, after), *ARGS)
    assert card["buildings"] and residential_tax_reference(card) is None
