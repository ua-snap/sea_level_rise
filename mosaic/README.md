# Community sea level rise mosaics (GeoServer)

Two GeoServer ImageMosaic layers of EPA sea level rise inundation for Alaska coastal communities. They serve the frontend's maps through WMS, as SNAP's other apps do, and the API's numbers through one WCS request per community.

The data are the same 10 km windows as the rasdaman coverage ([`../coverage/README.md`](../coverage/README.md)): 325 × 325 pixels of 30.92 m around each community, exact cuts of EPA's grid in EPSG:6393 (Alaska Albers). They are limited to the **Low, Intermediate and High** scenarios and **2020–2100**. Source data and caveats: [`../eda/EDA.md`](../eda/EDA.md), [`../DATA_ISSUES.md`](../DATA_ISSUES.md).

## Layers

| Layer | Bands | Type | Values | Nodata |
|---|---|---|---|---|
| `slr_community_depth` | 27: scenario × decade | float32 | feet below projected local mean sea level (positive) | −9999 (not inundated) |
| `slr_community_first_inundated` | 3: Low, Intermediate, High | int16 | year the pixel first falls below sea level; see codes below | 0 (not inundated by 2100) |

**Depth bands** run scenario first, then decade: band 1 = Low 2020 … band 9 = Low 2100, band 10 = Intermediate 2020 … **band 18 = Intermediate 2100** … band 27 = High 2100. In general, band = 9 × (scenario index) + (year − 2020) / 10 + 1, with Low = 0, Intermediate = 1, High = 2.

**First-inundated codes**

| Value | Meaning | Map label |
|---|---|---|
| 2020 | inundated in 2020 (mostly existing water) | Below sea level in 2020 (mostly existing water) |
| 2030 … 2100 | decade first newly inundated | Newly below sea level 2030–2050 / 2060–2080 / 2090–2100 |
| 1 | inundated in 2020 but not in 2100 (land rising faster than the sea) | Above sea level by 2100 (land rising) |
| 0 | not inundated by 2100 (nodata) | (transparent) |

These match the classes in [`../demo/DEMO.md`](../demo/DEMO.md).

**Granules:** one GeoTIFF per modeled community and layer, 392 per layer, named `<layer>_<id>.tif` (e.g. `slr_community_depth_AK271.tif`). Each is tiled 256 × 256, band-interleaved, DEFLATE-compressed with no predictor, and has internal overviews at 2× and 4× (nearest neighbour). Every granule lies on EPA's pixel grid, so GeoServer mosaics them without resampling. Windows of nearby communities overlap, but overlapping pixels hold identical values, so it doesn't matter which granule GeoServer draws on top. Utqiaġvik lies outside the area EPA modeled and has no granule.

**Metadata for the API:** [`slr_community_mosaic.json`](slr_community_mosaic.json) (93 KB). It holds the band table, the first-inundated codes, and, for each of the 393 communities: name, latitude, longitude, `modeled`, and the window `bbox` in EPSG:6393. The API reads this file instead of a coverage description. When `modeled` is false, the API reports no data.

## Files

| File | Purpose |
|---|---|
| `build_community_mosaic.py` | writes the granules to `<DATA>/preprocessed/community_mosaic/<layer>/` from the coverage netCDF, copies the mosaic property files next to them, and writes `slr_community_mosaic.json` (`sbatch jobs/build_community_mosaic.sbatch`) |
| `verify_community_mosaic.py` | checks every granule against the netCDF and EPA's grid, mosaics all granules with GDAL to check overlaps, and spot-checks against the depth COGs (`sbatch jobs/verify_community_mosaic.sbatch`) |
| `geoserver/<layer>/indexer.properties`, `communityregex.properties` | ImageMosaic configuration, copied into each granule directory by the build |
| `geoserver/styles/*.sld` | WMS styles: depth (blue ramp) and first inundated (decade classes) |

`<DATA>` is `/import/beegfs/SNAP/jdpaul3/sea_level_rise_data`. Size: 0.27 GB for both layers together (depth 0.27 GB, first inundated 5 MB).

## Loading into GeoServer

A mosaic loads differently from a single GeoTIFF in these ways:

