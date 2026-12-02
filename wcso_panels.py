"""Left-column input panels (steps 1–5)."""
from __future__ import annotations

import json

import streamlit as st

from wcso_config import (ANALYSIS_YEARS, DEFAULT_MAX_WETLANDS, DEFAULT_MIN_HA, DEFAULT_THRESHOLDS, DEMO_SITES,
                         END_YEARS, HANSEN_LAST_YEAR, MAX_AOI_KM2, MAX_UPLOAD_MB, MIN_AOI_KM2, PILOTS, START_YEARS)
from wcso_aoi import check_bbox, check_feature, check_geometry, describe, pilot_counties_tm
from wcso_io import CRS_CHOICES, file_key, read_vector, union_geometry
from wcso_map_view import drawn_centroid
from wcso_styles import step

P = "wcso_"
AREA_OPTIONS = ["Draw on map", "Natura 2000 site", "Uploaded extent", "Demo site"]
AREA_LABELS = {"Uploaded extent": "Upload study area"}          # internal value -> what the button says
PILOT_LABELS = {"Jönköping": "Jönköping", "Dalarna": "Dalarna", "Norrbotten": "Norrbotten"}


def size_check(area_km2: float) -> tuple[bool, str]:
    """Study-area size rule shared by every option."""
    if area_km2 > MAX_AOI_KM2:
        return False, f'<span style="color:#b03a2e;font-weight:600">✗ {area_km2:,.0f} km² is above the {MAX_AOI_KM2} km² limit; use a smaller area</span>'
    if area_km2 < MIN_AOI_KM2:
        return False, f'<span style="color:#b03a2e;font-weight:600">✗ Below the {MIN_AOI_KM2} km² minimum</span>'
    return True, f'<span class="ok-text">✓ Within the {MIN_AOI_KM2}–{MAX_AOI_KM2} km² size range</span>'


_MSG_COLOR = {"ok": "#1f6b3f", "warn": "#7a4b00", "bad": "#b03a2e"}


def county_line(res: dict) -> str:
    css, msg = describe(res)
    return f'<span style="color:{_MSG_COLOR[css]};font-weight:600">{msg}</span>'


def area_ready(res: dict) -> tuple[bool, str]:
    """County check first, then the size rule on the part that will be analysed."""
    if res["status"] in ("outside", "too_small"):
        return False, ""
    return size_check(res["clipped_km2"])


def nmd_check(res: dict, size_ok: bool, ee_ok: bool) -> tuple[str, dict | None]:
    """Live NMD2023 open-wetland count in the (clipped) study area. Returns (html line, result)."""
    if not size_ok or res.get("status") not in ("inside", "clipped") or not res.get("clipped_geojson"):
        return "", None
    if not ee_ok:
        return '<span style="color:#52615a">NMD wetland check: Earth Engine not connected</span>', None
    from wcso_ee import wetland_in_area
    with st.spinner("Counting NMD2023 open wetland in the study area…"):
        nmd = wetland_in_area(res["county"], json.dumps(res["clipped_geojson"]["geometry"], sort_keys=True))
    if "error" in nmd:
        return f'<span style="color:#7a4b00">⚠ NMD wetland check failed: {nmd["error"]}</span>', nmd
    ha = nmd["wetland_ha"]
    if ha <= 0:
        return ('<span style="color:#7a4b00;font-weight:600">⚠ No NMD2023 open wetland found. Either there is none '
                'here, or the area lies outside the mapped extent (mostly the mountains).</span>'), nmd
    share = ha / (res["clipped_km2"] * 100) if res["clipped_km2"] else 0
    return (f'<span class="ok-text">✓ NMD2023 open wetland: {ha:,.0f} ha ({share:.1%} of the area)</span>'
            f' <span style="color:#52615a">· {nmd["seconds"]:.1f} s</span>'), nmd


def _demo_defaults():
    """Choosing a demo site sets the objects to NMD wetland, so one press of Run gives a live result."""
    st.session_state[f"{P}obj_src"] = "Derive from NMD wetland"


