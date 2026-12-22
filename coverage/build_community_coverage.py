"""Build the community-centred sea level rise depth coverage (netCDF for rasdaman ingest).

For each coastal SNAP community, cut a 325 x 325 pixel window (about 10 km on a side) of the EPA
depth raster, centred on the pixel that contains the community point, for every scenario and
decade. The windows are exact subsets of EPA's 30.92 m grid (no resampling).

Output: <DATA>/preprocessed/community_coverage/slr_community_depth.nc
  dims   community (393) x scenario (5) x year (14) x row (325) x col (325)
  depth  float32, feet of water above the ground surface (positive; EPA stores it as negative
         feet), NaN where the pixel is not inundated in that layer (dry land, or open water /
         outside the analysis area, which EPA leaves out of the rasters)
  row 0 is the northern edge of the window, col 0 the western edge; the community pixel is at
  (row 162, col 162). The window is square in EPSG:6393 (Alaska Albers), not north-up.

Each community's window origin (upper-left corner, EPSG:6393 metres) is in the global attribute
`community_metadata`; its geotransform is (origin_x, PIXEL, 0, origin_y, 0, -PIXEL).

Communities: every point in the SNAP point list flagged coastal that lies inside the depth-raster
grid (392), plus Utqiagvik, which lies outside the modeled area (DATA_ISSUES.md #4); its windows
are all NaN and it is flagged modeled=False.
"""

import sys
import time
from pathlib import Path

import netCDF4
import numpy as np
import pandas as pd
from osgeo import gdal, osr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eda" / "scripts"))
import slr  # noqa: E402

gdal.UseExceptions()
COG_DIR = slr.PREPROCESSED / "depth_cog"
OUT = slr.PREPROCESSED / "community_coverage" / "slr_community_depth.nc"
COMMUNITIES = slr.TABLES / "community_summary.csv"
UNMODELED = ["AK418"]  # Utqiagvik: coastal, outside the modeled area, kept as an all-NaN slot
SCENARIOS = {"S030": "Low", "S050": "Intermediate-Low", "S100": "Intermediate",
             "S150": "Intermediate-High", "S200": "High"}
YEARS = list(range(2020, 2151, 10))
PIXEL = 30.9223789666124
HALF = int(np.ceil(5000 / PIXEL))  # 162: same window as community_inundation.py's 5 km radius
SIZE = 2 * HALF + 1                # 325


def communities():
    c = pd.read_csv(COMMUNITIES)  # flags only: its lat/lon are rounded to 0.001 deg
    c = c[c.is_coastal & (c.in_raster_extent | c.id.isin(UNMODELED))][["id", "is_coastal"]]
    pts = pd.read_csv(slr.POINTS_CSV)[["id", "name", "latitude", "longitude"]]
    c = c.merge(pts, on="id", how="left", validate="1:1")
    assert c.latitude.notna().all()
    c["num"] = c.id.str[2:].astype(int)
    c = c.sort_values("num").reset_index(drop=True)
    s, d = osr.SpatialReference(), osr.SpatialReference()
    s.ImportFromEPSG(4326); d.ImportFromEPSG(6393)
    for r in (s, d):
        r.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    t = osr.CoordinateTransformation(s, d)
    c[["x", "y"]] = [t.TransformPoint(lon, lat)[:2] for lon, lat in zip(c.longitude, c.latitude)]
    return c


