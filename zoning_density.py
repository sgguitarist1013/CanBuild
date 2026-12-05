"""Dimensional screens, not entitlements or estimates of existing units.

Callers must first check the operative text, exact district, use and building
type, overlays, exemptions, and the code's definition of the area used.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction


CAMBRIDGE_C1_SOURCE = "https://www.cambridgema.gov/cdd/projects/zoning/multifamilyhousing"
CAMBRIDGE_C1_INCLUSIONARY_MIN_LOT_SQFT = 5000
_CAMBRIDGE_2025_AMENDMENTS = ("https://www.cambridgema.gov/-/media/files/cdd/zoningdevel/"
                              "amendments/2024/multifamilyhousing/")
CAMBRIDGE_C1_TABLE = (_CAMBRIDGE_2025_AMENDMENTS +
    "250210ord20251multifamilyhousingzoningpetitionpartoneordainedasamendedfeb102025final.pdf")
CAMBRIDGE_OPEN_SPACE_ORDINANCE = (_CAMBRIDGE_2025_AMENDMENTS +
    "250210ord20252multifamilyhousingzoningpetitionparttwoordainedfebruary102025finalpubli.pdf")
CAMBRIDGE_IHP_FORM = "https://www.cambridgema.gov/-/media/files/cdd/housing/inclusionary/ihpplanform.pdf#page=2"
CAMBRIDGE_ARTICLE_6 = ("https://library.municode.com/ma/cambridge/codes/zoning_ordinance"
                       "?nodeId=ZOOR_ART6.000OFSTPALORENICULACOTHTR")
CAMBRIDGE_CLIMATE_DESIGN = ("https://www.cambridgema.gov/cdd/zoninganddevelopment/"
                            "sustainabledevelopment/climateresiliencezoning")
CAMBRIDGE_IHP_MIN_UNITS = 10
CAMBRIDGE_IHP_MIN_RESIDENTIAL_GFA = 10_000
CAMBRIDGE_IHP_NET_FRACTION = Fraction(1, 5)

ARLINGTON_BYLAW = "https://www.arlingtonma.gov/home/showpublisheddocument/43413/638708146634130000"
ARLINGTON_MFO_SOURCE = ARLINGTON_BYLAW + "#page=98"
SOMERVILLE_UR_APARTMENT_TABLE = ("https://online.encodeplus.com/regs/somerville-ma/doclibrary.aspx"
                               "?id=e60bca3d-d8c8-4951-84d0-e7d0655439db#page=5")
_SOMERVILLE_DENSITY_MEASUREMENT_BOOK = ("https://online.encodeplus.com/regs/somerville-ma/ereader/"
                                      "20231004somervillemazoningordinance/files/basic-html/")
_SOMERVILLE_UR_LOT_TIER = 5000
_SOMERVILLE_UR_FACTORS = (1500, 1125, 875)


def _area(value):
    # Preserve sub-foot boundaries. A missing, invalid or boolean measurement
    # is not a zero-area site. Use exact rational math for the floor operation.
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal, str)):
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    if not number.is_finite() or not 0 < number <= 1_000_000_000 or number.as_tuple().exponent < -18:
        return None
    return Fraction(number)


@dataclass(frozen=True)
class AreaPerUnitRule:
    basis: str
    area_per_additional_unit_sqft: int
    base_units: int = 0
    base_area_sqft: int = 0
    minimum_site_area_sqft: int = 0

    def __post_init__(self):
        if (self.basis not in {"lot_area", "zoning_gfa"}
                or type(self.area_per_additional_unit_sqft) is not int
                or self.area_per_additional_unit_sqft <= 0
                or any(type(x) is not int or x < 0 for x in (
                    self.base_units, self.base_area_sqft, self.minimum_site_area_sqft))
                or bool(self.base_units) != bool(self.base_area_sqft)
                or (self.basis != "lot_area" and self.minimum_site_area_sqft)):
            raise ValueError("Invalid area-per-unit screen")

    def area_only_ceiling(self, area_sqft, *, measured_basis):
        """Whole units under this one area rule; not an overall unit count.

        None means the input cannot be used. Zero means the minimum was not
        met or the measured area was not enough for one unit under this rule.
        """
        area = _area(area_sqft) if measured_basis == self.basis else None
        if area is None:
            return None
        if area < max(self.base_area_sqft, self.minimum_site_area_sqft):
            return 0
        return self.base_units + (area - self.base_area_sqft) // self.area_per_additional_unit_sqft


def minimum_lot_area_screen(minimum_sqft, *observed_lot_areas):
    """Approximate lot-area checks, not proof of eligibility or site fit."""
    threshold = _area(minimum_sqft)
    observed = [_area(value) for value in observed_lot_areas]
    if threshold is None or not observed or any(value is None for value in observed):
        return "unresolved"
    outcomes = {area >= threshold for area in observed}
    if len(outcomes) > 1:
        return "sources_disagree"
    return "at_or_above_threshold" if True in outcomes else "below_threshold"


def somerville_ur_apartment_density_reference():
    """Published base table; no case-specific GFA, bonus, or yield asserted."""
    below, at_or_above, certified = _SOMERVILLE_UR_FACTORS
    return {
        "basis": "somerville_ur_apartment_building_gfa",
        "section": "§3.2.10",
        "lot_tier_sqft": _SOMERVILLE_UR_LOT_TIER,
        "gfa_factor_below_lot_tier": below,
        "gfa_factor_at_or_above_lot_tier": at_or_above,
        "gfa_factor_for_verified_energy_and_leed": certified,
        "source_url": SOMERVILLE_UR_APARTMENT_TABLE,
        "calculation_url": _SOMERVILLE_DENSITY_MEASUREMENT_BOOK + "page50.html",
        "exclusions_url": _SOMERVILLE_DENSITY_MEASUREMENT_BOOK + "page51.html",
    }


def somerville_ur_apartment_area_only(zoning_lot_area, adjusted_project_gfa, *,
                                    applicable_base_rule_verified=False,
                                    energy_and_leed_verified=False):
    """Arithmetic reference, not a fit or permission; never feed assessor/building areas.

    Caller must verify UR apartment-building scope and measured project zoning GFA,
    net of the ordinance's underground gross and above-ground net structured
    parking exclusions. Do not use a forecast floor plate or built area as this GFA.
    """
    lot, gfa = _area(zoning_lot_area), _area(adjusted_project_gfa)
    if applicable_base_rule_verified is not True or lot is None or gfa is None:
        return None
    below, at_or_above, certified = _SOMERVILLE_UR_FACTORS
    factor = (certified if energy_and_leed_verified is True else
              at_or_above if lot >= _SOMERVILLE_UR_LOT_TIER else below)
    return -(-gfa // factor)


def cambridge_inclusionary_threshold(proposed_units, residential_gfa, *, aggregation_reviewed=False):
    """Numeric project screen only; inputs follow City form lines 5.d and 6.d."""
    units = proposed_units if type(proposed_units) is int and proposed_units >= 0 else None
    area = _area(residential_gfa)
    flags = []
    if units is not None and units >= CAMBRIDGE_IHP_MIN_UNITS:
        flags.append("dwelling_units")
    if area is not None and area >= CAMBRIDGE_IHP_MIN_RESIDENTIAL_GFA:
        flags.append("gross_residential_floor_area")
    if flags:
        return "threshold_met", flags
    if units is None or area is None:
        return "missing_project_totals", flags
    if aggregation_reviewed is not True:
        return "below_on_inputs_aggregation_unreviewed", flags
    return "below_numeric_thresholds", flags


def cambridge_c1_base_reference(assessor_area_sqft, polygon_area_sqft):
    return {
        "basis": "no_base_residential_lot_area_per_unit",
        "source_url": CAMBRIDGE_C1_SOURCE,
        "inclusionary_min_lot_sqft": CAMBRIDGE_C1_INCLUSIONARY_MIN_LOT_SQFT,
        "dimensional_reference": {
            "base_max_stories_above_grade": 4,
            "base_max_height_ft": 45,
            "base_front_setback_ft": 10,
            "base_side_or_rear_setback_ft": 5,
            "open_space_pct_of_lot": 30,
            "private_pct_of_required_open_space": 50,
            "permeable_pct_of_required_open_space": 50,
            "source_url": CAMBRIDGE_C1_TABLE + "#page=14",
            "footnotes_url": CAMBRIDGE_C1_TABLE + "#page=16",
            "open_space_url": CAMBRIDGE_OPEN_SPACE_ORDINANCE + "#page=3",
        },
        "development_review_reference": {
            "application_scope": "new_multifamily_base_path_only",
            "notice_stories_strictly_above": 3,
            "notice_height_ft_strictly_above": 35,
            "notice_sign_days_total": 20,
            "notice_sign_days_before_meeting": 10,
            "notice_ordinance_url": CAMBRIDGE_C1_TABLE + "#page=22",
            "notice_city_url": ("https://www.cambridgema.gov/cdd/zoninganddevelopment/"
                                "developmentreview/residentialneighbornotification"),
            "bike_source_url": CAMBRIDGE_ARTICLE_6,
            "bike_schedule_url": CAMBRIDGE_C1_TABLE + "#page=25",
            "climate_url": CAMBRIDGE_CLIMATE_DESIGN,
            "curb_cut_url": "https://www.cambridgema.gov/en/services/buildingpermits",
        },
        "inclusionary_project_thresholds": {
            "minimum_dwelling_units": CAMBRIDGE_IHP_MIN_UNITS,
            "minimum_gross_residential_sqft": CAMBRIDGE_IHP_MIN_RESIDENTIAL_GFA,
            "affordable_percent_of_dwelling_unit_net_floor_area": int(100 * CAMBRIDGE_IHP_NET_FRACTION),
            "source_url": CAMBRIDGE_IHP_FORM,
        },
        "approximate_lot_area_screen": minimum_lot_area_screen(
            CAMBRIDGE_C1_INCLUSIONARY_MIN_LOT_SQFT, assessor_area_sqft, polygon_area_sqft),
    }

# Limited to the B5 townhouse/apartment row, never mixed use or an overlay proposal.
_ARLINGTON_B5_APARTMENT = AreaPerUnitRule("lot_area", 550, minimum_site_area_sqft=20_000)


def arlington_b5_base_reference(assessor_area_sqft, polygon_area_sqft, overlay_screen):
    result = {
        "basis": "arlington_b5_base_lot_area_per_unit",
        "building_type": "Townhouse or apartment building",
        "minimum_lot_sqft": _ARLINGTON_B5_APARTMENT.minimum_site_area_sqft,
        "lot_sqft_per_dwelling": _ARLINGTON_B5_APARTMENT.area_per_additional_unit_sqft,
        "minimum_frontage_ft": 100,
        "source_url": ARLINGTON_BYLAW + "#page=72",
        "calculation_url": ARLINGTON_BYLAW + "#page=48",
        "overlay_rules_url": ARLINGTON_MFO_SOURCE,
    }
    screen = overlay_screen or {}
    status = screen.get("status")
    labels = screen.get("labels")
    if (status not in {"mapped intersection", "no mapped intersection"}
            or not isinstance(labels, list)
            or any(not isinstance(label, str) or not label.strip() for label in labels)
            or (status == "mapped intersection") != bool(labels)):
        result["screen"] = "overlay_unresolved"
    elif any("multi-family housing" in label.casefold() for label in labels):
        result["screen"] = "mapped_multifamily_overlay"
    elif status == "mapped intersection":
        result["screen"] = "other_mapped_overlay"
    else:
        counts = [_ARLINGTON_B5_APARTMENT.area_only_ceiling(area, measured_basis="lot_area")
                  for area in (assessor_area_sqft, polygon_area_sqft)]
        if None in counts:
            result["screen"] = "missing_area"
        elif counts[0] != counts[1]:
            result["screen"] = "area_sources_disagree"
        elif counts[0] == 0:
            result["screen"] = "below_minimum"
        else:
            result["screen"] = "agreed_area_screen"
            result["area_only_whole_units"] = counts[0]
    return result