def _area_kind_changed():
    if st.session_state.get(f"{P}area_kind") == "Demo site":
        _demo_defaults()


def zone_for_lat(lat: float) -> str:
    if lat < 60:
        return "south"
    if lat < 65:
        return "central"
    return "north"


# ------------------------------------------------------------------ step 1
def show_area(out: dict, res: dict, title: str, ee_ok: bool, extra: list | None = None) -> bool:
    """Info box for a checked study area (county, size, NMD wetland) and fill `out`. Returns ready."""
    ok, size_status = area_ready(res)
    lines = [f"<b>{title}</b>", *(extra or []), county_line(res)]
    if size_status:
        lines.append(size_status)
    nmd_html, nmd = nmd_check(res, ok, ee_ok)
    if nmd_html:
        lines.append(nmd_html)
    st.markdown(f'<div class="infobox">{"<br>".join(lines)}</div>', unsafe_allow_html=True)
    out.update(county_check=res, geometry=res["clipped_geojson"], nmd=nmd, ready=ok)
    if res["county"]:
        out["pilot"] = res["county"]
    return ok


@st.cache_data(show_spinner=False)
def county_geojson_wgs(county: str) -> str:
    """Pilot county outline (WGS84, lightly simplified) as a GeoJSON string, for Earth Engine filters."""
    from shapely.geometry import mapping
    from wcso_aoi import _TO_WGS, transform
    g, _ = pilot_counties_tm()[county]
    return json.dumps(mapping(transform(_TO_WGS, g.simplify(200))))