1. **Store type is ImageMosaic, and it points at a directory, not a file.** Copy each layer directory (`slr_community_depth/`, `slr_community_first_inundated/`) to the GeoServer data area as is: granules plus the two `.properties` files. Then in the web UI: *Stores → Add new store → Raster Data Sources → ImageMosaic*, with URL `file:/path/to/slr_community_depth`. Use the directory name as the store and layer name.
2. **GeoServer must be able to write in the directory the first time.** When it creates the store, GeoServer indexes the granules and writes several files next to them: the index shapefile (`slr_community_depth.shp`, `.dbf`, `.shx`, `.prj`, …), `slr_community_depth.properties` and `sample_image.dat`. Give the GeoServer user write access for that step; afterwards the directory can be read-only. Make everything readable (`chmod -R a+rX`).
3. **Put nothing else in the directory.** Every `*.tif` becomes a granule. `.aux.xml` files are ignored but are best left out. To change granules later, either delete the generated index files and recreate the store, or use the REST harvest operation. Don't edit the directory under a live store.
4. **Alternative: upload over REST.** Zip one layer directory (granules plus `.properties` files, about 0.27 GB for depth) and upload it with
   `curl -u <admin> -XPUT -H "Content-type: application/zip" --data-binary @slr_community_depth.zip <geoserver>/rest/workspaces/<ws>/coveragestores/slr_community_depth/file.imagemosaic`.
   Or use `external.imagemosaic` with the server-side directory path, if the files are already on the server.
5. **Layer settings** (in the layer page's *Coverage parameters*):
   - `BackgroundValues`: `-9999` for depth, `0` for first inundated, so empty areas stay nodata.
   - `MergeBehavior`: `FLAT` (the default).
   - Leave `InputTransparentColor` empty.
   - `SUGGESTED_TILE_SIZE`: `256,256`.
6. **CRS:** the declared SRS is EPSG:6393. SNAP's GeoServer accepted EPSG:6393 in a WMS GetMap test. If it isn't recognised when you publish, declare EPSG:3338 with "Force declared"; the two differ by under a metre.
7. **Band names (optional).** GeoServer names the bands generically. You can rename them under *Coverage Band Details* (e.g. `Intermediate_2100`), but the API and the styles use band numbers, so this only helps people browsing the layer.
8. **Styles:** add both SLDs from `geoserver/styles/` and make each the layer's default style. Each picks its band from the WMS `ENV` parameter: `ENV=band:18` for depth (default 18, Intermediate 2100), and `ENV=band:1|2|3` for first inundated (default 2, Intermediate).
9. **Enable WMS and WCS** on both layers. Turn on GeoWebCache tile caching for WMS if you like: the data never change. If tiles are cached, make `ENV` a cache parameter filter so each band gets its own tiles.

### Checks after loading
- `GetLegendGraphic` for each style shows the classes in the right order. The styles assume GeoServer's `intervals` rule: an entry's colour covers values from the previous entry's quantity up to its own. The first-inundated edges sit between the integer codes, so each code lands in exactly one class either way. Depth values exactly on a class edge (0.5, 1, 2, 3, 5, 8 ft) may land one class higher than in the demo figures.
- A WMS GetMap with `ENV=band:N` changes the picture. If it doesn't, this GeoServer version doesn't accept expressions in `SourceChannelName`. In that case, generate one style per band from the same template, and the frontend picks the style instead of `ENV`.
- A WCS GetCoverage for one window (below) returns 325 × 325 pixels, and the values match `slr_community_mosaic.json` and the granule.

## Requests

**WMS map** (frontend). Intermediate 2100 depth for Newtok's area:

```
<geoserver>/wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=<ws>:slr_community_depth&STYLES=slr_community_depth
  &ENV=band:18&CRS=EPSG:3857&BBOX=...&WIDTH=512&HEIGHT=512&FORMAT=image/png&TRANSPARENT=true
```

To show only one community's window and hide its neighbours' overlapping windows, add `CQL_FILTER=community='AK271'`. The `community` attribute comes from the granule file name (`communityregex.properties`).

**WCS values** (API): one request returns all 27 bands for a community. Inset the window's `bbox` by half a pixel (15.46 m) on each side, so the request selects exactly the window's pixels:

```
<geoserver>/ows?SERVICE=WCS&VERSION=2.0.1&REQUEST=GetCoverage&COVERAGEID=<ws>__slr_community_depth
  &SUBSET=X(minx+15.46,maxx-15.46)&SUBSET=Y(miny+15.46,maxy-15.46)&FORMAT=image/tiff
```

Check the axis labels in `DescribeCoverage`. SNAP's EPSG:3338 layers report `X Y`. The response is a 27-band GeoTIFF (about 11 MB uncompressed), which the data-api reads with `rioxarray`, the same way as the `/elevation/area` route. Band *n* is the *n*-th entry in `layers.slr_community_depth.bands` of the metadata JSON. The API then derives sea level change, newly inundated area within 1 and 5 km, and the decade the community point is first inundated, exactly as `demo/scripts/slr_demo.py` does from the rasdaman response.
