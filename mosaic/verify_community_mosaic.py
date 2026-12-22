"""Check the mosaic granules (run via jobs/verify_community_mosaic.sbatch after the build).

1. Every depth granule equals the coverage netCDF (Low/Intermediate/High x 2020-2100; NaN <-> -9999), with the
   expected size, CRS, nodata, band count and transform.
2. Every granule origin lies on EPA's canonical grid (integer pixel offset from the COG origin), so GeoServer
   mosaics them without resampling.
3. Every first-inundated granule equals the classes recomputed from its depth granule.
4. Mosaic behaviour: a GDAL VRT over all depth granules (as GeoServer's ImageMosaic stacks them) returns each of
   60 random windows unchanged, so overlapping windows agree.
5. Independent source: 40 random (community, band) windows equal the depth COGs.
6. mosaic/slr_community_mosaic.json bbox = granule bounds; modeled communities = granules.
"""

import ast
import json
import random
import subprocess
import sys
from pathlib import Path

import netCDF4
import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import from_bounds

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_community_mosaic as b  # noqa: E402

COG = b.slr.PREPROCESSED / "depth_cog"
CODE = {"Low": "S030", "Intermediate": "S100", "High": "S200"}


def main():
    nc = netCDF4.Dataset(b.NC)
    nc.set_auto_mask(False)
    scen_enc = {v: k for k, v in ast.literal_eval(nc["scenario"].encoding).items()}
    sidx = [scen_enc[s] for s in b.SCENARIOS]
    nc_years = [int(y) for y in nc["year"][:]]
    yidx = [nc_years.index(y) for y in b.YEARS]
    win = pd.read_csv(b.WINDOWS)
    meta = json.loads(b.META_JSON.read_text())
    with rasterio.open(COG / "R10_Alaska_Depth_D2022_S030_Y2020.tif") as c:
        gt0 = c.transform

    depth_dir, first_dir = b.OUT / b.DEPTH, b.OUT / b.FIRST
    n = bad = 0
    for i, w in win[win.modeled].iterrows():
        fd, ff = depth_dir / f"{b.DEPTH}_{w.id}.tif", first_dir / f"{b.FIRST}_{w.id}.tif"
        with rasterio.open(fd) as d, rasterio.open(ff) as f:
            ok = (d.count == 27 and f.count == 3 and d.width == d.height == b.SIZE and str(d.crs) == b.CRS
                  and d.nodata == b.DEPTH_NODATA and f.nodata == b.FIRST_NODATA and d.transform == f.transform)
            t = d.transform
            ok &= abs(t.a - b.PIXEL) < 1e-12 and abs(t.e + b.PIXEL) < 1e-12
            # 2. on EPA's grid
            off = ((t.c - gt0.c) / b.PIXEL, (t.f - gt0.f) / -b.PIXEL)
            ok &= all(abs(o - round(o)) < 1e-6 for o in off) and (round(off[0]), round(off[1])) == (w.c0, w.r0)
            # 1. values
            dep = d.read()
            ref = nc["depth"][i][sidx][:, yidx].reshape(27, b.SIZE, b.SIZE)
            ok &= np.array_equal(np.where(dep == b.DEPTH_NODATA, np.nan, dep), ref, equal_nan=True)
            # 3. first-inundated classes
            ok &= np.array_equal(f.read(), np.stack([b.first_inundated(c) for c in ref.reshape(3, 9, b.SIZE, b.SIZE)]))
            # 6. json bbox
            ok &= np.allclose(meta["communities"][w.id]["bbox"], list(d.bounds), atol=1e-3)
        n += 1
        bad += not ok
        if not ok:
            print("MISMATCH", w.id, flush=True)
    print(f"granules checked: {n}, mismatches: {bad}", flush=True)
    assert bad == 0
    modeled = {k for k, v in meta["communities"].items() if v["modeled"]}
    assert modeled == set(win[win.modeled].id) and len(list(depth_dir.glob("*.tif"))) == len(modeled)
    print(f"json: {len(meta['communities'])} communities, {len(modeled)} modeled = granules", flush=True)

    # 4. VRT mosaic over all granules
    vrt = b.OUT / "check_depth.vrt"
    subprocess.run(["gdalbuildvrt", "-q", str(vrt), *map(str, sorted(depth_dir.glob("*.tif")))], check=True)
    random.seed(0)
    ids = random.sample(sorted(modeled), 60)
    with rasterio.open(vrt) as v:
        assert abs(v.transform.a - b.PIXEL) < 1e-9
        for cid in ids:
            with rasterio.open(depth_dir / f"{b.DEPTH}_{cid}.tif") as d:
                a = v.read(window=from_bounds(*d.bounds, transform=v.transform).round_offsets().round_lengths())
                assert a.shape == (27, b.SIZE, b.SIZE) and np.array_equal(a, d.read()), cid
    vrt.unlink()
    print(f"VRT mosaic: {len(ids)} windows unchanged (overlaps agree, no resampling)", flush=True)

    # 5. against the source COGs
    bands = meta["layers"][b.DEPTH]["bands"]
    for _ in range(40):
        cid, band = random.choice(sorted(modeled)), random.choice(bands)
        cog = COG / f"R10_Alaska_Depth_D2022_{CODE[band['scenario']]}_Y{band['year']}.tif"
        with rasterio.open(depth_dir / f"{b.DEPTH}_{cid}.tif") as d, rasterio.open(cog) as c:
            g = d.read(band["band"])
            src = c.read(1, window=from_bounds(*d.bounds, transform=c.transform).round_offsets().round_lengths(),
                         boundless=True, fill_value=np.nan)
            src = np.where(np.abs(src) < 1e30, 0.0 - src, np.nan)   # as the coverage build: COGs are negative ft
            assert np.array_equal(np.where(g == b.DEPTH_NODATA, np.nan, g), src, equal_nan=True), (cid, band)
    print("COG spot checks: 40 windows identical", flush=True)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
