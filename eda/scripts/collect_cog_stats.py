"""Collect the per-layer stats JSON written by convert_depth.py into eda/tables/depth_cog_stats.csv.

Note: valid_pixels / valid_km2 come from GDAL's STATISTICS_VALID_PERCENT, which has 4 decimals,
so they are only good to about +/-3,000 pixels. Exact wet-pixel counts are in
tables/statewide_new_lost_area.csv (from coarse_grids.py).
"""

import json

import pandas as pd

import slr

PX_KM2 = 30.9223789666124 ** 2 / 1e6
rows = [json.loads(p.read_text()) for p in sorted((slr.PREPROCESSED / "depth_cog" / "stats").glob("*.json"))]
df = pd.DataFrame(rows).drop(columns=["source_geotransform", "output_geotransform"])
df["valid_km2"] = df.valid_pixels * PX_KM2
df = df.sort_values(["scenario_code", "year"])
df.to_csv(slr.TABLES / "depth_cog_stats.csv", index=False)
print(f"wrote {len(df)} rows; total size {df.size_bytes.sum() / 1e9:.2f} GB")
