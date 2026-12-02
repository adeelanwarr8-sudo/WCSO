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
(Hansen Global Forest Change, loss up to 2025).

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
        f'{periods["recent"][0]}–{periods["recent"][1]} · {months} · forest loss to 2025 · '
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


# ------------------------------------------------------------------ live NMD objects and change analysis
LIVE_BADGE_OBJ = '<span class="pill pill-ok" style="margin-left:0">Live · mire objects</span> '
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
            kpi("Mire objects", shown)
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
        kpi("Mire objects", shown)
    with cols[1]:
        kpi("Wetland in objects", f"{df['Area (ha)'].sum():,.0f} ha" if n else "0 ha")
    with cols[2]:
        kpi("Largest object", f"{df['Area (ha)'].max():,.0f} ha" if n else "–")
    with cols[3]:
        top = df.groupby("NMD type")["Area (ha)"].sum().sort_values(ascending=False)
        kpi("Largest type by area", top.index[0] if len(top) else "–")


def live_run_line(area: dict, objects: dict, periods: dict, real: dict, df: pd.DataFrame):
    months = ", ".join(MONTHS[m] for m in periods["months"])
    ch = real.get("change") or {}
    secs = ch.get("seconds") if isinstance(ch.get("seconds"), dict) else {}
    timing = f"objects {real['seconds']:.1f} s"
    if secs:
        short = {"s2": "S2", "dw": "DW", "edge": "Hansen", "s1": "S1"}
        parts = " / ".join(f"{short[k]} {secs[k]:.0f}" for k in ("s2", "dw", "edge", "s1") if k in secs)
        timing += f" · indicators {secs.get('total', 0):.0f} s side by side ({parts} s)"
    sources = [SOURCE_NAMES[k] for k in ("s2", "dw", "edge", "s1") if k in secs]
    extra = f" · ring {ch.get('ring_m', periods.get('edge_m', 100))} m" if "edge" in secs else ""
    badges = LIVE_BADGE_OBJ + (LIVE_BADGE_CHG if has_change(df) else "")
    badges += "".join(f'<span class="pill pill-ok">{n}</span> ' for n in sources)
    src = {"Derive from NMD wetland": "NMD objects", "Upload polygons": "your polygons",
           "Earth Engine asset": f"asset {objects.get('asset', '')}"}.get(objects.get("source"), "objects")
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
    fc = real["geojson"]
    change = has_change(df)
    names = ["Ranked objects", "Change by vegetation type", "Object detail", "Method"] if change \
        else ["Mire objects", "Objects by vegetation type", "Method"]
    tabs_ = st.tabs(names)

    with tabs_[0]:
        if real["n_found"] > len(df):
            st.caption(f"{real['n_found']} patches reach the minimum size; the {len(df)} largest are kept. "
                       "Raise the minimum size or use a smaller area to keep all of them.")
        cols = ["Object", "Priority", "Score", "Flags", "Evidence", "NMD type", "Area (ha)", "Your id",
                "NMD wetland %", *CHANGE_COLS] if change \
            else ["Object", "Area (ha)", "NMD type", "NMD code", "Your id", "NMD wetland %", "Priority", *CHANGE_COLS]
        view = df[[c for c in cols if c in df.columns]]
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
        c1.download_button("⬇ Objects (GeoJSON)", json.dumps(coloured_geojson(real, df)), "wcso_objects.geojson",
                           "application/geo+json", width="stretch")
        c2.download_button("⬇ Table (CSV)", df.drop(columns=["flags"], errors="ignore").to_csv(index=False),
                           "wcso_objects.csv", "text/csv", width="stretch")

    with tabs_[1]:
        if len(df):
            _by_type(df, change)

    if change:
        with tabs_[2]:
            _object_detail(real, df)

    with tabs_[-1]:
        st.markdown(LIVE_METHOD_MD)
        st.markdown(METHOD_MD)


def _by_type(df: pd.DataFrame, change: bool):
    g = df.groupby(["NMD code", "NMD type"])
    out = g["Area (ha)"].agg(["count", "sum"]).rename(columns={"count": "Objects", "sum": "Area (ha)"})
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
            tooltip=["NMD type", "Objects", alt.Tooltip("Mean ΔNDVI:Q", format="+.3f"),
                     alt.Tooltip("Mean ΔNDMI:Q", format="+.3f")])
        st.altair_chart(chart, width="stretch")
        st.caption("Positive ΔNDVI = greener / more vegetation (possible encroachment); "
                   "negative ΔNDMI = drier. Means are weighted by object area.")
    else:
        chart = alt.Chart(out).mark_bar().encode(
            x=alt.X("Area (ha):Q"), y=alt.Y("NMD type:N", sort="-x", axis=alt.Axis(labelLimit=260)),
            color=alt.Color("color:N", scale=None),
            tooltip=["NMD type", "Objects", alt.Tooltip("Area (ha):Q", format=",.0f")])
        st.altair_chart(chart, width="stretch")
        st.caption("Each object is a patch of one NMD vegetation type.")


