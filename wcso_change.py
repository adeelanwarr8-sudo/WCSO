"""Change analysis per object from yearly summer values (pure Python, no Earth Engine).

Input: {object id: {year: {"ndvi": .., "ndmi": .., "nobs": ..}}} from wcso_ee.change_series.
Per object and index: Sen's slope across usable summers, and start (mean of START_YEARS) vs end (mean of END_YEARS).
A flag needs the trend AND the start-to-end change to agree. Too few usable summers -> "Check data".
"""
from __future__ import annotations

from itertools import combinations
from statistics import median

import pandas as pd

from wcso_config import ANALYSIS_YEARS, END_YEARS, FLAGS, START_YEARS

MIN_CLEAR_OBS = 2.0      # a summer is usable if the object averages at least 2 clear observations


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


def priority(score: int) -> str:
    return "High" if score >= 4 else "Medium" if score >= 2 else "Low" if score >= 1 else "None"


def analyse(series: dict, thresholds: dict) -> pd.DataFrame:
    rows = []
    for obj, by_year in series.items():
        ok = {y: by_year.get(y) for y in ANALYSIS_YEARS if _usable(by_year.get(y))}
        yrs = sorted(ok)
        row = {"Object": int(obj), "Usable summers": len(yrs)}
        for ix in ("ndvi", "ndmi"):
            vals = [ok[y][ix] for y in yrs]
            row[f"{ix}_slope"] = sens_slope(yrs, vals) if len(yrs) >= 3 else None
            start = _mean([ok[y][ix] for y in START_YEARS if y in ok])
            end = _mean([ok[y][ix] for y in END_YEARS if y in ok])
            row[f"{ix}_delta"] = (end - start) if start is not None and end is not None else None
        flags = []
        check = (len(yrs) < thresholds.get("min_years", 5) or row["ndvi_delta"] is None
                 or row["ndvi_slope"] is None)
        if not check:
            if row["ndvi_slope"] >= thresholds["ndvi_slope_min"] and row["ndvi_delta"] >= thresholds["dndvi_min"]:
                flags.append("encroachment")
            if (row["ndmi_slope"] is not None and row["ndmi_delta"] is not None
                    and row["ndmi_slope"] <= thresholds["ndmi_slope_max"]
                    and row["ndmi_delta"] <= thresholds["dndmi_max"]):
                flags.append("drying")
        score = sum(FLAGS[f][1] for f in flags)
        row.update({"flags": flags, "Score": score, "Priority": "Check data" if check else priority(score),
                    "Flags": ", ".join(FLAGS[f][0] for f in flags) or ("–" if not check else "too few clear summers")})
        rows.append(row)
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.rename(columns={"ndvi_slope": "NDVI trend /yr", "ndvi_delta": "ΔNDVI",
                              "ndmi_slope": "NDMI trend /yr", "ndmi_delta": "ΔNDMI"})


def series_frame(series: dict, obj: int) -> pd.DataFrame:
    """Long table (Year, Index, Value, Usable) for one object's chart."""
    out = []
    for y in ANALYSIS_YEARS:
        rec = series.get(obj, {}).get(y) or {}
        for ix in ("ndvi", "ndmi"):
            if rec.get(ix) is not None:
                out.append({"Year": y, "Index": ix.upper(), "Value": rec[ix], "Usable": _usable(rec),
                            "Clear obs": rec.get("nobs")})
    return pd.DataFrame(out)
