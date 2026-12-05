from zoning_feasibility import first_pass, SOM_OVERLAY


def evidence(district, basis):
    return {
        "parcel_record": {"match": "verified_address"},
        "mapped_zoning": {"district": district, "source_url": "https://city.example/zoning"},
        "base_zoning_unit_rule": {"basis": basis, "source_url": "https://city.example/ordinance"},
    }


def test_somerville_polygon_negative_does_not_remove_affordable_path():
    d = evidence("NR", "principal_building_type")
    d["affordable_overlay_screen"] = {"status": "parcel_layer_flag"}
    out = first_pass("SOMERVILLE", d, [{"source_url": SOM_OVERLAY, "status": "no mapped intersection"}])
    assert out["status"] == "zoning_concept_only"
    assert "three stories and three units" in out["base_concept"]["summary"]
    assert out["geographic_overlay_check"]["status"] == "none_in_this_layer"
    assert "does not increase market-rate capacity" in out["conditional_paths"][0]["summary"]
    assert "flags it separately" in out["conditional_paths"][0]["summary"]
    assert first_pass("SOMERVILLE", d, [])["geographic_overlay_check"]["status"] == "unavailable"


def test_cambridge_separates_affordability_from_named_geographic_layer():
    d = evidence("C-1", "no_base_residential_lot_area_per_unit")
    d["base_zoning_unit_rule"]["approximate_lot_area_screen"] = "below_threshold"
    d["cambridge_overlay_map"] = {"status": "none_in_this_layer", "intersections": []}
    out = first_pass("CAMBRIDGE", d, [])
    assert "four stories and 45 ft" in out["base_concept"]["summary"]
    assert out["geographic_overlay_check"]["status"] == "none_in_this_layer"
    assert len(out["conditional_paths"]) == 2
    assert "market-rate" in out["conditional_paths"][0]["summary"]
    assert "below 5,000" in out["conditional_paths"][1]["summary"]


def test_overlay_effect_requires_real_mapped_overlap_and_exact_district_name():
    d = evidence("BA", None)
    d["cambridge_overlay_map"] = {
        "status": "mapped_intersections", "intersections": [
            {"name": "Harvard Square", "article": "20.50", "intersection": "most_or_all"},
            {"name": "Harvard Square", "article": "20.50", "intersection": "boundary_or_sliver"},
            {"name": "Other", "article": "20", "intersection": "part"},
        ],
    }
    x = first_pass("CAMBRIDGE", d, [])
    assert x["base_concept"] is None
    a, b, c = x["geographic_overlay_check"]["mapped_overlays"]
    assert "can change" in a["effect"]
    assert "effect" not in b and "effect" not in c


def test_no_zoning_screen_from_provisional_address_or_no_confirmed_map():
    d = evidence("NR", None)
    d["parcel_record"]["match"] = "selected_record"
    assert first_pass("SOMERVILLE", d, []) is None
    d["parcel_record"]["match"] = "verified_address"
    d["mapped_zoning"] = {}
    assert first_pass("SOMERVILLE", d, []) is None


def test_compound_cambridge_overlay_does_not_stack_entitlements():
    from zoning_feasibility import cambridge_mapped_overlay_effect
    exact = {"name": "ECHO / ECCE", "article": "Section 20.1200", "intersection": "most_or_all"}
    assert "does not use the ECHO provisions" in cambridge_mapped_overlay_effect(exact)["effect"]
    for change in ({"name": "Grand Junction Pathway / ECHO"}, {"article": "Section 20.40"},
                   {"intersection": "boundary_or_sliver"}, {"article": None}):
        assert cambridge_mapped_overlay_effect({**exact, **change}) == {}
    assert "special permit" in cambridge_mapped_overlay_effect({
        "name": "Basement Housing", "article": "Section 20.600", "intersection": "part",
    })["effect"]


