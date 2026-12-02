# WCSO · Natura 2000 wetland sites for the pilot counties  (run in Google Colab)
# Reads the six uploaded Naturvårdsverket assets (SCI_/SPA_ JONKOPING, DALARNAS, NORRBOTTENS; their names are swapped,
# see SOURCE_PREFIX), measures each site's
# NMD2023 open wetland (codes 200–228, at 50 m), keeps sites with at least MIN_SHARE open wetland, and exports
# two assets:  wcso_natura2000_sci  and  wcso_natura2000_spa
# Fields: NAMN, KOD, DIREKTIV (SCI/SPA), LAN, WET_HA (open wetland, ha), WET_PCT (share of the site, 0–100).
# Whole sites are kept (not cut to their wetland pixels). A site stored as several features (tiles) keeps all of them.

import ee
ee.Authenticate()
ee.Initialize(project="ee-adeelanwarr8")

# Rerun: remove the two assets made by the first run (directive labels were swapped), so the exports can write again
for k in ("sci", "spa"):
    try:
        ee.data.deleteAsset(f"projects/ee-adeelanwarr8/assets/wcso_natura2000_{k}")
        print("deleted old", k)
    except Exception as exc:
        print("nothing to delete for", k, "-", str(exc)[:80])

A = "projects/ee-adeelanwarr8/assets/"
MIN_SHARE = 0.10                      # keep sites with at least 10 % NMD open wetland
COUNTIES = {                          # asset suffix -> (county name, NMD wetland asset)
    "JONKOPING":   ("Jönköping",  A + "wcso_nmd2023_wetland_jonkoping"),
    "DALARNAS":    ("Dalarna",    A + "wcso_nmd2023_wetland_dalarna"),
    "NORRBOTTENS": ("Norrbotten", A + "wcso_nmd2023_wetland_norrbotten"),
}
NAME_FIELDS = ["NAMN", "text", "NAME", "Namn", "SITENAME"]
CODE_FIELDS = ["KOD", "localId", "SITECODE", "SITE_CODE", "ID"]

# The uploaded assets were named the wrong way round: the files called SPA_* hold the Habitats Directive (SCI)
# sites, the files called SCI_* hold the Birds Directive (SPA) sites. (Check: Torne och Kalix älvsystem,
# SE0820430, is an SCI/SAC and sits in SPA_NORRBOTTENS; SCI sites also far outnumber SPA sites in Sweden.)
SOURCE_PREFIX = {"SCI": "SPA_", "SPA": "SCI_"}


def fields(fc):
    props = fc.first().propertyNames().getInfo()
    name = next(f for f in NAME_FIELDS if f in props)
    code = next((f for f in CODE_FIELDS if f in props), name)
    return name, code


summary = []
for kind in ["SCI", "SPA"]:
    parts = []
    for key, (lan, nmd_asset) in COUNTIES.items():
        aid = f"{A}{SOURCE_PREFIX[kind]}{key}"
        fc = ee.FeatureCollection(aid)
        name_f, code_f = fields(fc)

        code_img = ee.Image(nmd_asset).select(0)
        wet = code_img.gte(200).And(code_img.lte(228)).unmask(0)
        img = wet.multiply(ee.Image.pixelArea()).rename("wet").addBands(ee.Image.pixelArea().rename("area"))
        stats = img.reduceRegions(collection=fc, reducer=ee.Reducer.sum(), scale=50, crs="EPSG:3006", tileScale=4)

        # sum per site (a site may be several features) on the client: one small list
        rows = stats.reduceColumns(ee.Reducer.toList(4), [code_f, name_f, "wet", "area"]).get("list").getInfo()
        per_site = {}
        for code, name, w, ar in rows:
            d = per_site.setdefault(str(code), {"name": name, "wet": 0.0, "area": 0.0})
            d["wet"] += w or 0
            d["area"] += ar or 0
        keep = {c: d for c, d in per_site.items() if d["area"] and d["wet"] / d["area"] >= MIN_SHARE}
        summary.append((kind, lan, len(per_site), len(keep)))
        print(f"{kind} {lan}: {len(keep)} of {len(per_site)} sites have ≥ {MIN_SHARE:.0%} open wetland")
        if not keep:
            continue

        info = ee.Dictionary({c: [round(d["wet"] / 1e4, 1), round(100 * d["wet"] / d["area"], 1)]
                              for c, d in keep.items()})
        sel = fc.filter(ee.Filter.inList(code_f, list(keep.keys())))

        def tidy(f, code_f=code_f, name_f=name_f, info=info, kind=kind, lan=lan):
            c = ee.String(f.get(code_f))
            v = ee.List(info.get(c))
            return ee.Feature(f.geometry(), {"NAMN": f.get(name_f), "KOD": c, "DIREKTIV": kind, "LAN": lan,
                                             "WET_HA": v.get(0), "WET_PCT": v.get(1)})
        parts.append(sel.map(tidy))

    out = ee.FeatureCollection(parts).flatten()
    task = ee.batch.Export.table.toAsset(collection=out, description=f"wcso_natura2000_{kind.lower()}",
                                         assetId=f"{A}wcso_natura2000_{kind.lower()}")
    task.start()
    print(f"Export started: {A}wcso_natura2000_{kind.lower()}  (follow it in the Tasks tab)")

print("\nSummary")
for kind, lan, n_all, n_keep in summary:
    print(f"  {kind} {lan:<11} {n_keep:>4} of {n_all:>4} sites kept")
