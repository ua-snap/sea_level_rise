"""EDA figures -> eda/figures/*.png.

Usage: python figures.py [name ...]   (no names = all). Names: wet_area, new_map, histogram,
       gauges, communities, rise_map, zoom
Inputs: eda/tables/*.csv, <DATA>/cache/coarse/*.npz (coarse_grids.py), the COGs (zoom only),
        Natural Earth 50 m land from the cartopy cache (map background only).
Colors: the dataviz reference palette. Scenarios are ordered, so they use an ordinal blue ramp
(light = Low, dark = High); rise vs fall uses the blue/red diverging pair.
"""

import sys
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import BoundaryNorm, LinearSegmentedColormap, ListedColormap, TwoSlopeNorm
from osgeo import gdal
from shapely.geometry import box

import slr

gdal.UseExceptions()

# ---- palette (dataviz reference instance) -------------------------------------------------
INK, INK2, MUTED = "#0b0b0b", "#52514e", "#898781"
GRID, AXIS, SURFACE = "#e1e0d9", "#c3c2b7", "#fcfcfb"
LAND, LAND_EDGE = "#ecebe6", "#c3c2b7"
SCEN_COLORS = dict(zip(slr.SCENARIOS, ["#86b6ef", "#5598e7", "#2a78d6", "#1c5cab", "#104281"]))
SCEN_SHORT = {"S030": "Low", "S050": "Int-Low", "S100": "Intermediate", "S150": "Int-High", "S200": "High"}
BLUE_SEQ = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
ORANGE = "#eb6834"
DIV_NEG, DIV_MID, DIV_POS = "#2a78d6", "#f0efec", "#e34948"   # blue = water falls, red = rises

PX_KM2 = 30.9223789666124 ** 2 / 1e6
COARSE = slr.CACHE / "coarse"
COG_DIR = slr.PREPROCESSED / "depth_cog"
NE_LAND = Path.home() / ".local/share/cartopy/shapefiles/natural_earth/physical/ne_50m_land.shp"
AK_VIEW = (-2_200_000, 1_550_000, 380_000, 2_420_000)  # EPSG:6393 x0, x1, y0, y1
RASTER_BOX = (-1_713_182, 1_492_664, 413_655, 2_346_922)

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["DejaVu Sans"], "font.size": 9,
    "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "axes.titlecolor": INK, "axes.titlesize": 10,
    "axes.titleweight": "bold", "axes.titlelocation": "left", "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE, "legend.frameon": False,
    "lines.linewidth": 1.6, "figure.dpi": 110,
})


def save(fig, name):
    slr.FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(slr.FIGURES / f"{name}.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("wrote", name)


def coarse(scen, year):
    return np.load(COARSE / f"R10_Alaska_Depth_D2022_{scen}_Y{year}.npz")


def land():
    g = gpd.read_file(NE_LAND)
    parts = [g.clip(box(-180, 50, -125, 73)), g.clip(box(165, 50, 180, 60))]
    return pd.concat(parts).to_crs(6393)


def map_axes(ax, land_gdf):
    land_gdf.plot(ax=ax, color=LAND, edgecolor=LAND_EDGE, linewidth=0.3, zorder=0)
    ax.set_xlim(AK_VIEW[:2]); ax.set_ylim(AK_VIEW[2:])
    ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
    ax.set_xlabel(""); ax.set_ylabel("")
    for s in ax.spines.values():
        s.set_visible(False)


# ---- figures -------------------------------------------------------------------------------
def fig_wet_area():
    rows = []
    for scen in slr.SCENARIOS:
        for y in range(2020, 2151, 10):
            z = coarse(scen, y)
            rows.append({"scenario_code": scen, "year": y, "wet_px": int(z["wet"].sum()),
                         "wet_km2": z["wet"].sum() * PX_KM2, "new_km2": z["new"].sum() * PX_KM2,
                         "lost_km2": z["lost"].sum() * PX_KM2})
    nl = pd.DataFrame(rows)
    nl.to_csv(slr.TABLES / "statewide_new_lost_area.csv", index=False, float_format="%.1f")
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.6), sharex=True, gridspec_kw={"wspace": 0.38})
    nudge = {"S030": -5, "S050": 5}
    for scen, c in SCEN_COLORS.items():
        a = b = nl[nl.scenario_code == scen]
        axes[0].plot(a.year, a.wet_km2 / 1000, color=c, label=SCEN_SHORT[scen])
        axes[1].plot(b.year, b.new_km2 / 1000, color=c)
        for ax, v in ((axes[0], a.wet_km2.iloc[-1] / 1000), (axes[1], b.new_km2.iloc[-1] / 1000)):
            ax.annotate(SCEN_SHORT[scen], (2150, v), xytext=(4, nudge.get(scen, 0)), textcoords="offset points",
                        va="center", fontsize=8, color=INK2)
    axes[0].set_title("All inundated land in the depth layers")
    axes[1].set_title("Newly inundated since 2020 (same scenario)")
    for ax in axes:
        ax.set_ylabel("thousand km²"); ax.set_xlim(2020, 2150); ax.set_ylim(bottom=0)
    axes[0].annotate("~17,600 km² is already 'inundated' in 2020\n(mostly flattened water bodies in the DEM)",
                     (2022, 17.6), xytext=(2030, 3), fontsize=8, color=INK2,
                     arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.6))
    axes[0].legend(loc="upper left", fontsize=8, title="Scenario", title_fontsize=8)
    save(fig, "wet_area_by_scenario")


