#!/bin/bash
#SBATCH --job-name=slr-convert-trial
#SBATCH --partition=t1small
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=04:00:00
#SBATCH --output=/import/beegfs/SNAP/jdpaul3/sea_level_rise_data/logs/convert_trial_%j.log

# Ingest-readiness trial: convert two FGDB depth rasters to Cloud-Optimized GeoTIFF and
# measure time, size, valid-pixel count and value range. GDAL 3.12 is required (DATA_ISSUES.md #1).
set -euo pipefail
E=/import/home/jdpaul3/micromamba/envs/hydroviz_shp
export PATH=$E/bin:$PATH PROJ_DATA=$E/share/proj GDAL_CACHEMAX=4096
DATA=/import/beegfs/SNAP/jdpaul3/sea_level_rise_data
GDB=$DATA/raw/zenodo_15265448/extracted/2022_SLR_Data_R10_Alaska.gdb
OUT=$DATA/preprocessed/trial
mkdir -p "$OUT"
gdalinfo --version

for L in R10_Alaska_Depth_D2022_S200_Y2150 R10_Alaska_Depth_D2022_S030_Y2110; do
  echo "=== $L  start $(date +%T)"
  SECONDS=0
  gdal_translate -q -of COG -co COMPRESS=ZSTD -co PREDICTOR=3 -co LEVEL=9 -co BLOCKSIZE=512 \
      -co NUM_THREADS=8 -co SPARSE_OK=TRUE -co BIGTIFF=YES -co OVERVIEWS=NONE \
      "OpenFileGDB:\"$GDB\":$L" "$OUT/$L.tif"
  echo "translate seconds: $SECONDS  size: $(du -h --apparent-size "$OUT/$L.tif" | cut -f1)"
  SECONDS=0
  gdalinfo -stats -nomd "$OUT/$L.tif" | grep -E "Size is|Coordinate System is|PROJCRS|Pixel Size|NoData|Minimum=|STATISTICS_VALID_PERCENT" | head -8
  echo "stats seconds: $SECONDS"
done
echo "done $(date)"
