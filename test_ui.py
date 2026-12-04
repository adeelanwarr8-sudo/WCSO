"""Smoke tests for the UI shell (run: pytest -q)."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent / "app.py")


def _new():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def test_initial_load_has_five_steps_and_disabled_run():
    at = _new()
    run = [b for b in at.button if b.label.startswith("▶")][0]
    assert run.disabled  # no drawn area and no objects yet
    assert len(at.tabs) == 0  # no results before a run


def test_without_ee_nothing_runs_and_no_example_data():
    at = _new()
    at.segmented_control(key="wcso_area_kind").set_value("Demo site").run()
    at.segmented_control(key="wcso_obj_src").set_value("Derive from NMD wetland").run()
    assert [b for b in at.button if b.label.startswith("▶")][0].disabled
    assert any("Earth Engine is not connected, so screening cannot run" in m.value for m in at.markdown)
    assert any("Screening needs Earth Engine" in c.value for c in at.caption)
    assert len(at.tabs) == 0
    text = " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)
    for word in ("Example data", "example results", "UI preview", "in development"):
        assert word not in text, word

def test_every_area_option_renders():
    at = _new()
    assert at.segmented_control(key="wcso_area_kind").options == [
        "Draw on map", "Natura 2000 site", "Upload study area", "Demo site"]   # no bounding box any more
    for opt in ["Draw on map", "Natura 2000 site", "Uploaded extent", "Demo site"]:
        at.segmented_control(key="wcso_area_kind").set_value(opt).run()
        assert not at.exception, (opt, at.exception)


def test_season_is_july_august_and_plain_wording():
    at = _new()
    at.pills(key="wcso_pilot").set_value("Norrbotten").run()
    assert not at.exception, at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "every summer from 2019 to 2026, using July and August images" in text
    assert "not because of one unusual summer" in text and "2018" not in text
    assert not [p for p in at.pills if p.key == "wcso_months"]          # no month buttons any more

def test_drawn_area_is_measured():
    from wcso_map_view import drawn_area_km2
    square = {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[
        [13.90, 57.25], [14.00, 57.25], [14.00, 57.33], [13.90, 57.33], [13.90, 57.25]]]}}
    a = drawn_area_km2(square)
    assert 50 < a < 60  # ~6.0 km x ~8.9 km


def test_reset_clears_results(monkeypatch):
    _connected(monkeypatch)
    import wcso_ee
    monkeypatch.setattr(wcso_ee, "screen_objects", _fake_change)
    at = _new()
    at.segmented_control(key="wcso_area_kind").set_value("Demo site").run()
    [b for b in at.button if b.label.startswith("▶")][0].click().run()
    assert any("Live · wetlands" in m.value for m in at.markdown)
    [b for b in at.button if b.label == "Reset"][0].click().run()
    assert not at.exception, at.exception
    assert not any("Live · wetlands" in m.value for m in at.markdown)

def test_drawn_area_size_limits(monkeypatch):
    _connected(monkeypatch)
    run = lambda at: [b for b in at.button if b.label.startswith("▶")][0]
    for box, allowed in [((13.85, 57.23, 14.05, 57.35), True),      # ~160 km²
                         ((13.85, 57.23, 15.50, 57.35), False),     # ~1,300 km²: too large
                         ((13.85, 57.23, 13.851, 57.35), False)]:   # ~0.8 km²: below the minimum
        at = _new()
        at.session_state["wcso_map"] = {"all_drawings": [_rect(*box)]}
        at.run()
        assert run(at).disabled != allowed, box

def test_fixed_analysis_years_and_no_pilot_county_option():
    at = _new()
    assert "Pilot county" not in at.segmented_control(key="wcso_area_kind").options
    assert len(at.select_slider) == 0              # no year sliders any more
    assert any("2019–2026" in m.value for m in at.markdown)


def test_drawn_area_is_kept_after_map_rerender_and_can_be_cleared():
    at = _new()
    rect = {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [[
        [13.90, 57.25], [14.00, 57.25], [14.00, 57.33], [13.90, 57.33], [13.90, 57.25]]]}}
    at.session_state["wcso_map"] = {"all_drawings": [rect]}
    at.run()
    assert not at.exception, at.exception
    assert any("Drawn area: 5" in m.value for m in at.markdown)          # ~54 km² measured
    # the map is rebuilt and reports no drawings: the drawn area must survive
    at.session_state["wcso_map"] = {"all_drawings": []}
    at.run()
    assert any("Drawn area: 5" in m.value for m in at.markdown)
    [b for b in at.button if b.label == "Clear drawn area"][0].click().run()
    assert not at.exception, at.exception
    assert not any("Drawn area:" in m.value for m in at.markdown)


# ------------------------------------------------------------------ step 2a: pilot-county check
def _rect(w, s, e, n):
    return {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [[
        [w, s], [e, s], [e, n], [w, n], [w, s]]]}}


def test_county_check_inside_clipped_outside_too_small():
    from wcso_aoi import check_bbox
    assert check_bbox(13.85, 57.23, 14.05, 57.35)["status"] == "inside"            # Store Mosse, Jönköping
    r = check_bbox(16.0, 60.95, 16.3, 61.05)                                          # across Dalarna's east border
    assert r["status"] == "clipped" and r["county"] == "Dalarna"
    assert 0 < r["clipped_km2"] < r["drawn_km2"]
    assert check_bbox(17.9, 59.25, 18.1, 59.35)["status"] == "outside"              # Stockholm
    assert check_bbox(16.142, 60.999, 16.6, 61.0)["status"] == "too_small"          # sliver touching the border
    n = check_bbox(20.1, 67.8, 20.3, 67.9)
    assert n["county"] == "Norrbotten" and n["county_status"] == "pilot"


def test_drawing_in_dalarna_switches_pilot_and_clips(monkeypatch):
    _connected(monkeypatch)
    at = _new()
    at.session_state["wcso_map"] = {"all_drawings": [_rect(16.0, 60.95, 16.3, 61.05)]}
    at.run()
    assert not at.exception, at.exception
    assert at.session_state["wcso_pilot"] == "Dalarna"
    assert any("Clipped to Dalarna" in m.value for m in at.markdown)
    at.segmented_control(key="wcso_obj_src").set_value("Derive from NMD wetland").run()
    assert not [b for b in at.button if b.label.startswith("▶")][0].disabled


def test_drawing_outside_pilot_counties_blocks_run():
    at = _new()
    at.session_state["wcso_map"] = {"all_drawings": [_rect(17.9, 59.25, 18.1, 59.35)]}   # Stockholm
    at.run()
    at.segmented_control(key="wcso_obj_src").set_value("Derive from NMD wetland").run()
    assert any("Outside the pilot counties" in m.value for m in at.markdown)
    assert [b for b in at.button if b.label.startswith("▶")][0].disabled


# ------------------------------------------------------------------ step 2b: Earth Engine (stand-in, no network)
def test_service_account_key_is_found_in_common_secret_layouts():
    import json
    from wcso_ee import _find_key
    key = {"type": "service_account", "project_id": "p", "private_key": "-----BEGIN PRIVATE KEY-----\\nX",
           "client_email": "a@p.iam.gserviceaccount.com"}
    assert _find_key({"gcp_service_account": key})[1] == "[gcp_service_account]"
    assert _find_key({"my_table": key})[1] == "[my_table]"
    assert _find_key(dict(key))[1] == "top level"
    assert _find_key({"EE_KEY": json.dumps(key)})[1] == "EE_KEY"
    assert _find_key({"earthengine": {"key_json": json.dumps(key)}})[0]["client_email"] == key["client_email"]
    assert _find_key({"other": "x"})[0] is None


def test_connected_app_counts_nmd_wetland(monkeypatch):
    import wcso_ee
    monkeypatch.setattr(wcso_ee, "connect", lambda: {"ok": True, "email": "sa@x", "project": "p", "where": "[t]"})
    monkeypatch.setattr(wcso_ee, "asset_access", lambda: {c: (True, "image · band b1") for c in
                                                          ("Jönköping", "Dalarna", "Norrbotten")})
    monkeypatch.setattr(wcso_ee, "wetland_in_area",
                        lambda county, g: {"by_code": {200: 10.0, 213: 300.0, 216: 90.0}, "wetland_ha": 400.0,
                                           "seconds": 0.8})
    at = _new()
    at.session_state["wcso_map"] = {"all_drawings": [_rect(13.90, 57.25, 14.00, 57.33)]}   # ~54 km², Store Mosse
    at.run()
    assert not at.exception, at.exception
    assert any("NMD2023 open wetland: 400 ha" in m.value for m in at.markdown)
    assert any("Earth Engine connected" in m.value for m in at.markdown)
    at.segmented_control(key="wcso_obj_src").set_value("Derive from NMD wetland").run()
    assert len(at.dataframe) == 0                  # no breakdown table in step 2 any more


def test_no_wetland_found_warns(monkeypatch):
    import wcso_ee
    monkeypatch.setattr(wcso_ee, "connect", lambda: {"ok": True, "email": "sa@x", "project": "p", "where": "[t]"})
    monkeypatch.setattr(wcso_ee, "asset_access", lambda: {})
    monkeypatch.setattr(wcso_ee, "wetland_in_area", lambda c, g: {"by_code": {}, "wetland_ha": 0, "seconds": 0.5})
    at = _new()
    at.session_state["wcso_map"] = {"all_drawings": [_rect(14.4, 61.05, 14.6, 61.15)]}
    at.run()
    assert any("No NMD2023 open wetland found" in m.value for m in at.markdown)


def test_without_secrets_app_says_not_connected():
    at = _new()
    assert any("Earth Engine not connected" in m.value for m in at.markdown)


# ------------------------------------------------------------------ step 2c: live NMD objects (stand-in)
def _fake_objects(county, g, min_ha, max_n):
    feats = [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[
        [13.92, 57.27], [13.95, 57.27], [13.95, 57.29], [13.92, 57.29], [13.92, 57.27]]]},
        "properties": {"object": 1, "area_ha": 412.3, "code": 213, "type": "Fastmattemyr, mager"}},
        {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[
            [13.96, 57.30], [13.97, 57.30], [13.97, 57.31], [13.96, 57.31], [13.96, 57.30]]]},
         "properties": {"object": 2, "area_ha": 38.0, "code": 216, "type": "Mjukmattemyr"}}]
    return {"geojson": {"type": "FeatureCollection", "features": feats}, "n_found": 2, "seconds": 1.2}


def _connected(monkeypatch):
    import wcso_ee
    monkeypatch.setattr(wcso_ee, "connect", lambda: {"ok": True, "email": "sa@x", "project": "p", "where": "[t]"})
    monkeypatch.setattr(wcso_ee, "asset_access", lambda: {})
    monkeypatch.setattr(wcso_ee, "wetland_in_area",
                        lambda c, g: {"by_code": {213: 450.0}, "wetland_ha": 450.0, "seconds": 0.5})
    monkeypatch.setattr(wcso_ee, "derive_objects", _fake_objects)
    monkeypatch.setattr(wcso_ee, "natura_site_by_name", lambda kind, name: None)


def test_run_with_ee_shows_live_objects_not_examples(monkeypatch):
    _connected(monkeypatch)
    at = _new()
    at.session_state["wcso_map"] = {"all_drawings": [_rect(13.90, 57.25, 14.00, 57.33)]}
    at.run()
    at.segmented_control(key="wcso_obj_src").set_value("Derive from NMD wetland").run()
    [b for b in at.button if b.label.startswith("▶")][0].click().run()
    assert not at.exception, at.exception
    assert len(at.tabs) == 0                                   # vegetation-type view: summary, not example tabs
    assert any("Live · wetlands" in m.value for m in at.markdown)
    assert any("Area by NMD vegetation type" in m.value for m in at.markdown)
    assert any("Fastmattemyr, mager" in str(d.value.data if hasattr(d.value, "data") else d.value)
               for d in at.dataframe)


def test_changing_area_after_run_asks_to_run_again(monkeypatch):
    _connected(monkeypatch)
    at = _new()
    at.session_state["wcso_map"] = {"all_drawings": [_rect(13.90, 57.25, 14.00, 57.33)]}
    at.run()
    at.segmented_control(key="wcso_obj_src").set_value("Derive from NMD wetland").run()
    [b for b in at.button if b.label.startswith("▶")][0].click().run()
    at.session_state["wcso_map"] = {"all_drawings": [_rect(13.80, 57.25, 13.90, 57.33)]}
    at.run()
    assert any("changed since the last run" in i.value for i in at.info)
    assert len(at.tabs) == 0


# ------------------------------------------------------------------ step 3a: Sentinel-2 change (stand-in)
def _fake_change(objects_geojson, months, years, ring_m=100, use_s1=True):
    s = {1: {y: {"ndvi": 0.50 + 0.012 * (y - 2019), "ndmi": 0.20 - 0.012 * (y - 2019), "nobs": 6,
                 "conv": 0.10 + 0.01 * (y - 2019), "trees": 0.1, "water": 0.05, "vv": -12 - 0.2 * (y - 2019)}
             for y in years},
         2: {y: {"ndvi": 0.60, "ndmi": 0.25, "nobs": (6 if y < 2022 else 0), "conv": 0.1, "trees": 0.1,
                 "water": 0.05, "vv": -12} for y in years}}
    return {"series": s, "edge": {1: 0.01, 2: 0.0}, "errors": {}, "ring_m": ring_m, "s1": use_s1,
            "seconds": {"s2": 20.0, "dw": 15.0, "edge": 3.0, "s1": 9.0, "total": 21.0}}


def _ranked(at):
    for d in at.dataframe:
        v = d.value
        v = v.data if hasattr(v, "data") else v
        if "Priority" in v.columns:
            return v
    raise AssertionError("ranked table not found")


def _run_live(monkeypatch):
    import wcso_ee
    _connected(monkeypatch)
    monkeypatch.setattr(wcso_ee, "screen_objects", _fake_change)
    at = _new()
    at.session_state["wcso_map"] = {"all_drawings": [_rect(13.90, 57.25, 14.00, 57.33)]}
    at.run()
    at.segmented_control(key="wcso_obj_src").set_value("Derive from NMD wetland").run()
    [b for b in at.button if b.label.startswith("▶")][0].click().run()
    assert not at.exception, at.exception
    return at


def test_change_analysis_ranks_objects(monkeypatch):
    at = _run_live(monkeypatch)
    assert at.segmented_control(key="wcso_colour_by").value == "Vegetation type"
    assert len(at.tabs) == 0 and any("Area by NMD vegetation type" in m.value for m in at.markdown)
    at.segmented_control(key="wcso_colour_by").set_value("Priority").run()
    assert [t.label for t in at.tabs] == ["Ranked wetlands", "Change by vegetation type", "Wetland detail", "Method"]
    assert any("Live · change 2019–2026" in m.value and "Dynamic World" in m.value for m in at.markdown)
    table = _ranked(at)
    assert list(table["Priority"])[:2] == ["High", "Check data"]
    top = table.iloc[0]
    assert top["Score"] == 7 and "Conversion" in top["Flags"] and top["Evidence"].startswith("NDVI; optical + radar")


def test_thresholds_apply_without_rerunning_earth_engine(monkeypatch):
    calls = []
    at = _run_live(monkeypatch)
    import wcso_ee
    monkeypatch.setattr(wcso_ee, "screen_objects", lambda *a: calls.append(1) or _fake_change(*a))
    at.segmented_control(key="wcso_colour_by").set_value("Priority").run()
    at.number_input(key="wcso_t3").set_value(0.05).run()          # NDVI slope threshold far above the trend
    table = _ranked(at)
    assert "Encroachment" not in " ".join(table["Flags"].astype(str))
    assert not calls


def test_colour_by_vegetation_type_and_object_detail(monkeypatch):
    at = _run_live(monkeypatch)
    assert any("NMD vegetation type" in m.value for m in at.markdown)       # default colouring
    at.segmented_control(key="wcso_colour_by").set_value("Priority").run()
    assert not at.exception, at.exception
    assert any("Follow-up priority" in m.value for m in at.markdown)
    at.selectbox(key="wcso_detail_obj").set_value(2).run()
    assert any("usable summers: 3 of 8" in c.value for c in at.caption)
    assert len(at.get("vega_lite_chart")) >= 3           # Sentinel-2, Dynamic World (and Sentinel-1) panels



# ------------------------------------------------------------------ phase 1: scoring with all five flags
def test_all_five_flags_and_priorities():
    from wcso_change import analyse
    from wcso_config import DEFAULT_THRESHOLDS as T
    Y = range(2019, 2027)

    def obj(**kw):
        base = {"ndvi": .6, "ndmi": .25, "nobs": 5, "conv": .1, "trees": .1, "water": .05, "vv": -12}
        return {y: {k: (v(y) if callable(v) else v) for k, v in {**base, **kw}.items()} for y in Y}
    s = {1: obj(conv=lambda y: .1 + .01 * (y - 2019)),                       # conversion 3 -> Medium
         2: obj(water=lambda y: .05 + .012 * (y - 2019)),                    # water 1 -> Low
         3: obj(),                                                           # edge 2 -> Medium
         4: obj(ndmi=lambda y: .25 - .012 * (y - 2019), vv=lambda y: -12 - .2 * (y - 2019),
                conv=lambda y: .1 + .01 * (y - 2019)),                       # drying 2 + conversion 3 -> High
         5: obj(trees=lambda y: .1 + .02 * (y - 2019)),                      # encroachment via DW trees
         6: obj(vv=lambda y: -12 - .2 * (y - 2019)),                         # radar alone: note, no flag
         7: obj()}                                                           # nothing -> None
    df = analyse(s, T, {3: .08}).set_index("Object")
    assert df.loc[1, "Flags"] == "Conversion" and df.loc[1, "Priority"] == "Medium"
    assert df.loc[2, "Priority"] == "Low"
    assert df.loc[3, "Flags"] == "Edge clear-cut"
    assert df.loc[4, "Priority"] == "High" and "optical + radar" in df.loc[4, "Evidence"]
    assert df.loc[5, "Flags"] == "Encroachment" and df.loc[5, "Evidence"] == "DW trees"
    assert df.loc[6, "Score"] == 0 and "radar suggests drying" in df.loc[6, "Evidence"]
    assert df.loc[7, "Priority"] == "None"


# ------------------------------------------------------------------ phase 2: inputs
def test_demo_site_is_a_real_area_and_sets_nmd_objects(monkeypatch):
    _connected(monkeypatch)
    import wcso_ee
    from wcso_config import DEMO_SITES
    monkeypatch.setattr(wcso_ee, "screen_objects", _fake_change)
    asked = []

    def fake_site(kind, name):                   # the Natura boundary = the demo's fallback box, as a polygon
        asked.append((kind, name))
        w, s, e, n = next(d["bbox"] for d in DEMO_SITES.values() if d["natura"][1] == name)
        return {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}
    monkeypatch.setattr(wcso_ee, "natura_site_by_name", fake_site)
    at = _new()
    at.segmented_control(key="wcso_area_kind").set_value("Demo site").run()
    assert not at.exception, at.exception
    assert list(DEMO_SITES) == ["Store Mosse (Jönköping)", "Koppången (Dalarna)", "Tervavuoma (Norrbotten)"]
    assert at.segmented_control(key="wcso_obj_src").value == "Derive from NMD wetland"
    assert any("Store Mosse (Jönköping):" in m.value and "Natura 2000 SCI “Store mosse nationalpark”" in m.value
               and "Inside Jönköping" in m.value for m in at.markdown)
    [b for b in at.button if b.label.startswith("▶")][0].click().run()
    assert any("Live · wetlands" in m.value for m in at.markdown)
    for site, county, pill in [("Koppången (Dalarna)", "Dalarna", "Dalarna"),
                               ("Tervavuoma (Norrbotten)", "Norrbotten", "Norrbotten")]:
        at.pills(key="wcso_pilot").set_value(pill).run()     # the county buttons choose the demo
        assert not at.exception, at.exception
        assert any(f"{site}:" in m.value and f"Inside {county}" in m.value for m in at.markdown), site
    assert list(dict.fromkeys(n for _, n in asked)) == ["Store mosse nationalpark", "Koppången", "Tervavuoma"]


def test_demo_site_falls_back_to_box_without_natura_boundary(monkeypatch):
    _connected(monkeypatch)
    import wcso_ee
    monkeypatch.setattr(wcso_ee, "natura_site_by_name", lambda kind, name: None)
    at = _new()
    at.segmented_control(key="wcso_area_kind").set_value("Demo site").run()
    assert not at.exception, at.exception
    assert any("Box around the site" in m.value and "Inside Jönköping" in m.value for m in at.markdown)


def test_natura_site_from_asset(monkeypatch):
    _connected(monkeypatch)
    import wcso_ee
    monkeypatch.setattr(wcso_ee, "natura_layers", lambda: {
        "p/SCI_JONKOPING": {"ok": True, "kind": "SCI", "name": "text", "code": "localId"},
        "p/SPA_NORRBOTTENS": {"ok": False, "kind": "SPA", "reason": "not uploaded"}})
    monkeypatch.setattr(wcso_ee, "natura_sites", lambda county, g: [
        ("Komosse · SE0310070 · SCI · 58% wetland", "SCI", "SE0310070", "p/SCI_JONKOPING", 2900.0, 0.58, 40.0),
        ("Stora Skogen · SCI · 2% wetland", "SCI", "X1", "p/SCI_JONKOPING", 4.0, 0.02, 3.0),
        ("Store Mosse · SE0310134 · SCI · 62% wetland", "SCI", "SE0310134", "p/SCI_JONKOPING", 4800.0, 0.62, 77.0),
        ("Bredmossen · SCI · 28% wetland", "SCI", "X2", "p/SCI_JONKOPING", 13.0, 0.28, 0.03),
        ("Torne · SCI · 20% wetland", "SCI", "X3", "p/SCI_JONKOPING", 9000.0, 0.20, 1700.0)])
    box = {"type": "Polygon", "coordinates": [[[13.90, 57.25], [14.00, 57.25], [14.00, 57.33], [13.90, 57.33],
                                               [13.90, 57.25]]]}
    monkeypatch.setattr(wcso_ee, "natura_geometry", lambda asset, code: box)
    at = _new()
    at.segmented_control(key="wcso_area_kind").set_value("Natura 2000 site").run()
    assert not at.exception, at.exception
    assert len(at.selectbox(key="wcso_n2k").options) == 2           # forest site below 10% wetland left out
    at.slider(key="wcso_n2k_wet").set_value(0).run()
    assert len(at.selectbox(key="wcso_n2k").options) == 3
    at.text_input(key="wcso_n2k_q").set_value("store").run()
    assert at.selectbox(key="wcso_n2k").value.startswith("Store Mosse")
    assert any("4,800 ha open wetland (62% of the site)" in m.value for m in at.markdown)
    assert any("Not listed: 1 site with less than 1 km²" in c.value and "1 larger than 500 km²" in c.value
               for c in at.caption)
    assert any("Natura 2000 SCI · SE0310134" in m.value and "Inside Jönköping" in m.value for m in at.markdown)
    assert any("Not loaded: SPA_NORRBOTTENS" in c.value for c in at.caption)


def test_natura_without_asset_explains_upload(monkeypatch):
    _connected(monkeypatch)
    import wcso_ee
    monkeypatch.setattr(wcso_ee, "natura_layers", lambda: {"p/SCI_JONKOPING": {"ok": False, "kind": "SCI", "reason": "x"},
                                                             "p/SPA_JONKOPING": {"ok": False, "kind": "SPA", "reason": "x"}})
    at = _new()
    at.segmented_control(key="wcso_area_kind").set_value("Natura 2000 site").run()
    assert any("SCI_JONKOPING" in w.value for w in at.warning)


def test_read_vector_formats_and_crs(tmp_path):
    import json, zipfile
    import geopandas as gpd
    from shapely.geometry import box
    from wcso_io import read_vector, union_geometry
    g = gpd.GeoDataFrame({"id": [1, 2]}, geometry=[box(13.90, 57.27, 13.95, 57.30), box(13.96, 57.28, 13.99, 57.31)],
                         crs=4326)
    g.to_crs(3006).to_file(tmp_path / "x.shp")
    z = tmp_path / "x.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for ext in ("shp", "shx", "dbf", "prj", "cpg"):
            p = tmp_path / f"x.{ext}"
            if p.exists():
                zf.write(p, p.name)
    g.to_file(tmp_path / "x.gpkg", driver="GPKG")
    (tmp_path / "m.geojson").write_text(json.dumps(g.to_crs(3006).__geo_interface__))   # metres, no CRS
    for name in ("x.zip", "x.gpkg", "m.geojson"):
        r = read_vector.__wrapped__((tmp_path / name).read_bytes(), name, "EPSG:3006")
        assert r.get("n") == 2, (name, r)
        assert 13.89 < r["bounds"][0] < 13.91
    u = union_geometry(r["geojson"])
    assert u.geom_type == "MultiPolygon"
    bad = read_vector.__wrapped__(json.dumps(g.__geo_interface__).replace("57.", "17.").encode(), "s.geojson")
    assert "does not lie in Sweden" in bad["error"]


def test_user_objects_are_clipped_filtered_and_typed(monkeypatch):
    import json
    import wcso_ee
    from shapely.geometry import box, mapping
    monkeypatch.setattr(wcso_ee, "_wetland_mix", lambda county, fc: {1: (213, 0.8), 2: (0, 0.0)})
    area = mapping(box(13.90, 57.25, 14.00, 57.33))
    feats = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"ID": "A1"}, "geometry": mapping(box(13.95, 57.28, 14.05, 57.30))},   # half out
        {"type": "Feature", "properties": {"ID": "B2"}, "geometry": mapping(box(13.91, 57.26, 13.92, 57.265))},
        {"type": "Feature", "properties": {"ID": "C3"}, "geometry": mapping(box(13.92, 57.30, 13.9205, 57.3003))},  # tiny
        {"type": "Feature", "properties": {"ID": "D4"}, "geometry": mapping(box(14.2, 57.4, 14.3, 57.5))}]}       # outside
    r = wcso_ee.objects_from_features.__wrapped__("Jönköping", json.dumps(area), json.dumps(feats), 5.0, 250, "Upload")
    props = [f["properties"] for f in r["geojson"]["features"]]
    assert r["n_found"] == 2 and [p["source_id"] for p in props] == ["A1", "B2"]
    assert props[0]["type"] == "Fastmattemyr, mager" and props[0]["wetland_share"] == 80
    assert props[1]["code"] == 0 and props[1]["type"] == "Ej öppen våtmark i NMD"
    assert 600 < props[0]["area_ha"] < 700                     # clipped to the study area (half of ~1340 ha)


# ------------------------------------------------------------------ phase 3, step 15: errors, limits, caching
def test_error_messages_are_plain_language():
    from wcso_ee import explain_error
    assert explain_error(TimeoutError("Computation timed out.")).startswith("Earth Engine took too long")
    assert explain_error("EEException: Too many concurrent aggregations.").startswith("Earth Engine is busy")
    assert explain_error("EEException: Asset 'x' not found.").startswith("Earth Engine could not read an asset")
    assert explain_error("EEException: User memory limit exceeded.").startswith("Earth Engine ran out of memory")
    assert "Technical detail: ValueError: odd" in explain_error(ValueError("odd"))


def test_failed_results_are_not_cached_but_good_ones_are():
    import wcso_ee
    calls = []

    @wcso_ee._cached(ttl=60, max_entries=5)
    def flaky(x):
        calls.append(x)
        if len(calls) == 1:
            raise wcso_ee._NotCached({"error": "timed out"})
        return {"ok": x}

    assert flaky(1) == {"error": "timed out"}      # failure is returned …
    assert flaky(1) == {"ok": 1}                   # … but not stored: the next call tries again
    assert flaky(1) == {"ok": 1} and len(calls) == 2   # success is stored: no third request


def _run_demo(at):
    at.segmented_control(key="wcso_area_kind").set_value("Demo site").run()
    [b for b in at.button if b.label.startswith("▶")][0].click().run()
    assert not at.exception, at.exception


def test_timeout_during_run_gives_a_clear_message(monkeypatch):
    _connected(monkeypatch)
    import wcso_ee

    def boom(*a):
        raise TimeoutError("Computation timed out.")
    monkeypatch.setattr(wcso_ee, "derive_objects", boom)
    at = _new()
    _run_demo(at)
    assert any("The run did not finish. Earth Engine took too long" in e.value for e in at.error)


def test_empty_area_explains_why(monkeypatch):
    _connected(monkeypatch)
    import wcso_ee
    monkeypatch.setattr(wcso_ee, "derive_objects", lambda *a: {
        "geojson": {"type": "FeatureCollection", "features": []}, "n_found": 0, "seconds": 0.4})
    at = _new()
    _run_demo(at)
    assert any("no single patch of one vegetation type reaches the minimum size" in w.value for w in at.warning)
    monkeypatch.setattr(wcso_ee, "wetland_in_area", lambda c, g: {"by_code": {}, "wetland_ha": 0.0, "seconds": 0.1})
    at = _new()
    _run_demo(at)
    assert any("shows no open wetland in this study area" in w.value for w in at.warning)


def test_capped_object_count_is_explained(monkeypatch):
    _connected(monkeypatch)
    import wcso_ee
    monkeypatch.setattr(wcso_ee, "derive_objects", lambda *a: {**_fake_objects(*a), "n_found": 1234})
    monkeypatch.setattr(wcso_ee, "screen_objects", _fake_change)
    at = _new()
    _run_demo(at)
    assert any("1,234 wetlands reach the minimum size; the 2 largest are checked" in c.value for c in at.caption)


# ------------------------------------------------------------------ plain-language UI (Dec 2026)
def test_header_text_and_no_engine_details(monkeypatch):
    _connected(monkeypatch)
    at = _new()
    text = " ".join(m.value for m in at.markdown)
    assert "screens open wetlands (mires) in" in text and "eight summers, 2019–2026" in text
    assert "Earth Engine connected" in text
    assert "Service account" not in text and "wetland asset" not in text    # status panel removed
    assert not [e for e in at.expander if "Earth Engine status" in e.label]


def test_wetland_sources_and_size_sentence():
    at = _new()
    sc = at.segmented_control(key="wcso_obj_src")
    assert sc.options == ["National wetland map", "Upload my wetlands"]   # no Earth Engine asset option
    assert any("Wetlands (mires) of **10 ha or more** are checked, up to the **250 largest**" in m.value
               for m in at.markdown)
    assert any(e.label == "Advanced settings" for e in at.expander)
    at.number_input(key="wcso_minha").set_value(5).run()
    assert any("Wetlands (mires) of **5 ha or more**" in m.value for m in at.markdown)
    sc.set_value("Upload polygons").run()
    assert any("wetland inventory (VMI) or field survey" in c.value for c in at.caption)


def test_map_has_lock_button():
    import wcso_map_view as V
    html = V.build_map([57.3, 14.0], 10, "Jönköping").get_root().render()
    assert "wcso-map-lock" in html and "new Lock().addTo" in html
    assert '"#c0392b"' in html                        # turns red when locked
    assert "title=" not in html.split("wcso-map-lock")[1].split("addTo")[0]   # no hover text
