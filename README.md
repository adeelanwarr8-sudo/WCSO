# Wetland Change Screening Observatory (WCSO)

WCSO screens open mires in three Swedish pilot counties for change over eight summers, **2019–2026**, and ranks each
mire object **High, Medium, Low or None** for follow-up by IR aerial-photo interpretation and fieldwork. All analysis
runs live on Google Earth Engine; the interface is Streamlit, in English.

**Live app:** https://wscodemo.streamlit.app/

By default each object is a patch of one **NMD2023 open-wetland vegetation type**, the mapping Brockmann Geomatics
made for Naturvårdsverket, so every result also reads per vegetation type. A flag is a reason to look, not a
condition class.

## Try it in one minute

1. Step 1 → **Demo site**, then pick a county: Store Mosse (Jönköping), Koppången (Dalarna) or Tervavuoma (Norrbotten).
2. Press **▶ Run screening** (the objects are already set to NMD wetland). A run takes about 20–60 seconds.
3. Switch **Show** to **Priority** to see the ranked objects; open **Object detail** for the yearly charts.

## What it does

| Step | What happens |
|---|---|
| Study area | Drawn on the map, a Natura 2000 wetland site, a bounding box, an uploaded extent, or a demo site. Checked against the pilot county outlines, clipped to the county, 1–500 km² |
| Mire objects | Derived from NMD2023 (connected patches of one vegetation type, ≥ 5 ha by default, largest 250), or your own polygons (GeoJSON, GeoPackage, zipped shapefile, or an Earth Engine table asset such as VMI) |
| Yearly values | Per object and summer: Sentinel-2 NDVI and NDMI (Cloud Score+ masked medians), Dynamic World trees, converted and water shares, Sentinel-1 VV, and Hansen forest loss 2019–2025 in a ring round the object |
| Change | Sen's slope across the summers **and** 2019–20 against 2025–26; a flag needs both to agree |
| Flags | Conversion 3 · Encroachment 2 · Drying 2 · Edge clear-cut 2 · Open-water change 1 |
| Priority | Score ≥ 4 High · 2–3 Medium · 1 Low · 0 None · fewer than 5 usable summers and no flag: Check data |
| Outputs | Map coloured by vegetation type or priority, summary cards, ranked table, change by vegetation type, yearly charts per object, GeoJSON and CSV downloads |

Thresholds are editable in step 4 and re-rank the objects at once, without a new Earth Engine run. They are
starting values until calibration. The full method is in the app's **Method** tab and in the technical document.

**Pilot counties:** Jönköping, Dalarna and Norrbotten, one per season zone (south, central, north), all with the
same thresholds. Above the mountain boundary NMD2023 has no vegetation types, so there are no objects.

## Data and licences

| Data | Producer | Licence | Earth Engine ID / source |
|---|---|---|---|
| NMD2023 v2.1, open-wetland vegetation types | Naturvårdsverket (types mapped by Brockmann Geomatics) | CC0 | assets `wcso_nmd2023_wetland_<county>` |
| Natura 2000 sites, SCI and SPA | Naturvårdsverket (INSPIRE download) | CC0 | assets `wcso_natura2000_sci`, `wcso_natura2000_spa` |
| County boundaries, *Digitala gränser* | Statistics Sweden (SCB) | CC0 | `pilot_counties.geojson` in this repository |
| Sentinel-2 L2A | Copernicus (EU, ESA) | Free and open | `COPERNICUS/S2_SR_HARMONIZED` |
| Sentinel-1 GRD | Copernicus (EU, ESA) | Free and open | `COPERNICUS/S1_GRD` |
| Cloud Score+ | Google | CC BY 4.0 | `GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED` |
| Dynamic World V1 | Google, with National Geographic Society and World Resources Institute | CC BY 4.0 | `GOOGLE/DYNAMICWORLD/V1` |
| Global Forest Change 2000–2025 v1.13 | Hansen / UMD / Google / USGS / NASA | CC BY 4.0 | `UMD/hansen/global_forest_change_2025_v1_13` |

Attribution: *Contains modified Copernicus Sentinel data 2019–2026.* Dynamic World: *produced for the Dynamic World
Project by Google in partnership with National Geographic Society and World Resources Institute.* Hansen, M. C.,
et al. 2013. "High-Resolution Global Maps of 21st-Century Forest Cover Change." *Science* 342: 850–853.

The app holds no example data. Without an Earth Engine connection it says so and the Run button stays off.

## Files (flat layout)

```
app.py                         page layout, run flow, stale-result check, error guard
wcso_config.py                 pilot counties, demo sites, assets, years, thresholds, flags, colours, NMD classes
wcso_panels.py                 steps 1–5: study area (Natura 2000, uploads, demos), objects, season, thresholds, run
wcso_aoi.py                    study-area check, clipping and size (no Earth Engine)
wcso_io.py                     reading GeoJSON, GeoPackage and zipped shapefiles; coordinate system; Sweden bounds
wcso_ee.py                     Earth Engine sign-in, NMD wetland count, objects, the four indicator requests,
                               Natura 2000 sites, caching and plain-language error messages
wcso_change.py                 Sen's slope, start-to-end change, flags and priority (pure Python)
wcso_results.py                cards, run line, result tabs, per-type summary, charts, downloads, Method tab
wcso_map_view.py               Folium map, drawing tools, county outlines, study area, objects layer
wcso_styles.py, wcso_theme.css styling and theme
pilot_counties.geojson         Jönköping, Dalarna, Norrbotten outlines (SCB, CC0, WGS84)
WCSO_natura_wetland_sites.py   one-off Colab script: Natura 2000 sites filtered to wetland, uploaded as assets
test_ui.py                     34 automated tests (Streamlit AppTest; Earth Engine replaced by test doubles)
streamlit_config.toml          optional: copy to .streamlit/config.toml for the same theme in Streamlit settings
requirements.txt, README.md, .gitignore
```

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
pytest -q                                               # 34 tests, no Earth Engine needed
```

### Earth Engine sign-in

The app signs in with a **service-account key kept in Streamlit secrets** (Manage app → Settings → Secrets, or
`.streamlit/secrets.toml` locally, which `.gitignore` keeps out of the repository):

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

The whole key file pasted as one JSON string is also accepted (see `wcso_ee.py`). Optional:
`EE_PROJECT = "ee-adeelanwarr8"`. The service account must be able to read the NMD and Natura 2000 assets; the
**Earth Engine status** panel under step 5 shows whether the sign-in worked and which assets can be read.

### Performance and reliability

Four Earth Engine requests run side by side, so a run takes about 10–85 s (Koppången 18 s, Tervavuoma 44 s, a
483 km² box with 146 objects 85 s). Complete results are cached, so running the same area again takes under a second, for any visitor; failed or
partial results are not cached, so pressing Run again retries. A single request stops after 4 minutes, and every
error is shown in plain words with what to change.

## Limitations

Flags are proxies for change, not condition classes. NMD sometimes maps raised bogs as open land, so VMI polygons
are the backup there. The NMD2023 vegetation types have a published accuracy check only in one tile in south-east
Sweden. Hansen loss is 30 m and runs to 2025. Thresholds are starting values until calibration, in all three
counties; Norrbotten's wet aapa mires vary naturally from year to year.

Author: Adeel Anwar · Quantum Geomatics, Stockholm
