import pytest

from scripts.smoke import verify_parcel, verify_release_report


def test_matching_parcel_preview_can_pass_identity_but_never_pass_release():
    preview = {'ready': False, 'remaining_checks': ['Verify current zoning'],
               'parcel_record': {'parcel_number': '9', 'assessor_site_address': '9 GORHAM ST',
                                 'match': 'verified_address'}}
    assert verify_parcel(preview, '9', 'GORHAM')['parcel_number'] == '9'
    with pytest.raises(AssertionError, match='Verify current zoning'):
        verify_release_report(preview)
    with pytest.raises(AssertionError, match='wrong assessor address'):
        verify_parcel(preview, '95', 'MAGAZINE')
    with pytest.raises(AssertionError, match='unverified detail'):
        verify_parcel(dict(preview, redevelopment={}), '9', 'GORHAM')
