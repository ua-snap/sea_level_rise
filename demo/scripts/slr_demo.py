"""Demo: query the rasdaman community coverage the way the API will, derive products, make figures and a mock API response.

Usage: slr_demo.py [OUTDIR]   (default: demo/ in the repo; basemap tiles are cached in <DATA>/cache/basemap_tiles)

1. DescribeCoverage via WCPS describe() (data-api pattern): axis encodings + community_metadata (ast.literal_eval).
2. One WCPS query per community for Low, Intermediate and High, 2020-2100 (the coverage holds 5 scenarios x
   2020-2150), encoded as netCDF with one variable per scenario.
3. Derived values: relative sea level change since 2020, newly inundated / no longer inundated area within 1 and
   5 km, point depth, decade each pixel is first inundated. Naming: API keys say "inundated"; display labels say
   "below sea level" (LABELS). Checked against eda/tables/community_summary.csv.
4. Map overlays: window reprojected EPSG:6393 -> EPSG:3857 (nearest neighbour), RGBA PNG + lat/lon bounds,
   drawn on Esri World Imagery tiles.
5. Mock API response (JSON + PNG + GeoTIFF) for one community, and a "no data" response for Utqiagvik.
"""

import ast
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import netCDF4
import numpy as np
import pandas as pd
import rasterio
from PIL import Image
from pyproj import Transformer
from rasterio.transform import Affine
from rasterio.warp import Resampling, calculate_default_transform, reproject

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "eda" / "scripts"))
import slr  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "demo"
FIG, MOCK, TILES = OUT / "figures", OUT / "mock", slr.CACHE / "basemap_tiles"
for d in (FIG, MOCK, TILES):
    d.mkdir(parents=True, exist_ok=True)

RAS = "https://zeus.snap.uaf.edu/rasdaman/ows"
COV = "slr_community_depth_test"
PX = 30.9223789666124
C = 162                                   # community pixel (row, col)
SRC_CRS, MAP_CRS = "EPSG:6393", "EPSG:3857"
DEMO = ["AK176", "AK358", "AK271", "AK96", "AK415", "AK361"]   # Kaktovik, Shishmaref, Newtok, Dillingham, Unalaska, Skagway
MOCK_ID, NODATA_ID = "AK271", "AK418"     # Newtok; Utqiagvik (modeled=False)
SCENARIOS = ["Low", "Intermediate", "High"]   # subset of the coverage's 5 (names = scenario axis encoding)
SCEN_CODES = ["S030", "S100", "S200"]          # EDA column codes
SCEN_COLORS = ["#86b6ef", "#2a78d6", "#104281"]
INT, HIGH = SCENARIOS.index("Intermediate"), SCENARIOS.index("High")
MAX_YEAR = 2100
INK, INK2, MUTED, GRID = "#0b0b0b", "#52514e", "#898781", "#e1e0d9"

# First-inundated periods (pixels not inundated in 2020). Earliest = darkest.
PERIODS = [("2030–2050", 2030, 2050, "#a51d1d"), ("2060–2080", 2060, 2080, "#e8590c"),
           ("2090–2100", 2090, 2100, "#ffd43b")]
WET2020 = ("Below sea level in 2020 (mostly existing water)", "#a5d8ff", 0.55)
DRIED = ("Above sea level by 2100 (land rising)", "#e599f7")
# Display labels for API keys (frontend uses these; also sent in the mock response)
LABELS = {"new_inundation": "Newly below sea level",
          "no_longer_inundated": "Newly above sea level",
          "first_inundated": "Year first below sea level",
          "rise": "Sea level change since 2020",
          "depth": "Depth below sea level"}
DEPTH_COLORS = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
DEPTH_BOUNDS = [0, 0.5, 1, 2, 3, 5, 8, 100]
ATTRIB = "Imagery: Esri, Maxar, Earthstar Geographics"


def get(url, binary=True):
    t0 = time.time()
    with urllib.request.urlopen(url, timeout=120) as r:
        body = r.read()
    return body, time.time() - t0