def study_area_panel(drawings: list | None, ee_ok: bool = False) -> dict:
    with st.container(border=True):
        header = st.empty()
        kind = st.segmented_control("Area type", AREA_OPTIONS, default="Draw on map", key=f"{P}area_kind",
                                    format_func=lambda o: AREA_LABELS.get(o, o), label_visibility="collapsed",
                                    on_change=_area_kind_changed) or "Draw on map"
        pilot_label = st.pills("Pilot domain", list(PILOT_LABELS.values()),
                               default=None if f"{P}pilot" in st.session_state else "Jönköping",
                               key=f"{P}pilot") or "Jönköping"
        pilot = next(k for k, v in PILOT_LABELS.items() if v == pilot_label)
        p = PILOTS[pilot]
        out = {"kind": kind, "pilot": pilot, "lat": p["center"][0], "label": pilot, "ready": True}

        if kind == "Draw on map":
            if drawings:
                feat = drawings[-1]
                res = check_feature(feat)
                lat, lon = drawn_centroid(feat)
                gtype = feat["geometry"]["type"].lower()
                ok, size_status = area_ready(res)
                lines = [f'<b>Drawn area: {res["drawn_km2"]:,.1f} km² · {gtype}</b>',
                         f'Centre {lat:.2f}°N, {lon:.2f}°E', county_line(res)]
                if size_status:
                    lines.append(size_status)
                nmd_html, nmd = nmd_check(res, ok, ee_ok)
                if nmd_html:
                    lines.append(nmd_html)
                st.markdown(f'<div class="infobox">{"<br>".join(lines)}</div>', unsafe_allow_html=True)
                out["nmd"] = nmd
                label = (f"Drawn area {res['clipped_km2']:,.1f} km²"
                         + (" (clipped)" if res["status"] == "clipped" else ""))
                out.update(lat=lat, label=label, ready=ok, county_check=res, geometry=res["clipped_geojson"])
                if res["county"]:
                    out["pilot"] = res["county"]
                if st.button("Clear drawn area", key=f"{P}clear_aoi"):
                    st.session_state.pop(f"{P}aoi", None)
                    st.session_state.pop("wcso_map", None)
                    st.rerun()
            else:
                st.markdown('<div class="infobox">Use the <b>polygon</b> or <b>rectangle</b> tool on the map '
                            f'to draw inside a pilot county (Jönköping, Dalarna or Norrbotten). Parts outside the county are '
                            f'clipped off. Size {MIN_AOI_KM2}–{MAX_AOI_KM2} km².</div>', unsafe_allow_html=True)
                out["ready"] = False
        elif kind == "Natura 2000 site":
            out["ready"] = False
            if not ee_ok:
                st.info("Natura 2000 sites are read from Earth Engine, which is not connected.")
            else:
                from wcso_ee import natura_geometry, natura_layers, natura_sites
                layers = natura_layers()
                if not any(v.get("ok") for v in layers.values()):
                    st.warning("No Natura 2000 layer could be read. Expected Earth Engine assets: "
                               + ", ".join(f"`{a_.split('/')[-1]}`" for a_ in layers) + ".")
                else:
                    try:
                        with st.spinner(f"Listing Natura 2000 sites in {pilot} and measuring their open wetland "
                                        "(first time per county: up to a minute)…"):
                            all_sites = natura_sites(pilot, county_geojson_wgs(pilot))
                    except Exception as exc:
                        from wcso_ee import explain_error
                        st.error(f"The Natura 2000 sites could not be listed. {explain_error(exc)}")
                        all_sites = []
                    min_share = st.slider("Only sites with at least this much NMD open wetland", 0, 80, 10, 5,
                                          format="%d%%", key=f"{P}n2k_wet") / 100
                    usable = [t for t in all_sites if MIN_AOI_KM2 <= t[6] <= MAX_AOI_KM2]
                    small = sum(1 for t in all_sites if t[6] < MIN_AOI_KM2)
                    large = sum(1 for t in all_sites if t[6] > MAX_AOI_KM2)
                    sites = [t for t in usable if t[5] >= min_share]
                    q = st.text_input("Filter site names", key=f"{P}n2k_q", placeholder="e.g. mosse")
                    shown = [t for t in sites if q.lower() in t[0].lower()] if q else sites
                    if not shown:
                        st.caption(f"No wetland site matches “{q}”: {len(sites)} of {len(all_sites)} sites in "
                                   f"{pilot} have at least {min_share:.0%} open wetland.")
                    else:
                        labels = [t[0] for t in shown]
                        pick = st.selectbox(f"Wetland site in {pilot} ({len(shown)} of {len(all_sites)} sites)",
                                            labels, key=f"{P}n2k")
                        _, kind_, code, asset_, wet_ha, share, _km2 = shown[labels.index(pick)]
                        try:
                            with st.spinner("Reading the site boundary…"):
                                geom = natura_geometry(asset_, code)
                        except Exception as exc:
                            from wcso_ee import explain_error
                            st.error(f"The boundary of {pick.split(' · ')[0]} could not be read. "
                                     f"{explain_error(exc)}")
                            geom = None
                    if shown and geom:
                        from shapely.geometry import shape
                        res = check_geometry(shape(geom))
                        show_area(out, res, f"{pick.split(' · ')[0]}: {res['drawn_km2']:,.1f} km²", ee_ok,
                                  [f"Natura 2000 {kind_}" + (f" · {code}" if code.upper().startswith("SE") else "")
                                   + f" · {wet_ha:,.0f} ha open wetland ({share:.0%} of the site)"])
                        out["label"] = f"Natura 2000: {pick.split(' · ')[0]}"
                        out["site_geojson"] = {"type": "Feature", "properties": {}, "geometry": geom}
                    if small or large:
                        st.caption(f"Not listed: {small} site{'s' if small != 1 else ''} with less than "
                                   f"{MIN_AOI_KM2} km² inside {pilot} (mostly in a neighbouring county, or very "
                                   f"small)" + (f", {large} larger than {MAX_AOI_KM2} km² (draw a part of it "
                                                f"instead)" if large else "") + ".")
                    missing = [k for k, v in layers.items() if not v.get("ok")]
                    if missing:
                        st.caption("Not loaded: " + "; ".join(f"{k.split('/')[-1]} ({layers[k]['reason']})"
                                                               for k in missing))
        elif kind == "Uploaded extent":
            out["ready"] = False
            f = st.file_uploader("Your study area: one or more polygons as GeoJSON, GeoPackage or zipped shapefile",
                                 type=["geojson", "json", "gpkg", "zip"], key=f"{P}extent_file")
            crs_label = st.selectbox("Coordinate system", list(CRS_CHOICES), key=f"{P}extent_crs")
            if f is not None:
                data = f.getvalue()
                if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
                    st.error(f"{f.name} is larger than {MAX_UPLOAD_MB} MB.")
                else:
                    r = read_vector(data, f.name, CRS_CHOICES[crs_label])
                    if "error" in r:
                        st.error(r["error"])
                    else:
                        geom = union_geometry(r["geojson"])
                        res = check_geometry(geom)
                        show_area(out, res, f"{f.name}: {res['drawn_km2']:,.1f} km²", ee_ok,
                                  [f"{r['n']} polygon{'s' if r['n'] != 1 else ''} merged · CRS {r['crs']}"])
                        out["label"] = f"Uploaded study area {f.name}"
                        out["site_geojson"] = {"type": "Feature", "properties": {},
                                               "geometry": json.loads(json.dumps(geom.__geo_interface__))}
            else:
                st.caption(f"All polygons in the file are merged into one study area (size "
                           f"{MIN_AOI_KM2}–{MAX_AOI_KM2} km², clipped to the pilot county).")
        else:
            # One demo per pilot county: the Pilot domain buttons above choose it
            site = next((k for k, v in DEMO_SITES.items() if v["pilot"] == pilot), next(iter(DEMO_SITES)))
            st.session_state[f"{P}demo"] = site          # read by app.py for the map view
            d = DEMO_SITES[site]
            st.caption(f"Demo site for {pilot}. Choose another county above for its demo.")
            geom = None
            if ee_ok and d.get("natura"):
                try:
                    from wcso_ee import natura_site_by_name
                    with st.spinner("Reading the Natura 2000 boundary…"):
                        geom = natura_site_by_name(*d["natura"])
                except Exception:
                    geom = None
            if geom:
                from shapely.geometry import shape
                res = check_geometry(shape(geom))
                show_area(out, res, f"{site}: {res['drawn_km2']:,.1f} km²", ee_ok,
                          [d["note"], f"Boundary: Natura 2000 {d['natura'][0]} “{d['natura'][1]}” (Naturvårdsverket)"])
                out["site_geojson"] = {"type": "Feature", "properties": {}, "geometry": geom}
            else:
                res = check_bbox(*d["bbox"])
                show_area(out, res, f"{site}: {res['drawn_km2']:,.1f} km²", ee_ok,
                          [d["note"], "Box around the site (Natura 2000 boundary not available)"])
            out.update(lat=d["center"][0], label=site)
            if ee_ok and st.session_state.get(f"{P}obj_src") == "Derive from NMD wetland" and out["ready"]:
                st.caption("Wetlands come from the national wetland map: press **▶ Run screening** for a result.")
        with header:
            step(1, "Study area", "ready" if out["ready"] else "wait")
    return out