def fig_new_map():
    lg = land()
    agg = 5  # 5 coarse cells = ~5 km
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.0), gridspec_kw={"wspace": 0.05})
    cmap = ListedColormap(BLUE_SEQ[1:])
    bounds = [0.05, 0.5, 1, 2, 5, 10, 25]
    norm = BoundaryNorm(bounds, cmap.N)
    for ax, scen in zip(axes, ["S100", "S200"]):
        z = coarse(scen, 2100)
        gt = z["geotransform"]
        n = z["new"].astype(float) * PX_KM2
        r, c = (n.shape[0] // agg) * agg, (n.shape[1] // agg) * agg
        n = n[:r, :c].reshape(r // agg, agg, c // agg, agg).sum(axis=(1, 3))
        n[n < bounds[0]] = np.nan
        ext = (gt[0], gt[0] + c * gt[1], gt[3] + r * gt[5], gt[3])
        map_axes(ax, lg)
        im = ax.imshow(n, extent=ext, cmap=cmap, norm=norm, interpolation="nearest", zorder=2)
        x0, x1, y0, y1 = RASTER_BOX
        ax.plot([x0, x1, x1, x0, x0], [y0, y0, y1, y1, y0], color=ORANGE, lw=0.8, ls="--", zorder=3)
        ax.set_title(f"Newly inundated by 2100: {SCEN_SHORT[scen]}")
    axes[0].annotate("depth-raster extent", (RASTER_BOX[0], RASTER_BOX[3]), xytext=(4, -10),
                     textcoords="offset points", color=ORANGE, fontsize=8)
    pts = pd.read_csv(slr.TABLES / "community_summary.csv")
    out = pts[pts.is_coastal & ~pts.in_raster_extent.astype(bool)]
    g = gpd.GeoDataFrame(out, geometry=gpd.points_from_xy(out.longitude, out.latitude), crs=4326).to_crs(6393)
    for ax in axes:
        ax.scatter(g.geometry.x, g.geometry.y, s=14, facecolor=ORANGE, edgecolor=SURFACE, lw=0.8, zorder=4)
    for _, p in g.iterrows():
        if p["name"] in ("Utqiaġvik", "Attu"):
            axes[0].annotate(p["name"], (p.geometry.x, p.geometry.y), xytext=(5, 3),
                             textcoords="offset points", fontsize=7.5, color=INK2)
    cb = fig.colorbar(im, ax=axes, shrink=0.7, pad=0.01, extend="max")
    cb.set_label("km² newly inundated per ~5 km cell", color=INK2)
    cb.outline.set_visible(False)
    save(fig, "map_new_inundation_2100")


def fig_histogram():
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.4))
    z20, z = coarse("S100", 2020), coarse("S100", 2100)
    e = z20["hist_edges"]
    mid = (e[:-1] + e[1:]) / 2
    axes[0].bar(mid, z20["hist"] * PX_KM2, width=0.1, color=SCEN_COLORS["S100"], lw=0)
    axes[0].set_title("Intermediate 2020: all inundated pixels")
    axes[1].bar(mid, z["hist_new"] * PX_KM2, width=0.1, color=SCEN_COLORS["S100"], lw=0)
    axes[1].set_title("Intermediate 2100: newly inundated pixels only")
    for ax in axes:
        ax.set_xlim(-20, 0); ax.set_xlabel("depth (ft, as stored: negative)"); ax.set_ylabel("km² per 0.1 ft bin")
    top = np.argsort(z20["hist"])[::-1][:3]
    for i in top:
        axes[0].annotate(f"{mid[i]:.1f} ft", (mid[i], z20["hist"][i] * PX_KM2), xytext=(-6, -2), ha="right",
                         textcoords="offset points", fontsize=7.5, color=INK2)
    save(fig, "depth_histograms")


