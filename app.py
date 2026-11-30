"""Wetland Change Screening Observatory (WCSO) · Streamlit interface.

Step 1: the user interface. Step 2a: the study area is checked against the pilot counties and clipped to them.
"Run screening" still shows clearly labelled example results; Earth Engine analysis is added step by step.

Run:  streamlit run app.py
"""
import json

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


def geom_key(a: dict) -> str | None:
    g = a.get("geometry")
    return json.dumps(g["geometry"], sort_keys=True) if g else None


# Live objects need Earth Engine, NMD-derived objects and a checked study area (drawn or box)
live_possible = (EE["ok"] and objects["source"] == "Derive from NMD wetland" and geom_key(area) is not None
                 and area.get("county_check", {}).get("status") in ("inside", "clipped"))

if run:
    st.session_state[f"{P}has_results"] = True
    st.session_state[f"{P}run_area"] = area
    st.session_state[f"{P}run_periods"] = periods
    st.session_state[f"{P}run_objects"] = objects
    if live_possible:
        with st.spinner("Finding mire objects in NMD2023 (Earth Engine)…"):
            real = wcso_ee.derive_objects(area["pilot"], geom_key(area), float(objects["min_ha"]),
                                          int(objects["max_n"]))
        st.session_state[f"{P}real"] = {**real, "geom_key": geom_key(area),
                                         "settings": (objects["min_ha"], objects["max_n"])}
    else:
        st.session_state.pop(f"{P}real", None)
    st.rerun()

has_results = st.session_state.get(f"{P}has_results", False)
real = st.session_state.get(f"{P}real")
stale = bool(real) and (real["geom_key"] != geom_key(area)
                        or real["settings"] != (objects["min_ha"], objects["max_n"]))
live = bool(real) and not stale and "geojson" in real

# Map view: follow the chosen pilot, demo site or drawn area
if area["kind"] == "Demo site" and st.session_state.get(f"{P}demo") in DEMO_SITES:
    d = DEMO_SITES[st.session_state[f"{P}demo"]]
    center, zoom = d["center"], d["zoom"]
elif has_results and not real:
    center, zoom = DEMO_SITES["Store Mosse (Jönköping)"]["center"], 12
else:
    center, zoom = PILOTS[area["pilot"]]["center"], PILOTS[area["pilot"]]["zoom"]

with right:
    if real and stale:
        st.info("The study area or object settings changed since the last run. Press **▶ Run screening** again.")
    elif real and "error" in real:
        st.error(f"Finding mire objects failed: {real['error']}")
    elif live:
        results.live_kpis(real)
        results.live_run_line(st.session_state.get(f"{P}run_area", area),
                              st.session_state.get(f"{P}run_objects", objects), real)
        if not real["geojson"]["features"]:
            st.warning("No NMD2023 open-wetland patch in this area reaches the minimum size. "
                       "Lower the minimum size in step 2 or choose another area.")
    elif has_results:
        df = ranked_objects()
        results.kpi_row(df)
        results.run_line(st.session_state.get(f"{P}run_area", area), st.session_state.get(f"{P}run_periods", periods))
    else:
        results.empty_state()

    mc, lc = st.columns([5, 1])
    with mc:
        drawn_mode = area["kind"] == "Draw on map"
        clipped = area.get("geometry") if area.get("county_check", {}).get("status") == "clipped" else None
        if drawn_mode:
            map_aoi, map_clipped = aoi, clipped
        else:   # bounding box: show the part that is analysed
            map_aoi, map_clipped = area.get("geometry"), None
        render_map(center, zoom, show_results=has_results and not real, selected_pilot=area["pilot"],
                   aoi=map_aoi, aoi_clipped=map_clipped, objects=real["geojson"] if live else None, key=MAP_KEY)
    with lc:
        if live:
            st.markdown('<div class="legend"><b>Mire objects</b><div><span class="sw" style="background:#38d9c0">'
                        '</span>NMD2023 wetland patch</div></div>', unsafe_allow_html=True)
            st.caption("Priority colours appear after the change analysis (next step).")
        else:
            priority_legend()
        st.caption("Dashed white line: your study area. Solid white: the part kept inside the pilot county. "
                   "Dashed green outline: Norrbotten preview.")

    if live:
        results.live_tabs(real)
    elif has_results and not real:
        results.tabs(df)
