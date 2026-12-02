"""Earth Engine connection and the first live query: NMD2023 open wetland inside the study area.

Sign-in uses a service-account key kept in Streamlit secrets (never on GitHub). Accepted layouts:

    [gcp_service_account]            # or [earthengine], [ee], [ee_service_account], [service_account]
    type = "service_account"
    project_id = "..."
    private_key = "-----BEGIN PRIVATE KEY-----\\n..."
    client_email = "...@....iam.gserviceaccount.com"
    ...

or the same keys at the top level, or the whole key file pasted as one JSON string under
EE_SERVICE_ACCOUNT_JSON / EE_KEY / GOOGLE_APPLICATION_CREDENTIALS_JSON / service_account_json.
Optional: EE_PROJECT = "ee-adeelanwarr8" (the Cloud project used for Earth Engine requests).
"""
from __future__ import annotations

import json
import time

import streamlit as st

from wcso_config import EE_PROJECT, NATURA_ASSETS, NMD_CRS, NMD_SCALE, NMD_WETLAND_ASSETS, NMD_WETLAND_NAMES

TABLE_KEYS = ("gcp_service_account", "earthengine", "ee", "ee_service_account", "service_account",
              "google_service_account", "gee", "GEE")
JSON_KEYS = ("EE_SERVICE_ACCOUNT_JSON", "EE_KEY", "EE_KEY_JSON", "GOOGLE_APPLICATION_CREDENTIALS_JSON",
             "service_account_json", "ee_key", "gee_key", "GEE_KEY", "SERVICE_ACCOUNT_JSON")


# ------------------------------------------------------------------ errors and caching
EE_DEADLINE_MS = 240_000     # one Earth Engine request may take at most 4 minutes, then it fails with a clear message


class _NotCached(Exception):
    """Raised inside a cached function so that a failed or partial result is returned but NOT stored: a passing
    Earth Engine timeout must not stick for hours, and pressing Run again must try again."""

    def __init__(self, result: dict):
        super().__init__("result not cached")
        self.result = result


def _cached(ttl: int, max_entries: int):
    """st.cache_data that stores only complete results (see _NotCached). Repeat runs of the same input are instant."""
    import functools

    def deco(fn):
        inner = st.cache_data(ttl=ttl, show_spinner=False, max_entries=max_entries)(fn)

        @functools.wraps(fn)
        def outer(*args, **kwargs):
            try:
                return inner(*args, **kwargs)
            except _NotCached as exc:
                return exc.result
        outer.clear = inner.clear
        return outer
    return deco


def explain_error(exc) -> str:
    """A plain-language message for an Earth Engine (or network) error, with the technical detail at the end."""
    raw = exc if isinstance(exc, str) else f"{type(exc).__name__}: {exc}"
    low = raw.lower()
    if any(k in low for k in ("timed out", "timeout", "deadline", "computation time")):
        msg = ("Earth Engine took too long for this run. Use a smaller study area, raise the minimum object size or "
               "lower Max. objects in step 2, then press Run again.")
    elif "memory" in low:
        msg = ("Earth Engine ran out of memory for this run. Use a smaller study area, raise the minimum object size "
               "or lower Max. objects in step 2.")
    elif any(k in low for k in ("too many concurrent", "429", "quota", "rate limit", "resource exhausted",
                                "resource_exhausted")):
        msg = "Earth Engine is busy (too many requests at once). Wait a minute and press Run again."
    elif any(k in low for k in ("payload size", "request size", "request too large", "too large",
                                "accumulating over", "5000 elements")):
        msg = ("The request is too large for Earth Engine: too many or too detailed objects. Raise the minimum "
               "object size or lower Max. objects in step 2.")
    elif any(k in low for k in ("not found", "permission", "does not have access", "not authorized",
                                "access denied", "forbidden")):
        msg = ("Earth Engine could not read an asset. Check the asset id, and that the asset is shared with the "
               "service account (see Earth Engine status under step 5).")
    elif any(k in low for k in ("connection", "unavailable", "503", "502", "500 ", "reset by peer",
                                "max retries", "temporarily")):
        msg = "Earth Engine could not be reached just now. Press Run again in a moment."
    else:
        msg = "Earth Engine returned an error."
    return f"{msg} (Technical detail: {raw[:240]})"


