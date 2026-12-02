"""Right-column results: KPI cards, run line, result tabs and the vegetation-type summary."""
from __future__ import annotations

import json

import altair as alt
import pandas as pd
import streamlit as st

from wcso_config import MONTHS, NMD_WETLAND_NAMES, PRIORITY_COLORS, PRIORITY_ORDER, nmd_color
from wcso_styles import kpi

METHOD_MD = """
**What WCSO does.** It screens open wetlands (mires) for change over eight summers, 2019–2026, and ranks each
wetland High, Medium, Low or None for follow-up by aerial-photo interpretation and fieldwork. A flag is a reason to
look, not a condition class.

**Wetlands.** By default, NMD2023 open-wetland pixels (codes 200 and 211–228) in the study area are joined in Earth
Engine into connected patches of *one* vegetation type (8-connected, 10 m, SWEREF 99 TM). Wetlands smaller than
10 ha are left out by default, and up to the 250 largest are checked (both adjustable under Advanced settings in
step 2). Your own wetland outlines, such as VMI polygons, are cut to the study area and given their main NMD type and
NMD wetland share.

**Yearly values.** For each summer, July and August every year:
- *Sentinel-2 L2A*, masked with Cloud Score+ (cs_cdf ≥ 0.60) and the scene classification's snow and shadow
  classes: median NDVI and NDMI. A summer is usable when the wetland averages at least 2 clear observations.
- *Dynamic World*: mean probability of trees; of trees + crops + built ("converted"); and of water.
- *Sentinel-1* IW VV backscatter (dB), as support for drying.
- *Hansen Global Forest Change v1.13*: share of a ring round the wetland (width set in step 3) cleared 2019–2025.

Values are means over each wetland at 20 m, requested from Earth Engine in four calls side by side.

**Change and flags.** Each variable gets a Sen's slope across the years and the change from 2019–20 to 2025–26.
A flag needs both to agree: the change passes the threshold T and the slope passes T/7 in the same direction, so a
single odd summer cannot raise a flag. Thresholds are set in step 4 and apply at once, without a new run.

| Flag | Weight | Raised when (default thresholds) |
|---|---|---|
| Conversion | 3 | Converted share up by ≥ 0.02 |
| Encroachment | 2 | NDVI up by ≥ 0.05 with a slope ≥ 0.008 a year, or tree probability up by ≥ 0.10 |
| Drying | 2 | NDMI down by ≥ 0.05 with a slope ≤ −0.008 a year; "optical + radar" when VV also falls ≥ 1 dB (VV alone never flags) |
| Edge clear-cut | 2 | ≥ 5% of the ring cleared |
| Open-water change | 1 | Water probability changed by ≥ 0.05, either way |

Score = the sum of the weights: **High** ≥ 4 · **Medium** 2–3 · **Low** 1 · **None** 0. Fewer than 5 usable
Sentinel-2 summers and no flag → *Check data*. Conversion, water and edge flags still count with few clear summers.

**Coverage.** Three pilot counties, one per season zone: Jönköping (south), Dalarna (central) and Norrbotten
(north). All three use the same thresholds. A study area is 1–500 km² and is clipped to the pilot county. Above the mountain boundary NMD2023 has no vegetation
types, so there are no objects.

**Limitations.** The thresholds are starting values until calibration against aerial imagery, in all three
counties. Wet aapa mires in Norrbotten vary naturally from year to year; requiring trend and change to agree guards
against single wet or dry summers. NMD sometimes maps
raised bogs as open land; upload VMI polygons there. The NMD2023 vegetation types have a published accuracy check
only in one tile in south-east Sweden. Hansen loss is 30 m and runs to 2025. NDVI and NDMI also respond to wetness
and phenology, which the trend-and-change rule reduces but does not remove.

**Data and licences**

| Data | Producer | Licence |
|---|---|---|
| NMD2023 v2.1 (open-wetland vegetation types by Brockmann Geomatics) | Naturvårdsverket | CC0 |
| Natura 2000 sites (SCI, SPA) | Naturvårdsverket | CC0 |
| County boundaries, *Digitala gränser* | Statistics Sweden (SCB) | CC0 |
| Sentinel-1 GRD, Sentinel-2 L2A | Copernicus (EU, ESA) | Free and open |
| Cloud Score+ S2_HARMONIZED | Google | CC BY 4.0 |
| Dynamic World V1 | Google, with National Geographic Society and World Resources Institute | CC BY 4.0 |
| Global Forest Change 2000–2025 v1.13 | Hansen / UMD / Google / USGS / NASA | CC BY 4.0 |

*Contains modified Copernicus Sentinel data 2019–2026. Dynamic World: produced for the Dynamic World Project by
Google in partnership with National Geographic Society and World Resources Institute. Hansen, M. C. et al. 2013,
Science 342: 850–853.*
"""


