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


def test_demo_site_and_derived_objects_enable_run_and_show_results():
    at = _new()
    at.segmented_control(key="wcso_area_kind").set_value("Demo site").run()
    at.segmented_control(key="wcso_obj_src").set_value("Derive from NMD wetland").run()
    run = [b for b in at.button if b.label.startswith("▶")][0]
    assert not run.disabled
    run.click().run()
    assert not at.exception, at.exception
    assert [t.label for t in at.tabs] == ["Ranked objects", "Change by vegetation type", "Flag summary",
                                         "Object detail", "Method"]
    assert len(at.dataframe) >= 3


def test_every_area_option_renders():
    at = _new()
    for opt in ["Draw on map", "Natura 2000 site", "Bounding box", "Uploaded extent", "Demo site"]:
        at.segmented_control(key="wcso_area_kind").set_value(opt).run()
        assert not at.exception, (opt, at.exception)


def test_north_pilot_and_september_warn():
    at = _new()
    at.pills(key="wcso_pilot").set_value("Norrbotten (preview)").run()
    at.pills(key="wcso_months").set_value(["Jul", "Aug", "Sep"]).run()
    assert any("September" in w.value for w in at.warning)


def test_drawn_area_is_measured():
    from wcso_map_view import drawn_area_km2
    square = {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[
        [13.90, 57.25], [14.00, 57.25], [14.00, 57.33], [13.90, 57.33], [13.90, 57.25]]]}}
    a = drawn_area_km2(square)
    assert 50 < a < 60  # ~6.0 km x ~8.9 km


def test_reset_clears_results():
    at = _new()
    at.segmented_control(key="wcso_area_kind").set_value("Demo site").run()
    at.segmented_control(key="wcso_obj_src").set_value("Derive from NMD wetland").run()
    [b for b in at.button if b.label.startswith("▶")][0].click().run()
    assert len(at.tabs) == 5
    [b for b in at.button if b.label == "Reset"][0].click().run()
    assert not at.exception, at.exception
    assert len(at.tabs) == 0


def test_bounding_box_size_limits():
    at = _new()
    at.segmented_control(key="wcso_area_kind").set_value("Bounding box").run()
    at.segmented_control(key="wcso_obj_src").set_value("Derive from NMD wetland").run()
    run = lambda: [b for b in at.button if b.label.startswith("▶")][0]
    assert not run().disabled                      # default box ~150 km²: allowed
    at.number_input(key="wcso_e").set_value(15.5).run()   # ~1,250 km²: refused
    assert run().disabled
    at.number_input(key="wcso_e").set_value(13.86).run()  # 0.6 km x 13 km ≈ 8 km²: allowed
    assert not run().disabled
    at.number_input(key="wcso_e").set_value(13.851).run() # 0.06 km x 13 km ≈ 0.8 km²: below minimum
    assert run().disabled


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
    assert n["county"] == "Norrbotten" and n["county_status"] == "preview"


def test_drawing_in_dalarna_switches_pilot_and_clips():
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


def test_bounding_box_in_dalarna_switches_pilot():
    at = _new()
    at.segmented_control(key="wcso_area_kind").set_value("Bounding box").run()
    at.number_input(key="wcso_w").set_value(14.4).run()
    at.number_input(key="wcso_e").set_value(14.6).run()
    at.number_input(key="wcso_s").set_value(61.05).run()
    at.number_input(key="wcso_n").set_value(61.15).run()
    assert not at.exception, at.exception
    assert at.session_state["wcso_pilot"] == "Dalarna"
    assert any("Inside Dalarna" in m.value for m in at.markdown)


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
    assert len(at.dataframe) >= 1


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
    assert any("not connected yet" in m.value for m in at.markdown)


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


def test_run_with_ee_shows_live_objects_not_examples(monkeypatch):
    _connected(monkeypatch)
    at = _new()
    at.session_state["wcso_map"] = {"all_drawings": [_rect(13.90, 57.25, 14.00, 57.33)]}
    at.run()
    at.segmented_control(key="wcso_obj_src").set_value("Derive from NMD wetland").run()
    [b for b in at.button if b.label.startswith("▶")][0].click().run()
    assert not at.exception, at.exception
    assert len(at.tabs) == 3                                   # live tabs, not the five example tabs
    assert any("Live · NMD2023 objects" in m.value for m in at.markdown)
    assert any("Fastmattemyr, mager" in str(d.value) for d in at.dataframe)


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


def test_without_ee_run_still_shows_labelled_examples():
    at = _new()
    at.segmented_control(key="wcso_area_kind").set_value("Demo site").run()
    at.segmented_control(key="wcso_obj_src").set_value("Derive from NMD wetland").run()
    [b for b in at.button if b.label.startswith("▶")][0].click().run()
    assert len(at.tabs) == 5
