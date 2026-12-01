"""Read the City's public Planning & Zoning decision indexes by exact address."""
import asyncio
import re
from time import monotonic
from urllib.parse import unquote, urljoin, urlsplit

from bs4 import BeautifulSoup
import httpx

from parcel_engine import street_tokens

CITY = "https://www.somervillema.gov/departments/ospcd/planning-and-zoning/reports-and-decisions"
ARCHIVE = "https://somervillema-live.s3.us-east-1.amazonaws.com/s3fs-public/d6archive/reports-decisions-2000-2016.html"
MAX_PAGES = 3
ARCHIVE_TTL = 86400
_archive_cache = None


async def document(client, url, cap, params=None):
    async with client.stream("GET", url, params=params, follow_redirects=False,
                             timeout=httpx.Timeout(6, connect=3)) as response:
        response.raise_for_status()
        if "text/html" not in response.headers.get("content-type", "").lower():
            raise ValueError("Unexpected City decision index format")
        data = bytearray()
        async for chunk in response.aiter_bytes():
            data.extend(chunk)
            if len(data) > cap:
                raise ValueError("City decision index exceeds size limit")
        return BeautifulSoup(bytes(data), "html.parser")


def decision_url(href, base):
    if not href or len(href) > 1000 or any(ord(c) < 32 for c in href):
        return None
    try:
        url = urlsplit(urljoin(base, href))
        path = unquote(url.path)
        if (url.scheme != "https" or url.query or url.fragment or "%" in path
                or "\\" in path or any(ord(c) < 32 for c in path)
                or set(path.split("/")) & {".", ".."} or not path.lower().endswith(".pdf")):
            return None
        if url.netloc == "s3.amazonaws.com" and path.startswith("/somervillema-live/s3fs-public/"):
            return url.geturl().replace(" ", "%20")
        if url.netloc == "somervillema-live.s3.us-east-1.amazonaws.com" and path.startswith("/s3fs-public/"):
            return url.geturl().replace(" ", "%20")
        if url.netloc == "www.somervillema.gov" and path.startswith("/sites/default/files/"):
            return url.geturl().replace(" ", "%20")
    except ValueError:
        pass
    return None


def case(street, number, identifier, cell, base):
    address = f"{number} {street}"
    if not re.fullmatch(r"[A-Za-z0-9& /-]{3,40}", identifier) or not re.search(r"\d", identifier):
        return None
    urls = list(dict.fromkeys(
        src for a in cell.select("a[href]") if (src := decision_url(a["href"], base))
    )) if cell else []
    return {"address": address, "case_id": identifier, "decision_urls": urls[:4]}


def current_page(soup, query, subject):
    view = soup.select_one(".view-id-reports_and_decisions")
    if view is None:
        raise ValueError("City decision view not found")
    for field, value in query.items():
        control = view.select_one(f'input[name="{field}"]')
        if control is None or control.get("value", "") != value:
            raise ValueError("City decision search did not preserve filters")
    rows = []
    for tr in view.select("tbody tr"):
        street = tr.select_one(".views-field-field-street-name")
        number = tr.select_one(".views-field-field-street-number")
        identifier = tr.select_one(".views-field-field-case-number")
        if not street or not number or not identifier:
            continue
        st, n = (node.get_text(" ", strip=True) for node in (street, number))
        if street_tokens(f"{n} {st}") == subject:
            row = case(st, n, identifier.get_text(" ", strip=True),
                       tr.select_one(".views-field-field-decision-file"), CITY)
            if row:
                rows.append(row)
    return rows, bool(view.select_one('.pager__item--next, .pager-next, a[rel="next"]'))


async def current_lookup(client, subject):
    # Use the site's public filters, then independently match the full civic
    # address. The server's Number filter is substring-based (9 can return 199).
    q = {"combine": " ".join(subject[1:-1] if len(subject) > 2 else subject[1:]),
         "field_street_number_value": subject[0]}
    results = []
    more = False
    for page in range(MAX_PAGES):
        html = await document(client, CITY, 600_000, {**q, **({"page": page} if page else {})})
        found, more = current_page(html, q, subject)
        results.extend(found)
        if not more:
            break
    return results, more


def parse_archive(soup):
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    table = soup.select_one("table")
    headers = [th.get_text(" ", strip=True) for th in table.select("thead th")] if table else []
    if ("Decisions" not in title or headers[:6] !=
            ["Street", "Number", "Case Number", "First Hearing Date", "Reports", "Decisions"]):
        raise ValueError("Legacy archive identity not verified")
    found = {}
    for tr in table.select("tbody tr"):
        td = tr.find_all("td", recursive=False)
        if len(td) < 6:
            continue
        st, n, identifier = (x.get_text(" ", strip=True) for x in td[:3])
        if row := case(st, n, identifier, td[5], ARCHIVE):
            found.setdefault(tuple(street_tokens(row["address"])), []).append(row)
    if not found:
        raise ValueError("Legacy archive does not contain recognizable cases")
    return found


async def archive_lookup(client, subject):
    global _archive_cache
    if not _archive_cache or monotonic() >= _archive_cache[0]:
        index = parse_archive(await document(client, ARCHIVE, 2_000_000))
        _archive_cache = (monotonic() + ARCHIVE_TTL, index)
    return _archive_cache[1].get(tuple(subject), []), False


async def lookup(client, address):
    subject = street_tokens(address.split(",", 1)[0])
    if len(subject) < 2 or not re.fullmatch(r"[0-9]+[A-Z]?(?:-[0-9]+[A-Z]?)?", subject[0]):
        return {"sources": [], "cases": []}
    results = await asyncio.gather(current_lookup(client, subject), archive_lookup(client, subject),
                                   return_exceptions=True)
    sources, cases = [], {}
    for result, name, url in zip(results, ("City zoning decision index", "City legacy zoning archive"), (CITY, ARCHIVE)):
        if isinstance(result, Exception):
            status = "unavailable"
        else:
            rows, truncated = result
            status = "limited" if truncated else "found" if rows else "no_matches"
            for row in rows:
                if len(cases) >= 8 and row["case_id"] not in cases:
                    status = "limited"
                    continue
                existing = cases.setdefault(row["case_id"], {**row, "source_url": url})
                existing["decision_urls"] = list(dict.fromkeys(existing["decision_urls"] + row["decision_urls"]))[:4]
        sources.append({"name": name, "status": status, "source_url": url})
    return {"sources": sources, "cases": list(cases.values()),
            "notice": "Exact civic address matches only. A posted zoning decision is not an occupancy certificate, and the indexes do not contain the complete building file."}
