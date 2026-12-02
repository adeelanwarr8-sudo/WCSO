"""Map with drawing tools, pilot counties and (after a run) example objects."""
from __future__ import annotations

import json
from pathlib import Path

import folium
from folium.plugins import Draw
from pyproj import Geod
from shapely.geometry import shape
from streamlit_folium import st_folium

from wcso_config import PILOTS, PRIORITY_COLORS
from wcso_config import PRIORITY_COLORS, nmd_color
from wcso_mock_data import example_objects_geojson

DATA = Path(__file__).resolve().parent
_GEOD = Geod(ellps="WGS84")


def load_pilot_counties() -> dict:
    return json.loads((DATA / "pilot_counties.geojson").read_text(encoding="utf-8"))


def drawn_area_km2(feature: dict) -> float:
    geom = shape(feature["geometry"])
    area, _ = _GEOD.geometry_area_perimeter(geom)
    return abs(area) / 1e6


def bbox_area_km2(w: float, s: float, e: float, n: float) -> float:
    from shapely.geometry import box
    area, _ = _GEOD.geometry_area_perimeter(box(w, s, e, n))
    return abs(area) / 1e6


def drawn_centroid(feature: dict) -> tuple[float, float]:
    c = shape(feature["geometry"]).centroid
    return c.y, c.x


OBJECT_COLOR = "#38d9c0"   # real NMD objects before the change analysis (no priority yet)


def build_map(center, zoom, show_results: bool, selected_pilot: str | None, aoi: dict | None = None,
              aoi_clipped: dict | None = None) -> folium.Map:
    """The fixed part of the map: imagery, pilot counties, study area and drawing tools."""
    # prefer_canvas: polygons are drawn on one canvas instead of as SVG elements, which keeps the browser
    # responsive with hundreds of detailed mire outlines
    m = folium.Map(location=center, zoom_start=zoom, tiles=None, control_scale=True, prefer_canvas=True)
    # Base layers: only one is shown at a time (imagery first, it suits mires best)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri World Imagery", name="Esri imagery", show=True,
    ).add_to(m)
    folium.TileLayer("OpenStreetMap", name="OpenStreetMap", show=False).add_to(m)

    def county_style(feat):
        name = feat["properties"]["county"]
        sel = name == selected_pilot
        preview = feat["properties"]["status"] == "preview"
        return {"color": "#1f5c45" if sel else "#4f6b5d", "weight": 3 if sel else 1.5,
                "dashArray": "6 6" if preview else None, "fill": True,
                "fillColor": "#1f5c45", "fillOpacity": 0.06 if sel else 0.02}

    folium.GeoJson(
        load_pilot_counties(), name="Pilot counties (SCB)",
        style_function=county_style,
        # The county outline is for orientation only: no popup, and it never catches the mouse
        interactive=False,
    ).add_to(m)

    if aoi:
        folium.GeoJson(
            aoi, name="Drawn study area",
            style_function=lambda f: {"color": "#ffffff", "weight": 3, "dashArray": "8 6", "fill": True,
                                      "fillColor": "#ffffff", "fillOpacity": 0.05},
        ).add_to(m)
        if aoi_clipped:
            folium.GeoJson(
                aoi_clipped, name="Study area kept (inside pilot county)",
                style_function=lambda f: {"color": "#ffffff", "weight": 3, "fill": True,
                                          "fillColor": "#ffffff", "fillOpacity": 0.18},
            ).add_to(m)
        b = shape(aoi["geometry"]).bounds
        m.fit_bounds([[b[1], b[0]], [b[3], b[2]]], padding=(20, 20))

    for label in ("CIR baseline (step 3)", "CIR recent (step 3)", "ΔNDVI (step 3)", "ΔNDMI (step 3)",
                  "NMD2023 vegetation types (step 3)"):
        folium.FeatureGroup(name=label, show=False).add_to(m)

    Draw(
        export=False,
        draw_options={"polyline": False, "circle": False, "marker": False, "circlemarker": False,
                      "polygon": {"allowIntersection": False, "shapeOptions": {"color": "#ffffff", "weight": 3,
                                                                              "dashArray": "8 6"}},
                      "rectangle": {"shapeOptions": {"color": "#ffffff", "weight": 3, "dashArray": "8 6"}}},
        edit_options={"edit": True, "remove": True},
    ).add_to(m)
    return m


