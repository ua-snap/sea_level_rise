# EPA sea level rise dataset (Alaska): data issues

**Dataset:** EPA, *Spatially explicit sea level rise projections* (DOI [10.23719/1532235](https://doi.org/10.23719/1532235)). Alaska file: `2022_SLR_Data_R10_Alaska.gdb.zip` from Zenodo record [15265448](https://doi.org/10.5281/zenodo.15265448), based on the NOAA 2022 projections. It is described in Konfirst, Feinman & Morefield (2026), *Sci Data* 13:1053, [doi:10.1038/s41597-026-06669-7](https://doi.org/10.1038/s41597-026-06669-7).
**Local copy:** `/import/beegfs/SNAP/jdpaul3/sea_level_rise_data/raw/zenodo_15265448/`. Zip md5 `b54e1c05f49313b3cd6a4dc061ef9c40` matches Zenodo; it extracts to 1,877 files, 55 GB.
**Prepared by:** SNAP, University of Alaska Fairbanks, December 2026.

## Summary

| # | Where | Issue | Status | Severity |
|---|---|---|---|---|
| 1 | 10 of 70 `Depth` rasters | GDAL 3.13.x cannot open them ("Cannot find table fras_blk_…"). The data are present and open with GDAL 3.12.2. | **Resolved: reader bug, not a data defect.** Pin GDAL 3.12. | High for anyone on GDAL 3.13 |
| 2 | Paper Usage Notes | Says files cover "decades 2000–2150". The files and Methods have 2020–2150. | Documentation | Low |
| 3 | Raster values and metadata | Depths are stored as **negative feet**, with no units metadata. Pixels are 30.922 m, not 30 m. CRS is EPSG:6393, which the paper doesn't name. | Documentation | Low |
| 4 | Raster and polygon extent | Neither layer type models inundation north of about **71.1° N** or west of about **179° W**. That leaves out **Utqiaġvik** and Point Barrow, and the **western Aleutians** (Attu, Shemya, Eareckson). The polygon layers reach farther, but beyond those lines they hold only a band roughly 1 km wide along the shoreline, with no inland inundation. | Verified (cause unknown) | High for these communities |
| 5 | Depth values | Many "inundated" pixels are flat surfaces in the elevation model (flattened lakes, lagoons, channels) that are already water in 2020. One value can account for 27–79% of a community's inundated pixels. | Verified (interpretation) | Medium |
| 6 | Raster geotransforms | Two sets of grid parameters, differing by under 1 µm: 49 layers in one set, 21 in the other. Physically harmless, but the grids are not bit-identical for stacking or ingest. | Verified | Low |
| 7 | `Area` polygon layers | Every feature in all 70 layers is invalid (OGC "Ring Self-intersection"). Polygon edges also differ from the raster's pixel edges by up to about half a pixel. | Verified | Low (Medium for overlay or union work) |
| 8 | Depth rasters | Two isolated pits (Adak Island, about 0.05 km²; near Prudhoe Bay, about 0.75 km²) reach −50 to −75 ft. They set every layer's minimum depth. | Verified (cause not confirmed) | Low |

---

## 1. Ten depth rasters appear to be missing, but it is a GDAL 3.13 reader bug

**Symptom.** In GDAL 3.13.3 and 3.13.4 (OpenFileGDB driver), these 10 of the 70 `R10_Alaska_Depth_D2022_*` rasters fail to open with `Cannot find table fras_blk_<layer name>`:

| Scenario | Years that fail in GDAL 3.13 |
|---|---|
| S030 (Low, 0.3 m) | 2110, 2120, 2130, 2140, 2150 |
| S050 (Intermediate-Low, 0.5 m) | 2020, 2030, 2040, 2050, 2060 |

The 10 rasters were created consecutively, so this first looked like a failed export batch.

**Why it is not a data defect:**

- **The pixel data are on disk.** The geodatabase system catalog (`GDB_SystemCatalog`, file `a00000001.gdbtable`) has entries for all 4 raster tables (`fras_ras_`, `fras_bnd_`, `fras_aux_`, `fras_blk_`) of all 70 rasters. The 10 `fras_blk_` block tables in question exist at full size (about 768 MB each, the same as their neighbors). For example, `a00000043.gdbtable` is `fras_blk_…S030_Y2110`, and `a00000079.gdbtable` is `fras_blk_…S050_Y2060`. Their timestamps (2022‑12‑19 to 2022‑12‑21) fall in the same write sequence as the readable rasters.
- **The catalog rows are well-formed.** Read directly from the `.gdbtablx` offsets, catalog rows 67, 73, 79, …, 121 hold the correct table names. They have the same length and byte layout as working rows. GDAL 3.13 fails on exactly those 10 rows, and whether it fails depends on the order rows are read in. The error is `filegdbtable.cpp` line 1678, in `FileGDBTable::SelectRow()`. The catalog file was last modified 2023‑11‑20, about a year after the rasters were written, which may be how these rows ended up with an unusual layout.
- **GDAL 3.12.2 opens all 70 rasters.** It reads the same files with no errors, and the 10 affected layers continue their time series smoothly. For example, the median depth in a 512 × 512 window around Kipnuk:

  | Layer | Median depth (ft) |
  |---|---:|
  | S030 2100 | −1.237 |
  | S030 **2110** | −1.303 |
  | S030 **2150** | −1.533 |
  | S050 **2020** | −0.633 |
  | S050 **2060** | −1.196 |
  | S050 2070 | −1.328 |

**Documentation check (are they missing on purpose?).** Nothing says these combinations are left out:

- the paper (Methods: "70 combinations"; Data Record: "All databases include the five scenarios … for each decade from the year 2020 through 2150");
- the Zenodo record description, which has only one version, with no changelog or notes;
- the data.gov / EPA ScienceHub metadata;
- the polygon (`Area`) layers, which exist for all 70 combinations.

**Action.** Read the dataset with GDAL ≤ 3.12 (`eda/environment.yml` pins `gdal=3.12`). Report the regression to GDAL. No action is needed from the data producers.

## 2. Usage Notes give the wrong year range

The paper's Usage Notes say "Each geodatabase contains files for each of the 5 SLR scenarios in decades 2000–2150". The Methods ("decadal intervals from 2020 through 2150") and the files themselves (`Y2020` … `Y2150`, 14 decades) agree on 2020–2150. The year 2000 is the baseline, where depth is zero by definition. It is not a layer.

## 3. Units, sign, pixel size and CRS are not in the file metadata

- **Sign.** Pixel values are water depth in **feet, stored as negative numbers** (≤ 0). For example, High/2150 at the Kotzebue point is −4.44, and nothing in the file is positive. The Methods say so in passing ("all values less than or equal to 0 were selected, with negative values indicating the change in water depth"). Users reading only the Usage Notes may expect positive depths.
- **Units and nodata.** The rasters carry no units, and nodata is 3.4e38, near the float32 maximum. Pixels that don't flood are nodata, not 0.
- **Pixel size.** It is 30.922379 m, not the "30-meter resolution" in the text.
- **CRS.** It is EPSG:6393 (NAD83(2011) / Alaska Albers) for both rasters and polygons. That is the same projection as EPSG:3338 on a different NAD83 realization. The paper says only "equal area projections".
- **Polygon fields.** The polygon layers have only `gridcode`, `Shape_Length` and `Shape_Area`.

## 4. The modeled data stop at about 71.1° N and 179° W

| Layer type | x min | x max | y min | y max |
|---|---:|---:|---:|---:|
| Depth rasters (all 70 identical) | −1,713,182 | 1,492,664 | 413,655 | **2,346,922** |
| Area polygons (all 70) | **−2,168,859** | ~1,492,119 | 412,855 | **2,376,313** |

Coordinates are in EPSG:6393, metres.

The polygon layers have a larger bounding box than the rasters, but that does not mean they cover more of the modeled area. Beyond the raster grid they hold only a smooth band along the shoreline (figure below). An earlier version of this note (commit 565b46c) said the polygons covered Utqiaġvik and the western Aleutians; that was wrong.

![High 2100 depth raster and Area polygons near Utqiaġvik and Attu](eda/figures/extent_gap.png)

- **North.** The raster grid has been trimmed to the data: across the 70 layers the first non-empty row is row 2–17, i.e. within about 60–530 m of the top edge (about 71.08–71.11° N). Around Utqiaġvik the elevation-modeled inundation, in both the rasters and the polygons, runs right up to that line and stops along a straight east–west edge. North of it the polygons contain only the shoreline band, with none of the inland inundation found just south of it. **Utqiaġvik (71.29° N) is 21 km north of the line**, as are Point Barrow and the Elson Lagoon shore.
- **West.** Every layer's first non-empty column is column 26 (about 179.0° W at 51.3° N); the grid edge is at about 179.7° W to 178.5° E at Aleutian latitudes. West of it, out to 172° E, the polygons are again only the shoreline band. On Attu and Shemya they trace the coast and contain no inland inundation. The SNAP coastal points affected are **Attu, Eareckson Air Station and Shemya Station**.

**What the band is (interpretation).** The paper says the analysis area extends 0.5 mile (0.8 km) seaward of the shoreline, and that the final polygons were "merged with the Modified NLCD Open Water Polygons to produce a smooth, visually appealing marine border". The band matches that marine border: it marks sea, not projected flooding of land. At national scale, as in the paper's Fig. 1 (High 2100), this band is shaded around Utqiaġvik and the western Aleutians, so those places look covered.

**Cause.** The cause is unknown and the paper doesn't mention the gap. It is not missing elevation data: the USGS 3DEP 1 arc-second tiles covering Utqiaġvik (n72w156, n72w157, n72w158, versions dated November 2019, so available before this dataset was produced) are 99.8% valid and show the land surface (maxima 13–22 m). The straight edges suggest a rectangular processing extent set without reference to the analysis-area polygon.

**Consequence.** Those 4 of the SNAP point list's 396 coastal communities get no usable answer from either layer type. Our point lookup puts all four outside the Area polygons in all 70 layers. A tool built on the polygons would therefore answer "not inundated, even under High 2150" for them; they should be reported as no data. Utqiaġvik (population about 4,900 in 2020) is the largest community on Alaska's Arctic coast, so this matters for community tools.

**Reporting status.** Included in the email draft to the data producers, with a request to reprocess or confirm.

## 5. Flat surfaces in the elevation model show up as "depth" (interpretation)

Equation 1 gives depth in feet = (DEM_LMSL [m] − SLR [cm] / 100) × 3.28084, keeping values ≤ 0. So a pixel's value is the full depth below projected mean sea level, not the change since 2000. Two consequences:

- **The local rise can be recovered and looks right.** For a pixel present in two layers, the depth difference equals the projected rise between them. Within 400 × 400 pixel windows it is nearly constant (0.01–0.3 ft spread). Under Intermediate, 2020→2150, this gives Juneau **−0.46 m** and Skagway **−1.07 m** (sea level falls as the land rises), Sitka +1.00 m, Dillingham +1.33 m, Kipnuk +1.61 m, Kotzebue +1.68 m and Shishmaref +1.77 m.
- **Much of the 2020 "inundation" is surfaces that are already water.** In each community window, a single value (to 0.01 ft) accounts for a large share of the Intermediate/2020 pixels:

  | Community | Value (ft) | Share of 2020 pixels |
  |---|---:|---:|
  | Kotzebue | −1.51 | 79% |
  | Kipnuk | −0.67 | 74% |
  | Shishmaref | −3.81 / −3.82 | 63% + 34% |
  | Dillingham | −10.59 | 47% |
  | Sitka | −7.39 | 27% |

  Flat values like these come from flattened water bodies in the DEM (lakes, lagoons, river channels), not from real ground. They explain the "too deep" values, such as about −6.4 ft at Juneau even in 2020, where sea level is falling. NOAA's MSL relative to NAVD 88 is interpolated (TIN) across sparse Alaska gauges, which sets how deep each flat surface appears.

**Statewide.** Counting histogram bins (0.1 ft) more than 5× their neighbours as flat surfaces, 54% of the Intermediate/2020 wet pixels sit on them. The largest single surface (−3.9/−4.0 ft, about 5,000 km²) covers much of the Yukon–Kuskokwim Delta lowlands. Flat basins that are dry in 2020 also flood all at once when the rising sea first connects to them, so they show up as *new* inundation too: 97% of the new area in 2030 in every scenario, 62–90% by 2050, and by 2100 still 69% under Low, 33% under Intermediate, 17% under High (`eda/tables/flat_surface_share.csv`, `eda/figures/depth_histograms.png`).

**Implication.** Raw depth at a point is not "flooding caused by sea-level rise". Community summaries should report *new* inundation, meaning pixels or area wet in year Y but not in the 2020 layer. They should also flag points that sit on already-wet surfaces.

**Reporting status.** Not yet raised with the data producers. The flat-basin finding (statewide paragraph above) was left out of the email draft for now, pending SNAP review.

## 6. Geotransforms differ in the 11th significant digit

All 70 rasters have the same size (103,674 × 62,520) and the same upper-left x. They fall into two geotransform sets:

| Layers | Pixel size (m) | Upper-left y (m) |
|---|---|---|
| 49 (all of S030, S050, S100; S150 2020–2080) | 30.9223789666124 | 2346921.966340324 |
| 21 (all of S200; S150 2090–2150) | 30.922378966686004 | 2346921.966344925 |

Across the full grid width, the difference adds up to less than 0.01 mm, so pixels line up physically. But tools that compare geotransforms exactly (Rasdaman ingest, `xarray` concatenation, `gdalbuildvrt`) will treat them as different grids. Assign one canonical geotransform when converting.

## 7. The polygon layers are geometrically invalid and don't exactly follow the pixel edges

**Invalid geometry.** All 677 features across the 70 `R10_Alaska_Area_*` layers fail the OGC validity check, every one for **Ring Self-intersection**. Each layer has 6 to 33 MultiPolygon features with 1.8 to 2.3 million vertices in total. This is typical of ArcGIS *Raster to Polygon* output, where rings touch at pixel corners. ArcGIS accepts such rings, but GEOS/shapely does not. A `union_all` on one layer fails with `GEOSException: unable to assign free hole to a shell`. Run `make_valid()` before any overlay, union, dissolve or area calculation. Point-in-polygon tests still run on the raw geometry.

**Edges vs pixels.** For community points, 2,513 point-layer combinations are wet in the depth raster. Of those, 119 (14 communities, mostly Cohoe, Wales and Fox River Flats) fall *outside* the polygon of the same layer. These are not caused by the invalid geometry: none are inside after `make_valid()`. They all sit on or just outside a polygon edge, 0 to 15.9 m away (median 5.8 m). That is within about half a 30.9 m pixel (117 of 119 are under 15.5 m). The polygon boundaries are evidently slightly smoothed or simplified relative to the pixel edges.

**Implication.** For point lookups, use the depth raster (or the COGs), not the polygons. Use the polygons only where the raster has no values (DATA_ISSUES #4), and expect them to disagree with the raster within about one pixel of the waterline. The polygons also include open water: 2,194 point-layer combinations are dry in the raster but inside a polygon, as expected.

Details: `eda/tables/polygon_validity.csv`, `eda/tables/wet_outside_polygon.csv` (script `eda/scripts/polygon_validity.py`).

## 8. Two isolated deep pits set the minimum depth of every layer

Depths below −30 ft are almost absent: 39–117 pixels statewide (≤ 0.11 km²) until the second pit connects. Every layer's deepest pixel is in one of two places (`eda/tables/deep_pits.csv`, from `eda/scripts/deep_pits.py`):

| Location | Size | Depth | Wet from |
|---|---|---|---|
| Adak Island, 52.0° N 176.1° W | about 50 pixels (0.05 km²) | −50 ft in 2020, −61 ft High/2150 | 2020, all scenarios |
| Near Prudhoe Bay, 70.29° N 148.52° W | about 800 pixels deeper than −30 ft (0.75 km²) | −66 ft at connection, −75 ft High/2150 | 2070 (Int-High, High), 2080 (Int), 2090 (Int-Low), 2120 (Low) |

When the Prudhoe Bay pit connects, the layer minimum jumps from about −51 to −66 ft. Both are far deeper than natural coastal lowland, and are most likely excavations (gravel mine pit, dredged basin) or elevation-model artifacts. They were not checked against imagery. They distort colour scales and summary statistics (minimum, mean depth) but hardly affect area.

**Reporting status.** Not yet raised with the data producers. It was left out of the email draft for now, pending SNAP review.
