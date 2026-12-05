import json
import pytest
from playwright.sync_api import expect


@pytest.fixture
def property_record():
    return {"ready": True, "address": "95 MAGAZINE ST, CAMBRIDGE, MA", "checked_at": "2026-11-06T12:00:00Z",
            "parcel": {"parcel_number": "test-95", "assessor_site_address": "95 MAGAZINE ST", "gis_area_sqft_approx": 4000},
            "existing_building": {"units": 2}, "verification": {}, "sources": [], "warnings": [],
            "zoning": None, "zoning_potential": None}


def test_search_displays_selected_property_and_withholds_estimates(page, app_url, property_record):
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": ["95 Magazine St, Cambridge, MA"]}))
    page.route("**/api/property?*", lambda route: route.fulfill(json=property_record))
    page.goto(app_url)
    page.get_by_role("combobox").fill("95 Mag")
    page.get_by_role("button", name="95 Magazine St, Cambridge, MA").click()
    expect(page.locator("#propertyAddress")).to_have_text("95 MAGAZINE ST, CAMBRIDGE, MA")
    expect(page.locator("#facts")).to_contain_text("95 MAGAZINE ST")
    expect(page.locator("#facts")).not_to_contain_text("91 MAGAZINE")
    expect(page.locator("#potentialAnswer")).to_contain_text("PlotDocket matched the parcel.")
    expect(page.locator("#potentialAnswer")).to_contain_text("Confirm its zoning district")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()
    expect(page.locator("#go")).to_be_enabled()


def test_partial_research_never_renders_any_property_details(page, app_url):
    pending = {"ready": False, "status": "researching",
               "message": "Collecting and checking evidence before publishing the report."}
    page.route("**/api/property?*", lambda route: route.fulfill(json=pending))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("229 Main St, Monson, MA 01057")
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#status")).to_have_text(pending["message"])
    expect(page.locator("#results")).to_be_hidden()
    expect(page.locator("body")).not_to_contain_text("229 MAIN ST")
    expect(page.locator("body")).not_to_contain_text("Estimate unavailable")


def test_report_without_explicit_ready_flag_is_withheld(page, app_url):
    page.route("**/api/property?*", lambda route: route.fulfill(json={
        "address": "95 MAGAZINE ST, CAMBRIDGE, MA", "parcel": {"parcel_number": "private-fact"},
    }))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("95 Magazine St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#results")).to_be_hidden()
    expect(page.locator("body")).not_to_contain_text("95 MAGAZINE ST")
    expect(page.locator("body")).not_to_contain_text("private-fact")


def test_research_quality_checks_are_visible_and_rendered_as_text(page, app_url, property_record):
    record=dict(property_record,research_quality={
        'status':'review_required','checks':[{'key':'zoning','state':'review',
        'message':'Historical district needs current confirmation.'}]})
    page.route('**/api/property?*',lambda route:route.fulfill(json=record))
    page.route('**/api/suggest?*',lambda route:route.fulfill(json={'suggestions':[]}))
    page.goto(app_url)
    page.get_by_role('combobox').fill('95 Magazine St, Cambridge, MA')
    page.get_by_role('button',name='Explore property').click()
    expect(page.locator('#qualitySummary')).to_have_text('1 research check needs review')
    expect(page.locator('#qualityChecks')).to_contain_text('zoning: Historical district needs current confirmation.')
    assert page.locator('#qualityChecks script').count()==0


def test_keyboard_search_works_without_a_suggestion(page, app_url, property_record):
    calls = []
    def respond(route):
        calls.append(route.request.url)
        route.fulfill(json=property_record)
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.route("**/api/property?*", respond)
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(app_url)
    field = page.get_by_role("combobox")
    field.fill("95 Magazine St, Cambridge, MA")
    field.press("Enter")
    expect(page.locator("#propertyAddress")).to_contain_text("95 MAGAZINE ST")
    expect(page.get_by_role("button", name="Explore property")).to_be_enabled()
    assert len(calls) == 1


def test_error_then_retry(page, app_url, property_record):
    calls = []
    def respond(route):
        calls.append(1)
        if len(calls) == 1:
            route.fulfill(status=503, json={"detail": "Census geocoding is temporarily unavailable."})
        else:
            route.fulfill(json=property_record)
    page.route("**/api/property?*", respond)
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("95 Magazine St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#status")).to_contain_text("temporarily unavailable")
    expect(page.locator("#go")).to_be_enabled()
    page.get_by_role("combobox").press("Enter")
    expect(page.locator("#propertyAddress")).to_contain_text("95 MAGAZINE")


@pytest.mark.parametrize("width", [320, 390])
def test_mobile_layout_and_input_validation(page, app_url, width):
    page.set_viewport_size({"width": width, "height": 844})
    page.goto(app_url)
    expect(page).to_have_title("PlotDocket | Discover your property's potential")
    expect(page.locator("header .brand")).to_have_text("PlotDocket")
    expect(page.locator("footer")).to_contain_text("PlotDocket")
    assert page.request.get(f"{app_url}/static/plotdocket.svg").ok
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#status")).to_have_text("Enter a full Massachusetts address.")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.evaluate("window.scrollTo(1000, 0)")
    assert page.evaluate("window.scrollX === 0")
    assert page.evaluate("Array.from(document.body.querySelectorAll('*')).every(el => { const s=getComputedStyle(el), r=el.getBoundingClientRect(); return s.display === 'none' || s.visibility === 'hidden' || (r.left >= -1 && r.right <= window.innerWidth + 1) })")
    expect(page.locator('body')).not_to_contain_text('async function jsonResponse')


def test_property_conflicts_and_local_zoning_review(page, app_url, property_record):
    page.set_viewport_size({'width':390,'height':844})
    record=dict(property_record, existing_building={'units':None,'reported_units':0,'use_classification_units':1,'unit_count_status':'conflict','use_description':'Single Family Residential'},
        zoning={'district':'ResB','source_updated_at':'2025-01-01'},
        zoning_review={'section':'§ 275-53','standards':{'min_lot_sqft':7500,'frontage_ft':75,'front_ft':25,'side_ft':6,'rear_ft':20,'height_ft':40},'lot_area_status':'Below district minimum; nonconforming lot review needed','conditions':'Confirm ground-story exception.','limitations':'No permit approval.'},
        constraints=[{'name':'Historic districts','status':'unavailable','labels':[],'note':'No regulatory clearance.'}])
    page.route('**/api/property?*',lambda route:route.fulfill(json=record))
    page.route('**/api/suggest?*',lambda route:route.fulfill(json={'suggestions':[]}))
    page.goto(app_url)
    page.get_by_role('combobox').fill('95 Magazine St, Cambridge, MA')
    page.get_by_role('button',name='Explore property').click()
    expect(page.locator('#facts')).to_contain_text('Unresolved: 0 reported / 1 from use classification')
    expect(page.locator('#zoningStandards')).to_contain_text('7,500 sq ft')
    expect(page.locator('#constraintChecks')).to_contain_text('unavailable')
    assert page.locator('details.research-card[open]').count() == 0
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def test_alias_selection_owner_and_sales(page, app_url, property_record):
    page.set_viewport_size({"width": 390, "height": 844})
    first=dict(property_record,parcel=None,existing_building=None,parcel_candidates=[{
        'parcel_number':'0303029000','address':'38-34 ATLANTIC AV, BOSTON, MA 02110',
        'recorded_owner':'ONE LEWIS WHARF LLC','use_description':'OFFICE 3-9 STORY'}])
    selected=dict(property_record,assessor_address='38-34 ATLANTIC AV, BOSTON, MA 02110',
        parcel={'parcel_number':'0303029000','recorded_owners':['ONE LEWIS WHARF LLC']},
        parcel_candidates=[],sales_research={'status':'Recorded sale candidates found','candidates':[{
            'address':'Test office sale','sale_date':'2026-01-01','sale_price':12000000,
            'gross_area_sqft':18000,'price_per_gross_sqft':667,'use_description':'OFFICE 3-9 STORY',
            'parcel_number':'0000000001','source_url':'https://properties.boston.gov/'}]})
    requests=[]
    def respond(route):
        requests.append(route.request.url)
        route.fulfill(json=selected if 'boston_pid=0303029000' in route.request.url else first)
    page.route('**/api/property?*',respond)
    page.route('**/api/suggest?*',lambda route:route.fulfill(json={'suggestions':[]}))
    page.goto(app_url)
    page.get_by_role('combobox').fill('One Lewis Wharf, Boston, MA')
    page.get_by_role('button',name='Explore property').click()
    expect(page.locator('#ownerStatus')).to_contain_text('No owner attributed')
    expect(page.locator('#potentialAnswer')).to_contain_text('Choose the assessor record')
    expect(page.locator('#redevelopmentMetrics')).to_be_hidden()
    expect(page.get_by_role('button',name='Review this assessor record')).to_be_hidden()
    page.get_by_role('button',name='Confirm parcel').click()
    expect(page.locator('#recordDetails > summary')).to_be_focused()
    page.get_by_role('button',name='Review this assessor record').click()
    expect(page.locator('#propertyAddress')).to_have_text('38-34 ATLANTIC AV, BOSTON, MA 02110')
    expect(page.locator('#ownerStatus')).to_contain_text('ONE LEWIS WHARF LLC')
    expect(page.locator('#recordDetails')).not_to_have_attribute('open', '')
    page.get_by_text('Comparable sales', exact=True).click()
    expect(page.locator('#salesCandidates')).to_be_visible()
    expect(page.locator('#salesCandidates')).to_contain_text('$12,000,000')
    assert any('boston_pid=0303029000' in url for url in requests)


def test_condo_program_totals_sellout_and_property_reset(page,app_url,property_record):
    first=dict(property_record,existing_building={'units':3})
    second=dict(property_record,address='Another property',existing_building={'units':None,'unit_count_status':'conflict'})
    calls=[]
    def respond(route):
        calls.append(1)
        route.fulfill(json=first if len(calls)==1 else second)
    page.route('**/api/property?*',respond)
    page.route('**/api/suggest?*',lambda route:route.fulfill(json={'suggestions':[]}))
    page.goto(app_url)
    page.get_by_role('combobox').fill('95 Magazine St, Cambridge, MA')
    page.get_by_role('button',name='Explore property').click()
    expect(page.locator('#existingDwellingUnits')).to_have_text('3')
    page.get_by_text('Advanced tools',exact=True).click()
    page.get_by_text('Optional manual condo scenario',exact=True).click()
    rows=page.locator('.unit-mix-row')
    for i,values in enumerate([('2','1000','800','1000'),('1','1200','900','1100')]):
        for field,value in zip(['units','area_sqft','low_price_per_sqft','high_price_per_sqft'],values):
            rows.nth(i).locator('[data-field="'+field+'"]').fill(value)
    page.locator('#retainedUnits').fill('2')
    page.locator('#restrictedUnits').fill('1')
    page.locator('#restrictedUnitPrice').fill('250000')
    page.get_by_role('button',name='Calculate unit totals & sellout').click()
    expect(page.locator('#proposedDwellingUnits')).to_have_text('6')
    expect(page.locator('#condoSellout')).to_have_text('$2,930,000–$3,570,000')
    expect(page.locator('#unitTotalsNote')).to_contain_text('4 condos in sellout')
    expect(page.locator('#condoScenarioLimits')).to_contain_text('not profit')
    page.get_by_role('combobox').fill('Another property, Cambridge, MA')
    page.get_by_role('button',name='Explore property').click()
    expect(page.locator('#existingDwellingUnits')).to_have_text('Unresolved')
    expect(page.locator('#condoSellout')).to_have_text('Needs pricing')
    expect(page.locator('#proposedDwellingUnits')).to_have_text('Define unit mix')


def test_condo_sale_range_is_an_explicit_assumption(page,app_url,property_record):
    record=dict(property_record,coordinates={'lat':42.36,'lon':-71.1},coverage={'municipality':'CAMBRIDGE'})
    refs={'status':'3 condominium sale references','method':'Reported living area.','limitations':'New-construction condition is not verified.','observed_price_per_sqft_low':700,'observed_price_per_sqft_high':900,
        'candidates':[{'address':'Test condo '+str(i),'sale_date':'2026-10-01','sale_price':p,'living_area_sqft':1000,'price_per_living_sqft':p/1000,'source_url':'https://www.mass.gov/'} for i,p in enumerate([700000,800000,900000])]}
    page.route('**/api/property?*',lambda route:route.fulfill(json=record))
    page.route('**/api/suggest?*',lambda route:route.fulfill(json={'suggestions':[]}))
    calls=[]
    def pricing_response(route):
        calls.append(1)
        route.fulfill(status=503,json={'detail':'Condo source temporarily unavailable'}) if len(calls)==1 else route.fulfill(json=refs)
    page.route('**/api/condo-sales?*',pricing_response)
    page.goto(app_url)
    page.get_by_role('combobox').fill('95 Magazine St, Cambridge, MA')
    page.get_by_role('button',name='Explore property').click()
    page.get_by_text('Advanced tools',exact=True).click()
    page.get_by_text('Optional manual condo scenario',exact=True).click()
    row=page.locator('.unit-mix-row').first
    row.locator('[data-field="units"]').fill('3')
    row.locator('[data-field="area_sqft"]').fill('1000')
    page.get_by_text('Condominium sale references for pricing',exact=True).click()
    expect(page.get_by_role('button',name='Use observed range as assumptions')).to_be_disabled()
    page.get_by_role('button',name='Find nearby condo sales').click()
    expect(page.locator('#condoCompStatus')).to_contain_text('temporarily unavailable')
    expect(row.locator('[data-field="units"]')).to_have_value('3')
    expect(row.locator('[data-field="area_sqft"]')).to_have_value('1000')
    page.get_by_role('button',name='Find nearby condo sales').click()
    expect(page.locator('#condoReferences')).to_contain_text('Test condo 0')
    expect(page.locator('#condoCompStatus')).to_contain_text('not verified')
    page.get_by_role('button',name='Use observed range as assumptions').click()
    row=page.locator('.unit-mix-row').first
    expect(row.locator('[data-field="low_price_per_sqft"]')).to_have_value('700')
    expect(row.locator('[data-field="high_price_per_sqft"]')).to_have_value('900')
    row.locator('[data-field="units"]').fill('3')
    row.locator('[data-field="area_sqft"]').fill('1000')
    page.get_by_role('button',name='Calculate unit totals & sellout').click()
    expect(page.locator('#condoSellout')).to_have_text('$2,100,000–$2,700,000')
    expect(page.locator('#restrictedUnitPrice')).to_have_value('')


def test_automatic_redevelopment_shows_default_estimate_without_input(page, app_url, property_record):
    from redevelopment import analyze_redevelopment

    page.set_viewport_size({"width": 390, "height": 844})
    redevelopment = analyze_redevelopment({"gross_area_high_sqft": 12000, "stories": 4},
                                          {"assessed_value": 900000, "building_area_sqft": 3000})
    redevelopment["best"]["conditional"] = True
    record = dict(property_record, zoning={"district": "C-1"}, redevelopment=redevelopment,
                  parcel=dict(property_record["parcel"], recorded_owners=["EXAMPLE HOLDINGS LLC"]),
                  current_valuation={"market_range": {"low": 1000000, "high": 1200000, "comp_count": 3, "radius_miles": .5},
                                     "assessment": {"amount": 900000, "fiscal_year": 2026}})
    page.route("**/api/property?*", lambda route: route.fulfill(json=record))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("95 Magazine St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#ownershipSummary")).to_contain_text("Assessor-reported owner / entity · EXAMPLE HOLDINGS LLC")
    expect(page.locator("#currentMarketValue")).to_have_text("$1,000,000 to $1,200,000")
    expect(page.locator("#currentMarketBasis")).to_contain_text("3 Registry-confirmed sales")
    expect(page.locator("#assessedValueContext")).to_contain_text("FY 2026 tax assessment · $900,000")
    expect(page.locator("#autoSellout")).to_have_text("—")
    expect(page.locator("#potentialValueBasis")).to_contain_text("three deed-confirmed sales")
    expect(page.locator("#autoGrossArea")).to_have_text("12,000 sq ft")
    expect(page.locator("#autoCostMetric")).to_be_hidden()
    expect(page.locator("#autoUnits")).to_have_text(str(redevelopment["best"]["market_units"] + redevelopment["best"]["restricted_units"]))
    expect(page.locator("#potentialLimit")).to_contain_text("affordable-housing requirements")
    expect(page.locator("#redevelopmentAreas")).to_be_hidden()
    assert page.locator('details.research-card[open]').count() == 0
    button = page.get_by_role("button", name="View development estimate")
    expect(button).to_be_in_viewport()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    button.click()
    expect(page.locator("#estimateDetails > summary")).to_be_focused()
    expect(page.locator("#redevelopmentAreas")).to_be_visible()
    expect(page.locator("#redevelopmentAreas")).to_contain_text("restricted")
    expect(page.locator("#redevelopmentMix")).to_contain_text("Insufficient matching deed-confirmed sales")
    assert not page.get_by_text("Optional manual condo scenario", exact=True).evaluate("(el) => el.parentElement.open")


