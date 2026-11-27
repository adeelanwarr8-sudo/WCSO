"""Example results so the interface can be reviewed before the analysis is connected.

Every value here is invented for layout purposes and is labelled "Example data" in the app.
"""
from __future__ import annotations

import json

import pandas as pd


def ranked_objects() -> pd.DataFrame:
    rows = [
        (142, "High", 6, "Drying; Edge clear-cut; Encroachment", "Fastmattemyr, mager", 48.6, 0.0091, 0.061, -0.082, 0.12, 0.09, 0.01, 8),
        (87, "High", 5, "Conversion; Drying", "Ristuvemyr", 22.3, 0.0052, 0.034, -0.064, 0.08, 0.02, 0.06, 8),
        (64, "High", 4, "Encroachment; Edge clear-cut", "Fastmattemyr, frodig", 15.9, 0.0118, 0.071, -0.018, 0.16, 0.07, 0.00, 7),
        (19, "Medium", 2, "Encroachment", "Buskmyr", 131.0, 0.0104, 0.072, -0.011, 0.14, 0.00, 0.00, 8),
        (155, "Medium", 3, "Conversion", "Fastmattemyr, mager", 7.8, 0.0031, 0.022, -0.020, 0.05, 0.01, 0.04, 7),
        (33, "Medium", 2, "Drying", "Mjukmattemyr", 64.2, 0.0008, 0.006, -0.058, 0.02, 0.01, 0.00, 8),
        (203, "Low", 1, "Open-water change", "Mjukmattemyr", 9.4, -0.0011, -0.008, 0.012, 0.01, 0.00, 0.00, 8),
        (118, "None", 0, "No change flagged", "Ristuvemyr", 26.0, 0.0014, 0.011, -0.009, 0.02, 0.00, 0.00, 8),
        (56, "Check data", None, "Too few usable summers (3 of 8)", "Lösbottenmyr", 6.1, None, None, None, None, None, None, 3),
    ]
    cols = ["Object", "Priority", "Score", "Flags", "Dominant type", "Area (ha)", "NDVI trend /yr", "ΔNDVI",
            "ΔNDMI", "ΔDW trees", "Edge loss", "Converted", "Usable summers"]
    df = pd.DataFrame(rows, columns=cols)
    num = [c for c in cols if c not in ("Priority", "Flags", "Dominant type")]
    df[num] = df[num].apply(pd.to_numeric, errors="coerce")
    return df


def by_vegetation_type() -> pd.DataFrame:
    rows = [
        ("211", "Buskmyr", "Shrub mire", 182, 0.041, -0.012, 18, 6, 3, 1, 24),
        ("212", "Ristuvemyr", "Heath mire", 356, 0.012, -0.031, 6, 14, 2, 0, 19),
        ("213", "Fastmattemyr, mager", "Low-grass mire", 512, 0.018, -0.044, 9, 21, 4, 1, 29),
        ("214", "Fastmattemyr, frodig", "Tall-grass mire", 141, 0.052, -0.020, 24, 9, 5, 2, 33),
        ("215", "Sumpkärr", "Marsh", 38, -0.004, 0.006, 2, 3, 0, 0, 5),
        ("216", "Mjukmattemyr", "Firm moss mire", 204, 0.009, -0.027, 5, 12, 1, 0, 16),
        ("217", "Lösbottenmyr", "Wet moss mire", 96, -0.006, 0.004, 1, 4, 0, 0, 5),
        ("221–228", "Not on mire", "All types", 47, 0.021, -0.015, 8, 5, 2, 1, 12),
        ("200", "No vegetation type", "Not typed in NMD", 64, None, None, None, None, None, None, None),
    ]
    cols = ["Code", "Vegetation type", "English", "Area (ha)", "Mean ΔNDVI", "Mean ΔNDMI",
            "Encroachment %", "Drying %", "Edge clear-cut %", "Conversion %", "Any flag %"]
    df = pd.DataFrame(rows, columns=cols)
    num = cols[3:]
    df[num] = df[num].apply(pd.to_numeric, errors="coerce")
    return df


def flag_summary() -> pd.DataFrame:
    return pd.DataFrame(
        [("Encroachment", 2, 14, 312.4), ("Drying", 2, 11, 268.9), ("Edge clear-cut", 2, 6, 104.2),
         ("Conversion", 3, 4, 41.7), ("Open-water change", 1, 5, 58.3)],
        columns=["Flag", "Weight", "Objects", "Area (ha)"],
    )


def object_series(obj_id: int) -> pd.DataFrame:
    base = {142: (0.52, 0.18), 87: (0.48, 0.15), 64: (0.50, 0.20), 19: (0.46, 0.22)}.get(obj_id, (0.50, 0.20))
    rows = []
    for i, year in enumerate(range(2019, 2027)):
        rows.append({"Year": year, "Index": "NDVI", "Value": round(base[0] + 0.008 * i, 3)})
        rows.append({"Year": year, "Index": "NDMI", "Value": round(base[1] - 0.010 * i, 3)})
        rows.append({"Year": year, "Index": "Open water", "Value": round(0.12 - 0.004 * i, 3)})
    return pd.DataFrame(rows)


def object_veg_mix(obj_id: int) -> pd.DataFrame:
    return pd.DataFrame(
        [("Fastmattemyr, mager", 58), ("Ristuvemyr", 22), ("Buskmyr", 14), ("No vegetation type", 6)],
        columns=["Vegetation type", "Share %"],
    )


def example_objects_geojson() -> dict:
    """A few invented mire outlines around Store Mosse, for the map preview."""
    def poly(pts):
        return {"type": "Polygon", "coordinates": [[[x, y] for x, y in pts] + [[pts[0][0], pts[0][1]]]]}

    feats = [
        (142, "High", "Drying; Edge clear-cut", "Fastmattemyr, mager", 48.6,
         [(13.905, 57.300), (13.935, 57.305), (13.945, 57.292), (13.920, 57.285), (13.900, 57.290)]),
        (87, "High", "Conversion; Drying", "Ristuvemyr", 22.3,
         [(13.960, 57.312), (13.978, 57.316), (13.985, 57.307), (13.966, 57.303)]),
        (19, "Medium", "Encroachment", "Buskmyr", 131.0,
         [(13.930, 57.270), (13.975, 57.276), (13.990, 57.262), (13.950, 57.255), (13.925, 57.260)]),
        (203, "Low", "Open-water change", "Mjukmattemyr", 9.4,
         [(13.880, 57.275), (13.893, 57.279), (13.898, 57.271), (13.884, 57.268)]),
        (118, "None", "No change flagged", "Ristuvemyr", 26.0,
         [(14.000, 57.290), (14.020, 57.296), (14.028, 57.286), (14.006, 57.282)]),
    ]
    out = []
    for oid, prio, flags, veg, ha, pts in feats:
        out.append({"type": "Feature", "geometry": poly(pts),
                    "properties": {"object": oid, "priority": prio, "flags": flags,
                                   "dominant_type": veg, "area_ha": ha}})
    return {"type": "FeatureCollection", "features": out}


def example_geojson_bytes() -> bytes:
    return json.dumps(example_objects_geojson(), ensure_ascii=False).encode("utf-8")
