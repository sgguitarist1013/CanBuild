"""Refresh positive links from Somerville's public historical decisions index."""
import asyncio
from datetime import date
import gzip
import json
from pathlib import Path
import sys

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from somerville_decisions import (ARCHIVE, LEGACY_LINKS, LEGACY_LINKS_MAX_BYTES,
                                 LEGACY_LINKS_SCOPE, document, parse_archive)


async def refresh():
    async with httpx.AsyncClient() as client:
        index = parse_archive(await document(client, ARCHIVE, 2_000_000))
    addresses = {}
    for subject, rows in sorted(index.items()):
        if not subject or not subject[0][:1].isascii() or not subject[0][:1].isdigit():
            continue
        links = [[row["address"], row["case_id"], row["decision_urls"]]
                 for row in rows if row["decision_urls"]]
        if links:
            addresses[" ".join(subject)] = links
    if len(addresses) < 500:
        raise SystemExit("Unexpectedly small archive; preserved previous snapshot")
    raw = json.dumps({"source_url": ARCHIVE, "scope": LEGACY_LINKS_SCOPE,
                      "captured_on": date.today().isoformat(),
                      "addresses": addresses}, separators=(",", ":"), ensure_ascii=False).encode()
    if len(raw) > LEGACY_LINKS_MAX_BYTES:
        raise SystemExit("Archive exceeds reader cap; preserved previous snapshot")
    LEGACY_LINKS.write_bytes(gzip.compress(raw, mtime=0))
    print(f"{len(addresses)} addresses with public decision links")


if __name__ == "__main__":
    asyncio.run(refresh())
