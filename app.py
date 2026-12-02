"""Wetland Change Screening Observatory (WCSO) · Streamlit interface.

A study area (drawn, Natura 2000 site, box, uploaded or demo) is checked against the pilot counties and clipped
to them; mire objects (NMD2023-derived, uploaded or an Earth Engine asset) are screened for change 2019–2026 with
Sentinel-2, Dynamic World, Sentinel-1 and Hansen forest loss on Google Earth Engine. Without Earth Engine the app
says so and runs nothing: it holds no example data.

Run:  streamlit run app.py
"""
import json
import time

import streamlit as st

import wcso_ee
import wcso_panels as panels
import wcso_results as results
from wcso_aoi import check_feature
from wcso_config import ANALYSIS_YEARS, APP_TITLE, DEMO_SITES, PILOTS
from wcso_map_view import render_map
from wcso_styles import header, inject_css, priority_legend

st.set_page_config(page_title=APP_TITLE, page_icon="🌿", layout="wide")
inject_css()
EE = wcso_ee.connect()
header(ee_status="ok" if EE["ok"] else ("error" if EE.get("where") else "off"), reason=EE.get("reason", "")[:140])

P = panels.P
MAP_KEY = "wcso_map"

# Reset clears every widget and result, then reloads
if st.session_state.get(f"{P}do_reset"):
    for k in list(st.session_state.keys()):
        if k.startswith(P):
            del st.session_state[k]
    st.rerun()

# The map sits in the right column but the panels need its drawing first. Keep the latest drawn shape in
# session state, because the map is rebuilt on every rerun and then reports no drawings of its own.
map_state = st.session_state.get(MAP_KEY) or {}
new_drawings = [d for d in (map_state.get("all_drawings") or [])
                if d.get("geometry", {}).get("type") in ("Polygon", "MultiPolygon")]
if new_drawings and new_drawings[-1] != st.session_state.get(f"{P}aoi"):
    st.session_state[f"{P}aoi"] = new_drawings[-1]
    # Point the pilot pills at the county the new drawing falls in (before the pills are created)
    county = check_feature(new_drawings[-1])["county"]
    if county:
        st.session_state[f"{P}pilot"] = panels.PILOT_LABELS[county]
aoi = st.session_state.get(f"{P}aoi")
drawings = [aoi] if aoi else []

left, right = st.columns([1, 2.3], gap="large")

with left:
    area = panels.study_area_panel(drawings, ee_ok=EE["ok"])
    objects = panels.objects_panel(area["kind"], area.get("nmd"), ee_ok=EE["ok"])
    periods = panels.periods_panel(area["lat"])
    thresholds = panels.thresholds_panel()
    ready = area["ready"] and objects["ready"] and periods["ready"]
    run, reset = panels.run_panel(ready, ee_ok=EE["ok"])

if reset:
    st.session_state[f"{P}do_reset"] = True
    st.rerun()


def run_settings(o: dict, p: dict) -> tuple:
    return (o.get("key"), o["min_ha"], o["max_n"], tuple(p["months"]), int(p["edge_m"]), bool(p["s1"]))


def geom_key(a: dict) -> str | None:
    g = a.get("geometry")
    return json.dumps(g["geometry"], sort_keys=True) if g else None


# Live results need Earth Engine, a checked study area (any area type with a geometry) and a ready object source
live_possible = (EE["ok"] and objects["ready"] and geom_key(area) is not None
                 and area.get("county_check", {}).get("status") in ("inside", "clipped"))


def find_objects(area: dict, objects: dict) -> dict:
    """Mire objects for the run, from the chosen source (same result shape for all three)."""
    county, gk = area["pilot"], geom_key(area)
    if objects["source"] == "Derive from NMD wetland":
        with st.spinner("Finding the wetlands in your area (Earth Engine)…"):
            return wcso_ee.derive_objects(county, gk, float(objects["min_ha"]), int(objects["max_n"]))
    if objects["source"] == "Earth Engine asset":
        with st.spinner(f"Reading {objects['asset']} (Earth Engine)…"):
            got = wcso_ee.asset_features(objects["asset"], gk)
        if "error" in got:
            return {"error": f"Could not read the asset: {got['error']}"}
        feats = got["geojson"]
    else:
        feats = objects["features"]
    with st.spinner("Clipping your polygons to the study area and adding NMD vegetation types…"):
        return wcso_ee.objects_from_features(county, gk, json.dumps(feats, sort_keys=True),
                                             float(objects["min_ha"]), int(objects["max_n"]), objects["source"])


