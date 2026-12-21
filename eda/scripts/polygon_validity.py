"""Check geometry validity of the 70 Area (inundation-extent) polygon layers, and diagnose
community points whose depth pixel is wet but which fall outside the published polygon.

Writes:
  eda/tables/polygon_validity.csv          per layer: features, invalid features, reasons
  eda/tables/wet_outside_polygon.csv       per (point, layer): distance to raw polygon, and
                                           whether make_valid() polygons contain the point
Usage: python polygon_validity.py [n_workers]
"""

import sys
from multiprocessing import Pool

import geopandas as gpd
import pandas as pd
from shapely.validation import explain_validity

import community_inundation as ci
import slr


def check_layer(key):
    scen, year = key
    poly = gpd.read_file(slr.AK_2022_GDB, layer=ci.area_layer(scen, year), engine="pyogrio")
    valid = poly.geometry.is_valid
    reasons = sorted({explain_validity(g).split("[")[0].strip() for g in poly.geometry[~valid]})
    summary = {"scenario_code": scen, "year": year, "n_features": len(poly),
               "n_invalid": int((~valid).sum()), "reasons": "; ".join(reasons),
               "n_vertices": int(poly.geometry.count_coordinates().sum())}

    df = pd.read_csv(slr.PREPROCESSED / "community" / "community_inundation_long.csv")
    sel = df[(df.scenario_code == scen) & (df.year == year) & (df.in_raster_extent == True)
             & (df.wet == True) & (df.in_area_polygon == False)]
    diag = []
    if len(sel):
        pts = ci.load_points().set_index("id")
        fixed = poly.geometry.make_valid()
        for i in sel.id:
            pt = pts.loc[i].geometry
            diag.append({"id": i, "name": pts.loc[i, "name"], "scenario_code": scen, "year": year,
                         "dist_to_raw_polygon_m": float(poly.geometry.distance(pt).min()),
                         "inside_after_make_valid": bool(fixed.contains(pt).any())})
    return summary, diag


def main(n_workers):
    keys = [(s, y) for s in slr.SCENARIOS for y in ci.YEARS]
    with Pool(n_workers) as pool:
        res = pool.map(check_layer, keys)
    summ = pd.DataFrame([r[0] for r in res])
    diag = pd.DataFrame([d for r in res for d in r[1]])
    summ.to_csv(slr.TABLES / "polygon_validity.csv", index=False)
    diag.to_csv(slr.TABLES / "wet_outside_polygon.csv", index=False)
    print(f"layers with invalid features: {(summ.n_invalid > 0).sum()} of {len(summ)}; "
          f"invalid features {summ.n_invalid.sum()} of {summ.n_features.sum()}")
    print(summ.reasons.value_counts().to_string())
    if len(diag):
        print(diag.dist_to_raw_polygon_m.describe().round(1).to_string())
        print("inside after make_valid:", int(diag.inside_after_make_valid.sum()), "of", len(diag))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8)
