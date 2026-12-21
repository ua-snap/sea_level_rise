"""Community-level inundation metrics for every SNAP Alaska point and all 70 scenario/year layers.

Raw depth at a point overstates sea-level-rise flooding, because flat DEM surfaces (lakes,
lagoons, channels) are already "wet" in 2020 (DATA_ISSUES.md #5). So besides raw depth, this
reports NEW inundation relative to the same scenario's 2020 layer.

Per (point, scenario, year):
  in_raster_extent        point lies inside the depth-raster grid (DATA_ISSUES.md #4)
  depth_ft                raw depth at the point pixel (negative ft; NaN = dry/nodata)
  wet / wet_2020          point pixel wet in this layer / in the same scenario's 2020 layer
  wet_km2_{1,5}km         wet area within 1 km / 5 km of the point
  new_wet_km2_{1,5}km     area wet in this layer but dry in the same scenario's 2020 layer
  rise_since_2020_ft      local relative sea-level change since 2020, recovered as
                          median(depth_2020 - depth_Y) over pixels wet in both within 5 km
                          (positive = higher water). NaN if no such pixels.
  n_px_rise               number of pixels behind rise_since_2020_ft
  in_area_polygon         point falls inside the published inundation-extent polygon
                          (includes open water; available outside the raster grid)
  in_analysis_area_approx point within 160.9 km (100 mi) of the ocean, per the CSV. Outside
                          the paper's analysis area, nodata means "not analysed", not "dry".

Writes <DATA>/preprocessed/community/community_inundation_long.csv
Usage: python community_inundation.py [n_workers]
Requires GDAL <= 3.12 (DATA_ISSUES.md #1).
"""

import sys
import time
from multiprocessing import Pool

import geopandas as gpd
import numpy as np
import pandas as pd
from osgeo import gdal

import slr

gdal.UseExceptions()

YEARS = list(range(2020, 2151, 10))
RADII_M = {"1km": 1000.0, "5km": 5000.0}
OUT_DIR = slr.PREPROCESSED / "community"


def depth_layer(scen, year):
    return f"R10_Alaska_Depth_D2022_{scen}_Y{year}"


def area_layer(scen, year):
    return f"R10_Alaska_Area_D2022_{scen}_Y{year}"


def load_points():
    pts = pd.read_csv(slr.POINTS_CSV)
    g = gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts.longitude, pts.latitude), crs=4326).to_crs(6393)
    g["x"], g["y"] = g.geometry.x, g.geometry.y
    return g


def read_window(band, gt, x, y, rad_px, W, H):
    """Window of +/- rad_px around (x, y), padded with NaN where it runs off the grid.
    Returns (array, (row, col) of the point inside the array) or None if the point is off-grid."""
    col = int(np.floor((x - gt[0]) / gt[1]))
    row = int(np.floor((y - gt[3]) / gt[5]))
    if not (0 <= col < W and 0 <= row < H):
        return None
    size = 2 * rad_px + 1
    out = np.full((size, size), np.nan, dtype="float64")
    c0, r0 = col - rad_px, row - rad_px
    cc0, rr0 = max(c0, 0), max(r0, 0)
    cc1, rr1 = min(c0 + size, W), min(r0 + size, H)
    a = band.ReadAsArray(cc0, rr0, cc1 - cc0, rr1 - rr0).astype("float64")
    a[~(np.abs(a) < 1e30)] = np.nan
    out[rr0 - r0:rr1 - r0, cc0 - c0:cc1 - c0] = a
    return out


def scenario_worker(scen):
    """All points x all years for one scenario, from the depth rasters."""
    t0 = time.time()
    pts = load_points()
    dsets = {y: gdal.Open(f'OpenFileGDB:"{slr.AK_2022_GDB}":{depth_layer(scen, y)}') for y in YEARS}
    ref = dsets[2020]
    W, H, gt = ref.RasterXSize, ref.RasterYSize, ref.GetGeoTransform()
    px = gt[1]
    px_km2 = px * px / 1e6
    rad_px = int(np.ceil(RADII_M["5km"] / px))
    yy, xx = np.mgrid[-rad_px:rad_px + 1, -rad_px:rad_px + 1]
    dist = np.hypot(xx, yy) * px
    masks = {k: dist <= r for k, r in RADII_M.items()}
    bands = {y: d.GetRasterBand(1) for y, d in dsets.items()}

    rows = []
    for _, p in pts.iterrows():
        base = {"id": p["id"], "name": p["name"], "scenario_code": scen}
        w2020 = read_window(bands[2020], gt, p.x, p.y, rad_px, W, H)
        if w2020 is None:
            rows += [{**base, "year": y, "in_raster_extent": False} for y in YEARS]
            continue
        wet20 = np.isfinite(w2020)
        for y in YEARS:
            a = w2020 if y == 2020 else read_window(bands[y], gt, p.x, p.y, rad_px, W, H)
            wet = np.isfinite(a)
            new = wet & ~wet20
            both = wet & wet20
            d = a[rad_px, rad_px]
            rec = {**base, "year": y, "in_raster_extent": True,
                   "depth_ft": d, "wet": bool(np.isfinite(d)), "wet_2020": bool(wet20[rad_px, rad_px])}
            for k, m in masks.items():
                rec[f"wet_km2_{k}"] = (wet & m).sum() * px_km2
                rec[f"new_wet_km2_{k}"] = (new & m).sum() * px_km2
            sel = both & masks["5km"]
            rec["n_px_rise"] = int(sel.sum())
            rec["rise_since_2020_ft"] = float(np.median(w2020[sel] - a[sel])) if sel.any() else np.nan
            rows.append(rec)
    print(f"{scen}: {len(rows)} rows in {time.time() - t0:.0f} s", flush=True)
    return pd.DataFrame(rows)


def polygon_worker(layer_key):
    """Point-in-polygon for one Area layer (works outside the raster grid too)."""
    scen, year = layer_key
    pts = load_points()
    poly = gpd.read_file(slr.AK_2022_GDB, layer=area_layer(scen, year), engine="pyogrio")
    hit = gpd.sjoin(pts[["id", "geometry"]], poly[["geometry"]], how="left", predicate="within")
    inside = hit.groupby("id")["index_right"].apply(lambda s: s.notna().any())
    return pd.DataFrame({"id": inside.index, "scenario_code": scen, "year": year, "in_area_polygon": inside.values})


def main(n_workers):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with Pool(n_workers) as pool:
        ras = pool.map_async(scenario_worker, list(slr.SCENARIOS))
        pol = pool.map_async(polygon_worker, [(s, y) for s in slr.SCENARIOS for y in YEARS])
        df = pd.concat(ras.get(), ignore_index=True)
        poly = pd.concat(pol.get(), ignore_index=True)
    df = df.merge(poly, on=["id", "scenario_code", "year"], how="left")
    pts = load_points()[["id", "region", "latitude", "longitude", "is_coastal", "km_distance_to_ocean"]]
    df = pts.merge(df, on="id", how="right")
    df["scenario_label"] = df["scenario_code"].map(slr.SCENARIOS)
    # The paper's analysis area runs 100 mi (160.9 km) landward of the state shoreline. Beyond it,
    # nodata means "not analysed", not "dry". Approximated with the CSV's distance to ocean.
    df["in_analysis_area_approx"] = df["km_distance_to_ocean"] <= 160.9
    out = OUT_DIR / "community_inundation_long.csv"
    df.to_csv(out, index=False, float_format="%.4f")
    print(f"wrote {out}: {len(df)} rows, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8)
