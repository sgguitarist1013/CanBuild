# Massachusetts zoning-first rollout

December 4, 2026. Release scope is all 351 municipalities. The coverage count is a source inventory, not the count of towns with a completed report. See the live `/api/coverage` endpoint.

| Base zoning source status | Municipalities | Meaning |
| --- | ---: | --- |
| Municipal GIS connector | 20 | An official municipal map can be queried; parcel matching and independently sourced current rules are still required. |
| Historical reference only | 11 | Older GIS can inform research, but is not published as current zoning. |
| No municipal base connector | 320 | A parcel, municipal site, state overlay, or assessor code may exist; none establishes current municipal base zoning. |

The 20 connected municipalities are Arlington, Belmont, Boston, Brookline, Cambridge, Chelsea, Chicopee, Lowell, Lynn, Medfield, Newton, Northampton, Revere, Salem, Somerville, Springfield, Watertown, Wellesley, Worcester, and Wrentham. The zoning-first report brings the existing named map checks into the main view rather than calling them absent or complete by default. A partial, unavailable, or ambiguous result remains explicit; only a sourced rule can describe an overlay's effect. Boston Article 32 and Newton's Village Center Overlay are initial covered examples of effects, not complete overlay catalogs. The checked constraints exclude historic or split-district layers where those aren't zoning overlays. Split base districts may still prevent a single-district report.

For each additional municipality:
1. Verify agency provenance, municipal scope, dates, geometry, and actual zoning field on the official public source. Log one exact-address positive and a negative/edge case; never substitute old zoning, nearby parcels, or assessor labels.
2. Check the applicable geographic and project-conditional overlays separately, and cite current base-code and overlay effects without assuming project eligibility.
3. Keep verified legal occupancy, closest qualifying sales, costs and developer comparison separate. None is cleared by a zoning map or concept screen.

