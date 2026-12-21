"""Shared paths and layer-name parsing for the sea level rise EDA.

All source data and derived outputs live on beegfs, outside the repo.
`RAW` is read-only once downloaded and verified.
"""

import re
from pathlib import Path

DATA = Path("/import/beegfs/SNAP/jdpaul3/sea_level_rise_data")
RAW = DATA / "raw"
REFERENCE = DATA / "reference"
INVENTORY = DATA / "inventory"
PREPROCESSED = DATA / "preprocessed"
CACHE = DATA / "cache"

REPO_EDA = Path(__file__).resolve().parents[1]
FIGURES = REPO_EDA / "figures"
TABLES = REPO_EDA / "tables"

# Extracted Alaska geodatabase (NOAA 2022-based projections)
AK_2022_ZIP = RAW / "zenodo_15265448" / "2022_SLR_Data_R10_Alaska.gdb.zip"
AK_2022_GDB = RAW / "zenodo_15265448" / "extracted" / "2022_SLR_Data_R10_Alaska.gdb"

# SNAP Alaska point locations (same source the data API uses), pinned to commit 146583534f
POINTS_CSV = RAW / "geospatial-vector-veracity" / "alaska_point_locations.csv"

# Scenario codes in layer names -> NOAA 2022 scenario (GMSL rise in 2100 vs 2000)
SCENARIOS = {
    "S030": "Low (0.3 m)",
    "S050": "Intermediate-Low (0.5 m)",
    "S100": "Intermediate (1.0 m)",
    "S150": "Intermediate-High (1.5 m)",
    "S200": "High (2.0 m)",
}

# Documented pattern (Konfirst et al. 2026, Usage Notes):
#   REGION_Location_Type_Scenario_Year, e.g. R9_Guam_NMI_Area_D2022_S030_Y2120
# The source token (D2022) sits between Type and Scenario. Location may contain underscores.
LAYER_RE = re.compile(
    r"^(?P<region>R\d+)_(?P<location>.+?)_(?P<type>[A-Za-z]+)_"
    r"D(?P<source>\d{4})_S(?P<scenario>\d{3})_Y(?P<year>\d{4})$"
)


def parse_layer_name(name):
    """Return a dict of name components, or None if `name` doesn't match the documented pattern."""
    m = LAYER_RE.match(name)
    if not m:
        return None
    d = m.groupdict()
    d["scenario_code"] = "S" + d["scenario"]
    d["scenario_label"] = SCENARIOS.get(d["scenario_code"])
    d["gmsl_2100_m"] = int(d["scenario"]) / 100
    d["year"] = int(d["year"])
    d["source"] = int(d["source"])
    return d
