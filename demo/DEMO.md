# Sea level rise coverage: API demo

This demo shows how the data API will turn the rasdaman coverage of EPA sea level rise inundation into summary numbers, maps and downloads. It does so for six Alaska communities, one from each coastal region. Every value comes from live WCPS queries to the coverage **`slr_community_depth_test`** on Zeus. These are the same requests the API will make.

The analysis is limited to the **Low, Intermediate and High** scenarios and the years **2020–2100**. The coverage holds all five NOAA 2022 scenarios and 2020–2150; the API applies the limit in its query.

Background: the coverage's design is in [`../coverage/README.md`](../coverage/README.md). The source data and their quirks are in [`../eda/EDA.md`](../eda/EDA.md) and [`../DATA_ISSUES.md`](../DATA_ISSUES.md).

![Map of Alaska with the six demo communities](figures/overview.jpg)

| Community | Region | Why it's here |
|---|---|---|
| Kaktovik (AK176) | North Slope | Barrier islands and lagoons |
| Shishmaref (AK358) | Seward Peninsula | Barrier-island village |
| Newtok (AK271) | Yukon–Kuskokwim Delta | Flat delta lowland; also the mock API community |
| Dillingham (AK96) | Bristol Bay | River shoreline |
| Unalaska (AK415) | Aleutians | Steep coast |
| Skagway (AK361) | Southeast | Land rising: relative sea level falls under Low and Intermediate |
| Utqiaġvik (AK418) | North Slope | Outside the area EPA modeled: the "no data" case |

## Terms

**Inundated** follows EPA's method: below projected local mean sea level *and* connected to the sea. The API and the docs use "inundated". Map legends and the frontend say **"below sea level"**.

| API key | Display label | Meaning |
|---|---|---|
| `rise_ft` | Sea level change since 2020 | Median depth difference over pixels inundated in both 2020 and the target year, within 5 km. Matches NOAA's gauge projections (EDA §3). Negative where the land rises faster than the sea. |
| `new_inundation_km2_1km`, `_5km` | Newly below sea level | Area inundated in the target year but not in the same scenario's 2020 layer, within 1 km or 5 km of the community point |
| `no_longer_inundated_km2_1km`, `_5km` | Newly above sea level | Area inundated in 2020 but not in the target year |
| `first_inundated` (map), `point_first_inundated` | Year first below sea level | First decade a pixel, or the pixel holding the community point, is newly inundated |
| `depth` | Depth below sea level | Feet of water below projected local mean sea level |

The 2020 layer is mostly existing water (rivers, lagoons, lakes), so the API reports area *new* since 2020, not total area.

## 1. Query the coverage

The API makes two kinds of request, both to `https://zeus.snap.uaf.edu/rasdaman/ows` as WCS `ProcessCoverages`:

```
# once, at startup: axis encodings and per-community metadata
for $c in (slr_community_depth_test)
  return describe($c, "application/json", "outputType=GeneralGridCoverage")

# once per page view: one community, three scenarios, 2020-2100
for $c in (slr_community_depth_test)
  return encode({
    Low:          $c[community(179), scenario(0), year(2020:2100)];
    Intermediate: $c[community(179), scenario(2), year(2020:2100)];
    High:         $c[community(179), scenario(4), year(2020:2100)]
  }, "application/netcdf")
```

Scenarios 0, 2 and 4 aren't adjacent, so a single subset can't select them. The **range constructor** `{ Low: …; Intermediate: …; High: … }` makes each slice its own band. The netCDF that comes back has variables `Low`, `Intermediate` and `High`, each `year × row × col` (9 × 325 × 325). The values are identical to the source netCDF (checked for Newtok, all three scenarios: same NaN mask, maximum difference 0). The year subset works directly on the irregular `year` axis.

| Request | Encoding | Size | Time |
|---|---|--:|--:|
| Describe | JSON | 73 KB | 0.03–0.06 s |
| **Used:** one community, Low + Intermediate + High, 2020–2100 | netCDF | 11.5 MB | 0.33–0.45 s |
| Alternative: all 5 scenarios, 2020–2100, drop 2 in the API | netCDF | 19.2 MB | 0.52 s |
| Alternative: one query per scenario, 3 run concurrently | netCDF | 3 × 3.9 MB | 0.34 s |