Prioritize development-sensitive and high-value corridors while keeping the whole state in scope. Brookline is connected through the [Town's official parcel zoning viewer](https://www.brooklinema.gov/1480/Find-Property-Information), with separate /9 base and /10 overlay layers. Official parcel-polygon controls include 333 Washington (G-2.0, Transit Parking) and 31 Pleasant (M-1.5, Coolidge Corner Design, Transit Parking and MBTA multifamily). The [Town Meeting results](https://www.brooklinema.gov/DocumentCenter/View/63864/2026-Special-Town-Meeting-Final-Results) show the proposed parking-minimum repeal was not moved; wait for approval/effective-date evidence before using a newly voted zoning article. Watertown's City ArcGIS OpenGov service provides independent base /17 and overlay /16 polygon queries. The layer edit date is a GIS snapshot date, not a legislative cutoff. Watertown Square base and TODO project paths are separate; map hits do not confirm flood exceptions, active frontage, or later parcel-specific amendments. The December 2 notice on 6 Riverside proposes removing TODO and is not proof of adopted removal. Keep Cambridge and Somerville as regressions rather than scope limits.

Medfield uses the Town ArcGIS publishing organization and its automated AxisGIS sync. The base layer /64 agrees with the Town's published district labels. November 30 is a GIS edit date, not an amendment cutoff. Exact controls include 459 Main (43-024, Business and Secondary Aquifer) and 45 Hospital Road (71-017, State Hospital District). The Town's MBTA layer /63 contains one geometry labeled PARC, not a complete [Article 21 map](https://ecode360.com/46024162); the other two enacted subdistricts need independent checks. The 2026 municipal [Mixed Use Overlay warrant](https://www.town.medfield.net/DocumentCenter/View/9558/2026-Town-Meeting-Warrant-Report_FINAL-FOR-PRINT?bidId=#page=85) is not used as operative zoning or parcel membership without verified final adoption and mapped boundaries. None of these map checks confirms lawful use or project capacity.

Wrentham uses the [Town-linked MapLink base map](https://www.wrentham.gov/331/Forms-Regulations). The GIS carries the multifamily and special-use overlay codes alongside the base codes, so only reviewed base codes are accepted. Watershed, mapped Zone II, floodplain and special-use checks stay separate. Zone II does not cover the full local Aquifer Protection District. The State atlas independently checks the Elysium and Ledgeview multifamily geography. The Town [confirmed that Article 10 passed](https://wrentham.gov/DocumentCenter/View/5552/In-Town-News---November-2025#page=11) and the [December 12, 2025 determination](https://www.mass.gov/doc/mbta-communities-district-compliance-letters/download#page=461) confirms EOHLC compliance; neither clears a project's design or permits. Exact controls include 30 Ledgeview (C-3 and a mapped Ledgeview overlay, with separate watershed and floodplain flags), 430 Franklin (R-30, no intersecting State atlas multifamily district), and 155 Elysium (R-87 and mapped Zone II, not in the checked multifamily district). The direct Town and statewide assessor polygons can return different edge hits for the same parcel; a missing hit does not clear the governing boundary. A unique, exact Wrentham civic address can use the Town parcel polygon when the statewide geometry is unavailable; historical joined assessor fields are not used. On the Town polygon, 78 Elysium is R-87 with only 15.8% in the separately mapped Elysium multifamily district. Long public ArcGIS Online polygon reads use the documented form POST to the layer /query endpoint; a failed or partial response remains unavailable. Commercial or residential base codes do not settle the separate review path. Partial intersections and the absence of a mapped hit are not approvals. No modeled or permitted yield is reported.

Belmont uses the [Town GIS hub](https://maps.belmont-ma.gov/) and the Town's public OpenGov zoning join. Layer /10 is a **tax-parcel flag**, not independent district boundaries. Its result requires one fee record with both the selected parcel's exact MassGIS LOC_ID and map lot, and a reviewed district code. The Town edit date does not prove current allowed use or rule out split zoning. Separate intersection checks cover the Town multifamily polygons, named overlays, Center and Gateway form-based parcel flags, historic districts, and mapped FEMA A/AE. Boundary touches may return nearby district labels. Use the [Town-published bylaws and regulating plans](https://www.belmont-ma.gov/359/Zoning-By-Laws-Map), including separately approved Sections 10/10A. Do not treat the Hill's Crossing draft or November warrant proposals as current usable rights. The parcel flag, a mapped overlay, and a lawful building program are distinct.

Lowell uses the [City's public zoning map](https://gis.lowellma.gov/public/) and separately checks base polygons (/7), artist (/1), Smart Growth (/2), local multifamily (/4), and Historic Board districts (/6). January 29, 2026 is an edit date, not a legislative cutoff. Positive polygon controls are 375 Merrimack (UMU, local MFOM and Downtown Lowell Historic District) and 246 Market (DMU). The City parcel map still returns TMF at 121, 125, 129 and 135 Branch Street; the [adopted ordinance and parcel exhibits](https://www.lowellma.gov/AgendaCenter/ViewFile/Item/31749?fileID=73166#page=1) and [unanimous Council adoption, item 4.2](https://www.lowellma.gov/AgendaCenter/ViewFile/Minutes/_08122025-3572#page=3) document a TMU extension over those four lots. The app withholds a single reconciled base district, keeping the conflicting map value and the adoption record separate and requiring exact civic address and parcel IDs. This is a specific verified discrepancy, not a citywide amendment audit. The published [§5.1](https://code-next.communityscale.io/lowell-ma/290/adopted/#5.1) base references and [§9.8](https://code-next.communityscale.io/lowell-ma/290/adopted/#9.8) local overlay density reference are different rules. Neither yields a verified project unit count. Hamilton Canal parcels additionally need their separate form-based code and latest subdistrict map, which are not checked by these overlay queries.

For an exact verified parcel without a local base map, PlotDocket can still show the [MassGIS Section 3A Atlas](https://www.mass.gov/info-details/massgis-data-mbta-communities-3a-district-atlas). It names material polygon intersections and distinguishes partial from near-full mapped coverage. A negative only applies to this published compliance layer; unavailable or malformed data is not a negative. This does not increase the base-map tally or establish current local rules, approval, dwelling units, or project value. The address report does not query the Atlas's separate modeled capacity layer.

Two State-map review controls: Somerville's dissolved Neighborhood Residential feature 274NR contains a self-touching ring. For that feature only, parcel-local validation allows an area-preserving Polygon repair; at 9 Gorham the coverage remains a State NR geography match, not the separate Affordable Housing Overlay. Lexington's [Town bylaw §7.5](https://www.lexingtonma.gov/DocumentCenter/View/17385/2026-Zoning-Booklet-ATM-pdf?bidId=#page=86) requires the entire lot to be in the local overlay, the owner's election, and Planning Board site plan review. A partial or near-full State map result does not establish that path. At 16 Clarke, the [Town documents a project-specific zoning freeze](https://lexingtonma.gov/2532/16-Clarke-Street---Village-Multi-Family-) although the current State layer returns no hit. Neither result establishes a general entitlement or current unit count.

For the separate Lowell [1190 Pawtucket ordinance and map exhibit](https://www.lowellma.gov/AgendaCenter/ViewFile/Item/31748?fileID=73165#page=1), [Council minutes item 4.1](https://www.lowellma.gov/AgendaCenter/ViewFile/Minutes/_08122025-3572#page=2) confirm adoption of the SMU extension over the named property. At the exact parcel F_691824_3058089 the initial live query did not corroborate a single district; report the adoption and independent overlays without asserting that the current map showed SSF. The older district named in the ordinance must not be presented as an observed map value. Preserve usable local overlay results when the base query fails.

### Malden: official GeoPDF, historical reference only

The [FY2026 City map](https://www.cityofmalden.org/DocumentCenter/View/10358/FY2026_Zoning_Mappdf) was generated Aug. 6, 2025 and references July 8, 2025. The indexed geometries are derived from the vector fills and embedded projection (NAD83 Massachusetts Mainland US survey feet). This is not republished as operative zoning. Run `python scripts/extract_malden_zoning.py official.pdf static_data/malden_fy2026_zoning.json.gz` with PyMuPDF, Shapely and GDAL installed to reproduce the extract. The source hash is checked before parsing; no PDF library or remote map request is needed at runtime. Bézier arcs are flattened, even-odd holes preserved, and the legend and unsupported RQ2 pattern area removed. Local overlays are not derived from the map, and separately published State atlas coverage does not fill that gap.

Exact controls match 1 Salem (75-272-209) and 15 Ferry (75-272-211) to the city's historical Central Business fill, and 15 Andrew (166-550-13) to Residence A, independently confirmed by the [February 2026 site-plan decision](https://www.cityofmalden.org/ArchiveCenter/ViewFile/Item/908#page=1). The [May 13, 2026 Planning Board agenda](https://www.cityofmalden.org/AgendaCenter/ViewFile/Agenda/_05132026-4257#page=1) names Industrial 1 for 471–473 Eastern (97-427-708) and Highway Business for 36–54 Broadway (125-481-103). Both are intentionally withheld by the map-only check: the assessor polygons run to or slightly beyond the extracted boundaries despite over 99% overlap. The screen requires the entire parcel and a roughly 10-foot margin to be in a single classified fill with no competing fill. Official parcel decisions take precedence over the historical map as regulatory evidence; they do not automatically establish other parcels' rights or current overlays. [Council Paper 418-23](https://cityofmalden.legistar.com/LegislationDetail.aspx?GUID=D4E2E6D8-FBF6-49A0-8365-0E81688751BE&ID=6413072) and any subsequent adopted map changes should be audited before enabling current local overlay or zoning rules.

The signed [418-23 parcel schedule](https://www.cityofmalden.org/DocumentCenter/View/7847/CCP-418-23-MBTA-Zoning-Ordinance-FINAL#page=15) adds a separate exact overlay finding for the 190/205/215 Pleasant parent, 51-275-510. MMUD is a mixed-use path, not blanket residential-only zoning. Its published §12.12.400.2 table lists 400 sq ft of site area per dwelling and 250 sq ft usable open space per dwelling; do not substitute an assessor record for eligible lot area, an individual condo's rights, site fit or approved capacity.

[Signed 171-25](https://www.cityofmalden.org/DocumentCenter/View/11093/CCP-171-25-MBTA-CZ-Ord-Amendments-ORD#page=1) is shown separately for exact MD1 parcels. It removes 151-627-770, adds 185-575-508/510/513 and adds only part of 185-575-506. It removed the districtwide development cap, not the MD1 table’s 1,200 sq ft lot-area-per-dwelling figure, and deleted the original State-approval effective-date conditions for both overlays. State map queries at 18 Rock (185-575-513) and 22 Granite (185-575-508) returned only small slivers after several attempts; report both if available, not a whole-lot determination or a silent rollback of the local amendment. The separate [EOHLC determination](https://www.cityofmalden.org/DocumentCenter/View/11092/EOHLC-Malden---Determination-of-Compliance-2025611) is citywide. The [final November 10, 2026 Council record](https://cityofmalden.legistar.com/MeetingDetail.aspx?GUID=46E70697-C031-4208-87C3-0A9AF359F486&ID=1460173&Options=info%7C&Search=) shows both inclusionary papers ordained; no new affordability or bonus assumptions are applied until the operative project requirements are checked. No change to the municipal source tally.

Explicit Malden addresses can fall back to a unique, exact MassGIS civic FEE match when a road-point geocoder cannot resolve the parcel. The fallback rechecks municipality, house and street, both parcel identifiers, projected geographic bounds and usable projected polygon; it does not adopt a neighboring lot, a same-number alternative or assessor building claims. Placeholder `0 State Highway` does not select one of the two different lots.

The official Malden §12.12.300 history links signed November 2026 335-26 and 335A-26, both mayor-approved November 12. The preview separates the citywide net-add trigger from the 10% affordable-share basis (total units excluding eligible incentive units). The incentives are a separate source and are not enabled by the parcel screen. A permit, lease or underwritten unit count still needs project facts.

### Framingham: exact signed orders, not a citywide connector

[Order 2026-004-003](https://www.framinghamma.gov/DocumentCenter/View/55266#page=1) extended Business from the majority of 33 Dinsmore Avenue (103-23-6171) into its remainder, and into **only part** of 31 Valentine Road (103-22-1218). Both assessor flags currently say B, which does not resolve the split. [Order 2026-003-003](https://www.framinghamma.gov/DocumentCenter/View/55094#page=2) rezoned 1 Clark’s Hill Lane (122-18-8290) to PRD and established a Special Reuse Permit path for mixed use. The older assessor R-1 flag is not treated as current. The same order names roadway and unnumbered Everitt Avenue land; neither is returned as an invented civic address. The nearby multi-account 129-27-3816 parcel does not inherit the order. Dated facts require exact verified civic address and both parcel IDs; they do not promote coverage, clear other overlays or support a pro forma.
The exact civic MassGIS fallback also runs for explicitly requested Framingham addresses, using the same bounded street/house query and uniqueness guard. It does not require the geocoder to recognize a private road or a new address, and it cannot pick a property without a usable civic number.

### Marlborough: combined base/overlay layer + actual decision

The [City's published AxisGIS zoning layer](https://services3.arcgis.com/bpeS3swje8g57sok/arcgis/rest/services/Custom_Layers/FeatureServer/52)
was edited July 30, 2026. Its 95 polygons encode both `CODE` and
`BASE_ZONE`; an overlay code is not a base district. The app matches both
parcel keys to the [City's own fee parcel layer](https://services3.arcgis.com/bpeS3swje8g57sok/arcgis/rest/services/AxisGISDataSync/FeatureServer/155),
reconciles that geometry with the selected parcel, intersects real area
and dissolves duplicate rows. It withholds the base when codes conflict
or material coverage is split; an overlay finding does not clear any
other local layer.

At **343 Forest** (100-15 / M_193020_897955), two duplicate Ames Village
rows cover one parcel. The report shows **A-3** plus the adopted Ames overlay
once. The [ordinance](https://ecode360.com/MA1056/laws/LF2553087.pdf#page=2)
provides a special-permit path, not a 90-unit parcel allowance. The [April
27 actual Council decision](https://marlborough-ma.gov/AgendaCenter/ViewFile/Minutes/_04272026-2510#page=10)
denied the two-building, 90-unit proposal; the draft grant in the agenda is
not operative. The [September City Solicitor memo](https://marlborough-ma.gov/AgendaCenter/ViewFile/Agenda/_09282026-2683?packet=true#page=33)
documents related Land Court litigation. A later case disposition or grant
was not verified. At **140 Main** (70-136 / M_196063_899568), the map shows
**MV** and no Ames overlay. Map linkage is not verified current entitlement,
an occupancy finding or completed developer analysis.

### Natick: approved partial map references, not a current town map

The [October 23, 2025 final Town Meeting vote](https://www.natickma.gov/DocumentCenter/View/20933/2025-FATM-October-23-Session-2#page=28)
adopted Article 24 Motions A–C. The [signed Attorney General decision](https://www.natickma.gov/DocumentCenter/View/21376/2025-FATM-AGO-Determination#page=6),
case 12109 dated February 17, 2026, approves Article 24 and its map, except
for the disapproved S1/S4/S5 prohibitions on large and small home child
care. The packet starts with the Town Clerk’s public notice.

The app cites [Motion C](https://www.natickma.gov/DocumentCenter/View/20621/Corrected-2025-FATM-Article-24-Motions)
only at five exact FY2027 MassGIS civic FEE parcels: 3 Lowell Road (rear
and specified frontage), 1/3/7 Lenox Street (rear only), and 254 North
Main Street (Lowell Road frontage only). The first four changes apply
Residential Single A only to the named portions. At 254 North Main, the
motion gives the same C-II code to “Commercial-II” and “Limited
Commercial-II”; the report flags the conflicting labels without guessing
the frontage district. No affected square footage, whole-lot district,
active local overlays, or unit yield is established. Unrelated or
inexact civic parcels do not inherit the evidence. The Town’s March 17,
2025 PDF predates the change: no townwide status is promoted based on it.

### Concord: posted Baker Avenue overlay on one shared condominium parent

[Case 12257, the Town Clerk’s posting and adopted Article 33](https://concordma.gov/DocumentCenter/View/63339)
are separate from the August 3, 2026 EOHLC compliance letter. Approved
§7.11.7 applies the §7.2 floodplain procedures and standards through
Planning Board site plan review for eligible §7.11.3.2 multifamily uses;
this does not clear floodplain or other overlays. The Town’s [published
April 2026 bylaw](https://concordma.gov/DocumentCenter/View/1394/Zoning-Bylaw---Full-Document#page=68)
shows the Subdistrict 4 dimensional standards independently from any
modeled parcel capacity.

At 707 and 708 Concord Greene, the exact civic records share fee parcel
3809-101-71 and MassGIS location F_687283_2991627. The May 19, 2026 State
Atlas 67BAA4 polygon overlaps almost all of that parent; this is not an
individual condominium lot or proof of rights to redevelop the parent.
The State query selects candidates with a short bounding envelope and
tests the complete polygons against the actual selected parcel, not
against the envelope. No result promotes an unverified Concord base
district or clears other overlays.

### Beverly: City base map and separately checked named overlays

The [City's mapped zones](https://www.beverlyma.gov/182/City-Maps) link
to a public ArcGIS service: layer 31 base, 21 overlay and 5 City parcels.
The base and overlay data edits are dated August 13, 2025 (not the later
service-wide edit). The report reconciles parcel ID, location ID,
civic label and both mapped boundaries before presenting City zoning.
City parcel zoning flags do not override the base polygon layer.
An Essex Street alias disagreement with the municipal address is withheld.

The exact controls distinguish 28 Bartlett (RMD with the local MBTA
overlay and a separate National Register district), 43 Wallis (RHD
with local MBTA), 131 Rantoul (CC with Mandatory Mixed Use and partial
Depot Parking; no positive local MBTA area), and 191 Cabot (CC2 with
a National Register district). The two residential standards in
[§300-140](https://ecode360.com/46249000) are conditional code
references, not project yield. Unmapped or unverified overlays and
the separate State Atlas never supply missing local clearance.