def _secrets() -> dict:
    try:
        return {k: st.secrets[k] for k in st.secrets.keys()}
    except Exception:          # no secrets file at all (local run, tests)
        return {}


def _find_key(sec: dict) -> tuple[dict | None, str]:
    """Return (service-account key dict, where it was found)."""
    def is_key(d):
        return isinstance(d, dict) or hasattr(d, "keys")

    for name in TABLE_KEYS:
        if name in sec and is_key(sec[name]):
            d = dict(sec[name])
            if "private_key" in d and "client_email" in d:
                return d, f"[{name}]"
            for v in d.values():                      # nested: [earthengine] key_json = "..."
                if isinstance(v, str) and v.strip().startswith("{"):
                    try:
                        k = json.loads(v)
                        if "private_key" in k:
                            return k, f"[{name}] JSON string"
                    except ValueError:
                        pass
    for name in JSON_KEYS:
        if isinstance(sec.get(name), str):
            try:
                k = json.loads(sec[name])
                if "private_key" in k:
                    return k, name
            except ValueError:
                pass
    if "private_key" in sec and "client_email" in sec:
        return {k: v for k, v in sec.items() if not is_key(v)}, "top level"
    for name, v in sec.items():                        # any other table that looks like a key
        if is_key(v):
            d = dict(v)
            if "private_key" in d and "client_email" in d:
                return d, f"[{name}]"
    return None, ""


def _project(sec: dict, key: dict) -> str:
    for name in ("EE_PROJECT", "ee_project", "GEE_PROJECT", "project"):
        if isinstance(sec.get(name), str) and sec[name].strip():
            return sec[name].strip()
    for t in TABLE_KEYS:
        if t in sec and hasattr(sec[t], "keys") and isinstance(dict(sec[t]).get("ee_project"), str):
            return dict(sec[t])["ee_project"]
    return EE_PROJECT or key.get("project_id")


@st.cache_resource(show_spinner="Connecting to Earth Engine…")
def connect() -> dict:
    """Sign in once per app process. Returns a status dict; never raises."""
    sec = _secrets()
    key, where = _find_key(sec)
    if not key:
        return {"ok": False, "reason": "No service-account key found in Streamlit secrets.", "where": "",
                "secret_names": sorted(sec.keys())}
    try:
        import ee
        key = dict(key)
        key["private_key"] = key["private_key"].replace("\\n", "\n")
        creds = ee.ServiceAccountCredentials(key["client_email"], key_data=json.dumps(key))
        project = _project(sec, key)
        ee.Initialize(credentials=creds, project=project)
        ee.data.setDeadline(EE_DEADLINE_MS)
        ee.Number(1).getInfo()                         # proves the connection works
        return {"ok": True, "email": key["client_email"], "project": project, "where": where}
    except Exception as exc:                           # report, don't crash the page
        return {"ok": False, "reason": f"{type(exc).__name__}: {exc}"[:400], "where": where,
                "email": key.get("client_email", "")}


@st.cache_data(ttl=3600, show_spinner=False)
def asset_access() -> dict:
    """{county: (ok, message)} for the three NMD wetland assets."""
    import ee
    out = {}
    for county, aid in NMD_WETLAND_ASSETS.items():
        try:
            info = ee.data.getAsset(aid)
            img = ee.Image(aid)
            bands = img.bandNames().getInfo()
            out[county] = (True, f"{info.get('type', 'IMAGE').lower()} · band {bands[0] if bands else '?'}")
        except Exception as exc:
            out[county] = (False, f"{type(exc).__name__}: {exc}"[:200])
    return out


