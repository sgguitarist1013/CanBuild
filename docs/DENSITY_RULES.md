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
  and zoning GFA are not interchangeable. The Boston Article 51 and Arlington
  B5 examples in regression tests are deliberately not enabled for live parcels
  without current text, precise scope and overlay/exemption verification.
