# EPA sea level rise projections, Alaska: exploratory data analysis

This EDA looks at the Alaska part of the EPA dataset *Spatially explicit sea level rise projections* (DOI [10.23719/1532235](https://doi.org/10.23719/1532235)), described in Konfirst, Feinman & Morefield (2026), *Sci Data* 13:1053 ([doi:10.1038/s41597-026-06669-7](https://doi.org/10.1038/s41597-026-06669-7)). It covers what is in the file, what the values actually mean (checked against the paper's equation and NOAA's gauge projections), whether the data are ready to ingest into Rasdaman or a data API, and what the data can and can't tell you about individual communities. Only the NOAA 2022-based release (Zenodo [15265448](https://doi.org/10.5281/zenodo.15265448), file `2022_SLR_Data_R10_Alaska.gdb.zip`) is used. The older NOAA 2017-based release is not.

Problems found along the way are written up in [DATA_ISSUES.md](../DATA_ISSUES.md) and referenced below as *issue #n*. Community points are SNAP's `alaska_point_locations.csv` from [geospatial-vector-veracity](https://github.com/ua-snap/geospatial-vector-veracity) (commit `146583534f`, 566 points, 396 coastal), the same list the SNAP data API uses.

## Key takeaways

- **This is an inundation product, not a sea-level grid.** Each raster holds the water depth (feet, stored as *negative* numbers) on land that would sit below projected mean sea level, if hydrologically connected to the sea, for one of 5 NOAA 2022 scenarios × 14 decades (2020–2150). There is no tidal, storm-surge or erosion component.
- **The values are what the paper says they are, typically to within 0.02 ft.** Differencing two layers cancels the elevation model and leaves the projected rise. At all 17 Alaska tide gauges with NOAA 2022 projections, that recovered rise matches NOAA's own numbers (median difference 0.02 ft; worst 0.58 ft at Nikiski, where the nearest usable pixels are 25 km away). Under Intermediate, 7 of the 17 gauges (Southeast, Cook Inlet, Kodiak) see sea level *fall* by 2100 because the land is rising.
- **Raw depth at a point is misleading.** About 17,600 km² is already "inundated" in 2020, mostly flattened lakes, lagoons and river channels in the elevation model, and around communities a single depth value can cover anywhere from a quarter to nearly all of the wet pixels. Community lookups should report **newly inundated area relative to the same scenario's 2020 layer**, which is what `eda/tables/community_summary.csv` does and what the API can compute from the proposed coverage (§4). Even that includes flat basins that join the sea all at once: most of the new area through 2050, and a third of it by 2100 under Intermediate.
- **The data need GDAL ≤ 3.12.** GDAL 3.13.x can't open 10 of the 70 rasters, though the data are intact (issue #1). All 70 have been converted losslessly to Cloud-Optimized GeoTIFFs on one canonical grid (3.6 GB total, from 55 GB of geodatabase), which is the ingest-ready form.
- **Coverage gaps:** neither the depth rasters nor the inundation polygons model the coast north of about 71.1° N, including Utqiaġvik and Point Barrow, or the western Aleutians west of about 179° W (Attu, Shemya, Eareckson) (issue #4). The polygons reach those places only as a band along the shoreline, so a polygon lookup there answers "not inundated" for every scenario and decade. That answer reflects the gap, not the projections. Separately, every polygon is geometrically invalid, and polygon edges are offset from the pixels by up to half a pixel (issue #7).
- **Proposed coverage:** a 10 km × 10 km window of the depth raster around each of 393 coastal communities, for every scenario and decade (11.6 GB uncompressed, against 1.8 TB for the whole state). A community query then returns *where* the water is, not just how much, and the API can compute summaries such as newly inundated area from those pixels (§4).
- **What matters for communities:** under the Intermediate scenario, 23 of 392 coastal communities inside the raster gain at least 5 km² of new inundation within 5 km by 2100 (57 under High). The largest are in the Yukon–Kuskokwim Delta and Kotzebue Sound (Selawik, Kotlik, Mountain Village, Chaniliut, Napakiak). Newly wet area often arrives in steps, when a large low basin first connects to the sea.

---

## 1. What is in the Alaska file

`2022_SLR_Data_R10_Alaska.gdb.zip` (6.6 GB, md5 matches Zenodo) unzips to a 55 GB Esri file geodatabase with 140 layers:

| Layer | Count | Type | Content |
|---|---:|---|---|
| `R10_Alaska_Depth_D2022_S###_Y####` | 70 | Float32 raster, 103,674 × 62,520, 30.922 m pixels | water depth below projected mean sea level, **negative feet**; nodata 3.4e38 (= not inundated or not analysed) |
| `R10_Alaska_Area_D2022_S###_Y####` | 70 | MultiPolygon, 6–33 features each | extent of inundation **including open water**; fields `gridcode`, `Shape_Length`, `Shape_Area` only |

`S###` is the scenario's global mean sea-level rise in 2100 relative to 2000, in cm. `Y####` is the decade:

| Code | NOAA 2022 scenario | GMSL rise by 2100 |
|---|---|---:|
| S030 | Low | 0.3 m |
| S050 | Intermediate-Low | 0.5 m |
| S100 | Intermediate | 1.0 m |
| S150 | Intermediate-High | 1.5 m |
| S200 | High | 2.0 m |

Years run 2020–2150 in 10-year steps (14 decades; the paper's Usage Notes say "2000–2150", issue #2). Only the median projection is used. Both layer types are in **EPSG:6393** (NAD83(2011) / Alaska Albers, the same projection as EPSG:3338 on a newer datum realization). None of this, including units and sign, is recorded in the file metadata (issue #3). `eda/tables/inventory_2022_SLR_Data_R10_Alaska.csv` lists every layer.

The analysis area runs from 5 miles seaward to 100 miles (160.9 km) landward of the state shoreline. Inside it, nodata means "not inundated". Outside it (139 of the 566 SNAP points, all inland), nodata means "not analysed".

## 2. What the values actually mean (verified)

The paper's Eq. 1 (garbled in the PDF text; read from the page image) is

> depth [ft] = (DEM<sub>LMSL</sub> [m] − SLR [cm] / 100) × 3.28084, keeping values ≤ 0, and only where hydrologically connected to the sea,

where DEM<sub>LMSL</sub> is a 30 m elevation model (The National Map, NAVD 88) shifted to local mean sea level in 2000 using a TIN of tide-gauge datums, and SLR is NOAA's 2022 projection for that scenario and decade, TIN-interpolated from NOAA's gauge and 1-degree grid points. So:

| Question | Answer | How it was checked |
|---|---|---|
| Sign and units | depth in feet, stored ≤ 0 | 512 × 512 windows at 8 communities; no positive values in any layer (`depth_cog_stats.csv`: max ≤ 0) |
| Depth relative to what? | the full depth below *projected* mean sea level, **not** the change since 2000 or 2020 | Eq. 1; flat values (below) |
| Does differencing recover the rise? | yes: for a pixel wet in both layers, depth<sub>2020</sub> − depth<sub>Y</sub> = SLR<sub>Y</sub> − SLR<sub>2020</sub> | constant within windows (0.01–0.3 ft spread); matches NOAA gauges to 0.02 ft (§3) |
| Are wet areas nested over time? | mostly, but not always: where the land rises faster than the sea, pixels dry out | 3,526 of 3,561 decreases in community wet area coincide with a falling recovered water level |
| What is nodata? | dry, or outside the analysis area, or outside the raster grid (issue #4) | extent checks |

![Kipnuk: wet in 2020 vs newly wet by 2100](figures/zoom_kipnuk.png)

### Data quirks to know before using the files

1. **Flat elevation surfaces show up as depth (issue #5).** Water bodies in the elevation model are flattened to one elevation, so a lake or lagoon that sits below the projected sea level becomes a large area of identical "depth". Around Kipnuk (above), 59% of the 2020 wet pixels in a 16 km window share −0.67 ft; at Kotzebue 79% share −1.51 ft; at Shishmaref 97% share −3.81/−3.82 ft. The statewide depth histogram is a set of spikes on a low background. A spike is a single flat surface; the largest (−3.9/−4.0 ft, about 5,000 km²) covers much of the Yukon–Kuskokwim Delta lowlands. Counting bins more than 5× their neighbours as spikes, **54% of the 2020 wet pixels sit on flat surfaces**. The spikes don't disappear from the *newly* inundated pixels either: flat basins that are dry in 2020 flood all at once when the rising sea first connects to them (quirk 3). They make up 97% of the new area in 2030 in every scenario, 62–90% by 2050, and by 2100 still 69% under Low, 33% under Intermediate and 17% under High (`tables/flat_surface_share.csv`). So part of the "new inundation" is existing lakes and wetlands joining the sea rather than dry land going under, especially under the lower scenarios:

   ![Depth histograms](figures/depth_histograms.png)

   This is why 2020 already has ~17,600 km² "inundated", identical across scenarios, and why raw depth at a point (e.g. −6.4 ft at Juneau in 2020, where sea level is falling) is not a flood depth.

2. **Very deep pixels are a handful of pits.** Before the second pit (below) connects, only 39–117 pixels statewide (≤ 0.11 km²) are deeper than −30 ft. Every layer's deepest pixel is in one of two places (`tables/deep_pits.csv`):
   - a spot of about 50 pixels (0.05 km²) on **Adak Island** (52.0° N, 176.1° W), at −50 ft from 2020 on. It sets the minimum of every layer until the second pit connects;
   - a pit of about 800 pixels (0.75 km², 30–66 ft deep) near **Prudhoe Bay** (70.29° N, 148.52° W). It connects to the sea in 2070 (Int-High, High), 2080 (Intermediate), 2090 (Int-Low) or 2120 (Low), and the layer minimum jumps from about −51 to −66 ft at that decade.

   Both are far deeper than any natural coastal lowland and are most likely excavations (e.g. a gravel mine pit or dredged basin) or elevation-model artifacts. They were not checked against imagery. They matter for map colour scales and summary statistics (min, mean depth), not for area.

3. **New inundation arrives in steps.** In the community time series (§5, Q2), newly wet area often jumps by 10–30 km² between two decades, e.g. Kotlik and Mountain Village. That is the hydrologic-connectivity rule at work: a large low basin stays dry until the rising sea first reaches its rim, then floods all at once. It is a real feature of the method, but the timing of each jump depends on a single sill elevation in a 30 m DEM, so treat the exact decade as uncertain.

4. **Point-pixel "first wet" years are noisy.** Wales's point pixel is newly wet by 2030 under Intermediate, but only 2 pixels within 1 km are: the point sits on one low DEM cell. Area within 1 or 5 km is a more robust indicator than the single pixel under the point.

5. **The two layer types disagree near the waterline (issue #7).** 119 of 2,513 wet point–layer combinations fall outside the same layer's polygon, all within 16 m (half a pixel) of its edge. Every polygon feature fails OGC validity (ring self-intersection), so overlays need `make_valid()` first. Use the rasters for lookups.

6. **Geotransform jitter (issue #6).** 21 of the 70 rasters have a pixel size that differs in the 11th significant digit, enough to break exact-grid stacking. The COGs fix this.

## 3. Sanity checks

**Against NOAA's gauge projections.** `scripts/gauge_check.py` downloads the NOAA 2022 projections for Alaska's water-level gauges (NOAA CO-OPS API; 17 of 27 gauges have them) and compares NOAA's rise from 2020 to 2050, 2100 and 2150 with the rise recovered from the EPA layers (median depth difference over pixels wet in both years, within 5 km of the gauge, widened to 10 or 25 km where needed). Over 252 gauge × scenario × year combinations, the median absolute difference is 0.01–0.03 ft. The largest are at Nikiski (up to 0.58 ft, where the nearest pixels wet in both years are up to 25 km away) and Cordova (0.12 ft by 2150). Three combinations (Skagway Low and Int-Low 2150, Nikiski Low 2150) have no pixels wet in both years: the sea falls by 5–7 ft there and the 2020 wet area dries out.

![EPA layers vs NOAA gauge projections](figures/gauge_check.png)

This confirms the interpretation of Eq. 1, that the layers use the NOAA 2022 median values, and that the vertical land motion built into those projections is carried through (NOAA's background relative sea-level trend is −19 mm/yr at Skagway and +4 mm/yr at Prudhoe Bay). Full table: `tables/gauge_check.csv`.

**Statewide area** (exact pixel counts from `scripts/coarse_grids.py`, `tables/statewide_new_lost_area.csv`). All scenarios start with 17,580–17,651 km² wet in 2020, the flat surfaces above. By 2150 the total is 20,832 km² (Low), 22,959 (Int-Low), 33,152 (Intermediate), 40,629 (Int-High) and 50,777 km² (High). Even under Low, 846 km² is newly wet by 2030 and 2,364 km² by 2050, although the sea rises only a few tenths of a foot. 97% (2030) and 90% (2050) of that new area lies on flat surfaces, i.e. basins connecting, not land going under. A little land dries out where the land rises faster than the sea (up to 311 km² by 2150 under Low, none under High).

![Statewide inundated area](figures/wet_area_by_scenario.png)

The paper gives no Alaska-specific numbers to compare against. Its own validation (overlap with NOAA's Sea Level Rise Viewer at 20 gauges, mean 0.91) used no Alaska sites.

**Internal consistency.** Wet area grows monotonically with time within every scenario, and with scenario within every year. Within a community window, year-to-year decreases in wet area happen only where the recovered water level falls (uplift), apart from 2 one-pixel cases.

## 4. Ingest readiness (Rasdaman / data API)

| Item | Status in the geodatabase | Status after conversion (`preprocessed/depth_cog/`) |
|---|---|---|
| Readable by standard tools | needs GDAL ≤ 3.12 (issue #1) | any GDAL / rasterio |
| One grid for all 70 layers | no: 2 geotransforms (issue #6) | yes: one canonical geotransform, bit-identical |
| Values | negative feet, nodata 3.4e38 | unchanged (lossless; 25 random data windows per layer verified equal to the source) |
| Size | 55 GB | 3.6 GB (34–120 MB per layer; ZSTD + floating-point predictor, 512 px tiles, sparse) |
| CRS | EPSG:6393 | EPSG:6393 (not reprojected) |
| Units / description metadata | none | none yet: add on ingest |
| Coverage | misses W Aleutians and Utqiaġvik; so do the polygons (issue #4) | same |

### Proposed coverage: a 10 km window around each community

A statewide coverage (scenario × year × y × x) would be 70 × 6.5 billion pixels, 1.8 TB as float32, of which only 0.3–0.8% hold data. And the API's queries are about places: what happens around this community? A single number per community (as in `tables/community_summary.csv`) throws away the spatial pattern, which is the point of this dataset: whether new water reaches the runway, the landfill or the houses, or stays in the tundra ponds 3 km away. So the proposed coverage stores, for each coastal community, a square window of the depth raster centred on the community, and the API returns the whole window.

These are **sparse, high-resolution data**, a **poor fit for Rasdaman WMS, which is designed to return subsets of a full gridded domain**. WMS would mean storing the near-empty statewide grid, and it returns styled pictures rather than the values the community products are computed from. Rasdaman instead serves the windows' values through WCPS. The API attaches each window's georeferencing and returns a GeoTIFF, or a PNG map image with corner coordinates for a web map. See [`coverage/README.md`](../coverage/README.md#why-not-rasdaman-wms).

| Axis | Size | Values |
|---|---:|---|
| `community` | 393 | index → SNAP point id (axis `encoding` attribute) |
| `scenario` | 5 | index → Low … High (axis `encoding` attribute) |
| `year` | 14 | 2020, 2030, …, 2150 (irregular axis) |
| `row` | 325 | window row, 0 = northern edge |
| `col` | 325 | window column, 0 = western edge |

- **Size:** 393 × 5 × 14 × 325 × 325 float32 = **11.6 GB uncompressed**, about 1/150 of the statewide grid. There is no percentile axis because EPA used only NOAA's median.
- **Window:** 325 × 325 pixels (10.05 km across). The community's pixel sits at the centre (row 162, col 162). This is the same window `community_inundation.py` used for its 5 km-radius metrics, so the API can reproduce every number in `community_summary.csv` from it, including newly inundated area relative to 2020.
- **Values:** depth as **positive feet**, NaN where not inundated. Each window is an exact cut of EPA's grid: no resampling, values unchanged apart from the sign.
- **Non-spatial axes.** All five axes use rasdaman `OGC/0/Index1D` CRSs with their own labels, like SNAP's `stream_id` coverages. The pixel axes are window indices, not map coordinates, so they are named `row`/`col` rather than `x`/`y`, which rasdaman, WMS and readers of the API code would all take for geographic axes. WMS and geographic subsetting do not apply. This also sidesteps the EPSG:6393 vs EPSG:3338 question for the coverage itself.
- **Georeferencing in metadata.** A global attribute `community_metadata` gives each community's id, name, coordinates, window origin (EPSG:6393 upper-left corner) and a `modeled` flag. With the 30.92 m pixel size that is a full geotransform, so the API can return a georeferenced image. Windows are square in Alaska Albers, not north-up: the grid is rotated from true north by about 9° at Kipnuk, 12° at Wales and 19° at Ketchikan, so map displays must place the window by its geotransform.
- **Communities:** the 392 coastal SNAP points inside the depth-raster grid, plus Utqiaġvik, whose windows are all NaN with `modeled: False`. The API must report it as no data, not "no inundation" (issue #4). Attu, Shemya and Eareckson are left out; they have no permanent population.
- **Overlap:** windows of neighbouring communities overlap, so some pixels are stored more than once.

Below is what one query returns: Kotlik under Intermediate. The newly wet area jumps between 2050 and 2100 as the basins around the village connect to the sea, which a single number per community would hide.

![One community window from the coverage: Kotlik, Intermediate](figures/coverage_window_example.png)

**Built and verified.** `<DATA>/preprocessed/community_coverage/slr_community_depth.nc` is 0.41 GB compressed (zlib, one chunk per community × scenario).
- All 27,440 community × scenario × decade windows reproduce `community_inundation.py`: the centre-pixel depth, and the wet and newly wet pixel counts within 5 km.
- 100 random windows are identical to direct reads of the COGs.
- Utqiaġvik's windows are all NaN.

The build script, verification and the `wcst_import` recipe are in [`coverage/`](../coverage/README.md). The coverage was ingested on Zeus on 2026-12-22 as the test coverage `slr_community_depth_test`.

## 5. Questions the data can answer

### Q1. How much land is newly inundated, and where?

Statewide, by 2100, relative to each scenario's 2020 layer: 2,959 km² (Low), 4,069 (Int-Low), 7,213 (Intermediate), 11,046 (Int-High) and 17,146 km² (High); by 2150, 3,563 to 33,127 km². The new inundation is concentrated on the low coastal plains of the Yukon–Kuskokwim Delta, Kotzebue Sound and Norton Sound, Bristol Bay, and the Arctic coastal plain. Southeast Alaska and upper Cook Inlet gain little because the land there is rising; under High, scattered small areas appear in Southeast.

![Newly inundated land by 2100](figures/map_new_inundation_2100.png)

The dashed orange box is the depth-raster extent. The orange dots are the coastal SNAP points outside it.

### Q2. Which communities gain the most newly inundated area nearby?

`scripts/community_inundation.py` computes, for every SNAP point, scenario and decade: the raw depth at the point, whether the point pixel is wet now and in 2020, wet and newly wet area within 1 km and 5 km, and the recovered local rise. `community_summary.csv` condenses that to one row per community.

| Community | New km² within 1 km, Int / High 2100 | New km² within 5 km, Int / High 2100 | Point pixel first newly wet (Int / High) |
|---|---:|---:|---|
| Selawik | 0.82 / 1.10 | 40.5 / 51.1 | 2070 / 2060 |
| Kotlik | 0.00 / 0.00 | 31.2 / 32.3 | already wet in 2020 |
| Chaniliut | 1.34 / 1.52 | 16.9 / 21.2 | 2150 / 2100 |
| Mountain Village | 0.03 / 0.06 | 16.5 / 28.8 | – / – |
| Napakiak | 1.90 / 2.23 | 13.8 / 18.1 | 2110 / 2080 |
| Alakanuk | 0.96 / 1.59 | 8.5 / 14.6 | – / 2100 |
| Newtok | 0.18 / 1.86 | 8.1 / 42.4 | – / 2110 |
| Marys Igloo | 0.53 / 1.34 | 6.8 / 17.4 | 2090 / 2070 |

Selected communities, sorted by new area within 5 km under Intermediate (full list in `tables/community_summary.csv`). "–" means not by 2150. The 1 km and 5 km numbers tell different stories: Kotlik's point is surrounded by water already wet in 2020, so nothing new appears within 1 km, while large wetlands flood a few km away. Newtok's exposure depends strongly on the scenario (8 vs 42 km² within 5 km).

Counts across the 392 coastal communities inside the raster:

| By 2100 | Intermediate | High |
|---|---:|---:|
| ≥ 0.5 km² newly inundated within 1 km | 9 | 38 |
| ≥ 5 km² newly inundated within 5 km | 23 | 57 |
| point pixel newly wet | 6 | 21 |
| point pixel already wet in 2020 (sits on a flat water surface) | 29 | 29 |

![Newly inundated area near nine communities](figures/community_new_area.png)

### Q3. How much will local sea level change at a community?

Wherever pixels near a community are wet in both 2020 and year Y, the depth difference gives the local relative sea-level change, including vertical land motion. Under Intermediate, 2020–2100, this ranges from −2.7 ft at Skagway (land rising after glacier loss) to +3.5 ft at Nuiqsut. The median is +1.9 ft over the 279 coastal communities where it can be computed. 72 of them see falling sea level. It can't be computed where no pixels within 5 km are wet in both years.

![Recovered local sea-level change](figures/community_rise_map.png)

### Q4. Is this community's point inside the projected inundation extent?

Yes or no per scenario and decade, from the raster pixel (`wet`) or from the polygons (`in_area_polygon`). Neither works at Utqiaġvik or in the western Aleutians. There the polygon lookup returns "no" for all 70 layers only because those places were not modeled (issue #4), so an API should report them as no data. Interpret with quirks 1 and 4: a point already wet in 2020 sits on a flattened water surface, and a point-pixel answer near the waterline is uncertain by about a pixel.

## 6. What the data cannot answer

- **Flood frequency or storm impacts.** The layers are mean sea level only: no tides (MHHW), storm surge, waves or sea ice. Mean-sea-level inundation is a lower bound on what communities experience.
- **Erosion and permafrost thaw.** The elevation model is static. Shoreline retreat and thaw subsidence, which dominate near-term risk in many western Alaska communities, are not modeled.
- **Uncertainty ranges.** Only NOAA's median is used, not the 17th/83rd percentiles.
- **Accurate depths on water bodies.** Depths over flattened lakes and channels reflect the DEM's water-surface elevation, not real water depth.
- **Fine-scale or near-term change.** The elevation model is 30 m and of variable vertical accuracy in Alaska. Changes of a few tenths of a foot are below what it resolves, and that covers most communities through 2050 (median recovered rise 2020–2050 under Intermediate: +0.24 ft).
- **Anything north of about 71.1° N or west of about 179° W** (Utqiaġvik, Point Barrow, western Aleutians): not modeled in either layer type. The polygons there are only a shoreline band (issue #4).
- **Year-by-year values.** Decades only; interpolating between them ignores the connectivity steps (quirk 3).

## 7. Reproducing this

All code is in `eda/scripts/`. Shared paths are in `scripts/slr.py`. Source data and all derived data live outside the repo, under `/import/beegfs/SNAP/jdpaul3/sea_level_rise_data/` (`raw/` is read-only). Heavy steps run as Slurm jobs (`scripts/jobs/*.sbatch`), which set up the environment and log to `<DATA>/logs/`.

```bash
micromamba create -f eda/environment.yml        # once; GDAL pinned to 3.12 (issue #1)
PY=~/micromamba/envs/slr-eda/bin/python
cd eda/scripts
# Zenodo zip + toolbox and the SNAP point CSV were downloaded with curl into <DATA>/raw/ (md5-checked)
sbatch jobs/extract_inventory.sbatch     # unzip (read-only) + inventory.py -> tables/inventory_*.csv
sbatch jobs/convert_depth.sbatch         # 70 x convert_depth.py -> <DATA>/preprocessed/depth_cog/*.tif (+ stats)
$PY collect_cog_stats.py                 # -> tables/depth_cog_stats.csv
sbatch jobs/community_inundation.sbatch  # -> <DATA>/preprocessed/community/community_inundation_long.csv
$PY community_summary.py                 # -> tables/community_summary.csv
sbatch jobs/polygon_validity.sbatch      # -> tables/polygon_validity.csv, wet_outside_polygon.csv
sbatch jobs/coarse_grids.sbatch          # 70 x coarse_grids.py -> <DATA>/cache/coarse/*.npz
$PY fetch_noaa_gauges.py                 # NOAA CO-OPS 2022 projections -> <DATA>/raw/noaa_coops_slr_2022/
$PY gauge_check.py                       # -> tables/gauge_check.csv
$PY deep_pits.py                         # -> tables/deep_pits.csv
$PY flat_surfaces.py                     # -> tables/flat_surface_share.csv
sbatch jobs/extent_gap.sbatch            # extent_gap.py -> figures/extent_gap.png (caches clipped polygons)
$PY figures.py                           # -> figures/*.png (or name figures, e.g. `figures.py gauges`)
cd ../../coverage
sbatch jobs/build_community_coverage.sbatch   # -> <DATA>/preprocessed/community_coverage/slr_community_depth.nc
sbatch jobs/verify_community_coverage.sbatch  # checks it against community_inundation.py and direct COG reads
$PY plot_window_example.py Kotlik          # -> figures/coverage_window_example.png
```

Paper text for searching: `<DATA>/reference/Konfirst_2026_SciData.txt`.
