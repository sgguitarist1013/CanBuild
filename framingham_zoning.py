"""Signed zoning amendments for exact Framingham parcels; not a citywide zoning map."""

EAGLE_ORDER = "https://www.framinghamma.gov/DocumentCenter/View/55266#page=1"
CLARK_ORDER = "https://www.framinghamma.gov/DocumentCenter/View/55094#page=2"
CLARK_CODE = "https://www.framinghamma.gov/DocumentCenter/View/55094#page=1"

_EAGLE = {
    "103-23-6171": ("F_682676_2933111", "33 DINSMORE AVE", "remainder_of_parcel"),
    "103-22-1218": ("F_682115_2932285", "31 VALENTINE RD", "part_of_parcel"),
}
_CLARK = ("122-18-8290", "F_681892_2928201", "1 CLARKS HILL LN")


def adopted_map_evidence(parcel):
    """Use only a verified MassGIS fee parcel, dual identifiers and exact civic address."""
    lot, loc = parcel.get("parcel_number"), parcel.get("loc_id")
    if parcel.get("type") != "FEE" or not isinstance(lot, str) or parcel.get("full_number") != lot:
        return None
    civic = " ".join(str(parcel.get("assessor_site_address") or "").upper().split())
    row = _EAGLE.get(lot)
    if row and (loc, civic) == row[:2]:
        part = row[2] == "part_of_parcel"
        summary = (
            "The adopted order extends Business (B) into only part of this lot. "
            "Do not apply a single whole-lot district or run a buildout without the adopted exhibit and lot boundary."
            if part else
            "The adopted order extends Business (B) from the existing majority into the remainder of this lot. "
            "This does not verify later changes, overlays, or any project approval."
        )
        return {
            "title": "Eagle Rock zoning map amendment",
            "order": "2026-004-003", "council_second_reading": "2026-08-18",
            "district_in_order": "B", "parcel_scope": row[2],
            "summary": summary, "source_url": EAGLE_ORDER,
        }
    if (lot, loc, civic) == _CLARK:
        return {
            "title": "Clark’s Hill zoning map amendment",
            "order": "2026-003-003", "council_second_reading": "2026-06-16",
            "district_in_order": "PRD", "parcel_scope": "named_parcel",
            "summary": ("The adopted order rezones this named lot to Planned Reuse District (PRD). "
                        "An older assessor code is not a current zoning determination. Later map changes and overlays are not checked."),
            "source_url": CLARK_ORDER,
            "review_reference": {
                "summary": ("The order removes the former municipal-ownership restriction and provides a Special Reuse Permit "
                            "path for mixed use through the Zoning Board of Appeals. It does not grant that permit."),
                "source_url": CLARK_CODE,
            },
        }
    return None