def empty_state(ee_ok: bool = True):
    if ee_ok:
        st.markdown(
            '<div class="empty"><b>No results yet.</b> 1 · Choose a study area in step 1 (or draw one on the map) · '
            '2 · Choose where the wetlands come from · then <b>▶ Run screening</b>. '
            'A demo site gives a result with one press of Run.</div>', unsafe_allow_html=True)
    else:
        st.markdown(
            '<div class="empty"><b>Earth Engine is not connected, so screening cannot run.</b> All analysis runs '
            'live on Google Earth Engine (NMD2023, Sentinel-1/2, Dynamic World, Hansen forest loss), so results '
            'appear only once it is connected. The reason is shown under the badge at the top right.</div>',
            unsafe_allow_html=True)


def _priority_cell_style(v):
    c = PRIORITY_COLORS.get(v)
    if not c:
        return ""
    fg = "#17201b" if v in ("Medium", "Low") else "#ffffff"
    return f"background-color:{c};color:{fg};font-weight:600"


def no_objects_message(area: dict, objects: dict) -> str:
    """Why a run found no wetlands, and what to change."""
    min_ha = objects.get("min_ha", 0)
    if objects.get("source") == "Derive from NMD wetland":
        ha = (area.get("nmd") or {}).get("wetland_ha")
        if ha is not None and ha <= 0:
            return ("The national wetland map shows no open wetland in this study area, so there is nothing to check. "
                    "Choose an area with wetlands: a demo site or a Natura 2000 wetland site, for example.")
        have = f"NMD2023 maps {ha:,.0f} ha of open wetland here, but" if ha else "In this study area"
        return (f"{have} no single patch of one vegetation type reaches the minimum size of {min_ha:g} ha. "
                "Lower the smallest size under Advanced settings in step 2, or choose a larger or wetter area.")
    return (f"None of your polygons overlaps the study area by at least {min_ha:g} ha. Check that the polygons "
            "lie inside the study area (and their coordinate system), or lower the minimum size in step 2.")


# ------------------------------------------------------------------ live NMD objects and change analysis
LIVE_BADGE_OBJ = '<span class="pill pill-ok" style="margin-left:0">Live · wetlands</span> '
LIVE_BADGE_CHG = '<span class="pill pill-ok">Live · change 2019–2026</span> '

CHANGE_COLS = ["ΔNDVI", "ΔNDMI", "ΔConverted", "ΔWater", "Edge loss %", "ΔVV (dB)", "Usable summers",
               "NDVI trend /yr", "NDMI trend /yr"]
SOURCE_NAMES = {"s2": "Sentinel-2", "dw": "Dynamic World", "s1": "Sentinel-1", "edge": "Hansen forest loss"}


def live_frame(real: dict, thresholds: dict) -> pd.DataFrame:
    """Objects table, joined with the change analysis when it is there (thresholds are applied here, live)."""
    rows = [f["properties"] for f in real["geojson"].get("features", [])]
    user = bool(rows) and "wetland_share" in rows[0]
    cols = ["object", "area_ha", "type", "code"] + (["source_id", "wetland_share"] if user else [])
    df = pd.DataFrame(rows, columns=cols).rename(
        columns={"object": "Object", "area_ha": "Area (ha)", "type": "NMD type", "code": "NMD code",
                 "source_id": "Your id", "wetland_share": "NMD wetland %"})
    ch = real.get("change") or {}
    if "series" in ch and len(df):
        from wcso_change import analyse
        a = analyse(ch["series"], thresholds, ch.get("edge"))
        if len(a):
            df = df.merge(a, on="Object", how="left")
            order = {p: i for i, p in enumerate(PRIORITY_ORDER)}
            df["_o"] = df["Priority"].map(order)
            df = df.sort_values(["_o", "Score", "Area (ha)"], ascending=[True, False, False]).drop(columns="_o")
            return df
    for c in ("Priority", "Flags", "Evidence", *CHANGE_COLS):
        df[c] = "–"
    return df


