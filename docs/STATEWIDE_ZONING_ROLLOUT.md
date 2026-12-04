# Massachusetts zoning-first rollout

December 4, 2026. Release scope is all 351 municipalities. The coverage count is a source inventory, not the count of towns with a completed report. See the live `/api/coverage` endpoint.

| Base zoning source status | Municipalities | Meaning |
| --- | ---: | --- |
| Municipal GIS connector | 16 | An official municipal map can be queried; parcel matching and independently sourced current rules are still required. |
| Historical reference only | 11 | Older GIS can inform research, but is not published as current zoning. |
| No municipal base connector | 324 | A parcel, municipal site, state overlay, or assessor code may exist; none establishes current municipal base zoning. |

The 16 connected municipalities are Arlington, Boston, Brookline, Cambridge, Chelsea, Chicopee, Lynn, Newton, Northampton, Revere, Salem, Somerville, Springfield, Watertown, Wellesley, and Worcester. The zoning-first report brings the existing named map checks into the main view rather than calling them absent or complete by default. A partial, unavailable, or ambiguous result remains explicit; only a sourced rule can describe an overlay's effect. Boston Article 32 and Newton's Village Center Overlay are initial covered examples of effects, not complete overlay catalogs. The checked constraints exclude historic or split-district layers where those aren't zoning overlays. Split base districts may still prevent a single-district report.

For each additional municipality:
1. Verify agency provenance, municipal scope, dates, geometry, and actual zoning field on the official public source. Log one exact-address positive and a negative/edge case; never substitute old zoning, nearby parcels, or assessor labels.
2. Check the applicable geographic and project-conditional overlays separately, and cite current base-code and overlay effects without assuming project eligibility.
3. Keep verified legal occupancy, closest qualifying sales, costs and developer comparison separate. None is cleared by a zoning map or concept screen.

Prioritize development-sensitive and high-value corridors while keeping the whole state in scope. Brookline is connected through the [Town's official parcel zoning viewer](https://www.brooklinema.gov/1480/Find-Property-Information), with separate /9 base and /10 overlay layers. Official parcel-polygon controls include 333 Washington (G-2.0, Transit Parking) and 31 Pleasant (M-1.5, Coolidge Corner Design, Transit Parking and MBTA multifamily). The [Town Meeting results](https://www.brooklinema.gov/DocumentCenter/View/63864/2026-Special-Town-Meeting-Final-Results) show the proposed parking-minimum repeal was not moved; wait for approval/effective-date evidence before using a newly voted zoning article. Watertown's City ArcGIS OpenGov service provides independent base /17 and overlay /16 polygon queries. The layer edit date is a GIS snapshot date, not a legislative cutoff. Watertown Square base and TODO project paths are separate; map hits do not confirm flood exceptions, active frontage, or later parcel-specific amendments. The December 2 notice on 6 Riverside proposes removing TODO and is not proof of adopted removal. Keep Cambridge and Somerville as regressions rather than scope limits.
