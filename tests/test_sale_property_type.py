import pytest

from sale_property_type import specific_group


@pytest.mark.parametrize("label,code,city,expected", [
    ("Residential", "104", "Medford", "two family"),
    (None, "1090", "Somerville", "multiple houses"),
    (None, "1090", "Chicopee", None),
    ("SINGLE FAM RES", "1010", "Chicopee", "single family"),
    ("Three-Family", "104", "Cambridge", None),
    ("Commercial condominium", "102", "Cambridge", None),
    ("Condominium", "325", "Cambridge", None),
    ("Multiple Houses on one parcel", "109", None, "multiple houses"),
    ("Multi-family residential", None, None, None),
    (None, "111", None, "four to eight units"),
    (None, "112", None, "more than eight units"),
])
def test_uses_only_known_dor_codes_or_unambiguous_local_labels(label, code, city, expected):
    assert specific_group(label, code, municipality=city) == expected
