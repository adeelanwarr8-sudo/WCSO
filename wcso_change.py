"""Change analysis per object from yearly summer values (pure Python, no Earth Engine).

Input from wcso_ee.screen_objects:
    series: {object: {year: {ndvi, ndmi, nobs, conv, trees, water, vv}}}
    edge:   {object: share of the ring round the object cleared 2019–2024}
Per object and index: Sen's slope across usable summers, and start (mean of START_YEARS) vs end (mean of END_YEARS).
A flag needs the trend AND the start-to-end change to agree (the slope must point the same way and reach the
threshold spread over the 7 years). Too few usable Sentinel-2 summers -> "Check data".

Flags and weights (FLAGS in wcso_config):
    conversion 3     Dynamic World trees + crops + built share up by ≥ conv_min
    drying 2         NDMI down (≤ dndmi_max, slope ≤ ndmi_slope_max); Sentinel-1 VV down supports it
    encroachment 2   NDVI up (≥ dndvi_min, slope ≥ ndvi_slope_min), or Dynamic World trees up by ≥ dtrees_min
    edge 2           ≥ edge_loss_min of the ring round the object cleared 2019–2024 (Hansen)
    water 1          Dynamic World water share changed by ≥ dwater_abs_min, either way
Priority by score: High ≥ 4, Medium 2–3, Low 1, None 0.
"""
from __future__ import annotations

from itertools import combinations
from statistics import median

import pandas as pd

from wcso_config import ANALYSIS_YEARS, END_YEARS, FLAGS, START_YEARS

MIN_CLEAR_OBS = 2.0      # a summer is usable if the object averages at least 2 clear Sentinel-2 observations
SPAN = END_YEARS[-1] - START_YEARS[0]     # 7 years: turns a total-change threshold into a per-year slope


def sens_slope(years: list[int], values: list[float]) -> float | None:
    pairs = [(values[j] - values[i]) / (years[j] - years[i])
             for i, j in combinations(range(len(years)), 2) if years[j] != years[i]]
    return median(pairs) if pairs else None


def _usable(rec: dict | None) -> bool:
    return bool(rec) and rec.get("ndvi") is not None and rec.get("ndmi") is not None \
        and (rec.get("nobs") or 0) >= MIN_CLEAR_OBS


def _mean(vals):
    vals = [v for v in vals if v is not None]
    return sum(vals) / len(vals) if vals else None


def trend_and_change(by_year: dict, key: str, years: list[int]) -> tuple[float | None, float | None]:
    """Sen's slope over the given years and end-minus-start for one variable (None where data are missing)."""
    pts = [(y, by_year[y][key]) for y in years if by_year.get(y) and by_year[y].get(key) is not None]
    slope = sens_slope([p[0] for p in pts], [p[1] for p in pts]) if len(pts) >= 3 else None
    start = _mean([by_year[y].get(key) for y in START_YEARS if by_year.get(y)])
    end = _mean([by_year[y].get(key) for y in END_YEARS if by_year.get(y)])
    delta = (end - start) if start is not None and end is not None else None
    return slope, delta


def _rises(slope, delta, total_min) -> bool:
    return slope is not None and delta is not None and delta >= total_min and slope >= total_min / SPAN


def _falls(slope, delta, total_max) -> bool:     # total_max is negative
    return slope is not None and delta is not None and delta <= total_max and slope <= total_max / SPAN


def priority(score: int) -> str:
    return "High" if score >= 4 else "Medium" if score >= 2 else "Low" if score >= 1 else "None"