# ------------------------------------------------------------------ step 2
OBJ_OPTIONS = ["Derive from NMD wetland", "Upload polygons"]        # internal values, used across the app
OBJ_LABELS = {"Derive from NMD wetland": "National wetland map", "Upload polygons": "Upload my wetlands"}


def objects_panel(area_kind: str, nmd: dict | None = None, ee_ok: bool = False) -> dict:
    with st.container(border=True):
        header = st.empty()
        if st.session_state.get(f"{P}obj_src") not in (None, *OBJ_OPTIONS):
            st.session_state[f"{P}obj_src"] = OBJ_OPTIONS[0]      # e.g. a retired option kept in the session
        src = st.segmented_control("Wetland source", OBJ_OPTIONS,
                                   default=None if f"{P}obj_src" in st.session_state else OBJ_OPTIONS[0],
                                   format_func=OBJ_LABELS.get, key=f"{P}obj_src",
                                   label_visibility="collapsed") or OBJ_OPTIONS[0]
        ready, extra = False, {}
        if src == "Upload polygons":
            st.caption("Upload wetland outlines you already have, such as a wetland inventory (VMI) or field "
                       f"survey, as GeoJSON, GeoPackage or zipped shapefile (up to {MAX_UPLOAD_MB} MB). Each "
                       "outline is checked as one wetland.")
            f = st.file_uploader("Your wetland outlines", type=["geojson", "json", "gpkg", "zip"],
                                 key=f"{P}upload", label_visibility="collapsed")
            crs_label = st.selectbox("Coordinate system", list(CRS_CHOICES), key=f"{P}crs")
            if f is not None:
                data = f.getvalue()
                if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
                    st.error(f"{f.name} is {len(data) / 1024 / 1024:.0f} MB. The limit is {MAX_UPLOAD_MB} MB; "
                             "simplify or clip the outlines first.")
                else:
                    r = read_vector(data, f.name, CRS_CHOICES[crs_label])
                    if "error" in r:
                        st.error(r["error"])
                    else:
                        st.markdown(f'<div class="infobox"><b>{f.name}</b>: {r["n"]:,} outlines · CRS {r["crs"]}<br>'
                                    'Each outline is checked as one wetland, cut to the study area. Its main '
                                    'vegetation type is added from the national wetland map.</div>',
                                    unsafe_allow_html=True)
                        ready = True
                        extra = {"features": r["geojson"], "key": f"upload:{file_key(data)}:{f.name}"}
        else:
            st.caption("Uses Sweden's national land-cover map (NMD2023) to find the wetlands in your area. Each "
                       "patch of one wetland vegetation type becomes one wetland.")
            ready = True
            extra = {"key": "nmd"}
        for k, d in ((f"{P}minha", DEFAULT_MIN_HA), (f"{P}maxn", DEFAULT_MAX_WETLANDS)):
            if k in st.session_state and not isinstance(st.session_state[k], int):
                st.session_state[k] = int(round(st.session_state[k] or d))   # older sessions held decimals
        min_ha = int(st.session_state.get(f"{P}minha", DEFAULT_MIN_HA))
        max_n = int(st.session_state.get(f"{P}maxn", DEFAULT_MAX_WETLANDS))
        st.markdown(f"Wetlands (mires) of **{min_ha} ha or more** are checked, up to the **{max_n:,} largest** "
                    "in your area.")
        with st.expander("Advanced settings"):
            c1, c2 = st.columns(2)
            min_ha = int(c1.number_input("Smallest size (ha)", min_value=1, max_value=500, value=DEFAULT_MIN_HA,
                                         step=1, key=f"{P}minha"))
            max_n = int(c2.number_input("Most wetlands", min_value=10, max_value=1000, value=DEFAULT_MAX_WETLANDS,
                                        step=10, key=f"{P}maxn"))
        with header:
            step(2, "Wetlands (mires)", "ready" if ready else "wait")
    return {"source": src, "ready": ready, "min_ha": min_ha, "max_n": max_n, **extra}


