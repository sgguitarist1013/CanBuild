# PlotDocket testing and release

## Local checks

Python 3.12 is used in CI.

```
pip install -r requirements-dev.txt
python -m playwright install --with-deps chromium
python -m pytest -q --ignore=tests/test_browser.py
python -m pytest tests/test_browser.py -q --tracing retain-on-failure --screenshot only-on-failure
PYTHONPATH=. python scripts/smoke.py https://canbuild.onrender.com
```

The suite covers parcel identity (95 Magazine must never select 91), municipal rule boundaries, envelope calculations, API validation, suggestion filtering, browser search/results, withheld estimates, error/retry behavior, mobile layout, and monitoring request-data scrubbing. Browser responses are deliberately mocked for repeatability; the live smoke script independently requires actual parcel matches for 95 Magazine, 21–23 Hunting, 41 Lawndale and 9 Gorham, the One Lewis Wharf assessor-selection flow, and a complete verified 9 Gorham report. Use the smoke script with `--preview` to check only live parcel identity while data coverage is being built out; the release workflow never uses that option. Browser failures produce traces and screenshots in test-results.

## Required host configuration before release

The files alone do not change Render's existing commit-triggered auto-deploy setting.

1. Disable automatic deployments for production and staging. This is required for the staged release workflow to control deployments. Alternatively, CI-gated automatic deploys provide only test gating, not the staging-before-production sequence.
2. Create a separate Render staging service using this repository, Python runtime, `pip install -r requirements.txt`, `uvicorn app:app --host 0.0.0.0 --port $PORT`, and health check `/api/health`.
3. In GitHub create `staging` and `production` environments. For each, set secret `RENDER_API_KEY` and variables `RENDER_SERVICE_ID` and `SERVICE_URL` to the corresponding service. Never commit credentials.
4. Require `regression-and-browser` in main branch protection. Restrict direct main pushes. Restrict both release environments to main.
5. Create a Sentry Python/FastAPI project and set `SENTRY_DSN` on each Render service, with `SENTRY_ENVIRONMENT=staging` or `production`. Monitoring remains disabled without a DSN. Request payloads, breadcrumbs, user fields and local variables are excluded; error messages may still need project-level scrubbing.
6. Merge only after CI passes and the host controls above are configured. Run **Staging to production** from main. It tests, deploys the exact commit to staging, waits for that deployment, requires the live parcel smoke check, then deploys the same commit to production and repeats the smoke check. A failure blocks downstream jobs; no automatic rollback is performed.

## Current limits

Sentry integration captures backend errors; browser-side Sentry and alert routing are not configured. Live public-data dependencies may legitimately fail the release smoke test; investigate rather than bypass parcel identity checks. No workflow can prevent a manual Render deploy or a direct push unless account permissions and branch rules also enforce the policy.

### Hingham historical source controls

The Town's Part A base sheets are for reference only. Recreate the committed
April 2024 snapshot with the command in `scripts/extract_hingham_zoning.py` and
the exact official PDF; other revisions require separate review. The extraction
uses only the audited `Zoning_2024` PDF optional content group, not overlay fills,
and reprojects from Massachusetts Mainland metres. The projected MassGIS
fixtures verify two clear historical parcel matches, 230 North Street's
historical boundary sliver, and a wholly contained parcel too close to another
district for the approximation. Article 37 is published only for 230 North
Street's exact fee identity. Its Town Meeting vote is not operative-zoning
verification. Town Parts B and C are not checked by this connector.

### Wellesley Town map controls

Query the exact fee parcels using Wellesley’s Town Planning layers. The
application independently reconciles the Town fee geometry to MassGIS, then
intersects Town base and overlay polygons. Test 525 Washington (SR10 and
no overlay in the named Town layer), 140 Weston (GR and two full overlay
intersections), 194 Worcester (a water overlay boundary touch only),
150 Cedar (split base, full RIO), and 26 Washington (LFVCD, no named
Town overlay). A published RIO amendment is not a special permit. No
screen assigns present legal occupancy, unit yield or market value.

### Medford dated base-map controls

Run `python scripts/extract_medford_zoning.py INPUT.pdf OUTPUT.json.gz`
with the exact City May 2026 GeoPDF linked in `medford_zoning.py`.
The reviewed export includes 24 colors from the `Zoning_2025` base fill
group only; do not polygonize overlay hatch lines or assume absence of an
overlay. The eight official exact parcel fixtures include City Hall (MS-3),
1 High (MS-2), 6 High (MS-1), and several different residence codes. A
published label requires at least 98% parcel overlap and no material
competing district. The October 13 Council override of the Boston Avenue
veto makes the earlier map a dated reference, not current legal zoning.
Use §§94-9.7 and 94-9.6 separately. No exact MSO applicability or unit
count is inferred.

The Medway January 2026 map is a dated base reference. Rebuild its asset with
`scripts/extract_medway_zoning.py` and the official pinned Town PDF. Do not use
its decorative overlay hatching to decide active parcel overlay applicability.

Dartmouth's June 2023 reference requires exact civic parcels and agreement
between the official Town GeoPDF and the bounded MassGIS WFS base layer.
`scripts/extract_dartmouth_zoning.py` reproduces the staged polygons; the four
State overlay reference geometries are separate from active local zoning.