def analyse(series: dict, thresholds: dict, edge: dict | None = None) -> pd.DataFrame:
    edge = edge or {}
    t = thresholds
    rows = []
    for obj, by_year in series.items():
        s2_years = sorted(y for y in ANALYSIS_YEARS if _usable(by_year.get(y)))
        s2 = {y: by_year[y] for y in s2_years}
        all_years = list(ANALYSIS_YEARS)
        ndvi_s, ndvi_d = trend_and_change(s2, "ndvi", s2_years)
        ndmi_s, ndmi_d = trend_and_change(s2, "ndmi", s2_years)
        conv_s, conv_d = trend_and_change(by_year, "conv", all_years)
        trees_s, trees_d = trend_and_change(by_year, "trees", all_years)
        water_s, water_d = trend_and_change(by_year, "water", all_years)
        vv_s, vv_d = trend_and_change(by_year, "vv", all_years)
        e = edge.get(obj)
        row = {"Object": int(obj), "Usable summers": len(s2_years),
               "ndvi_slope": ndvi_s, "ndvi_delta": ndvi_d, "ndmi_slope": ndmi_s, "ndmi_delta": ndmi_d,
               "conv_delta": conv_d, "trees_delta": trees_d, "water_delta": water_d, "vv_delta": vv_d,
               "edge_loss": e}

        check = len(s2_years) < t.get("min_years", 5) or ndvi_d is None or ndvi_s is None
        flags, notes = [], []
        if not check:
            ndvi_up = _rises(ndvi_s, ndvi_d, t["dndvi_min"]) and ndvi_s >= t["ndvi_slope_min"]
            trees_up = _rises(trees_s, trees_d, t["dtrees_min"])
            if ndvi_up or trees_up:
                flags.append("encroachment")
                notes.append("NDVI + trees" if ndvi_up and trees_up else "NDVI" if ndvi_up else "DW trees")
            ndmi_down = (_falls(ndmi_s, ndmi_d, t["dndmi_max"]) and ndmi_s <= t["ndmi_slope_max"])
            vv_down = _falls(vv_s, vv_d, t["dvv_max"])
            if ndmi_down:
                flags.append("drying")
                notes.append("optical + radar" if vv_down else "optical")
            elif vv_down:
                notes.append("radar suggests drying (no flag)")
        # Conversion, water and edge rest on Dynamic World and Hansen, so they count even with few clear S2 summers
        if _rises(conv_s, conv_d, t["conv_min"]):
            flags.append("conversion")
        if (water_d is not None and water_s is not None and abs(water_d) >= t["dwater_abs_min"]
                and abs(water_s) >= t["dwater_abs_min"] / SPAN and (water_d > 0) == (water_s > 0)):
            flags.append("water")
            notes.append("water up" if water_d > 0 else "water down")
        if e is not None and e >= t["edge_loss_min"]:
            flags.append("edge")

        score = sum(FLAGS[f][1] for f in flags)
        label = ", ".join(FLAGS[f][0] for f in flags)
        row.update({"flags": flags, "Score": score,
                    "Priority": "Check data" if check and not flags else priority(score),
                    "Flags": label or ("too few clear summers" if check else "–"),
                    "Evidence": "; ".join(notes) or "–"})
        if check and flags:
            row["Evidence"] = (row["Evidence"] + "; " if notes else "") + "few clear S2 summers"
        rows.append(row)
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["Edge loss %"] = df["edge_loss"].map(lambda v: None if v is None or pd.isna(v) else 100 * v)
    return df.drop(columns=["edge_loss"]).rename(columns={
        "ndvi_slope": "NDVI trend /yr", "ndvi_delta": "ΔNDVI", "ndmi_slope": "NDMI trend /yr",
        "ndmi_delta": "ΔNDMI", "conv_delta": "ΔConverted", "trees_delta": "ΔTrees", "water_delta": "ΔWater",
        "vv_delta": "ΔVV (dB)"})


SERIES_KEYS = {"ndvi": "NDVI", "ndmi": "NDMI", "conv": "Converted (DW)", "trees": "Trees (DW)",
               "water": "Water (DW)", "vv": "VV (dB)"}


def series_frame(series: dict, obj: int) -> pd.DataFrame:
    """Long table (Year, Index, Value, Usable, Clear obs) for one object's charts."""
    out = []
    for y in ANALYSIS_YEARS:
        rec = series.get(obj, {}).get(y) or {}
        for key, label in SERIES_KEYS.items():
            if rec.get(key) is not None:
                out.append({"Year": y, "Index": label, "Value": rec[key],
                            "Usable": _usable(rec) if key in ("ndvi", "ndmi") else True,
                            "Clear obs": rec.get("nobs")})
    return pd.DataFrame(out)