def has_change(df: pd.DataFrame) -> bool:
    return "Score" in df.columns


def coloured_geojson(real: dict, df: pd.DataFrame) -> dict:
    """Copy of the objects GeoJSON with priority and flags added for map styling and tooltips."""
    info = df.set_index("Object")[["Priority", "Flags", "Evidence"]].to_dict("index") if len(df) else {}
    feats = []
    for f in real["geojson"].get("features", []):
        p = dict(f["properties"])
        i = info.get(p["object"], {})
        p["priority"] = i.get("Priority", "–")
        p["flags"] = i.get("Flags", "–")
        p["evidence"] = i.get("Evidence", "–")
        feats.append({**f, "properties": p})
    return {"type": "FeatureCollection", "features": feats}


def live_kpis(real: dict, df: pd.DataFrame):
    n = len(df)
    shown = f"{n}" + (f" of {real['n_found']}" if real["n_found"] > n else "")
    if has_change(df):
        counts = df["Priority"].value_counts()
        flagged = df.loc[df["Score"] > 0, "Area (ha)"].sum()
        cols = st.columns(5)
        with cols[0]:
            kpi("Wetlands", shown)
        with cols[1]:
            kpi("High", f"{counts.get('High', 0)}", PRIORITY_COLORS["High"])
        with cols[2]:
            kpi("Medium", f"{counts.get('Medium', 0)}", PRIORITY_COLORS["Medium"])
        with cols[3]:
            kpi("Low", f"{counts.get('Low', 0)}", PRIORITY_COLORS["Low"])
        with cols[4]:
            kpi("Area flagged", f"{flagged:,.0f} ha")
        return
    cols = st.columns(4)
    with cols[0]:
        kpi("Wetlands", shown)
    with cols[1]:
        kpi("Area of wetlands", f"{df['Area (ha)'].sum():,.0f} ha" if n else "0 ha")
    with cols[2]:
        kpi("Largest wetland", f"{df['Area (ha)'].max():,.0f} ha" if n else "–")
    with cols[3]:
        top = df.groupby("NMD type")["Area (ha)"].sum().sort_values(ascending=False)
        kpi("Largest type by area", top.index[0] if len(top) else "–")


def live_run_line(area: dict, objects: dict, periods: dict, real: dict, df: pd.DataFrame):
    months = ", ".join(MONTHS[m] for m in periods["months"])
    ch = real.get("change") or {}
    secs = ch.get("seconds") if isinstance(ch.get("seconds"), dict) else {}
    timing = f"wetlands found in {real['seconds']:.1f} s"
    if secs:
        short = {"s2": "S2", "dw": "DW", "edge": "Hansen", "s1": "S1"}
        parts = " / ".join(f"{short[k]} {secs[k]:.0f}" for k in ("s2", "dw", "edge", "s1") if k in secs)
        timing += f" · indicators {secs.get('total', 0):.0f} s side by side ({parts} s)"
    wall = real.get("wall_seconds")
    if wall is not None and wall < 2 and real.get("seconds", 0) + secs.get("total", 0) > 3:
        timing = f"from cache in {wall:.1f} s (computed earlier: {timing})"
    sources = [SOURCE_NAMES[k] for k in ("s2", "dw", "edge", "s1") if k in secs]
    extra = f" · ring {ch.get('ring_m', periods.get('edge_m', 100))} m" if "edge" in secs else ""
    badges = LIVE_BADGE_OBJ + (LIVE_BADGE_CHG if has_change(df) else "")
    badges += "".join(f'<span class="pill pill-ok">{n}</span> ' for n in sources)
    src = {"Derive from NMD wetland": "national wetland map", "Upload polygons": "your wetlands",
           "Earth Engine asset": f"asset {objects.get('asset', '')}"}.get(objects.get("source"), "wetlands")
    st.markdown(
        f'<div class="runline">{area["label"]} · {area["pilot"]} · {src} ≥ {objects["min_ha"]:g} ha · '
        f'summers 2019–2026 ({months}) · trend + 2019–20 vs 2025–26{extra} · {timing}<br>{badges}</div>',
        unsafe_allow_html=True)
    for k, err in (ch.get("errors") or {}).items():
        st.warning(f"{SOURCE_NAMES.get(k, k)} could not be read, so its flag is left out of this run: {err}")


