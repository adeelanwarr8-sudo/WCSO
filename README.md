# Wetland Change Screening Observatory (WCSO)

Streamlit app that screens open mires in Swedish pilot counties for change between two periods, and ranks them for
follow-up by IR aerial-photo interpretation and fieldwork. Pilots: **Jönköping** and **Dalarna**, with
**Norrbotten** as a north-zone preview, each limited to where Brockmann Geomatics mapped open-wetland vegetation
types (NMD2023 v2.1).

## Build status

| Step | Content | Status |
|---|---|---|
| 1 | User interface: panels, map with drawing tools, results tabs with example data | **Done (this version)** |
| 2 | Earth Engine sign-in; pilot domains and coverage check for drawn areas | Next |
| 3 | Satellite indicators per object (Sentinel-2, Dynamic World, Sentinel-1, Hansen) | Planned |
| 4 | Flags, scoring and ranked table from real results | Planned |
| 5 | Change by vegetation type from NMD2023 | Planned |
| 6 | Object time series, downloads from real results, deployment | Planned |

All numbers in this version are **example data** and are labelled as such in the app.

## Analysis design (fixed for version 1)

- **Years:** one summer composite per year, **2019–2026** (8 summers). 2018 is left out (extreme drought summer).
- **Change:** trend across all 8 summers (Sen's slope) **and** start (2019–2020) vs end (2025–2026); a flag needs both.
- **Season:** same months every year; July–August recommended in all zones.
- **Forest loss:** Hansen Global Forest Change, loss up to 2025.
- **Study area:** 1–500 km² per run (to be confirmed by a timing test in step 2); up to 250 objects.
- **Pilot domains:** Jönköping, Dalarna, Norrbotten (preview); chosen with the pilot buttons, not run as a whole.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The map loads Leaflet and its tiles from the internet, so it needs a network connection.

Quick look at results: step 1 → **Demo site**, step 2 → **Derive from NMD wetland**, then **▶ Run screening**.

## Study-area check (step 2a)

Every drawn polygon or bounding box is overlaid on the pilot counties (in SWEREF 99 TM) before a run:

| Study area | Result |
|---|---|
| Fully inside a pilot county | accepted; the pilot pills switch to that county |
| Partly inside | clipped to the county with the largest share; the kept part is shown solid white on the map |
| Less than 1 km² left after clipping | refused |
| Outside Jönköping, Dalarna and Norrbotten | refused |

The 1–500 km² size limit applies to the clipped area. The SCB county outlines are generalised
(about 135–260 vertices per county), so near a border the check is approximate, which is fine for screening.

## Earth Engine (step 2b)

The app signs in with a service-account key kept in **Streamlit secrets** (Manage app → Settings → Secrets),
never in the repository. The usual layout:

```toml
[gcp_service_account]
type = "service_account"
project_id = "..."
private_key_id = "..."
private_key = "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n"
client_email = "...@....iam.gserviceaccount.com"
client_id = "..."
token_uri = "https://oauth2.googleapis.com/token"
```

Other table names, or the whole key file pasted as one JSON string, are also recognised (see `wcso_ee.py`).
Optional: `EE_PROJECT = "ee-adeelanwarr8"`. The **Earth Engine status** panel under step 5 shows whether the
sign-in worked and whether the three NMD wetland assets can be read.

Live so far:
- the NMD2023 open-wetland area (by code) inside the study area (step 1 and step 2);
- **mire objects**: with “Derive from NMD wetland”, Run joins the NMD open-wetland pixels in the study area into
  patches in Earth Engine, keeps those above the minimum size (largest first, up to the object limit) and shows
  them on the map and in the table with area and dominant NMD type.

- **change 2019–2026** (phase 1): per object and summer, in four Earth Engine requests run side by side —
  Sentinel-2 NDVI/NDMI (Cloud Score+ masked), Dynamic World converted/trees/water shares, Sentinel-1 VV, and
  Hansen forest loss 2019–2025 in a ring round each object. `wcso_change.py` turns them into five flags
  (Conversion 3, Drying 2, Encroachment 2, Edge clear-cut 2, Open-water change 1), each needing the 2019–2026
  trend and the 2019–20 → 2025–26 change to agree, and a priority (score ≥ 4 High, 2–3 Medium, 1 Low).
  Thresholds (step 4) are applied in the app, so changing them needs no new Earth Engine run.

## Study areas and objects (phase 2)

Study area (step 1): draw on the map, a **Natura 2000 site** (Naturvårdsverket SCI/SPA layers uploaded to Earth
Engine as `wcso_natura2000_sci` and `wcso_natura2000_spa`, made by `WCSO_natura_wetland_sites.py` in Colab; name and code fields are
detected; a site stored as several features is joined; only sites with at least 10% NMD open wetland are listed
by default, adjustable), a bounding box, an
**uploaded extent** (GeoJSON, GeoPackage or zipped shapefile; SWEREF 99 TM or WGS84; all polygons merged), or a
**demo site** (one Natura 2000 mire per pilot county: Store Mosse, Koppången, Tervavuoma) that also sets NMD objects so one press of Run gives a live result. Every
area is clipped to the pilot county and must be 1–500 km².

Objects (step 2): derived from NMD2023, **uploaded polygons**, or an **Earth Engine table asset** such as VMI. Your
own polygons are clipped to the study area, filtered by size, and given their dominant NMD vegetation type and
NMD wetland share from Earth Engine; the change analysis is the same for all three.

## Files (flat layout)

```
app.py                    page layout and flow
wcso_config.py            pilot counties, season zones, thresholds, colours, vegetation classes
wcso_panels.py            steps 1–5 (study area, mire objects, periods and season, thresholds, run)
wcso_map_view.py          Folium map, drawing tools, drawn and clipped study area
wcso_aoi.py               study-area check: inside / clipped / outside the pilot counties
wcso_io.py                reading uploaded GeoJSON, GeoPackage and zipped shapefiles
wcso_ee.py                Earth Engine sign-in from secrets, asset check, NMD wetland count, mire objects,
                          yearly Sentinel-2, Dynamic World, Sentinel-1 and edge forest-loss values per object
wcso_change.py            Sen's slope, start-vs-end change, the five flags and priority per object
wcso_results.py           KPI cards, run line and the five result tabs
wcso_mock_data.py         example results (replaced step by step)
wcso_styles.py            styling and small HTML blocks
pilot_counties.geojson    Jönköping, Dalarna, Norrbotten outlines (SCB Digitala gränser, CC0, WGS84)
test_ui.py                smoke tests: pytest -q
wcso_theme.css            app theme (green buttons, pills, tabs, slider, checkbox), loaded by wcso_styles.py
streamlit_config.toml     optional; same colours as Streamlit settings (see below)
requirements.txt, README.md, .gitignore
```

### App theme (one folder file)

The theme comes from `wcso_theme.css`, which the app loads itself, so no folder is needed.
The 50 MB upload limit is checked in the app. `streamlit_config.toml` is optional: copied to
`.streamlit/config.toml` it also sets the theme in Streamlit's own settings.

## Data sources

- County boundaries: Statistics Sweden (SCB), *Digitala gränser*, CC0.
- Planned: NMD2023 v2.1 (Naturvårdsverket, CC0), VMI (Naturvårdsverket), Copernicus Sentinel-1/2,
  Google Dynamic World, Hansen Global Forest Change.

Author: Adeel Anwar · Quantum Geomatics, Stockholm