if run and live_possible:
    st.session_state[f"{P}run_area"] = area
    st.session_state[f"{P}run_periods"] = periods
    st.session_state[f"{P}run_objects"] = objects
    t_run = time.time()
    try:
        real = find_objects(area, objects)
        if real.get("geojson", {}).get("features"):
            n = len(real["geojson"]["features"])
            with st.spinner(f"Checking {n} wetlands for change, 2019–2026: Sentinel-2, Dynamic World, Sentinel-1 and forest loss "
                            "(Earth Engine, side by side; usually under a minute)…"):
                real["change"] = wcso_ee.screen_objects(
                    json.dumps(real["geojson"], sort_keys=True), tuple(periods["months"]), tuple(ANALYSIS_YEARS),
                    int(periods["edge_m"]), bool(periods["s1"]))
    except Exception as exc:                 # never crash the page: say what happened and how to go on
        real = {"error": wcso_ee.explain_error(exc)}
    real["wall_seconds"] = time.time() - t_run
    st.session_state[f"{P}real"] = {**real, "geom_key": geom_key(area),
                                     "settings": run_settings(objects, periods)}
    st.rerun()

real = st.session_state.get(f"{P}real")
stale = bool(real) and (real["geom_key"] != geom_key(area) or real["settings"] != run_settings(objects, periods))
live = bool(real) and not stale and "geojson" in real

# Map view: follow the chosen pilot, demo site or drawn area
if area["kind"] == "Demo site" and st.session_state.get(f"{P}demo") in DEMO_SITES:
    d = DEMO_SITES[st.session_state[f"{P}demo"]]
    center, zoom = d["center"], d["zoom"]
else:
    center, zoom = PILOTS[area["pilot"]]["center"], PILOTS[area["pilot"]]["zoom"]

with right:
    if real and stale:
        st.info("The study area, wetland settings, edge ring or Sentinel-1 choice changed since the last run. "
                "Press **▶ Run screening** again.")
    elif real and "error" in real:
        st.error(f"The run did not finish. {real['error']}")
    elif live:
        live_df = results.live_frame(real, thresholds)
        view = "Vegetation type"
        if results.has_change(live_df):
            view = st.segmented_control("Show", ["Vegetation type", "Priority"], default="Vegetation type",
                                        key=f"{P}colour_by") or "Vegetation type"
        if view == "Priority":
            results.live_kpis(real, live_df)
        else:
            results.type_kpis(live_df)
        results.live_run_line(st.session_state.get(f"{P}run_area", area),
                              st.session_state.get(f"{P}run_objects", objects),
                              st.session_state.get(f"{P}run_periods", periods), real, live_df)
        n_obj = len(real["geojson"]["features"])
        if not n_obj:
            st.warning(results.no_objects_message(st.session_state.get(f"{P}run_area", area),
                                                  st.session_state.get(f"{P}run_objects", objects)))
        elif "error" in (real.get("change") or {}):
            st.error(f"The change analysis failed. {real['change']['error']}")
        elif real.get("n_found", 0) > n_obj:
            st.caption(f"{real['n_found']:,} wetlands reach the minimum size; the {n_obj:,} largest are checked. "
                       "To include more, raise the number under Advanced settings in step 2, or raise the minimum size or use a smaller "
                       "area to focus on the largest.")
    else:
        results.empty_state(EE["ok"])

    mc, lc = st.columns([5, 1])
    with mc:
        drawn_mode = area["kind"] == "Draw on map"
        clipped = area.get("geometry") if area.get("county_check", {}).get("status") == "clipped" else None
        if drawn_mode:
            map_aoi, map_clipped = aoi, clipped
        else:   # bounding box: show the part that is analysed
            map_aoi, map_clipped = area.get("geometry"), None
        colour_by = view if live else "Vegetation type"
        render_map(center, zoom, selected_pilot=area["pilot"],
                   aoi=map_aoi, aoi_clipped=map_clipped,
                   objects=results.coloured_geojson(real, live_df) if live else None,
                   colour_by=colour_by, key=MAP_KEY)
    with lc:
        if live and colour_by == "Priority":
            priority_legend()
        elif live:
            results.type_legend(real["geojson"])
        else:
            priority_legend()

    if live and colour_by == "Vegetation type":
        results.type_summary(live_df)
    elif live:
        results.live_tabs(real, live_df)