def _style_priority(df: pd.DataFrame):
    fmt = {"Area (ha)": "{:,.1f}", "NDVI trend /yr": "{:+.4f}", "ΔNDVI": "{:+.3f}", "NDMI trend /yr": "{:+.4f}",
           "ΔNDMI": "{:+.3f}", "ΔConverted": "{:+.3f}", "ΔWater": "{:+.3f}", "Edge loss %": "{:.1f}",
           "ΔVV (dB)": "{:+.2f}"}
    return (df.style.format({k: v for k, v in fmt.items() if k in df.columns}, na_rep="–")
            .map(_priority_cell_style, subset=["Priority"]))


def live_tabs(real: dict, df: pd.DataFrame):
    change = has_change(df)
    names = ["Ranked wetlands", "Change by vegetation type", "Wetland detail", "Method"] if change \
        else ["Wetlands", "Wetlands by vegetation type", "Method"]
    tabs_ = st.tabs(names)

    with tabs_[0]:
        cols = ["Object", "Priority", "Score", "Flags", "Evidence", "NMD type", "Area (ha)", "Your id",
                "NMD wetland %", *CHANGE_COLS] if change \
            else ["Object", "Area (ha)", "NMD type", "NMD code", "Your id", "NMD wetland %", "Priority", *CHANGE_COLS]
        view = df[[c for c in cols if c in df.columns]].rename(columns={"Object": "Wetland"})
        st.dataframe(_style_priority(view) if change else view, hide_index=True, width="stretch",
                     height=min(35 * (len(view) + 1) + 3, 460))
        if change:
            st.caption("A flag needs the 2019–2026 trend and the 2019–20 → 2025–26 change to agree. Conversion (3) "
                       "and Open water (1): Dynamic World. Drying (2): NDMI, with Sentinel-1 VV as support. "
                       "Encroachment (2): NDVI or Dynamic World trees. Edge clear-cut (2): Hansen loss 2019–2025 in "
                       "the ring. Score ≥ 4 High, 2–3 Medium, 1 Low. Thresholds in step 4 apply at once.")
        else:
            st.caption("Change columns and priority are filled by the 2019–2026 Sentinel-2 analysis.")
        c1, c2 = st.columns(2)
        c1.download_button("⬇ Wetlands (GeoJSON)", json.dumps(coloured_geojson(real, df)), "wcso_wetlands.geojson",
                           "application/geo+json", width="stretch")
        c2.download_button("⬇ Table (CSV)", df.drop(columns=["flags"], errors="ignore").to_csv(index=False),
                           "wcso_wetlands.csv", "text/csv", width="stretch")

    with tabs_[1]:
        if len(df):
            _by_type(df, change)

    if change:
        with tabs_[2]:
            _object_detail(real, df)

    with tabs_[-1]:
        st.markdown(METHOD_MD)