def wcps(query):
    return f"{RAS}?SERVICE=WCS&VERSION=2.1.0&REQUEST=ProcessCoverages&query={urllib.parse.quote(query)}"


# ---------------------------------------------------------------- 1. describe
def describe():
    q = f'for $c in ({COV}) return describe($c, "application/json", "outputType=GeneralGridCoverage")'
    body, dt = get(wcps(q))
    d = json.loads(body)
    md = d["metadata"]
    enc = {ax: ast.literal_eval(md["axes"][ax]["encoding"]) for ax in ("community", "scenario")}
    meta = ast.literal_eval(md["community_metadata"])
    years = [int(v) for v in next(a for a in d["domainSet"]["generalGrid"]["axis"]
                                  if a["axisLabel"] == "year")["coordinate"] if int(v) <= MAX_YEAR]
    info = {"query": q, "seconds": round(dt, 3), "bytes": len(body), "axes": d["domainSet"]["generalGrid"]["axis"],
            "band": md["bands"]["depth"], "global": {k: v for k, v in md.items()
                                                    if k not in ("bands", "axes", "community_metadata")}}
    return enc, meta, years, info


# ---------------------------------------------------------------- 2. query
def fetch(ci, scen_idx, years):
    """One WCPS query for the scenario subset: a range constructor turns each scenario slice into its own band
    ({Low: ...; Intermediate: ...; High: ...}), so non-adjacent scenario indices come back in one netCDF.
    Returns scenario x year x row x col, positive ft, NaN = dry."""
    parts = "; ".join(f"{name}: $c[community({ci}), scenario({si}), year({years[0]}:{years[-1]})]"
                      for name, si in zip(SCENARIOS, scen_idx))
    q = f'for $c in ({COV}) return encode({{ {parts} }}, "application/netcdf")'
    body, dt = get(wcps(q))
    with netCDF4.Dataset("response.nc", memory=body) as nc:
        nc.set_auto_mask(False)
        assert [int(y) for y in nc["year"][:]] == years
        cube = np.stack([nc[name][:] for name in SCENARIOS])   # each band: year x row x col
    return cube, {"query": q, "seconds": round(dt, 3), "bytes": len(body), "shape": list(cube.shape)}


# ---------------------------------------------------------------- 3. derive
yy, xx = np.mgrid[-C:C + 1, -C:C + 1]
DIST = np.hypot(yy, xx) * PX
RING = {"1km": DIST <= 1000, "5km": DIST <= 5000}
KM2 = PX * PX / 1e6


def metrics(cube, years):
    rows = []
    for s, scen in enumerate(SCENARIOS):
        w20 = cube[s, 0]
        wet20 = np.isfinite(w20)
        for y, yr in enumerate(years):
            a = cube[s, y]
            wet = np.isfinite(a)
            both = wet & wet20 & RING["5km"]
            rec = {"scenario": scen, "year": yr,
                   "depth_ft_at_point": None if np.isnan(a[C, C]) else round(float(a[C, C]), 2),
                   "rise_ft": round(float(np.median(a[both] - w20[both])), 2) if both.any() else None}
            for k, m in RING.items():
                rec[f"new_inundation_km2_{k}"] = round(float((wet & ~wet20 & m).sum() * KM2), 3)
                rec[f"no_longer_inundated_km2_{k}"] = round(float((~wet & wet20 & m).sum() * KM2), 3)
            rows.append(rec)
    return pd.DataFrame(rows)


def first_inundated(cube_s, years):
    """Year each pixel not inundated in 2020 is first inundated (0 = not by the last year, -1 = inundated in 2020)."""
    wet = np.isfinite(cube_s)
    out = np.zeros(wet.shape[1:], np.int16)
    for y in range(len(years) - 1, 0, -1):       # reverse so the earliest year wins
        out[wet[y]] = years[y]
    out[wet[0]] = -1
    return out