def test_smaller_rebuild_does_not_recommend_retention_on_mobile(page, app_url, property_record):
    from redevelopment import analyze_redevelopment

    building = {"assessed_value": 1932200, "residential_area_sqft": 2083, "units": 1}
    envelope = {"gross_area_high_sqft": 1703, "gross_area_low_sqft": 900, "stories": 4}
    record = dict(property_record, zoning={"district": "C-1"}, existing_building=building,
                  zoning_potential=envelope, redevelopment=analyze_redevelopment(envelope, building))
    page.set_viewport_size({"width": 390, "height": 844})
    page.route("**/api/property?*", lambda route: route.fulfill(json=record))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("95 Magazine St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#potentialAnswer")).to_contain_text("The screened replacement would lose modeled space or units")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()
    expect(page.locator("#surplusSummary")).to_be_hidden()
    expect(page.locator("#autoSellout")).to_have_text("—")
    page.get_by_role("button", name="View zoning comparison").click()
    expect(page.locator("#opportunityNote")).to_contain_text("1,050 sq ft of modeled unit area")
    expect(page.locator("#opportunityNote")).to_contain_text("2,083 sq ft of existing living area")


def test_somerville_zoning_details_open_from_mobile_summary(page, app_url, property_record):
    page.set_viewport_size({"width": 390, "height": 844})
    section = "https://online.encodeplus.com/regs/somerville-ma/doc-view.aspx?pn=0&ajax=0&secid=540"
    report = {
        "status": "Official-source passages found. District applicability and amendments still need review.",
        "sources": [{"title": "Dimensional regulations", "url": section, "topics": ["dimensional standards"]}],
        "collected_at": "2026-11-07T18:30:00+00:00",
    }
    record = dict(property_record, address="50 PROSPECT ST, SOMERVILLE, MA",
                  zoning={"district": "MR6"}, on_demand_zoning_research=report)
    page.route("**/api/property?*", lambda route: route.fulfill(json=record))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("50 Prospect St, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#zoneStatus")).to_have_text("MR6 · City zoning map matched")
    expect(page.locator("#potentialAnswer")).to_contain_text("automated buildout estimate is currently unavailable")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()
    expect(page.get_by_text("On-demand zoning research", exact=True)).to_be_hidden()
    page.get_by_role("button", name="View district standards").click()
    expect(page.locator("#districtDetails > summary")).to_be_focused()
    expect(page.locator("#onDemandStatus")).to_be_visible()
    expect(page.locator("#onDemandStatus")).to_contain_text("amendments still need review")
    expect(page.get_by_role("link", name="Dimensional regulations")).to_have_attribute("href", section)
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def test_nr_buildout_and_size_matched_sales_are_visible_on_mobile(page, app_url, property_record):
    from somerville import buildout

    page.set_viewport_size({"width": 390, "height": 844})
    building = {"use_description": "Multiple Houses on one parcel", "residential_area_sqft": 2722,
                "bedrooms_reported": 5, "bathrooms_reported": 2, "year_built": 1910}
    record = dict(property_record, address="9 GORHAM ST, SOMERVILLE, MA", zoning={"district": "NR"},
                  existing_building=building, buildout_review=buildout(property_record["parcel"], building),
                  sales_research={"candidates": [{"address": "9 JAY ST", "sale_price": 1430000,
                      "comparison_area_sqft": 2945, "size_difference_pct": 8, "bedrooms_reported": 6,
                      "bathrooms_reported": 3, "comparison_label": "Similar residential sale · different assessor class"}]})
    page.route("**/api/property?*", lambda route: route.fulfill(json=record))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("9 Gorham St, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#potentialAnswer")).to_contain_text("one to three")
    expect(page.locator("#propertyFactsSummary")).to_contain_text("2,722 sq ft living area · 5 beds · 2 baths")
    expect(page.locator("#salePreview")).to_contain_text("9 JAY ST sold for $1,430,000")
    page.get_by_role("button", name="View buildout summary").click()
    expect(page.locator("#buildoutChecks")).to_contain_text("nonconforming rights")
    page.get_by_text("Comparable sales", exact=True).click()
    expect(page.locator("#salesCandidates")).to_contain_text("+8% vs subject · 6 beds / 3 baths")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_verified_deed_and_pending_lead_stay_visibly_distinct(page, app_url, property_record):
    from registry import check

    deed = check("Somerville", "9 Gorham St", (80505, 62), 1650000)
    pending = {"address": "1 Unchecked St", "deed_verification": check("Somerville", "1 Unchecked St", (123, 456))}
    parcel = dict(property_record["parcel"], deed_verification=deed)
    record = dict(property_record, address="9 GORHAM ST, SOMERVILLE, MA", parcel=parcel,
                  sales_research={"candidates": [], "pending_registry_review": [pending]})
    page.set_viewport_size({"width": 390, "height": 844})
    page.route("**/api/property?*", lambda route: route.fulfill(json=record))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("9 Gorham St, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#deedSummary")).to_contain_text("Transfer confirmed in MassLandRecords")
    expect(page.locator("#salePreview")).to_be_hidden()
    page.get_by_text("Property records", exact=True).click()
    expect(page.locator("#lastTransfer")).to_contain_text("$1,650,000 consideration")
    expect(page.locator("#lastTransfer")).to_contain_text("Book 80505, page 62")
    expect(page.locator("#lastTransfer").get_by_role("link")).to_have_attribute("href", deed["url"])
    page.get_by_text("Comparable sales", exact=True).click()
    page.get_by_text("Sale leads awaiting registry confirmation", exact=True).click()
    expect(page.locator("#pendingRegistryList")).to_contain_text("Book 123, page 456")
    expect(page.locator("#pendingRegistryList")).to_contain_text("Awaiting MassLandRecords confirmation")


def test_permit_history_loads_only_when_opened_and_keeps_city_links(page, app_url, property_record):
    coverage = {"source_url": "https://data.cambridgema.gov/d/3wsm-e5jx",
                "official_lookup_url": "https://www.cambridgema.gov/inspection/codesandmaps/recordsandarchives",
                "coverage_note": "City permit dataset"}
    property_record["coverage"] = {"municipality": "CAMBRIDGE"}
    property_record["permit_coverage"] = coverage
    calls = []

    def respond(route):
        calls.append(route.request.url)
        route.fulfill(json={**coverage, "status": "found", "match_note": "Matched by map and lot.",
                            "records": [{"permit_id": "138721", "permit_type": "Roof", "issued_on": "2021-08-23",
                                         "reported_status": "Complete", "source_url": coverage["source_url"]}]})

    page.route("**/api/property?*", lambda route: route.fulfill(json=property_record))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.route("**/api/permits?*", respond)
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(app_url)
    page.get_by_role("combobox").fill("95 Magazine St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    page.get_by_text("Property records", exact=True).click()
    assert not calls
    page.get_by_text("Building permits and applications", exact=True).click()
    expect(page.locator("#permitRecords")).to_contain_text("138721")
    expect(page.get_by_role("link", name="City permit lookup")).to_have_attribute("href", coverage["official_lookup_url"])
    page.get_by_text("Building permits and applications", exact=True).click()
    page.get_by_text("Building permits and applications", exact=True).click()
    expect(page.locator("#permitRecords")).to_contain_text("Issued 2021-08-23")
    assert len(calls) == 1


def test_partial_research_shows_only_the_verified_parcel_and_next_checks(page, app_url):
    pending = {"ready": False, "status": "incomplete",
               "parcel_record": {"match": "verified_address", "parcel_number": "test-95",
                                 "assessor_site_address": "95 MAGAZINE ST", "source": "MassGIS assessor extract"},
               "remaining_checks": ["Verify current zoning and amendments"],
               "mapped_building_footprints": {"footprint_count": 2, "approximate_footprint_sqft": 2320,
                   "source_url": "https://cos-geoportal.somervillema.gov/example",
                   "mapped_placement": {"basis": "municipal_footprints_selected_parcel_screening_only",
                                        "separation_ft_approx": 12, "nearest_parcel_edge_ft_approx": 3,
                                        "footprints_pct_of_mapped_parcel": 46}},
               "mapped_site_checks": [{"name": "Local historic districts", "status": "no mapped intersection",
                                       "source_url": "https://cos-geoportal.somervillema.gov/example"}],
               "existing_use_lookup_url": "https://www.somervillema.gov/citizenserve",
               "redevelopment": {"best": {"sellout_high": 123456789}}}
    page.route("**/api/property?*", lambda route: route.fulfill(json=pending))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("95 Magazine St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.get_by_role("heading", name="Verified parcel record")).to_be_visible()
    expect(page.locator("#partialParcel")).to_contain_text("95 MAGAZINE ST")
    expect(page.locator("#partialFootprints")).to_contain_text("2 building footprint(s)")
    expect(page.locator("#partialFootprints")).to_contain_text("does not verify lawful buildings")
    expect(page.locator("#partialFootprints")).to_contain_text("the two outlines are about 12 ft apart")
    expect(page.locator("#partialFootprints")).to_contain_text("not surveyed setbacks or zoning lot coverage")
    expect(page.locator("#partialMappedList")).to_be_hidden()
    page.get_by_text("Municipal map checks").click()
    expect(page.locator("#partialMappedList")).to_contain_text("Local historic districts: no mapped intersection")
    expect(page.locator("#partialMappedChecks")).to_contain_text("not legal clearance")
    page.get_by_text("What still needs verification").click()
    expect(page.locator("#partialCheckList")).to_contain_text("Verify current zoning and amendments")
    expect(page.get_by_role("link", name="Official city building and permit records")).to_have_attribute("href", "https://www.somervillema.gov/citizenserve")
    expect(page.locator("#results")).to_be_hidden()
    expect(page.locator("body")).not_to_contain_text("123456789")


def test_boston_alias_selection_is_reachable_and_not_called_verified(page, app_url):
    def respond(route):
        if "boston_pid=0303029000" in route.request.url:
            route.fulfill(json={"ready": False, "status": "incomplete", "parcel_record": {
                "match": "selected_record", "parcel_number": "0303029000",
                "assessor_site_address": "38 ATLANTIC AV", "source": "Boston municipal assessor",
                "recorded_owners": ["Test owner"],
            }})
        else:
            route.fulfill(json={"ready": False, "status": "incomplete",
                "parcel_candidates": [{"address": "38 ATLANTIC AV", "parcel_number": "0303029000"}]})
    page.route("**/api/property?*", respond)
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("One Lewis Wharf, Boston, MA")
    page.get_by_role("button", name="Explore property").click()
    page.get_by_role("button", name="38 ATLANTIC AV · Parcel 0303029000").click()
    expect(page.get_by_role("heading", name="Selected assessor record")).to_be_visible()
    expect(page.locator("#partialSource")).to_contain_text("not a verified match")
    expect(page.locator("#results")).to_be_hidden()


def test_partial_somerville_permit_indexes_load_automatically_without_opening_panel(page, app_url):
    seen = []
    page.route("**/api/property?*", lambda route: route.fulfill(json={
        "ready": False, "status": "incomplete",
        "parcel_record": {"match": "verified_address", "parcel_number": "17-A-6",
                          "assessor_site_address": "9 GORHAM ST", "source": "Municipal GIS"},
        "remaining_checks": ["Verify existing buildings and lawful dwelling units"],
        "permit_coverage": {"municipality": "Somerville", "coverage_note": "Not proof of occupancy."},
    }))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))

    def permits(route):
        seen.append(route.request.url)
        route.fulfill(json={"status": "found",
            "records": [
                {"permit_id": "ET20-000006", "description": "Emergency sewer repair"},
                {"permit_id": "B25-001644", "city_index_issuance": "not_confirmed_issued",
                 "issued_on": "2025-05-08", "reported_status": "Approved/Waiting for Payment",
                 "application_fee_reference": {"basis": "city_application_amount_not_payment", "amount_usd": 1067.50},
                 "construction_evidence": {"scope": "foundation_only",
                 "declared_estimate": 40000, "related_construction_application": "B25-001643"}},
                {"permit_id": "B24-002097", "construction_evidence": {"scope": "foundation_and_site_work",
                 "declared_estimate": 100000, "related_construction_applications": ["B24-001150", "B25-000182"]}},
            ],
            "occupancy_index": {"status": "no_matches", "entries": []},
            "historical_coverage": {"occupancy_index_earliest_observed_application_date": "2014-05-22",
                "archive_guide_url": "https://somervillepubliclibrary.org/books-movies-music-etc/local-history-collection/researching-homes-at-the-library/"},
            "planning_decisions": {"cases": [], "notice": "Not a complete building file.",
                                   "sources": [{"name": "City zoning decision index", "status": "no_matches",
                                                "source_url": "https://www.somervillema.gov/decisions"}]},
            "coverage_sources": [{"name": "Current application index", "status": "no_matches",
                                  "source_url": "https://data.somervillema.gov/d/nneb-s3f7"}]})
    page.route("**/api/permits?*", permits)
    page.goto(app_url)
    page.get_by_role("combobox").fill("9 Gorham St, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.get_by_role("heading", name="Verified parcel record")).to_be_visible()
    expect(page.locator("#permitStatus")).to_contain_text("permit record(s) shown")
    assert len(seen) == 1 and not page.locator("#permitDetails").get_attribute("open")
    page.get_by_text("Building permits and applications").click()
    expect(page.locator("#permitRecords")).to_contain_text("Emergency sewer repair")
    expect(page.locator("#permitRecords")).to_contain_text("Index date 2025-05-08 · issuance not confirmed")
    expect(page.locator("#permitRecords")).to_contain_text(
        "Application fee listed in City index: $1,067.50. Not a payment receipt")
    expect(page.locator("#permitRecords")).not_to_contain_text("Issued 2025-05-08")
    expect(page.locator("#permitRecords")).to_contain_text(
        "Foundation only. Linked to B25-001643. Do not add the two estimates. "
        "Declared construction estimate: $40,000. Not an actual or total project cost.")
    expect(page.locator("#permitRecords")).to_contain_text(
        "Foundation and site work. Shared scope referenced by B24-001150, B25-000182. "
        "No cost split reported. Do not add this estimate to either project.")
    expect(page.locator("#permitOccupancy")).to_contain_text("No exact address and parcel matches")
    expect(page.locator("#permitOccupancy")).to_contain_text("underlying certificate")
    expect(page.locator("#permitOccupancy")).to_contain_text("earliest certificate applications observed in this online index date to 2014")
    expect(page.locator("#permitOccupancy")).to_contain_text("No online match does not mean the property lacks lawful approval.")
    expect(page.locator("#permitOccupancy").get_by_role("link", name="City library guide to older building records")).to_be_visible()
    expect(page.locator("#permitSources")).to_contain_text("Current application index: no matches")
    expect(page.locator("#permitPlanning")).to_contain_text("City zoning decision index: no matches")
    assert len(seen) == 1 and "parcel=17-A-6" in seen[0]
    expect(page.locator("#partialChecks")).to_contain_text("Verify existing buildings and lawful dwelling units")


def test_somerville_cost_reference_is_collapsed_and_distinct_from_a_budget(page, app_url):
    from construction_references import (
        somerville_new_construction_reference,
        somerville_renovation_permit_reference,
    )

    payload = {"ready": False, "parcel_record": {
        "match": "verified_address", "assessor_site_address": "9 GORHAM ST", "parcel_number": "17-A-6",
    }, "market_cost_reference": somerville_new_construction_reference(),
        "renovation_permit_reference": somerville_renovation_permit_reference("17-A-6")}
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("9 Gorham Street, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#partialCostRates")).to_be_hidden()
    expect(page.locator("#partialRenovationList")).to_be_hidden()
    page.get_by_text("Local construction and holding cost references").click()
    expect(page.locator("#partialCostRates")).to_contain_text("Wood frame (ownership prototype): $250")
    expect(page.locator("#partialCostContext")).to_contain_text("not a range, a current bid, or a budget")
    expect(page.locator("#partialCostSource a")).to_have_attribute("href", payload["market_cost_reference"]["source_url"])
    expect(page.locator("#partialRenovationList")).to_contain_text("20 Gorham St (2023): $763,712")
    expect(page.locator("#partialRenovationList")).to_contain_text("19 Gorham St (2021): $521,700")
    expect(page.locator("#partialRenovationList")).to_contain_text("0.02 mi from this parcel")
    expect(page.locator("#partialRenovationList")).to_contain_text("does not isolate excavation cost")
    expect(page.locator("#partialRenovationList").get_by_role("link", name="City permit B21-001796 (issued 2021-11-03)")).to_have_attribute(
        "href", "https://data.somervillema.gov/resource/nneb-s3f7.json?application_number=B21-001796",
    )
    expect(page.locator("#partialRenovationReference")).to_contain_text("not final costs, a current bid, or a budget")
    expect(page.locator("#partialRenovationSource a")).to_have_attribute(
        "href", payload["renovation_permit_reference"]["source_url"],
    )
    expect(page.locator("#results")).to_be_hidden()


