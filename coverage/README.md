# Community sea level rise coverage

A rasdaman coverage of EPA inundation depth for Alaska coastal communities. Instead of one statewide grid (1.8 TB uncompressed, over 99% empty), it holds a 10 km × 10 km window of the depth raster around each community. One query returns the full stack of images for a community. Any summaries, such as newly inundated area since 2020, are computed by the API from those pixels.

Source data and caveats: [`../eda/EDA.md`](../eda/EDA.md) and [`../DATA_ISSUES.md`](../DATA_ISSUES.md).

## Why not Rasdaman WMS

These are **sparse, high-resolution data**: 30 m pixels, with values in only 0.3–0.8% of a statewide grid. That makes them a **poor fit for Rasdaman WMS, which is designed to return subsets of a full gridded domain**. Serving them through WMS would mean ingesting a statewide grid of 70 layers × 6.5 billion pixels (1.8 TB uncompressed), almost all of it empty, to answer queries that are always about one community.

WMS also returns styled pictures, not values. The community products are all computed from values: newly inundated since 2020, the decade each pixel first floods, area within 1 or 5 km. So this coverage stores only the data around communities, on non-spatial index axes. Rasdaman serves the values through WCPS, and the API turns them into maps.

## How the API serves a map

1. The API reads the coverage description once at startup: the axis `encoding` dicts and each community's window origin (`community_metadata`).
2. A request such as `/slr/community/AK210?scenario=Intermediate` becomes one WCPS query for that community and scenario: 14 decades × 325 × 325 values.
3. The API attaches the window's georeferencing, a geotransform in EPSG:6393 built from the stored origin and the 30.92 m pixel size. The result is an exact copy of EPA's raster for that 10 km square.
4. The API derives what to show (depth, newly wet since 2020, decade of first flooding, summary areas) and returns:
   - a **GeoTIFF**: the georeferenced values, for download or GIS use;
   - a **PNG map image** with its corner coordinates, for a web map. The API reprojects the window to the map's projection, applies the colour ramp and makes empty pixels transparent, and the frontend overlays it as a static image. If the map is in EPSG:3338, no reprojection is needed: it differs from EPSG:6393 by under a metre.

The only resampling is that final reprojection for display, which WMS would also do.

## Structure

| Axis | Size | Values | Type |
|---|---:|---|---|
| `community` | 393 | 0–392; `encoding` attribute maps index → SNAP point id (e.g. `AK418`) | Index1D, regular |
| `scenario` | 5 | 0–4; `encoding` maps to Low, Intermediate-Low, Intermediate, Intermediate-High, High | Index1D, regular |
| `year` | 14 | 2020, 2030, …, 2150 | Index1D, irregular |
| `row` | 325 | 0 = northern edge of the window | Index1D, regular |
| `col` | 325 | 0 = western edge of the window | Index1D, regular |

One band, `depth`: float32, **positive feet** of water below projected local mean sea level (EPA stores these as negative feet). NaN means the pixel is not inundated in that layer: dry land, or open water and areas outside the analysis area, which EPA leaves out of the rasters. Only NOAA's median projection exists, so there is no percentile axis.

Size: 393 × 5 × 14 × 325 × 325 float32 = 11.6 GB uncompressed.

**Why `row`/`col` and not `x`/`y`.** The coverage is non-spatial: every axis uses an `OGC/0/Index1D` CRS with its own label, like SNAP's `stream_id` coverages. The pixel axes are window indices, not map coordinates, so the names avoid `x`/`y`/`lat`/`lon`. Those names mean geographic axes to rasdaman, to WMS and to anyone reading the API code. WMS and geographic subsetting do not apply to this coverage (see above).

## Windows

- 325 × 325 pixels of 30.92 m (10.05 km across): ±162 pixels around the pixel containing the community point, which sits at `row 162, col 162`. This is the same window `eda/scripts/community_inundation.py` used for its 5 km-radius metrics.
- Each window is an exact cut of EPA's grid (EPSG:6393, Alaska Albers), with no resampling. It is square in Albers, not north-up: the grid is rotated from true north by about 9° at Kipnuk, 12° at Wales and 19° at Ketchikan. Map displays should place it using its georeferencing, not assume north-up.
- Georeferencing is in the global attribute `community_metadata`, a Python-literal dict keyed by community index: `id`, `name`, `latitude`, `longitude`, `origin_x`, `origin_y` (EPSG:6393 upper-left corner of pixel row 0, col 0) and `modeled`. The window's geotransform is `(origin_x, 30.9223789666124, 0, origin_y, 0, -30.9223789666124)`.
- Windows of nearby communities overlap, so some pixels are stored more than once.

## Communities

There are 393 communities: every point in SNAP's `alaska_point_locations.csv` flagged coastal that lies inside EPA's depth-raster grid (392), plus **Utqiaġvik**. Utqiaġvik lies outside the area EPA modeled (DATA_ISSUES.md #4), so its windows are all NaN and it has `modeled: False`. An API must report it as no data, not as "no inundation". Attu, Shemya and Eareckson, also outside the modeled area and without permanent population, are left out. Non-coastal points have no inundation within 5 km in any layer.

## Files

| File | Purpose |
|---|---|
| `build_community_coverage.py` | builds `<DATA>/preprocessed/community_coverage/slr_community_depth.nc` (and `community_windows.csv`) from the depth COGs (`sbatch jobs/build_community_coverage.sbatch`) |
| `verify_community_coverage.py` | checks the netCDF against independent reads (`sbatch jobs/verify_community_coverage.sbatch`) |
| `plot_window_example.py` | `eda/figures/coverage_window_example.png`: one community's windows (default Kotlik) |
| `ingest.json` | `wcst_import` `general_coverage` recipe (draft, not yet ingested) |

`<DATA>` is `/import/beegfs/SNAP/jdpaul3/sea_level_rise_data`. The depth COGs come from `eda/scripts/convert_depth.py`.
