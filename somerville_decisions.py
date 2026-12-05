"""Read the City's public Planning & Zoning decision indexes by exact address."""
import asyncio
from datetime import date, datetime
import gzip
from io import BytesIO
import json
from pathlib import Path
import re
from time import monotonic
from urllib.parse import unquote, urljoin, urlsplit

from bs4 import BeautifulSoup
import httpx
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from parcel_engine import street_tokens

CITY = "https://www.somervillema.gov/departments/ospcd/planning-and-zoning/reports-and-decisions"
ARCHIVE = "https://somervillema-live.s3.us-east-1.amazonaws.com/s3fs-public/d6archive/reports-decisions-2000-2016.html"
MAX_PAGES = 3
ARCHIVE_TTL = 86400
CERT_LINKS = Path(__file__).parent / "static_data" / "somerville_certificate_links.json"
CERT_LINKS_MAX_AGE_DAYS = 14
LEGACY_LINKS = Path(__file__).parent / "static_data" / "somerville_legacy_decision_links.json.gz"
LEGACY_LINKS_SCOPE = "archived_decision_links_only"
LEGACY_LINKS_MAX_BYTES = 550_000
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


def case(street, number, identifier, cell, base, attachments=None):
    address = f"{number} {street}"
    if not re.fullmatch(r"[A-Za-z0-9& /-]{3,40}", identifier) or not re.search(r"\d", identifier):
        return None
    urls = list(dict.fromkeys(
        src for a in cell.select("a[href]") if (src := decision_url(a["href"], base))
    )) if cell else []
    certificates = list(dict.fromkeys(
        src for a in attachments.select("a[href]")
        if re.fullmatch(r"certificate of (?:use and(?:/or)? )?occupancy", a.get_text(" ", strip=True), re.I)
        and (src := decision_url(a["href"], base))
    )) if attachments else []
    return {"address": address, "case_id": identifier, "decision_urls": urls[:4],
            "certificate_documents": [{"source_url": url} for url in certificates[:2]]}


def current_page(soup, query, subject):
    view = soup.select_one(".view-id-reports_and_decisions")
    if view is None:
        raise ValueError("City decision view not found")
    for field, value in query.items():
        control = view.select_one(f'input[name="{field}"]')
        if control is None or control.get("value", "") != value:
            raise ValueError("City decision search did not preserve filters")
    return current_rows(view, subject), bool(view.select_one('.pager__item--next, .pager-next, a[rel="next"]'))


def current_rows(view, subject=None):
    rows = []
    for tr in view.select("tbody tr"):
        street = tr.select_one(".views-field-field-street-name")
        number = tr.select_one(".views-field-field-street-number")
        identifier = tr.select_one(".views-field-field-case-number")
        if not street or not number or not identifier:
            continue
        st, n = (node.get_text(" ", strip=True) for node in (street, number))
        if subject is None or street_tokens(f"{n} {st}") == subject:
            row = case(st, n, identifier.get_text(" ", strip=True),
                       tr.select_one(".views-field-field-decision-file"), CITY,
                       tr.select_one(".views-field-field-attachments"))
            if row:
                rows.append(row)
    return rows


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
        if row := case(st, n, identifier, td[5], ARCHIVE, td[6] if len(td) > 6 else None):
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


_SMALL_NUMBERS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
                  "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
                  "eighteen", "nineteen", "twenty")