def test_connected_city_zoning_layers_keep_distinct_failure_and_overlap():
    from municipal_zoning import BOSTON, NEWTON, SPRINGFIELD

    d = evidence("R-2", None)
    boston = first_pass("BOSTON", d, [
        {"source_url": BOSTON + "/35", "status": "mapped intersection", "labels": []},
        {"source_url": BOSTON + "/41", "status": "no mapped intersection", "labels": ["not a hit"]},
        {"source_url": "https://unlisted.example/overlay", "status": "mapped intersection", "labels": ["Ignore"]},
    ])
    a, b, c = boston["geographic_layer_checks"]
    assert a["status"] == "none_in_this_layer" and not a["mapped_overlays"]
    assert b["status"] == "mapped_intersections" and len(b["mapped_overlays"]) == 1
    assert "groundwater recharge" in b["mapped_overlays"][0]["effect"]
    assert b["mapped_overlays"][0]["intersection"] == "possible_boundary"
    assert c["status"] == "unavailable" and not c["mapped_overlays"]
    assert "Ignore" not in str(boston)
    assert boston["base_concept"] is None
    assert first_pass("NEWTON", d, [{"source_url": NEWTON + "/23", "status": "mapped intersection",
                                     "labels": ["VC3"]}])["geographic_layer_checks"][0]["mapped_overlays"][0]["name"] == "VC3"
    springfield = first_pass("SPRINGFIELD", d, [{"source_url": SPRINGFIELD + "/32",
                                                 "status": "mapped intersection"}])
    assert all(row["source_url"] != SPRINGFIELD + "/32" for row in springfield["geographic_layer_checks"])


def test_brookline_matches_municipal_layers_and_withholds_split_district():
    import asyncio
    import httpx
    from shapely.geometry import box
    from municipal_zoning import BROOKLINE, lookup, to_ground

    extent = (0, 0, 100, 100)
    parcel = to_ground(box(*extent), 42)

    def fixture(bounds, zone):
        return {"attributes": {"ZONECLASS": zone, "ZONEDESC": "A municipal zoning label"},
                "geometry": {"rings": [list(box(*bounds).exterior.coords)]}}

    async def check(split, overlay_result):
        def handler(request):
            assert request.url.host == "gis.brooklinema.gov"
            if request.url.path.endswith("/9/query"):
                assert request.url.params["returnGeometry"] == "true"
                rows = ([fixture((0, 0, 50, 100), "M-1.5"),
                         fixture((50, 0, 100, 100), "G-2.0")] if split else
                        [fixture(extent, "M-1.5")])
            else:
                assert request.url.path.endswith("/10/query")
                assert request.url.params["returnGeometry"] == "false"
                rows = overlay_result
            return httpx.Response(200, json={"features": rows})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await lookup(client, "Brookline", parcel, 42, {})

    names = ["MBTA-CA MULTIFAMILY OVERLAY DISTRICT", "TRANSIT PARKING OVERLAY DISTRICT (TPOD)"]
    good = asyncio.run(check(False, [{"attributes": {"ZONEDESC": x}} for x in names]))
    assert good["zoning"]["district"] == "M-1.5" and not good["zoning"]["current_amendments_verified"]
    assert good["coverage"]["base_map_status"] == "municipal_snapshot"
    out = first_pass("BROOKLINE", evidence("M-1.5", None), good["constraints"])
    layer = out["geographic_layer_checks"][0]
    assert layer["source_url"] == BROOKLINE + "/10"
    assert "as-of-right path" in layer["mapped_overlays"][0]["effect"]
    assert "was not moved" in layer["mapped_overlays"][1]["effect"]
    assert asyncio.run(check(False, []))["constraints"][0]["status"] == "no mapped intersection"
    assert asyncio.run(check(True, []))["zoning"] is None


