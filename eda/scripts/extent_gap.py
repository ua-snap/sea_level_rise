"""DATA_ISSUES #4: what the layers contain beyond the depth-raster grid (Utqiagvik, western Aleutians).

Clips the High/2100 Area polygons to a window around Utqiagvik and one around Attu/Shemya, caches
the clipped pieces to <DATA>/cache/extent_gap/*.gpkg (slow: each layer is a few huge multipolygons,
so run the first time as a Slurm job, jobs/extent_gap.sbatch), prints polygon area north and south
of the raster's top edge near Utqiagvik, and draws eda/figures/extent_gap.png.
"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import geopandas as gpd
import numpy as np
import shapely
from osgeo import gdal, ogr, osr
from shapely.geometry import box

import slr

gdal.UseExceptions()
gdal.SetConfigOption("OGR_ORGANIZE_POLYGONS", "SKIP")
LAYER = "D2022_S200_Y2100"
CACHE = slr.CACHE / "extent_gap"
COG = slr.PREPROCESSED / "depth_cog" / f"R10_Alaska_Depth_{LAYER}.tif"
LAND = "/home/jdpaul3/.local/share/cartopy/shapefiles/natural_earth/physical/ne_50m_land.shp"
BLUE, ORANGE, LAND_FILL, INK = "#2a78d6", "#eb6834", "#f0efec", "#333333"
PLACES = {"utqiagvik": ("Utqiaġvik", -156.7886, 71.2906, (70e3, 70e3, 90e3, 25e3)),
          "attu": ("Attu", 173.240, 52.937, (60e3, 60e3, 35e3, 35e3))}


def to_albers(lon, lat):
    s, d = osr.SpatialReference(), osr.SpatialReference()
    s.ImportFromEPSG(4326); d.ImportFromEPSG(6393)
    for r in (s, d):
        r.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return osr.CoordinateTransformation(s, d).TransformPoint(lon, lat)[:2]


def window(key):
    _, lon, lat, (w, e, s, n) = PLACES[key]
    x, y = to_albers(lon, lat)
    return x, y, box(x - w, y - s, x + e, y + n)


def clipped_polygons(key):
    out = CACHE / f"{key}_{LAYER}.gpkg"
    if out.exists():
        return gpd.read_file(out).geometry
    _, _, bb = window(key)
    src = ogr.Open(str(slr.AK_2022_GDB))  # keep a reference: the layer dies with its dataset
    lyr = src.GetLayerByName(f"R10_Alaska_Area_{LAYER}")
    lyr.SetSpatialFilterRect(*map(float, bb.bounds))
    clip = ogr.CreateGeometryFromWkt(bb.wkt)
    geoms = [shapely.from_wkb(bytes(f.GetGeometryRef().MakeValid().Intersection(clip)
                                    .GetLinearGeometry().ExportToWkb())) for f in lyr]
    g = gpd.GeoSeries(geoms, crs=6393)
    CACHE.mkdir(parents=True, exist_ok=True)
    g.to_file(out)
    return g


def main():
    ds = gdal.Open(str(COG))
    gt = ds.GetGeoTransform()
    land = gpd.read_file(LAND).to_crs(6393)
    fig, axs = plt.subplots(1, 2, figsize=(12, 5.6), gridspec_kw={"width_ratios": [1.2, 1]})
    for ax, key in zip(axs, PLACES):
        name = PLACES[key][0]
        x, y, bb = window(key)
        X0, Y0, X1, Y1 = bb.bounds
        polys = clipped_polygons(key)
        land.clip(bb).plot(ax=ax, color=LAND_FILL, edgecolor="#b5b3ad", lw=0.6)
        polys.plot(ax=ax, color=ORANGE, lw=0, zorder=2)
        if Y0 < gt[3] and X1 > gt[0]:      # window overlaps the raster grid
            c0, c1 = max(int((X0 - gt[0]) / gt[1]), 0), int((X1 - gt[0]) / gt[1])
            r1 = int((Y0 - gt[3]) / gt[5])
            f = 4                              # display: a cell is wet if any of its f x f pixels is
            r1, c1 = r1 - r1 % f, c0 + (c1 - c0) // f * f
            a = np.abs(ds.GetRasterBand(1).ReadAsArray(c0, 0, c1 - c0, r1)) < 1e30
            m = a.reshape(r1 // f, f, -1, f).any(axis=(1, 3))
            m = np.where(m, 1.0, np.nan)
            ax.imshow(m, cmap=matplotlib.colors.ListedColormap([BLUE]), interpolation="nearest", zorder=3,
                      extent=(gt[0] + c0 * gt[1], gt[0] + (c0 + m.shape[1] * f) * gt[1],
                              gt[3] + m.shape[0] * f * gt[5], gt[3]))
            ax.axhline(gt[3], color=INK, ls="--", lw=1, zorder=4)
            ax.text(X0 + 2000, gt[3] + 1500, "top edge of depth-raster grid (~71.1° N)",
                    fontsize=9, color=INK)
            north, south = box(X0, gt[3], X1, Y1), box(X0, Y0, X1, gt[3])
            print(f"{name}: polygon km2 north of edge {polys.clip(north).area.sum() / 1e6:.1f}, "
                  f"south of edge {polys.clip(south).area.sum() / 1e6:.1f}")
        else:
            ax.text(X0 + 2000, Y0 + 2500, "outside the depth-raster grid (no depth values)",
                    fontsize=9, color=INK)
            print(f"{name}: polygon km2 in window {polys.area.sum() / 1e6:.1f} (no raster)")
        ax.plot(x, y, marker="*", color=INK, ms=12, ls="none", zorder=5)
        ax.text(x + 2500, y + 1500, name, fontsize=10, color=INK)
        ax.set_xlim(X0, X1); ax.set_ylim(Y0, Y1)
        ax.set_xticks([]); ax.set_yticks([]); ax.set_xlabel(""); ax.set_ylabel("")
    axs[0].set_title("North Slope: inland inundation stops at the grid edge", fontsize=11, loc="left")
    axs[1].set_title("Western Aleutians: shoreline band only", fontsize=11, loc="left")
    handles = [matplotlib.patches.Patch(color=BLUE, label="depth raster wet (polygons too)"),
               matplotlib.patches.Patch(color=ORANGE, label="Area polygons only (no raster)"),
               matplotlib.patches.Patch(color=LAND_FILL, ec="#b5b3ad", label="land (Natural Earth 1:50m)")]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=9)
    fig.suptitle("Area polygons and depth raster beyond the grid edge, High scenario 2100", fontsize=12, x=0.08, ha="left", y=1.0)
    fig.subplots_adjust(bottom=0.09, wspace=0.05)
    fig.savefig(slr.FIGURES / "extent_gap.png", dpi=130, bbox_inches="tight")


if __name__ == "__main__":
    main()
