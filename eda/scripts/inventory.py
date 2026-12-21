"""Inventory every layer in a File Geodatabase (raster and vector).

Writes:
  eda/tables/inventory_<gdb>.csv              one row per layer (repo, small)
  <DATA>/inventory/inventory_<gdb>.json        full gdalinfo/ogrinfo-style details (beegfs)

Opens the geodatabase read-only. Usage:
  python inventory.py [path/to/file.gdb]
"""

import json
import sys
from pathlib import Path

import pandas as pd
from osgeo import gdal, ogr, osr

import slr

gdal.UseExceptions()
ogr.UseExceptions()


def srs_summary(wkt):
    if not wkt:
        return {"crs_name": None, "epsg": None}
    s = osr.SpatialReference(wkt=wkt)
    s.AutoIdentifyEPSG()
    return {"crs_name": s.GetName(), "epsg": s.GetAuthorityCode(None)}


def vector_layers(gdb):
    ds = gdal.OpenEx(str(gdb), gdal.OF_VECTOR | gdal.OF_READONLY)
    rows = []
    for i in range(ds.GetLayerCount()):
        lyr = ds.GetLayer(i)
        ext = lyr.GetExtent()  # (minx, maxx, miny, maxy)
        srs = lyr.GetSpatialRef()
        defn = lyr.GetLayerDefn()
        fields = [
            f"{defn.GetFieldDefn(j).GetName()}:{defn.GetFieldDefn(j).GetTypeName()}"
            for j in range(defn.GetFieldCount())
        ]
        rows.append(
            {
                "layer": lyr.GetName(),
                "kind": "vector",
                "geom_type": ogr.GeometryTypeToName(lyr.GetGeomType()),
                "n_features": lyr.GetFeatureCount(),
                "fields": ";".join(fields),
                "xmin": ext[0], "xmax": ext[1], "ymin": ext[2], "ymax": ext[3],
                **srs_summary(srs.ExportToWkt() if srs else None),
            }
        )
    return rows


def raster_layers(gdb):
    ds = gdal.OpenEx(str(gdb), gdal.OF_RASTER | gdal.OF_READONLY)
    subs = ds.GetSubDatasets() if ds else []
    rows = []
    for sub_path, _desc in subs:
        name = sub_path.split(":")[-1]
        try:
            r = gdal.Open(sub_path, gdal.GA_ReadOnly)
        except RuntimeError as ex:
            # Record unreadable rasters (e.g. catalog entry whose fras_blk_ table is missing)
            rows.append({"layer": name, "kind": "raster", "subdataset": sub_path,
                         "open_error": str(ex).splitlines()[0]})
            continue
        gt = r.GetGeoTransform()
        b = r.GetRasterBand(1)
        rows.append(
            {
                "layer": name,
                "kind": "raster",
                "subdataset": sub_path,
                "open_error": None,
                "width": r.RasterXSize,
                "height": r.RasterYSize,
                "n_bands": r.RasterCount,
                "dtype": gdal.GetDataTypeName(b.DataType),
                "nodata": b.GetNoDataValue(),
                "res_x": gt[1], "res_y": gt[5],
                "xmin": gt[0], "xmax": gt[0] + gt[1] * r.RasterXSize,
                "ymax": gt[3], "ymin": gt[3] + gt[5] * r.RasterYSize,
                "block": "x".join(map(str, b.GetBlockSize())),
                "units": b.GetUnitType() or None,
                **srs_summary(r.GetProjection()),
            }
        )
    return rows, subs


def main(gdb):
    gdb = Path(gdb)
    vec = vector_layers(gdb)
    ras, subs = raster_layers(gdb)
    rows = vec + ras
    for row in rows:
        parsed = slr.parse_layer_name(row["layer"])
        row["name_parses"] = parsed is not None
        if parsed:
            row.update({k: parsed[k] for k in ("region", "location", "type", "source", "scenario_code", "year")})
    df = pd.DataFrame(rows)
    stem = gdb.name.replace(".gdb", "")
    slr.TABLES.mkdir(parents=True, exist_ok=True)
    slr.INVENTORY.mkdir(parents=True, exist_ok=True)
    df.drop(columns=["subdataset", "fields"], errors="ignore").to_csv(slr.TABLES / f"inventory_{stem}.csv", index=False)
    with open(slr.INVENTORY / f"inventory_{stem}.json", "w") as f:
        json.dump({"gdb": str(gdb), "gdal_version": gdal.__version__, "raster_subdatasets": subs, "layers": rows}, f, indent=1, default=str)

    print(f"GDAL {gdal.__version__}")
    print(f"{gdb.name}: {len(vec)} vector layers, {len(ras)} raster layers")
    print(df.groupby(["kind"] + (["type"] if "type" in df else [])).size().to_string())
    if "open_error" in df and df["open_error"].notna().any():
        print("Rasters that FAILED to open:")
        print(df.loc[df["open_error"].notna(), ["layer", "open_error"]].to_string(index=False))
    if (~df["name_parses"]).any():
        print("Layers NOT matching documented naming pattern:")
        print(df.loc[~df["name_parses"], ["kind", "layer"]].to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else slr.AK_2022_GDB)
