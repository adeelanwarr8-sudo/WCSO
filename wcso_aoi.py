"""Study-area check against the pilot counties (Jönköping, Dalarna, Norrbotten).

Runs in the app, no Earth Engine needed. Overlay is done in SWEREF 99 TM (EPSG:3006); areas reported to the
user are geodesic (WGS84 ellipsoid), the same way the drawn area is measured.

Rules
- fully inside one pilot county            -> "inside"   (run allowed if the size is 1–500 km²)
- partly inside                            -> "clipped"  (clipped to the county holding the largest share)
- less than MIN_AOI_KM2 left after clipping -> "too_small"
- not inside any pilot county              -> "outside"
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import shapely
from pyproj import Geod, Transformer
from shapely.geometry import box, mapping, shape
from shapely.validation import make_valid

from wcso_config import MIN_AOI_KM2

DATA = Path(__file__).resolve().parent
_GEOD = Geod(ellps="WGS84")
_TO_TM = Transformer.from_crs("EPSG:4326", "EPSG:3006", always_xy=True)
_TO_WGS = Transformer.from_crs("EPSG:3006", "EPSG:4326", always_xy=True)


def transform(tr: Transformer, geom):
    """Reproject a shapely geometry with a pyproj transformer."""
    return shapely.transform(geom, lambda xy: np.column_stack(tr.transform(xy[:, 0], xy[:, 1])))

INSIDE_TOLERANCE = 0.999   # ≥ 99.9 % inside counts as fully inside (rounding along the border)


@lru_cache(maxsize=1)
def pilot_counties_tm() -> dict:
    """{county name: (shapely geometry in EPSG:3006, status)} from pilot_counties.geojson (SCB, CC0)."""
    gj = json.loads((DATA / "pilot_counties.geojson").read_text(encoding="utf-8"))
    out = {}
    for f in gj["features"]:
        g = make_valid(transform(_TO_TM, shape(f["geometry"])))
        out[f["properties"]["county"]] = (g, f["properties"]["status"])
    return out


def geodesic_km2(geom_wgs84) -> float:
    area, _ = _GEOD.geometry_area_perimeter(geom_wgs84)
    return abs(area) / 1e6


def _polygonal(g):
    """Keep only the polygon parts of an overlay result (drops stray lines and points along the border)."""
    if g.is_empty:
        return g
    if g.geom_type in ("Polygon", "MultiPolygon"):
        return g
    from shapely.geometry import MultiPolygon, Polygon
    parts = [p for p in getattr(g, "geoms", []) if p.geom_type in ("Polygon", "MultiPolygon")]
    polys = []
    for p in parts:
        polys.extend(p.geoms if p.geom_type == "MultiPolygon" else [p])
    return MultiPolygon(polys) if polys else Polygon()


def check_geometry(geom_wgs84) -> dict:
    """Check a study area (shapely geometry in WGS84 lon/lat) against the pilot counties."""
    g_wgs = make_valid(geom_wgs84)
    g_tm = make_valid(transform(_TO_TM, g_wgs))
    total_tm = g_tm.area
    drawn_km2 = geodesic_km2(g_wgs)

    shares = {}
    for name, (county, _status) in pilot_counties_tm().items():
        if g_tm.intersects(county):
            shares[name] = g_tm.intersection(county).area / total_tm if total_tm else 0.0
    shares = {k: v for k, v in shares.items() if v > 0}

    res = {"drawn_km2": drawn_km2, "shares": shares, "county": None, "status": "outside",
           "clipped_km2": 0.0, "clipped_geojson": None, "share_inside": 0.0, "county_status": None}
    if not shares:
        return res

    county = max(shares, key=shares.get)
    share = shares[county]
    c_geom, c_status = pilot_counties_tm()[county]
    res.update(county=county, share_inside=share, county_status=c_status)

    if share >= INSIDE_TOLERANCE:
        clipped_wgs = g_wgs
        res["status"] = "inside"
    else:
        clipped_wgs = make_valid(transform(_TO_WGS, _polygonal(g_tm.intersection(c_geom))))
        res["status"] = "clipped"

    res["clipped_km2"] = geodesic_km2(clipped_wgs)
    res["clipped_geojson"] = {"type": "Feature", "properties": {"county": county}, "geometry": mapping(clipped_wgs)}
    if res["clipped_km2"] < MIN_AOI_KM2:
        res["status"] = "too_small"
    return res


def check_feature(feature: dict) -> dict:
    return check_geometry(shape(feature["geometry"]))


def check_bbox(w: float, s: float, e: float, n: float) -> dict:
    return check_geometry(box(w, s, e, n))


def describe(res: dict) -> tuple[str, str]:
    """(css class, html message) describing the county check, for the step-1 info box."""
    names = " · ".join(f"{k} {v:.0%}" for k, v in sorted(res["shares"].items(), key=lambda kv: -kv[1]))
    if res["status"] == "outside":
        return "bad", "✗ Outside the pilot counties (Jönköping, Dalarna, Norrbotten). Draw inside one of them."
    county = res["county"]
    preview = " (preview, not calibrated)" if res["county_status"] == "preview" else ""
    if res["status"] == "inside":
        return "ok", f"✓ Inside {county}{preview}"
    if res["status"] == "too_small":
        return "bad", (f"✗ Only {res['clipped_km2']:,.1f} km² lies inside {county}; "
                       f"at least {MIN_AOI_KM2} km² is needed. Overlap: {names}.")
    outside = 1 - res["share_inside"]
    msg = (f"⚠ Clipped to {county}{preview}: {res['clipped_km2']:,.1f} km² kept, "
           f"{outside:.0%} outside the county removed.")
    if len(res["shares"]) > 1:
        msg += f" Area spans {names}; the county with the larger share is used."
    return "warn", msg