def _by_type(df: pd.DataFrame, change: bool):
    g = df.groupby(["NMD code", "NMD type"])
    out = g["Area (ha)"].agg(["count", "sum"]).rename(columns={"count": "Wetlands", "sum": "Area (ha)"})
    if change:
        w = df.assign(_w=df["Area (ha)"])
        for col in ("ΔNDVI", "ΔNDMI"):
            ok = w[w[col].notna()]
            out[f"Mean {col}"] = ok.groupby(["NMD code", "NMD type"]).apply(
                lambda x: (x[col] * x["_w"]).sum() / x["_w"].sum() if x["_w"].sum() else None, include_groups=False)
        for flag, label in (("conversion", "Conversion"), ("encroachment", "Encroachment"), ("drying", "Drying"),
                            ("edge", "Edge clear-cut"), ("water", "Open water")):
            fl = df[df["flags"].apply(lambda v: isinstance(v, list) and flag in v)]
            out[f"{label} (% area)"] = (fl.groupby(["NMD code", "NMD type"])["Area (ha)"].sum()
                                        / out["Area (ha)"] * 100).fillna(0)
    out = out.reset_index().sort_values("Area (ha)", ascending=False)
    fmt = {"Area (ha)": "{:,.0f}", "Mean ΔNDVI": "{:+.3f}", "Mean ΔNDMI": "{:+.3f}",
           "Encroachment (% area)": "{:.0f}%", "Drying (% area)": "{:.0f}%", "Conversion (% area)": "{:.0f}%",
           "Edge clear-cut (% area)": "{:.0f}%", "Open water (% area)": "{:.0f}%"}
    st.dataframe(out.style.format({k: v for k, v in fmt.items() if k in out.columns}, na_rep="–"),
                 hide_index=True, width="stretch")
    out["color"] = out["NMD code"].map(nmd_color)
    if change and out["Mean ΔNDVI"].notna().any():
        chart = alt.Chart(out).mark_bar().encode(
            x=alt.X("Mean ΔNDVI:Q", title="Area-weighted mean ΔNDVI, 2019–20 → 2025–26"),
            y=alt.Y("NMD type:N", sort="-x", axis=alt.Axis(labelLimit=260)),
            color=alt.Color("color:N", scale=None),
            tooltip=["NMD type", "Wetlands", alt.Tooltip("Mean ΔNDVI:Q", format="+.3f"),
                     alt.Tooltip("Mean ΔNDMI:Q", format="+.3f")])
        st.altair_chart(chart, width="stretch")
        st.caption("Positive ΔNDVI = greener / more vegetation (possible encroachment); "
                   "negative ΔNDMI = drier. Means are weighted by wetland area.")
    else:
        chart = alt.Chart(out).mark_bar().encode(
            x=alt.X("Area (ha):Q"), y=alt.Y("NMD type:N", sort="-x", axis=alt.Axis(labelLimit=260)),
            color=alt.Color("color:N", scale=None),
            tooltip=["NMD type", "Wetlands", alt.Tooltip("Area (ha):Q", format=",.0f")])
        st.altair_chart(chart, width="stretch")
        st.caption("Each wetland is a patch of one NMD vegetation type.")


def _object_detail(real: dict, df: pd.DataFrame):
    from wcso_change import series_frame
    labels = {int(r["Object"]): f"#{int(r['Object'])} · {r['Priority']} · {r['NMD type']} · {r['Area (ha)']:,.0f} ha"
              for _, r in df.iterrows()}
    obj = st.selectbox("Wetland", list(labels), format_func=labels.get, key="wcso_detail_obj")
    row = df[df["Object"] == obj].iloc[0]
    st.caption(f"Flags: {row['Flags']} · usable summers: {row['Usable summers']} of 8")
    st.caption(f"Evidence: {row.get('Evidence', '–')}" + (
        f" · edge loss {row['Edge loss %']:.1f}% of the ring" if pd.notna(row.get("Edge loss %")) else ""))
    sf = series_frame(real["change"]["series"], obj)
    if sf.empty:
        st.info("No satellite values for this wetland.")
        return
    panels = [("Sentinel-2 summer median", ["NDVI", "NDMI"], ["#1f5c45", "#2e6fa8"]),
              ("Dynamic World summer share", ["Converted (DW)", "Trees (DW)", "Water (DW)"],
               ["#b03a2e", "#4f7f3a", "#2e86c1"]),
              ("Sentinel-1 VV backscatter (dB)", ["VV (dB)"], ["#6c5b7b"])]
    for title, keys, colors in panels:
        part = sf[sf["Index"].isin(keys)]
        if part.empty:
            continue
        base = alt.Chart(part).encode(x=alt.X("Year:O", title=None, axis=alt.Axis(labelAngle=0)), color=alt.Color(
            "Index:N", scale=alt.Scale(domain=keys, range=colors), legend=alt.Legend(orient="right", title=None)))
        line = base.mark_line().encode(y=alt.Y("Value:Q", title=None, scale=alt.Scale(zero=False)))
        pts = base.mark_point(filled=True, size=60).encode(
            y="Value:Q", opacity=alt.condition("datum.Usable", alt.value(1), alt.value(0.3)),
            tooltip=["Year", "Index", alt.Tooltip("Value:Q", format=".3f")])
        st.altair_chart((line + pts).properties(height=230, title=title), width="stretch")
    st.caption("Faded points: summers with too few clear Sentinel-2 observations (left out of the NDVI/NDMI trend).")