def _object_detail(real: dict, df: pd.DataFrame):
    from wcso_change import series_frame
    labels = {int(r["Object"]): f"#{int(r['Object'])} · {r['Priority']} · {r['NMD type']} · {r['Area (ha)']:,.0f} ha"
              for _, r in df.iterrows()}
    obj = st.selectbox("Object", list(labels), format_func=labels.get, key="wcso_detail_obj")
    row = df[df["Object"] == obj].iloc[0]
    st.caption(f"Flags: {row['Flags']} · usable summers: {row['Usable summers']} of 8")
    st.caption(f"Evidence: {row.get('Evidence', '–')}" + (
        f" · edge loss {row['Edge loss %']:.1f}% of the ring" if pd.notna(row.get("Edge loss %")) else ""))
    sf = series_frame(real["change"]["series"], obj)
    if sf.empty:
        st.info("No satellite values for this object.")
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


LIVE_METHOD_MD = """
**Objects (live).** Pixels with NMD2023 v2.1 open-wetland codes 200–228 inside the study area are grouped in Earth
Engine into connected patches of the *same* code (8-connected, 10 m, SWEREF 99 TM). Each patch is one mire object
with a single vegetation type. Patches below the minimum size are dropped; the largest are kept up to the object
limit. These are *derived* objects, not an inventory.

**Change (live).** For each summer 2019–2026, in the chosen months, four sources are read per object in Earth
Engine, side by side:
- *Sentinel-2 L2A*, masked with Cloud Score+ (cs_cdf ≥ 0.60) and the SCL snow and shadow classes: median NDVI and
  NDMI, averaged per object at 20 m. A summer counts if the object averages at least 2 clear observations.
- *Dynamic World*: mean probability of trees + crops + built-up (the "converted" share), trees, and water.
- *Sentinel-1* IW VV backscatter (dB), as support for drying.
- *Hansen Global Forest Change 2025 (v1.13)*: share of a ring round the object (width set in step 3) cleared 2019–2025.

Per object and variable: Sen's slope across the years, and 2019–20 against 2025–26. A flag needs both to agree.
**Conversion (3)**: converted share up by ≥ the threshold. **Drying (2)**: NDMI down; marked "optical + radar"
when VV also falls. **Encroachment (2)**: NDVI up, or Dynamic World trees up. **Edge clear-cut (2)**: ring loss
≥ the threshold. **Open-water change (1)**: water share changed either way. Score ≥ 4 High, 2–3 Medium, 1 Low.
Too few clear Sentinel-2 summers and no other flag → *Check data*.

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
        alpha = 0.45 if code > 220 else 1.0
        rows.append(f'<div class="lg-row"><span class="sw" style="background:{col};opacity:{alpha}"></span>'
                    f'<span>{name}<br><span class="lg-ha">{code} · {ha:,.0f} ha</span></span></div>')
    st.markdown('<div class="legend"><b>NMD vegetation type</b>' + "".join(rows) + "</div>",
                unsafe_allow_html=True)
    if any(c > 220 for c in totals):
        st.caption("Paler shade: the same type outside a mire (ej på myr).")


def _type_table(df: pd.DataFrame) -> pd.DataFrame:
    g = (df.groupby(["NMD code", "NMD type"])["Area (ha)"].agg(["count", "sum"])
         .rename(columns={"count": "Objects", "sum": "Area (ha)"}).reset_index()
         .sort_values("Area (ha)", ascending=False))
    tot = g["Area (ha)"].sum()
    g["Share"] = g["Area (ha)"] / tot * 100 if tot else 0
    return g


def type_kpis(df: pd.DataFrame):
    """Header cards for the vegetation-type view: objects, mapped area and the three largest types."""
    g = _type_table(df) if len(df) else pd.DataFrame()
    cols = st.columns(5)
    with cols[0]:
        kpi("Mire objects", f"{len(df)}")
    with cols[1]:
        kpi("Open wetland in objects", f"{df['Area (ha)'].sum():,.0f} ha" if len(df) else "0 ha")
    for i, (_, r) in enumerate(g.head(3).iterrows()):
        with cols[2 + i]:
            kpi(f"{r['NMD type']} · {r['Share']:.0f}%", f"{r['Area (ha)']:,.0f} ha", nmd_color(r["NMD code"]))


def type_summary(df: pd.DataFrame):
    """Under the map in the vegetation-type view: area by NMD type of the mire objects."""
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
        tooltip=["NMD type", "Objects", alt.Tooltip("Area (ha):Q", format=",.0f"),
                 alt.Tooltip("Share:Q", format=".0f")])
    st.altair_chart(chart, width="stretch")
    st.caption("NMD-derived objects are connected patches of one vegetation type; your own polygons are listed "
               "under their dominant NMD type (grey: no NMD open wetland inside). "
               "Switch to **Priority** above for the change screening results.")
