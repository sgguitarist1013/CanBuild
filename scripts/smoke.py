"""Live search smoke checks. Preview success is not release readiness."""
import argparse

import httpx

from parcel_engine import requested_house_number


def lookup(client, address, **extra):
    response = client.get('/api/property', params={'address': address, **extra})
    response.raise_for_status()
    return response.json()


def verify_parcel(report, number, street):
    record = report.get('parcel') if report.get('ready') is True else report.get('parcel_record')
    assert record and record.get('parcel_number'), 'Missing parcel identifier'
    if report.get('ready') is not True:
        assert record.get('match') == 'verified_address', 'Address was not verified against the parcel'
        assert not {'zoning', 'redevelopment', 'zoning_potential', 'current_valuation'} & report.keys(), (
            'An incomplete report exposed unverified detail')
    address = record.get('assessor_site_address') or ''
    assert requested_house_number(address) == number and street in address.upper(), (
        'Returned the wrong assessor address')
    return record


def verify_release_report(report):
    if report.get('ready') is not True:
        remaining = ', '.join(report.get('remaining_checks') or []) or 'no verification stages reported'
        raise AssertionError('The full 9 Gorham report is not release-ready: ' + remaining)
    assert report.get('zoning', {}).get('current_rules_verified') is True, 'Current zoning was not verified'
    assert report.get('constraints_screen_complete') is True, 'Site constraints were not verified'
    assert report.get('zoning_potential', {}).get('rule_basis_verified') is True, 'Buildout basis was not verified'
    assert report['current_valuation']['market_range']['comp_count'] >= 3, 'Too few existing-property comps'
    development = report.get('redevelopment', {})
    assert development.get('comparison_status') == 'verified' and development.get('highest_and_best_use'), (
        'Highest-and-best-use comparison missing')
    best = report.get('redevelopment', {}).get('best') or {}
    assert best.get('sellout_low') and best.get('sellout_high') and best.get('cost_lines'), 'Underwriting missing'


def check(base_url, *, preview=False):
    with httpx.Client(base_url=base_url.rstrip('/'), timeout=90, follow_redirects=True) as client:
        response = client.get('/api/health')
        response.raise_for_status()
        assert response.json().get('ok') is True, 'Unhealthy service'
        response = client.get('/')
        response.raise_for_status()
        assert 'Property address' in response.text, 'Property search UI missing'
        verify_parcel(lookup(client, '95 Magazine St, Cambridge, MA'), '95', 'MAGAZINE')
        hunting = verify_parcel(lookup(client, '21-23 Hunting St, Cambridge, MA'), '21-23', 'HUNTING')
        assert hunting['parcel_number'] == '36-13', 'The Hunting Street range resolved to the wrong parcel'
        verify_parcel(lookup(client, '41 Lawndale St, Chicopee, MA'), '41', 'LAWNDALE')
        gorham = lookup(client, '9 Gorham St, Somerville, MA')
        verify_parcel(gorham, '9', 'GORHAM')
        address = 'One Lewis Wharf, Boston, MA'
        candidates = lookup(client, address).get('parcel_candidates') or []
        assert any(c.get('parcel_number') == '0303029000' for c in candidates), (
            'Boston alias must offer the municipal assessor candidate')
        assert all('recorded_owner' not in candidate for candidate in candidates), 'Candidate ownership leaked'
        selected = lookup(client, address, boston_pid='0303029000')
        record = selected.get('parcel_record') or {}
        assert (record.get('parcel_number'), record.get('match')) == ('0303029000', 'selected_record'), (
            'Selected Boston record was not retained as an unverified alias')
        assert record.get('recorded_owners'), 'Selected Boston assessor owner missing'
        if not preview:
            verify_release_report(gorham)
    print('Live parcel and alias checks passed.' if preview else 'Live parcel, alias and full report checks passed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('base_url')
    parser.add_argument('--preview', action='store_true', help='Check identity flow only; not a release gate.')
    args = parser.parse_args()
    check(args.base_url, preview=args.preview)