@_cached(ttl=6 * 3600, max_entries=200)
def wetland_in_area(county: str, geojson_geometry: str) -> dict:
    """Open-wetland pixels (NMD2023) by code inside the study area.

    geojson_geometry: the clipped study area as a GeoJSON geometry string (WGS84); a string so it caches.
    Returns {"by_code": {code: hectares}, "wetland_ha": .., "seconds": ..} or {"error": ..}.
    """
    import ee
    t0 = time.time()
    try:
        geom = ee.Geometry(json.loads(geojson_geometry), proj="EPSG:4326", geodesic=False)
        img = ee.Image(NMD_WETLAND_ASSETS[county]).select(0).rename("code")
        img = img.updateMask(img.gte(200).And(img.lte(228)))
        hist = img.reduceRegion(reducer=ee.Reducer.frequencyHistogram(), geometry=geom, crs=NMD_CRS,
                                scale=NMD_SCALE, maxPixels=1e9, tileScale=2).get("code").getInfo() or {}
        px_ha = NMD_SCALE * NMD_SCALE / 1e4
        by_code = {int(float(k)): v * px_ha for k, v in hist.items()}
        return {"by_code": dict(sorted(by_code.items())), "wetland_ha": sum(by_code.values()),
                "seconds": time.time() - t0}
    except Exception as exc:
        raise _NotCached({"error": explain_error(exc), "seconds": time.time() - t0})


def _features(info) -> list:
    """Features from a getInfo() result, whatever wrapper it comes in."""
    if isinstance(info, list):
        return info
    if isinstance(info, dict):
        if isinstance(info.get("features"), list):
            return info["features"]
        for k in ("value", "fc", "collection"):
            if k in info:
                return _features(info[k])
    raise ValueError(f"Unexpected Earth Engine result: {str(info)[:200]}")


@_cached(ttl=6 * 3600, max_entries=100)
def derive_objects(county: str, geojson_geometry: str, min_ha: float, max_n: int) -> dict:
    """Mire objects = connected patches of ONE NMD2023 open-wetland type inside the study area.

    Pixels with codes 200–228 are grouped into 8-connected patches of the same code (10 m, EPSG:3006), so every object
    has a single vegetation type and a mire complex is split into its type patches. Area comes from the pixel count.
    Patches below min_ha are dropped and the largest max_n are returned (WGS84 GeoJSON).
    Returns {"geojson": FeatureCollection, "n_found": .., "seconds": ..} or {"error": ..}.
    """
    import ee
    t0 = time.time()
    px_ha = NMD_SCALE * NMD_SCALE / 1e4
    try:
        geom = ee.Geometry(json.loads(geojson_geometry), "EPSG:4326", False)
        code = ee.Image(NMD_WETLAND_ASSETS[county]).select(0).toInt().rename("code")
        wet = code.gte(200).And(code.lte(228))
        vectors = code.updateMask(wet).reduceToVectors(
            reducer=ee.Reducer.countEvery(), geometry=geom, crs=NMD_CRS, scale=NMD_SCALE,
            geometryType="polygon", eightConnected=True, labelProperty="code", maxPixels=1e9, tileScale=4)
        min_px = float(min_ha) / px_ha
        big = vectors.filter(ee.Filter.gte("count", min_px)).sort("count", False)
        top = big.limit(int(max_n)).map(
            lambda f: ee.Feature(f.geometry(1).simplify(5).transform("EPSG:4326", 1),
                                 {"count": f.get("count"), "code": f.get("code")}))
        raw = _features(top.getInfo())                   # a FeatureCollection's getInfo is standard GeoJSON
        n_found = len(raw) if len(raw) < int(max_n) else int(big.size().getInfo())
        feats = []
        for i, f in enumerate(raw, start=1):
            p = f.get("properties", {})
            c = int(p["code"]) if p.get("code") is not None else None
            feats.append({"type": "Feature", "geometry": f["geometry"],
                          "properties": {"object": i, "area_ha": round(float(p.get("count") or 0) * px_ha, 1),
                                         "code": c, "type": NMD_WETLAND_NAMES.get(c, (str(c), ""))[0],
                                         "on_mire": bool(c is not None and c < 220)}})
        return {"geojson": {"type": "FeatureCollection", "features": feats}, "n_found": n_found,
                "seconds": time.time() - t0}
    except Exception as exc:
        raise _NotCached({"error": explain_error(exc), "seconds": time.time() - t0})


S2 = "COPERNICUS/S2_SR_HARMONIZED"
CSP = "GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"
CS_CLEAR = 0.60        # Cloud Score+ cs_cdf threshold (clear if ≥ 0.60)