DISPLAY_TOLERANCE_DEG = 0.0001     # about 10 m north–south (6 m east–west in Sweden): display only


def _round_coords(obj, nd: int = 5):
    if isinstance(obj, (list, tuple)):
        return [_round_coords(v, nd) for v in obj]
    return round(obj, nd) if isinstance(obj, float) else obj


def display_geojson(fc: dict) -> dict:
    """A lighter copy of the objects for the map: outlines simplified to ~10 m and coordinates rounded to ~1 m.
    Areas, statistics and downloads keep the full geometry; only what the browser draws is lightened."""
    from shapely.geometry import mapping, shape
    out = []
    for f in fc.get("features", []):
        try:
            g = shape(f["geometry"]).simplify(DISPLAY_TOLERANCE_DEG, preserve_topology=True)
            geom = mapping(g) if not g.is_empty else f["geometry"]
        except Exception:
            geom = f["geometry"]
        geom = {"type": geom["type"], "coordinates": _round_coords(geom["coordinates"])}
        out.append({"type": "Feature", "properties": f["properties"], "geometry": geom})
    return {"type": "FeatureCollection", "features": out}


def objects_layer(objects: dict | None, show_results: bool, colour_by: str) -> folium.FeatureGroup:
    """The only part of the map that changes after a run. Passed to st_folium as feature_group_to_add, so a
    change of colouring or results updates these polygons in place: the base map is not rebuilt, and the
    user's zoom and position are kept."""
    m = folium.FeatureGroup(name="Mire objects")
    if objects and objects.get("features"):
        objects = display_geojson(objects)
        by_priority = colour_by == "Priority"

        def type_style(f):
            p = f["properties"]
            code = p.get("code")
            col = PRIORITY_COLORS.get(p.get("priority"), "#9aa5a0") if by_priority else nmd_color(code)
            off_mire = code is not None and code > 220
            # No outline: neighbouring patches meet edge to edge like a continuous map
            return {"stroke": False, "weight": 0, "fillColor": col,
                    "fillOpacity": 0.65 if by_priority else (0.3 if off_mire else 0.6)}

        fields, aliases = ["object", "area_ha", "type", "code"], ["Object", "Area (ha)", "NMD type", "NMD code"]
        if "wetland_share" in objects["features"][0]["properties"]:
            fields += ["source_id", "wetland_share"]
            aliases += ["Your id", "NMD wetland %"]
        if "priority" in objects["features"][0]["properties"]:
            fields += ["priority", "flags", "evidence"]
            aliases += ["Priority", "Flags", "Evidence"]
        folium.GeoJson(
            objects, name=f"Mire objects by {colour_by.lower()} ({len(objects['features'])})",
            style_function=type_style,
            highlight_function=lambda f: {"stroke": True, "color": "#ffffff", "weight": 2, "fillOpacity": 0.85},
            tooltip=folium.GeoJsonTooltip(fields=fields, aliases=aliases),
        ).add_to(m)
    elif show_results:
        def obj_style(feat):
            c = PRIORITY_COLORS.get(feat["properties"]["priority"], "#555")
            return {"color": c, "weight": 2.5, "fillColor": c, "fillOpacity": 0.3}

        folium.GeoJson(
            example_objects_geojson(), name="Mire objects by priority (example)",
            style_function=obj_style,
            tooltip=folium.GeoJsonTooltip(
                fields=["object", "priority", "flags", "dominant_type", "area_ha"],
                aliases=["Object", "Priority", "Flags", "Dominant type", "Area (ha)"]),
        ).add_to(m)

    return m


def render_map(center, zoom, show_results: bool, selected_pilot: str | None, aoi: dict | None = None,
               aoi_clipped: dict | None = None, objects: dict | None = None, colour_by: str = "Vegetation type",
               key: str = "wcso_map"):
    m = build_map(center, zoom, show_results, selected_pilot, aoi, aoi_clipped)
    layer = objects_layer(objects, show_results, colour_by)
    return st_folium(m, height=520, use_container_width=True, key=key, returned_objects=["all_drawings"],
                     feature_group_to_add=layer, layer_control=folium.LayerControl(collapsed=True))


def pilot_view(pilot: str):
    p = PILOTS[pilot]
    return p["center"], p["zoom"]
