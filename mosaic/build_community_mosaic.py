"""Build the GeoServer ImageMosaic granules for the community sea level rise layers.

One GeoTIFF per modeled community: the same 10 km window (325 x 325 px, 30.92 m, EPSG:6393) as the rasdaman
coverage, cut from <DATA>/preprocessed/community_coverage/slr_community_depth.nc, limited to the Low, Intermediate
and High scenarios and 2020-2100. Two mosaics:

  slr_community_depth/            27 bands, float32, positive ft below projected local mean sea level,
                                  nodata -9999 (not inundated). Band order: scenario-major, year-minor
                                  (band 1 = Low 2020 ... band 18 = Intermediate 2100 ... band 27 = High 2100).
  slr_community_first_inundated/  3 bands (Low, Intermediate, High), int16: year the pixel is first inundated
                                  (2020 = already inundated in 2020), 1 = inundated in 2020 but not in 2100
                                  (newly above sea level; land rising), nodata 0 (not inundated by 2100).

Every window is an exact cut of EPA's grid, so all granules share one pixel grid and overlapping windows hold
identical values. Utqiagvik (modeled=False) has no granule. Also writes mosaic/slr_community_mosaic.json, the
metadata the API keeps (communities, window bounds, band table, class codes), and copies the mosaic property
files from mosaic/geoserver/<layer>/ next to the granules.

Usage: build_community_mosaic.py   (run via jobs/build_community_mosaic.sbatch)
"""

import ast
import json
import shutil
import sys
import time
from pathlib import Path

import netCDF4
import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import Affine

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "eda" / "scripts"))
import slr  # noqa: E402

NC = slr.PREPROCESSED / "community_coverage" / "slr_community_depth.nc"
WINDOWS = NC.with_name("community_windows.csv")
OUT = slr.PREPROCESSED / "community_mosaic"
META_JSON = HERE / "slr_community_mosaic.json"

PIXEL = 30.9223789666124
SIZE, CENTER = 325, 162
CRS = "EPSG:6393"
SCENARIOS = ["Low", "Intermediate", "High"]
YEARS = list(range(2020, 2101, 10))
DEPTH, FIRST = "slr_community_depth", "slr_community_first_inundated"
DEPTH_NODATA, FIRST_NODATA, ROSE = -9999.0, 0, 1
OVERVIEWS = [2, 4]
PROFILE = dict(driver="GTiff", width=SIZE, height=SIZE, crs=CRS, tiled=True, blockxsize=256, blockysize=256,
               compress="DEFLATE", interleave="band")   # plain DEFLATE: readable by any GeoServer version


def depth_bands():
    return [{"band": i + 1, "scenario": s, "year": y, "name": f"{s}_{y}"}
            for i, (s, y) in enumerate((s, y) for s in SCENARIOS for y in YEARS)]


def first_inundated(cube_s):
    """cube_s: year x row x col (NaN = not inundated). Same classes as demo/scripts/slr_demo.py."""
    wet = np.isfinite(cube_s)
    out = np.full(wet.shape[1:], FIRST_NODATA, np.int16)
    for y in range(len(YEARS) - 1, -1, -1):      # reverse so the earliest year wins
        out[wet[y]] = YEARS[y]
    out[wet[0] & ~wet[-1]] = ROSE
    return out


def write(path, data, dtype, nodata, descriptions, transform):
    with rasterio.open(path, "w", count=data.shape[0], dtype=dtype, nodata=nodata,
                       transform=transform, **PROFILE) as dst:
        dst.write(data.astype(dtype))
        for b, d in enumerate(descriptions, 1):
            dst.set_band_description(b, d)
        dst.build_overviews(OVERVIEWS, Resampling.nearest)
        dst.update_tags(ns="rio_overview", resampling="nearest")