# ---------------------------------------------------------------- 4. maps
TO_MERC = Transformer.from_crs(SRC_CRS, MAP_CRS, always_xy=True)
TO_LL = Transformer.from_crs(MAP_CRS, "EPSG:4326", always_xy=True)
LL_TO_MERC = Transformer.from_crs("EPSG:4326", MAP_CRS, always_xy=True)


def to_map(arr, m, fill):
    """Reproject one window array (EPSG:6393) to EPSG:3857, nearest neighbour. Returns array, bounds (l,b,r,t)."""
    src_t = Affine(PX, 0, m["origin_x"], 0, -PX, m["origin_y"])
    l, t = m["origin_x"], m["origin_y"]
    r, b = l + 325 * PX, t - 325 * PX
    dst_t, w, h = calculate_default_transform(SRC_CRS, MAP_CRS, 325, 325, l, b, r, t)
    dst = np.full((h, w), fill, arr.dtype)
    reproject(arr, dst, src_transform=src_t, src_crs=SRC_CRS, dst_transform=dst_t, dst_crs=MAP_CRS,
              resampling=Resampling.nearest, src_nodata=fill, dst_nodata=fill)
    return dst, (dst_t.c, dst_t.f + dst_t.e * h, dst_t.c + dst_t.a * w, dst_t.f)


def hex_rgba(h, a=1.0):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)] + [int(255 * a)]


def rgba_first(ff, dried):
    img = np.zeros(ff.shape + (4,), np.uint8)
    img[ff == -1] = hex_rgba(WET2020[1], WET2020[2])
    for _, y0, y1, col in PERIODS:
        img[(ff >= y0) & (ff <= y1)] = hex_rgba(col)
    img[dried == 1] = hex_rgba(DRIED[1])
    return img


def rgba_depth(d):
    img = np.zeros(d.shape + (4,), np.uint8)
    for i, col in enumerate(DEPTH_COLORS):
        img[(d > DEPTH_BOUNDS[i]) & (d <= DEPTH_BOUNDS[i + 1])] = hex_rgba(col)
    img[d == 0] = hex_rgba(DEPTH_COLORS[0])      # 0 ft exactly is still wet
    return img


def window_outline(m):
    l, t = m["origin_x"], m["origin_y"]
    r, b = l + 325 * PX, t - 325 * PX
    s = np.linspace(0, 1, 50)
    xs = np.concatenate([l + (r - l) * s, np.full(50, r), r - (r - l) * s, np.full(50, l)])
    ys = np.concatenate([np.full(50, t), t - (t - b) * s, np.full(50, b), b + (t - b) * s])
    return TO_MERC.transform(xs, ys)


R = 6378137.0


