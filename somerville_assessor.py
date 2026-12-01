"""Read-only municipal property card; descriptive data, never approved occupancy."""
import re

from bs4 import BeautifulSoup
import httpx

from parcel_engine import street_tokens

CARD = "https://gis.vgsi.com/somervillema/Parcel.aspx"
MAX_CARD_BYTES = 500_000


def card_url(pid):
    return f"{CARD}?pid={pid}" if type(pid) is int and 0 < pid <= 99_999_999 else None


def parse_card(html, parcel_number, address, pid):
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
        occupancy = [integer(cells[1]) for row in container.find_all("tr")
                     if len(cells := row.find_all("td", recursive=False)) == 2
                     and cells[0].get_text(strip=True) == "Occupancy"]
        if not area or len(occupancy) != 1 or not occupancy[0]:
            return None
        buildings.append({"number": int(match[1]), "living_sqft": area,
                          "reported_occupancy": occupancy[0], "reported_year": year})
    if not 1 < len(buildings) <= 12 or [b["number"] for b in buildings] != list(range(1, len(buildings) + 1)):
        return None
    return {"source_url": source, "parcel_number": parcel_number, "buildings": buildings}


async def retrieve_card(client, parcel_number, address, pid):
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
    return parse_card(bytes(raw), parcel_number, address, pid)