def main():
    c = communities()
    ds0 = gdal.Open(str(COG_DIR / "R10_Alaska_Depth_D2022_S030_Y2020.tif"))
    gt, W, H = ds0.GetGeoTransform(), ds0.RasterXSize, ds0.RasterYSize
    assert abs(gt[1] - PIXEL) < 1e-9
    c["src_col"] = np.floor((c.x - gt[0]) / gt[1]).astype(int)
    c["src_row"] = np.floor((c.y - gt[3]) / gt[5]).astype(int)
    c["c0"], c["r0"] = c.src_col - HALF, c.src_row - HALF
    c["origin_x"] = gt[0] + c.c0 * gt[1]
    c["origin_y"] = gt[3] + c.r0 * gt[5]
    c["modeled"] = ~c.id.isin(UNMODELED)
    print(f"{len(c)} communities ({(~c.modeled).sum()} unmodeled), window {SIZE} px", flush=True)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".nc.tmp")
    nc = netCDF4.Dataset(tmp, "w", format="NETCDF4")
    for name, n in [("community", len(c)), ("scenario", len(SCENARIOS)), ("year", len(YEARS)),
                    ("row", SIZE), ("col", SIZE)]:
        nc.createDimension(name, n)

    def coord(name, values, **attrs):
        v = nc.createVariable(name, "i4", (name,))
        v[:] = values
        v.setncatts(attrs)

    coord("community", np.arange(len(c)), long_name="community", units="1",
          encoding=str(dict(enumerate(c.id))))
    coord("scenario", np.arange(len(SCENARIOS)), long_name="NOAA 2022 sea level rise scenario",
          units="1", encoding=str(dict(enumerate(SCENARIOS.values()))))
    coord("year", YEARS, long_name="projection year", units="year")
    coord("row", np.arange(SIZE), long_name="window row, 0 = northern edge", units="1")
    coord("col", np.arange(SIZE), long_name="window column, 0 = western edge", units="1")

    depth = nc.createVariable("depth", "f4", ("community", "scenario", "year", "row", "col"),
                              zlib=True, complevel=4, chunksizes=(1, 1, len(YEARS), SIZE, SIZE),
                              fill_value=np.float32(np.nan))
    depth.setncatts({
        "long_name": "water depth below projected local mean sea level",
        "units": "ft",
        "comment": "Positive feet (EPA's rasters store the same values as negative feet). NaN: not "
                   "inundated in this layer (dry land, or open water / outside the analysis area, "
                   "which the EPA rasters exclude). Median NOAA projection only.",
    })

    meta = {i: {"id": r.id, "name": r["name"], "latitude": round(r.latitude, 5),
                "longitude": round(r.longitude, 5), "origin_x": round(r.origin_x, 4),
                "origin_y": round(r.origin_y, 4), "modeled": bool(r.modeled)}
            for i, r in c.iterrows()}
    nc.setncatts({
        "title": "EPA sea level rise inundation depth, 10 km windows centred on Alaska coastal communities",
        "source": "EPA, Spatially explicit sea level rise projections (doi:10.23719/1532235), Alaska "
                  "geodatabase 2022_SLR_Data_R10_Alaska (Zenodo 15265448), NOAA 2022 scenarios; "
                  "Konfirst, Feinman & Morefield 2026, Sci Data 13:1053",
        "crs": "EPSG:6393 (NAD83(2011) / Alaska Albers)",
        "pixel_size_m": PIXEL,
        "window_size_px": SIZE,
        "community_pixel": f"row {HALF}, col {HALF}",
        "community_metadata_note": "origin_x/origin_y: EPSG:6393 coordinates of the upper-left corner "
                                   "of window pixel (row 0, col 0). Geotransform: (origin_x, pixel_size_m, "
                                   "0, origin_y, 0, -pixel_size_m). modeled=False: the community lies "
                                   "outside the area EPA modeled; its windows are all NaN (no data, "
                                   "not 'no inundation').",
        "community_metadata": str(meta),
    })

    for si, scen in enumerate(SCENARIOS):
        t0 = time.time()
        bands = [gdal.Open(str(COG_DIR / f"R10_Alaska_Depth_D2022_{scen}_Y{y}.tif")) for y in YEARS]
        for i, r in c.iterrows():
            out = np.full((len(YEARS), SIZE, SIZE), np.nan, dtype="f4")
            if r.modeled:
                cc0, rr0 = max(r.c0, 0), max(r.r0, 0)
                cc1, rr1 = min(r.c0 + SIZE, W), min(r.r0 + SIZE, H)
                for yi, ds in enumerate(bands):
                    a = ds.GetRasterBand(1).ReadAsArray(int(cc0), int(rr0), int(cc1 - cc0), int(rr1 - rr0))
                    a = np.where(np.abs(a) < 1e30, 0.0 - a, np.nan).astype("f4")  # 0.0 - a: no -0.0
                    out[yi, rr0 - r.r0:rr1 - r.r0, cc0 - r.c0:cc1 - r.c0] = a
            depth[i, si] = out
        print(f"{scen}: {time.time() - t0:.0f} s", flush=True)
    nc.close()
    tmp.rename(OUT)
    c.drop(columns=["num"]).to_csv(OUT.with_name("community_windows.csv"), index_label="community")
    print("wrote", OUT, f"{OUT.stat().st_size / 1e9:.2f} GB")


if __name__ == "__main__":
    main()
