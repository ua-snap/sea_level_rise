"""Check slr_community_depth.nc against independent reads.

1. The centre pixel of every window equals the point depth from community_inundation.py
   (which read the FGDB directly), for all communities, scenarios and years.
2. Wet and newly wet (vs 2020) pixel counts within 5 km of the centre reproduce
   community_inundation.py's wet_km2_5km and new_wet_km2_5km.
3. 100 random windows equal a direct read of the COGs (negated).
4. Utqiagvik's windows are all NaN.
"""

import ast
import sys
from pathlib import Path

import netCDF4
import numpy as np
import pandas as pd
from osgeo import gdal

import build_community_coverage as b

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eda" / "scripts"))
import slr  # noqa: E402

gdal.UseExceptions()


def main():
    nc = netCDF4.Dataset(b.OUT)
    nc.set_auto_mask(False)
    depth = nc["depth"]
    meta = ast.literal_eval(nc.community_metadata)
    ids = ast.literal_eval(nc["community"].encoding)
    scen = ast.literal_eval(nc["scenario"].encoding)
    years = list(nc["year"][:])
    H = b.HALF
    long = pd.read_csv(slr.PREPROCESSED / "community" / "community_inundation_long.csv")
    long = long.set_index(["id", "scenario_code", "year"])
    codes = list(b.SCENARIOS)
    yy, xx = np.mgrid[-H:H + 1, -H:H + 1]
    disk = np.hypot(xx, yy) * b.PIXEL <= 5000
    px_km2 = b.PIXEL ** 2 / 1e6

    bad_centre = bad_counts = n = 0
    for ci, m in meta.items():
        assert ids[ci] == m["id"]
        cube = depth[ci]  # scenario x year x row x col
        if not m["modeled"]:
            assert np.isnan(cube).all(), m
            continue
        assert long.loc[(m["id"], codes[0], years[0])].in_raster_extent
        for si, code in enumerate(codes):
            wet20 = np.isfinite(cube[si, 0])
            for yi, y in enumerate(years):
                r = long.loc[(m["id"], code, y)]
                a = cube[si, yi]
                c = a[H, H]
                ok = (np.isnan(c) and np.isnan(r.depth_ft)) or abs(c + r.depth_ft) <= 5.01e-5  # the CSV rounds to 4 decimals
                bad_centre += not ok
                wet = np.isfinite(a)
                nw = round(r.wet_km2_5km / px_km2)
                nn = round(r.new_wet_km2_5km / px_km2)
                bad_counts += ((wet & disk).sum() != nw) + ((wet & ~wet20 & disk).sum() != nn)
                n += 1
    print(f"1-2. {n} community/scenario/year windows: centre mismatches {bad_centre}, "
          f"5 km count mismatches {bad_counts}")

    rng = np.random.default_rng(0)
    modeled = [i for i, m in meta.items() if m["modeled"]]
    gt = gdal.Open(str(b.COG_DIR / "R10_Alaska_Depth_D2022_S030_Y2020.tif")).GetGeoTransform()
    worst = 0.0
    for _ in range(100):
        ci, si, yi = rng.choice(modeled), rng.integers(5), rng.integers(len(years))
        m = meta[ci]
        c0 = round((m["origin_x"] - gt[0]) / gt[1])
        r0 = round((m["origin_y"] - gt[3]) / gt[5])
        ds = gdal.Open(str(b.COG_DIR / f"R10_Alaska_Depth_D2022_{codes[si]}_Y{years[yi]}.tif"))
        a = ds.GetRasterBand(1).ReadAsArray(c0, r0, b.SIZE, b.SIZE)
        ref = np.where(np.abs(a) < 1e30, -a, np.nan)
        got = depth[ci, si, yi]
        assert (np.isnan(ref) == np.isnan(got)).all(), (m["name"], codes[si], years[yi])
        worst = max(worst, float(np.nanmax(np.abs(ref - got), initial=0)))
    print(f"3. 100 random windows vs direct COG read: NaN pattern identical, max |diff| {worst}")
    print(f"4. scenarios {scen}; years {years[0]}-{years[-1]}; "
          f"unmodeled: {[m['name'] for m in meta.values() if not m['modeled']]}")
    print(f"   file {b.OUT.stat().st_size / 1e9:.2f} GB; uncompressed "
          f"{np.prod(depth.shape) * 4 / 1e9:.2f} GB; shape {depth.shape}")


if __name__ == "__main__":
    main()
