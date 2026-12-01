"""Right-column results: KPI cards, run line and the five result tabs (example data)."""
from __future__ import annotations

import json

import altair as alt
import pandas as pd
import streamlit as st

import wcso_mock_data as md
from wcso_config import MONTHS, NMD_WETLAND_NAMES, PRIORITY_COLORS, PRIORITY_ORDER, nmd_color
from wcso_styles import kpi

METHOD_MD = """
**What WCSO does.** It screens open mires for change over 2019–2026 and ranks each object for follow-up by
IR aerial-photo interpretation and fieldwork. It screens; it does not assess condition.

**Coverage and size.** Pilot domains in Jönköping and Dalarna, with Norrbotten as a north-zone preview. A domain
is the county limited to where Brockmann Geomatics mapped open-wetland vegetation types (NMD2023 v2.1), which
leaves out the mountain zone. One run covers a study area of 1–500 km² and up to 250 objects.

**Analysis years.** One summer composite per year, 2019–2026 (8 summers), in the same months every year. 2018 is
left out because it was an extreme drought summer. Change is measured two ways: the trend across all 8 summers
(Sen's slope) and the start (2019–2020) against the end (2025–2026). A flag needs both to agree. Years with too
few clear observations are skipped; fewer than 5 usable summers marks the object *Check data*.

**Indicators per object.** NDVI, NDMI and open water (Sentinel-2, Cloud Score+ masked summer medians), tree
probability and conversion (Dynamic World), VV wetness as supporting evidence (Sentinel-1), and edge clear-cuts
(Hansen Global Forest Change, loss up to 2024).

**Flags and priority.** Encroachment, drying and edge clear-cut weigh 2, conversion 3 and open-water change 1.
High ≥ 4 · Medium 2–3 · Low 1 · None 0.

**Season.** July–August gives the most reliable results everywhere; June–August is acceptable in the south.

**Limitations.** Flags are proxies for change, not condition classes. NMD sometimes maps raised bogs as open
land, so VMI polygons back them up. NMD2023 vegetation types have a published accuracy check only in
south-east Sweden. Thresholds are starting values until calibration.

*Sources: Naturvårdsverket (NMD2023, VMI), Copernicus Sentinel-1/2, Google Dynamic World, Hansen/UMD/Google/USGS/NASA
Global Forest Change, SCB county boundaries (CC0).*
"""


def empty_state():
    st.markdown(
        '<div class="empty"><b>No results yet.</b> 1 · Draw a study area on the map or choose one in step 1 · '
        '2 · Choose mire objects · 3 · Check the season · then <b>▶ Run screening</b>.<br>'
        'This UI preview shows example results; the satellite analysis is added step by step.</div>',
        unsafe_allow_html=True)


def kpi_row(df: pd.DataFrame):
    counts = df["Priority"].value_counts()
    cols = st.columns(5)
    with cols[0]:
        kpi("Objects screened", f"{len(df)}")
    with cols[1]:
        kpi("High", f"{counts.get('High', 0)}", PRIORITY_COLORS["High"])
    with cols[2]:
        kpi("Medium", f"{counts.get('Medium', 0)}", PRIORITY_COLORS["Medium"])
    with cols[3]:
        kpi("Low", f"{counts.get('Low', 0)}", PRIORITY_COLORS["Low"])
    with cols[4]:
        kpi("Area screened", f"{df['Area (ha)'].sum():,.0f} ha")


def run_line(area: dict, periods: dict):
    months = ", ".join(MONTHS[m] for m in periods["months"]) or "no months"
    st.markdown(
        f'<div class="runline">{"" if area["label"] == area["pilot"] else area["label"] + " · "}{area["pilot"]} pilot · '
        f'yearly {periods["years"][0]}–{periods["years"][-1]} · trend + {periods["base"][0]}–{periods["base"][1]} vs '
        f'{periods["recent"][0]}–{periods["recent"][1]} · {months} · forest loss to 2024 · '
        f'<span class="example-badge">Example data</span></div>', unsafe_allow_html=True)


def _priority_cell_style(v):
    c = PRIORITY_COLORS.get(v)
    if not c:
        return ""
    fg = "#17201b" if v in ("Medium", "Low") else "#ffffff"
    return f"background-color:{c};color:{fg};font-weight:600"


def _as_text(df: pd.DataFrame, fmt: dict) -> pd.DataFrame:
    """Display copy: format numbers as text and show missing values as an en dash."""
    out = df.copy()
    for col, f in fmt.items():
        out[col] = [("–" if pd.isna(v) else f.format(v)) for v in out[col]]
    return out


