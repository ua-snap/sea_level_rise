"""Example of what one community query returns: eda/figures/coverage_window_example.png.

Reads one community's windows from slr_community_depth.nc and maps, for one scenario, the
pixels already wet in 2020 and those newly wet by each later decade.
"""

import ast
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4
import numpy as np

import build_community_coverage as b

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eda" / "scripts"))
import slr  # noqa: E402

COMMUNITY = sys.argv[1] if len(sys.argv) > 1 else "Kotlik"
SCENARIO = "Intermediate"
YEARS = (2050, 2100, 2150)
GRAY, BLUE, INK = "#b5b3ad", "#2a78d6", "#333333"


def main():
    nc = netCDF4.Dataset(b.OUT)
    nc.set_auto_mask(False)
    meta = ast.literal_eval(nc.community_metadata)
    ci = next(i for i, m in meta.items() if m["name"] == COMMUNITY)
    si = {v: k for k, v in ast.literal_eval(nc["scenario"].encoding).items()}[SCENARIO]
    years = list(nc["year"][:])
    cube = nc["depth"][ci, si]                       # year x row x col
    wet20 = np.isfinite(cube[0])
    km = b.SIZE * b.PIXEL / 2000
    ext = (-km, km, -km, km)

    fig, axs = plt.subplots(1, len(YEARS), figsize=(12, 4.4), sharey=True)
    for ax, y in zip(axs, YEARS):
        new = np.isfinite(cube[years.index(y)]) & ~wet20
        img = np.zeros(wet20.shape + (4,))
        img[wet20] = matplotlib.colors.to_rgba(GRAY)
        img[new] = matplotlib.colors.to_rgba(BLUE)
        ax.imshow(img, extent=ext, interpolation="nearest")
        ax.plot(0, 0, marker="+", color=INK, ms=12, mew=1.5)
        area = new.sum() * b.PIXEL ** 2 / 1e6
        ax.set_title(f"{y}: {area:.1f} km² newly wet", fontsize=10, loc="left")
        ax.set_xlabel("km from community (window columns)")
        ax.set_facecolor("white")
    axs[0].set_ylabel("km from community (window rows)")
    handles = [matplotlib.patches.Patch(color=GRAY, label="wet in 2020 (mostly existing water)"),
               matplotlib.patches.Patch(color=BLUE, label="newly wet since 2020")]
    fig.legend(handles=handles, loc="lower center", ncol=2, frameon=False, fontsize=9)
    fig.suptitle(f"{COMMUNITY}, {SCENARIO} scenario: one community from the coverage "
                 f"({b.SIZE} × {b.SIZE} pixels, 10 km)", fontsize=11, x=0.01, ha="left")
    fig.subplots_adjust(bottom=0.2, wspace=0.06)
    fig.savefig(slr.FIGURES / "coverage_window_example.png", dpi=130, bbox_inches="tight")


if __name__ == "__main__":
    main()