def fig_gauges():
    d = pd.read_csv(slr.TABLES / "gauge_check.csv").dropna(subset=["epa_rise_ft"])
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.8), gridspec_kw={"width_ratios": [1, 1.25]})
    lim = (d[["noaa_rise_ft", "epa_rise_ft"]].min().min() - 0.5, d[["noaa_rise_ft", "epa_rise_ft"]].max().max() + 0.5)
    axes[0].plot(lim, lim, color=AXIS, lw=0.8, zorder=0)
    for scen, c in SCEN_COLORS.items():
        s = d[d.scenario_code == scen]
        axes[0].scatter(s.noaa_rise_ft, s.epa_rise_ft, s=16, color=c, edgecolor=SURFACE, lw=0.6,
                        label=SCEN_SHORT[scen])
    axes[0].set_xlim(lim); axes[0].set_ylim(lim); axes[0].set_aspect("equal")
    axes[0].set_xlabel("NOAA 2022 projected rise, 2020 to year (ft)")
    axes[0].set_ylabel("rise recovered from EPA layers (ft)")
    axes[0].set_title("17 gauges x 5 scenarios x 2050/2100/2150")
    axes[0].legend(fontsize=7.5, loc="upper left")
    i = d[(d.scenario_code == "S100") & (d.year == 2100)].sort_values("noaa_rise_ft")
    y = np.arange(len(i))
    axes[1].barh(y, i.noaa_rise_ft, height=0.6, color=[DIV_POS if v > 0 else DIV_NEG for v in i.noaa_rise_ft], lw=0)
    axes[1].scatter(i.epa_rise_ft, y, marker="|", s=80, color=INK, lw=1.4, zorder=3, label="EPA layers")
    axes[1].set_yticks(y, [s.title().replace("_", " ") for s in i.station], fontsize=7.5)
    axes[1].axvline(0, color=AXIS, lw=0.8)
    axes[1].set_xlabel("relative sea-level change 2020 to 2100 (ft)")
    axes[1].set_title("Intermediate, 2100: NOAA (bars) vs EPA (ticks)")
    axes[1].grid(axis="y", visible=False)
    axes[1].legend(fontsize=7.5, loc="lower right")
    save(fig, "gauge_check")


COMMUNITIES = ["Selawik", "Kotlik", "Newtok", "Mountain Village", "Napakiak", "Kipnuk",
               "Kivalina", "Shishmaref", "Bethel"]


def fig_communities():
    df = pd.read_csv(slr.PREPROCESSED / "community" / "community_inundation_long.csv")
    fig, axes = plt.subplots(3, 3, figsize=(9.5, 7), sharex=True, sharey=True)
    for ax, name in zip(axes.flat, COMMUNITIES):
        for scen in ("S050", "S100", "S200"):
            s = df[(df.name == name) & (df.scenario_code == scen)].sort_values("year")
            ax.plot(s.year, s.new_wet_km2_5km, color=SCEN_COLORS[scen], label=SCEN_SHORT[scen])
        ax.set_title(name, fontsize=9)
        ax.set_xlim(2020, 2150)
    for ax in axes[:, 0]:
        ax.set_ylabel("km² new within 5 km")
    axes[0, 0].legend(fontsize=7.5, loc="upper left")
    fig.suptitle("Newly inundated area within 5 km of the community point (vs the same scenario's 2020)",
                 x=0.01, ha="left", fontsize=10, fontweight="bold", color=INK)
    fig.tight_layout()
    save(fig, "community_new_area")


