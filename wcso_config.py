"""Static settings for the WCSO interface (no Earth Engine)."""

APP_TITLE = "Wetland Change Screening Observatory"
APP_SUBTITLE = ("Satellite screening of open mires for follow-up by IR aerial-photo interpretation "
                "and fieldwork · pilot counties in Sweden")

COLORS = {
    "green": "#1f5c45",
    "green_dark": "#14402f",
    "green_light": "#e2f0e8",
    "ink": "#17201b",
    "muted": "#52615a",
    "line": "#dfe5e1",
    "bg": "#f4f6f4",
}

PRIORITY_COLORS = {
    "High": "#b03a2e",
    "Medium": "#d9822b",
    "Low": "#e8c547",
    "None": "#2e6fa8",
    "Check data": "#7f8c8d",
}
PRIORITY_ORDER = ["High", "Medium", "Low", "None", "Check data"]

# Pilot domains = county ∩ Brockmann open-wetland vegetation mapping (NMD2023 v2.1)
PILOTS = {
    "Jönköping": {"code": "06", "status": "Pilot", "zone": "south", "typed_pct": 90.3,
                  "domain_km2": 11099, "open_wetland_ha": 44264, "center": (57.52, 14.41), "zoom": 8},
    "Dalarna": {"code": "20", "status": "Pilot", "zone": "central", "typed_pct": 94.4,
                "domain_km2": 27771, "open_wetland_ha": 199094, "center": (60.97, 14.35), "zoom": 7},
    "Norrbotten": {"code": "25", "status": "Pilot", "zone": "north", "typed_pct": 94.7,
                   "domain_km2": 52986, "open_wetland_ha": 725148, "center": (66.6, 21.3), "zoom": 6},
}

# One-click demo study areas; bbox = west, south, east, north (WGS84)
DEMO_SITES = {
    # One mire-dominated Natura 2000 site per pilot county. With Earth Engine connected the demo uses the site's
    # official boundary from the Natura assets below ("natura": directive, site name); "bbox" (the site's extent)
    # is the fallback when the boundary can't be read.
    "Store Mosse (Jönköping)": {"pilot": "Jönköping", "center": (57.28, 13.95), "zoom": 12,
                                "natura": ("SCI", "Store mosse nationalpark"),
                                "bbox": (13.839, 57.216, 14.052, 57.343),
                                "note": "One of the largest raised-bog complexes in southern Sweden; national park "
                                        "and Ramsar site."},
    "Koppången (Dalarna)": {"pilot": "Dalarna", "center": (61.354, 14.795), "zoom": 11,
                            "natura": ("SCI", "Koppången"),
                            "bbox": (14.744, 61.289, 14.846, 61.418),
                            "note": "Mire and old-forest landscape north of Orsa."},
    "Tervavuoma (Norrbotten)": {"pilot": "Norrbotten", "center": (67.441, 22.902), "zoom": 11,
                                "natura": ("SCI", "Tervavuoma"),
                                "bbox": (22.764, 67.395, 23.040, 67.487),
                                "note": "Aapa-mire complex north-west of Pajala, in the north zone."},
}

# Natura 2000 wetland sites (Naturvårdsverket INSPIRE export) for the pilot counties: one asset per directive, made
# by WCSO_natura_wetland_sites.py (sites with ≥ 10 % NMD2023 open wetland; fields NAMN, KOD, DIREKTIV, LAN, WET_HA,
# WET_PCT). Other layouts still work: name and code fields are detected and wetland is then measured at run time.
_A = "projects/ee-adeelanwarr8/assets/"
NATURA_ASSETS = {
    "SCI": [_A + "wcso_natura2000_sci"],   # Habitats Directive
    "SPA": [_A + "wcso_natura2000_spa"],   # Birds Directive
}

MONTHS = {5: "May", 6: "Jun", 7: "Jul", 8: "Aug", 9: "Sep"}
SEASON_ZONES = {
    "south": {"label": "South zone, below 60°N", "best": [7, 8], "acceptable": [6, 7, 8],
              "note": "June–August is also acceptable here."},
    "central": {"label": "Central zone, 60–65°N", "best": [7, 8], "acceptable": [6, 7, 8],
                "note": "June–August is acceptable if June is snow-free."},
    "north": {"label": "North zone, above 65°N", "best": [7, 8], "acceptable": [7, 8],
              "note": "Avoid June (late snow, meltwater) and September (frost, low sun)."},
}