JSON encoding also works but is about 70% larger than netCDF: 10.2 vs 6.1 MB for one scenario over 2020–2150. Each netCDF response also carries the 62 KB `community_metadata` attribute. The demo's Python environment has no `h5netcdf`, so it reads the response bytes with `netCDF4.Dataset("response.nc", memory=body)`.

## 2. Read the metadata

The describe response follows the data-api pattern. `metadata.axes.<axis>.encoding` and the global `community_metadata` are Python-literal strings, read with `ast.literal_eval`. `get_encoding_from_axis_attributes()` in `~/data-api/fetch_data.py` works unchanged.

| Axis | Values | Meaning |
|---|---|---|
| `community` | 0–392 | `encoding`: index → SNAP point id (e.g. `179` → `AK271`) |
| `scenario` | 0–4 | `encoding`: `{0: 'Low', 1: 'Intermediate-Low', 2: 'Intermediate', 3: 'Intermediate-High', 4: 'High'}` |
| `year` | 2020, 2030, … 2150 | irregular axis, 14 decades |
| `row` | 0–324 | 0 = north edge of the window |
| `col` | 0–324 | 0 = west edge of the window |

The API looks up Low, Intermediate and High in the scenario encoding instead of hard-coding 0, 2 and 4. `community_metadata` for the communities in this demo:

| Index | id | name | lat | lon | origin_x | origin_y | modeled |
|--:|---|---|--:|--:|--:|--:|---|
| 113 | AK176 | Kaktovik | 70.1131 | -143.662 | 392,909.9 | 2,273,295.8 | True |
| 246 | AK358 | Shishmaref | 66.2567 | -166.072 | -546,110.0 | 1,865,336.8 | True |
| 179 | AK271 | Newtok | 60.9427 | -164.629 | -576,568.5 | 1,268,596.8 | True |
| 63 | AK96 | Dillingham | 59.0397 | -158.457 | -259,799.7 | 1,018,496.6 | True |
| 280 | AK415 | Unalaska | 53.8733 | -166.533 | -825,833.8 | 511,493.2 | True |
| 248 | AK361 | Skagway | 59.4583 | -135.314 | 1,036,899.4 | 1,204,309.1 | True |
| 282 | AK418 | Utqiaġvik | 71.2905 | -156.789 | -107,383.3 | 2,373,051.4 | **False** |

The origin is the EPSG:6393 (Alaska Albers) corner of window pixel (0, 0). The window geotransform is `(origin_x, 30.9223789666124, 0, origin_y, 0, -30.9223789666124)`.

