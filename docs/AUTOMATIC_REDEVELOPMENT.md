# Automatic redevelopment screen

The property endpoint populates a preliminary for-sale redevelopment screen for Cambridge C-1 parcels where the existing geometric rule engine can produce an envelope. Other zoning coverage does not imply a usable development envelope. The default report requires no inputs. An optional manual condo tool is available on reports without an automatic estimate.

## Program and revenue

Compare the base four-story envelope and, where the parcel passes the existing lot-area screen, the conditional six-story inclusionary envelope. Each uses the upper geometric area sensitivity. Screen out replacements that shrink reported gross or living area or reduce reported units. Keep the base envelope separate from the conditional height option; do not rank the pathways by preliminary profit or floor area. The report flags projects that lose money even in the upside case. The downside case stresses costs and prices for the same program. Footprint sensitivity is calculated separately.

Allow 18% of modeled gross area for common/service space. Fit whole units using assumed interior areas of 700, 1,050, and 1,400 sq ft and a target mix of 20% one-bedroom, 50% two-bedroom, and 30% three-bedroom, as in Table 34 of the [Cambridge September 2026 study](https://www.cambridgema.gov/-/media/Files/CDD/Housing/Inclusionary/cambridgeinclusionaryhousingstudy2026.pdf). Deduct unallocated area separately. Where the modeled project has at least ten units, gross envelope reaches 10,000 sq ft, or the option is conditional on inclusionary housing, reserve whole units covering at least 20% of the modeled unit area. Gross area is a conservative screening proxy for the ordinance's residential-space trigger. Confirm the actual statutory area calculation, exemptions, bedroom distribution and project approval under the [Cambridge inclusionary program](https://www.cambridgema.gov/CDD/housing/fordevelopersandpropmanagers/inclusionarydevelopers). Restricted-unit revenue is excluded until project-specific price limits are available.

The Cambridge screen uses the [city’s FY2026 assessor database](https://data.cambridgema.gov/d/waa7-ibdu). The search is citywide because unit coordinates are often missing. The assessor database reports a unit's latest sale at the time of the release, so it may omit subsequent sales and earlier transactions. Require a residential condominium, positive living area, sale within three years, recorded book/page, and closing in the reported year built or the following year. Reject possible bundled sales and count at most one sale per shared parcel identifier in each bedroom group as a project proxy. Assessor fields do not independently verify first sale, restricted pricing, arm’s-length status, condition or concessions. For each size, use the middle half of rates when at least three registry-confirmed project proxies fall within 15% of modeled living area and match bedroom and bathroom counts. If any market-rate unit type lacks three matches, leave the sellout and budget unpriced. An incomplete query does not set the rate.

## Costs

Study Table 27 supplies the $320/sq ft wood-frame and $372/sq ft podium hard-cost benchmarks. The downside case adds 10%. Ordinary demolition/abatement, sitework, civil/offsite and utility work, escalation and contingency are separately budgeted assumptions. Design, engineering, permitting, due diligence, legal, accounting, development management, insurance, security and temporary utilities are allowances derived from the project's modeled hard costs. The screen budgets for taxes, sales-period carry and initial condo reserves by unit. It models acquisition at the midpoint of the supported as-is market estimate, plus buyer closing costs. Without an as-is estimate, the budget excludes acquisition and surplus is withheld. The assumed sales commission is 5%; marketing, closing, deeds excise and concessions use a separate allowance rather than a statutory calculation.

Financing uses the study's 7.5% construction rate and 30% equity benchmark (Table 30) with assumed fees, construction and sales periods, and draw balances. The [OCC construction lending handbook](https://www.occ.gov/publications-and-resources/publications/comptrollers-handbook/files/commercial-real-estate-lending/index-commercial-real-estate-lending.html) informs the interest reserve approach. There is no permanent loan in this for-sale case. No dedicated parking construction or subsidy is assumed. Verify site-dependent costs such as extraordinary remediation, tenant relocation, unusual foundations, offsite work and parking. These can materially change the result. Developer income tax, equity distributions and preferred returns are outside the modeled project surplus.


## Current value and project value

The main report shows the assessor-reported owner or entity and links to the assessor source when available. A reviewed deed records a particular transfer. Current title requires a fresh deed check.

The as-is market screen uses at least three distinct MassLandRecords-confirmed sales of the same assessor class that have the city's qualifying sale flag. It matches living area within 15 percent and bedrooms and bathrooms within one. It starts within 0.5 mile and widens within the municipality only to find a third qualifying sale. The range scales the selected sale prices per living square foot to the subject and rounds outward to $10,000. It does not adjust for condition, timing, or other appraisal factors. The tax assessment appears separately with its fiscal year when reported. An insufficient sample leaves the market estimate unavailable.

Potential value at completion shows gross market-rate condo sales for the selected conceptual buildout, before project costs. PlotDocket leaves automatic redevelopment unpriced for individual condo accounts and lots with multiple assessor accounts. The buildout shows total modeled gross floor area and unit count, including restricted units. Cambridge's inclusionary threshold is at least 10 units or 10,000 gross residential square feet. A six-story option also requires at least 5,000 square feet of lot area and inclusionary compliance. See the [Cambridge plan form](https://www.cambridgema.gov/-/media/Files/CDD/Housing/Inclusionary/ihpplanform.pdf) and [multifamily ordinance amendments](https://www.cambridgema.gov/cdd/projects/zoning/multifamilyhousing).

## Developer pro forma and release limits

The Cambridge redevelopment screen separates its base envelope from the conditional inclusionary height option; the latter cannot become the primary scenario based on higher proceeds. The base financial case uses the midpoint of the screened comp sellout range and normal cost allowances; the downside uses the lower sellout and stressed costs. Assumed 5% commission is separate from other disposition costs. Full pro forma cases require an as-is acquisition basis. Break-even sellout accounts for variable disposition cost, and return on cost is profit divided by all-in cost. The no-project reference is zero incremental development profit, not a forecast of rent or holding costs.

The screen is not a highest-and-best-use determination. Public release requires a verified comparison. It is not populated by the current redevelopment engine. Retention, additions/conversion, actual legal and physical eligibility, and locally validated economics must still be researched and reconciled before assigning a recommendation, including a no-project recommendation.

The comparison evaluator expects a reviewed record for each path, tied to the
confirmed parcel. A by-right candidate needs separate legal, physical,
finished-value and cost evidence plus reconciled base/downside economics on the
same as-is basis. A reviewed prohibited use or physical failure can exclude a
path; a reviewed discretionary path is kept separate. Missing pathways block
the verdict, even if a tested path is profitable. Among viable by-right
options, use base-case profit, breaking ties by downside profit then base
return on cost. Return no project only when screened options are complete and
none has positive base profit. The public gate recomputes this decision from
reviewed evidence; the preliminary envelope cannot bypass it. The live
municipal research still does not produce these reviewed option records.

## Reviewed developer comparison

A publishable report uses the independently reviewed option records, not the preliminary Cambridge rebuild screen. Each of retain/renovate, add/convert and rebuild must have parcel-specific legal and physical support or a reviewed exclusion. By-right options also require reviewed finished value and costs, reconciled base/downside economics on the same current as-is basis, and itemized costs that add to the reported total in both cases. The presentation separates excluded and discretionary paths from the ranked paths. Keeping the property as-is can be the complete result when no reviewed by-right option has positive base profit, without generating a hypothetical rebuild to fill the page. Before publication the system still recomputes all evidence checks, including lawful occupancy, operative zoning, verified constraints and as-is sales support. No live municipality automatically supplies the reviewed option records yet.

## Cambridge public cost references in an incomplete report

[Cambridge's September 2026 study, Table 27](https://www.cambridgema.gov/-/media/files/cdd/housing/inclusionary/cambridgeinclusionaryhousingstudy2026.pdf#page=40)
shares interview-based new-build hard cost inputs: wood frame $320/sf,
wood over podium and mass timber $372/sf, steel frame $520/sf. Its 15% soft-cost
input and parking inputs of $15k surface, $55k structured abovegrade and $85k
structured belowgrade per space are separate prototype assumptions. The report
does not choose a typology or apply rates to assessor living area. These inputs
are not a renovation price, a construction bid, or a total budget.

[Cambridge Inspectional Services](https://www.cambridgema.gov/inspection/buildingelectricplumbingpermits/buildingfees)
lists a $20 building permit fee per started $1,000 of construction value,
reduced to $15 for residential structures with three units or fewer, both with
a $50 minimum. The residential occupancy certificate schedule is $100 for the
first unit plus $50 for each additional unit. These reference fees are not
automatically added to the study's soft costs or the internal model's permitting
allowance. A project budget must avoid counting the same permit costs twice and
account for any distinct trade, utility, and review fees separately.

For each reviewed by-right sale option, declare `exit_strategy` as
`whole_property_sale`, `separate_condo_sales`, or `separate_lot_sales`.
Evidence must include a separate parcel-reviewed `sale_disposition`
with the corresponding conveyance finding, and the `finished_value`
record's `pricing_basis` must match the strategy. A building or occupancy
permit is not separate sale evidence. Keep rental-only programs out of
this sale comparison unless an independently reviewed whole-property exit
and matching valuation support the economics.