# ------------------------------------------------------------------ step 3
SEASON_MONTHS = [7, 8]          # July and August every year: full vegetation, no snow, before autumn colours


def periods_panel(lat: float) -> dict:
    zone = zone_for_lat(lat)
    with st.container(border=True):
        step(3, "Years and season", "ready")
        st.markdown(
            f'<div class="infobox"><b>Years checked:</b> every summer from {ANALYSIS_YEARS[0]} to '
            f'{ANALYSIS_YEARS[-1]}, using July and August images<br>'
            '<b>How change is judged:</b> a wetland is flagged only when the change is steady across the years, '
            'not because of one unusual summer<br>'
            f'<b>Forest clearing data:</b> available up to {HANSEN_LAST_YEAR}</div>', unsafe_allow_html=True)
        edge = st.slider("Edge ring for clear-cuts (m)", 30, 300, 100, 10, key=f"{P}edge",
                         help="Forest clearing is looked for in a ring of this width around each wetland.")
        s1 = st.checkbox("Sentinel-1 wetness (VV) as supporting evidence", True, key=f"{P}s1",
                         help="Radar sees through cloud; it confirms drying seen in the optical images.")
    return {"years": ANALYSIS_YEARS, "base": START_YEARS, "recent": END_YEARS, "months": SEASON_MONTHS,
            "zone": zone, "edge_m": edge, "s1": s1, "ready": True}


