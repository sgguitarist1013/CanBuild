# Somerville: evidence for existing use and current zoning

A full parcel report must link a reviewed municipal occupancy certificate or zoning
determination covering the same parcel. The record must substantiate the number of
existing buildings and legal dwellings, not merely an assessor account count.
Ordinary building, equipment, and repair permits do not establish legal occupancy.
A historical permit search that finds no occupancy certificate is inconclusive.

## Acceptance case: 9 Gorham Street, parcel 17-A-6

- The [city permit portal](https://www.somervillema.gov/citizenserve) is the official
  lookup route. The historical [Somerville dataset](https://data.somervillema.gov/d/vxgw-vmky)
  returned emergency sewer repair permit ET20-000006, not evidence of legal units.
- Municipal GIS maps Neighborhood Residence. It is a base district snapshot, not
  verification of current regulations or project eligibility.
- In [draft November 24 City Council minutes](https://somervillema.legistar.com/MeetingDetail.aspx?GUID=1C456C93-E935-4552-979E-49A79846BC58&ID=1454177&Options=&Search=),
  the council recorded the ground-story elevation amendment (26-1259) as ordained,
  but laid the protected ADU amendment (26-1336) on the table. The
  [individual ADU file](https://somervillema.legistar.com/LegislationDetail.aspx?GUID=BDA4EB37-6E30-4D74-8E67-D22F87187690&ID=8203334&Options=&Search=)
  also says Tabled but contains enactment metadata. Resolve this with finalized
  actions and effective ordinance text before modeling it. Do not take an
  enactment-date field alone as proof that the amendment applies.
- The [Davis/Porter/Ball upzoning overlay](https://somervillema.legistar.com/LegislationDetail.aspx?FullText=1&GUID=8AB421F7-BB3C-47B1-9851-35BB0CBC23D0&ID=8297380)
  was referred for recommendation, with no enactment listed as of November 30,
  2026. Do not model it as a current parcel entitlement.

Still required: verify legal existing units and buildings, operative rules and all
applicable overlays, then compare retention/renovation and feasible construction
options with independently supported economics.

## Parcel-polygon map checks (November 30, 2026)

Query each layer in the city's enCodePlus ArcGIS folder against the exact
17-A-6 parcel polygon, not the street point. The city returned zero intersecting
records in its zoning overlay, local historic district, National Register,
DEP wetland, and FEMA flood layers. Its transit area map returned features,
including one labeled "Half Mile". This is context from the existing map, not
the boundary of proposed ordinance 26-1579. The city’s historic address list
dated April 2017 has no Gorham entry, but it cannot establish a current
regulatory exemption. The reported 1910 construction date warrants review
against the separate demolition ordinance and its official exemption map;
an empty historic layer does not establish demolition clearance.
See [City Historic Preservation](https://www.somervillema.gov/departments/strategy-and-development/historic-preservation)
and [city ArcGIS layers](https://cos-geoportal.somervillema.gov/server/rest/services/enCodePlus).
The preview publishes source links for successful map checks on matched
Somerville parcels and withholds failed queries. These are not a survey or a
finding that all required site constraints have been checked.

## Current and archived city permit indexes

A verified address preview now loads both the
[CitizenServe application export](https://data.somervillema.gov/d/nneb-s3f7)
and the [historical permit archive](https://data.somervillema.gov/d/vxgw-vmky)
on request. The current index uses the normalized street address and checks
the city’s padded map-block-lot prefix when a source parcel ID is present.
Display each source’s outcome separately. On November 30, 2026, City
application searches on 9 Gorham and parcel prefix 017-A-00006 returned no
matches; the historical index returned sewer repair ET20-000006 only. Nearby
addresses produce City application matches, so the absence is not citywide.
These indexes are not the underlying approved plans, certificates or issued
zoning decisions. Neither a missing application nor an application label can
verify the lawful building or unit count.

## Existing building outline evidence

The city's Buildings GIS layer documents a July 5, 2024 update and returned
objects 12361 and 12362 on exact parcel 17-A-6, each labeled 9 Gorham St.
Polygon intersections measure approximately 1,524 and 796 square feet of
plan-view footprint, about 2,320 square feet combined. A city map outline
can depict an existing or historical structure; it does not determine the
current lawful structure count, unit count, gross floor area, lot coverage
under the ordinance, nonconforming rights or replacement approvals. Do not
use the footprints as a legal-unit or redevelopment verification input.
[Somerville Buildings layer](https://cos-geoportal.somervillema.gov/server/rest/services/enCodePlus/Buildings/MapServer/0).

### Legislative action versus effective rules

The Somerville NR preview can check the city action history for selected files on demand. Verified in late November 2026: city file 26-0287 has a June 25 Council vote and June 29 mayoral approval; 26-1336 was tabled November 24 despite the misleading populated enactment field; 26-1337 has the November 24 Council vote but the official file still showed mayoral review pending. 26-1526 and 26-1579 were still referrals. These are procedural records, not a comprehensive amendment ledger or proof of effective dates or parcel rights. Check state 760 CMR 71.00 separately for protected ADUs; the status of Somerville’s amendment does not turn off state rules. A live source failure must not cause a proposal to be used as law, and this connector does not set the current-rules verification flag.

### Finished-sale research must follow the parcel and work scope

The municipal map feed can omit condo-unit transfers or use only the parent tax parcel. Do not substitute the parent deed for a condominium unit deed. For example, the parent map shows an older deed at 58–60 Elmwood and does not provide the June 2026 unit deed. The state LA3 viewer's mapped service returned December 2021 as its most recent Somerville code-102 row on December 1, 2026; it is a historical cross-check, not a live substitute.

City applications show that 1004 Broadway and 12 Corinthian Road are new construction on the same parent parcel, 12-C-1 (issued building permits B24-001356 and B24-001365). Do not count units from both addresses as independent projects. At 12 Foskett, issued building permit B24-001352 instead describes renovation and creation of three condos from an existing building. That belongs in the renovation/conversion research, not the ground-up comparison. Issued construction permits do not establish completion, first sale, or consideration. Independently confirm exact unit, finished condition, sale date/consideration and deed, exclude bundled or nonmarket transfers, and use three distinct matching projects of the relevant condition within the small local search rings before using a finished price.

#### Verified Registry leads: two projects, three sales

The [Middlesex South Recorded Land index](https://www.masslandrecords.com/MiddlesexSouth/D/Default.aspx) verified these exact unit records. Dates below are recording dates. This is index-level verification, not a deed-image or sale-terms review.

| Project | Indexed unit | Recording date | Book/page (document) | Indexed consideration |
| --- | --- | --- | --- | --- |
| 58–60 Elmwood Street conversion | 58 | 2026-06-12 | 85727/174 (70016) | $1,205,000 |
| 58–60 Elmwood Street conversion | 60 | 2026-06-08 | 85706/232 (67506) | $775,000 |
| 15 Stickney Avenue new detached rear cottage | 15R | 2026-04-23 | 85501/131 (44997) | $1,187,500 |

Elmwood master deed 85655/293 (61809), recorded 2026-05-28, indexes both Units 58 and 60 at the same project. Count it once, not twice. Listing-reported areas of 1,504 and 848 square feet are not independently reconciled to the condominium plan or above-grade area. Do not infer equal finished condition, no restrictions, or arms-length terms.

The [City parent assessment card](https://gis.vgsi.com/somervillema/Parcel.aspx?pid=3946) and [zoning/assessor layer](https://cos-geoportal.somervillema.gov/server/rest/services/enCodePlus/ZoningByParcel/MapServer/0) identify 17-A-37 as a two-family parent and the layer reports 2,436 living square feet for that account. This is not a measurement of the converted units. The [City application index](https://data.somervillema.gov/d/nneb-s3f7) has windows B26-001223, electrical service E26-001161 and weatherization B26-001435 at 58 Elmwood, all applied for after the June sales. They are not evidence of sale-date renovation or scope sufficient to classify either closed sale as a full-gut product. The City record and Registry index go to different questions; no unit price per square foot is verified.

The Stickney rear unit marketed as C is indexed as 15R, while the [City's conversion vote](https://s3.amazonaws.com/somervillema-live/s3fs-public/2026-04/condo-review-20260223-minutes.pdf#page=6) describes the detached cottage as Unit 3. The MLS listings' April 22 and 24 dates do not give two sales; the exact indexed cottage transfer was recorded April 23. Book 85508/135 is a different deed for Unit A ($1.3 million). The project's master deed is indexed at 85487/1 (April 17). The marketed 1,178 above-grade and 500 below-grade finished square feet are not survey, plan, or permit measurements. Stickney is a different submarket, so do not promote it to a tight-radius 9 Gorham comp.

On exact City parcel `060-D-00020-000000`, the [application export](https://data.somervillema.gov/Government-Finance/Applications-for-Permits-and-Licenses/nneb-s3f7/about_data) lists CO26-000029 issued March 27, 2026 for the cottage, separate from CO26-000028 issued the same day for the main two units. These are scoped index records, not signed certificates. The export lists $245,000 declared for cottage B25-000182, $100,000 for common foundation/site B24-002097, and $603,000 for the main building B24-001150. Do not add the whole shared amount to the cottage, infer an all-in cost, or infer a basement excavation cost. A separate Unit C moisture-control permit was withdrawn. These records support further scenario research, not a pricing cohort, renovation budget, or unit finding at 9 Gorham.

### Development path checks, not findings of feasibility

For 9 Gorham, the city parcel table's exact row reports `DEMOREVEXMPT=No` and a construction year of 1910. The [published exemption map](https://www.somervillema.gov/content/demolition-review-ordinance-exempt-areas-map) shows named districts east of the test site consistent with that field. Non-exemption on the map is not an official determination that specific proposed work is demolition or that a specific building is historically significant. Verify the age and scope of each structure and apply the [city ordinance](https://online.encodeplus.com/regs/somerville-ma-coo/doc-viewer.aspx?tocid=001.004.007).

Refurbishing existing units does not automatically make them legally sellable as individual condos. The [city conversion process](https://www.somervillema.gov/condo-conversion-process) requires checking permit paths by unit, with distinct treatment for former rentals, non-rentals and entirely new units. Do not model a sellout date or tenant-related costs without verified unit histories. Separately, the [state ADU FAQ](https://www.mass.gov/info-details/accessory-dwelling-unit-adu-faqs) does not exclude a lot just because its otherwise qualifying principal dwelling is a duplex or triple-decker. This is a branch to verify, not a confirmed unit or separate condo sale. The partial report surfaces these checks without passing the legal or economic gates.

### Certificate index and conversion decisions are different evidence

The condo board minutes confirm a February 23, 2026 final conversion vote for both units at [58–60 Elmwood](https://s3.amazonaws.com/somervillema-live/s3fs-public/2026-04/condo-review-20260223-minutes.pdf), following a [November 24, 2025 preliminary non-rental vote](https://s3.amazonaws.com/somervillema-live/s3fs-public/2026-03/condo-review-20251124-minutes.pdf). The Registry index corroborates marketed Units 58 and 60 (see verified rows below); the City's internal 1/2 numbering has not been individually crosswalked. At [12 Foskett](https://s3.amazonaws.com/somervillema-live/s3fs-public/2026-11/condo-review-20260928-minutes.pdf), the board voted for final conversion permits for Units 1 and 2 and a courtesy permit for Unit 3. Do not assign the same finished condition to every unit from the parent project. The city's application index still labels the property-wide occupancy case CO26-000178 Under Review; this is not necessarily current because the city disclosed a November 3 data cutoff.

The targeted certificate search queries by city parcel and matches the normalized full civic address separately. For example, the city indexes CO26-000032 as issued October 30 for 1004 Broadway, and CO26-000033 and CO26-000035 as issued for other civic addresses on the same parent parcel. Never treat these entries as proof of the subject's lot-wide lawful use. At 9 Gorham, a missing exact entry is still not evidence of a missing certificate. Obtain and review the underlying record.

### Renovation permit value is not renovation cost

The City's [official bond statement](https://s3.amazonaws.com/somervillema-live/s3fs-public/official-bond-statement.pdf)
shows 2023 approximate permit values of $763,712 for the second- and third-floor
renovation and dormer addition at 20 Gorham, $514,300 for a three-family gut
renovation at 557 Somerville Ave, and $573,000 for a two-family conversion at
63 Putnam. The 2021 record for 207 Morrison shows $610,700 for a two-unit gut
renovation including lowering the basement floor. These are selected permit
values, not a sample of comparable all-in costs. The source does not establish
the actual amount paid, full work areas or current costs. Do not apply the
new-build study's per-square-foot figures or soft-cost percentage to these
projects or use either source alone to release a subject-specific pro forma.

### The 9 Gorham assessor card has two independent building sections

The City's [property card](https://gis.vgsi.com/somervillema/Parcel.aspx?pid=3921)
matches the exact civic address and 17-A-6. Building 1 is listed with 2,722 living
square feet, occupancy 2 and year 1910; Building 2 with 1,141 living square feet,
occupancy 1 and year 1990. The assessor's 1990 field does not establish the age of
the underlying structure or that it is exempt from demolition review. Neither
occupancy field is a permit. The zoning map's lone 2,722-square-foot attribute
matches only Building 1. Do not price the entire parcel based on three nearby
sales selected using that single area and room count. Hold the prior as-is
range and require comparable whole-property building data, in addition to
independently reviewed lawful occupancy for the development comparison.

The same city's card and joined tax map both identify the subject's prior sale as
$1.65M with July 29, 2022 assessor sale date and Book 80505, Page 62. This is an
exact match in the Middlesex South Recorded Land index (document 115953,
recorded July 29, 2022, $1.65M consideration). It is historical, outside the
recent sale screen, and is not a deed-image review, current value, or title
opinion. Listing close dates are not substitutes for official dates.

### Affordable Housing Overlay is separate from the overlay polygon search

9 Gorham's exact parcel row has `AHOVERLAY=Yes`. The separate overlay polygon
layer returned no polygon intersections; that does not negate the parcel field
or the scope established by §8.1. [Ordinance 2020-27](https://mcclibraryfunctions.azurewebsites.us/api/ordinanceDownload/14682/1059787/pdf)
establishes a path for entirely affordable development in specified districts,
with its own Neighborhood Residence and transit-area provisions. This is not a
market-rate entitlement, a finding of project eligibility, or a reason to
apply mid-rise standards to NR. Keep §12.1 inclusionary requirements separate.
[City file 26-0204](https://somervillema.legistar.com/LegislationDetail.aspx?GUID=A062D641-4702-434B-9AFC-B00169E9E478&ID=7927982)
records the May 14, 2026 Council ordinance vote and May 20 mayoral approval.
Its ordinance attachment changes §8.1.6 mid-rise standards and does not replace
the NR-specific §8.1.4. Recheck the current operative text before any scenario.

### Broader as-is leads are not direct multi-building comparables

The 9 Gorham assessor card's per-building room fields total six bedrooms and
four full baths. The comparison inputs cannot use the primary-building
fields alone (five bedrooms, two baths and 2,722 living square feet).
A new query of the City's assessor feed screened three-family and multi-house
qualified sales since December 2023, with rings centered on exact parcel
17-A-6. The following checks are on assessor descriptions, not deed or
occupancy verification. Exact property cards override the single GIS row;
a reported building number of 2 in the GIS extract is not evidence of two
residential structures.

| Sale lead | Distance | Whole-card check |
| --- | ---: | --- |
| [53 Paulina](https://gis.vgsi.com/somervillema/Parcel.aspx?pid=3313) | 0.166 mi | One 3,345 sf residential section, 5 bedrooms and 3 full baths; not a separately habitable second building. |
| [71 Chandler](https://gis.vgsi.com/somervillema/Parcel.aspx?pid=3828) | 0.271 mi | One 3,521 sf section, four bedrooms (two fewer), four full baths. Map civic range is 69–71; exact recorded conveyance still needed. |
| [11 Endicott](https://gis.vgsi.com/somervillema/Parcel.aspx?pid=2832) | 0.369 mi | One 3,153 sf section, 18.4% smaller (fails ±15%). |
| [163 Morrison](https://gis.vgsi.com/somervillema/Parcel.aspx?pid=4348) | 0.441 mi | One 3,912 sf section, eight bedrooms, 6,655 sf assessed lot (more than 30% larger than 9 Gorham's approximately 4,996 sf). |
| [156 Albion](https://gis.vgsi.com/somervillema/Parcel.aspx?pid=6534) | 0.918 mi | Two sections but 4,664 sf combined (20.7% more area, fails ±15%). |

These leads do not qualify as an as-is price cohort. Do not infer a subject
valuation or the finished condition of the later condo projects from them.

### Frontage evidence is not a survey or zoning envelope

On [City Assessor Map 17, July 1, 2023](https://somervillema-live.s3.us-east-1.amazonaws.com/s3fs-public/storage/assessing/parcel-tax-map-017.pdf)
the frontage label touching civic 9 and Block A Lot 6 is 43.5 ft; the
two labeled side segments are 91.61 and 99 ft, and the map area label is
4,994 sq ft. The back of the parcel jogs. The assessor extract shows
4,997 sq ft and the app's parcel polygon gives approximately 4,996 sq ft;
these are distinct sources and are not corrected to a common number.

Under the [published §2.4.2 reference text](https://online.encodeplus.com/regs/somerville-ma/ereader/20231004somervillemazoningordinance/files/basic-html/page41.html),
lot depth is not interchangeable with either side segment. Front lot line
classification and flag, corner, and through lots need separate checks.
The [published NR detached triple-decker table](https://online.encodeplus.com/regs/somerville-ma/doclibrary.aspx?id=54c1d76f-b48d-42db-9be8-52ea59fb9341#page=21)
has driveway-dependent minimum width. These older section sources are leads
for checking current operative text and not a parcel compliance finding.
Do not substitute map frontage for surveyed zoning width or run setbacks
from an assumed rectangle. The preview labels the numbers as map evidence
for this exact parcel and does not automatically use them for buildability.


### 2023 housing baseline and November 2026 ground-story vote

- [File 23-1198](https://somervillema.legistar.com/LegislationDetail.aspx?GUID=EA73CB27-5E5D-41C9-B862-53E1E2FA3F43&ID=6366045) records the November 21, 2023 Council vote and November 30 mayoral approval. Its title and [adopted redline](https://somervillema.legistar.com/View.ashx?GUID=92451B2E-15F8-4E7E-BC43-4AF8FC152038&ID=12473641&M=F#page=21) concern the listed house and triple-decker building types and repeal of specified minimum lot-depth, per-lot dwelling count and development-benefit requirements. The crossed-out dimensions can appear in PDF text extraction. Neither the old table nor the 2023 vote alone establishes the parcel's current buildable envelope or approved use.
- [File 26-1259](https://somervillema.legistar.com/LegislationDetail.aspx?GUID=D494A63F-C86E-4366-8CF8-8D260B88F26C&ID=8203321) concerns removal of ground-story elevation requirements; it records a November 24, 2026 Council vote and still showed mayoral review pending when rechecked December 1. Do not assume ground-story elevation limits have been removed based on the Council vote or use it as a basement conversion allowance.
- Both files are checked on demand as procedural evidence. Neither clears the current-rules, legal existing use, or dimensional fit verification gates.

### Independent check of the recent two-house pool (December 1, 2026)

To avoid losing properties before checking all their buildings, query the
[City ZoningByParcel assessor join](https://cos-geoportal.somervillema.gov/server/rest/services/enCodePlus/ZoningByParcel/MapServer/0)
for current assessor class 1090, qualified transfers since December 1, 2023,
price at least $10,000, and whole-parcel rows (MBL equals TaxParMBL). Do not
pre-filter on the single GIS row’s living area or room count. This snapshot
returned one row without a transfer-limit warning: 156 Albion, about 0.919
straight-line miles from 9 Gorham. Its [exact assessor card](https://gis.vgsi.com/somervillema/Parcel.aspx?pid=6534)
shows 4,050 and 614 living sq ft across two buildings, reported occupancies 3
and 1, versus 2 and 1 at the subject. Its 4,664 sq ft are 20.7% larger than the
subject, so it fails the area limit before reaching deed or condition review.
The assessor transfer reference 85568/85 is a locator, not a reviewed deed.

Cross-check other nearby sales rather than assuming no similar sales exist:

- [27 Gorham](https://gis.vgsi.com/somervillema/Parcel.aspx?pid=3926), 17-A-11:
  June 5, 2026 qualified transfer, assessor book/page 85700/305. One 1,710 sq ft
  residential section; it is on the same street but 55.7% smaller.
- [45 Francesca](https://gis.vgsi.com/somervillema/Parcel.aspx?pid=4397), 20-C-15:
  June 22, 2026 qualified transfer, assessor book/page 85769/88. The 3,847 sq ft
  are close, but the card describes one residential section with 8 beds,
  2 full baths and occupancy 2. Not a direct whole-property match.
- [21–23 Francesca](https://gis.vgsi.com/somervillema/Parcel.aspx?pid=4391), 20-C-9:
  January 27, 2021 qualified transfer, assessor book/page 76807/48. A listing
  lead mentions a carriage house, but the current City card labels civic 21
  and describes one residential section. It is outside the recent window.
  Do not infer the second structure’s status, sold condition, or value.

The joined feed gives its parcel snapshot, not a complete transaction
history or a record of what buildings or units were included on each sale
date. The examples are rejected leads, not exhaustive records of sales
near the subject, and not substitutes for deed, permit, and condition
review. No valuation is published from this check.

### Dormer scope: adopted attachment differs from the original petition

[File 26-0287](https://somervillema.legistar.com/LegislationDetail.aspx?From=RSS&GUID=E3F222E6-F150-46A6-891A-4A037E048555&ID=7928004)
records Council approval June 25 and mayoral approval June 29, 2026. The
[Council building-components redline](https://somervillema.legistar.com/View.ashx?M=F&ID=15487493&GUID=B0CC163C-062E-4A93-AB6E-8D88005D84C3)
changes §§3.1.13 and 3.2.12, not the listed building-type story caps in the
original petition. Visually reading NR table 3.1.13, gable and shed dormers
are marked not permitted for detached triple-deckers; for backyard cottages
the former permitted mark is struck and replaced with not permitted. For
allowed types the redline substitutes a fenestration requirement for the
previous face width maximum and retains new conditions on projections. Do
not infer an extra story, buildable area, or approval for a particular
carriage house. The preview displays this adopted-text scope only if the live
approval history and exact attachment still match.

### Address-only city decision search

The verified Somerville property preview now starts the permit search after
the address result, without requiring a panel click. In addition to the two
Inspectional Services indexes and targeted certificate lookup, it checks
the City's live [Reports and Decisions](https://www.somervillema.gov/departments/ospcd/planning-and-zoning/reports-and-decisions)
listing and its [older published archive](https://somervillema-live.s3.us-east-1.amazonaws.com/s3fs-public/d6archive/reports-decisions-2000-2016.html).
The current listing's filters only identify candidates; independently
match the full normalized civic number and street (including range and
street type). Reject documents outside City-controlled storage paths.
Source unavailable, limited, and no exact match are distinct statuses.
The indexes can expose decision documents, including withdrawals or a
case without a decision, and do not establish a certificate, completed
construction, or approved whole-property use. At 9 Gorham the checked
decision indexes returned no exact case; the legacy entry for 38 Gorham
was not used. Positive controls: published decision links at 45 Mystic
Avenue and at legacy 38 Gorham Street, no carried-over neighbor records.

Some published planning files carry a primary occupancy document as an
attachment. An explicitly labeled certificate PDF is eligible for bounded
read-only extraction. Unit counts are surfaced as historical certificate facts
only after issuer, address, civic range, parcel, document ID, issue date, and
stated residential use agree. The values are never used as current occupancy or
whole-property approval. Missing text, conflicting fields, or oversized files
show only the linked document if available.

For example, case ZP23-000032 at 118 College Avenue includes CO23-000082, which
records seven units as of July 7, 2023 for parcel 15-E-10. The attached [stamped
appeal decision](https://s3.amazonaws.com/somervillema-live/s3fs-public/2023-10/College%20Ave%20118%20-%20ZP23-000032%20-%20Admin%20Appeal%20-%20Decision%20-%20Stamped.pdf)
records the Board voting 5–0 to approve the appeal of that certificate.
Do not treat the older document as current authorization or infer a building
count. 9 Gorham remains the no-certificate control.

### Separate a base zoning unit standard from recorded existing use

For a verified parcel mapped in Neighborhood Residence, the published
[§3.1.6 building-type list](https://online.encodeplus.com/regs/somerville-ma/doc-view.aspx?pn=0&ajax=0&secid=470)
identifies the detached triple-decker among the permitted principal types.
The [2023 adopted §3.1.11(d) redline](https://somervillema.legistar.com/View.ashx?GUID=92451B2E-15F8-4E7E-BC43-4AF8FC152038&ID=12473641&M=F#page=22)
strikes its separate maximum per lot but leaves three units maximum in the
triple-decker building type. The app shows that base type limit before
underwriting and does not divide municipal parcel area by a density number
for this building type. This does not establish a total on the parcel,
eligibility of a cottage/ADU, building placement, or existing lawful use.
A density formula elsewhere must use the district's adopted denominator
and its defined area basis, not automatically assume lot area.

### Hosted-index outage fallback

The upstream city decision page is queried first. If it fails, the
preview can consult a dated snapshot of explicitly labeled certificate
links obtained from the same public index. It contains no applicant or
owner names, no copied PDF, and no extracted approval data. This is a
positive-only reference: a missing fallback row says nothing about a
property. The City index remains marked unavailable, and a successful
live no-match supersedes the snapshot. When a link is present, the app
still reads the official PDF with the same exact address-and-parcel
check and labels any number as a dated statement, not current approval.
A snapshot older than two weeks is ignored. To refresh, run
`python scripts/refresh_somerville_certificate_links.py` from an
authorized environment that can normally reach the publicly documented
index. The command respects the City's robots policy and fails without
overwriting the preceding snapshot if a page fails or pagination changes.

### Exact permit valuation is evidence, not a cost model

The current City application index exposes a declared construction estimate
separate from permit fees. The address report shows this field only for
building applications with an exact civic address and matching City parcel
ID. The application status and issued date remain separate. A foundation-only
record can link to a distinct construction application when the official
description names its exact ID and both matches are unambiguous. Do not add
these figures, treat them as project costs paid, or use them to release a
pro forma. Records can be incomplete.

City controls: 27 Gorham (17-A-11) separately matches B26-001174 (cottage,
Under Review, $200,000 declared) with B26-001175 (issued foundation only,
$10,000 declared), and B26-001172 (main building) with B26-001173
(main-building foundation). 24 Berkeley (51-E-20) matches issued cottage
permit B25-001643 with issued foundation-only B25-001644. Its separate
appeal and condominium records do not establish completed occupancy.
9 Gorham (17-A-6) does not inherit any application from those addresses.

### Archived zoning links during source outages

The City describes its archived Reports & Decisions page as a separate lookup
for older applications. If that page is unavailable at search time, the app
can still show exact-address links from a dated, positive-only capture. Refresh
with `python scripts/refresh_somerville_legacy_links.py`. The live lookup
status remains visible; absence from the capture is never interpreted as an
answer. The capture contains only address, case ID and public decision links,
not applicant names, background files, or conclusions.

For 38 Gorham, the archived ZBA 2009-49 case is a regression against interpreting
the proposal as the result. The initial application described a third unit,
but the revised plan kept two and the final numbered conditions did not
approve a third. This historical decision does not establish completed work,
present legal use, or anything about a different address. The capture has no
exact links for 9 Gorham or 9R Gorham.

### Whole-property sales screen

For a verified Somerville multi-building parcel, search recent qualified whole
parcel transfers in City class 1090 without filtering on the primary building's
area. Screen City centroid distances within one mile, nearest first. The
screen compares exact municipal cards for all reported buildings, and keeps
the 15% combined living-area, 30% lot and room-count checks separate. An
assessor match still needs sale-date condition and deed review. Rejections do
not enter the valuation algorithm and do not expose prices. An unavailable or
truncated query is not a result of zero sales. The City classifier is not a
comprehensive inventory of all possible comparable transactions.

For an exact mapped parcel with two detached City outlines mostly on the lot,
the preview may show their approximate separation; the calculation does not
depend on interpreting the lot line. It is withheld when outlines touch each
other, cannot be separated from a boundary-crossing outline, or are split.
The parcel-edge distance and mapped-area share are shown only when both
outlines are inside the map boundary with readily distinguishable edge
clearance and no separate crossing shape. At 9 Gorham the City footprint map
shows approximately 26 ft between the two dominant outlines; edge clearance
cannot be established from the maps. This is not wall location, zoning-defined
coverage or setbacks, proof either building is a dwelling, or a determination
of how an addition could fit. None of these measurements passes a redevelopment
evidence gate.

### Local backyard cottage vs. state-protected ADU (Dec. 2)
- Visually reviewed adopted 2023-23 final redline, PDF pp. 25–27 (§3.1.12). This local type allows one dwelling in the cottage, not one per principal building: the old per-principal-building row and the 80 ft lot-depth row are struck. Local main massing is max 24 ft wide, 32 ft deep, 576 sq ft floor plate and 1.5 stories; not a unit gross floor area cap. Base primary front setback is 60 ft, side 3 ft, and between buildings 10 ft. Coverage and Green Score follow the principal building; rear setback depends on alley conditions. Ambulance-cot access and utilities/design need review.
- The City’s 26-1336 local amendment to align with the protected-use ADU law remained tabled when checked. 760 CMR 71 is independently operative; the statutory gross-area cap and treatment of existing nonconformity can differ from the local cottage form. Do not sum the two routes or apply the local floor-plate limit as the state gross-area limit. Do not count a protected ADU as separate condo sellout without verifying the applicable ownership restrictions.
- The mapped 796-sq-ft rear outline and assessor-reported 1,141 living sq ft at 9 Gorham are not the local-defined floor plate or state-defined gross floor area. Neither establishes whether the existing use is lawful, its permit basis, or whether an enlargement or replacement can be approved. An actual project needs its exact qualified floor areas, parcel dimensions and approvals.
- The City’s corrected [17 Hudson decision](https://www.somervillema.gov/departments/planning-board/reports-and-decisions/zp25-000094) is a different property and lot-split appeal, not 9 Gorham precedent establishing an entitlement. Its [supplemental staff memo](https://s3.amazonaws.com/somervillema-live/s3fs-public/2026-01/HudsonSt17_ZP25-000094_StaffMemo_Supplemental_01302026.pdf#page=5) illustrates that the local story test uses grade measurements rather than whether space is finished. Neither local story treatment nor assessor floor area determines the State protected-use ADU gross-area calculation.

### Quarter-mile single-building market context (Dec. 2, 2026)

A separate City assessor screen uses qualified last transfers on full parcels,
recent dates, approximately ±15% of the multi-building subject's combined
living area, approximately ±30% lot area, and exact residential assessor cards.
It shows up to four single-building two- and three-family context leads, starting
at 0.25 mile and widening no farther than 0.5 mile if fewer than three are found.
The report loads this section separately so these checks do not block parcel
and zoning results. They never feed an as-is estimate or sellout.

For 9 Gorham, the first ring returned 53 Paulina (roughly 0.166 mi; 3,345
assessor living sf; deed locator 84894/222), 1097 Broadway (0.229 mi; 3,981 sf;
84255/501), and 23 Packard (0.248 mi; 3,329 sf; 82934/50). Each exact assessor
card has one building section; all differ from the subject's two buildings.
The [Middlesex South Recorded Land index](https://www.masslandrecords.com/MiddlesexSouth/D/Default.aspx)
matched the exact addresses and references on Dec. 2, 2026, with these individually
recorded considerations: 53 Paulina, Nov. 18, 2025, document 141540, $1,400,000;
1097 Broadway, June 20, 2025, document 70634, $1,759,200; 23 Packard, June 26,
2024, document 68734, $1,700,000. Show a recorded amount only if the live City
parcel, address, book/page, date and amount all match the reviewed record.
These are index entries, not deed-image or sale-condition reviews; they do not
establish arm’s-length status, legal occupancy, or applicable sale scope.
Keep these amounts in the separate context panel and out of all valuation or
development inputs.

### Condo conversion can change carry and sellout timing

The [City process](https://www.somervillema.gov/condo-conversion-process) lists $800 per unit for a **preliminary** rental or non-rental filing. Its summary distinguishes most currently rented units (generally one year) from vacant units (generally two years), but the [amended §7-64](https://s3.amazonaws.com/somervillema-live/s3fs-public/amendments-to-Condo-ordinance-effective20251001.pdf) controls. The vacancy clock starts at preliminary approval and enumerated exceptions include qualifying owner-occupancy history; a non-rental label alone is not sufficient. Enhanced protections can extend notice. Entirely new units take a separate courtesy-permit path. A board vote or occupancy certificate alone does not establish all requirements for individual sales.

The [February 2026 City relocation schedule](https://s3.amazonaws.com/somervillema-live/s3fs-public/condominium-conversion-relocation-fees_0.pdf) states $14,378 per unit ($18,486 under enhanced protections) when an eligible tenant vacates from Feb. 1, 2026 through Jan. 31, 2027 for applications submitted on or after Oct. 1, 2025. The 2019 cohort has different rates; the applicable rate depends on when the tenant vacates, and the figures are reset in February. The ordinance PDF's strikethrough and replacement figures can be concatenated by text extraction; do not use such extracted strings as dollar amounts. The preview displays dated City references only; none is assigned to 9 Gorham without unit-by-unit lawful use, tenancy history, permit-path review and actual timing.

### NR triple-decker: a deleted neighbor test is not a current blocker

The older enCodePlus e-reader page 55 (printed July 12, 2023) predates the
adopted [23-1198 amendment](https://somervillema.legistar.com/LegislationDetail.aspx?GUID=EA73CB27-5E5D-41C9-B862-53E1E2FA3F43&ID=6366045).
The Council passed the file November 21, 2023 and the Mayor approved it
November 30. Visually reviewed [adopted redline, PDF page 3](https://somervillema.legistar.com/View.ashx?GUID=92451B2E-15F8-4E7E-BC43-4AF8FC152038&ID=12473641&M=F#page=3):
the entire former §3.1.6(c) neighbor condition is struck; the front sheet
directs deletion of stricken text. Text-only extraction misleadingly returns
the obsolete condition. Baseline §3.1.6(a) still lists one principal and one
accessory building on a lot. Do not scan for a triple-decker across from
9 Gorham to satisfy the removed condition or assume it authorizes a second
principal building. Check the remainder of the operative zoning, dimensions,
overlays, survey and any parcel-specific approvals separately.

For retention versus a rebuild, separate the existing lawful structure and
use from any proposed change, addition or replacement. [M.G.L. c.40A §6](https://malegislature.gov/Laws/GeneralLaws/PartI/TitleVII/Chapter40A/Section6)
distinguishes lawfully existing structures and uses and their alterations,
with specific treatment for single- and two-family residential structures.
It is not proof that either building at 9 Gorham qualifies or that its
current footprint and units can be rebuilt. The City's 45 Trull staff memo
(P&Z 22-168) illustrates the principal/accessory distinction on a different
lot; no decision for Trull was inferred from that staff recommendation.

### Dec. 3 planning fee source check

The [City's guide](https://www.somervillema.gov/planning-division-helpful-documents)
links its [schedule effective September 23, 2026](https://s3.amazonaws.com/somervillema-live/s3fs-public/planning-fy27-fee-schedule-combined.pdf).
It lists $150 for demolition review, $250 for public notice, $500 for each
special permit, and $500 plus $1 per square foot of relief for each hardship
variance. Building site plan approval is $500 plus $0.16 per square foot of
new gross floor area, or $0.12 if subject to a Master Plan Special Permit.
The application pathway and measure of relief must be established before
assigning any fees. Do not add all fee types together or confuse zoning and
historic review fees with building, occupancy, conversion, consultant,
construction or carrying costs. The City Building Division also specifies
that interior gutting requires a building permit, not a demolition permit;
check actual scope rather than treating structural removal as ordinary
interior work. Neither the fee schedule nor the Building Division FAQ
determines which path applies to a particular parcel.

Exact civic-address and parcel-matched City building application results now
separate the permitting application amount from applicant-declared estimated
construction. The City index is not a payment receipt. An example of why
status matters: the City's November-indexed 46 Simpson application
B23-000904 says Approved/Waiting for Payment even with July 31, 2023 in its
issue-date field. Its estimated cost ($985,406) also differs from the
City bond statement's $576,595 record for the 2023 remodel. Do not infer
issuance or use either number as a 9 Gorham cost input. Distinguish conflicts
from scope-specific, linked records (for example the shared site scope at
15 Stickney), without totaling unrelated or overlapping amounts.

### Nearby finished-sale routing: Broadway/Corinthian versus Foskett

Dec. 3 live City application export maps 1004 and 1006 Broadway and 10 and 12
Corinthian to the same historical full City record `012-C-00001-000000`.
Scope-specific City occupancy index entries are different: CO26-000032
(1004) Oct. 30, CO26-000033 (1006) Nov. 3, and CO26-000035 (12 Corinthian)
Oct. 28 marked issued in 2026. CO26-000034 (10 Corinthian) is
Approved/Waiting for Payment without an issue date. None is the signed
underlying certificate. A single parent cannot serve as multiple independent
projects, and another address’s certificate cannot verify the requested
building. The app separates other address findings on a positively matched
City parent from exact-address entries and does not sum them.

The [state AAB August 10 meeting minutes, PDF p. 11](https://www.mass.gov/doc/aab-minutes-august-10-2026/download#page=11)
record the conditional relief votes for 10 and 12 Corinthian and 1004
Broadway, not proof conditions were met. 1006 Broadway had its own
[February 23 AAB vote](https://www.mass.gov/doc/architectural-access-board-minutes-22326/download#page=20)
and was not heard again at the August hearing per the
[state hearing packet, p. 2](https://www.mass.gov/doc/v26-022-1004-broadway-somerville-hearing-packet/download#page=2).
These are building-specific accessibility proceedings, not zoning or
ownership findings. Review final signed documents and as-built plans before
assuming costs or features. The Nov. 4 reported 1004-B and Nov. 3 reported
12A marketing sales are verification leads only; unit deed, terms and area
are not cleared and both are the same project.

At 12 Foskett (24-A-10) the City's 2025 permit B24-001352 scopes an
existing-building renovation; conversion board minutes put Units 1–2 and
Unit 3 on different paths. CO26-000178 in the latest City export read
Under Review (coverage caveat: City's last disclosed data cutoff is Nov. 3).
A later marketed sale says Nov. 25 for Unit 2; September was reported as
both pending and sold by different listing feeds, so do not infer two sales
or substitute a listing date for a deed. 12 Foskett Unit 2 stays a renovation
sale lead, not ground-up or an eligible comparable. The Registry search form
again rendered blank; no new deed terms were obtained.


### Existing utilities and redevelopment guardrails, Dec. 3, 2026

The [City water inventory dated July 10, 2025](https://s3.amazonaws.com/somervillema-live/s3fs-public/Service%20Line%20Inventory%20Website%2020250710.xlsx) lists one `9 GORHAM ST` row with public and private materials `C` (copper), classified non-lead. It does not say which structures the connection serves or verify current condition, size, availability, interior plumbing, or the lead-paint status of either building. The 2020 sewer engineering index entry is not a building approval. The City’s published permit-year 4–8 dry-weather catchment reports produced no text-search match on Gorham; catchment investigations are not sewer clearance, an occupancy index or an exhaustive record.

The [City Engineering site permit rules (March 2023)](https://www.somervillema.gov/sites/default/files/engineering-site-permit-rules-regs.pdf) give distinct thresholds and aggregate relevant work in a 24-month period. Soil moved greater than 200 cu ft, roof area increased greater than 30 sq ft, proximity and drainage are examples, not the whole rule. [City sewer policy](https://s3.amazonaws.com/somervillema-live/s3fs-public/sewer-drain-infiltration-inflow-policy.pdf) compares proposed and existing design flows for renovations/rebuilds, using Title 5 design rates. Do not presume an existing-use credit from assessor records or apply the minor-interior-project exception to a new dwelling. The [City Engineer fee analysis](https://s3.amazonaws.com/somervillema-live/s3fs-public/i-i-rate-analysis-2025.pdf#page=2), put on file as 25-1069, says $32/GPD effective July 1, 2025; that published per-added-flow figure already factors in the 4:1 offset. No present sewer fee, approved flow or capacity is verified. Neither dated document is a quote for 9 Gorham.

## Same-year base-tax benchmark and archival limits (December 3, 2026)

The exact [17-A-6 assessor card](https://gis.vgsi.com/somervillema/Parcel.aspx?pid=3921)
lists multi-house class 1090 and FY2026 total value $1,763,700
($918,400 improvements and $845,300 land). The [Chief Assessor’s
comparison for FY2026](https://somervillema.legistar.com/View.ashx?GUID=88B3925A-C8DE-4E42-B3E5-887238406CB5&ID=16131795&M=F#page=13)
reports $10.98 per thousand, yielding a historical base-tax reference of
$19,365.43/year or $1,613.79 monthly before exemptions, surcharges or
reassessment. This is not a tax bill or a future carry estimate. The same
presentation modeled $11.58 for FY2027, and
[26-1616](https://somervillema.legistar.com/LegislationDetail.aspx?GUID=4ABC4AAC-6A46-4990-91C1-21E6AD2F3C6D&ID=8314088)
records Council approval November 12 and mayoral approval November 17.
Neither is a matched FY2027 parcel assessment or proof of state rate
certification. Do not use the FY2027 proposal with the FY2026 assessment.

To test a pre-digital path for the assessor-reported 1990 rear building,
the text layers of official [Aldermen minutes](https://www.somervillema.gov/departments/city-council/city-council-archived-meeting-minutes)
from 1989 through 1992 were checked for Gorham. No address-specific approval
for 9 Gorham surfaced. The 1989 entry concerns a different zoning change that
failed; the 1991 entry concerns 63 Gorham. These OCR minutes do not index
building permits or verify legal use. The [Somerville Public Library’s
research guide](https://somervillepubliclibrary.org/books-movies-music-etc/local-history-collection/researching-homes-at-the-library/)
describes older building-permit and jacket files without an address-searchable
public feed for those files. No outside request was submitted.

## Cottage sale and conversion evidence, December 3, 2026

The [state ADU FAQ](https://www.mass.gov/info-details/accessory-dwelling-unit-adu-faqs)
distinguishes the state right to create or rent a protected ADU from
condominium conversion law. Do not price a potential cottage as an
independently saleable unit based on the ADU rules, zoning, a building
permit, or a neighboring project. The developer comparison now requires
a reviewed parcel-specific conveyance basis and finished-sale evidence
matching that revenue strategy (whole property, separate condo units, or
separate lots). For separate condo sales, review the actual unit definitions,
local conversion path, applicable title restrictions, and conveyance record
or reviewed approval path before using that revenue. This is an underwriting
gate, not a blanket prohibition on separate sales.

Sources checked for comparable project scopes:
- **21–23 Francesca, 20-C-9:** the City GIS references a $1.425M transfer
  on January 27, 2021 (76807/48); older than the three-year sale window.
  The [City staff memo for P&Z 23-001](https://s3.amazonaws.com/somervillema-live/s3fs-public/2023-04/Francesca%20Ave%2021%20-%20Staff%20Memo%20%5BPOST%5D.pdf#page=1)
  says the Building Official classified the rear carriage barn as an
  outbuilding; the [May 3 minutes](https://s3.amazonaws.com/somervillema-live/s3fs-public/2023-07/2023%2005%2003%20ZBA%20Minutes.pdf#page=3)
  distinguish a continuance in that case from a failed motion on the
  preceding property. No later determination was verified. City application
  B22-001679 still lists conversion and full foundation replacement under
  review ($675K declared); CO25-000159 is under review for the **main**
  house. No finished cottage comp or inference about 9 Gorham.
- **35 Richardson, 32-D-40:** City index B24-000519 scopes the rear cottage
  as Unit 4 and separates $200K declared construction from the $25K
  foundation scope B24-000558. CO25-000172, issued December 8, 2025,
  describes three new condo units, not an identified rear Unit 4
  certificate. Do not assign it to the rear cottage, add trade figures, or
  infer a rear sale. The exact parent GIS record does not supply a sale.
- **102 Morrison, 28-J-2:** City B26-001026 is under review for a proposed
  rear cottage ($225K declared; references foundation B26-001169). City
  parcel's reported transfer is from 2016, not a recent completed cottage.
  At **33 Cedar, 36-A-56**, B25-001526 is indexed approved with no issue date
  ($207K declared, foundation reference B25-001621), not an established
  completed and sold cottage. Neither is qualified for pricing.
- **17 Hudson:** the [corrected City decision](https://s3.amazonaws.com/somervillema-live/s3fs-public/2026-05/HudsonSt17_ZP5-000094_DecisionCorrectedStamped.pdf#page=3)
  upheld the building official in that particular permit appeal; the
  [state April 6 access board minutes](https://www.mass.gov/doc/architectural-access-board-minutes-4-6-26/download#page=8)
  record a grant on an amended application. Neither establishes a current
  cottage occupancy certificate, a separate arm's-length cottage sale,
  or a legal rule for another parcel. Separate Lot A and withdrawn
  Lot B City permit scopes must not be combined.

The city staff [October presentation](https://somervillema.legistar.com/View.ashx?GUID=4dc5ec94-85e9-4d5a-94cb-1a366a061880&ID=182342&M=AO&N=TGFuZCBVc2UgLSAyMDI2LTEwLTAxIFBVIEFEVSBDb21wbGlhbmNlIFByZXNlbnRhdGlvbiAod2l0aCAyNi0xMzM2KQ%3D%3D)
uses prototypes and discusses a proposed 1,750-sq-ft local limit; it is not
a sale dataset or adopted text. City file
[26-1336](https://somervillema.legistar.com/LegislationDetail.aspx?GUID=BDA4EB37-6E30-4D74-8E67-D22F87187690&ID=8203334)
was tabled on the check date.

### Exact property evidence: advertised layout versus stamped case decision

The public [archived 9 Gorham broker listing](https://jmulkerinrealty.com/listing/72983492/9-gorham-street-somerville-ma-02144/) for the 2022 transfer described two main-house units and one rear carriage-house unit. This is a dated marketing description of configuration, distinct from the assessor's building attributes, mapped civic labels and the City's legal-use evidence. Matching the listing to the parcel does not establish a current or lawful dwelling count, nor does it validate the advertised extent or date of the rear remodel. The prior exact Registry reference documents the historical transfer, not legal occupancy. Exact City index searches did not find a matching approval. Neither that negative search nor the listing can fill in the lawful-use gate.

The [stamped 24 Berkeley decision, ZP26-000037](https://s3.amazonaws.com/somervillema-live/s3fs-public/2026-08/BerkeleySt24_ZP26-000037_AppealDecisionStamped_20260701.pdf#page=5), issued July 1, 2026 after a June 17 vote, upheld the Building Official's issuance of B25-001643 and B25-001644 and denied the administrative appeal 5–0. It did not deny the cottage. This is a parcel-specific finding on the approved plans, not a universal separation rule. The City permit index provides the accurate issuance dates of December 15 and December 17, 2025; a year reported during the proceedings is inconsistent with those dates. The official permit declarations ($381,000 cottage and site work, $40,000 separate foundation) are not summed or substituted for actual costs. No exact issued occupancy certificate or subsequent appeal outcome was verified. Use this decision for the named property only and do not transfer its conclusion to 9 Gorham or infer a sale, approval date for another project, or lawful dwelling count.

### Comparable-sale selection guard (December 4, 2026, Eastern)

The standard Somerville sale search now starts at 0.25 mile and counts only
the same city assessor use class when deciding whether to expand. A qualifying
city sale flag and a matching recorded consideration are separate tests.
Different use classes cannot become valuation evidence even if price, area,
beds, and baths match. Multiple houses on one parcel are sent to the separate
whole-parcel screen: primary-building measurements must not stand in for
all structures. This does not certify 9 Gorham's legal occupancy, pricing, or
a redevelopment recommendation.

The statewide MassGIS search likewise starts at 0.25 mile and counts only
same-type assessor leads. Known three-digit [DOR property codes](https://www.mass.gov/info-details/property-coding-and-sales-reporting)
or unambiguous local descriptions may establish an assessor group, but that
does not establish legal use. A generic or conflicting description is not a
match. The public MassGIS parcel feed does not include bedrooms or bathrooms;
its leads alone do not establish a market estimate. The search does not compute
a median from incomplete, unqualified leads.
