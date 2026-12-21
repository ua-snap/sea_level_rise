"""Check the local sea-level rise recovered from the EPA depth layers against the NOAA 2022
projections at Alaska tide gauges.

By Eq. 1, depth_Y - depth_2020 = -(SLR_Y - SLR_2020) for any pixel wet in both layers, so the
EPA layers should reproduce NOAA's projected relative rise between 2020 and Y at each gauge
(the paper TIN-interpolates NOAA's gauge and 1-degree-grid values, so small differences are
expected away from the gauges).

Recovered rise = median(depth_2020 - depth_Y) over pixels wet in both, within R of the gauge
(R = 5 km, widened to 10 / 25 km if no such pixels). NOAA rise = projectionRsl(Y) -
projectionRsl(2020) from fetch_noaa_gauges.py, converted cm -> ft.

Writes eda/tables/gauge_check.csv. Reads the COGs (preprocessed/depth_cog).
"""

import json

import numpy as np
import pandas as pd
from osgeo import gdal, osr

import slr

gdal.UseExceptions()
COG_DIR = slr.PREPROCESSED / "depth_cog"
NOAA_DIR = slr.RAW / "noaa_coops_slr_2022"
NOAA_NAMES = {"S030": "Low", "S050": "Intermediate-Low", "S100": "Intermediate",
              "S150": "Intermediate-High", "S200": "High"}
YEARS = (2050, 2100, 2150)
RADII_KM = (5, 10, 25)
CM_TO_FT = 1 / 30.48


def window(path, col, row, rad):
    ds = gdal.Open(str(path))
    W, H = ds.RasterXSize, ds.RasterYSize
    c0, r0 = max(col - rad, 0), max(row - rad, 0)
    c1, r1 = min(col + rad + 1, W), min(row + rad + 1, H)
    a = ds.GetRasterBand(1).ReadAsArray(c0, r0, c1 - c0, r1 - r0).astype("float64")
    a[~(np.abs(a) < 1e30)] = np.nan
    return a


def main():
    src, dst = osr.SpatialReference(), osr.SpatialReference()
    src.ImportFromEPSG(4326)
    dst.ImportFromEPSG(6393)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tr = osr.CoordinateTransformation(src, dst)

    gt = gdal.Open(str(next(COG_DIR.glob("*.tif")))).GetGeoTransform()
    rows = []
    for f in sorted(NOAA_DIR.glob("9*.json")):
        recs = pd.DataFrame(json.loads(f.read_text())["SlrProjections"])
        name, lat, lon = recs.stationName[0], recs.latitude[0], recs.longitude[0]
        x, y, _ = tr.TransformPoint(lon, lat)
        col, row = int((x - gt[0]) // gt[1]), int((y - gt[3]) // gt[5])
        rsl = recs.set_index(["scenario", "projectionYear"]).projectionRsl
        for scen, noaa in NOAA_NAMES.items():
            for year in YEARS:
                noaa_ft = (rsl[(noaa, year)] - rsl[(noaa, 2020)]) * CM_TO_FT
                rec = {"station_id": f.stem, "station": name, "latitude": lat, "longitude": lon,
                       "scenario_code": scen, "year": year, "noaa_rise_ft": noaa_ft,
                       "background_rsl_mm_yr": recs.backgroundRslPerYear[0] * 10}
                for rkm in RADII_KM:
                    rad = int(np.ceil(rkm * 1000 / gt[1]))
                    a20 = window(COG_DIR / f"R10_Alaska_Depth_D2022_{scen}_Y2020.tif", col, row, rad)
                    aY = window(COG_DIR / f"R10_Alaska_Depth_D2022_{scen}_Y{year}.tif", col, row, rad)
                    both = np.isfinite(a20) & np.isfinite(aY)
                    if both.sum() >= 25:
                        d = a20[both] - aY[both]
                        rec.update(radius_km=rkm, n_px=int(both.sum()), epa_rise_ft=float(np.median(d)),
                                   epa_iqr_ft=float(np.subtract(*np.percentile(d, [75, 25]))))
                        break
                rows.append(rec)
    df = pd.DataFrame(rows)
    df["diff_ft"] = df.epa_rise_ft - df.noaa_rise_ft
    df.to_csv(slr.TABLES / "gauge_check.csv", index=False, float_format="%.3f")
    print(df[(df.scenario_code == "S100") & (df.year == 2100)]
          [["station", "background_rsl_mm_yr", "noaa_rise_ft", "epa_rise_ft", "diff_ft", "radius_km", "epa_iqr_ft"]]
          .round(2).to_string(index=False))
    print("\n|diff| by scenario/year (ft):")
    print(df.assign(ad=df.diff_ft.abs()).groupby(["scenario_code", "year"]).ad
          .agg(["median", "max", "count"]).round(2).to_string())


if __name__ == "__main__":
    main()
