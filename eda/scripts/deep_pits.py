"""Where are the very deep 'inundation' values? Summarizes the coarse grids (coarse_grids.py).

Writes eda/tables/deep_pits.csv: per layer, the deepest pixel (x, y, lon, lat, depth), the
number of pixels at or below -30 / -50 ft, and the exact wet area. Also prints the ~1 km cells
holding depths <= -40 ft in the High/2150 layer, grouped by location.
"""

import numpy as np
import pandas as pd
from osgeo import osr

import convert_depth as cd
import slr

PX_KM2 = 30.9223789666124 ** 2 / 1e6


def to_lonlat():
    s, d = osr.SpatialReference(), osr.SpatialReference()
    s.ImportFromEPSG(6393); d.ImportFromEPSG(4326)
    s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    d.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    t = osr.CoordinateTransformation(s, d)
    return lambda x, y: t.TransformPoint(float(x), float(y))[:2]


def main():
    ll = to_lonlat()
    rows = []
    for layer in cd.layer_names():
        z = np.load(slr.CACHE / "coarse" / f"{layer}.npz")
        x, y, v = z["min_loc"]
        lon, lat = ll(x, y)
        p = slr.parse_layer_name(layer)
        rows.append({"scenario_code": p["scenario_code"], "year": p["year"], "min_ft": v,
                     "min_x": x, "min_y": y, "min_lon": lon, "min_lat": lat,
                     "n_px_le_30ft": int(z["n_le_30"]), "n_px_le_50ft": int(z["n_le_50"]),
                     "wet_px": int(z["wet"].sum()), "wet_km2": float(z["wet"].sum() * PX_KM2)})
    df = pd.DataFrame(rows)
    df.to_csv(slr.TABLES / "deep_pits.csv", index=False, float_format="%.4f")
    print(df[["scenario_code", "year", "min_ft", "min_lon", "min_lat", "n_px_le_30ft", "n_px_le_50ft"]]
          .round(3).to_string(index=False))

    z = np.load(slr.CACHE / "coarse" / "R10_Alaska_Depth_D2022_S200_Y2150.npz")
    gt = z["geotransform"]
    r, c = np.where(z["min_ft"] <= -40)
    cells = pd.DataFrame({"x": gt[0] + (c + 0.5) * gt[1], "y": gt[3] + (r + 0.5) * gt[5],
                          "min_ft": z["min_ft"][r, c]})
    cells[["lon", "lat"]] = [ll(a, b) for a, b in zip(cells.x, cells.y)]
    cells["group"] = (cells.lon.round(0).astype(str) + "," + cells.lat.round(0).astype(str))
    print("\nHigh/2150 ~1 km cells with depth <= -40 ft, grouped to 1 degree:")
    print(cells.groupby("group").agg(n_cells=("min_ft", "size"), min_ft=("min_ft", "min"),
                                     lon=("lon", "mean"), lat=("lat", "mean")).round(2).to_string())


if __name__ == "__main__":
    main()
