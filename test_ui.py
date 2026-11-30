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