def test_wrentham_keeps_state_atlas_out_of_base_and_underwriting():
    from municipal_zoning import ATLAS_SOURCE, WRENTHAM_ZONE_II, coverage
    raw = [{"source_url": WRENTHAM_ZONE_II, "status": "mapped intersection", "labels": []}]
    atlas = {"source_url": ATLAS_SOURCE, "status": "Mapped Section 3A district intersection",
             "modeled_units": 0, "districts": [{"code": "350MCMFODL", "parcel_overlap_pct": 99.0,
                                              "district_cap_reported": 0}]}
    out = first_pass("WRENTHAM", evidence("C-3", None), raw, atlas)
    assert coverage("WRENTHAM")["base_zoning_connected"]
    assert out["base_district"] == "C-3"
    assert out["geographic_layer_checks"][1]["mapped_overlays"][0]["name"] == "MassDEP-approved Zone II"
    check = out["geographic_layer_checks"][-1]
    assert check["source_url"] == ATLAS_SOURCE
    assert check["mapped_overlays"][0]["name"] == "Ledgeview Way multifamily overlay"
    assert check["mapped_overlays"][0]["intersection"] == "most_or_all"
    assert "unit count" in check["mapped_overlays"][0]["effect"]
    assert "modeled_units" not in str(out) and "district_cap_reported" not in str(out)
    atlas["districts"][0].update(code="350MCMFODE", parcel_overlap_pct=15.8)
    assert first_pass("WRENTHAM", evidence("R-87", None), [], atlas)["geographic_layer_checks"][-1]["mapped_overlays"][0]["intersection"] == "part"
    atlas["districts"][0]["code"] = "unreviewed"
    assert first_pass("WRENTHAM", evidence("C-3", None), [], atlas)["geographic_layer_checks"][-1]["status"] == "unavailable"
    atlas["status"] = "No district matched in the published state atlas"
    assert first_pass("WRENTHAM", evidence("R-30", None), [], atlas)["geographic_layer_checks"][-1]["status"] == "none_in_this_layer"


def test_wrentham_base_allowlist_ignores_overlay_rows_returned_by_gis():
    import asyncio
    import httpx
    from shapely.geometry import box
    from municipal_zoning import SNAPSHOT_CONNECTORS, lookup, to_ground
    bounds = box(0, 0, 100, 100)
    cfg = SNAPSHOT_CONNECTORS["WRENTHAM"]

    def respond(request):
        if str(request.url).startswith(cfg["base"] + "/query"):
            assert "'C-3'" in request.url.params["where"]
            assert "MCMOD" not in request.url.params["where"]
            geometry = {"rings": [list(bounds.exterior.coords)]}
            return httpx.Response(200, json={"features": [
                {"attributes": {"Name": code}, "geometry": geometry}
                for code in ("C-3", "MCMOD", "MM&AESPUOD", "UNREVIEWED")],
                "spatialReference": {"wkid": 3857}})
        assert request.url.params["outFields"] == "FID"
        return httpx.Response(200, json={"features": []})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            return await lookup(client, "Wrentham", to_ground(bounds, 42), 42, {})
    out = asyncio.run(run())
    assert out["zoning"]["district"] == "C-3"
    assert not out["zoning"]["current_amendments_verified"]


def test_medfield_parc_only_map_does_not_clear_other_article_21_subdistricts():
    from municipal_zoning import MEDFIELD, coverage
    zone = evidence("B", None)
    out = first_pass("MEDFIELD", zone, [
        {"source_url": MEDFIELD + "/61", "status": "mapped intersection", "labels": []},
        {"source_url": MEDFIELD + "/63", "status": "no mapped intersection", "labels": []},
    ])
    assert out["status"] == "zoning_concept_only"
    assert coverage("MEDFIELD")["base_zoning_connected"]
    assert "two other Article 21" in out["base_concept"]["summary"]
    checks = {x["source_url"]: x for x in out["geographic_layer_checks"]}
    assert checks[MEDFIELD + "/59"]["status"] == "unavailable"
    assert "approved recharge" in checks[MEDFIELD + "/61"]["mapped_overlays"][0]["effect"]
    assert checks[MEDFIELD + "/63"]["status"] == "none_in_this_layer"
    assert "The PARC only" in checks[MEDFIELD + "/63"]["name"]
    hit = first_pass("MEDFIELD", zone, [{"source_url": MEDFIELD + "/63", "status": "mapped intersection"}])
    assert "does not check Downtown Core" in hit["geographic_layer_checks"][-1]["mapped_overlays"][0]["effect"]
    hospital = first_pass("MEDFIELD", evidence("MSH", None), [])
    assert hospital["base_concept"]["source_url"] == "https://ecode360.com/36301159"


def test_watertown_keeps_the_transit_path_separate_from_base_rules():
    from municipal_zoning import WATERTOWN, coverage

    d = evidence("WSQ2", None)
    out = first_pass("WATERTOWN", d, [
        {"source_url": WATERTOWN + "/16", "status": "mapped intersection",
         "labels": ["TODO", "R/SOD"]},
    ])
    assert coverage("WATERTOWN")["base_zoning_connected"]
    assert "does not establish a by-right path" in out["base_concept"]["summary"]
    layer, = out["geographic_layer_checks"]
    assert layer["source_url"] == WATERTOWN + "/16"
    transit, separate = layer["mapped_overlays"]
    assert "qualifying multifamily" in transit["effect"]
    assert transit["intersection"] == "possible_boundary" and "effect" not in separate
    unavailable = first_pass("WATERTOWN", d, [])["geographic_layer_checks"][0]
    assert unavailable["status"] == "unavailable" and not unavailable["mapped_overlays"]


