"""Summarize one depth COG onto a coarse grid (32 x 32 pixels, about 990 m) for maps and checks.

For layer L (scenario S, year Y) and the same scenario's 2020 layer, writes
<DATA>/cache/coarse/<L>.npz with:
  wet        uint16  wet pixels per coarse cell in L
  new        uint16  pixels wet in L but dry in S/2020   (new inundation)
  lost       uint16  pixels wet in S/2020 but dry in L   (uplift / falling sea level)
  min_ft     float32 minimum depth per coarse cell (NaN if no wet pixel)
  hist       int64   histogram of all depths in L, bins HIST_EDGES (ft)
  hist_new   int64   same, newly wet pixels only
  min_loc    (x, y, value) of the deepest pixel (EPSG:6393)
  n_le_30, n_le_50  pixels with depth <= -30 ft / <= -50 ft

Reads the COGs from preprocessed/depth_cog (convert_depth.py), in strips of 512 rows.
Usage: python coarse_grids.py <array index 0-69 | layer name>
"""

import sys
import time

import numpy as np
from osgeo import gdal

import convert_depth as cd
import slr

gdal.UseExceptions()

AGG = 32
STRIP = 512  # rows per read; multiple of AGG and of the COG block size
HIST_EDGES = np.arange(-80.0, 0.0001, 0.1)
COG_DIR = slr.PREPROCESSED / "depth_cog"
OUT_DIR = slr.CACHE / "coarse"


def block_reduce(a, func, fill):
    """Reduce a (rows, cols) strip to (rows/AGG, ceil(cols/AGG)) blocks."""
    r, c = a.shape
    pc = -c % AGG
    if pc:
        a = np.pad(a, ((0, 0), (0, pc)), constant_values=fill)
    return func(a.reshape(r // AGG, AGG, -1, AGG), axis=(1, 3))


def main(arg):
    layer = cd.layer_names()[int(arg)] if arg.isdigit() else arg
    ref = layer.rsplit("_Y", 1)[0] + "_Y2020"  # same scenario, 2020
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    ds = gdal.Open(str(COG_DIR / f"{layer}.tif"))
    ds20 = gdal.Open(str(COG_DIR / f"{ref}.tif"))
    b, b20 = ds.GetRasterBand(1), ds20.GetRasterBand(1)
    W, H = ds.RasterXSize, ds.RasterYSize
    gt = ds.GetGeoTransform()
    nr, nc = -(-H // AGG), -(-W // AGG)
    wet = np.zeros((nr, nc), np.uint16)
    new = np.zeros((nr, nc), np.uint16)
    lost = np.zeros((nr, nc), np.uint16)
    mn = np.full((nr, nc), np.nan, np.float32)
    hist = np.zeros(len(HIST_EDGES) - 1, np.int64)
    hist_new = np.zeros_like(hist)
    best = (np.nan, np.nan, np.inf)
    n30 = n50 = 0

    for r0 in range(0, H, STRIP):
        rows = min(STRIP, H - r0)
        a = b.ReadAsArray(0, r0, W, rows)
        a20 = a if ref == layer else b20.ReadAsArray(0, r0, W, rows)
        pr = -rows % AGG
        if pr:  # pad the last strip to a whole number of coarse rows
            a = np.pad(a, ((0, pr), (0, 0)), constant_values=3.4e38)
            a20 = np.pad(a20, ((0, pr), (0, 0)), constant_values=3.4e38)
        w, w20 = np.abs(a) < 1e30, np.abs(a20) < 1e30
        if not (w.any() or w20.any()):
            continue
        cr = slice(r0 // AGG, r0 // AGG + a.shape[0] // AGG)
        wet[cr] = block_reduce(w, np.sum, False)
        new[cr] = block_reduce(w & ~w20, np.sum, False)
        lost[cr] = block_reduce(w20 & ~w, np.sum, False)
        af = np.where(w, a, np.inf).astype(np.float32)
        m = block_reduce(af, np.min, np.inf)
        mn[cr] = np.where(np.isfinite(m), m, np.nan)
        if w.any():
            v = a[w]
            hist += np.histogram(v, HIST_EDGES)[0]
            hist_new += np.histogram(a[w & ~w20], HIST_EDGES)[0]
            n30 += int((v <= -30).sum())
            n50 += int((v <= -50).sum())
            i = np.argmin(af)
            if af.flat[i] < best[2]:
                rr, cc = np.unravel_index(i, af.shape)
                best = (gt[0] + (cc + 0.5) * gt[1], gt[3] + (r0 + rr + 0.5) * gt[5], float(af.flat[i]))

    np.savez_compressed(OUT_DIR / f"{layer}.npz", wet=wet, new=new, lost=lost, min_ft=mn,
                        hist=hist, hist_new=hist_new, hist_edges=HIST_EDGES,
                        min_loc=np.array(best), n_le_30=n30, n_le_50=n50,
                        geotransform=np.array([gt[0], gt[1] * AGG, 0, gt[3], 0, gt[5] * AGG]))
    print(f"{layer}: wet={int(wet.sum())} new={int(new.sum())} lost={int(lost.sum())} "
          f"min={best} n<=-30={n30} n<=-50={n50} ({time.time() - t0:.0f} s)", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