def basemap(bounds, target_px=1400):
    """Mosaic Esri World Imagery tiles covering bounds (EPSG:3857). Returns image, extent (l,r,b,t)."""
    l, b, r, t = bounds
    pad = 0.06 * (r - l)                          # cover the map view's margin too
    l, b, r, t = l - pad, b - pad, r + pad, t + pad
    z = int(round(np.log2(target_px * 2 * np.pi * R / (256 * (r - l)))))
    ts = 2 * np.pi * R / 2 ** z
    x0, x1 = int((l + np.pi * R) // ts), int((r + np.pi * R) // ts)
    y0, y1 = int((np.pi * R - t) // ts), int((np.pi * R - b) // ts)
    mos = Image.new("RGB", ((x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256))
    for ty in range(y0, y1 + 1):
        for tx in range(x0, x1 + 1):
            f = TILES / f"{z}_{ty}_{tx}.jpg"
            if not f.exists():
                url = ("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/"
                       f"{z}/{ty}/{tx}")
                f.write_bytes(get(url)[0])
            mos.paste(Image.open(f).convert("RGB"), ((tx - x0) * 256, (ty - y0) * 256))
    ext = (-np.pi * R + x0 * ts, -np.pi * R + (x1 + 1) * ts, np.pi * R - (y1 + 1) * ts, np.pi * R - y0 * ts)
    a = np.asarray(mos).astype(float) / 255
    a = 0.75 * a + 0.25                           # lighten so the overlay reads
    return a, ext


def scalebar(ax, lat, km, extent):
    l, r, b, t = extent
    k = 1 / np.cos(np.radians(lat))
    x0, y0 = l + 0.05 * (r - l), b + 0.06 * (t - b)
    ax.plot([x0, x0 + km * 1000 * k], [y0, y0], color="white", lw=5, solid_capstyle="butt", zorder=6)
    ax.plot([x0, x0 + km * 1000 * k], [y0, y0], color=INK, lw=2.5, solid_capstyle="butt", zorder=7)
    ax.text(x0 + km * 500 * k, y0 + 0.025 * (t - b), f"{km} km", ha="center", va="bottom", fontsize=8.5,
            color=INK, zorder=7, bbox=dict(fc="white", ec="none", alpha=0.8, pad=1.2))


def draw_map(ax, m, img, bounds, title, bm):
    lon, lat = m["longitude"], m["latitude"]
    base, ext = bm
    ax.imshow(base, extent=ext, interpolation="bilinear", zorder=1)
    l, b, r, t = bounds
    ax.imshow(img, extent=(l, r, b, t), interpolation="nearest", zorder=2)
    ox, oy = window_outline(m)
    ax.plot(ox, oy, color="white", lw=1.2, ls=(0, (4, 3)), zorder=4)
    cx, cy = LL_TO_MERC.transform(lon, lat)
    k = 1 / np.cos(np.radians(lat))
    th = np.linspace(0, 2 * np.pi, 200)
    for rr in (1000, 5000):
        ax.plot(cx + rr * k * np.cos(th), cy + rr * k * np.sin(th), color="white", lw=0.9, alpha=0.9, zorder=4)
    ax.plot(cx, cy, marker="o", ms=7, mfc=INK, mec="white", mew=1.6, zorder=5)
    pad = 0.04 * (r - l)
    view = (l - pad, r + pad, b - pad, t + pad)
    ax.set_xlim(view[0], view[1])
    ax.set_ylim(view[2], view[3])
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color(MUTED)
        s.set_linewidth(0.6)
    ax.set_title(title, fontsize=9.5, loc="left", color=INK, linespacing=1.4)
    scalebar(ax, lat, 2, view)
    ax.text(0.99, 0.01, ATTRIB, transform=ax.transAxes, ha="right", va="bottom", fontsize=6.5, color=INK2,
            bbox=dict(fc="white", ec="none", alpha=0.75, pad=1))


def save_rgba_png(img, path):
    Image.fromarray(img, "RGBA").save(path, optimize=True)


def main():
    t_all = time.time()
    enc, meta, years, desc = describe()
    idx = {v: k for k, v in enc["community"].items()}
    scen_idx = [{v: k for k, v in enc["scenario"].items()}[s] for s in SCENARIOS]
    summary_csv = pd.read_csv(slr.TABLES / "community_summary.csv").set_index("id")
    results = {"describe": desc, "scenario_encoding": enc["scenario"], "scenarios": SCENARIOS, "scen_idx": scen_idx,
               "years": years, "communities": {}}
    first_maps, depth_maps = {}, {}

    for cid in DEMO + [NODATA_ID]:
        ci = idx[cid]
        m = meta[ci]
        cube, q = fetch(ci, scen_idx, years)
        df = metrics(cube, years)
        ff = {s: first_inundated(cube[s], years) for s in range(len(SCENARIOS))}
        point_first = {SCENARIOS[s]: (int(ff[s][C, C]) if ff[s][C, C] > 0 else None) for s in range(len(SCENARIOS))}
        # check against the EDA table (computed from the source rasters)
        chk = []
        if m["modeled"]:
            row = summary_csv.loc[cid]
            for tag, scen in (("int", "Intermediate"), ("high", "High")):
                for yr in (2050, 2100):
                    r_ = df[(df.scenario == scen) & (df.year == yr)].iloc[0]
                    for col, ours in ((f"new_km2_1km_{tag}_{yr}", r_.new_inundation_km2_1km),
                                      (f"new_km2_5km_{tag}_{yr}", r_.new_inundation_km2_5km),
                                      (f"rise_ft_{tag}_{yr}", r_.rise_ft)):
                        eda = row[col]
                        chk.append({"metric": col, "eda": None if pd.isna(eda) else round(float(eda), 3),
                                    "api": ours, "match": bool((pd.isna(eda) and ours is None) or
                                                                (ours is not None and abs(eda - ours) < 0.006))})
            for code, scen in zip(SCEN_CODES, SCENARIOS):
                eda = row[f"first_wet_{code}"]
                eda = eda if eda <= MAX_YEAR else np.nan
                ours = point_first[scen]
                chk.append({"metric": f"first_wet_{code}", "eda": None if pd.isna(eda) else int(eda), "api": ours,
                            "match": bool((pd.isna(eda) and ours is None) or eda == ours)})
        results["communities"][cid] = {"index": ci, "meta": m, "query": q, "metrics": df.to_dict("records"),
                                       "point_first_inundated": point_first, "check": chk,
                                       "n_check": len(chk), "n_match": sum(c["match"] for c in chk)}
        print(f"{cid} {m['name']}: {q['seconds']} s, {q['bytes'] / 1e6:.1f} MB, check {sum(c['match'] for c in chk)}"
              f"/{len(chk)}", flush=True)
        if not m["modeled"]:
            continue
        # overlays for Intermediate and High
        for s in (INT, HIGH):
            dried = (np.isfinite(cube[s, 0]) & ~np.isfinite(cube[s, years.index(2100)])).astype(np.int16)
            ffm, bounds = to_map(ff[s], m, np.int16(0))   # 0 = transparent
            drm, _ = to_map(dried, m, np.int16(0))
            first_maps[(cid, s)] = (rgba_first(ffm, drm), bounds)   # dried drawn on top of wet-in-2020
            d = np.nan_to_num(cube[s, years.index(2100)], nan=-1).astype(np.float32)
            dm, bounds_d = to_map(d, m, np.float32(-1))
            depth_maps[(cid, s)] = (rgba_depth(dm), bounds_d)

        if cid == MOCK_ID:
            write_mock(cid, m, cube, df, ff, years, point_first, first_maps, depth_maps, enc)

    # ------------------------------------------------ figures
    fig_overview(meta, idx)
    for cid in DEMO:
        fig_community(cid, meta[idx[cid]], first_maps, results["communities"][cid])
    fig_depth(MOCK_ID, meta[idx[MOCK_ID]], depth_maps)
    fig_curves(results)
    write_nodata_mock(meta[idx[NODATA_ID]], enc)
    results["seconds_total"] = round(time.time() - t_all, 1)
    (OUT / "demo_results.json").write_text(json.dumps(clean(results), indent=1, default=str, allow_nan=False))
    print("done", results["seconds_total"], "s")


# ---------------------------------------------------------------- figures
def legend_handles(include_dried):
    h = [Patch(fc=WET2020[1], alpha=WET2020[2], label=WET2020[0])]
    h += [Patch(fc=c, label=f"{LABELS['new_inundation']} {lab}") for lab, _, _, c in PERIODS]
    if include_dried:
        h.append(Patch(fc=DRIED[1], label=DRIED[0]))
    h += [Line2D([], [], color=MUTED, lw=1, ls=(0, (4, 3)), label="Edge of the 10 km data window"),
          Line2D([], [], color=MUTED, lw=1, label="1 km and 5 km from community")]
    return h


def fig_community(cid, m, first_maps, res):
    img_i, bounds = first_maps[(cid, INT)]
    img_h, _ = first_maps[(cid, HIGH)]
    bm = basemap(bounds)
    fig, axs = plt.subplots(1, 2, figsize=(11, 6.2))
    df = pd.DataFrame(res["metrics"])
    for ax, img, s in ((axs[0], img_i, "Intermediate"), (axs[1], img_h, "High")):
        r = df[(df.scenario == s) & (df.year == 2100)].iloc[0]
        rise = "n/a" if r.rise_ft is None or pd.isna(r.rise_ft) else f"{r.rise_ft:+.1f} ft"
        title = (f"{s} scenario\nBy 2100: sea level {rise}; within 5 km, "
                 f"{r.new_inundation_km2_5km:.2f} km² newly below sea level")
        if r.no_longer_inundated_km2_5km > 0:
            title += f"\nand {r.no_longer_inundated_km2_5km:.2f} km² newly above sea level"
        draw_map(ax, m, img, bounds, title, bm)
    dried_any = any((img[..., :3] == hex_rgba(DRIED[1])[:3]).all(-1).any() for img in (img_i, img_h))
    fig.legend(handles=legend_handles(dried_any), loc="lower center", ncol=3, frameon=False, fontsize=8.5)
    fig.suptitle(f"{m['name']} ({cid}): when each area falls below sea level", x=0.01, ha="left",
                 fontsize=12.5, color=INK)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.84, bottom=0.16, wspace=0.03)
    fig.savefig(FIG / f"map_{cid}.jpg", dpi=130, pil_kwargs={"quality": 85})
    plt.close(fig)


def fig_depth(cid, m, depth_maps):
    fig, axs = plt.subplots(1, 2, figsize=(11, 6.2))
    img_i, bounds = depth_maps[(cid, INT)]
    img_h, _ = depth_maps[(cid, HIGH)]
    bm = basemap(bounds)
    for ax, img, s in ((axs[0], img_i, "Intermediate"), (axs[1], img_h, "High")):
        draw_map(ax, m, img, bounds, f"{s} scenario, 2100", bm)
    labels = [f"{DEPTH_BOUNDS[i]}–{DEPTH_BOUNDS[i + 1]} ft" for i in range(len(DEPTH_COLORS) - 1)] + \
             [f"> {DEPTH_BOUNDS[-2]} ft"]
    h = [Patch(fc=c, label=lab) for c, lab in zip(DEPTH_COLORS, labels)]
    fig.legend(handles=h, loc="lower center", ncol=7, frameon=False, fontsize=8.5,
               title="Depth below projected local mean sea level", title_fontsize=9)
    fig.suptitle(f"{m['name']} ({cid}): depth below sea level in 2100", x=0.01, ha="left", fontsize=12.5, color=INK)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.86, bottom=0.14, wspace=0.03)
    fig.savefig(FIG / f"depth_{cid}_2100.jpg", dpi=130, pil_kwargs={"quality": 85})
    plt.close(fig)


def fig_overview(meta, idx):
    lons, lats = np.array([-169.5, -129.5]), np.array([51.0, 72.0])
    xs, ys = LL_TO_MERC.transform(lons, lats)
    bm, ext = basemap((xs[0], ys[0], xs[1], ys[1]), target_px=1100)
    fig, ax = plt.subplots(figsize=(8, 6.2))
    ax.imshow(bm, extent=ext, interpolation="bilinear")
    for cid in DEMO:
        m = meta[idx[cid]]
        x, y = LL_TO_MERC.transform(m["longitude"], m["latitude"])
        ax.plot(x, y, "o", ms=9, mfc=INK, mec="white", mew=2)
        ax.annotate(m["name"], (x, y), xytext=(8, 6), textcoords="offset points", fontsize=11, color=INK,
                    fontweight="bold", bbox=dict(fc="white", ec="none", alpha=0.85, pad=1.5))
    m = meta[idx[NODATA_ID]]
    x, y = LL_TO_MERC.transform(m["longitude"], m["latitude"])
    ax.plot(x, y, "o", ms=9, mfc="white", mec=INK, mew=2)
    ax.annotate(f"{m['name']} (not modeled by EPA)", (x, y), xytext=(8, -14), textcoords="offset points",
                fontsize=9.5, color=INK2, bbox=dict(fc="white", ec="none", alpha=0.85, pad=1.5))
    ax.set_xlim(xs[0], xs[1])
    ax.set_ylim(ys[0], ys[1])
    ax.set_xticks([])
    ax.set_yticks([])
    ax.text(0.99, 0.01, ATTRIB, transform=ax.transAxes, ha="right", va="bottom", fontsize=7, color=INK2,
            bbox=dict(fc="white", ec="none", alpha=0.75, pad=1))
    fig.tight_layout()
    fig.savefig(FIG / "overview.jpg", dpi=130, pil_kwargs={"quality": 85})
    plt.close(fig)


def fig_curves(results):
    for metric, ylab, fname in (("rise_ft", "Sea level change since 2020 (ft)", "curves_rise"),
                                ("new_inundation_km2_5km", "Newly below sea level\nwithin 5 km (km²)",
                                 "curves_new5km")):
        fig, axs = plt.subplots(2, 3, figsize=(11, 6.2), sharex=True)
        for ax, cid in zip(axs.flat, DEMO):
            r = results["communities"][cid]
            df = pd.DataFrame(r["metrics"])
            for s, col in zip(SCENARIOS, SCEN_COLORS):
                d = df[df.scenario == s]
                ax.plot(d.year, d[metric].astype(float), color=col, lw=2, label=s)
            ax.set_title(r["meta"]["name"], fontsize=10.5, loc="left", color=INK)
            if metric == "rise_ft":
                ax.axhline(0, color=MUTED, lw=0.8)
            ax.grid(axis="y", color=GRID, lw=0.7)
            ax.tick_params(colors=INK2, labelsize=8.5)
            for sp in ("top", "right"):
                ax.spines[sp].set_visible(False)
            for sp in ("left", "bottom"):
                ax.spines[sp].set_color(MUTED)
        for ax in axs[:, 0]:
            ax.set_ylabel(ylab, fontsize=9, color=INK2)
        h = [Line2D([], [], color=c, lw=2, label=s) for s, c in zip(SCENARIOS, SCEN_COLORS)]
        fig.legend(handles=h, loc="lower center", ncol=3, frameon=False, fontsize=9, title="NOAA 2022 scenario",
                   title_fontsize=9)
        fig.subplots_adjust(left=0.07, right=0.99, top=0.95, bottom=0.17, hspace=0.3, wspace=0.22)
        fig.savefig(FIG / f"{fname}.png", dpi=130)
        plt.close(fig)


# ---------------------------------------------------------------- mock API
def clean(o):
    """NaN -> None recursively, so the JSON is valid."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [clean(v) for v in o]
    if isinstance(o, float) and np.isnan(o):
        return None
    return o


def bounds_ll(bounds):
    l, b, r, t = bounds
    (w, e), (s, n) = TO_LL.transform([l, r], [b, t])
    return [[round(s, 6), round(w, 6)], [round(n, 6), round(e, 6)]]


def write_mock(cid, m, cube, df, ff, years, point_first, first_maps, depth_maps, enc):
    s = INT
    scen = SCENARIOS[s]
    stem = f"slr_community_{cid}_{scen}"
    img, bounds = first_maps[(cid, s)]
    save_rgba_png(img, MOCK / f"{stem}_first_inundated.png")
    dimg, dbounds = depth_maps[(cid, s)]
    save_rgba_png(dimg, MOCK / f"{stem}_depth_2100.png")
    # GeoTIFF of the first-inundated year, in the native grid (no resampling)
    with rasterio.open(MOCK / f"{stem}_first_inundated.tif", "w", driver="GTiff", width=325, height=325, count=1,
                       dtype="int16", crs=SRC_CRS, transform=Affine(PX, 0, m["origin_x"], 0, -PX, m["origin_y"]),
                       nodata=0, compress="deflate") as dst:
        dst.write(ff[s], 1)
        dst.update_tags(1, description="year first inundated; -1 = inundated in 2020; 0 = not inundated by 2100")
    summary = {sc: [{k: v for k, v in r.items() if k != "scenario"}
                    for r in df[df.scenario == sc].to_dict("records")] for sc in SCENARIOS}
    resp = {
        "_mock": "Mock response for frontend development. Values are real (rasdaman slr_community_depth_test); "
                 "URLs and the endpoint shape are placeholders until the API is built.",
        "request": {"endpoint": f"/slr/community/{cid}", "params": {"scenario": scen, "map_year": 2100}},
        "community": {"id": cid, "name": m["name"], "latitude": m["latitude"], "longitude": m["longitude"],
                      "modeled": True},
        "source": "EPA spatially explicit sea level rise projections (doi:10.23719/1532235), NOAA 2022 median "
                  "projections, Alaska",
        "scenarios": SCENARIOS,
        "years": years,
        "units": {"depth": "ft of water below projected local mean sea level", "area": "km2",
                  "rise": "ft of relative sea level change since 2020 (median over pixels inundated in both years "
                          "within 5 km; negative = sea level falls relative to rising land)"},
        "definitions": {
            "inundated": "below projected local mean sea level and hydrologically connected to the sea (EPA method)",
            "new_inundation_km2": "area inundated in this year but not in the same scenario's 2020 layer, within "
                                  "1 km / 5 km of the community point",
            "no_longer_inundated_km2": "area inundated in 2020 but not in this year (land rising faster than the sea)",
            "point_first_inundated": "first decade the pixel containing the community point is newly inundated; "
                                     "null = not by 2100"},
        "labels": LABELS,
        "point_first_inundated": point_first,
        "summary": summary,
        "maps": {
            "crs": "EPSG:3857",
            "bounds_note": "Leaflet L.imageOverlay bounds [[south, west], [north, east]]; the PNG is in Web Mercator. "
                           "The dashed data window inside it is rotated (EPSG:6393 grid); transparent = no data "
                           "or not inundated.",
            "first_inundated": {
                "url": f"/slr/community/{cid}/map/first_inundated.png?scenario={scen}",
                "mock_file": f"{stem}_first_inundated.png", "bounds": bounds_ll(bounds),
                "legend": [{"label": WET2020[0], "color": WET2020[1], "opacity": WET2020[2]}] +
                          [{"label": f"{LABELS['new_inundation']} {lab}", "color": c, "years": [y0, y1]}
                           for lab, y0, y1, c in PERIODS] +
                          [{"label": DRIED[0], "color": DRIED[1]}]},
            "depth": {
                "year": 2100,
                "url": f"/slr/community/{cid}/map/depth.png?scenario={scen}&year=2100",
                "mock_file": f"{stem}_depth_2100.png", "bounds": bounds_ll(dbounds),
                "legend": [{"label": f"{DEPTH_BOUNDS[i]}–{DEPTH_BOUNDS[i + 1]} ft" if i < len(DEPTH_COLORS) - 1
                            else f"> {DEPTH_BOUNDS[i]} ft", "color": c, "range_ft": [DEPTH_BOUNDS[i],
                                                                                   DEPTH_BOUNDS[i + 1]]}
                           for i, c in enumerate(DEPTH_COLORS)]},
            "data_window": {"crs": "EPSG:6393", "geotransform": [m["origin_x"], PX, 0, m["origin_y"], 0, -PX],
                            "size_px": [325, 325]},
        },
        "downloads": {"geotiff_first_inundated": {"url": f"/slr/community/{cid}/first_inundated.tif?scenario={scen}",
                                                "mock_file": f"{stem}_first_inundated.tif", "crs": "EPSG:6393"}},
    }
    (MOCK / f"{stem}.json").write_text(json.dumps(clean(resp), indent=2, ensure_ascii=False, allow_nan=False))


def write_nodata_mock(m, enc):
    resp = {
        "_mock": "Mock response for a community outside the area EPA modeled. Show 'no data', not 'no inundation'.",
        "request": {"endpoint": f"/slr/community/{m['id']}", "params": {"scenario": "Intermediate"}},
        "community": {"id": m["id"], "name": m["name"], "latitude": m["latitude"], "longitude": m["longitude"],
                      "modeled": False},
        "message": "EPA's sea level rise projections do not cover this community. No inundation data are available.",
        "summary": None, "maps": None, "downloads": None,
    }
    (MOCK / f"slr_community_{m['id']}_nodata.json").write_text(json.dumps(resp, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