def test_somerville_amendments_disclose_council_status_without_granting_rights(page, app_url):
    from somerville import nr_base_unit_rule

    payload = {"ready": False, "base_zoning_unit_rule": nr_base_unit_rule(), "parcel_record": {
        "match": "verified_address", "assessor_site_address": "9 GORHAM ST", "parcel_number": "17-A-6",
    }, "municipal_amendments_available": True}
    calls = []
    def response(route):
        calls.append(1)
        route.fulfill(json={"notice": "Actions do not establish effective zoning or parcel rights.",
            "cases": [{"file_number":"26-1336","subject":"Local accessory dwelling amendment",
                       "status":"Tabled by City Council","last_action_date":"2026-11-24",
                       "last_action":"Laid on the table","source_url":"https://somervillema.legistar.com/"},
                      {"file_number":"26-0287","subject":"Dormers and building components",
                       "status":"Council and mayoral approval recorded","source_url":"https://somervillema.legistar.com/",
                       "reviewed_text":{"summary":"Changes dormer components, not permitted story counts.",
                                        "source_url":"https://somervillema.legistar.com/View.ashx?M=F&ID=15487493"}}]})
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.route("**/api/somerville/nr-amendments", response)
    page.goto(app_url)
    page.get_by_role("combobox").fill("9 Gorham Street, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#partialUnitRule")).to_contain_text("up to 3 units in that building type")
    expect(page.locator("#partialUnitRule")).to_contain_text("not a parcel-wide unit count")
    expect(page.get_by_text("Recent zoning actions to verify")).to_be_visible()
    assert not calls
    page.get_by_text("Recent zoning actions to verify").click()
    expect(page.locator("#partialAmendmentList")).to_contain_text("Tabled by City Council")
    expect(page.locator("#partialAmendmentStatus")).to_contain_text("do not establish")
    expect(page.locator("#partialAmendmentList")).to_contain_text("not permitted story counts")
    expect(page.get_by_role("link", name="Adopted ordinance text")).to_have_attribute(
        "href", "https://somervillema.legistar.com/View.ashx?M=F&ID=15487493",
    )
    expect(page.locator("#results")).to_be_hidden()


def test_somerville_paths_show_specific_checkpoints_but_do_not_claim_feasibility(page, app_url):
    from somerville import ADU_FAQ, AFFORDABLE_OVERLAY_ACTION, AFFORDABLE_OVERLAY_ORDINANCE, CONDO_PROCESS, GIS, demolition_screen

    from datetime import date
    from construction_references import somerville_conversion_reference, somerville_planning_fee_reference, somerville_utility_reference
    payload = {"ready": False, "parcel_record": {
        "match": "verified_address", "assessor_site_address": "9 GORHAM ST", "parcel_number": "17-A-6",
    }, "demolition_review_screen": demolition_screen({"year_built": 1910, "demolition_map_flag": "No"}),
        "protected_adu_rules_url": ADU_FAQ, "condo_conversion_rules_url": CONDO_PROCESS,
        "somerville_conversion_reference": somerville_conversion_reference(date(2026, 12, 3)),
        "somerville_planning_fee_reference": somerville_planning_fee_reference(),
        "somerville_utility_reference": somerville_utility_reference("17-A-6", "9 GORHAM ST"),
        "affordable_overlay_screen": {"status": "parcel_layer_flag", "map_url": GIS,
                                      "ordinance_url": AFFORDABLE_OVERLAY_ORDINANCE,
                                      "amendment_url": AFFORDABLE_OVERLAY_ACTION}}
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("9 Gorham Street, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#partialDevelopmentList")).to_be_hidden()
    page.get_by_text("Checks before converting or rebuilding").click()
    expect(page.locator("#partialDevelopmentList")).to_contain_text("1910")
    expect(page.locator("#partialDevelopmentList")).to_contain_text("does not flag a demolition-review exemption")
    expect(page.locator("#partialDevelopmentList")).to_contain_text("tenant history")
    expect(page.locator("#partialDevelopmentList")).to_contain_text("$800 per unit")
    expect(page.locator("#partialDevelopmentList")).to_contain_text("$14,378 per unit, or $18,486")
    expect(page.locator("#partialDevelopmentList")).to_contain_text("No permit path, property cost, or sellout date is assumed")
    expect(page.get_by_role("link", name="City relocation schedule")).to_be_visible()
    expect(page.get_by_role("link", name="Dated City planning fee schedule")).to_be_visible()
    expect(page.locator("#partialDevelopmentList")).to_contain_text("demolition review $150, public notice $250")
    expect(page.locator("#partialDevelopmentList")).to_contain_text("$0.16 per new gross sq ft")
    expect(page.locator("#partialDevelopmentList")).to_contain_text("None is assigned to this parcel.")
    expect(page.locator("#partialDevelopmentList")).to_contain_text("moving more than 200 cubic feet of soil")
    expect(page.locator("#partialDevelopmentList")).to_contain_text("$32 per added gallon per day")
    expect(page.locator("#partialDevelopmentList")).to_contain_text("do not multiply by four again")
    expect(page.locator("#partialDevelopmentList")).to_contain_text("copper on the public side and copper on the private side")
    expect(page.locator("#partialDevelopmentList")).to_contain_text("does not establish a rear-building connection")
    expect(page.get_by_role("link", name="City water service inventory")).to_be_visible()
    expect(page.locator("#partialDevelopmentList")).to_contain_text("No additional unit is confirmed here")
    expect(page.locator("#partialDevelopmentList")).to_contain_text("does not add units or height to a market-rate proposal")
    expect(page.get_by_role("link", name="Overlay ordinance")).to_have_attribute("href", AFFORDABLE_OVERLAY_ORDINANCE)
    expect(page.locator("#results")).to_be_hidden()


def test_verified_developer_comparison_can_show_no_project_and_reviewed_losses(page, app_url, property_record):
    property_record["developer_comparison"] = {
        "selected_use": "no_project", "as_is_basis": 1100000,
        "paths": [{"use":"no_project","status":"baseline","incremental_profit":0},
                  {"use":"retain_renovate","status":"by_right","exit_strategy":"whole_property_sale","pro_forma":{
                       "base":{"profit":-50000,"return_on_cost":-.04,"gross_sellout":1200000,
                               "total_cost":1250000,"break_even_sellout":1255000},
                       "downside":{"profit":-130000,"return_on_cost":-.10,"gross_sellout":1170000,
                                   "total_cost":1300000,"break_even_sellout":1310000}},
                   "cost_lines":[{"name":"Construction costs","base":150000,"downside":200000}]},
                  {"use":"add_convert","status":"discretionary"},
                  {"use":"rebuild","status":"not_feasible"}],
    }
    page.route("**/api/property?*", lambda route: route.fulfill(json=property_record))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("95 Magazine St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.get_by_role("heading", name="Developer pro forma comparison")).to_be_visible()
    expect(page.locator("#verifiedDecision")).to_contain_text("Keep as-is")
    expect(page.locator("#verifiedPaths")).to_contain_text("Revenue basis: Sale of the property as a whole.")
    expect(page.locator("#verifiedPaths")).to_contain_text("−$50,000")
    expect(page.locator("#verifiedPaths")).to_contain_text("Needs discretionary approval")
    page.get_by_text("Itemized cost assumptions").click()
    expect(page.get_by_text("Construction costs: $150,000 base / $200,000 downside.")).to_be_visible()
    expect(page.locator("#valueComparison")).to_be_hidden()


def test_somerville_assessor_card_separates_structures_from_approved_units(page, app_url):
    payload = {"ready": False, "parcel_record": {
        "match": "verified_address", "assessor_site_address": "9 GORHAM ST", "parcel_number": "17-A-6",
    }, "whole_parcel_sales_review_needed": True,
        "whole_parcel_sales_screen": {"status": "checked", "indexed_leads": 1, "radius_miles": 1,
          "source_url": "https://www.somervillema.gov",
          "matching_leads": [{"address": "12 EXAMPLE ST", "distance_miles": .12,
             "source_url": "https://gis.vgsi.com/somervillema/Parcel.aspx?pid=5555"}],
          "nearest_exclusion": {"reason": "outside_living_area_tolerance", "address": "156 ALBION ST",
            "distance_miles": 0.918, "living_area_difference_pct": 20.7,
            "source_url": "https://gis.vgsi.com/somervillema/Parcel.aspx?pid=6534"}},
        "assessor_building_card": {"source_url": "https://gis.vgsi.com/somervillema/Parcel.aspx?pid=3921",
                                   "reported_totals": {"living_sqft": 3863, "reported_beds": 6, "reported_full_baths": 4, "reported_half_baths": 0},
                                   "buildings": [{"number": 1, "living_sqft": 2722, "reported_occupancy": 2},
                                                 {"number": 2, "living_sqft": 1141, "reported_occupancy": 1}]}}
    page.route("**/api/somerville/nearby-multifamily?*", lambda route: route.fulfill(json={"status": "checked", "radius_miles": 0.25, "entries": [{
          "address": "53 Paulina St", "distance_miles": 0.165, "assessor_class": "Three-family",
          "assessor_living_sqft": 3345, "mapped_lot_sqft_approx": 4004, "beds_reported": 5,
          "full_baths_reported": 3, "half_baths_reported": 0, "assessor_sale_date": "2025-11-18",
          "book": 84894, "page": 222, "source_url": "https://gis.vgsi.com/somervillema/Parcel.aspx?pid=3313",
          "context_deed": {"status": "index_matched", "consideration": 1400000, "source_url": "https://www.masslandrecords.com/MiddlesexSouth/D/Default.aspx"},
        }]}))
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("9 Gorham Street, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#partialValue")).to_contain_text("all buildings on this parcel")
    expect(page.locator("#partialValue")).to_contain_text("20.7% larger, outside the 15% band")
    expect(page.locator("#partialValue").get_by_role("link", name="City assessor card")).to_have_attribute(
        "href", "https://gis.vgsi.com/somervillema/Parcel.aspx?pid=6534")
    panel = page.locator("#partialValue")
    expect(panel).to_contain_text("still need deed and condition review")
    expect(panel.get_by_role("link", name="12 EXAMPLE ST (0.12 mi) · assessor card")).to_have_attribute(
        "href", "https://gis.vgsi.com/somervillema/Parcel.aspx?pid=5555")
    expect(panel.get_by_text("53 Paulina St", exact=False)).to_be_hidden()
    panel.get_by_text("Nearby multifamily sales for context").click()
    expect(panel).to_contain_text("not direct matches for the full property and do not set its value")
    expect(panel).to_contain_text("53 Paulina St · 0.165 mi · Three-family")
    expect(panel).to_contain_text("Book 84894, page 222")
    expect(panel).to_contain_text("$1,400,000 recorded consideration (index)")
    expect(panel.get_by_role("link", name="Middlesex South Registry index")).to_have_attribute(
        "href", "https://www.masslandrecords.com/MiddlesexSouth/D/Default.aspx")
    expect(page.locator("#partialAssessorBuildingList")).to_be_hidden()
    page.get_by_text("Assessor's building details").click()
    expect(page.locator("#partialAssessorBuildingList")).to_contain_text("Building 2 · 1,141 sq ft")
    expect(page.locator("#partialAssessorBuildingTotals")).to_contain_text("3,863 sq ft living area, 6 bedrooms, 4 full and 0 half baths")
    expect(page.locator("#partialAssessorBuildings")).to_contain_text("do not establish approved units")
    expect(page.locator("#results")).to_be_hidden()


def test_somerville_frontage_is_a_map_label_not_a_legal_building_envelope(page, app_url):
    from somerville import assessor_map_dimensions

    dimensions = assessor_map_dimensions("17-A-6", "9 Gorham Street")
    payload = {"ready": False, "parcel_record": {
        "match": "verified_address", "assessor_site_address": "9 GORHAM ST", "parcel_number": "17-A-6",
    }, "assessor_map_dimensions": dimensions}
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("9 Gorham Street, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#partialLotDimensions")).to_contain_text("43.5 ft street frontage")
    expect(page.locator("#partialLotDimensions")).to_contain_text("91.61 and 99 ft")
    expect(page.locator("#partialLotDimensions")).to_contain_text("not a survey or a verified zoning width")
    expect(page.get_by_role("link", name="City assessor map 17")).to_have_attribute("href", dimensions["source_url"])
    expect(page.locator("#results")).to_be_hidden()