def certificate_fields(text, subject, parcel):
    """Only recognize explicit fields on the official, exact-identity form."""
    if (not re.search(r"(?im)^\s*certificate of use and/or occupancy\s*$", text)
            or not re.search(r"(?im)^\s*city of somerville\s*$", text)):
        return None
    identity = re.fullmatch(r"(\d{1,3})-([A-Z])-(\d{1,5})", (parcel or "").upper())
    map_rows = re.findall(r"\bMap:\s*(\d+)\s+Block:\s*([A-Z])\s+Lot:\s*(\d+)\b", text, re.I)
    if not identity or len(map_rows) != 1:
        return None
    def parcel_parts(parts):
        m, b, lot = parts
        return int(m), b.upper(), int(lot)
    if parcel_parts(identity.groups()) != parcel_parts(map_rows[0]):
        return None
    rows = [line.strip() for line in text.splitlines()]
    addresses = [re.split(r" {2,}", line[9:].strip(), maxsplit=1)[0]
                 for line in rows if line.lower().startswith("address: ")]
    identifiers = [line for line in rows if re.fullmatch(r"CO[0-9]{2}-[0-9]{4,9}", line)]
    days = re.findall(r"(?im)^ *Issue Date: *(\d{2}/\d{2}/\d{4}) *$", text)
    uses = [re.split(r" {2,}", line[5:].strip(), maxsplit=1)[0]
            for line in rows if line.lower().startswith("use: ")]
    if any(len(group) != 1 for group in (addresses, identifiers, days, uses)) or street_tokens(addresses[0]) != subject:
        return None
    units = re.fullmatch(r"(?:(?P<word>[A-Z]+) +\((?P<paired>\d{1,3})\)|(?P<plain>\d{1,3})) "
                         r"RESIDENTIAL DWELLING UNITS?", uses[0], re.I)
    if not units:
        return None
    count = int(units["paired"] or units["plain"])
    if not count or (units["word"] and (
            count >= len(_SMALL_NUMBERS) or units["word"].casefold() != _SMALL_NUMBERS[count])):
        return None
    try:
        issued = datetime.strptime(days[0], "%m/%d/%Y").date()
    except ValueError:
        return None
    if issued.year < 2014 or issued > date.today() or identifiers[0][2:4] != str(issued.year)[-2:]:
        return None
    return {"certificate_id": identifiers[0], "issued_on": issued.isoformat(), "residential_units_on_certificate": count}


async def add_certificate_fields(client, doc, subject, parcel):
    url = doc["source_url"]
    try:
        async with client.stream("GET", url, follow_redirects=False,
                                 timeout=httpx.Timeout(5, connect=3)) as response:
            response.raise_for_status()
            if "application/pdf" not in response.headers.get("content-type", "").lower():
                return
            raw = bytearray()
            async for chunk in response.aiter_bytes():
                raw.extend(chunk)
                if len(raw) > 600_000:
                    return
        if not raw.startswith(b"%PDF-"):
            return
        pdf = PdfReader(BytesIO(raw), strict=True)
        if pdf.is_encrypted or len(pdf.pages) != 1:
            return
        text = pdf.pages[0].extract_text(extraction_mode="layout")
        if fields := certificate_fields(text, subject, parcel):
            doc.update(fields)
    except (httpx.HTTPError, PdfReadError, ValueError, TypeError, KeyError, OverflowError, RecursionError, OSError):
        return


def fallback_certificate_links(subject, today=None):
    """A small positive-only snapshot; absence is not evidence about an address."""
    today = today or date.today()
    try:
        with CERT_LINKS.open(encoding="utf-8") as fh:
            data = json.loads(fh.read(128_000))
        captured = date.fromisoformat(data["captured_on"])
        rows = data["cases"]
        if (data["source_url"] != CITY or data["scope"] != "explicit_certificate_links_only"
                or not isinstance(rows, list) or not 0 <= (today - captured).days <= CERT_LINKS_MAX_AGE_DAYS):
            return None, []
        matches = []
        for row in rows:
            address, identifier = row["address"], row["case_id"]
            if (not isinstance(address, str) or street_tokens(address) != subject
                    or not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9& /-]{3,40}", identifier)):
                continue
            certificates = list(dict.fromkeys(
                url for doc in row["certificate_documents"] if (url := decision_url(doc["source_url"], CITY))
            ))[:2]
            if certificates:
                matches.append({"address": address, "case_id": identifier,
                                "certificate_documents": [{"source_url": u} for u in certificates],
                                "decision_urls": [u for x in row["decision_urls"] if (u := decision_url(x, CITY))][:4]})
        return captured.isoformat(), matches
    except (OSError, TypeError, ValueError, KeyError, AttributeError):
        return None, []


