"""Reading uploaded vector files: GeoJSON, GeoPackage or a zipped shapefile, in SWEREF 99 TM or WGS84.

Used for the uploaded study area (step 1) and for uploaded mire polygons (step 2). Everything is returned in WGS84
(EPSG:4326) as polygons only.
"""
from __future__ import annotations

import hashlib
import os
import tempfile

import streamlit as st

CRS_CHOICES = {"Read from file (SWEREF 99 TM if missing)": "EPSG:3006",
               "Read from file (WGS84 if missing)": "EPSG:4326"}
MAX_FEATURES = 5000


def file_key(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()[:16]


@st.cache_data(show_spinner=False, max_entries=20)
def read_vector(data: bytes, name: str, assume_crs: str = "EPSG:3006") -> dict:
    """Parse an uploaded file. Returns {"gdf_json": FeatureCollection (WGS84), "n": .., "crs": ..} or {"error": ..}."""
    import geopandas as gpd
    from shapely.validation import make_valid

    suffix = os.path.splitext(name.lower())[1]
    if suffix not in (".geojson", ".json", ".gpkg", ".zip"):
        return {"error": "Use a GeoJSON, GeoPackage (.gpkg) or zipped shapefile (.zip)."}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "upload" + suffix)
            with open(path, "wb") as fh:
                fh.write(data)
            src = f"zip://{path}" if suffix == ".zip" else path
            gdf = gpd.read_file(src)
    except Exception as exc:
        return {"error": f"Could not read {name}: {type(exc).__name__}: {exc}"[:300]}
    if gdf.empty:
        return {"error": f"{name} holds no features."}
    crs_note = "from file"
    b0 = gdf.total_bounds
    looks_projected = max(abs(b0[0]), abs(b0[2])) > 180 or max(abs(b0[1]), abs(b0[3])) > 90
    if gdf.crs is None:
        gdf = gdf.set_crs(assume_crs)
        crs_note = f"assumed {assume_crs}"
    elif looks_projected and gdf.crs.to_epsg() == 4326:
        # GeoJSON is always read as WGS84, but Swedish exports often hold SWEREF 99 TM metres
        gdf = gdf.set_crs(assume_crs if assume_crs != "EPSG:4326" else "EPSG:3006", allow_override=True)
        crs_note = "metres in a GeoJSON, read as SWEREF 99 TM"
    src_crs = gdf.crs.to_string()
    gdf = gdf.to_crs("EPSG:4326")
    gdf["geometry"] = gdf.geometry.apply(lambda g: make_valid(g) if g is not None else None)
    gdf = gdf[gdf.geometry.notna() & gdf.geometry.geom_type.isin(["Polygon", "MultiPolygon", "GeometryCollection"])]
    gdf["geometry"] = gdf.geometry.apply(_polygons_only)
    gdf = gdf[~gdf.geometry.is_empty]
    if gdf.empty:
        return {"error": f"{name} holds no polygons."}
    if len(gdf) > MAX_FEATURES:
        return {"error": f"{name} holds {len(gdf):,} polygons; the limit is {MAX_FEATURES:,}. Clip it first."}
    b = gdf.total_bounds
    if not (10.0 <= b[0] <= 25.0 and 55.0 <= b[1] <= 70.0):
        return {"error": f"{name} does not lie in Sweden (bounds {b[0]:.2f}, {b[1]:.2f}, {b[2]:.2f}, {b[3]:.2f} in "
                         "WGS84). Check the coordinate system."}
    keep = [c for c in gdf.columns if c != "geometry"][:8]
    gdf = gdf[keep + ["geometry"]]
    for c in keep:
        gdf[c] = gdf[c].astype(str)
    return {"geojson": gdf.__geo_interface__, "n": len(gdf), "crs": f"{src_crs} ({crs_note})",
            "bounds": [float(v) for v in b]}


def _polygons_only(g):
    from shapely.geometry import MultiPolygon, Polygon
    if g.geom_type in ("Polygon", "MultiPolygon"):
        return g
    parts = []
    for p in getattr(g, "geoms", []):
        if p.geom_type == "Polygon":
            parts.append(p)
        elif p.geom_type == "MultiPolygon":
            parts.extend(p.geoms)
    return MultiPolygon(parts) if parts else Polygon()


def union_geometry(fc: dict):
    """All polygons of a FeatureCollection merged into one shapely geometry (WGS84)."""
    from shapely.geometry import shape
    from shapely.ops import unary_union
    return unary_union([shape(f["geometry"]) for f in fc["features"]])