FLAGS = {
    "encroachment": ("Encroachment", 2),
    "drying": ("Drying", 2),
    "edge": ("Edge clear-cut", 2),
    "conversion": ("Conversion", 3),
    "water": ("Open-water change", 1),
}

DEFAULT_THRESHOLDS = {
    "dndvi_min": 0.05, "dtrees_min": 0.10, "ndvi_slope_min": 0.008,
    "dndmi_max": -0.05, "ndmi_slope_max": -0.008, "dvv_max": -1.0, "edge_loss_min": 0.05,
    "conv_min": 0.02, "dwater_abs_min": 0.05, "min_years": 5,
}

VEG_CLASSES = {
    211: ("Buskmyr", "Shrub mire"),
    212: ("Ristuvemyr", "Heath mire"),
    213: ("Fastmattemyr, mager", "Low-grass mire"),
    214: ("Fastmattemyr, frodig", "Tall-grass mire"),
    215: ("Sumpkärr", "Marsh"),
    216: ("Mjukmattemyr", "Firm moss mire"),
    217: ("Lösbottenmyr", "Wet moss mire"),
    218: ("Övrig öppen myr", "Other open mire"),
}

MAX_AOI_KM2 = 500   # largest study area for a live run (to be confirmed by a timing test in step 2)
MIN_AOI_KM2 = 1
DEFAULT_MIN_HA = 10          # smallest wetland checked by default (ha); adjustable in Advanced settings
DEFAULT_MAX_WETLANDS = 250   # most wetlands per run by default, always the largest
MAX_UPLOAD_MB = 50

# Analysis period: yearly summer composites, 2019–2026 (2018 drought summer excluded on purpose)
ANALYSIS_YEARS = list(range(2019, 2027))
START_YEARS = (2019, 2020)
END_YEARS = (2025, 2026)
HANSEN_LAST_YEAR = 2025   # latest Global Forest Change release (v1.13)
MIN_USABLE_YEARS = 5      # of 8 summers; fewer = "Check data"

# ------------------------------------------------------------------ Earth Engine (step 2b)
EE_PROJECT = "ee-adeelanwarr8"   # can be overridden by EE_PROJECT in Streamlit secrets
NMD_WETLAND_ASSETS = {           # NMD2023 v2.1 open-wetland pixels per pilot county (10 m, EPSG:3006)
    "Jönköping": "projects/ee-adeelanwarr8/assets/wcso_nmd2023_wetland_jonkoping",
    "Dalarna": "projects/ee-adeelanwarr8/assets/wcso_nmd2023_wetland_dalarna",
    "Norrbotten": "projects/ee-adeelanwarr8/assets/wcso_nmd2023_wetland_norrbotten",
}
NMD_CRS = "EPSG:3006"
NMD_SCALE = 10
# Open-wetland codes in NMD2023 v2.1: 200 no vegetation type; 211–218 on mire; 221–228 not on mire
NMD_WETLAND_NAMES = {0: ("Ej öppen våtmark i NMD", "Not NMD open wetland"),
                     200: ("Öppen våtmark, ingen vegetationstyp", "Open wetland, no vegetation type")}
for _c, (_sv, _en) in VEG_CLASSES.items():
    NMD_WETLAND_NAMES[_c] = (_sv, _en)
    NMD_WETLAND_NAMES[_c + 10] = (_sv + " (ej på myr)", _en + " type, not on mire")

# Map colours per NMD open-wetland type (chosen to stand out on aerial imagery and stay apart from each other).
# 22x "not on mire" codes use the colour of their 21x type with a dashed outline.
NMD_TYPE_COLORS = {
    0: "#8f8f8f",     # user object with no NMD open wetland inside
    200: "#e9e9e9",   # open wetland, no vegetation type
    211: "#c98b2b",   # Buskmyr
    212: "#b25fd0",   # Ristuvemyr
    213: "#35c4dc",   # Fastmattemyr, mager
    214: "#2c7fd6",   # Fastmattemyr, frodig
    215: "#78d24a",   # Sumpkärr
    216: "#f4d03f",   # Mjukmattemyr
    217: "#ff7a66",   # Lösbottenmyr
    218: "#9aa5a0",   # Övrig öppen myr
}


def nmd_color(code) -> str:
    try:
        c = int(code)
    except (TypeError, ValueError):
        return "#38d9c0"
    return NMD_TYPE_COLORS.get(c if c < 220 or c == 200 else c - 10, "#38d9c0")
