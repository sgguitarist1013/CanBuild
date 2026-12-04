"""Live procedural evidence for selected Somerville Neighborhood Residence files."""
import asyncio
from datetime import datetime
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup
import httpx

BASE = "https://somervillema.legistar.com/LegislationDetail.aspx"
APPROVAL_RECORDED = "Council and mayoral approval recorded"
DORMER_TEXT = (
    "https://somervillema.legistar.com/View.ashx"
    "?M=F&ID=15487493&GUID=B0CC163C-062E-4A93-AB6E-8D88005D84C3"
)
GROUND_STORY_TEXT = (
    "https://somervillema.legistar.com/View.ashx"
    "?GUID=C473396B-9F72-400E-B872-748EE382BDD8&ID=16161916&M=F"
)
STATE_ADU = "https://www.mass.gov/regulations/760-CMR-7100-protected-use-accessory-dwelling-units"
CASES = (
    ("23-1198", "2023 house and triple-decker standards; specified lot-depth, unit-count and benefit requirements", "EA73CB27-5E5D-41C9-B862-53E1E2FA3F43", 6366045),
    ("26-0204", "Affordable Housing Overlay amendment (mid-rise standards)", "A062D641-4702-434B-9AFC-B00169E9E478", 7927982),
    ("26-0287", "Dormers and building components", "E3F222E6-F150-46A6-891A-4A037E048555", 7928004),
    ("26-1259", "Ground-story elevation requirements", "D494A63F-C86E-4366-8CF8-8D260B88F26C", 8203321),
    ("26-1336", "Local protected accessory dwelling unit amendment", "BDA4EB37-6E30-4D74-8E67-D22F87187690", 8203334),
    ("26-1337", "Principal entrance standards", "83ECCEC9-20F6-4498-A7A4-1ED17C1D085D", 8203335),
    ("26-1526", "Accessory structure standards", "56F0476C-2D7A-448B-AB92-41E5C7BA315E", 8294744),
    ("26-1579", "Proposed upzoning overlay", "8AB421F7-BB3C-47B1-9851-35BB0CBC23D0", 8297380),
)


def parse_status(content, file_number):
    """Read verified action rows, never the generic 'Enactment date' field."""
    soup = BeautifulSoup(content, "html.parser")
    identity = soup.select_one('[id$="_lblFile2"]')
    status = soup.select_one('[id$="_lblStatus2"]')
    if not identity or identity.get_text(strip=True) != file_number or not status:
        raise ValueError("Legislation file identity not verified")
    header = status.get_text(" ", strip=True)
    # The history grid emits action rows in two alternating styles.
    actions = []
    for row in soup.select('[id$="_pageHistory"] tr.rgRow, [id$="_pageHistory"] tr.rgAltRow'):
        kind = row.find_all("td", recursive=False)
        if len(kind) < 5:
            continue
        fields = [cell.get_text(" ", strip=True) for cell in kind[:5]]
        try:
            day = datetime.strptime(fields[0], "%m/%d/%Y").date()
        except ValueError:
            continue
        if fields[2] not in {"City Council", "Land Use Committee"} or not fields[3]:
            continue
        actions.append((day, *fields[2:]))
    if not actions:
        raise ValueError("No validated legislative history")
    latest_day, body, action, result = max(actions, key=lambda row: row[0])
    council_dates = [d for d, b, a, r in actions
                     if a == "Ordinance ordained" and b == "City Council" and r == "Pass"]
    mayor_dates = [d for d, b, a, _ in actions if a == "Mayoral Approval" and b == "City Council"]
    mayor = bool(mayor_dates)
    if header in {"Ordained", "Approved"} and council_dates and mayor_dates and max(mayor_dates) >= max(council_dates):
        state = APPROVAL_RECORDED
    elif header == "Tabled" and any(a == "Laid on the table" and b == "City Council"
                                    for _, b, a, _ in actions):
        state = "Tabled by City Council"
    elif header == "Approved, Awaiting Mayoral Review" and council_dates and not mayor:
        state = "Council approved; mayoral review not confirmed"
    elif header == "Referred for Recommendation" and action == "Referred for recommendation":
        state = "Referred; no adoption verified"
    else:
        state = "Procedural status requires review"
    result = {"status": state, "last_action": action, "last_action_date": latest_day.isoformat(), "body": body}
    if (file_number == "26-0287" and state == APPROVAL_RECORDED
            and result["last_action_date"] == "2026-06-29" and action == "Mayoral Approval"
            and _has_reviewed_attachment(soup, DORMER_TEXT)):
        result["reviewed_text"] = {
            "source_url": DORMER_TEXT,
            "summary": (
                "The adopted redline changes dormer components, not permitted story counts. "
                "Its Neighborhood Residence table bars gable and shed dormers on detached "
                "triple-deckers and backyard cottages. Other building types have separate limits."
            ),
        }
    if (file_number == "26-1259" and state == APPROVAL_RECORDED and action == "Mayoral Approval"
            and result["last_action_date"] == "2026-12-03"
            and max(council_dates) == datetime(2026, 11, 24).date()
            and _has_reviewed_attachment(soup, GROUND_STORY_TEXT)):
        result["reviewed_text"] = {
            "source_url": GROUND_STORY_TEXT + "#page=6",
            "summary": (
                "The approved redline removes the former two-foot minimum ground-story elevation "
                "for detached triple-deckers and the associated Neighborhood Residence privacy "
                "guideline about raising the ground floor. It does not add units or stories. "
                "It does not determine a permitted floor height or remove flood, accessibility, "
                "building-code or project-specific conditions."
            ),
        }
    return result


def _has_reviewed_attachment(soup, source):
    expected = urlsplit(source)
    query = parse_qs(expected.query)
    for anchor in soup.select("a[href]"):
        href = anchor["href"]
        if query["ID"][0] not in href:
            continue
        try:
            linked = urlsplit(href)
        except ValueError:
            continue
        if (not linked.netloc or (linked.scheme == "https" and linked.netloc == expected.netloc)):
            if (linked.path in {"View.ashx", "/View.ashx"}
                    and parse_qs(linked.query) == query):
                return True
    return False


async def _lookup(client, case):
    number, subject, guid, matter = case
    url = f"{BASE}?GUID={guid}&ID={matter}"
    row = {"file_number": number, "subject": subject, "source_url": url}
    try:
        async with client.stream("GET", url, timeout=httpx.Timeout(10, connect=6), follow_redirects=False) as response:
            response.raise_for_status()
            data = bytearray()
            async for chunk in response.aiter_bytes():
                data.extend(chunk)
                if len(data) > 500_000:
                    raise ValueError("Legislation page exceeds limit")
        return {**row, **parse_status(bytes(data), number)}
    except (httpx.HTTPError, ValueError):
        return {**row, "status": "Official status unavailable"}


async def lookup(client):
    cases = await asyncio.gather(*(_lookup(client, case) for case in CASES))
    return {"cases": cases, "state_adu_url": STATE_ADU,
            "notice": "Selected city files only. Actions do not establish effective zoning or parcel rights. Review the ordinance, effective dates, overlays and state law separately."}