def test_cambridge_zoning_shows_inclusionary_threshold_without_unit_count(page, app_url):
    from zoning_density import cambridge_c1_base_reference

    page.route("**/api/property?*", lambda route: route.fulfill(json={
        "ready": False, "status": "incomplete",
        "base_zoning_unit_rule": cambridge_c1_base_reference(4999.8, 5200),
        "cambridge_residential_tax_reference": {"fiscal_year": 2027,
            "annual_base_tax_usd": 13660.92, "monthly_equivalent_usd": 1138.41,
            "assessed_value_usd": 1965600, "rate_per_thousand_usd": 6.95,
            "assessment_source_url": "https://data.cambridgema.gov/Assessing/Cambridge-Property-Database-FY2027/4xjz-zvc9",
            "rate_source_url": "https://www.cambridgema.gov/departments/finance/propertytaxinformation"},
        "cambridge_assessor_areas": {"parcel_number":"test-95", "fiscal_year":2027,
            "source_url":"https://www.cambridgema.gov/propertydatabase", "assessor_living_sqft":2040,
            "assessor_unfinished_basement_gross_sqft":920, "assessor_finished_basement_gross_sqft":0},
        "cambridge_overlay_map": {"status": "none_in_this_layer", "intersections": [],
            "source_url": "https://www.cambridgema.gov/gis/gisdatadictionary/cdd/cdd_zoningoverlaydistricts"},
        "parcel_record": {"parcel_number": "test-95", "assessor_site_address": "95 MAGAZINE ST",
                          "match": "verified_address", "source": "MassGIS assessor extract"},
    }))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("95 Magazine St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    assessed = page.locator("#partialCambridgeAreas")
    expect(assessed).to_contain_text("2,040 sf reported living area")
    expect(assessed).to_contain_text("920 sf reported gross unfinished basement area")
    expect(assessed).to_contain_text("Do not add these figures together")
    costs = page.locator("#partialCostReference")
    expect(costs.get_by_text("$13,660.92", exact=False)).to_be_hidden()
    costs.locator("summary").click()
    expect(costs).to_contain_text("$13,660.92 per year ($1,138.41 monthly equivalent)")
    expect(costs).to_contain_text("not a tax bill or a redevelopment budget")
    expect(costs.get_by_role("link", name="Cambridge tax rates")).to_have_attribute(
        "href", "https://www.cambridgema.gov/departments/finance/propertytaxinformation")
    rule = page.locator("#partialUnitRule")
    expect(rule).to_contain_text("do not set a residential lot-area-per-unit limit")
    expect(rule).to_contain_text("5,000 sf minimum")
    expect(rule).to_contain_text("area sources disagree")
    expect(rule).to_contain_text("10 or more dwelling units or 10,000 sf or more of gross residential floor area")
    expect(rule).to_contain_text("20% affordability calculation uses net dwelling-unit area")
    expect(rule.get_by_role("link", name="City inclusionary housing form")).to_be_visible()
    mapped = page.locator("#partialMappedChecks")
    mapped.locator("summary").click()
    expect(mapped).to_contain_text("No intersection in this City layer.")
    expect(mapped).to_contain_text("Other layers, current law and project-specific rules still need review.")
    expect(rule.get_by_role("link", name="Cambridge multifamily zoning")).to_be_visible()
    dimensions = page.locator("#partialDevelopmentChecks")
    expect(dimensions.locator("li").first).to_be_hidden()
    dimensions.locator("summary").click()
    expect(dimensions).to_contain_text("4 stories and 45 ft above grade")
    expect(dimensions).to_contain_text("10 ft front and 5 ft side or rear setbacks")
    expect(dimensions).to_contain_text("30% qualifying open space")
    expect(dimensions).to_contain_text("does not establish the buildable footprint")
    expect(dimensions.get_by_role("link", name="Adopted City open-space rules")).to_be_visible()
    expect(dimensions).to_contain_text("exceeding both 3 stories and 35 ft above grade")
    expect(dimensions).to_contain_text("at least 20 days and starts at least 10 days")
    expect(dimensions.get_by_role("link", name="Adopted notice rule")).to_have_attribute("href",
        "https://www.cambridgema.gov/-/media/files/cdd/zoningdevel/amendments/2024/multifamilyhousing/"
        "250210ord20251multifamilyhousingzoningpetitionpartoneordainedasamendedfeb102025final.pdf#page=22")
    expect(dimensions).to_contain_text("an existing curb cut does not establish parking capacity", ignore_case=True)
    expect(dimensions).to_contain_text("Basements proposed for occupancy can trigger flood-resilience review")

    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_somerville_occupancy_index_keeps_city_descriptions_scoped_to_each_entry(page, app_url):
    page.route("**/api/property?*", lambda route: route.fulfill(json={
        "ready": False, "status": "incomplete",
        "parcel_record": {"match": "verified_address", "parcel_number": "34-D-7",
                          "assessor_site_address": "156 ALBION ST", "source": "Municipal GIS"},
        "remaining_checks": ["Verify existing buildings and lawful dwelling units"],
        "permit_coverage": {"municipality": "Somerville", "coverage_note": "Not proof of occupancy."},
    }))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    url = "https://data.somervillema.gov/resource/nneb-s3f7.json?application_number=CO26-000011"
    page.route("**/api/permits?*", lambda route: route.fulfill(json={"status": "found", "records": [],
        "occupancy_index": {"status": "found", "entries": [
            {"id": "CO26-000011", "classification": "issued_index_entry", "date": "2026-05-05",
             "city_scope_excerpt": "First floor and basement suspended.", "restriction_mentioned": True,
             "source_url": url},
            {"id": "CO26-000092", "classification": "issued_index_entry", "date": "2026-08-14",
             "city_scope_excerpt": "CO for the Backyard Cottage", "restriction_mentioned": False},
        ]}}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("156 Albion St, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    page.get_by_text("Building permits and applications").click()
    index = page.locator("#permitOccupancy")
    expect(index).to_contain_text("underlying certificate")
    main = index.locator("p").filter(has_text="CO26-000011")
    expect(main).to_contain_text("possible restriction")
    expect(main.get_by_role("link")).to_have_attribute("href", url)
    cottage = index.locator("p").filter(has_text="CO26-000092")
    expect(cottage).to_contain_text("CO for the Backyard Cottage")
    expect(cottage).not_to_contain_text("possible restriction")
    expect(page.locator("#partialChecks")).to_contain_text("Verify existing buildings and lawful dwelling units")


def test_somerville_nr_baseline_keeps_dimensional_limits_separate_from_site_fit(page, app_url):
    from somerville import assessor_map_dimensions, nr_base_unit_rule

    unit_rule = nr_base_unit_rule()
    page.route("**/api/property?*", lambda route: route.fulfill(json={
        "ready": False, "base_zoning_unit_rule": unit_rule,
        "parcel_record": {"match": "verified_address", "assessor_site_address": "9 GORHAM ST",
                          "parcel_number": "17-A-6"},
        "assessor_map_dimensions": assessor_map_dimensions("17-A-6", "9 Gorham St"),
    }))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("9 Gorham St, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(page.locator("#partialUnitRule")).to_contain_text("not a parcel-wide unit count")
    panel = page.locator("#partialDevelopmentChecks")
    expect(panel.get_by_role("link", name="Adopted City lot and setback table")).to_be_hidden()
    panel.locator("summary").click()
    expect(panel).to_contain_text("34 ft of zoning lot width")
    expect(panel).to_contain_text("36 ft with front driveway access")
    expect(panel).to_contain_text("Tax-map frontage is not a verified zoning width")
    expect(panel).to_contain_text("one principal building and one accessory building")
    expect(panel).to_contain_text("deleted the old rule requiring an existing triple-decker")
    expect(panel).to_contain_text("Do not carry an existing use, footprint or unit count into a rebuild")
    expect(panel).to_contain_text("since July 1, 2026")
    expect(panel).to_contain_text("must meet current height, story and setback rules")
    expect(panel).to_contain_text("not the need for permits")
    expect(panel.get_by_role("link", name="Enacted FY27 budget §43")).to_have_attribute(
        "href", unit_rule["building_placement_reference"]["state_alteration_reference"]["enacted_text_url"])
    expect(panel.get_by_role("link", name="Adopted City amendment showing the deletion")).to_have_attribute(
        "href", unit_rule["building_placement_reference"]["source_url"])
    expect(panel).to_contain_text("not a buildable footprint")
    expect(panel.get_by_role("link", name="Adopted City lot and setback table")).to_have_attribute(
        "href", unit_rule["dimensional_reference"]["source_url"])
    expect(panel).to_contain_text("576 sf per floor plate and 1.5 stories")
    expect(panel).to_contain_text("Do not add this dwelling to the main-building count")
    expect(panel.get_by_role("link", name="City cottage massing table")).to_have_attribute(
        "href", unit_rule["local_backyard_cottage_reference"]["massing_url"])
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_arlington_b5_reports_the_lot_area_divisor_without_implying_overlay_yield(page, app_url):
    from zoning_density import arlington_b5_base_reference

    rule = arlington_b5_base_reference(22000, 22000, {
        "status": "mapped intersection", "labels": ["Mass Ave/Broadway Multi-Family Housing"],
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json={
        "ready": False, "base_zoning_unit_rule": rule,
        "parcel_record": {"match": "verified_address", "assessor_site_address": "655 MASSACHUSETTS AVE",
                          "parcel_number": "example-655"},
    }))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("655 Massachusetts Ave, Arlington, MA")
    page.get_by_role("button", name="Explore property").click()
    line = page.locator("#partialUnitRule")
    expect(line).to_contain_text("550 sf of lot area per dwelling")
    expect(line).to_contain_text("multifamily overlay intersection")
    expect(line).not_to_contain_text("40 whole dwellings")
    expect(line.get_by_role("link", name="Town B5 dimensional table")).to_be_visible()
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_cambridge_permit_panel_does_not_promote_reported_units_to_legal_count(page, app_url):
    from permit_research import CAMBRIDGE_CO_DATA, CAMBRIDGE_ALTERATIONS_API, CAMBRIDGE_HOUSING_API

    page.route("**/api/property?*", lambda route: route.fulfill(json={
        "ready": False, "status": "incomplete", "parcel_record": {
            "match": "verified_address", "parcel_number": "36-13", "assessor_site_address": "21–23 HUNTING ST"},
        "permit_coverage": {"municipality": "Cambridge", "source_url": CAMBRIDGE_CO_DATA},
    }))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.route("**/api/permits?*", lambda route: route.fulfill(json={
        "status": "partial", "records": [], "source_url": CAMBRIDGE_CO_DATA,
        "occupancy_index": {"status": "no_matches", "entries": [], "source_url": CAMBRIDGE_CO_DATA},
        "cambridge_housing_index": {"status": "found", "indexed_permit_sequences": [
            {"project_id": 909, "basis": "linked_city_permit_rows_not_occupancy", "reported_units_by_stage": [2, 1, 2]},
        ], "entries": [
            {"address": "21 Hunting St", "year": 2023, "permit_type": "New Construction",
             "prior_units_in_city_row": 1, "permitted_units_in_city_row": 2, "source_url": CAMBRIDGE_HOUSING_API},
            {"address": "23 Hunting St", "year": 2023, "permit_type": "Addition/Alteration",
             "prior_units_in_city_row": 2, "permitted_units_in_city_row": 1, "source_url": CAMBRIDGE_HOUSING_API},
        ]},
        "cambridge_alteration_index": {"status": "found", "entries": [{
            "id": "23574", "address": "23 Hunting St", "date": "2018-10-17",
            "classification": "issued_index_entry", "approved_work": "Replace existing side steps",
            "applicant_reported_existing_dwellings": 2, "declared_estimate": 9250,
            "source_url": CAMBRIDGE_ALTERATIONS_API,
        }]},
    }))
    page.goto(app_url)
    page.get_by_role("combobox").fill("21-23 Hunting St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    page.get_by_text("Building permits and applications").click()
    panel = page.locator("#permitOccupancy")
    expect(panel).to_contain_text("No online match does not mean the property lacks lawful approval")
    expect(panel).to_contain_text("23574 · 23 Hunting St")
    expect(panel).to_contain_text("Applicant reported 2 existing dwelling(s)")
    expect(panel).to_contain_text("not a certificate or parcel-wide legal count")
    expect(panel).to_contain_text("Housing permit history")
    expect(panel).to_contain_text("Do not add their unit counts")
    expect(panel).to_contain_text("2 → 1 → 2. This is permit history, not a current legal unit count.")
    expect(panel).to_contain_text("1 before, 2 permitted")
    expect(panel).to_contain_text("2 before, 1 permitted")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_cambridge_cost_example_keeps_two_scopes_at_one_project(page, app_url):
    from construction_references import cambridge_renovation_permit_reference

    addr="21–23 Hunting Street"
    page.route("**/api/property?*", lambda route: route.fulfill(json={
        "ready": False, "status": "incomplete",
        "parcel_record": {"match": "verified_address", "parcel_number": "36-13", "assessor_site_address": addr},
        "renovation_permit_reference": cambridge_renovation_permit_reference("36-13",addr),
    }))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("21-23 Hunting St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    panel=page.locator("#partialCostReference")
    panel.locator("summary").click()
    expect(panel).to_contain_text("$865,000")
    expect(panel).to_contain_text("$360,000")
    expect(panel).to_contain_text("not two independent cost examples")
    expect(panel).to_contain_text("does not isolate the cost of basement work")
    expect(panel).not_to_contain_text("$1,225,000")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_exact_cambridge_flood_levels_load_only_when_development_checks_open(page, app_url):
    from cambridge_flood import SOURCE
    from zoning_density import cambridge_c1_base_reference

    queries = []
    page.route("**/api/property?*", lambda route: route.fulfill(json={
        "ready": False, "status": "incomplete",
        "base_zoning_unit_rule": cambridge_c1_base_reference(4410, 4263),
        "parcel_record": {"parcel_number": "36-13", "assessor_site_address": "21-23 HUNTING ST, Cambridge, MA",
                          "match": "verified_address", "source": "City parcel map"},
    }))
    def flood(route):
        queries.append(route.request.url)
        route.fulfill(json={"status": "verified_map_record", "parcel_number": "36-13",
                            "datum": "Cambridge City Base", "projection_year": 2070,
                            "ltfe_10pct_ft": 21.2, "ltfe_1pct_ft": 23.3,
                            "modeled_ground_min_ft": 20.8, "modeled_ground_max_ft": 22.2,
                            "habitable_protection_above_modeled_ground_ft": {"min_ft": 1.1, "max_ft": 2.5},
                            "design_guidance_url": "https://www.cambridgema.gov/services/climateresiliencezoning",
                            "source_url": SOURCE})
    page.route("**/api/cambridge/flood-elevations?*", flood)
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("21-23 Hunting St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    checks = page.locator("#partialDevelopmentChecks")
    expect(checks.locator("summary")).to_be_visible()
    assert not queries
    checks.locator("summary").click()
    expect(checks).to_contain_text("10% annual chance elevation 21.2 ft; 1% annual chance elevation 23.3 ft")
    expect(checks).to_contain_text("Modeled parcel ground: 20.8 ft to 22.2 ft")
    expect(checks).to_contain_text("not surveyed grades, proof of basement eligibility, or flood-compliance approval")
    expect(checks).to_contain_text("living and sleeping areas and critical equipment")
    expect(checks).to_contain_text("1.1–2.5 ft above")
    expect(checks).to_contain_text("This is not a required floor rise")
    expect(checks.get_by_role("link", name="City flood design requirements")).to_be_visible()
    expect(checks.get_by_role("link", name="Official FloodViewer")).to_have_attribute("href", SOURCE)
    assert len(queries) == 1 and "parcel=36-13" in queries[0] and "address=21-23+HUNTING+ST" in queries[0]
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_cambridge_public_cost_rates_are_not_a_parcel_budget(page, app_url):
    from construction_references import cambridge_new_construction_reference
    payload = {"ready": False, "market_cost_reference": cambridge_new_construction_reference("36-13", "21-23 Hunting St"),
               "parcel_record": {"parcel_number": "36-13", "assessor_site_address": "21-23 HUNTING ST",
                                 "match": "verified_address", "source": "City parcel map"}}
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("21-23 Hunting St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    costs = page.locator("#partialCostReference")
    expect(costs.locator("#partialCostRates")).to_be_hidden()
    costs.locator("summary").click()
    expect(costs).to_contain_text("Wood frame (1–4 story prototype): $320 per sq ft in hard costs")
    expect(costs).to_contain_text("Belowground structured $85,000")
    expect(costs).to_contain_text("not a range, a current bid, or a budget for this property")
    expect(costs).to_contain_text("$20 per $1,000 of declared construction cost")
    expect(costs.get_by_role("link", name="City building fee schedule")).to_be_visible()
    expect(costs).to_contain_text("307 Columbia St (about 0.31 mi away): 9 units, 3 stories")
    expect(costs).to_contain_text("new-build permit declares $2,150,000")
    expect(costs).to_contain_text("separate demolition permit declares $45,000")
    expect(costs).to_contain_text("Do not add these figures")
    expect(costs.get_by_role("link", name="City new-build permit 1202812")).to_be_visible()
    mixed = costs.locator("#partialMixedScopeReference")
    expect(mixed).to_contain_text("One nearby project: renovation and new construction")
    expect(mixed).to_contain_text("37 Webster Ave")
    expect(mixed).to_contain_text("permit filed under 35 Webster Ave")
    expect(mixed).to_contain_text("June 2022 declaration: $650,000")
    expect(mixed).to_contain_text("permit scope does not match this address")
    expect(mixed).to_contain_text("check the original certificates")
    expect(mixed.get_by_role("link", name="Building permit 171360")).to_be_visible()
    expect(mixed.get_by_role("link", name="Occupancy index 1204129")).to_be_visible()
    expect(mixed).not_to_contain_text("$1,450,000")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_cambridge_archival_building_evidence_does_not_clear_demolition(page, app_url):
    from cambridge_parcels import ASSESSOR_SOURCE, demolition_reference
    assessment = {"parcel_number": "36-13", "fiscal_year": 2027, "source_url": ASSESSOR_SOURCE,
                  "assessor_year_built": 1873}
    reference = demolition_reference("36-13", "21-23 Hunting St", assessment)
    payload = {"ready": False, "cambridge_demolition_reference": reference,
               "cambridge_mapped_building_outlines": {"parcel_number": "36-13", "primary_map_outlines": 2,
                 "outbuilding_map_outlines": 1, "primary_overlap_sqft_approx": 1993,
                 "outlines_cross_mapped_boundary": True, "source_url": "https://www.cambridgema.gov/gis/gisdatadictionary/basemap/basemap_buildings"},
               "parcel_record": {"parcel_number": "36-13", "assessor_site_address": "21-23 HUNTING ST",
                                 "match": "verified_address", "source": "City parcel map"}}
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("21-23 Hunting St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    checks = page.locator("#partialDevelopmentChecks")
    checks.locator("summary").click()
    expect(checks).to_contain_text("The assessor entry reports 1873")
    expect(checks).to_contain_text("1964 architectural inventory describes a residential double")
    expect(checks).to_contain_text("not a present unit count")
    expect(checks).to_contain_text("not an automatic delay")
    outlines = page.locator("#partialCambridgeOutlines")
    expect(outlines).to_contain_text("2 main building outline(s), about 1,993 sq ft")
    expect(outlines).to_contain_text("does not verify current structures, legal units, open space, or a surveyed site fit")
    expect(checks.get_by_role("link", name="Historical Commission inventory")).to_have_attribute(
        "href", reference["historical_inventory"]["source_url"])
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_cambridge_assessor_condo_research_is_optional_and_not_a_valuation(page, app_url):
    seen = []
    payload = {"ready": False, "cambridge_condo_research_available": True,
               "parcel_record": {"parcel_number": "36-13", "assessor_site_address": "21-23 HUNTING ST",
                                 "match": "verified_address", "source": "Cambridge City GIS"}}
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))

    def grouped(route):
        seen.append(route.request.url)
        route.fulfill(json={"status": "research_only", "parcel_number": "36-13",
            "source_url": "https://data.cambridgema.gov/Assessing/Cambridge-Property-Database-FY2027/4xjz-zvc9",
            "assessor_snapshot_vintage": {"fiscal_year": 2027, "citywide_latest_reported_date": "2026-02-04",
                "source_url": "https://data.cambridgema.gov/resource/4xjz-zvc9.json"},
            "groups": [{"status":"assessor_leads_only", "beds":1, "example_living_sqft":650,
                "radius_miles":.25, "distinct_parent_parcels":3, "records":[{
                    "address":"305 Webster Ave","unit":"204","distance_miles":.19,"assessor_living_sqft":568,
                    "assessor_sale_date":"2024-11-12","book":83461,"page":582,
                    "historical_transfer_context":{"status":"older_assessor_transfer","prior_date_reported":"2021-02-23",
                        "prior_book":77038,"prior_page":148,"source_url":"https://data.cambridgema.gov/resource/eey2-rv59.json"},
                    "inclusionary_project_context":{"status":"known_project_covenant_only",
                        "source_url":"https://www.cambridgema.gov/cdd/housing"}
                }], "reviewed_renovation_references": [{
                    "address":"99 Fifth St","unit":"2","distance_miles":.451,"assessor_living_sqft":578,
                    "city_renovation_context":{"status":"reviewed_renovation_reference_only",
                        "permit_alias":"120 Thorndike St","whole_building_index_date":"2024-11-12",
                        "unit_card_url":"https://www.cambridgema.gov/propertydatabase/207556"}
                }]}, {"status": "assessor_leads_only", "beds": 2, "example_living_sqft": 900,
                "radius_miles": 0.25, "distinct_parent_parcels": 3, "records": [{
                    "address": "747 Cambridge St", "unit": "3", "distance_miles": 0.126,
                    "assessor_living_sqft": 1000, "full_baths": 2, "half_baths": 0,
                    "assessor_sale_date": "2025-12-02", "book": 84949, "page": 528,
                    "assessor_sale_price": 1195000,
                    "mixed_use_hearing_context": {
                        "status": "mixed_use_hearing_context_only",
                        "zoning_vote_url":"https://www.cambridgema.gov/-/media/files/inspectionalservicesdepartment/bza/2023transcripts/121423.pdf#page=27",
                        "state_hearing_url":"https://www.mass.gov/doc/architectural-access-board-minutes-82624/download#page=2",
                    },
                    "assessor_record_url": "https://data.cambridgema.gov/resource/4xjz-zvc9.json",
                }, {
                    "address": "145 Willow St", "unit": "1", "distance_miles": 0.02,
                    "assessor_living_sqft": 1004, "full_baths": 2, "half_baths": 0,
                    "assessor_sale_date": "2024-04-05", "book": 82641, "page": 125,
                    "city_parking_hearing_context": {
                        "status": "hearing_context_only", "original_case": "BZA-117337",
                        "amended_case": "BZA-221566",
                        "original_source_url": "https://www.cambridgema.gov/-/media/files/inspectionalservicesdepartment/bza/2021transcripts/62421.pdf#page=84",
                        "parking_testimony_url": "https://www.cambridgema.gov/-/media/files/inspectionalservicesdepartment/bza/2023transcripts/062923.pdf#page=149",
                        "plan_label_conflict_url": "https://www.cambridgema.gov/citycalendar/-/media/4A986B0B0F7B453AAC98519CD9484B08.ashx#page=7",
                        "amended_vote_url": "https://www.cambridgema.gov/-/media/files/inspectionalservicesdepartment/bza/2023transcripts/062923.pdf#page=155",
                    },
                }]}]})

    page.route("**/api/cambridge/nearby-condo-research?*", grouped)
    page.goto(app_url)
    page.get_by_role("combobox").fill("21-23 Hunting St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    trigger = page.get_by_text("Nearby condo sale records to verify")
    expect(trigger).to_be_visible()
    assert seen == []
    trigger.click()
    panel = page.locator("#partialCambridgeCondoResearch")
    expect(panel).to_contain_text("747 Cambridge St · Unit 3")
    expect(panel).to_contain_text("3 matching parent parcel(s) within 0.25 mi")
    expect(panel).to_contain_text("99 Fifth St · Unit 2 · 0.451 mi · 578 City living sq ft")
    expect(panel).to_contain_text("Not ground-up construction.")
    expect(panel.get_by_role("link", name="City unit card")).to_have_attribute(
        "href", "https://www.cambridgema.gov/propertydatabase/207556")
    expect(panel).to_contain_text("Book 84949, page 528 (City reference)")
    expect(panel).to_contain_text("A plan labels it Unit 1, but the hearing testimony assigns it to the third-floor home")
    expect(panel).to_contain_text("recorded allocation is unresolved")
    expect(panel).to_contain_text("2026-02-04. This is not a live closing feed")
    expect(panel.get_by_role("link", name="City snapshot date query")).to_have_attribute(
        "href", "https://data.cambridgema.gov/resource/4xjz-zvc9.json")
    expect(panel.get_by_role("link", name="Parking testimony")).to_have_attribute(
        "href", "https://www.cambridgema.gov/-/media/files/inspectionalservicesdepartment/bza/2023transcripts/062923.pdf#page=149")
    expect(panel).to_contain_text("mixed-use project, not a residential-only match")
    expect(panel).to_contain_text("do not confirm Unit 3’s deeded parking")
    expect(panel.get_by_role("link", name="State accessibility vote")).to_have_attribute(
        "href", "https://www.mass.gov/doc/architectural-access-board-minutes-82624/download#page=2")
    expect(panel).not_to_contain_text("1,195,000")
    expect(panel).to_contain_text("2021-02-23 (Book 77038, page 148)")
    expect(panel).to_contain_text("not treat the recent sale as a first sale")
    expect(panel).to_contain_text("do not say whether this unit is restricted or market-rate")
    expect(panel).to_contain_text("not verified comparables")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()
    assert len(seen) == 1 and "parcel=36-13" in seen[0]

def test_somerville_other_building_certificates_stay_separate(page, app_url):
    page.route("**/api/property?*", lambda route: route.fulfill(json={
        "ready": False, "parcel_record": {"match": "verified_address", "parcel_number": "12-C-1",
                                          "assessor_site_address": "1004 BROADWAY"},
        "permit_coverage": {"municipality": "Somerville", "coverage_note": "Not proof of occupancy."},
    }))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.route("**/api/permits?*", lambda route: route.fulfill(json={"status": "found", "records": [],
        "occupancy_index": {"status": "found", "entries": [{"id": "CO26-000032", "address": "1004 Broadway",
            "classification": "issued_index_entry", "date": "2026-10-30"}],
            "other_addresses_on_same_city_parcel": [{"id": "CO26-000034", "address": "10 Corinthian Rd",
                "status": "Approved/Waiting for Payment", "classification": "not_confirmed_issued"}]},
    }))
    page.goto(app_url)
    page.get_by_role("combobox").fill("1004 Broadway, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    page.get_by_text("Building permits and applications").click()
    panel = page.locator("#permitOccupancy")
    expect(panel).to_contain_text("1004 Broadway · City index records issuance 2026-10-30")
    expect(panel).to_contain_text("Other addresses on the same City parcel")
    expect(panel).to_contain_text("Do not add their unit counts")
    expect(panel).to_contain_text("10 Corinthian Rd · Not verified issued (city status: Approved/Waiting for Payment)")
    expect(page.locator("#results")).to_be_hidden()


def test_cambridge_partial_permits_load_without_setup_and_keep_work_scoped(page, app_url):
    from urllib.parse import parse_qs, urlsplit
    import cambridge_parcels
    from research_pipeline import public_report
    from permit_research import CAMBRIDGE_CO_DATA, CAMBRIDGE_ELECTRICAL_API

    payload = public_report({
        "municipality_match": {"municipality": "Cambridge"},
        "verification": {"parcel": cambridge_parcels.VERIFICATION},
        "parcel": {"parcel_number": "36-13", "assessor_site_address": "21-23 Hunting St"},
    })
    permit_calls = []
    def permit_response(route):
        permit_calls.append(parse_qs(urlsplit(route.request.url).query))
        route.fulfill(json={
            "status": "found", "records": [], "source_url": CAMBRIDGE_CO_DATA,
            "occupancy_index": {"status": "no_matches", "entries": [], "source_url": CAMBRIDGE_CO_DATA},
            "cambridge_electrical_index": {"status": "found", "entries": [{
                "id": "1155841", "address": "23 Hunting St", "issued_on": "2025-03-18",
                "applicant_trade_scope": "wire new single family home to code",
                "declared_electrical_estimate": 32000,
                "source_url": CAMBRIDGE_ELECTRICAL_API,
            }]},
        })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/permits?*", permit_response)
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("21-23 Hunting St, Cambridge, MA")
    with page.expect_response(lambda r: "/api/permits?" in r.url):
        page.get_by_role("button", name="Explore property").click()
    assert permit_calls == [{"municipality": ["Cambridge"], "address": ["21-23 Hunting St"], "parcel": ["36-13"]}]
    details = page.locator("#permitDetails")
    expect(details.get_by_text("Completed electrical permit records")).to_be_hidden()
    details.locator("summary").click()
    expect(details).to_contain_text("No exact address and parcel matches in this index.")
    expect(details).to_contain_text("does not establish construction completion, lawful occupancy")
    expect(details).to_contain_text("Declared electrical estimate: $32,000. Not a total project cost.")
    expect(page.locator("#results")).to_be_hidden()


def test_somerville_occupancy_chronology_is_not_a_current_count(page, app_url):
    page.route("**/api/property?*", lambda route: route.fulfill(json={
        "ready": False, "status": "incomplete",
        "parcel_record": {"match": "verified_address", "parcel_number": "8-A-45",
                          "assessor_site_address": "233 POWDER HOUSE BLVD"},
        "remaining_checks": ["Verify existing buildings and lawful dwelling units"],
        "permit_coverage": {"municipality": "Somerville", "coverage_note": "Not proof of occupancy."},
    }))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.route("**/api/permits?*", lambda route: route.fulfill(json={
        "status": "partial", "records": [], "occupancy_index": {"status": "found", "entries": [],
            "reported_scope_change": {"basis": "dated_city_index_descriptions_only",
               "earlier_id": "CO23-000146", "later_id": "CO25-000179",
               "earlier_households_in_description": 2, "later_households_in_description": 1}},
    }))
    page.goto(app_url)
    page.get_by_role("combobox").fill("233 Powder House Blvd, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    page.get_by_text("Building permits and applications").click()
    index = page.locator("#permitOccupancy")
    expect(index).to_contain_text("CO23-000146 as 2-family")
    expect(index).to_contain_text("CO25-000179 as a later conversion to 1-family")
    expect(index).to_contain_text("Do not add them")
    expect(page.locator("#partialChecks")).to_contain_text("Verify existing buildings and lawful dwelling units")


def test_nearby_cambridge_permit_search_is_lazy_and_not_underwriting(page, app_url):
    from construction_references import cambridge_new_construction_reference
    from cambridge_new_build_leads import API

    payload = {"ready": False, "market_cost_reference": cambridge_new_construction_reference("36-13", "21-23 Hunting St"),
               "parcel_record": {"parcel_number": "36-13", "assessor_site_address": "21-23 Hunting St",
                                 "match": "verified_address", "source": "Cambridge municipal address and parcel GIS"}}
    hits = []
    def lookup(route):
        hits.append(route.request.url)
        row = {"permit_id": "1213857", "address": "51 Porter St", "distance_miles": .093, "stories": 3,
               "dwellings": 9, "gross_sqft": 9998, "construction_declared_usd": 2268600,
               "issued_on": "2026-09-14", "source_url": API + "?id=1213857"}
        route.fulfill(json={"status": "research_only", "parcel_number": "36-13", "entries": [row]})
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.route("**/api/cambridge/nearby-new-builds?*", lookup)
    page.goto(app_url)
    page.get_by_role("combobox").fill("21-23 Hunting St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    costs = page.locator("#partialCostReference")
    costs.locator(":scope > summary").click()
    assert not hits
    costs.get_by_text("Search nearby small-project permit declarations").click()
    expect(costs).to_contain_text("51 Porter St · 0.09 mi · 3 stories · 9 units")
    expect(costs).to_contain_text("$2,268,600 declared construction cost")
    expect(costs).to_contain_text("not comparable sales, bids, actual costs, or inputs")
    expect(costs.get_by_role("link", name="Cambridge permit 1213857")).to_be_visible()
    assert len(hits) == 1 and "parcel=36-13" in hits[0]
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_somerville_ur_density_explains_which_area_to_use_without_unit_count(page, app_url):
    from zoning_density import somerville_ur_apartment_density_reference

    payload = {"ready": False, "base_zoning_unit_rule": somerville_ur_apartment_density_reference(),
               "parcel_record": {"parcel_number": "12-A-3", "assessor_site_address": "5 TEST ST",
                                 "match": "verified_address", "source": "City parcel map"}}
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("5 Test St, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialUnitRule")
    expect(panel).to_contain_text("adjusted building gross floor area, not lot area")
    expect(panel).to_contain_text("1,500 below 5,000 sq ft")
    expect(panel).to_contain_text("No unit count shown")
    expect(panel.get_by_role("link", name="Parking exclusions and rounding")).to_be_visible()
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_atlas_only_preview_says_base_zoning_unverified(page, app_url):
    from municipal_zoning import ATLAS_SOURCE
    from zoning_feasibility import first_pass

    parcel = {"match": "verified_address", "assessor_site_address": "17 HARTWELL AVE", "parcel_number": "sample"}
    screen = first_pass("LEXINGTON", {"parcel_record": parcel}, [], {
        "status": "Mapped Section 3A district intersection", "source_url": ATLAS_SOURCE, "districts": [
            {"code": "LEX01", "name": "Hartwell Avenue", "parcel_overlap_pct": 60}], "modeled_units": 455,
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json={
        "ready": False, "parcel_record": parcel, "zoning_feasibility": screen
    }))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("17 Hartwell Ave, Lexington, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified.")
    expect(panel).to_contain_text("Hartwell Avenue: Covers part of the mapped lot.")
    expect(panel).to_contain_text("does not rule out local multifamily zoning")
    expect(panel).not_to_contain_text("455")
    expect(panel).not_to_contain_text("null")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_lowell_amendment_conflict_is_not_rendered_as_operative_base_or_financial_result(page, app_url):
    from municipal_zoning import LOWELL, LOWELL_BRANCH_ACT, LOWELL_BRANCH_VOTE
    from research_pipeline import public_report

    loc_id = "F_703165_3057389"
    payload = public_report({
        "municipality_match": {"municipality": "Lowell"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"parcel_number": loc_id, "loc_id": loc_id, "assessor_site_address": "121 BRANCH ST"},
        "municipal_amendment_map_code": "TMF",
        "constraints": [{"source_url": LOWELL + "/4", "status": "mapped intersection", "labels": ["MFOM"]}],
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("121 Branch St, Lowell, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Withheld")
    expect(panel).to_contain_text("City GIS: Shows TMF; this is not reported as the current district.")
    expect(panel).to_contain_text("The City Council adopted a TMU district extension")
    expect(panel.locator(f'a[href="{LOWELL_BRANCH_ACT}"]')).to_be_visible()
    expect(panel.locator(f'a[href="{LOWELL_BRANCH_VOTE}"]')).to_be_visible()
    expect(panel).to_contain_text("See item 4.2 in the meeting minutes.")
    expect(panel).to_contain_text("200 sq ft of lot area per dwelling")
    expect(panel).not_to_contain_text("What base zoning allows")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_lowell_pawtucket_vote_shows_without_an_observed_map_conflict(page, app_url):
    from municipal_zoning import LOWELL_PAWTUCKET_ACT, LOWELL_PAWTUCKET_VOTE
    from research_pipeline import public_report

    loc_id = "F_691824_3058089"
    payload = public_report({
        "municipality_match": {"municipality": "Lowell"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"parcel_number": loc_id, "loc_id": loc_id, "assessor_site_address": "1190 PAWTUCKET BLVD"},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("1190 Pawtucket Blvd, Lowell, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("The City GIS could not corroborate the adopted change")
    expect(panel).to_contain_text("The City Council adopted a SMU district extension")
    expect(panel).to_contain_text("See item 4.1 in the meeting minutes.")
    expect(panel.locator(f'a[href="{LOWELL_PAWTUCKET_ACT}"]')).to_be_visible()
    expect(panel.locator(f'a[href="{LOWELL_PAWTUCKET_VOTE}"]')).to_be_visible()
    expect(panel).not_to_contain_text("Shows SSF")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_gorham_cottage_reference_keeps_permits_and_sale_evidence_separate(page, app_url):
    from construction_references import somerville_cottage_scope_reference
    address = "9 GORHAM ST"
    payload = {"ready": False, "parcel_record": {
        "match": "verified_address", "assessor_site_address": address, "parcel_number": "17-A-6",
    }, "nearby_cottage_scope_reference": somerville_cottage_scope_reference("17-A-6", address)}
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("9 Gorham St, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialDevelopmentChecks")
    panel.locator("summary").click()
    expect(panel).to_contain_text("37 Kingston St Unit R (about 0.17 mi away)")
    expect(panel).to_contain_text("$350,000")
    expect(panel).to_contain_text("$20,000")
    expect(panel).to_contain_text("Not a pricing comparable")
    expect(panel.get_by_role("link", name="City Condo Review Board vote")).to_be_visible()
    expect(panel).not_to_contain_text("$370,000")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_somerville_historical_listing_requires_legal_use_verification(page, app_url):
    from somerville_parcel_evidence import reviewed_parcel_evidence
    parcel = {"parcel_number": "17-A-6", "assessor_site_address": "9 GORHAM ST", "match": "verified_address"}
    page.route("**/api/property?*", lambda route: route.fulfill(json={
        "ready": False, "parcel_record": parcel, "somerville_parcel_evidence": reviewed_parcel_evidence(parcel),
    }))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("9 Gorham St, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    context = page.locator("#partialHistoricalLayout")
    expect(context).to_contain_text("2 units in the main building and 1 in the rear carriage house")
    expect(context).to_contain_text("not proof of current occupancy or lawful units")
    expect(context.get_by_role("link", name="Historical broker listing")).to_be_visible()
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_somerville_appeal_denial_does_not_label_cottage_denied_or_occupied(page, app_url):
    from somerville_parcel_evidence import reviewed_parcel_evidence
    parcel = {"parcel_number": "51-E-20", "assessor_site_address": "24 BERKELEY ST", "match": "verified_address"}
    page.route("**/api/property?*", lambda route: route.fulfill(json={
        "ready": False, "parcel_record": parcel, "somerville_parcel_evidence": reviewed_parcel_evidence(parcel),
    }))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("24 Berkeley St, Somerville, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialDevelopmentChecks")
    panel.locator("summary").click()
    expect(panel).to_contain_text("denied the appeal and upheld City permits B25-001643 and B25-001644")
    expect(panel).to_contain_text("not an occupancy certificate")
    expect(panel.get_by_role("link", name="Stamped City decision: findings and vote")).to_be_visible()
    expect(page.locator("#partialHistoricalLayout")).to_be_hidden()


def test_malden_adopted_overlay_stays_separate_from_historical_base_and_atlas_slivers(page, app_url):
    from malden_zoning import MAP_URL, SIGNED_418
    from municipal_zoning import ATLAS_SOURCE
    from research_pipeline import public_report

    payload = public_report({
        "address": "190 PLEASANT ST", "municipality_match": {"municipality": "Malden"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"parcel_number": "51-275-510", "full_number": "51-275-510", "type": "FEE",
                   "loc_id": "F_771529_2980965", "assessor_site_address": "190 PLEASANT ST"},
        "zoning": {"district": "CB", "historical_reference": True, "source_url": MAP_URL,
                   "map_feed": "historical_municipal_geopdf"},
        "multifamily_screen": {"status": "Mapped Section 3A district intersection", "source_url": ATLAS_SOURCE,
                              "districts": [{"code": "165MCMOD_MC", "name": "Malden Center",
                                             "parcel_overlap_pct": 0.7}]},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("190 Pleasant St, Malden, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("Historical map: Central Business")
    expect(panel).to_contain_text("Mandatory Mixed-Use Overlay (MMUD)")
    expect(panel).to_contain_text("400 sq ft of lot area per dwelling")
    expect(panel).to_contain_text("Malden Center: Boundary touch or small overlap only.")
    expect(panel.locator(f'a[href="{SIGNED_418}#page=15"]')).to_be_visible()
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_framingham_signed_partial_rezoning_never_displays_whole_lot_base(page, app_url):
    from framingham_zoning import EAGLE_ORDER
    from research_pipeline import public_report

    payload = public_report({
        "address": "31 VALENTINE RD", "municipality_match": {"municipality": "Framingham"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"parcel_number": "103-22-1218", "full_number": "103-22-1218", "type": "FEE",
                   "loc_id": "F_682115_2932285", "assessor_site_address": "31 VALENTINE RD"},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("31 Valentine Rd, Framingham, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("Business (B) into only part of this lot")
    expect(panel.locator(f'a[href="{EAGLE_ORDER}"]')).to_be_visible()
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_private_state_report_is_visible_without_publishing_an_acquisition_basis(page, app_url):
    from research_pipeline import public_report

    def mock_property(route):
        from urllib.parse import parse_qs, urlsplit

        address = parse_qs(urlsplit(route.request.url).query)["address"][0]
        if address.startswith("21"):
            data = public_report({
                "parcel": {"parcel_number": "36-13", "assessor_site_address": "21-23 Hunting St, Cambridge, MA"},
                "municipality_match": {"municipality": "Cambridge"},
                "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
            })
        else:
            data = {"ready": False, "parcel_record": {"parcel_number": "36-8", "assessor_site_address": address,
                                                       "match": "verified_address"}}
        route.fulfill(json=data)

    page.route("**/api/property?*", mock_property)
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    search = page.get_by_role("combobox")
    search.fill("21-23 Hunting St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    transfer = page.locator("#partialTransferHistory")
    expect(transfer).to_contain_text("private sale that was not put on the market")
    expect(transfer).to_contain_text("not used as an acquisition basis")
    expect(transfer).not_to_contain_text("2,465,209")
    expect(transfer.get_by_role("link", name="State sale code U")).to_have_attribute(
        "href", "https://www.mass.gov/doc/property-type-codes/download#page=13")
    search.fill("31 Hunting St, Cambridge, MA")
    page.get_by_role("button", name="Explore property").click()
    expect(transfer).to_be_hidden()


def test_marlborough_display_keeps_adopted_overlay_separate_from_denial(page, app_url):
    from shapely.geometry import box
    import marlborough_zoning as m
    from research_pipeline import public_report

    parcel = {"parcel_number": "100-15", "loc_id": "M_193020_897955", "assessor_site_address": "343 Forest St"}
    polygon = box(0, 0, 100, 100)
    payload = public_report({"parcel": parcel, "municipality_match": {"municipality": "Marlborough"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "zoning": {"district": "A-3", "source_url": m.SOURCE,
                   "match_method": "At least 98% selected-parcel polygon coverage"},
        "marlborough_map": m.map_review([({"CODE": "AVD", "BASE_ZONE": "A-3"}, polygon, 10_000)] * 2, polygon)})
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("343 Forest St, Marlborough, MA")
    page.get_by_role("button", name="Explore property").click()
    zoning = page.locator("#partialZoningFeasibilityList")
    expect(zoning).to_contain_text("Base district: A-3")
    expect(zoning).to_contain_text("Council denied the submitted two-building, 90-unit proposal")
    expect(zoning).to_contain_text("26 MISC 000280")
    expect(zoning).to_contain_text("90-unit limit applies across the overlay, not to this lot")
    expect(zoning.locator("a[href='" + m.AMES_DECISION + "']")).to_be_visible()
    expect(page.locator("#partialValue")).to_be_hidden()


def test_hingham_vote_does_not_become_current_zoning_or_clear_local_overlays(page, app_url):
    import hingham_zoning as h
    from research_pipeline import public_report

    payload = public_report({
        "address": "230 NORTH STREET", "municipality_match": {"municipality": "Hingham"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"parcel_number": "1310600000001190", "full_number": "1310600000001190",
                   "loc_id": "F_819634_2913707", "type": "FEE", "assessor_site_address": "230 NORTH STREET"},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("230 North Street, Hingham, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("The Attorney General approved the map amendment on August 14, 2026")
    expect(panel).to_contain_text("Statutory posting or publication has not been independently verified")
    expect(panel).to_contain_text("Lincoln Extension (Phase 1) Local Historic District")
    expect(panel).to_contain_text("Town Part B floodplain district: This map layer could not be checked.")
    expect(panel).to_contain_text("Town Part C multifamily overlay: This map layer could not be checked.")
    expect(panel.locator(f'a[href="{h.VOTE_URL}"]').first).to_be_visible()
    expect(panel.locator(f'a[href="{h.AG_APPROVAL}"]')).to_be_visible()
    expect(page.locator("#partialValue")).to_be_hidden()


def test_wellesley_split_base_does_not_hide_rio_or_convert_boundary_touch_to_rights(page, app_url):
    from shapely.geometry import box
    from research_pipeline import public_report
    import wellesley_zoning as w

    parcel = {"parcel_number": "15-6", "full_number": "15-6", "loc_id": "F_724956_2939827",
              "type": "FEE", "assessor_site_address": "150 CEDAR STREET"}
    lot = box(0, 0, 100, 100)
    data = public_report({
        "address": "150 CEDAR STREET", "parcel": parcel, "municipality_match": {"municipality": "Wellesley"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "wellesley_map": w.map_review([("SR15", box(0, 0, 94, 100)), ("Bus", box(94, 0, 100, 100))],
                                      [(w.RIO, lot), (w.WATER, box(100, 0, 120, 100))], lot),
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=data))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("150 Cedar St, Wellesley, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("did not establish one district for this whole parcel")
    expect(panel).to_contain_text("Water Supply Protection District: Boundary touch or small overlap only")
    expect(panel).to_contain_text("does not grant a special permit")
    expect(panel.locator(f'a[href="{w.RIO_NOTICE}"]')).to_be_visible()
    expect(page.locator("#partialValue")).to_be_hidden()


def test_medford_base_snapshot_does_not_grant_underlying_or_overlay_rights(page, app_url):
    import medford_zoning as m
    from research_pipeline import public_report

    payload = public_report({
        "address": "85 GEORGE P HASSETT DR", "municipality_match": {"municipality": "Medford"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"parcel_number": "M-09-13", "full_number": "M-09-13", "type": "FEE",
                   "loc_id": "F_762605_2977645", "assessor_site_address": "85 GEORGE P HASSETT DR"},
        "zoning": {"district": "MS-3", "map_feed": "historical_municipal_geopdf",
                   "source_url": m.MAP_URL, "historical_reference": True},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("85 George P Hassett Drive, Medford, MA")
    page.get_by_role("button", name="Explore property").click()
    z = page.locator("#partialZoningFeasibility")
    expect(z).to_contain_text("Base district: Not verified")
    expect(z).to_contain_text("Medford Square 3 (MS-3) on the May 2026 municipal map")
    expect(z).to_contain_text("existing principal building gross floor area divided by 600 sq ft")
    expect(z).to_contain_text("Medford City Hall overlay (MSO): This map layer could not be checked")
    expect(z).to_contain_text("divides existing principal building gross floor area by 900 sq ft")
    expect(z.locator(f'a[href="{m.LATER_VOTE}"]')).to_be_visible()
    expect(page.locator("#partialValue")).to_be_hidden()


def test_weston_overlay_approval_and_dimensional_rule_are_not_capacity(page, app_url):
    import municipal_zoning
    import weston_zoning as w
    from research_pipeline import public_report

    address = "99 Norumbega Road, Weston, MA"
    payload = public_report({
        "address": address, "municipality_match": {"municipality": "Weston"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"parcel_number": "041_042_001", "full_number": "041_042_001",
                   "loc_id": "F_720826_2952530", "type": "FEE", "assessor_site_address": "99 NORUMBEGA RD"},
        "multifamily_screen": {"source_url": municipal_zoning.ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
            "districts": [{"code": "333MCRR", "name": "IV - Maplewood and CRR", "parcel_overlap_pct": 100,
                           "municipal_submission_date": "2025-10-30"}]},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill(address)
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("Weston MBTA multifamily overlay: D")
    expect(panel).to_contain_text("0.53 floor-area ratio for 99 Norumbega Road")
    expect(panel).to_contain_text("Do not assume 15%")
    expect(panel).not_to_contain_text("0.03 floor-area ratio")
    expect(panel.locator(f'a[href="{w.AG_APPROVAL}"]')).to_be_visible()
    expect(page.locator("#partialValue")).to_be_hidden()


def test_natick_partial_motion_stays_separate_from_base_and_units(page, app_url):
    from natick_zoning import APPROVAL_URL, NOTICE_URL
    from research_pipeline import public_report

    payload = public_report({
        "address": "254 NORTH MAIN ST", "municipality_match": {"municipality": "Natick"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"parcel_number": "12-00000012", "full_number": "12-00000012", "type": "FEE",
                   "loc_id": "F_693479_2936736", "assessor_site_address": "254 NORTH MAIN ST"},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("254 North Main Street, Natick, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("only the Lowell Road frontage")
    expect(panel).to_contain_text("same C-II code")
    expect(panel).to_contain_text("Natick local zoning overlays")
    expect(panel.locator(f'a[href="{APPROVAL_URL}"]')).to_be_visible()
    expect(panel.locator(f'a[href="{NOTICE_URL}"]').first).to_be_visible()
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_concord_overlay_is_on_condominium_parent_and_not_a_unit_entitlement(page, app_url):
    from concord_zoning import NOTICE_URL
    from municipal_zoning import ATLAS_SOURCE
    from research_pipeline import public_report

    p = public_report({
        "address": "707 CONCORD GREENE", "municipality_match": {"municipality": "Concord"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"parcel_number": "3809-101-71", "full_number": "3809-101-71", "type": "FEE",
                   "loc_id": "F_687283_2991627", "assessor_site_address": "707 CONCORD GREENE"},
        "multifamily_screen": {
            "source_url": ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
            "districts": [{"code": "67BAA4", "name": "Subdistrict 4 - Baker Ave Area",
                           "municipal_submission_date": "2026-05-19", "parcel_overlap_pct": 99.9}],
        },
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=p))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("707 Concord Greene, Concord, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("shared condominium parent parcel")
    expect(panel).to_contain_text("floodplain standards")
    expect(panel).to_contain_text("15 homes per acre")
    expect(panel.locator(f'a[href="{NOTICE_URL}"]')).to_be_visible()
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_beverly_rmd_overlay_reports_ordinance_cap_not_yield(page, app_url):
    from beverly_zoning import ARTICLE_XX, SOURCE
    from research_pipeline import public_report

    payload = public_report({
        "address":"28 Bartlett St", "municipality_match":{"municipality":"Beverly"},
        "parcel":{"type":"FEE","parcel_number":"5-371","full_number":"5-371","loc_id":"F_823093_3023431",
                  "assessor_site_address":"28 BARTLETT ST"},
        "verification":{"parcel":"MassGIS address-verified parcel record; not a legal survey"},
        "zoning":{"district":"RMD","source_url":SOURCE,"match_method":"At least 98% selected-parcel polygon coverage"},
        "beverly_map":{"state":"matched","district":"RMD","source_url":SOURCE,"fee_matched":True,"overlay_checked":True,
                       "overlays":[{"code":"MBTA","name":"MBTA Communities Overlay District","share":1},
                                   {"code":"NHL","name":"Fish Flake Hill","share":.996}]},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("28 Bartlett St, Beverly, MA")
    page.get_by_role("button",name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: RMD")
    expect(panel).to_contain_text("ordinance cap of 8 dwellings")
    expect(panel).to_contain_text("not this parcel’s yield")
    expect(panel).to_contain_text("Fish Flake Hill (National Register)")
    expect(panel.locator(f'a[href="{ARTICLE_XX}"]').first).to_be_visible()
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_needham_signed_map_changes_are_not_active_zoning_or_unit_capacity(page, app_url):
    from needham_zoning import AG_APPROVAL, TOWN_RESULTS
    from research_pipeline import public_report

    payload = public_report({
        "address": "888 GREAT PLAIN AVE", "municipality_match": {"municipality": "Needham"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"parcel_number": "1990470000100000", "full_number": "1990470000100000", "type": "FEE",
                   "loc_id": "F_728106_2927152", "assessor_site_address": "888 GREAT PLAIN AVE"},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("888 Great Plain Avenue, Needham, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("Center Business")
    expect(panel).to_contain_text("posting or publication was not independently verified")
    expect(panel).to_contain_text("20 feet")
    expect(panel.locator(f'a[href="{AG_APPROVAL}"]')).to_be_visible()
    expect(panel.locator(f'a[href="{TOWN_RESULTS}"]')).to_be_visible()
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_medway_town_map_is_dated_and_never_shows_unverified_overlay_or_capacity(page, app_url):
    from medway_zoning import MAP_URL, FALL_VOTE_URL
    from research_pipeline import public_report

    payload = public_report({
        "address": "1 RICHARD RD", "municipality_match": {"municipality": "Medway"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"parcel_number": "41-006", "full_number": "41-006", "type": "FEE",
                   "loc_id": "M_207890_878152", "assessor_site_address": "1 RICHARD RD"},
        "zoning": {"district": "AR3", "source_url": MAP_URL, "historical_reference": True,
                   "map_feed": "historical_municipal_geopdf"},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("1 Richard Road, Medway, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("Agricultural Residential III (AR-III)")
    expect(panel).to_contain_text("January 8, 2026")
    expect(panel).to_contain_text("Medway local zoning overlays")
    expect(panel.locator(f'a[href="{FALL_VOTE_URL}"]')).to_be_visible()
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_dartmouth_dated_map_and_separate_case_record(page, app_url):
    from research_pipeline import public_report
    from dartmouth_zoning import MAP_URL, STATE_MAP
    payload = public_report({
        "address": "813 STATE RD", "municipality_match": {"municipality": "Dartmouth"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"type": "FEE", "parcel_number": "163_63", "full_number": "163_63",
                   "loc_id": "F_783191_2693446", "assessor_site_address": "813 STATE RD"},
        "zoning": {"district": "GB", "historical_reference": True,
                   "map_feed": "historical_municipal_geopdf", "source_url": MAP_URL},
        "dartmouth_layers": {"source_url": STATE_MAP, "parcel_number": "163_63",
                             "loc_id": "F_783191_2693446", "map_date_confirmed": False, "overlaps_pct": {}},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("813 State Road, Dartmouth, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("General Business (GB)")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("PSP-25-2")
    expect(panel).to_contain_text("sewer tie-in")
    expect(panel).to_contain_text("State-published geometry")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_fall_river_shows_arts_ground_floor_limitation_and_separate_hd_status(page, app_url):
    import fall_river_zoning as fall
    from municipal_zoning import ATLAS_SOURCE
    from research_pipeline import public_report

    payload = public_report({
        "address": "5 WATER ST", "municipality_match": {"municipality": "Fall River"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"type": "FEE", "parcel_number": "N-13-21", "full_number": "N-13-21",
                   "loc_id": "F_748377_2717640", "assessor_site_address": "5 WATER ST"},
        "zoning": {"district": "WTOD", "source_url": fall.SOURCE,
                   "match_method": "At least 98% selected-parcel polygon coverage"},
        "fall_river_map": {"source_url": fall.SOURCE, "state": "matched", "district": "WTOD",
                           "fee_matched": True, "overlays": {"AOD": .9967}, "incentives": {"HD 1": 1}},
        "multifamily_screen": {"source_url": ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
                               "districts": [{"code": "95WTOD", "name": "WTOD", "parcel_overlap_pct": 98.86}]},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("5 Water St, Fall River, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: WTOD")
    expect(panel).to_contain_text("Arts Overlay District")
    expect(panel).to_contain_text("excludes WTOD land")
    expect(panel).to_contain_text("HD 1 housing incentive map reference")
    expect(panel).to_contain_text("Final State approval and reflection in this map are unverified")
    expect(panel.locator(f'a[href="{fall.STATE_LETTER}"]').first).to_be_visible()
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_dedham_town_case_does_not_disappear_after_state_atlas_miss(page, app_url):
    import dedham_zoning as d
    from municipal_zoning import ATLAS_SOURCE
    from research_pipeline import public_report

    payload = public_report({
        "address": "124 QUABISH RD", "municipality_match": {"municipality": "Dedham"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"type": "FEE", "parcel_number": "149-6", "full_number": "149-6",
                   "loc_id": "F_744311_2910090", "assessor_site_address": "124 QUABISH RD"},
        "multifamily_screen": {"source_url": ATLAS_SOURCE, "status": "No district matched in the published state atlas",
                               "districts": []},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("124 Quabish Rd, Dedham, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("Town case: RDO and three local overlays")
    expect(panel).to_contain_text("The final decision and its conditions are not verified")
    expect(panel).to_contain_text("No State match does not override the Town record")
    expect(panel.locator(f'a[href="{d.QUABISH_ZBA}"]').first).to_be_visible()
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_woburn_shows_proposal_separate_from_six_acre_compliance_scope(page, app_url):
    import woburn_zoning as w
    from research_pipeline import public_report

    payload = public_report({
        "address": "100 ATLANTIC AVE", "municipality_match": {"municipality": "Woburn"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"type": "FEE", "parcel_number": "100107", "full_number": "100107",
                   "loc_id": "F_752185_3013960", "assessor_site_address": "100 ATLANTIC AVE"},
        "zoning": {"district": "I-P2", "source_url": w.SOURCE, "match_method": "At least 98% selected-parcel polygon coverage"},
        "woburn_map": {"source_url": w.SOURCE, "state": "matched", "district": "I-P2", "fee_matched": True,
                       "overlays": {"MBTAOD": .9982, "CWCOD": 1}, "groundwater": {}},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("100 Atlantic Ave, Woburn, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: I-P2")
    expect(panel).to_contain_text("State model limited to six acres")
    expect(panel).to_contain_text("The 595 rentals and about 10,000 sq ft of retail are the developer's proposal")
    expect(panel).to_contain_text("15% deed-restricted affordable units")
    expect(panel.locator(f'a[href="{w.ATLANTIC_PROJECT}"]').first).to_be_visible()
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_braintree_split_mall_shows_three_parcel_decision_without_yield(page, app_url):
    import braintree_zoning as b
    from research_pipeline import public_report

    payload = public_report({
        "address": "250 GRANITE ST", "municipality_match": {"municipality": "Braintree"},
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "parcel": {"type": "FEE", "parcel_number": "2089 0 22", "full_number": "2089 0 22",
                   "loc_id": "F_785068_2905068", "assessor_site_address": "250 GRANITE ST"},
        "braintree_map": {"source_url": b.SOURCE, "state": "split_or_unmatched", "district": None,
                          "fee_matched": True, "layers": {"planned": {"PUD": .0773}}},
    })
    page.route("**/api/property?*", lambda route: route.fulfill(json=payload))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("250 Granite St, Braintree, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("approved three-parcel project")
    expect(panel).to_contain_text("not the yield of this parcel alone")
    expect(panel).to_contain_text("Covers part of the mapped lot")
    expect(panel.locator(f'a[href="{b.PROJECT}"]').first).to_be_visible()
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_canton_partial_overlay_keeps_parcel_wide_rules_withheld(page, app_url):
    import canton_zoning as town
    r = {"ready":False,"parcel_record":{"match":"verified_address","parcel_number":"15_76_0",
                                       "assessor_site_address":"39 VAN BUREN ST","source":"MassGIS"},
         "mapped_zoning":{"district":"I","source_url":town.SOURCE},
         "zoning_feasibility":town.first_pass(
             {"district":"I","source_url":town.SOURCE},
             {"source_url":town.SOURCE,"state":"matched","district":"I","fee_matched":True,
              "overlays":{town.JUNCTION:.9603}},
             {"name":"State Section 3A multifamily map","status":"mapped_intersections",
              "mapped_overlays":[],"scope_note":"Separate geography."},
             {"districts":[{"code":"50-CJOD2","parcel_overlap_pct":99.974}]},15765)}
    page.route("**/api/property?*", lambda route: route.fulfill(json=r))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("39 Van Buren St, Canton, MA")
    page.get_by_role("button",name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Town overlap: 96.03%. State atlas: 50-CJOD2 99.97%")
    expect(panel).to_contain_text("Do not assume the full parcel qualifies")
    expect(panel).not_to_contain_text("Canton Junction multifamily screen")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_norwood_space_center_overlay_does_not_fill_base_district(page, app_url):
    import norwood_zoning as town
    r = {"ready":False,"parcel_record":{"match":"verified_address","parcel_number":"10_4G_32",
            "assessor_site_address":"83 MORSE STREET","source":"MassGIS"},
         "zoning_feasibility":town.first_pass({},{"source_url":town.SOURCE,"state":"split_or_unmatched",
             "district":None,"fee_matched":True,"overlays":{"SPCO":.98727}},None,None)}
    page.route("**/api/property?*", lambda route: route.fulfill(json=r))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("83 Morse St, Norwood, MA")
    page.get_by_role("button",name="Explore property").click()
    panel=page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("Space Center overlay is not underlying zoning")
    expect(panel).not_to_contain_text("multifamily screen")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_grafton_project_deadline_is_not_existing_occupancy(page, app_url):
    import grafton_zoning as town
    parcel={"type":"FEE","parcel_number":"005.0-0000-0005.0","loc_id":"F_606406_2915964",
            "assessor_site_address":"8 PINE STREET","match":"verified_address","source":"MassGIS"}
    r={"ready":False,"parcel_record":parcel,"zoning_feasibility":town.first_pass(parcel,None,None)}
    page.route("**/api/property?*",lambda route:route.fulfill(json=r))
    page.route("**/api/suggest?*",lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("8 Pine Street, North Grafton, MA")
    page.get_by_role("button",name="Explore property").click()
    z=page.locator("#partialZoningFeasibility")
    expect(z).to_contain_text("Base district: Not verified")
    expect(z).to_contain_text("July 9, 2029 temporary Phase I occupancy certificate deadline")
    expect(z).to_contain_text("not actual construction, occupancy")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_barnstable_parcel_flag_conflict_does_not_publish_base(page, app_url):
    import barnstable_zoning as town
    r={"ready":False,"parcel_record":{"match":"verified_address","source":"MassGIS","parcel_number":"327_080",
                                     "assessor_site_address":"20 BARNSTABLE ROAD, HYANNIS"},
       "zoning_feasibility":town.first_pass({},{"source_url":town.SOURCE,"fee_matched":True,"state":"flag_conflict",
           "polygon_district":"DMS","parcel_flag":"HVB","layers":{"resource":{},"water":{}}},None)}
    page.route("**/api/property?*",lambda route:route.fulfill(json=r))
    page.route("**/api/suggest?*",lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("20 Barnstable Road, Hyannis, MA")
    page.get_by_role("button",name="Explore property").click()
    z=page.locator("#partialZoningFeasibility")
    expect(z).to_contain_text("Base district: Not verified")
    expect(z).to_contain_text("The zoning polygon shows DMS; the separate parcel flag is HVB")
    expect(z).not_to_contain_text("Downtown Hyannis adopted rules")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_plymouth_swapped_atlas_label_never_becomes_base_or_yield(page, app_url):
    import plymouth_zoning as town
    from municipal_zoning import ATLAS_SOURCE
    from zoning_feasibility import state_3a_geography
    state = state_3a_geography({
        "status": "Mapped Section 3A district intersection", "source_url": ATLAS_SOURCE,
        "districts": [{"code": "239PH", "name": "Subdistrict 4: Plaza Way", "parcel_overlap_pct": 100}],
    }, "PLYMOUTH")
    r = {"ready": False, "parcel_record": {"match": "verified_address", "source": "MassGIS",
        "parcel_number": "077D-000-010-415", "assessor_site_address": "4 MERCHANTS ROW"},
        "historical_zoning_reference": {"district_name": "RR", "map_date": "October 31, 2023", "source_url": town.SOURCE},
        "zoning_feasibility": town.first_pass(town.empty_review(), state)}
    page.route("**/api/property?*", lambda route: route.fulfill(json=r))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("4 Merchants Row, Plymouth, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("RR on the October 31, 2023 municipal map")
    expect(panel).to_contain_text("Plymouth Section 3A labels need reconciliation")
    expect(panel).to_contain_text("Subdistrict 4: Plaza Way")
    expect(panel).to_contain_text("Subdistrict 4: Pinehills")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_quincy_shows_exact_later_vote_without_current_zoning(page, app_url):
    import quincy_zoning as town
    parcel = {"match": "verified_address", "source": "MassGIS", "type": "FEE", "parcel_number": "5077-6-",
              "full_number": "5077-6-", "loc_id": "F_789017_2920164", "assessor_site_address": "954 HANCOCK ST"}
    data = {"ready": False, "parcel_record": parcel,
            "zoning_feasibility": town.first_pass(parcel, None, None, None)}
    page.route("**/api/property?*", lambda route: route.fulfill(json=data))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("954 Hancock St, Quincy, MA")
    page.get_by_role("button", name="Explore property").click()
    z = page.locator("#partialZoningFeasibility")
    expect(z).to_contain_text("Council Order 2024-041")
    expect(z).to_contain_text("move it to Open Space")
    expect(z).to_contain_text("Base district: Not verified")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_mvpc_regional_date_is_not_current_zoning_or_incentive_entitlement(page, app_url):
    import mvpc_zoning as mvpc
    from shapely.geometry import box
    lot = box(0, 0, 100, 100)
    overlay = mvpc.overlay_layer("HAVERHILL", lot, [{"attributes": {"TOWN": "Haverhill", "TOWNNUM": 128,
                                    "OVCODE": "MRHID"}, "geometry": lot}], lambda g, _: g)
    data = {"ready": False, "parcel_record": {"match": "verified_address", "source": "MassGIS",
            "type": "FEE", "parcel_number": "200-3-1", "assessor_site_address": "2 WATER ST"},
            "historical_zoning_reference": {"district_name": "CC (Commercial Central)", "map_date": "2026-02-05",
                                             "source_kind": "regional", "source_url": mvpc.BASE},
            "zoning_feasibility": mvpc.first_pass("HAVERHILL", overlay, None, None)}
    page.route("**/api/property?*", lambda route: route.fulfill(json=data))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("2 Water St, Haverhill, MA")
    page.get_by_role("button", name="Explore property").click()
    z = page.locator("#partialZoningFeasibility")
    expect(z).to_contain_text("CC (Commercial Central) on the 2026-02-05 regional map")
    expect(z).to_contain_text("Base district: Not verified")
    expect(z).to_contain_text("Market Rate Housing Incentive District")
    expect(z).to_contain_text("not a zoning permission")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_salem_split_base_separates_signed_case_and_coastal_projection(page, app_url):
    from shapely.geometry import box
    import salem_zoning as city
    lot = box(0, 0, 100, 100)
    parcel = {"match": "verified_address", "source": "MassGIS", "type": "FEE", "parcel_number":"41-0278",
              "full_number":"41-0278","loc_id":"M_250754_919310","assessor_site_address":"10 BLANEY STREET"}
    review=city.map_review([({"ZONE_CODE":"I"},box(0,0,84,100),8400),({"ZONE_CODE":"B1"},box(84,0,92,100),800)],
                           {"coastal":[({},lot,10000)],"fema":[]},lot)
    data={"ready":False,"parcel_record":parcel,"zoning_feasibility":city.first_pass({},review,None,parcel)}
    page.route("**/api/property?*",lambda route:route.fulfill(json=data))
    page.route("**/api/suggest?*",lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("10 Blaney St, Salem, MA")
    page.get_by_role("button",name="Explore property").click()
    z=page.locator("#partialZoningFeasibility")
    expect(z).to_contain_text("Base district: Not verified")
    expect(z).to_contain_text("Map 41 Lot 278")
    expect(z).to_contain_text("City base polygons do not identify one district")
    expect(z).to_contain_text("City projected water elevation viewer")
    expect(z).to_contain_text("City FEMA flood hazard layer")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_danvers_character_district_rules_do_not_relabel_conventional_map(page, app_url):
    import danvers_zoning as town
    from municipal_zoning import ATLAS_SOURCE
    from zoning_feasibility import state_3a_geography

    atlas = {"source_url": ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
             "districts": [{"code": "71DTC-C", "name": "DTC-C", "parcel_overlap_pct": 3},
                           {"code": "71DTC-LW", "name": "DTC-LW", "parcel_overlap_pct": 94}]}
    review = {"state": "historical_match", "district": "C1A", "district_description": "Commercial IA"}
    r = {"ready": False, "parcel_record": {"match": "verified_address", "source": "MassGIS",
         "parcel_number": "043 398", "assessor_site_address": "5 CHERRY ST"},
         "zoning_feasibility": town.first_pass(review, state_3a_geography(atlas, "DANVERS"), atlas)}
    page.route("**/api/property?*", lambda route: route.fulfill(json=r))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("5 Cherry St, Danvers, MA")
    page.get_by_role("button", name="Explore property").click()
    z = page.locator("#partialZoningFeasibility")
    expect(z).to_contain_text("Base district: Not verified")
    expect(z).to_contain_text("Undated Town conventional map reference: C1A")
    expect(z).to_contain_text("More than one State district intersects")
    expect(z).to_contain_text("mixed-use building type by special permit")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_waltham_dated_base_riverfront_and_state_diverge_without_unit_estimate(page, app_url):
    import waltham_zoning as city
    from municipal_zoning import ATLAS_SOURCE
    from zoning_feasibility import state_3a_geography

    atlas={"source_url":ATLAS_SOURCE,"status":"Mapped Section 3A district intersection",
           "districts":[{"code":"308HR1","name":"HR1","parcel_overlap_pct":3.9}]}
    state=state_3a_geography(atlas,"WALTHAM")
    river={"name":"August 2026 City Riverfront Overlay reference","status":"mapped_intersections",
           "source_url":city.MAP,"mapped_overlays":[{"name":"Riverfront Overlay District","intersection":"part",
                                                    "effect":"Separate elective special-permit route.","rule_url":city.RIVER_CODE}]}
    r={"ready":False,"parcel_record":{"match":"verified_address","source":"MassGIS","parcel_number":"R068 014 0007"},
       "zoning_feasibility":city.first_pass(state,atlas,{"state":"split_or_unmatched","riverfront":river})}
    page.route("**/api/property?*", lambda route:route.fulfill(json=r))
    page.route("**/api/suggest?*", lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("185 Prospect St, Waltham, MA")
    page.get_by_role("button",name="Explore property").click()
    z=page.locator("#partialZoningFeasibility")
    expect(z).to_contain_text("Base district: Not verified")
    expect(z).to_contain_text("No single district is supported by the dated map")
    expect(z).to_contain_text("per-building cap, not a lot-wide maximum")
    expect(z).to_contain_text("Separate elective special-permit route")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_winchester_vote_conflict_and_distinct_local_routes_do_not_show_finance(page, app_url):
    import winchester_zoning as town
    from municipal_zoning import ATLAS_SOURCE
    from zoning_feasibility import state_3a_geography

    p={"type":"FEE","parcel_number":"11-75","full_number":"11-75","loc_id":"F_755870_2993122",
       "assessor_site_address":"18 RAYMOND PL"}
    atlas={"source_url":ATLAS_SOURCE,"status":"No district matched in the published state atlas","districts":[]}
    r={"ready":False,"parcel_record":{"match":"verified_address","source":"MassGIS","parcel_number":"11-75"},
       "zoning_feasibility":town.first_pass(p,state_3a_geography(atlas,"WINCHESTER"))}
    page.route("**/api/property?*", lambda route:route.fulfill(json=r))
    page.route("**/api/suggest?*", lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("18 Raymond Pl, Winchester, MA")
    page.get_by_role("button",name="Explore property").click()
    z=page.locator("#partialZoningFeasibility")
    expect(z).to_contain_text("Base district: Not verified")
    expect(z).to_contain_text("RG-6.5")
    expect(z).to_contain_text("RB-6.5")
    expect(z).to_contain_text("Separate Town §8.12")
    expect(z).not_to_contain_text("Town §8.11 MBTA Overlay District")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_burlington_source_conflict_withholds_base_and_finance(page, app_url):
    import burlington_zoning as town
    p={"type":"FEE","parcel_number":"56-63-0","full_number":"56-63-0","loc_id":"M_223712_913599",
       "assessor_site_address":"49 MIDDLESEX TPK"}
    mapped={"layers":{},"base_shares":[{"district":"IG","approximate_pct":100}]}
    r={"ready":False,"parcel_record":{"match":"verified_address","source":"MassGIS","parcel_number":"56-63-0"},
       "zoning_feasibility":town.first_pass({},mapped,None,p)}
    page.route("**/api/property?*",lambda route:route.fulfill(json=r))
    page.route("**/api/suggest?*",lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("49 Middlesex Turnpike, Burlington, MA")
    page.get_by_role("button",name="Explore property").click()
    panel=page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("General Industrial (IG)")
    expect(panel).to_contain_text("General Business (BG)")
    expect(panel).to_contain_text("Neither district is applied")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_wakefield_dated_base_and_two_overlays_do_not_publish_finance(page, app_url):
    import wakefield_zoning as town

    layer={"name":"October 2024 Town MBTA Communities Overlay reference","source_url":town.MAP+"#page=9",
           "status":"mapped_intersections","mapped_overlays":[{"name":town.MOD["NMU"][0],
            "intersection":"most_or_all","effect":"Dated Town exhibit.","rule_url":town.CODE}]}
    state={**layer,"name":"State Section 3A multifamily map","source_url":town.STATE}
    r={"ready":False,"parcel_record":{"match":"verified_address","source":"MassGIS","parcel_number":"11-176-64B"},
       "zoning_feasibility":town.first_pass({"district":"B","town_mod":layer},state)}
    page.route("**/api/property?*",lambda route:route.fulfill(json=r))
    page.route("**/api/suggest?*",lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("345 North Ave, Wakefield, MA")
    page.get_by_role("button",name="Explore property").click()
    panel=page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("dated Town exhibit shows B")
    expect(panel).to_contain_text("does not allow MOD apartments alone")
    expect(panel).to_contain_text("Separate affordability tests")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_melrose_historical_base_and_written_smart_growth_route_are_separate(page, app_url):
    import melrose_zoning as town
    parcel = {"type": "FEE", "parcel_number": "B2-0-21", "full_number": "B2-0-21",
              "loc_id": "F_771922_2985822"}
    growth = {"name": "City Smart Growth Overlay District map reference", "source_url": town.LAYER + "/1",
              "status": "mapped_intersections", "mapped_overlays": [
                  {"name": town.OVERLAYS["SGD"][0], "intersection": "most_or_all", "effect": "City map reference."}]}
    r = {"ready": False, "parcel_record": {"match": "verified_address", "source": "MassGIS",
                                          "parcel_number": "B2-0-21"},
         "zoning_feasibility": town.first_pass({"district": "I-A", "city_layers": [growth]}, None, parcel)}
    page.route("**/api/property?*", lambda route: route.fulfill(json=r))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("1 Washington St, Melrose, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("older City GIS shows I-A")
    expect(panel).to_contain_text("Smart Growth Overlay District written parcel schedule")
    expect(panel).to_contain_text("half-acre minimum site")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_stoneham_state_route_does_not_publish_proposed_base_or_finance(page, app_url):
    import stoneham_zoning as town

    state = {"name": "State Section 3A multifamily map", "source_url": town.LETTER,
             "status": "mapped_intersections", "mapped_overlays": [
                 {"name": town.NORTH_MAIN, "intersection": "most_or_all", "effect": "State geography only."}]}
    r = {"ready": False, "parcel_record": {"match": "verified_address", "source": "MassGIS",
                                          "parcel_number": "284_17_156"},
         "zoning_feasibility": town.first_pass({}, state)}
    page.route("**/api/property?*", lambda route: route.fulfill(json=r))
    page.route("**/api/suggest?*", lambda route: route.fulfill(json={"suggestions": []}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("224 Main St, Stoneham, MA")
    page.get_by_role("button", name="Explore property").click()
    panel = page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Base district: Not verified")
    expect(panel).to_contain_text("indefinitely postponed Article 17")
    expect(panel).to_contain_text("North Main checks before underwriting")
    expect(panel).to_contain_text("eight or more dwellings")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_saugus_does_not_promote_state_only_overlay_to_entitlement(page, app_url):
    import saugus_zoning as town
    state = {"name":"State Section 3A multifamily map","source_url":town.STATE,
             "status":"mapped_intersections","mapped_overlays":[
                 {"name":"MBTA Communities Multi-family Overlay District - C",
                  "district_key":"C","intersection":"most_or_all","effect":"State geography only."}]}
    r = {"ready":False,"parcel_record":{"match":"verified_address","source":"MassGIS",
                                        "parcel_number":"010.D-0002-0016.0"},
         "zoning_feasibility":town.first_pass({},None,state,{"parcel_number":"010.D-0002-0016.0"})}
    page.route("**/api/property?*",lambda route:route.fulfill(json=r))
    page.route("**/api/suggest?*",lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("834 Broadway, Saugus, MA")
    page.get_by_role("button",name="Explore property").click()
    panel=page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("not in the published parcel schedule")
    expect(panel).to_contain_text("Whole-site dimensions are withheld")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_lynn_published_map_and_older_state_label_remain_separate(page, app_url):
    import lynn_zoning as city
    state = {"name":"State Section 3A multifamily map","source_url":city.STATE,
             "status":"mapped_intersections","mapped_overlays":[
                 {"name":"R5","intersection":"most_or_all","effect":"Earlier State compliance geography."}]}
    zone={"district":"R3","source_url":city.SOURCE}
    detail={"district":"R3","raw_district":"R3","state":"matched","layers":[]}
    r={"ready":False,"parcel_record":{"match":"verified_address","source":"MassGIS","parcel_number":"082-598-015"},
       "zoning_feasibility":city.first_pass(zone, detail, state)}
    page.route("**/api/property?*",lambda route:route.fulfill(json=r))
    page.route("**/api/suggest?*",lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("97 Broad St, Lynn, MA")
    page.get_by_role("button",name="Explore property").click()
    panel=page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Medium Density Residential")
    expect(panel).to_contain_text("does not match")
    expect(panel).to_contain_text("Floodplain Overlay (O-FP)")
    expect(panel).not_to_contain_text("1,500 sq ft")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_lynnfield_disagreeing_town_and_state_boundaries_withhold_site_standards(page, app_url):
    import lynnfield_zoning as town
    local={"name":"Town adopted multifamily overlay map","source_url":town.LOCAL,"status":"mapped_intersections",
           "mapped_overlays":[{"name":"Broadway North","district_key":"BN","intersection":"most_or_all","effect":"Town map."}]}
    state={"name":"State Section 3A multifamily map","source_url":town.STATE,"status":"mapped_intersections",
           "mapped_overlays":[{"name":"Broadway North","district_key":"BN","intersection":"part","effect":"State map."}]}
    result={"ready":False,"parcel_record":{"match":"verified_address","source":"MassGIS","parcel_number":"0052 0000 1866"},
            "zoning_feasibility":town.first_pass({"historical_district":"GB","local_layer":local},state,{})}
    page.route("**/api/property?*",lambda route:route.fulfill(json=result))
    page.route("**/api/suggest?*",lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("399 Broadway, Lynnfield, MA")
    page.get_by_role("button",name="Explore property").click()
    panel=page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("September 2019 map shows GB")
    expect(panel).to_contain_text("Whole-parcel subdistrict standards are withheld.")
    expect(panel).not_to_contain_text("16 dwellings per acre")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_peabody_exact_parcel_and_state_geography_show_standards_not_yield(page, app_url):
    import peabody_zoning as city
    p={"type":"FEE","parcel_number":"078-019","full_number":"078-019",
       "loc_id":"F_793070_3016663","assessor_site_address":"7 DEARBORN RD"}
    layer={"name":"State Section 3A multifamily map","source_url":city.STATE,"status":"mapped_intersections",
           "mapped_overlays":[{"name":"Dearborn","district_key":"229DDD","intersection":"most_or_all","effect":"State geography."}]}
    result={"ready":False,"parcel_record":{**p,"match":"verified_address","source":"MassGIS"},
            "zoning_feasibility":city.first_pass(p,layer)}
    page.route("**/api/property?*",lambda route:route.fulfill(json=result))
    page.route("**/api/suggest?*",lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("7 Dearborn Rd, Peabody, MA")
    page.get_by_role("button",name="Explore property").click()
    panel=page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Conditional standards: Dearborn")
    expect(panel).to_contain_text("23 dwellings per acre")
    expect(panel).to_contain_text("No buildable unit count is calculated")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_swampscott_base_and_state_rules_not_eligibility(page, app_url):
    import swampscott_zoning as town
    p={"type":"FEE","parcel_number":"12-102A","full_number":"12-102A","loc_id":"F_813089_2999673"}
    z={"district":"B2","source_url":town.SOURCE}
    local={"district":"B2","state":"matched","candidates":["B2"]}
    state={"name":"State Section 3A multifamily map","source_url":town.STATE,"status":"mapped_intersections",
           "mapped_overlays":[{"name":"Essex Street Overlay","district_key":"291EssexSt","intersection":"most_or_all","effect":"State map."}]}
    r={"ready":False,"parcel_record":{**p,"match":"verified_address","source":"MassGIS"},
       "zoning_feasibility":town.first_pass(z,local,state,p)}
    page.route("**/api/property?*",lambda route:route.fulfill(json=r))
    page.route("**/api/suggest?*",lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("197 Essex St, Swampscott, MA")
    page.get_by_role("button",name="Explore property").click()
    panel=page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Business B-2")
    expect(panel).to_contain_text("eligibility not verified")
    expect(panel).to_contain_text("Not treated here as adopted law")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_marblehead_adopted_standards_are_separate_from_local_parcel_rights(page, app_url):
    import marblehead_zoning as town
    p={"type":"FEE","parcel_number":"61-27-0","full_number":"61-27-0",
       "loc_id":"F_825354_3005105","assessor_site_address":"1 3 BROUGHTON RD"}
    layer={"name":"State Section 3A multifamily map","source_url":town.STATE,"status":"mapped_intersections",
           "mapped_overlays":[{"name":"MCMOD 2: Broughton Road Subdistrict","district_key":"168_MCMOD_2",
                               "intersection":"most_or_all","effect":"State geography."}]}
    result={"ready":False,"parcel_record":{**p,"match":"verified_address","source":"MassGIS"},
            "zoning_feasibility":town.first_pass(p,layer)}
    page.route("**/api/property?*",lambda route:route.fulfill(json=result))
    page.route("**/api/suggest?*",lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("1-3 Broughton Rd, Marblehead, MA")
    page.get_by_role("button",name="Explore property").click()
    panel=page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Adopted district standards: Broughton Road")
    expect(panel).to_contain_text("19 dwellings per acre, not a buildable unit count")
    expect(panel).to_contain_text("Base zoning, other local overlays and later changes are not verified")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_middleton_zoning_reference_never_looks_like_verified_base(page, app_url):
    import middleton_zoning as town
    p={"parcel_number":"0033-0000-0019 D","full_number":"0033-0000-0019 D",
       "type":"FEE","loc_id":"F_791394_3035446","assessor_site_address":"251 SOUTH MAIN ST"}
    layers=[town.layer(name,source,"Independent scope",hits) for name,source,hits in (
        ("Watershed",town.MAP,[]),
        ("MassDEP approved Zone II",town.DEP_SOURCE,[town.hit("MassDEP Zone II",1,"Check local boundary.")]),
        ("FEMA special flood hazard areas",town.FEMA_SOURCE,[town.hit("FEMA Zone AE",.45,"Check effective panel.")]),
    )]
    result={"ready":False,"parcel_record":{**p,"match":"verified_address","source":"MassGIS"},
            "zoning_feasibility":town.first_pass(p,{"source_url":town.MAP,"district":"M1","layers":layers},None)}
    page.route("**/api/property?*",lambda route:route.fulfill(json=result))
    page.route("**/api/suggest?*",lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("251 South Main St, Middleton, MA")
    page.get_by_role("button",name="Explore property").click()
    panel=page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Middleton historical base zoning reference")
    expect(panel).to_contain_text("May 2016 revision and January 2023 property lines")
    expect(panel).to_contain_text("Separate §8.7 groundwater review")
    expect(panel).to_contain_text("Separate §8.1 floodplain permit review")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_nahant_partial_atlas_keeps_district_standards_separate(page, app_url):
    import nahant_zoning as town
    import zoning_feasibility as feasibility
    p={"type":"FEE","parcel_number":"19-0-59","full_number":"19-0-59",
       "loc_id":"M_246537_907722","assessor_site_address":"65  BASS POINT RD"}
    layer=feasibility.state_3a_geography(
        {"source_url":feasibility.ATLAS_SOURCE,"status":"Mapped Section 3A district intersection",
         "districts":[{"code":"196MOD","name":"Multi-family Overlay District","parcel_overlap_pct":2.9005}]},"NAHANT")
    coastal=town.flood_result(None,[],True,None)
    result={"ready":False,"parcel_record":{**p,"match":"verified_address","source":"MassGIS"},
            "zoning_feasibility":town.first_pass(p,layer,coastal)}
    page.route("**/api/property?*",lambda route:route.fulfill(json=result))
    page.route("**/api/suggest?*",lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("65 Bass Point Rd, Nahant, MA")
    page.get_by_role("button",name="Explore property").click()
    panel=page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("Current base zoning and other local overlays are not verified")
    expect(panel).to_contain_text("does not show site eligibility")
    expect(panel).to_contain_text("84-unit district-wide total")
    expect(panel).to_contain_text("FEMA special flood hazard areas")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()


def test_ipswich_estes_model_exclusion_is_not_removed_from_local_overlay(page, app_url):
    import essex_flood
    import ipswich_zoning as t
    import zoning_feasibility as z
    from shapely.geometry import box
    p={"type":"FEE","parcel_number":"42A 186 0","full_number":"42A 186 0",
       "loc_id":"F_834028_3072629","assessor_site_address":"6 ESTES ST"}
    s=z.state_3a_geography({"source_url":z.ATLAS_SOURCE,"status":"Mapped Section 3A district intersection",
                            "districts":[{"code":"144MOD1","name":"MOD-1","parcel_overlap_pct":99.1481}]},"IPSWICH")
    flood=essex_flood.flood_result(box(0,0,10,10),
        [{"geometry":box(0,0,6.4,10),"attributes":{"DFIRM_ID":"25009C","SFHA_TF":"T","FLD_ZONE":"AE"}}],
        False,lambda x:x,scope=t.FLOOD_SCOPE,rule_url=t.FLOOD+"#page=3")
    result={"ready":False,"parcel_record":{**p,"match":"verified_address","source":"MassGIS"},
            "zoning_feasibility":t.first_pass(p,s,flood)}
    page.route("**/api/property?*",lambda route:route.fulfill(json=result))
    page.route("**/api/suggest?*",lambda route:route.fulfill(json={"suggestions":[]}))
    page.goto(app_url)
    page.get_by_role("combobox").fill("6 Estes St, Ipswich, MA")
    page.get_by_role("button",name="Explore property").click()
    panel=page.locator("#partialZoningFeasibility")
    expect(panel).to_contain_text("6 Estes: excluded from the State capacity model")
    expect(panel).to_contain_text("neither a local rezoning nor a permit decision")
    expect(panel).to_contain_text("FEMA Zone AE")
    expect(panel).to_contain_text("Affordability: verify the seven-unit boundary")
    expect(page.locator("#redevelopmentMetrics")).to_be_hidden()
