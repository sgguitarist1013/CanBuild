from unittest.mock import patch
import httpx
import pytest
from fastapi.testclient import TestClient
from app import app

client = TestClient(app)


def test_health_and_home():
    assert client.get("/api/health").json()["ok"] is True
    assert "Property address" in client.get("/").text
    html = client.get('/').text.strip()
    assert html.endswith('</html>')
    assert html.count('</html>') == 1


def test_development_zoning_rollout_is_explicit():
    data = client.get('/api/coverage').json()
    first = {r['municipality'] for r in data['municipalities'] if r['priority'] == 1}
    assert first == {'BOSTON', 'CAMBRIDGE', 'SOMERVILLE'}
    by_city = {r['municipality']: r for r in data['municipalities']}
    assert len(by_city) == 351
    assert sum(data['base_map_counts'].values()) == 351
    assert by_city['ARLINGTON']['base_map_status'] == 'municipal_snapshot'
    assert by_city['NEWTON']['base_zoning_connected'] and by_city['WORCESTER']['base_zoning_connected']
    assert by_city['LOWELL']['base_map_status'] == 'municipal_snapshot'
    assert by_city['LOWELL']['base_zoning_connected']
    assert by_city['DRACUT']['base_map_status'] == 'historical_reference'
    assert len(by_city['NORTHAMPTON']['smart_growth_inventory']['district_names']) == 2
    assert 'parcel coverage not evaluated' in by_city['NORTHAMPTON']['smart_growth_inventory']['scope']
    assert by_city['CHELSEA']['base_zoning_connected']
    assert by_city['WATERTOWN']['base_zoning_connected']
    assert by_city['WATERTOWN']['multifamily_screen_source'].startswith('https://www.mass.gov/')


def test_invalid_input():
    assert client.get("/api/property", params={"address": "x"}).status_code == 422
    assert client.get("/api/suggest", params={"q": "x"}).status_code == 422


@pytest.mark.parametrize("query,expected", [
    ("95 Mag", ["95 Magazine St, Cambridge, MA"]),
    ("95", ["95 Magazine St, Cambridge, MA", "95 Main St, Cambridge, MA"]),
    ("50 Prospect St", ["50 Prospect St, Cambridge, MA", "50 Prospect St, Somerville, MA"]),
    ("50 Prospect St Somerville", ["50 Prospect St, Somerville, MA"]),
    ("50 Prospect St, Somerville", ["50 Prospect St, Somerville, MA"]),
])
def test_suggestions_keep_the_requested_address(query, expected, monkeypatch):
    monkeypatch.delenv("GOOGLE_MAPS_API_KEY", raising=False)
    payload = {"suggestions": [{"text": x} for x in [
        "91 Magazine St, Cambridge, MA", "95 Magazine St, Cambridge, MA",
        "195 Magazine St, Cambridge, MA", "95 Main St, Cambridge, MA",
        "50 Prospect St, Cambridge, MA", "50 Prospect St, Somerville, MA",
        "50 Prospect St, Providence, RI", "500 Prospect St, Somerville, MA",
    ]]}
    class FakeClient:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def get(self, *args, **kwargs):
            assert kwargs["params"]["text"] == query + ", MA"
            return httpx.Response(200, json=payload, request=httpx.Request("GET", "https://example.com"))
    with patch("app.httpx.AsyncClient", FakeClient):
        result = client.get("/api/suggest", params={"q": query})
    assert result.status_code == 200
    assert result.json()["suggestions"] == expected


def test_monitoring_scrubs_search_data():
    from monitoring import scrub_event
    assert scrub_event({"request": {"query_string": "address=private"}, "user": {},
                        "breadcrumbs": [], "exception": {"values": []}}, {}) == {"exception": {"values": []}}


def test_non_browser_inline_javascript_syntax():
    import shutil
    import subprocess
    from pathlib import Path

    from bs4 import BeautifulSoup
    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node is not installed; the Chromium suite still checks the UI")
    index = Path(__file__).resolve().parents[1] / "static/index.html"
    scripts = BeautifulSoup(index.read_text(), "html.parser").find_all("script", src=False)
    inline = [s.get_text() for s in scripts if not s.get("type") or s.get("type") == "text/javascript"]
    assert any("renderPartial" in code for code in inline)
    for code in inline:
        result = subprocess.run([node, "--check", "-"], input=code, text=True, capture_output=True, timeout=10)
        assert result.returncode == 0, result.stderr
