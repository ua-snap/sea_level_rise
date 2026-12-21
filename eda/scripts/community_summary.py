"""Summarize community_inundation_long.csv into one row per community (repo-sized table).

Writes eda/tables/community_summary.csv with, for each SNAP point:
  flags        in_raster_extent, in_analysis_area_approx, is_coastal, point_wet_2020 (any scenario)
  rise_*       recovered relative sea-level change since 2020 (ft, positive = higher water)
               at 2050 and 2100, Intermediate (S100) and High (S200)
  first_wet_*  first decade the point pixel becomes newly wet (dry in 2020), per scenario
  new_km2_*    newly wet area (vs same-scenario 2020) within 1 km / 5 km, Int and High,
               2050 and 2100
"""

import numpy as np
import pandas as pd

import slr

df = pd.read_csv(slr.PREPROCESSED / "community" / "community_inundation_long.csv")
key = ["id", "name", "region", "latitude", "longitude", "is_coastal", "km_distance_to_ocean"]
base = df.drop_duplicates("id")[key + ["in_raster_extent", "in_analysis_area_approx"]].set_index("id")

r = df[df.in_raster_extent == True]
base["point_wet_2020"] = r[r.year == 2020].groupby("id").wet.any()


def pick(col, scen, year):
    s = r[(r.scenario_code == scen) & (r.year == year)].set_index("id")[col]
    return s


for scen, tag in [("S100", "int"), ("S200", "high")]:
    for year in (2050, 2100):
        base[f"rise_ft_{tag}_{year}"] = pick("rise_since_2020_ft", scen, year)
        base[f"new_km2_1km_{tag}_{year}"] = pick("new_wet_km2_1km", scen, year)
        base[f"new_km2_5km_{tag}_{year}"] = pick("new_wet_km2_5km", scen, year)

newly = r[(r.wet == True) & (r.wet_2020 == False)]
for scen in slr.SCENARIOS:
    base[f"first_wet_{scen}"] = newly[newly.scenario_code == scen].groupby("id").year.min()

out = base.reset_index().sort_values(["is_coastal", "new_km2_5km_int_2100"], ascending=[False, False])
out.to_csv(slr.TABLES / "community_summary.csv", index=False, float_format="%.3f")
print(f"wrote {len(out)} rows")
c = out[out.is_coastal & out.in_raster_extent.astype(bool)]
print("coastal in raster:", len(c), "| point already wet 2020:", int(c.point_wet_2020.sum()),
      "| point newly wet by 2100 (Int):", int((c.first_wet_S100 <= 2100).sum()),
      "| (High):", int((c.first_wet_S200 <= 2100).sum()))
cols = ["name", "rise_ft_int_2100", "new_km2_1km_int_2100", "new_km2_5km_int_2100", "new_km2_5km_high_2100",
        "first_wet_S100", "first_wet_S200", "point_wet_2020"]
print(c[cols].head(20).round(2).to_string(index=False))