def tabs(df: pd.DataFrame):
    t1, t2, t3, t4, t5 = st.tabs(["Ranked objects", "Change by vegetation type", "Flag summary",
                                  "Object detail", "Method"])

    with t1:
        d = df.copy()
        d["Priority"] = pd.Categorical(d["Priority"], PRIORITY_ORDER, ordered=True)
        d = d.sort_values(["Priority", "Score"], ascending=[True, False])
        shown = _as_text(d, {"NDVI trend /yr": "{:+.4f}", "ΔNDVI": "{:+.3f}", "ΔNDMI": "{:+.3f}",
                             "ΔDW trees": "{:.2f}", "Edge loss": "{:.2f}", "Converted": "{:.2f}",
                             "Area (ha)": "{:.1f}", "Score": "{:.0f}", "Usable summers": "{:.0f}/8"})
        styled = shown.style.map(_priority_cell_style, subset=["Priority"])
        st.dataframe(styled, hide_index=True, width="stretch", height=360)
        c1, c2, c3, c4 = st.columns(4)
        c1.download_button("⬇ Table (CSV)", d.to_csv(index=False).encode("utf-8"), "wcso_screening.csv",
                           "text/csv", width="stretch")
        c2.download_button("⬇ Objects (GeoJSON)", md.example_geojson_bytes(), "wcso_screening.geojson",
                           "application/geo+json", width="stretch")
        c3.download_button("⬇ By vegetation type (CSV)", md.by_vegetation_type().to_csv(index=False).encode("utf-8"),
                           "wcso_by_vegetation_type.csv", "text/csv", width="stretch")
        c4.download_button("⬇ Flag summary (CSV)", md.flag_summary().to_csv(index=False).encode("utf-8"),
                           "wcso_flags.csv", "text/csv", width="stretch")

    with t2:
        st.markdown("**Firm, low-grass mire shows the most drying; tall-grass mire the most encroachment** "
                    '<span class="example-badge">Example data</span>', unsafe_allow_html=True)
        vt = md.by_vegetation_type()
        st.dataframe(_as_text(vt, {"Area (ha)": "{:.0f}", "Mean ΔNDVI": "{:+.3f}", "Mean ΔNDMI": "{:+.3f}",
                                   "Encroachment %": "{:.0f}", "Drying %": "{:.0f}", "Edge clear-cut %": "{:.0f}",
                                   "Conversion %": "{:.0f}", "Any flag %": "{:.0f}"}),
                     hide_index=True, width="stretch")
        chart_df = vt.dropna(subset=["Any flag %"]).copy()
        chart_df["Type"] = chart_df["Code"] + " " + chart_df["Vegetation type"]
        chart = (alt.Chart(chart_df).mark_bar(color="#d9822b", cornerRadiusEnd=3)
                 .encode(x=alt.X("Any flag %:Q", title="Share of area with any flag (%)", scale=alt.Scale(domain=[0, 40])),
                         y=alt.Y("Type:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260)),
                         tooltip=["Type", "Area (ha)", "Any flag %", "Encroachment %", "Drying %"])
                 .properties(height=260))
        st.altair_chart(chart, width="stretch")
        st.caption("Vegetation types: NMD2023 v2.1 (Naturvårdsverket), open-wetland subdivision by Brockmann "
                   "Geomatics. A pixel can meet more than one flag. Code 200 = open wetland without a type.")

    with t3:
        fs = md.flag_summary()
        c1, c2 = st.columns([1, 1])
        c1.dataframe(fs, hide_index=True, width="stretch")
        c2.altair_chart(
            alt.Chart(fs).mark_bar(color="#1f5c45", cornerRadiusEnd=3)
            .encode(x=alt.X("Area (ha):Q"), y=alt.Y("Flag:N", sort="-x", title=None), tooltip=list(fs.columns))
            .properties(height=200), width="stretch")

    with t4:
        ids = df["Object"].tolist()
        labels = {r["Object"]: f"#{r['Object']} · {r['Priority']} · {r['Area (ha)']:.1f} ha"
                  for r in df.to_dict("records")}
        oid = st.selectbox("Object", ids, format_func=lambda o: labels.get(o, str(o)), key="wcso_obj")
        row = df[df["Object"] == oid].iloc[0]
        st.caption(f"Flags: {row['Flags']} · dominant type: {row['Dominant type']}")
        c1, c2 = st.columns([3, 2])
        ts = md.object_series(oid)
        c1.altair_chart(
            alt.Chart(ts).mark_line(point=True)
            .encode(x=alt.X("Year:O", title=None), y=alt.Y("Value:Q", title="Summer median"),
                    color=alt.Color("Index:N", title=None), tooltip=["Year", "Index", "Value"])
            .properties(height=260, title="Yearly summer series 2019–2026 (example)"), width="stretch")
        mix = md.object_veg_mix(oid)
        c2.altair_chart(
            alt.Chart(mix).mark_bar(color="#4f8a6b", cornerRadiusEnd=3)
            .encode(x=alt.X("Share %:Q"), y=alt.Y("Vegetation type:N", sort="-x", title=None),
                    tooltip=list(mix.columns))
            .properties(height=260, title="Vegetation-type mix (example)"), width="stretch")

    with t5:
        st.markdown(METHOD_MD)


# ------------------------------------------------------------------ live NMD objects (before the change analysis)
LIVE_BADGE = ('<span class="pill pill-ok" style="margin-left:0">Live · NMD2023 objects</span> '
              '<span class="pill pill-off">Change analysis: next step</span>')


def objects_table(fc: dict) -> pd.DataFrame:
    rows = [f["properties"] for f in fc.get("features", [])]
    df = pd.DataFrame(rows, columns=["object", "area_ha", "type", "code"])
    df = df.rename(columns={"object": "Object", "area_ha": "Area (ha)", "type": "NMD type",
                            "code": "NMD code"})
    for c in ("NDVI trend /yr", "ΔNDVI", "ΔNDMI", "Priority"):
        df[c] = "–"
    return df


def live_kpis(real: dict):
    df = objects_table(real["geojson"])
    cols = st.columns(4)
    with cols[0]:
        kpi("Mire objects", f"{len(df)}" + (f" of {real['n_found']}" if real["n_found"] > len(df) else ""))
    with cols[1]:
        kpi("Wetland in objects", f"{df['Area (ha)'].sum():,.0f} ha" if len(df) else "0 ha")
    with cols[2]:
        kpi("Largest object", f"{df['Area (ha)'].max():,.0f} ha" if len(df) else "–")
    with cols[3]:
        top = df.groupby("NMD type")["Area (ha)"].sum().sort_values(ascending=False)
        kpi("Largest type by area", top.index[0] if len(top) else "–")


def live_run_line(area: dict, objects: dict, real: dict):
    st.markdown(
        f'<div class="runline">{area["label"]} · {area["pilot"]} · objects ≥ {objects["min_ha"]:g} ha, '
        f'largest {objects["max_n"]} kept · found in {real["seconds"]:.1f} s<br>{LIVE_BADGE}</div>',
        unsafe_allow_html=True)


def live_tabs(real: dict):
    fc = real["geojson"]
    df = objects_table(fc)
    t1, t2, t3 = st.tabs(["Mire objects", "Objects by vegetation type", "Method"])
    with t1:
        if real["n_found"] > len(df):
            st.caption(f"{real['n_found']} patches reach the minimum size; the {len(df)} largest are kept. "
                       "Raise the minimum size or use a smaller area to keep all of them.")
        st.dataframe(df, hide_index=True, width="stretch", height=min(35 * (len(df) + 1) + 3, 420),
                     column_config={"Area (ha)": st.column_config.NumberColumn(format="%.1f")})
        st.caption("Change columns and priority are filled by the 2019–2026 Sentinel-2 analysis (next step). "
                   "Objects are ranked by area until then.")
        c1, c2 = st.columns(2)
        c1.download_button("⬇ Objects (GeoJSON)", json.dumps(fc), "wcso_objects.geojson",
                           "application/geo+json", width="stretch")
        c2.download_button("⬇ Table (CSV)", df.to_csv(index=False), "wcso_objects.csv", "text/csv",
                           width="stretch")
    with t2:
        if len(df):
            g = (df.groupby(["NMD code", "NMD type"])["Area (ha)"].agg(["count", "sum"]).reset_index()
                 .rename(columns={"count": "Objects", "sum": "Area (ha)"}).sort_values("Area (ha)", ascending=False))
            st.dataframe(g, hide_index=True, width="stretch",
                         column_config={"Area (ha)": st.column_config.NumberColumn(format="%.0f")})
            g["color"] = g["NMD code"].map(nmd_color)
            chart = alt.Chart(g).mark_bar().encode(
                x=alt.X("Area (ha):Q"), y=alt.Y("NMD type:N", sort="-x", axis=alt.Axis(labelLimit=260)),
                color=alt.Color("color:N", scale=None),
                tooltip=["NMD type", "Objects", alt.Tooltip("Area (ha):Q", format=",.0f")])
            st.altair_chart(chart, width="stretch")
            st.caption("Each object is a patch of one NMD vegetation type, so this is the object-level basis "
                       "for change by vegetation type.")
    with t3:
        st.markdown(LIVE_METHOD_MD)
        st.markdown(METHOD_MD)


LIVE_METHOD_MD = """
**Objects (live now).** Pixels with NMD2023 v2.1 open-wetland codes 200–228 inside the study area are grouped in
Earth Engine into connected patches of the *same* code (8-connected, 10 m, SWEREF 99 TM). Each patch is one mire
object with a single vegetation type, so a mire complex such as Store Mosse is split into its Fastmattemyr,
Ristuvemyr, Mjukmattemyr … patches. Change on part of a large mire then stays visible, and change can be reported
per vegetation type. Patches below the minimum size are dropped; the largest are kept up to the object limit. These
are *derived* objects, not an inventory. Patches cut by the study-area edge are clipped.

---
"""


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
        border = f"2px dashed {col}" if code > 220 else f"2px solid {col}"
        bg = "transparent" if code > 220 else col
        rows.append(f'<div class="lg-row"><span class="sw" style="background:{bg};border:{border}"></span>'
                    f'<span>{name}<br><span class="lg-ha">{code} · {ha:,.0f} ha</span></span></div>')
    st.markdown('<div class="legend"><b>NMD vegetation type</b>' + "".join(rows) + "</div>",
                unsafe_allow_html=True)
    if any(c > 220 for c in totals):
        st.caption("Dashed: the same type outside a mire (ej på myr).")