def fig_rise_map():
    lg = land()
    s = pd.read_csv(slr.TABLES / "community_summary.csv").dropna(subset=["rise_ft_int_2100"])
    g = gpd.GeoDataFrame(s, geometry=gpd.points_from_xy(s.longitude, s.latitude), crs=4326).to_crs(6393)
    fig, ax = plt.subplots(figsize=(7.5, 5.2))
    map_axes(ax, lg)
    cmap = LinearSegmentedColormap.from_list("div", [DIV_NEG, DIV_MID, DIV_POS])
    norm = TwoSlopeNorm(vcenter=0, vmin=-3, vmax=4)
    sc = ax.scatter(g.geometry.x, g.geometry.y, c=g.rise_ft_int_2100, cmap=cmap, norm=norm, s=22,
                    edgecolor=INK2, lw=0.3, zorder=3)
    cb = fig.colorbar(sc, ax=ax, shrink=0.7, pad=0.01)
    cb.set_label("relative sea-level change 2020 to 2100 (ft)", color=INK2)
    cb.outline.set_visible(False)
    for name, dx, dy in [("Skagway", 6, 4), ("Juneau", -40, -10), ("Nuiqsut", 6, 2), ("Kotzebue", 6, -6), ("Bethel", 6, -6)]:
        r = g[g.name == name]
        if len(r):
            ax.annotate(name, (r.geometry.x.iloc[0], r.geometry.y.iloc[0]), xytext=(dx, dy),
                        textcoords="offset points", fontsize=7.5, color=INK2)
    ax.set_title("Sea-level change recovered at community points, Intermediate, 2020-2100", fontsize=9)
    save(fig, "community_rise_map")


def fig_zoom(name="Kipnuk", half_km=8):
    pts = pd.read_csv(slr.POINTS_CSV)
    p = pts[pts.name == name].iloc[0]
    g = gpd.GeoSeries(gpd.points_from_xy([p.longitude], [p.latitude]), crs=4326).to_crs(6393)
    x, y = g.x[0], g.y[0]
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.9))
    for ax, (scen, year, title) in zip(axes, [("S100", 2020, "Intermediate 2020 (already 'inundated')"),
                                               ("S100", 2100, "Intermediate 2100"),
                                               ("S200", 2100, "High 2100")]):
        ds = gdal.Open(str(COG_DIR / f"R10_Alaska_Depth_D2022_{scen}_Y{year}.tif"))
        ds20 = gdal.Open(str(COG_DIR / f"R10_Alaska_Depth_D2022_{scen}_Y2020.tif"))
        gt = ds.GetGeoTransform()
        rad = int(half_km * 1000 / gt[1])
        c, r = int((x - gt[0]) // gt[1]), int((y - gt[3]) // gt[5])
        a = ds.GetRasterBand(1).ReadAsArray(c - rad, r - rad, 2 * rad + 1, 2 * rad + 1)
        a20 = ds20.GetRasterBand(1).ReadAsArray(c - rad, r - rad, 2 * rad + 1, 2 * rad + 1)
        w, w20 = np.abs(a) < 1e30, np.abs(a20) < 1e30
        img = np.zeros(a.shape)
        img[w & w20] = 1
        img[w & ~w20] = 2
        ax.imshow(np.where(img == 0, np.nan, img), cmap=ListedColormap(["#b7cbe0", BLUE_SEQ[5]]),
                  vmin=0.5, vmax=2.5, extent=(-half_km, half_km, -half_km, half_km), interpolation="nearest")
        ax.scatter([0], [0], marker="+", s=60, color=ORANGE, lw=1.5, zorder=3)
        ax.set_title(title, fontsize=9)
        ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
        ax.set_facecolor(LAND)
        if year == 2020:
            vals, cnt = np.unique(np.round(a20[w20], 2), return_counts=True)
            ax.text(0.02, 0.02, f"{cnt.max() / cnt.sum():.0%} of these pixels share one value ({vals[cnt.argmax()]:.2f} ft)",
                    transform=ax.transAxes, fontsize=7.5, color=INK, bbox=dict(fc=SURFACE, ec="none", alpha=0.85))
    from matplotlib.patches import Patch
    axes[2].legend(handles=[Patch(color="#b7cbe0", label="wet in this scenario's 2020"),
                            Patch(color=BLUE_SEQ[5], label="newly wet since 2020")],
                   loc="lower right", fontsize=7.5, frameon=True, facecolor=SURFACE, edgecolor="none")
    fig.suptitle(f"{name} (+ = community point), {2 * half_km} km window; land/dry = gray",
                 x=0.01, ha="left", fontsize=10, fontweight="bold", color=INK)
    save(fig, f"zoom_{name.lower()}")


FIGS = {"wet_area": fig_wet_area, "new_map": fig_new_map, "histogram": fig_histogram,
        "gauges": fig_gauges, "communities": fig_communities, "rise_map": fig_rise_map, "zoom": fig_zoom}

if __name__ == "__main__":
    for n in (sys.argv[1:] or FIGS):
        FIGS[n]()
