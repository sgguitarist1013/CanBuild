"""Refresh the bounded, public, source-linked fallback for Somerville certificate links."""
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from somerville_decisions import CITY, current_rows, document  # noqa: E402

OUTPUT = ROOT / "static_data" / "somerville_certificate_links.json"
USER_AGENT = "PlotDocketPublicRecords/1.0"
LIMIT = 55


async def refresh():
    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, follow_redirects=False) as client:
        robots = await client.get("https://www.somervillema.gov/robots.txt", timeout=8)
        robots.raise_for_status()
        policy = RobotFileParser()
        policy.parse(robots.text.splitlines())
        if not policy.can_fetch(USER_AGENT, CITY):
            raise ValueError("City does not allow this index to be crawled")
        found = {}
        for page in range(LIMIT):
            soup = await document(client, CITY, 600_000, {"page": str(page)} if page else None)
            view = soup.select_one(".view-id-reports_and_decisions")
            if view is None or not view.select_one(".views-field-field-case-number"):
                raise ValueError("City index body not validated; prior snapshot retained")
            for row in current_rows(view):
                if row["certificate_documents"]:
                    found[(row["address"], row["case_id"])] = row
            nxt = view.select_one('a[rel="next"]')
            if not nxt:
                break
            if urlsplit(nxt.get("href") or "").query != f"page={page + 1}":
                raise ValueError("Unexpected City pager; prior snapshot retained")
            await asyncio.sleep(max(0.75, policy.crawl_delay(USER_AGENT) or policy.crawl_delay("*") or 0))
        else:
            raise ValueError("City index exceeds page limit; prior snapshot retained")
    if not found:
        raise ValueError("No certificate attachments; prior snapshot retained")
    data = {"source_url": CITY, "captured_on": datetime.now(timezone.utc).date().isoformat(),
            "scope": "explicit_certificate_links_only", "cases": list(found.values())}
    OUTPUT.parent.mkdir(exist_ok=True)
    temp = OUTPUT.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    temp.replace(OUTPUT)
    print(f"Captured {len(found)} certificate-link cases from {page + 1} public pages")


if __name__ == "__main__":
    asyncio.run(refresh())