def main():
    t0 = time.time()
    nc = netCDF4.Dataset(NC)
    nc.set_auto_mask(False)
    scen_enc = {v: k for k, v in ast.literal_eval(nc["scenario"].encoding).items()}
    sidx = [scen_enc[s] for s in SCENARIOS]
    nc_years = [int(y) for y in nc["year"][:]]
    yidx = [nc_years.index(y) for y in YEARS]
    win = pd.read_csv(WINDOWS)                    # full-precision origins (offsets from EPA's grid origin)
    meta = ast.literal_eval(nc.community_metadata)
    assert list(win.id) == [meta[i]["id"] for i in range(len(win))]

    tmp = {lay: OUT / f"{lay}.tmp" for lay in (DEPTH, FIRST)}
    for d in tmp.values():
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)

    names = [b["name"] for b in depth_bands()]
    communities = {}
    for i, w in win.iterrows():
        m = meta[i]
        left, top = float(w.origin_x), float(w.origin_y)
        bbox = [left, top - SIZE * PIXEL, left + SIZE * PIXEL, top]
        communities[w.id] = {"name": m["name"], "latitude": m["latitude"], "longitude": m["longitude"],
                             "modeled": bool(w.modeled), "bbox": bbox}
        if not w.modeled:
            continue
        transform = Affine(PIXEL, 0, left, 0, -PIXEL, top)
        cube = nc["depth"][i][sidx][:, yidx]      # scenario x year x row x col
        write(tmp[DEPTH] / f"{DEPTH}_{w.id}.tif", np.nan_to_num(cube.reshape(-1, SIZE, SIZE), nan=DEPTH_NODATA),
              "float32", DEPTH_NODATA, names, transform)
        write(tmp[FIRST] / f"{FIRST}_{w.id}.tif", np.stack([first_inundated(c) for c in cube]),
              "int16", FIRST_NODATA, SCENARIOS, transform)
        if i % 50 == 0:
            print(f"{i}/{len(win)} {w.id} {time.time() - t0:.0f} s", flush=True)

    for lay, d in tmp.items():
        for f in (HERE / "geoserver" / lay).glob("*.properties"):
            shutil.copy(f, d / f.name)
        final = OUT / lay
        shutil.rmtree(final, ignore_errors=True)
        d.rename(final)
        n = len(list(final.glob("*.tif")))
        size = sum(f.stat().st_size for f in final.glob("*.tif"))
        print(f"{lay}: {n} granules, {size / 1e9:.3f} GB", flush=True)

    doc = {
        "title": "EPA sea level rise inundation, 10 km windows around Alaska coastal communities (GeoServer mosaics)",
        "source": "EPA, Spatially explicit sea level rise projections (doi:10.23719/1532235), Alaska 2022 release, "
                  "NOAA 2022 median projections; Konfirst, Feinman & Morefield 2026, Sci Data 13:1053",
        "crs": CRS, "pixel_size_m": PIXEL, "window_size_px": SIZE, "community_pixel": [CENTER, CENTER],
        "bbox_note": "bbox = [minx, miny, maxx, maxy] in EPSG:6393, the outer edges of the community's window "
                     "(full precision). For WCS GetCoverage, request the box inset by half a pixel on each side so "
                     "it selects exactly the 325 x 325 window pixels. modeled=false: outside the area EPA "
                     "modeled, no granule: report no data, not 'no inundation'.",
        "scenarios": SCENARIOS, "years": YEARS,
        "layers": {
            DEPTH: {"dtype": "float32", "nodata": DEPTH_NODATA, "units": "ft below projected local mean sea level",
                    "bands": depth_bands()},
            FIRST: {"dtype": "int16", "nodata": FIRST_NODATA,
                    "bands": [{"band": i + 1, "scenario": s} for i, s in enumerate(SCENARIOS)],
                    "codes": {"2020": "inundated in 2020 (mostly existing water)",
                              "2030-2100": "decade first newly inundated",
                              str(ROSE): "inundated in 2020 but not in 2100 (land rising faster than the sea)",
                              str(FIRST_NODATA): "not inundated by 2100 (nodata)"}},
        },
        "communities": communities,
    }
    META_JSON.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {META_JSON} ({META_JSON.stat().st_size / 1e3:.0f} KB); done in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
