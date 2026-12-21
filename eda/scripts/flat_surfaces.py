"""Share of inundated pixels that sit on flat elevation-model surfaces (DATA_ISSUES.md #5).

A flat surface (flattened lake, lagoon, channel or wetland in the DEM) puts many pixels on one
depth value, so it shows up as a spike in the depth histogram. A 0.1 ft histogram bin counts as
a spike if it holds more than 5x the median of its 10 neighbouring bins on each side.

Writes eda/tables/flat_surface_share.csv: per layer, the share of all wet pixels and of newly
wet pixels (vs the same scenario's 2020) in spike bins. Reads the coarse_grids.py histograms.
"""

import numpy as np
import pandas as pd

import convert_depth as cd
import slr


def spike_share(h, factor=5, half=10):
    h = h.astype(float)
    if h.sum() == 0:
        return np.nan
    spikes = 0.0
    for i in range(len(h)):
        nb = np.r_[h[max(0, i - half):i], h[i + 1:i + 1 + half]]
        if h[i] > factor * max(np.median(nb), 1):
            spikes += h[i]
    return spikes / h.sum()


rows = []
for layer in cd.layer_names():
    z = np.load(slr.CACHE / "coarse" / f"{layer}.npz")
    p = slr.parse_layer_name(layer)
    rows.append({"scenario_code": p["scenario_code"], "year": p["year"],
                 "flat_share_all": spike_share(z["hist"]), "flat_share_new": spike_share(z["hist_new"])})
df = pd.DataFrame(rows)
df.to_csv(slr.TABLES / "flat_surface_share.csv", index=False, float_format="%.3f")
print(df.pivot(index="year", columns="scenario_code", values="flat_share_new").round(2).to_string())