def _summer_bands(aoi, year: int, months: tuple):
    """NDVI and NDMI medians and the clear-observation count for one summer (Sentinel-2, Cloud Score+ masked)."""
    import ee
    month_filter = ee.Filter.Or(*[ee.Filter.calendarRange(m, m, "month") for m in months]) \
        if len(months) > 1 else ee.Filter.calendarRange(months[0], months[0], "month")
    col = (ee.ImageCollection(S2).filterBounds(aoi).filterDate(f"{year}-01-01", f"{year + 1}-01-01")
           .filter(month_filter).filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 90))
           .linkCollection(ee.ImageCollection(CSP), ["cs_cdf"]))

    def prep(img):
        scl = img.select("SCL")
        clear = img.select("cs_cdf").gte(CS_CLEAR).And(scl.neq(11)).And(scl.neq(3))   # no snow, no shadow
        r = img.updateMask(clear)
        return (r.normalizedDifference(["B8", "B4"]).rename("ndvi")
                .addBands(r.normalizedDifference(["B8", "B11"]).rename("ndmi")))

    idx = col.map(prep)
    y = str(year)
    med = idx.median().rename([f"ndvi_{y}", f"ndmi_{y}"])
    nobs = idx.select("ndvi").count().rename(f"nobs_{y}")
    # Years without any scene still return all bands (masked), so the band list stays fixed
    empty = ee.Image.constant([0, 0, 0]).rename([f"ndvi_{y}", f"ndmi_{y}", f"nobs_{y}"]).updateMask(0)
    return ee.Image(ee.Algorithms.If(col.size().gt(0), med.addBands(nobs), empty))


DW = "GOOGLE/DYNAMICWORLD/V1"
S1 = "COPERNICUS/S1_GRD"
HANSEN = "UMD/hansen/global_forest_change_2025_v1_13"
HANSEN_FIRST, HANSEN_LAST = 2019, 2025
STATS_SCALE = 20       # m. Objects are ≥ 5 ha (≥ 125 pixels at 20 m); NDMI's B11 band is 20 m anyway.


def _month_filter(months: tuple):
    import ee
    return ee.Filter.Or(*[ee.Filter.calendarRange(m, m, "month") for m in months]) \
        if len(months) > 1 else ee.Filter.calendarRange(months[0], months[0], "month")


def _objects_fc(fc_in: dict):
    import ee
    return ee.FeatureCollection([
        ee.Feature(ee.Geometry(f["geometry"], "EPSG:4326", False), {"object": f["properties"]["object"]})
        for f in fc_in["features"]])


def _dw_year(aoi, year: int, months: tuple):
    """Dynamic World summer mean probabilities: converted (trees + crops + built), trees, water."""
    import ee
    col = (ee.ImageCollection(DW).filterBounds(aoi).filterDate(f"{year}-01-01", f"{year + 1}-01-01")
           .filter(_month_filter(months)))
    y = str(year)
    m = col.select(["trees", "crops", "built", "water"]).mean()
    img = (m.select("trees").add(m.select("crops")).add(m.select("built")).rename(f"conv_{y}")
           .addBands(m.select("trees").rename(f"trees_{y}")).addBands(m.select("water").rename(f"water_{y}")))
    empty = ee.Image.constant([0, 0, 0]).rename([f"conv_{y}", f"trees_{y}", f"water_{y}"]).updateMask(0)
    return ee.Image(ee.Algorithms.If(col.size().gt(0), img, empty))


