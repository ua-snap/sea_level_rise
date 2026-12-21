"""Convert one Alaska FGDB depth raster to a Cloud-Optimized GeoTIFF on a canonical grid.

The conversion is lossless: values (negative feet), nodata (3.4e38), dtype (Float32) and CRS
(EPSG:6393) are unchanged. The only change is the geotransform. The 70 source rasters come in
two sets whose pixel sizes differ by ~7e-11 m (DATA_ISSUES.md #6). Every output gets the
majority (49-layer) geotransform, so all 70 stack exactly.

After writing, the output is checked against the source on random windows that contain data,
and per-layer statistics go to <out>/stats/<layer>.json.

Usage:
  python convert_depth.py <array index 0-69 | layer name> [out_dir]
Requires GDAL <= 3.12 (DATA_ISSUES.md #1).
"""

import html
import json
import sys
import time
import zlib
from pathlib import Path

import numpy as np
from osgeo import gdal

import slr

gdal.UseExceptions()

# Majority geotransform (49 of 70 layers). Upper-left x is identical in all 70.
CANONICAL_GT = (-1713182.3944092586, 30.9223789666124, 0.0, 2346921.966340324, 0.0, -30.9223789666124)
WIDTH, HEIGHT = 103674, 62520
COG_OPTIONS = [
    "COMPRESS=ZSTD", "LEVEL=9", "PREDICTOR=3", "BLOCKSIZE=512", "NUM_THREADS=ALL_CPUS",
    "SPARSE_OK=TRUE", "BIGTIFF=YES", "OVERVIEWS=NONE",
]
N_CHECK_WINDOWS = 25


def layer_names():
    years = range(2020, 2151, 10)
    return [f"R10_Alaska_Depth_D2022_{s}_Y{y}" for s in slr.SCENARIOS for y in years]


def source_path(layer):
    return f'OpenFileGDB:"{slr.AK_2022_GDB}":{layer}'


def canonical_vrt(src, path):
    """VRT XML wrapping the FGDB raster with the canonical geotransform.

    Written by hand: gdal.Translate(format="VRT") and VRT CreateCopy both give a 0-band
    dataset for OpenFileGDB raster subdatasets in GDAL 3.12.
    """
    w, h = src.RasterXSize, src.RasterYSize
    band = src.GetRasterBand(1)
    return f"""<VRTDataset rasterXSize="{w}" rasterYSize="{h}">
  <SRS>{html.escape(src.GetProjection())}</SRS>
  <GeoTransform>{', '.join(repr(v) for v in CANONICAL_GT)}</GeoTransform>
  <VRTRasterBand dataType="{gdal.GetDataTypeName(band.DataType)}" band="1">
    <NoDataValue>{band.GetNoDataValue()!r}</NoDataValue>
    <SimpleSource>
      <SourceFilename relativeToVRT="0">{html.escape(path)}</SourceFilename>
      <SourceBand>1</SourceBand>
      <SrcRect xOff="0" yOff="0" xSize="{w}" ySize="{h}"/>
      <DstRect xOff="0" yOff="0" xSize="{w}" ySize="{h}"/>
    </SimpleSource>
  </VRTRasterBand>
</VRTDataset>"""


def verify(src, out, rng):
    """Compare random 512x512 windows that hold data; return number of windows compared."""
    sb, ob = src.GetRasterBand(1), out.GetRasterBand(1)
    compared, tries = 0, 0
    while compared < N_CHECK_WINDOWS and tries < 5000:
        tries += 1
        x = int(rng.integers(0, WIDTH - 512))
        y = int(rng.integers(0, HEIGHT - 512))
        a = ob.ReadAsArray(x, y, 512, 512)
        if not (np.abs(a) < 1e30).any():
            continue  # empty window; look for one with data
        b = sb.ReadAsArray(x, y, 512, 512)
        if not np.array_equal(a, b):
            raise AssertionError(f"Mismatch at window x={x} y={y}")
        compared += 1
    return compared


def main(arg, out_dir):
    layer = layer_names()[int(arg)] if arg.isdigit() else arg
    out_dir = Path(out_dir)
    (out_dir / "stats").mkdir(parents=True, exist_ok=True)
    out_tif = out_dir / f"{layer}.tif"
    t0 = time.time()

    src = gdal.Open(source_path(layer), gdal.GA_ReadOnly)
    assert (src.RasterXSize, src.RasterYSize) == (WIDTH, HEIGHT), "unexpected raster size"
    src_gt = src.GetGeoTransform()
    assert abs(src_gt[1] - CANONICAL_GT[1]) < 1e-9 and abs(src_gt[3] - CANONICAL_GT[3]) < 1e-4

    # Virtual copy with the canonical geotransform, then write COG from it
    vrt = gdal.Open(canonical_vrt(src, source_path(layer)))
    assert vrt.RasterCount == 1 and vrt.GetGeoTransform() == CANONICAL_GT
    tmp = out_tif.with_suffix(".tmp.tif")
    gdal.Translate(str(tmp), vrt, format="COG", creationOptions=COG_OPTIONS)
    vrt = None
    tmp.rename(out_tif)
    t_write = time.time() - t0

    out = gdal.Open(str(out_tif))
    assert out.GetGeoTransform() == CANONICAL_GT
    n_checked = verify(src, out, np.random.default_rng(zlib.crc32(layer.encode())))

    b = out.GetRasterBand(1)
    mn, mx, mean, sd = b.ComputeStatistics(False)
    valid_pct = float(b.GetMetadataItem("STATISTICS_VALID_PERCENT"))
    parsed = slr.parse_layer_name(layer)
    stats = {
        "layer": layer, "scenario_code": parsed["scenario_code"], "year": parsed["year"],
        "source_geotransform": src_gt, "output_geotransform": CANONICAL_GT,
        "min_ft": mn, "max_ft": mx, "mean_ft": mean, "std_ft": sd,
        "valid_percent": valid_pct,
        "valid_pixels": round(valid_pct / 100 * WIDTH * HEIGHT),
        "size_bytes": out_tif.stat().st_size,
        "windows_verified": n_checked,
        "seconds_write": round(t_write, 1), "seconds_total": round(time.time() - t0, 1),
        "gdal_version": gdal.__version__,
    }
    (out_dir / "stats" / f"{layer}.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else slr.PREPROCESSED / "depth_cog")
