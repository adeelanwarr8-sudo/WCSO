"""Map with drawing tools, pilot counties, the study area and (after a run) the mire objects."""
from __future__ import annotations

import json
from pathlib import Path

import folium
from branca.element import MacroElement, Template
from folium.plugins import Draw
from pyproj import Geod
from shapely.geometry import shape
from streamlit_folium import st_folium

from wcso_config import PILOTS, PRIORITY_COLORS, nmd_color

DATA = Path(__file__).resolve().parent
_GEOD = Geod(ellps="WGS84")


STUDY_AREA_COLOR = "#ffd60a"      # bright yellow: the study area, apart from the white county outlines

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


class MapLock(MacroElement):
    """A padlock button under the zoom buttons. Click: the map freezes at the current zoom and position (no
    dragging, wheel, double-click or keyboard zoom; +/- greyed out) and the button turns red. Click again: unlocked.
    Drawing the study area still works while locked. Runs in the browser only: no Streamlit rerun."""
    _template = Template("""
{% macro script(this, kwargs) %}
(function () {
  var map = {{ this._parent.get_name() }};
  var OPEN = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.5-2"/></svg>';
  var SHUT = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>';
  var HANDLERS = ["dragging", "touchZoom", "doubleClickZoom", "scrollWheelZoom", "boxZoom", "keyboard"];
  var Lock = L.Control.extend({
    options: {position: "topleft"},
    onAdd: function (m) {
      var box = L.DomUtil.create("div", "leaflet-bar leaflet-control wcso-map-lock");
      var btn = L.DomUtil.create("a", "", box);
      btn.href = "#"; btn.setAttribute("role", "button");
      btn.setAttribute("aria-label", "Lock map view"); btn.setAttribute("aria-pressed", "false");
      btn.style.cssText = "display:flex;align-items:center;justify-content:center;color:#333;background:#fff;";
      btn.innerHTML = OPEN;
      var locked = false, minZ = m.getMinZoom(), maxZ = m.getMaxZoom();
      L.DomEvent.disableClickPropagation(box);
      L.DomEvent.disableScrollPropagation(box);
      L.DomEvent.on(btn, "click", function (e) {
        L.DomEvent.preventDefault(e);
        locked = !locked;
        HANDLERS.forEach(function (h) { if (m[h]) { locked ? m[h].disable() : m[h].enable(); } });
        if (locked) { m.setMinZoom(m.getZoom()); m.setMaxZoom(m.getZoom()); }
        else { m.setMinZoom(minZ); m.setMaxZoom(maxZ); }
        var zoom = m.getContainer().querySelector(".leaflet-control-zoom");
        if (zoom) { zoom.style.opacity = locked ? "0.35" : ""; zoom.style.pointerEvents = locked ? "none" : ""; }
        btn.innerHTML = locked ? SHUT : OPEN;
        btn.style.background = locked ? "#c0392b" : "#fff";
        btn.style.color = locked ? "#fff" : "#333";
        btn.setAttribute("aria-label", locked ? "Unlock map view" : "Lock map view");
        btn.setAttribute("aria-pressed", locked ? "true" : "false");
      });
      return box;
    }
  });
  new Lock().addTo(map);
})();
{% endmacro %}
""")


