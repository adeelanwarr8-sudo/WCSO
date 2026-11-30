"""Wetland Change Screening Observatory (WCSO) · Streamlit interface.

Step 1: the user interface. Step 2a: the study area is checked against the pilot counties and clipped to them.
"Run screening" still shows clearly labelled example results; Earth Engine analysis is added step by step.

Run:  streamlit run app.py
"""
import streamlit as st

import wcso_ee
import wcso_panels as panels
import wcso_results as results
from wcso_aoi import check_feature
from wcso_config import APP_TITLE, DEMO_SITES, PILOTS
from wcso_map_view import render_map
from wcso_mock_data import ranked_objects
from wcso_styles import header, inject_css, priority_legend

st.set_page_config(page_title=APP_TITLE, page_icon="🌿", layout="wide")
inject_css()
EE = wcso_ee.connect()
header(ee_status="ok" if EE["ok"] else ("error" if EE.get("where") else "off"))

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
    objects = panels.objects_panel(area["kind"], area.get("nmd"))
    periods = panels.periods_panel(area["lat"])
    thresholds = panels.thresholds_panel()
    ready = area["ready"] and objects["ready"] and periods["ready"]
    run, reset = panels.run_panel(ready)
    panels.ee_status_panel(EE)

if reset:
    st.session_state[f"{P}do_reset"] = True
    st.rerun()
if run:
    st.session_state[f"{P}has_results"] = True
    st.session_state[f"{P}run_area"] = area
    st.session_state[f"{P}run_periods"] = periods
    st.rerun()

has_results = st.session_state.get(f"{P}has_results", False)

# Map view: follow the chosen pilot, demo site or drawn area
if area["kind"] == "Demo site" and st.session_state.get(f"{P}demo") in DEMO_SITES:
    d = DEMO_SITES[st.session_state[f"{P}demo"]]
    center, zoom = d["center"], d["zoom"]
elif has_results:
    center, zoom = DEMO_SITES["Store Mosse (Jönköping)"]["center"], 12
else:
    center, zoom = PILOTS[area["pilot"]]["center"], PILOTS[area["pilot"]]["zoom"]

with right:
    df = ranked_objects()
    if has_results:
        results.kpi_row(df)
        results.run_line(st.session_state.get(f"{P}run_area", area), st.session_state.get(f"{P}run_periods", periods))
    else:
        results.empty_state()

    mc, lc = st.columns([5, 1])
    with mc:
        drawn_mode = area["kind"] == "Draw on map"
        clipped = area.get("geometry") if area.get("county_check", {}).get("status") == "clipped" else None
        render_map(center, zoom, show_results=has_results, selected_pilot=area["pilot"],
                   aoi=aoi if drawn_mode else None, aoi_clipped=clipped if drawn_mode else None, key=MAP_KEY)
    with lc:
        priority_legend()
        st.caption("Dashed white line: your drawn area. Solid white: the part kept inside the pilot county. "
                   "Dashed green outline: Norrbotten preview.")

    if has_results:
        results.tabs(df)