def _s1_year(aoi, year: int, months: tuple):
    """Sentinel-1 IW VV summer mean backscatter (dB)."""
    import ee
    col = (ee.ImageCollection(S1).filterBounds(aoi).filterDate(f"{year}-01-01", f"{year + 1}-01-01")
           .filter(_month_filter(months)).filter(ee.Filter.eq("instrumentMode", "IW"))
           .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV")).select("VV"))
    y = str(year)
    empty = ee.Image.constant(0).rename(f"vv_{y}").updateMask(0)
    return ee.Image(ee.Algorithms.If(col.size().gt(0), col.mean().rename(f"vv_{y}"), empty))


def _rows(fc) -> dict:
    """{object: properties} from a reduceRegions result, geometry dropped before download."""
    import ee
    rows = _features(fc.map(lambda f: ee.Feature(None, f.toDictionary())).getInfo())
    return {int(r["properties"]["object"]): r["properties"] for r in rows}


def _s2_rows(fc_in, months, years):
    import ee
    objs = _objects_fc(fc_in)
    aoi = objs.geometry(10).bounds(10)
    stack = ee.Image.cat([_summer_bands(aoi, y, months) for y in years])
    return _rows(stack.reduceRegions(collection=objs, reducer=ee.Reducer.mean(), scale=STATS_SCALE,
                                     crs=NMD_CRS, tileScale=2))


def _dw_rows(fc_in, months, years):
    import ee
    objs = _objects_fc(fc_in)
    aoi = objs.geometry(10).bounds(10)
    stack = ee.Image.cat([_dw_year(aoi, y, months) for y in years])
    return _rows(stack.reduceRegions(collection=objs, reducer=ee.Reducer.mean(), scale=STATS_SCALE,
                                     crs=NMD_CRS, tileScale=2))


def _s1_rows(fc_in, months, years):
    import ee
    objs = _objects_fc(fc_in)
    aoi = objs.geometry(10).bounds(10)
    stack = ee.Image.cat([_s1_year(aoi, y, months) for y in years])
    return _rows(stack.reduceRegions(collection=objs, reducer=ee.Reducer.mean(), scale=STATS_SCALE,
                                     crs=NMD_CRS, tileScale=2))


def _edge_rows(fc_in, ring_m: int):
    """Share of the ring round each object (ring_m wide) cleared 2019–2025 (Hansen lossyear 19–25).

    Done on the raster, with no buffer polygons (buffering complex mire outlines can give geometries that Earth
    Engine cannot reproject): objects are rasterised with their number at 30 m; a ring pixel lies within ring_m
    of an object but outside all objects and belongs to the object most common round it (focal mode); one grouped
    sum then gives loss and pixel counts per ring.
    """
    import ee
    objs = _objects_fc(fc_in)
    ids = objs.reduceToImage(["object"], ee.Reducer.first()).rename("id")
    # Mode of the object numbers within ring_m, ignoring empty pixels; kept only outside the objects themselves
    near = ids.reduceNeighborhood(reducer=ee.Reducer.mode(), kernel=ee.Kernel.circle(ring_m, "meters"),
                                  skipMasked=False)
    ring_id = near.updateMask(ids.mask().Not()).rename("id").toInt()
    ly = ee.Image(HANSEN).select("lossyear")
    loss = ly.gte(HANSEN_FIRST - 2000).And(ly.lte(HANSEN_LAST - 2000)).unmask(0).rename("loss")
    img = loss.addBands(ee.Image.constant(1).rename("px")).addBands(ring_id).updateMask(ring_id.mask())
    region = objs.geometry(10).bounds(10).buffer(ring_m + 60, 10)
    groups = img.reduceRegion(reducer=ee.Reducer.sum().repeat(2).group(groupField=2, groupName="id"),
                              geometry=region, crs=NMD_CRS, scale=30, maxPixels=1e9, tileScale=2)
    out = {}
    for g in (groups.get("groups").getInfo() or []):
        loss_px, px = g["sum"]
        if px:
            out[int(g["id"])] = {"edge_loss": loss_px / px}
    return out


@_cached(ttl=12 * 3600, max_entries=50)
def screen_objects(objects_geojson: str, months: tuple, years: tuple, ring_m: int, use_s1: bool) -> dict:
    """All indicators per object, the Earth Engine requests run side by side.

    Returns {"series": {object: {year: {ndvi, ndmi, nobs, conv, trees, water, vv}}},
             "edge": {object: share of ring cleared}, "seconds": {...}, "errors": {...}}.
    Sentinel-2 is required; a failed Dynamic World, Sentinel-1 or Hansen request is reported and skipped.
    """
    from concurrent.futures import ThreadPoolExecutor
    t0 = time.time()
    fc_in = json.loads(objects_geojson)
    jobs = {"s2": (_s2_rows, (fc_in, months, years)), "dw": (_dw_rows, (fc_in, months, years)),
            "edge": (_edge_rows, (fc_in, int(ring_m)))}
    if use_s1:
        jobs["s1"] = (_s1_rows, (fc_in, months, years))

    def timed(fn, args):
        t = time.time()
        return fn(*args), time.time() - t

    out, secs, errors = {}, {}, {}
    with ThreadPoolExecutor(max_workers=len(jobs)) as ex:
        futs = {k: ex.submit(timed, fn, args) for k, (fn, args) in jobs.items()}
        for k, fut in futs.items():
            try:
                out[k], secs[k] = fut.result()
            except Exception as exc:
                errors[k] = f"{type(exc).__name__}: {exc}"[:300]
    if "s2" not in out:
        raise _NotCached({"error": explain_error(errors.get("s2", "Sentinel-2 request failed")),
                          "seconds": time.time() - t0})

    series, edge = {}, {}
    for obj, p in out["s2"].items():
        dw = out.get("dw", {}).get(obj, {})
        s1 = out.get("s1", {}).get(obj, {})
        series[obj] = {y: {"ndvi": p.get(f"ndvi_{y}"), "ndmi": p.get(f"ndmi_{y}"), "nobs": p.get(f"nobs_{y}"),
                           "conv": dw.get(f"conv_{y}"), "trees": dw.get(f"trees_{y}"),
                           "water": dw.get(f"water_{y}"), "vv": s1.get(f"vv_{y}")} for y in years}
        if "edge" in out and obj in out["edge"]:
            edge[obj] = out["edge"][obj].get("edge_loss")
    result = {"series": series, "edge": edge, "seconds": {**secs, "total": time.time() - t0},
              "errors": {k: explain_error(v) for k, v in errors.items()}, "ring_m": int(ring_m),
              "s1": bool(use_s1) and "s1" in out}
    if errors:                     # partial: shown, but not stored, so the next Run asks the failed source again
        raise _NotCached(result)
    return result



# ------------------------------------------------------------------ Natura 2000 (Naturvårdsverket assets)
NAME_FIELDS = ("NAMN", "Namn", "namn", "text", "NAME", "Name", "name", "SITENAME", "SITE_NAME", "OMRADESNAMN",
               "OBJEKTNAMN")
CODE_FIELDS = ("SITECODE", "SITE_CODE", "Sitecode", "sitecode", "KOD", "Kod", "localId", "NATURA2000", "N2000KOD",
               "NVRID", "OMRADESKOD", "ID")


@_cached(ttl=6 * 3600, max_entries=4)
def natura_layers() -> dict:
    """{asset id: {"ok": True, "kind": SCI|SPA, "name": field, "code": field} | {"ok": False, "kind", "reason"}}."""
    import ee
    out = {}
    for kind, assets in NATURA_ASSETS.items():
        for aid in ([assets] if isinstance(assets, str) else assets):
            try:
                props = ee.FeatureCollection(aid).first().propertyNames().getInfo()
                name = next((f for f in NAME_FIELDS if f in props), None)
                code = next((f for f in CODE_FIELDS if f in props), None)
                if not name:
                    out[aid] = {"ok": False, "kind": kind,
                                "reason": f"no name field (fields: {', '.join(props[:12])})"}
                else:
                    out[aid] = {"ok": True, "kind": kind, "name": name, "code": code or name,
                                "pre": "WET_PCT" in props and "WET_HA" in props}
            except Exception as exc:
                out[aid] = {"ok": False, "kind": kind, "reason": f"{type(exc).__name__}: {exc}"[:160]}
    if not all(v.get("ok") for v in out.values()):
        raise _NotCached(out)          # an unreadable layer is asked again on the next rerun, not stored for hours
    return out


@st.cache_data(ttl=24 * 3600, show_spinner=False, max_entries=20)
def natura_sites(county: str, county_geojson: str) -> list:
    """Natura 2000 sites that touch the pilot county, with their area inside the county and their open wetland.

    Returns [(label, kind, code, asset, wetland_ha, wetland_share, km2_inside)], sorted by name. A site stored as
    several features (tiles) is summed. Wetland comes from the asset's WET_HA/WET_PCT fields when present, otherwise
    it is measured from NMD2023 at 50 m.
    """
    import ee
    geom = ee.Geometry(json.loads(county_geojson), "EPSG:4326", False)
    code_img = ee.Image(NMD_WETLAND_ASSETS[county]).select(0)
    wet = code_img.gte(200).And(code_img.lte(228)).unmask(0)
    img = wet.multiply(ee.Image.pixelArea()).rename("wet").addBands(ee.Image.pixelArea().rename("area"))

    def add_inside(f):
        g = f.geometry(100)
        return f.set("a_all", g.area(100), "a_in", g.intersection(geom, 100).area(100))

    found = {}
    for aid, lay in natura_layers().items():
        if not lay.get("ok"):
            continue
        fc = ee.FeatureCollection(aid).filterBounds(geom).map(add_inside)
        if lay.get("pre"):
            cols = [lay["code"], lay["name"], "WET_HA", "WET_PCT", "a_all", "a_in"]
            rows = fc.reduceColumns(ee.Reducer.toList(len(cols)), cols).get("list").getInfo() or []
            for code, name, ha, pct, a_all, a_in in rows:
                d = found.setdefault((lay["kind"], str(code)), {"name": str(name), "asset": aid, "wet": float(ha or 0)
                                                                * 1e4, "share": float(pct or 0) / 100, "all": 0.0,
                                                                "in": 0.0})
                d["all"] += float(a_all or 0)
                d["in"] += float(a_in or 0)
            continue
        stats = img.reduceRegions(collection=fc, reducer=ee.Reducer.sum(), scale=50, crs=NMD_CRS, tileScale=4)
        cols = [lay["code"], lay["name"], "wet", "area", "a_all", "a_in"]
        rows = stats.reduceColumns(ee.Reducer.toList(len(cols)), cols).get("list").getInfo() or []
        for code, name, w, ar, a_all, a_in in rows:
            d = found.setdefault((lay["kind"], str(code)), {"name": str(name), "asset": aid, "wet": 0.0, "area": 0.0,
                                                            "all": 0.0, "in": 0.0})
            d["wet"] += float(w or 0)
            d["area"] += float(ar or 0)
            d["all"] += float(a_all or 0)
            d["in"] += float(a_in or 0)
    sites = []
    for (kind, code), d in found.items():
        share = d.get("share", d["wet"] / d["area"] if d.get("area") else 0.0)
        km2_in = d["in"] / 1e6
        same = sum(1 for (k, _), e in found.items() if k == kind and e["name"] == d["name"])
        label = f"{d['name']} · {kind}"
        if code.upper().startswith("SE"):
            label = f"{d['name']} · {code} · {kind}"
        elif same > 1:
            label = f"{d['name']} · {kind} · {code[:8]}"
        label += f" · {share:.0%} wetland · {km2_in:,.0f} km²" if km2_in >= 10 else \
            f" · {share:.0%} wetland · {km2_in:,.1f} km²"
        sites.append((label, kind, code, d["asset"], d["wet"] / 1e4, share, km2_in))
    return sorted(sites, key=lambda t: t[0].lower())


@st.cache_data(ttl=6 * 3600, show_spinner=False, max_entries=50)
def natura_geometry(asset: str, code: str) -> dict:
    """GeoJSON geometry (WGS84) of one Natura 2000 site (all its features joined), simplified to 20 m."""
    import ee
    lay = natura_layers()[asset]
    flt = [ee.Filter.eq(lay["code"], code)]
    if code.isdigit():
        flt.append(ee.Filter.eq(lay["code"], int(code)))     # numeric code fields
    sel = ee.FeatureCollection(asset).filter(ee.Filter.Or(*flt) if len(flt) > 1 else flt[0])
    return sel.geometry(10).simplify(20).transform("EPSG:4326", 1).getInfo()


@st.cache_data(ttl=6 * 3600, show_spinner=False, max_entries=20)
def natura_site_by_name(kind: str, name: str) -> dict | None:
    """GeoJSON geometry (WGS84) of the Natura 2000 site with this exact name in the SCI or SPA assets, or None."""
    import ee
    layers = natura_layers()
    for aid in NATURA_ASSETS.get(kind, []):
        lay = layers.get(aid, {})
        if not lay.get("ok"):
            continue
        sel = ee.FeatureCollection(aid).filter(ee.Filter.eq(lay["name"], name))
        if sel.size().getInfo():
            return sel.geometry(10).simplify(20).transform("EPSG:4326", 1).getInfo()
    return None


# ------------------------------------------------------------------ objects supplied by the user
def _wetland_mix(county: str, fc_in: dict) -> dict:
    """{object: (dominant NMD open-wetland code or 0, share of the object that is NMD open wetland)}."""
    import ee
    objs = _objects_fc(fc_in)
    code = ee.Image(NMD_WETLAND_ASSETS[county]).select(0).toInt().rename("code")
    wet = code.gte(200).And(code.lte(228))
    # Two single-band reductions: the property is then simply "mode" and "mean"
    modes = _rows(code.updateMask(wet).reduceRegions(collection=objs, reducer=ee.Reducer.mode(), scale=STATS_SCALE,
                                                     crs=NMD_CRS, tileScale=2))
    shares = _rows(wet.unmask(0).reduceRegions(collection=objs, reducer=ee.Reducer.mean(), scale=STATS_SCALE,
                                               crs=NMD_CRS, tileScale=2))
    rows = {k: {"code": modes.get(k, {}).get("mode"), "wet": shares.get(k, {}).get("mean")} for k in modes}
    out = {}
    for k, p in rows.items():
        c = p.get("code")
        out[k] = (int(c) if c is not None else 0, float(p.get("wet") or 0))
    return out


@_cached(ttl=6 * 3600, max_entries=50)
def objects_from_features(county: str, area_geojson: str, features_geojson: str, min_ha: float, max_n: int,
                          source: str) -> dict:
    """User objects (uploaded polygons or an Earth Engine asset already read): clipped to the study area,
    filtered by size, largest first, and given their dominant NMD vegetation type from Earth Engine.
    Same result shape as derive_objects."""
    from pyproj import Geod
    from shapely.geometry import mapping, shape
    from shapely.validation import make_valid
    t0 = time.time()
    try:
        area = make_valid(shape(json.loads(area_geojson)))
        geod = Geod(ellps="WGS84")
        kept = []
        for f in json.loads(features_geojson)["features"]:
            g = make_valid(shape(f["geometry"]))
            if not g.intersects(area):
                continue
            g = g.intersection(area)
            if g.is_empty or g.geom_type not in ("Polygon", "MultiPolygon", "GeometryCollection"):
                continue
            ha = abs(geod.geometry_area_perimeter(g)[0]) / 1e4
            if ha >= float(min_ha):
                kept.append((ha, g, f.get("properties") or {}))
        n_found = len(kept)
        kept = sorted(kept, key=lambda t: -t[0])[: int(max_n)]
        feats = [{"type": "Feature", "geometry": mapping(g),
                  "properties": {"object": i, "area_ha": round(ha, 1), "source_id": _first_id(props)}}
                 for i, (ha, g, props) in enumerate(kept, start=1)]
        fc = {"type": "FeatureCollection", "features": feats}
        mix = _wetland_mix(county, fc) if feats else {}
        for f in feats:
            c, w = mix.get(f["properties"]["object"], (0, 0.0))
            f["properties"].update(code=c, type=NMD_WETLAND_NAMES.get(c, (str(c), ""))[0],
                                   wetland_share=round(100 * w), on_mire=bool(c and c < 220))
        return {"geojson": fc, "n_found": n_found, "seconds": time.time() - t0, "source": source}
    except Exception as exc:
        raise _NotCached({"error": explain_error(exc), "seconds": time.time() - t0})


def _first_id(props: dict) -> str:
    for k in ("id", "ID", "Id", "OBJECTID", "objectid", "NAMN", "name", "NAME", "OBJEKTID", "VMI_ID", "fid"):
        if props.get(k) not in (None, "", "None", "nan"):
            return str(props[k])
    return ""


@_cached(ttl=6 * 3600, max_entries=50)
def asset_features(asset_id: str, area_geojson: str) -> dict:
    """Polygons of a user's Earth Engine table asset that touch the study area, as WGS84 GeoJSON."""
    import ee
    try:
        geom = ee.Geometry(json.loads(area_geojson), "EPSG:4326", False)
        fc = ee.FeatureCollection(asset_id).filterBounds(geom)
        n = fc.size().getInfo()
        if n > 5000:
            raise _NotCached({"error": f"{n:,} polygons of the asset touch the study area; the limit is 5,000. "
                             "Use a smaller study area."})
        fc = fc.map(lambda f: ee.Feature(f.geometry(5).transform("EPSG:4326", 1), f.toDictionary()))
        return {"geojson": fc.getInfo(), "n": n}
    except _NotCached:
        raise
    except Exception as exc:
        raise _NotCached({"error": explain_error(exc)})