def test_large_arcgis_online_polygon_uses_read_only_post_without_truncating_geometry():
    import asyncio
    import json
    from urllib.parse import parse_qs
    import httpx
    from municipal_zoning import ATLAS, fetch_layer

    short = json.dumps({"rings": [[[1, 2], [2, 2], [2, 1], [1, 2]]]})
    long = json.dumps({"rings": [[[i, i] for i in range(500)] + [[0, 0]]]})
    lengths = iter([short, long, long])

    def respond(request):
        assert request.url.path.endswith("/FeatureServer/0/query")
        geometry = next(lengths)
        if geometry == short:
            assert request.method == "GET"
            params = dict(request.url.params)
        else:
            assert request.method == "POST"
            assert not request.url.query
            params = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        assert params["geometry"] == geometry
        assert params["inSR"] == params["outSR"] == "3857"
        assert params["where"] == "STATUS = 'Compliant'"
        assert params["outFields"] == "MUNI" and params["returnGeometry"] == "false"
        return httpx.Response(200, json={"features": [{"attributes": {"MUNI": "WRENTHAM"}}],
                                         "exceededTransferLimit": request.method == "POST" and not len(seen)})

    seen = []

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            for polygon in (short, long, long):
                result = await fetch_layer(client, ATLAS + "/0", polygon, "MUNI", False, where="STATUS = 'Compliant'")
                if polygon == long:
                    seen.append(result)
                else:
                    assert result == ([{"attributes": {"MUNI": "WRENTHAM"}}], None)

    asyncio.run(check())
    assert seen[0] == ([], "Source unavailable or response incomplete")
    assert seen[1] == ([{"attributes": {"MUNI": "WRENTHAM"}}], None)