**Utqiaġvik** lies outside the area EPA modeled (DATA_ISSUES #4). Its windows are all NaN and `modeled` is `False`. The API must check `modeled` and report no data. Without the check, the area metrics come out as 0.00 km², which looks like a real "no inundation" answer.

## 3. What the API derives

Everything comes from the one array per community. Values for 2100:

| Community | Low: sea level (ft) | Low: ≤1 km | Low: ≤5 km | Int: sea level (ft) | Int: ≤1 km | Int: ≤5 km | High: sea level (ft) | High: ≤1 km | High: ≤5 km |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| Kaktovik | +1.3 | 0.01 | 1.47 | +3.4 | 0.28 | 6.72 | +5.7 | 0.38 | 9.85 |
| Shishmaref | +0.8 | 0.01 | 1.34 | +3.0 | 0.14 | 6.16 | +6.0 | 0.54 | 8.57 |
| Newtok | +0.7 | 0.06 | 1.04 | +2.6 | 0.18 | 8.08 | +5.9 | 1.86 | 42.41 |
| Dillingham | +0.3 | 0.00 | 0.11 | +2.1 | 0.02 | 1.06 | +5.3 | 0.05 | 2.38 |
| Unalaska | −0.7 | 0.00 | 0.00 | +1.4 | 0.06 | 0.19 | +5.0 | 0.16 | 0.54 |
| Skagway | −4.4 | 0.00 | 0.00 | −2.7 | 0.00 | 0.00 | +0.2 | 0.00 | 0.01 |

The ≤1 km and ≤5 km columns give the area newly below sea level (km²) within that distance of the community point.

- **Year first below sea level** at the community point: only Unalaska's point falls below sea level by 2100, in the 2090s under Intermediate and the 2060s under High.
- **Newly above sea level** by 2100 within 5 km: Skagway 0.45 km² (Low) and 0.24 km² (Intermediate); Unalaska 0.13 km² (Low).

## 4. Maps

Each map shows the decade each pixel first falls below sea level, compared with 2020, under Intermediate (left) and High (right). These are the overlays the API will send (section 6), drawn on Esri World Imagery. The data exist only inside the dashed 10 km window. The window is a square in Alaska Albers, so it appears rotated on a north-up map. Rings mark 1 km and 5 km from the community point.

> ⚠️ **Note:** The land surface in these maps does not change over time. EPA compares each decade's projected sea level with one fixed 30 m elevation model (USGS National Map), the same for 2020 and 2100. So the maps do not account for shoreline erosion, sediment deposition, marsh build-up or permafrost thaw, or for seawalls and other structures. Regional land motion, such as the uplift at Skagway, is included because it is part of NOAA's sea level projections. On fast-changing coasts such as Shishmaref and Kaktovik, the real shoreline in 2100 may look quite different from these maps.

**Kaktovik.** Lagoons and barrier islands around Barter Island. Most of the new area is low tundra on the mainland shore south of the lagoon. The town itself (centre) stays above sea level through 2100 in all three scenarios.

![Kaktovik map](figures/map_AK176.jpg)

**Shishmaref.** Shishmaref sits on a barrier island (Sarichef). The lagoon behind it is already inundated in 2020; new inundation spreads along the island and the mainland shore. The community point itself stays above sea level through 2100.

![Shishmaref map](figures/map_AK358.jpg)

**Newtok.** Flat delta lowland: whole basins are inundated in one decade once the sea reaches their rim (DATA_ISSUES #5), which is why large yellow and orange blocks appear at once. Under High, 42 km² within 5 km is newly inundated by 2100.

![Newtok map](figures/map_AK271.jpg)

**Dillingham.** Nushagak River shores. New inundation is a narrow band along the banks, plus low marsh across the river under High.

![Dillingham map](figures/map_AK96.jpg)

**Unalaska.** Steep shores limit inundation to small low spots, but they include the area next to the community point, which falls below sea level in the 2090s (Intermediate) or 2060s (High). Dark blocks in the imagery are Esri's source mosaic, not data.

![Unalaska map](figures/map_AK415.jpg)

**Skagway.** The land rises faster than the sea. Under Intermediate, sea level falls 2.7 ft by 2100 and the edges of the area inundated in 2020 (violet) rise above sea level. Under High the sea starts rising again after 2060 but is only 0.2 ft above 2020 by 2100.

![Skagway map](figures/map_AK361.jpg)

### Depth for a chosen year

The other map product is water depth in one decade. This is Newtok in 2100. Much of the depth is on flattened water surfaces, so the same value covers whole lakes (DATA_ISSUES #5).

![Newtok depth below sea level, 2100](figures/depth_AK271_2100.jpg)

## 5. Change through time

The same query covers every decade and scenario. Each panel has its own y-axis.

![Sea level change since 2020](figures/curves_rise.png)

Relative sea level change since 2020. Sea level falls at Unalaska under Low (−0.7 ft by 2100) and at Skagway under Low (−4.4 ft) and Intermediate (−2.7 ft).

![Area newly below sea level within 5 km](figures/curves_new5km.png)

Area newly below sea level within 5 km. The jumps (e.g. Newtok, High: 5 km² in 2070, 26 km² in 2080) are whole basins inundated at once when the sea first reaches their rim (EDA quirk 3).

## 6. Mock API response

These files are for frontend work before the endpoint exists. The values are real, from the queries above. The endpoint path, parameters and URLs are placeholders for us to agree on.

| File | Contents |
|---|---|
| [`mock/slr_community_AK271_Intermediate.json`](mock/slr_community_AK271_Intermediate.json) | Newtok: summary for Low, Intermediate and High × 2020–2100, definitions, display labels, map overlay metadata and legends, download links |
| [`mock/slr_community_AK271_Intermediate_first_inundated.png`](mock/slr_community_AK271_Intermediate_first_inundated.png) | RGBA overlay, decade first below sea level (Web Mercator, 373 × 371 px) |
| [`mock/slr_community_AK271_Intermediate_depth_2100.png`](mock/slr_community_AK271_Intermediate_depth_2100.png) | RGBA overlay, depth below sea level in 2100 |
| [`mock/slr_community_AK271_Intermediate_first_inundated.tif`](mock/slr_community_AK271_Intermediate_first_inundated.tif) | GeoTIFF, year first inundated, in the native EPSG:6393 grid (no resampling). −1 = inundated in 2020; 0 = not by 2100 |
| [`mock/slr_community_AK418_nodata.json`](mock/slr_community_AK418_nodata.json) | Utqiaġvik: the no-data response |

Response fields:

| Field | Contents |
|---|---|
| `community` | `id`, `name`, `latitude`, `longitude`, `modeled` |
| `scenarios`, `years` | `["Low", "Intermediate", "High"]`, `[2020, 2030, …, 2100]` |
| `units`, `definitions` | units and plain-language definitions for each key |
| `labels` | display label for each key, e.g. `"new_inundation": "Newly below sea level"` |
| `point_first_inundated` | per scenario: first decade the community point is newly inundated, or `null` |
| `summary` | per scenario, one row per decade: `year`, `depth_ft_at_point`, `rise_ft`, `new_inundation_km2_1km`/`_5km`, `no_longer_inundated_km2_1km`/`_5km` |
| `maps.first_inundated`, `maps.depth` | `url`, `bounds` (`[[south, west], [north, east]]`), `legend` (label, colour, year or depth range per class) |
| `maps.data_window` | the window's native CRS, geotransform and size, for GIS use |
| `downloads` | GeoTIFF link |

One summary row (Newtok, Intermediate, 2100):

```json
{"year": 2100, "depth_ft_at_point": null, "rise_ft": 2.6,
 "new_inundation_km2_1km": 0.176, "no_longer_inundated_km2_1km": 0.0,
 "new_inundation_km2_5km": 8.076, "no_longer_inundated_km2_5km": 0.0}
```

The overlay PNGs are in Web Mercator (EPSG:3857) and transparent wherever there is nothing to draw. A Leaflet map places them with the `bounds` as given. Set `image-rendering: pixelated` on the overlay so the 30 m pixels stay sharp. If the frontend map uses EPSG:3338, the API can send an Albers PNG instead: it needs no reprojection, only the corner coordinates.

```js
const r = await (await fetch("/slr/community/AK271?scenario=Intermediate")).json();
if (!r.community.modeled) { showNoData(r.message); return; }
const ff = r.maps.first_inundated;
L.imageOverlay(ff.url, ff.bounds, { className: "pixelated" }).addTo(map);
```

No-data response (Utqiaġvik):

```json
{
  "community": {"id": "AK418", "name": "Utqiaġvik", "latitude": 71.2905, "longitude": -156.789, "modeled": false},
  "message": "EPA's sea level rise projections do not cover this community. No inundation data are available.",
  "summary": null, "maps": null, "downloads": null
}
```

## Checks

**90 of 90** derived values match `eda/tables/community_summary.csv`, which was computed from EPA's source rasters. Each of the six communities has 15 checked values:

- new area within 1 km and 5 km, Intermediate and High, 2050 and 2100;
- sea level change, Intermediate and High, 2050 and 2100;
- the decade the community point is first inundated, for Low, Intermediate and High. A decade after 2100 in the EDA table counts as "not by 2100".

Areas agree to 0.006 km² (the table's rounding) and sea level change to 0.01 ft.

**Caveats.**
- The imagery is a mosaic and shows seams (Unalaska, the Newtok lagoon).
- Overlays are reprojected with nearest neighbour, so their edges are stair-stepped at 30 m.
- Part of the newly inundated area is existing lakes joining the sea rather than dry land going under (DATA_ISSUES #5).

## Reproduce

```bash
export MPLCONFIGDIR=~/tmp/mpl PROJ_DATA=/import/home/jdpaul3/micromamba/envs/slr-eda/share/proj
/import/home/jdpaul3/micromamba/envs/slr-eda/bin/python demo/scripts/slr_demo.py   # writes demo/figures, demo/mock
```

The script runs in about 10 s on the login node. It needs network access to Zeus and to Esri's tile server; basemap tiles are cached in `<DATA>/cache/basemap_tiles`. It also writes `demo/demo_results.json`, which holds every query, timing, metric and check.

Imagery: Esri, Maxar, Earthstar Geographics. Data: EPA, doi:10.23719/1532235; NOAA 2022 sea level rise scenarios (median).