def fallback_legacy_links(subject):
    """Return dated exact-address links only; never infer absence or occupancy."""
    try:
        with gzip.open(LEGACY_LINKS, "rb") as fh:
            raw = fh.read(LEGACY_LINKS_MAX_BYTES + 1)
        if len(raw) > LEGACY_LINKS_MAX_BYTES:
            return None, []
        data = json.loads(raw)
        captured = date.fromisoformat(data["captured_on"])
        if (data["source_url"] != ARCHIVE or data["scope"] != LEGACY_LINKS_SCOPE
                or captured > date.today()):
            return None, []
        rows = data["addresses"].get(" ".join(subject), [])
        matches = []
        for address, identifier, links in rows[:8]:
            if street_tokens(address) != subject or not re.fullmatch(r"[A-Za-z0-9& /-]{3,40}", identifier):
                continue
            urls = list(dict.fromkeys(url for link in links if (url := decision_url(link, ARCHIVE))))[:4]
            if urls:
                matches.append({"address": address, "case_id": identifier,
                                "decision_urls": urls, "certificate_documents": []})
        return captured.isoformat(), matches
    except (OSError, EOFError, TypeError, ValueError, KeyError, AttributeError):
        return None, []


async def lookup(client, address, parcel=None):
    subject = street_tokens(address.split(",", 1)[0])
    if len(subject) < 2 or not re.fullmatch(r"[0-9]+[A-Z]?(?:-[0-9]+[A-Z]?)?", subject[0]):
        return {"sources": [], "cases": []}
    results = await asyncio.gather(current_lookup(client, subject), archive_lookup(client, subject),
                                   return_exceptions=True)
    sources, cases = [], {}
    lookups = [(results[0], "City zoning decision index", CITY, None),
               (results[1], "City legacy zoning archive", ARCHIVE, None)]
    if isinstance(results[0], Exception):
        captured, matches = fallback_certificate_links(subject)
        if matches:
            lookups.append(((matches, False), "City certificate links (dated fallback)", CITY, captured))
    if isinstance(results[1], Exception):
        captured, matches = fallback_legacy_links(subject)
        if matches:
            lookups.append(((matches, False), "Archived decision links (dated fallback)", ARCHIVE, captured))
    for result, name, url, captured in lookups:
        if isinstance(result, Exception):
            status = "unavailable"
        else:
            rows, truncated = result
            status = "limited" if truncated else "found" if rows else "no_matches"
            for row in rows:
                if len(cases) >= 8 and row["case_id"] not in cases:
                    status = "limited"
                    continue
                existing = cases.setdefault(row["case_id"], {**row, "source_url": url,
                                                            "certificate_documents": []})
                existing["decision_urls"] = list(dict.fromkeys(existing["decision_urls"] + row["decision_urls"]))[:4]
                known = {doc["source_url"] for doc in existing["certificate_documents"]}
                # Never put extracted document fields back into the address-only archive cache.
                existing["certificate_documents"].extend(dict(doc) for doc in row["certificate_documents"]
                                                         if doc["source_url"] not in known)
                existing["certificate_documents"] = existing["certificate_documents"][:2]
        source = {"name": name, "status": status, "source_url": url}
        if captured:
            source["captured_on"] = captured
        sources.append(source)
    if re.fullmatch(r"\d{1,3}-[A-Z]-\d{1,5}", (parcel or "").upper()):
        docs = [doc for row in cases.values() for doc in row["certificate_documents"]]
        await asyncio.gather(*(add_certificate_fields(client, doc, subject, parcel) for doc in docs[:2]),
                             return_exceptions=True)
    return {"sources": sources, "cases": list(cases.values()),
            "notice": "Exact civic address matches only. A posted zoning decision is not an occupancy certificate, and the indexes do not contain the complete building file."}
