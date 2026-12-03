"""Read-only municipal property card; descriptive data, never approved occupancy."""
import re
from decimal import Decimal, ROUND_HALF_UP

from bs4 import BeautifulSoup
import httpx

from parcel_engine import street_tokens

CARD = "https://gis.vgsi.com/somervillema/Parcel.aspx"
MAX_CARD_BYTES = 500_000
FY26_RESIDENTIAL_RATE = Decimal("10.98")
FY26_RATE_SOURCE = (
    "https://somervillema.legistar.com/View.ashx?"
    "GUID=88B3925A-C8DE-4E42-B3E5-887238406CB5&ID=16131795&M=F#page=13"
)


def card_url(pid):
    return f"{CARD}?pid={pid}" if type(pid) is int and 0 < pid <= 99_999_999 else None


def parse_card(html, parcel_number, address, pid, *, allow_single=False):
    source = card_url(pid)
    if not source:
        return None
    soup = BeautifulSoup(html, "html.parser")
    parcel_node = soup.find(id="MainContent_lblMblu")
    address_node = soup.find(id="MainContent_lblLocation")
    if not parcel_node or not address_node:
        return None
    mblu = [s.strip().upper() for s in parcel_node.get_text().split("/")]
    if (len(mblu) < 3 or any(mblu[3:]) or "-".join(mblu[:3]) != parcel_number
            or street_tokens(address_node.get_text()) != street_tokens(str(address or "").split(",", 1)[0])):
        return None
    buildings = []
    for heading in soup.select("[id='accordion'] legend span[id$='_lblHeading']"):
        match = re.fullmatch(r"Building\s+([1-9]\d*)\s*:\s*Section\s+1", heading.get_text(strip=True))
        container = heading.find_parent("fieldset")
        if not match or not container:
            # Multi-section building cards need separate review to avoid double counting.
            return None
        def integer(node):
            value = node.get_text(strip=True).replace(",", "") if node else ""
            return int(value) if re.fullmatch(r"[0-9]{1,7}", value) and int(value) > 0 else None
        area = integer(container.select_one("span[id$='_lblBldArea']"))
        year = integer(container.select_one("span[id$='_lblYearBuilt']"))
        reported = {}
        for row in container.find_all("tr"):
            cells = row.find_all("td", recursive=False)
            if len(cells) == 2:
                field = cells[0].get_text(strip=True)
                reported.setdefault(field, []).append(cells[1].get_text(strip=True))

        def count(field, suffix=""):
            values = reported.get(field, [])
            if len(values) != 1:
                return None
            raw = re.fullmatch(r"([0-9]{1,2})" + suffix, values[0])
            return int(raw[1]) if raw else None

        occupancy = count("Occupancy")
        if not area or not occupancy:
            return None
        building = {"number": int(match[1]), "living_sqft": area,
                    "reported_occupancy": occupancy, "reported_year": year}
        # Room counts are descriptive and optional. Reject top-coded values
        # (e.g. "9+ Bedrooms") rather than presenting them as exact counts.
        for key, field, suffix in (
            ("reported_beds", "Total Bedrooms:", r" Bedrooms?"),
            ("reported_full_baths", "Total Bthrms:", ""),
            ("reported_half_baths", "Total Half Baths:", ""),
        ):
            value = count(field, suffix)
            if value is not None:
                building[key] = value
        buildings.append(building)
    if not (1 if allow_single else 2) <= len(buildings) <= 12 or [b["number"] for b in buildings] != list(range(1, len(buildings) + 1)):
        return None
    result = {"source_url": source, "parcel_number": parcel_number, "buildings": buildings}
    assessment = _residential_assessment(soup)
    if assessment:
        result["current_residential_assessment"] = assessment
    return result


def _residential_assessment(soup):
    # The assessor class, not the mapped zoning or number of dwelling units,
    # selects the rate. Only confirmed whole-parcel multi-house class here.
    uses = soup.select("[id='MainContent_lblUseCode']")
    values = soup.select("[id='MainContent_lblGenAssessment']")
    if len(uses) != 1 or uses[0].get_text(strip=True) != "1090" or len(values) != 1:
        return None
    rows = soup.select("[id='MainContent_grdCurrentValueAsmt'] tr")
    if len(rows) != 2 or [c.get_text(strip=True) for c in rows[0].find_all("th")] != [
            "Valuation Year", "Improvements", "Land", "Total"]:
        return None
    cells = [c.get_text(strip=True) for c in rows[1].find_all("td", recursive=False)]
    if len(cells) != 4 or not re.fullmatch(r"20[0-9]{2}", cells[0]) or cells[3] != values[0].get_text(strip=True):
        return None

    def dollars(value):
        if not re.fullmatch(r"\$(?:0|[1-9]\d{0,2}(?:,\d{3}){0,2})", value, re.ASCII):
            return None
        return int(value[1:].replace(",", ""))

    improvements, land, total = map(dollars, cells[1:])
    if None in (improvements, land, total) or total <= 0 or improvements + land != total:
        return None
    return {"fiscal_year": int(cells[0]), "assessed_value_usd": total}


def residential_tax_reference(card):
    """Tax-only FY26 benchmark. Never carry a proposed FY27 rate across years."""
    assessed = card.get("current_residential_assessment") or {}
    value = assessed.get("assessed_value_usd")
    if assessed.get("fiscal_year") != 2026 or type(value) is not int or not 0 < value < 100_000_000:
        return None
    annual = Decimal(value) * FY26_RESIDENTIAL_RATE / 1000

    def usd(amount):
        return float(amount.quantize(Decimal(".01"), rounding=ROUND_HALF_UP))

    return {"fiscal_year": 2026, "assessed_value_usd": value,
            "rate_per_thousand_usd": float(FY26_RESIDENTIAL_RATE),
            "annual_base_tax_usd": usd(annual), "monthly_equivalent_usd": usd(annual / 12),
            "assessment_source_url": card["source_url"], "rate_source_url": FY26_RATE_SOURCE,
            "historical": True}



async def retrieve_card(client, parcel_number, address, pid, *, allow_single=False):
    source = card_url(pid)
    if not source:
        return None
    async with client.stream("GET", source, timeout=httpx.Timeout(6, connect=3), follow_redirects=False) as response:
        if response.status_code != 200 or "text/html" not in response.headers.get("content-type", "").lower():
            return None
        raw = bytearray()
        async for chunk in response.aiter_bytes():
            raw.extend(chunk)
            if len(raw) > MAX_CARD_BYTES:
                return None
    return parse_card(bytes(raw), parcel_number, address, pid, allow_single=allow_single)



def comparison_profile(card):
    """Whole-property descriptive profile only if every building reports each input."""
    buildings = (card or {}).get("buildings") or []
    fields = ("living_sqft", "reported_beds", "reported_full_baths", "reported_half_baths")
    if not buildings or any(type(b.get(field)) is not int or b[field] < 0
                            for b in buildings for field in fields):
        return None
    return {field: sum(b[field] for b in buildings) for field in fields}