def type_legend(fc: dict):
    """Map legend: the NMD types present in the result, with colour and total area."""
    totals = {}
    for f in fc.get("features", []):
        p = f["properties"]
        totals[p["code"]] = totals.get(p["code"], 0) + p["area_ha"]
    rows = []
    for code, ha in sorted(totals.items(), key=lambda kv: -kv[1]):
        col = nmd_color(code)
        name = NMD_WETLAND_NAMES.get(code, (str(code), ""))[0]
        alpha = 0.45 if code > 220 else 1.0
        rows.append(f'<div class="lg-row"><span class="sw" style="background:{col};opacity:{alpha}"></span>'
                    f'<span>{name}<br><span class="lg-ha">{code} · {ha:,.0f} ha</span></span></div>')
    st.markdown('<div class="legend"><b>NMD vegetation type</b>' + "".join(rows) + "</div>",
                unsafe_allow_html=True)
    if any(c > 220 for c in totals):
        st.caption("Paler shade: the same type outside a mire (ej på myr).")


def _type_table(df: pd.DataFrame) -> pd.DataFrame:
    g = (df.groupby(["NMD code", "NMD type"])["Area (ha)"].agg(["count", "sum"])
         .rename(columns={"count": "Wetlands", "sum": "Area (ha)"}).reset_index()
         .sort_values("Area (ha)", ascending=False))
    tot = g["Area (ha)"].sum()
    g["Share"] = g["Area (ha)"] / tot * 100 if tot else 0
    return g


def type_kpis(df: pd.DataFrame):
    """Header cards for the vegetation-type view: objects, mapped area and the three largest types."""
    g = _type_table(df) if len(df) else pd.DataFrame()
    cols = st.columns(5)
    with cols[0]:
        kpi("Wetlands", f"{len(df)}")
    with cols[1]:
        kpi("Area of wetlands", f"{df['Area (ha)'].sum():,.0f} ha" if len(df) else "0 ha")
    for i, (_, r) in enumerate(g.head(3).iterrows()):
        with cols[2 + i]:
            kpi(f"{r['NMD type']} · {r['Share']:.0f}%", f"{r['Area (ha)']:,.0f} ha", nmd_color(r["NMD code"]))


def type_summary(df: pd.DataFrame):
    """Under the map in the vegetation-type view: area by NMD type of the wetlands."""
    if not len(df):
        return
    g = _type_table(df)
    st.markdown("**Area by NMD vegetation type**")
    st.dataframe(g.style.format({"Area (ha)": "{:,.0f}", "Share": "{:.0f}%"}), hide_index=True, width="stretch",
                 height=min(35 * (len(g) + 1) + 3, 420))
    g["color"] = g["NMD code"].map(nmd_color)
    chart = alt.Chart(g).mark_bar().encode(
        x=alt.X("Area (ha):Q"), y=alt.Y("NMD type:N", sort="-x", axis=alt.Axis(labelLimit=260), title=None),
        color=alt.Color("color:N", scale=None),
        tooltip=["NMD type", "Wetlands", alt.Tooltip("Area (ha):Q", format=",.0f"),
                 alt.Tooltip("Share:Q", format=".0f")])
    st.altair_chart(chart, width="stretch")
    st.caption("Wetlands from the national wetland map are patches of one vegetation type; your own outlines "
               "are listed under their main NMD type (grey: no NMD open wetland inside). "
               "Switch to **Priority** above for the change screening results.")