def test_belmont_matches_exact_town_parcel_flags_not_nearby_or_unreviewed_rows():
    import asyncio
    import httpx
    from shapely.geometry import box
    from municipal_zoning import BELMONT, BELMONT_MATCH, lookup
    from research_pipeline import public_report

    picked = {"parcel_number": "35-31", "loc_id": "F_744123_2969410", "assessor_site_address": "405 CONCORD AVE"}

    async def run(case):
        def respond(request):
            layer = int(request.url.path.split("/")[-2])
            params = request.url.params
            assert params["returnGeometry"] == "false" and params["geometryType"] == "esriGeometryPolygon"
            if layer == 10:
                assert params["where"] == "loc_id = 'F_744123_2969410' AND map_par_id = '35-31' AND poly_type = 'FEE'"
                assert params["outFields"] == "loc_id,map_par_id,poly_type,zoning"
                attrs = {"loc_id": picked["loc_id"], "map_par_id": picked["parcel_number"], "poly_type": "FEE", "zoning": "LB I"}
                if case == "mismatch":
                    attrs["loc_id"] = "F_744241_2970406"
                if case == "unsupported":
                    attrs["zoning"] = "Senior Sub"
                return httpx.Response(200, json={"features": [{"attributes": attrs}] * (2 if case == "duplicate" else 1),
                                                 "exceededTransferLimit": case == "truncated"})
            if layer == 13:
                assert params["where"] == "FLD_ZONE IN ('A','AE')"
                assert params["outFields"] == "FLD_ZONE"
                return httpx.Response(200, json={"features": []})
            mapped = {1: {"zone_type": "1A"}, 5: {"FBC_Zone": "FB4: Core"}, 6: {"Overlay_Di": "Center Gateway"}}
            if layer == 2:
                return httpx.Response(503)
            return httpx.Response(200, json={"features": [{"attributes": mapped[layer]}]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            return await lookup(client, "Belmont", box(-19032450, 12443900, -19032400, 12443940), 42.4, picked)

    for case in ("mismatch", "unsupported", "duplicate", "truncated"):
        assert asyncio.run(run(case))["zoning"] is None
    result = asyncio.run(run("verified"))
    report = {
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "municipality_match": {"municipality": "Belmont"}, "parcel": picked,
        "zoning": result["zoning"], "constraints": result["constraints"],
    }
    assert result["coverage"]["base_zoning_connected"]
    assert result["zoning"]["match_method"] == BELMONT_MATCH
    preview = public_report(report)
    assert preview["mapped_zoning"]["map_feed"] == "town_parcel_flag"
    assert "split-zoning" in preview["zoning_feasibility"]["base_concept"]["summary"]
    checks = {layer["source_url"]: layer for layer in preview["zoning_feasibility"]["geographic_layer_checks"]}
    assert checks[BELMONT + "/1"]["mapped_overlays"][0]["name"] == "Multifamily subdistrict 1A"
    assert "Section 9" in checks[BELMONT + "/1"]["mapped_overlays"][0]["effect"]
    assert checks[BELMONT + "/5"]["mapped_overlays"][0]["intersection"] == "possible_boundary"
    assert checks[BELMONT + "/6"]["mapped_overlays"][0]["name"] == "Center Gateway"
    assert checks[BELMONT + "/2"]["status"] == "unavailable"
    assert checks[BELMONT + "/13"]["status"] == "none_in_this_layer"
    assert preview["ready"] is False
    report["zoning"]["source_url"] = "https://example.com/parcel"
    assert "mapped_zoning" not in public_report(report)


def test_state_atlas_can_show_partial_geography_without_a_base_district_or_capacity():
    from municipal_zoning import ATLAS_SOURCE
    from research_pipeline import public_report
    report = {
        "verification": {"parcel": "MassGIS address-verified parcel record; not a legal survey"},
        "municipality_match": {"municipality": "Lexington"},
        "parcel": {"parcel_number": "67-23", "assessor_site_address": "17 HARTWELL AVE"},
        "multifamily_screen": {"source_url": ATLAS_SOURCE,
            "status": "Mapped Section 3A district intersection", "districts": [
                {"code": "LEX-HW", "name": "Hartwell Avenue", "parcel_overlap_pct": 67.3,
                 "district_cap_reported": 762, "unreviewed": "payload"}], "modeled_units": 174},
    }
    preview = public_report(report)
    screen = preview["zoning_feasibility"]
    assert not preview["ready"] and "mapped_zoning" not in preview
    assert screen["status"] == "overlay_geography_only" and screen["base_district"] is None
    assert screen["geographic_overlay_check"]["mapped_overlays"][0]["intersection"] == "part"
    assert "Hartwell Avenue" in str(screen)
    assert not any(s in str(preview) for s in ("district_cap_reported", "modeled_units", "unreviewed"))
    report["verification"]["parcel"] = "unverified"
    assert "zoning_feasibility" not in public_report(report)
    report["verification"]["parcel"] = "User-selected Boston assessor record; address alias not verified"
    assert "zoning_feasibility" not in public_report(report)


def test_state_atlas_negative_unavailable_and_malformed_do_not_displace_local_checks():
    from municipal_zoning import ATLAS_SOURCE
    d = evidence("NR", "principal_building_type")
    args = [{"source_url": SOM_OVERLAY, "status": "mapped intersection", "labels": ["Local overlay"]}]
    atlas = {"source_url": ATLAS_SOURCE, "status": "No district matched in the published state atlas", "districts": []}
    out = first_pass("SOMERVILLE", d, args, atlas)
    assert out["geographic_layer_checks"][0]["source_url"] == SOM_OVERLAY
    assert out["geographic_layer_checks"][1]["status"] == "none_in_this_layer"
    atlas["status"] = "State atlas temporarily unavailable"
    assert first_pass("SOMERVILLE", d, args, atlas)["geographic_layer_checks"][1]["status"] == "unavailable"
    atlas.update(status="Mapped Section 3A district intersection", districts=[
        {"code": "TEST", "name": "Current state map", "parcel_overlap_pct": float("nan")}])
    assert first_pass("SOMERVILLE", d, args, atlas)["geographic_layer_checks"][1]["status"] == "unavailable"
    atlas["source_url"] = "https://example.com/not-state"
    assert len(first_pass("SOMERVILLE", d, args, atlas)["geographic_layer_checks"]) == 0


def test_lexington_3a_screen_cites_entire_lot_rule_without_assuming_current_eligibility():
    from municipal_zoning import ATLAS_SOURCE
    from zoning_feasibility import LEXINGTON_BYLAW, LEXINGTON_PLAN_REVIEW

    parcel = {"parcel_record": {"match": "verified_address"}}
    atlas = {"source_url": ATLAS_SOURCE, "status": "Mapped Section 3A district intersection", "districts": [
        {"code": "155HAWeS", "name": "Hartwell Avenue/Westview Street", "parcel_overlap_pct": 56.2}]}
    out = first_pass("LEXINGTON", parcel, [], atlas)
    hit = out["geographic_overlay_check"]["mapped_overlays"][0]
    assert hit["rule_url"] == LEXINGTON_BYLAW
    assert "entire lot" in hit["effect"] and "partial State map overlap" in hit["effect"]
    assert out["conditional_paths"][0]["source_url"] == LEXINGTON_PLAN_REVIEW
    assert "zoning freeze" in out["conditional_paths"][0]["summary"]
    atlas["districts"][0]["parcel_overlap_pct"] = 100
    full = first_pass("LEXINGTON", parcel, [], atlas)
    assert "does not establish the local boundary" in full["geographic_overlay_check"]["mapped_overlays"][0]["effect"]
    atlas.update(status="No district matched in the published state atlas", districts=[])
    assert first_pass("LEXINGTON", parcel, [], atlas)["conditional_paths"] == []


def test_somerville_nr_atlas_is_not_the_affordable_housing_overlay():
    from municipal_zoning import ATLAS_SOURCE

    atlas = {"source_url": ATLAS_SOURCE, "status": "Mapped Section 3A district intersection", "districts": [
        {"code": "274NR", "name": "Neighborhood Residential", "parcel_overlap_pct": 100}]}
    out = first_pass("SOMERVILLE", evidence("NR", "principal_building_type"), [], atlas)
    layers = out["geographic_layer_checks"]
    assert layers[0]["source_url"] == SOM_OVERLAY and layers[0]["status"] == "unavailable"
    assert "not the separate Affordable Housing Overlay" in layers[-1]["mapped_overlays"][0]["effect"]
    assert any("§8.1" in x["name"] for x in out["conditional_paths"])


def test_lowell_holds_conflicting_map_only_on_exact_named_parcels_and_shows_independent_overlays():
    import asyncio
    import httpx
    from shapely.geometry import box
    from municipal_zoning import LOWELL, LOWELL_BRANCH_ACT, LOWELL_BRANCH_VOTE, LOWELL_PAWTUCKET_ACT, LOWELL_PAWTUCKET_VOTE, lookup, to_ground
    from research_pipeline import public_report

    parcel_id = "F_703165_3057389"
    named = {"parcel_number": parcel_id, "loc_id": parcel_id, "assessor_site_address": "121 BRANCH ST"}
    # Quality code intersects ground feet with Web Mercator meters returned by the source.
    shape = to_ground(box(-1000, 1000, -990, 1010), 0)

    async def run(parcel, code):
        def respond(request):
            layer = int(request.url.path.split("/")[-2])
            if layer == 7:
                assert request.url.params["returnGeometry"] == "true"
                assert request.url.params["outFields"] == "ZONE,DESC_"
                if code is None:
                    return httpx.Response(503)
                geometry = {"rings": [[[-1001, 999], [-1001, 1011], [-989, 1011], [-989, 999], [-1001, 999]]]}
                return httpx.Response(200, json={"features": [{"attributes": {"ZONE": code}, "geometry": geometry}]})
            assert request.url.params["returnGeometry"] == "false"
            hits = {4: [{"attributes": {"Overlay": "MFOM"}}], 6: [{"attributes": {"HISTNAME": "Downtown Lowell Historic District"}}]}
            if layer == 1:
                return httpx.Response(503)
            return httpx.Response(200, json={"features": hits.get(layer, [])})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            return await lookup(client, "Lowell", shape, 0, parcel)

    def project(parcel, data, match="MassGIS address-verified parcel record; not a legal survey"):
        return public_report({"municipality_match": {"municipality": "Lowell"}, "parcel": parcel,
            "verification": {"parcel": match}, "zoning": data["zoning"], "constraints": data["constraints"],
            "municipal_amendment_map_code": data["amendment_map_code"]})

    for loc, number in [(parcel_id, "121"), ("F_703123_3057394", "125"),
                        ("F_703055_3057414", "129"), ("F_703009_3057406", "135")]:
        exact = {"parcel_number": loc, "loc_id": loc, "assessor_site_address": f"{number} BRANCH STREET, Lowell, MA"}
        raw = asyncio.run(run(exact, "TMF"))
        assert raw["zoning"] is None and raw["amendment_map_code"] == "TMF"
        preview = project(exact, raw)
        assert not preview["ready"] and "mapped_zoning" not in preview
        screen = preview["zoning_feasibility"]
        assert screen["status"] == "base_map_conflict" and not screen["base_district"] and not screen["base_concept"]
        assert screen["base_map_amendment"] == {"mapped_district": "TMF", "map_url": LOWELL + "/7",
            "adopted_district": "TMU", "adoption_date": "2025-08-12", "council_item": "4.2",
            "ordinance_url": LOWELL_BRANCH_ACT, "council_vote_url": LOWELL_BRANCH_VOTE}

    assert "zoning_feasibility" not in project(named, raw, "Approximate point")
    raw = asyncio.run(run(named, None))
    assert project(named, raw)["zoning_feasibility"]["status"] == "map_amendment_unconfirmed"
    raw = asyncio.run(run(named, "TMU"))
    assert "2,500 sq ft of lot per dwelling" in project(named, raw)["zoning_feasibility"]["base_concept"]["summary"]

    loc = "F_691824_3058089"
    pawtucket = {"parcel_number": loc, "loc_id": loc, "assessor_site_address": "1190 PAWTUCKET BLVD"}
    unavailable = project(pawtucket, asyncio.run(run(pawtucket, None)))["zoning_feasibility"]
    assert unavailable["status"] == "map_amendment_unconfirmed"
    assert unavailable["base_map_amendment"] == {"mapped_district": None, "map_url": LOWELL + "/7",
        "adopted_district": "SMU", "adoption_date": "2025-08-12", "council_item": "4.1",
        "ordinance_url": LOWELL_PAWTUCKET_ACT, "council_vote_url": LOWELL_PAWTUCKET_VOTE}
    # A hypothetical old code would be reported as conflict, not used as a successful GIS screen.
    conflicting = project(pawtucket, asyncio.run(run(pawtucket, "SSF")))["zoning_feasibility"]
    assert conflicting["status"] == "base_map_conflict" and conflicting["base_map_amendment"]["mapped_district"] == "SSF"
    consistent = project(pawtucket, asyncio.run(run(pawtucket, "SMU")))["zoning_feasibility"]
    assert consistent["base_district"] == "SMU" and "base_map_amendment" not in consistent
    other = dict(pawtucket, assessor_site_address="1180 Pawtucket Boulevard")
    local_only = project(other, asyncio.run(run(other, None)))["zoning_feasibility"]
    assert local_only["status"] == "overlay_geography_only" and "base_map_amendment" not in local_only
    assert any(x["status"] == "mapped_intersections" for x in local_only["geographic_layer_checks"] if x["source_url"] == LOWELL + "/4")

    for different in [dict(named, loc_id="F_703166_3057389"), dict(named, assessor_site_address="123 Branch St"),
                      dict(named, parcel_number="F_703166_3057389")]:
        raw = asyncio.run(run(different, "UMU"))
        assert raw["zoning"]["district"] == "UMU" and raw["amendment_map_code"] is None
        preview = project(different, raw)
        assert preview["mapped_zoning"]["source_url"] == LOWELL + "/7"
        assert "1,000 sq ft of lot per dwelling" in preview["zoning_feasibility"]["base_concept"]["summary"]
        layers = {v["source_url"]: v for v in preview["zoning_feasibility"]["geographic_layer_checks"]}
        assert layers[LOWELL + "/1"]["status"] == "unavailable"
        assert layers[LOWELL + "/2"]["status"] == "none_in_this_layer"
        mfom = layers[LOWELL + "/4"]["mapped_overlays"][0]
        assert "200 sq ft of lot area per dwelling" in mfom["effect"] and mfom["intersection"] == "possible_boundary"
        assert layers[LOWELL + "/6"]["mapped_overlays"][0]["name"] == "Downtown Lowell Historic District"
        assert not preview["ready"]
