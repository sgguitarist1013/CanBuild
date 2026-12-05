# Zoning unit capacity and minimum lot tests

The app separates dimensional density, building-type limits, existing lawful
occupancy, and site fit. Nothing in the area-only screen verifies an entitlement
or allows a pro forma to pass its evidence checks.

* Cambridge Residence C-1: [Ordinance 2025-1, Table 5-1 and footnote (2)](https://www.cambridgema.gov/-/media/files/cdd/zoningdevel/amendments/2024/multifamilyhousing/250210ord20251multifamilyhousingzoningpetitionpartoneordainedasamendedfeb102025final.pdf#page=16) removes the
  residential lot-area-per-unit limit from the base rule. The separate 5,000 sf
  minimum is for the qualifying six-story inclusionary path. The address report
  compares the unrounded assessor lot area and polygon area against that minimum;
  missing or straddling measurements don't support a six-story massing screen.
  Neither GIS value is a survey.
* Somerville Neighborhood Residence: 3 in a detached triple-decker is a limit
  for that type, not a lot-wide count, a lot-area-per-unit divisor, or evidence
  of the lawful existing units.
* Area-per-unit arithmetic can handle either a simple minimum area per unit or
  a base area and unit count with an increment for each additional unit. Lot area
  and zoning GFA are not interchangeable. The Boston Article 51 example in regression tests is not enabled
  for live parcels without precise scope and overlay/exemption verification.

### Boston Allston–Brighton proof of scope (not a live density rule)

Boston's current GIS returns lowercase field names. District coverage must bind
the article, neighborhood and subdistrict, not just a short name shared by
separate zoning articles. Verified municipal geometry recovered Article 51
3F-5000 at 152, 148 and 144 Strathmore Road, while 160 Strathmore Road was MFR-1.
City assessor lot observations at 152 (8,000 sq ft) and 148 (6,768 sq ft) bracket
the published 7,500 sq ft threshold, but do not establish either site's legal
lot area or project unit yield.

The City's published [Table D](https://www.bostonplans.org/getattachment/219fb7a1-90ac-4f11-81dc-14ecd99bddda#page=101)
has separate rows for attached forms and other dwellings. In 3F-5000 the
other-dwelling row starts at 5,000 sq ft for one or two units, plus 2,500 for a
third, before other constraints. [Section 51-7](https://www.bostonplans.org/getattachment/0579df91-224e-4dde-8fbb-fecc84988332#page=4)
limits a single building to three units, regardless of area arithmetic; that
is not a parcel-wide entitlement. The City's [April 2026 hearing agenda](https://www.boston.gov/sites/default/files/file/2026/03/ZBA%204.7.2026%20Agenda%20w.%20Advisory.pdf#page=3)
identified both additional lot-area and separate use, open-space, dimensional,
parking and multiple-building issues with a six-unit proposal at 140 Strathmore,
associated with 1863 Commonwealth. The agenda is not a final decision and its
application-lot acreage is not the assessor measurement. Continue to require
applicable ordinance edition and overlays, building type, lawful lot geometry
and independent current occupancy evidence before a live result. No lot-area
divisor, building count or approved unit count follows from a GIS label.

For a detached triple-decker in Somerville NR, the City's adopted Ord. 2023-23
redline in [File 23-1198](https://somervillema.legistar.com/View.ashx?GUID=92451B2E-15F8-4E7E-BC43-4AF8FC152038&ID=12473641&M=F#page=21)
leaves the driveway-based 34 or 36 ft lot-width standards but strikes the old
80 ft minimum lot depth for that type. The next page leaves three stories and
three units in the building but strikes the separate per-lot unit maximum.
The application shows selected baseline constraints as review inputs, not as
a site-fit result, and links the City's codified contextual setback and
building-type rules. At 9 Gorham the 43.5 ft assessor street frontage label
does not establish a measured zoning lot width. The baseline table does not
settle project-specific relief, redevelopment or the lawfulness of either
existing building. [City file 26-1259](https://somervillema.legistar.com/LegislationDetail.aspx?GUID=D494A63F-C86E-4366-8CF8-8D260B88F26C&ID=8203321)
now records Council ordainment November 24, 2026 and mayoral approval
December 3. The [revised redline, p. 6](https://somervillema.legistar.com/View.ashx?GUID=C473396B-9F72-400E-B872-748EE382BDD8&ID=16161916&M=F#page=6)
strikes the former two-foot ground-story elevation minimum for detached
triple-deckers. Page 7 also strikes the Neighborhood Residence privacy
guideline about raising the ground floor. Three stories and three units
remain in the detached-triple-decker table; no additional density, legal
occupancy, or replacement entitlement follows. Do not infer a floor level,
flood compliance, accessibility compliance or parcel approval, or treat
file 26-1579's proposed overlay as adopted. The preview displays the legal
file status and the reviewed redline only when both votes and that exact
attachment still match.

For an exact mapped Arlington B5 lot, the [Town B5 dimensional table](https://www.arlingtonma.gov/home/showpublisheddocument/43413/638708146634130000#page=72)
sets 20,000 sq ft minimum lot area, 550 sq ft of lot per dwelling and 100 ft
frontage for the townhouse/apartment building row, not the mixed-use rows.
The [general area rule](https://www.arlingtonma.gov/home/showpublisheddocument/43413/638708146634130000#page=48)
allows qualifying contiguous land under one ownership in one district. The preview
only tests the selected parcel, uses independent unrounded assessor and polygon
estimates and withholds a positive whole-unit area screen if the two disagree or
the [Town overlay layer](https://services2.arcgis.com/s1Sh73K7qtP9JdrG/arcgis/rest/services/Zoning_and_Overlay_Districts/FeatureServer/0)
is unavailable or intersects the lot. Section 5.8.4(D) does not apply the B5
divisor to a qualifying development that elects the multifamily overlay path.
A map hit may be partial; neither a hit nor a miss is a legal determination.
No development scenario, frontage measurement or occupancy is inferred.

### Cambridge C-1 developer review, checked Dec. 2, 2026

- [Ordinance 2025-1, Table 5-1 footnote (37)](https://www.cambridgema.gov/-/media/files/cdd/zoningdevel/amendments/2024/multifamilyhousing/250210ord20251multifamilyhousingzoningpetitionpartoneordainedasamendedfeb102025final.pdf#page=22)
  triggers neighbor notification only when the building exceeds **both** three
  stories and 35 ft above grade and needs neither a Planning Board advisory
  consultation nor a Planning Board special permit. That means a four-story
  concept does not establish the trigger without a grade/height measurement.
  The sign is posted at least 20 days starting at least 10 days ahead of the
  meeting. The permit packet documents notice and nonbinding feedback.
- [City permit guidance](https://www.cambridgema.gov/en/services/buildingpermits)
  calls for City Council approval of a new or enlarged curb cut before the
  building permit. A curb cut does not quantify space for cars. The normal
  [Article 6 R2 bike screen](https://library.municode.com/ma/cambridge/codes/zoning_ordinance?nodeId=ZOOR_ART6.000OFSTPALORENICULACOTHTR)
  for a nine-unit newly constructed multifamily building is nine long-term and
  one short-term space (round the 0.9 up), before any approved modification.
  That is a design input, not proof of an accessible layout or an approved project.
- City [climate-resilience requirements](https://www.cambridgema.gov/cdd/zoninganddevelopment/sustainabledevelopment/climateresiliencezoning)
  distinguish Green Factor from open space, flood elevations and protected
  floor elevations. Proposed occupiable basement space can require flood
  review even when excluded from zoning GFA. The 21–23 Hunting concept has no
  finished site plan, use determination for a basement, or compliance sign-off.

### Cambridge parcel flood lookup (FloodViewer 2025)

The City [FloodViewer](https://www.cambridgema.gov/services/floodmap) and its
[promulgated final parcel table](https://www.cambridgema.gov/-/media/files/publicworksdepartment/stormwatermanagement/floodviewerupdate2025/fv2025_parcels_final20251104.pdf#page=241)
list the same record for 21–23 Hunting (36-13, indexed as 21). On Dec. 2 the
2070 10% annual chance elevation was 21.2 ft and the 1% annual chance elevation
was 23.3 ft; modeled ground was 20.8–22.2 ft. All are feet above Cambridge City
Base, not NAVD88. The City uses the higher applicable precipitation or
sea-level-rise/storm-surge projection separately for each probability. These
are model and regulatory reference elevations, not a survey or finished-floor
design. Under Section 22.84, covered occupiable space generally needs
10% protection; habitable residential space needs 1% protection. Confirm exact
project coverage, protective design, and exceptions separately; no inference of
a legal or saleable basement.

For an address-verified Cambridge C-1 report, the collapsed development checks
can query the City's published FloodViewer layer without delaying parcel or zoning
lookup. Match the current City address and parcel first, then verify the City's
parcel ID and civic label (one verified endpoint of a civic range is allowed).
An explicit City N/A remains an unlisted level, never zero. A missing exact row
does not show that a property has no flood risk. Nothing from this screen enters
the pro forma or overrides FEMA, building-code requirements, or DPW review.

### Cambridge demolition review and Hunting Street's historical structure

The exact FY2027 City assessor row for 36-13 reports a build year of 1873. The
[1964 Cambridge Historical Commission inventory](https://cdash.cambridgema.gov/files/large/d1eb317eff31170e4ff8a3f127896c4566405ba1.jpg)
for 21–23 Hunting shows a historical two-story residential double and carries
an 1873 handwritten note alongside other approximate date annotations. The
old structure and historical use are separate from any more recent permit
project. Neither source establishes what currently stands, a legal unit count,
a landmark designation, or a demolition approval.

[City demolition review guidance](https://www.cambridgema.gov/historic/districtshistoricproperties/demolitionreview)
describes citywide review of proposed demolitions involving buildings over
50 years old. A Commission finding of significance and preferred preservation
can delay demolition for 12 months; age is not itself a delay or prohibition.
The permit and preservation record must be reconciled before pricing a
rebuild schedule or treating a building as eligible for demolition.

### Somerville Urban Residence apartment building: lot tier, GFA calculation

For exact City-mapped UR parcels, [§3.2.10's published table](https://online.encodeplus.com/regs/somerville-ma/doclibrary.aspx?id=e60bca3d-d8c8-4951-84d0-e7d0655439db#page=5)
is a base reference for the Apartment Building type, not Apartment House
or the Neighborhood Residence detached triple-decker. A lot under 5,000
sq ft uses the 1,500 factor; a lot of 5,000 sq ft or more uses 1,125.
The 875 alternative requires both Net Zero Ready and LEED Platinum
Certifiable conditions; the tool does not assume those.

[§2.4.5.b.vii](https://online.encodeplus.com/regs/somerville-ma/ereader/20231004somervillemazoningordinance/files/basic-html/page50.html)
uses building gross floor area, not lot area, in the numerator. The
[next page](https://online.encodeplus.com/regs/somerville-ma/ereader/20231004somervillemazoningordinance/files/basic-html/page51.html)
excludes underground structured parking gross area and above-ground
structured parking net area, then rounds a fractional result up. Current
assessed area and an estimated envelope are not the input. The plan
at [181 Pearl Street](https://s3.amazonaws.com/somervillema-live/s3fs-public/2025-07/PearlSt181_SitePlan_2025-05-05.pdf#page=1)
independently illustrates the rounding idea (3,572 ÷ 1,500 → 3) in its
own different district/variance context, not as a UR approval or evidence
for a particular subject. Test the rule's exact thresholds independently
from other districts that round down. Display the code basis only, until
an eligible design, lawful lot size, zoning GFA, building type, later
amendments and overlay checks are independently supported. Numerator,
building type and approved occupancy must never be inferred from the
current assessor count.
