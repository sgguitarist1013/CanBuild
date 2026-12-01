"""Dimensional screens, not entitlements or estimates of existing units.

Callers must first check the operative text, exact district, use and building
type, overlays, exemptions, and the code's definition of the area used.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction


CAMBRIDGE_C1_SOURCE = "https://www.cambridgema.gov/cdd/projects/zoning/multifamilyhousing"
CAMBRIDGE_C1_INCLUSIONARY_MIN_LOT_SQFT = 5000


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


def cambridge_c1_base_reference(assessor_area_sqft, polygon_area_sqft):
    return {
        "basis": "no_base_residential_lot_area_per_unit",
        "source_url": CAMBRIDGE_C1_SOURCE,
        "inclusionary_min_lot_sqft": CAMBRIDGE_C1_INCLUSIONARY_MIN_LOT_SQFT,
        "approximate_lot_area_screen": minimum_lot_area_screen(
            CAMBRIDGE_C1_INCLUSIONARY_MIN_LOT_SQFT, assessor_area_sqft, polygon_area_sqft),
    }