def build_map(center, zoom, selected_pilot: str | None, aoi: dict | None = None,
              aoi_clipped: dict | None = None) -> folium.Map:
    """The fixed part of the map: imagery, pilot counties, study area and drawing tools."""
    m = folium.Map(location=center, zoom_start=zoom, tiles=None, control_scale=True)
    # Base layers: only one is shown at a time (imagery first, it suits mires best)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri World Imagery", name="Esri imagery", show=True,
    ).add_to(m)
    folium.TileLayer("OpenStreetMap", name="OpenStreetMap", show=False).add_to(m)
    MapLock().add_to(m)        # padlock under the +/- buttons (added before the drawing tools, so it sits right below)

    def county_style(feat):
        name = feat["properties"]["county"]
        sel = name == selected_pilot
        preview = feat["properties"]["status"] == "preview"
        # White outlines stand out on the green imagery; the chosen county is bolder
        return {"color": "#ffffff", "weight": 3 if sel else 1.5, "opacity": 0.95 if sel else 0.7,
                "dashArray": "6 6" if preview else None, "fill": True,
                "fillColor": "#ffffff", "fillOpacity": 0.04 if sel else 0.0}

    folium.GeoJson(
        load_pilot_counties(), name="Pilot counties (SCB)",
        style_function=county_style,
        # The county outline is for orientation only: no popup, and it never catches the mouse
        interactive=False,
    ).add_to(m)

    if aoi:
        folium.GeoJson(
            aoi, name="Drawn study area",
            style_function=lambda f: {"color": STUDY_AREA_COLOR, "weight": 3, "dashArray": "8 6", "fill": True,
                                      "fillColor": STUDY_AREA_COLOR, "fillOpacity": 0.05},
        ).add_to(m)
        if aoi_clipped:
            folium.GeoJson(
                aoi_clipped, name="Study area kept (inside pilot county)",
                style_function=lambda f: {"color": STUDY_AREA_COLOR, "weight": 3, "fill": True,
                                          "fillColor": STUDY_AREA_COLOR, "fillOpacity": 0.15},
            ).add_to(m)
        b = shape(aoi["geometry"]).bounds
        m.fit_bounds([[b[1], b[0]], [b[3], b[2]]], padding=(20, 20))

    Draw(
        export=False,
        draw_options={"polyline": False, "circle": False, "marker": False, "circlemarker": False,
                      "polygon": {"allowIntersection": False, "shapeOptions": {"color": STUDY_AREA_COLOR, "weight": 3,
                                                                              "dashArray": "8 6"}},
                      "rectangle": {"shapeOptions": {"color": STUDY_AREA_COLOR, "weight": 3, "dashArray": "8 6"}}},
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


def objects_layer(objects: dict | None, colour_by: str) -> folium.FeatureGroup:
    """The only part of the map that changes after a run. Passed to st_folium as feature_group_to_add, so a
    change of colouring or results updates these polygons in place: the base map is not rebuilt, and the
    user's zoom and position are kept."""
    m = folium.FeatureGroup(name="Wetlands")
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

        fields, aliases = ["object", "area_ha", "type", "code"], ["Wetland", "Area (ha)", "NMD type", "NMD code"]
        if "wetland_share" in objects["features"][0]["properties"]:
            fields += ["source_id", "wetland_share"]
            aliases += ["Your id", "NMD wetland %"]
        if "priority" in objects["features"][0]["properties"]:
            fields += ["priority", "flags", "evidence"]
            aliases += ["Priority", "Flags", "Evidence"]
        folium.GeoJson(
            objects, name=f"Wetlands by {colour_by.lower()} ({len(objects['features'])})",
            style_function=type_style,
            highlight_function=lambda f: {"stroke": True, "color": "#ffffff", "weight": 2, "fillOpacity": 0.85},
            tooltip=folium.GeoJsonTooltip(fields=fields, aliases=aliases),
        ).add_to(m)

    return m


def render_map(center, zoom, selected_pilot: str | None, aoi: dict | None = None,
               aoi_clipped: dict | None = None, objects: dict | None = None, colour_by: str = "Vegetation type",
               key: str = "wcso_map"):
    m = build_map(center, zoom, selected_pilot, aoi, aoi_clipped)
    layer = objects_layer(objects, colour_by)
    return st_folium(m, height=520, use_container_width=True, key=key, returned_objects=["all_drawings"],
                     feature_group_to_add=layer, layer_control=folium.LayerControl(collapsed=True))


def pilot_view(pilot: str):
    p = PILOTS[pilot]
    return p["center"], p["zoom"]