# ------------------------------------------------------------------ step 4
def thresholds_panel() -> dict:
    d = DEFAULT_THRESHOLDS
    with st.container(border=True):
        step(4, "Change thresholds", "ready")
        st.caption("ΔNDVI ≥ 0.05 · ΔNDMI ≤ −0.05 · edge loss ≥ 5% · converted ≥ 2% · |Δwater| ≥ 0.05. "
                   "A flag needs the 2019–2026 trend and the start-to-end change to agree.")
        with st.expander("Adjust thresholds"):
            c1, c2 = st.columns(2)
            th = {
                "dndvi_min": c1.number_input("ΔNDVI ≥", value=d["dndvi_min"], step=0.01, format="%.3f", key=f"{P}t1"),
                "dtrees_min": c2.number_input("ΔDW trees ≥", value=d["dtrees_min"], step=0.01, format="%.2f", key=f"{P}t2"),
                "ndvi_slope_min": c1.number_input("NDVI slope ≥ /yr", value=d["ndvi_slope_min"], step=0.001, format="%.3f", key=f"{P}t3"),
                "dndmi_max": c2.number_input("ΔNDMI ≤", value=d["dndmi_max"], step=0.01, format="%.3f", key=f"{P}t4"),
                "ndmi_slope_max": c1.number_input("NDMI slope ≤ /yr", value=d["ndmi_slope_max"], step=0.001,
                                                  format="%.3f", key=f"{P}t10"),
                "dvv_max": c2.number_input("ΔVV ≤ (dB)", value=d["dvv_max"], step=0.1, format="%.1f", key=f"{P}t5"),
                "edge_loss_min": c1.number_input("Edge loss ≥", value=d["edge_loss_min"], step=0.01, format="%.2f", key=f"{P}t6"),
                "conv_min": c2.number_input("Converted ≥", value=d["conv_min"], step=0.01, format="%.2f", key=f"{P}t7"),
                "dwater_abs_min": c1.number_input("|ΔWater| ≥", value=d["dwater_abs_min"], step=0.01, format="%.2f", key=f"{P}t8"),
                "min_years": int(c1.number_input("Min. usable summers (of 8)", min_value=3, max_value=8,
                                                 value=d["min_years"], step=1, key=f"{P}t9")),
            }
            st.caption("Weights: conversion 3; encroachment, drying, edge clear-cut 2; water change 1. "
                       "High ≥ 4 · Medium 2–3 · Low 1.")
    return th


# ------------------------------------------------------------------ step 5
def run_panel(ready: bool, ee_ok: bool = True) -> tuple[bool, bool]:
    with st.container(border=True):
        step(5, "Run", "ready" if ready and ee_ok else "wait")
        c1, c2 = st.columns([2, 1])
        run = c1.button("▶ Run screening", type="primary", width="stretch", disabled=not (ready and ee_ok),
                        key=f"{P}run")
        reset = c2.button("Reset", width="stretch", key=f"{P}reset")
        real = st.session_state.get(f"{P}real")
        if real and "series" in (real.get("change") or {}):
            st.caption("✓ Results shown on the right. Changes to the thresholds in step 4 apply at once.")
        elif real and "geojson" in real:
            st.caption("✓ Wetlands found.")
        elif not ee_ok:
            st.caption("Screening needs Earth Engine, which is not connected (see the top right).")
        elif not ready:
            st.caption("Complete the steps marked Needed.")
    return run, reset
