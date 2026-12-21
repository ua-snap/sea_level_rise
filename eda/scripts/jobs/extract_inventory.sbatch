#!/bin/bash
#SBATCH --job-name=slr-extract-inv
#SBATCH --partition=t1small
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=02:00:00
#SBATCH --output=/import/beegfs/SNAP/jdpaul3/sea_level_rise_data/logs/extract_inventory_%j.log

# Unzip the 2022 Alaska FGDB (6.6 GB zip -> ~58 GB), lock it read-only, then inventory its layers.
set -euo pipefail
DATA=/import/beegfs/SNAP/jdpaul3/sea_level_rise_data
SRC=$DATA/raw/zenodo_15265448
OUT=$SRC/extracted
PY=/import/home/jdpaul3/micromamba/envs/slr-eda/bin/python
REPO=/import/home/jdpaul3/sea_level_rise
export MPLCONFIGDIR=$HOME/tmp/mpl
export PROJ_DATA=/import/home/jdpaul3/micromamba/envs/slr-eda/share/proj

echo "start $(date)"
mkdir -p "$OUT"
unzip -q -n "$SRC/2022_SLR_Data_R10_Alaska.gdb.zip" -d "$OUT"
n=$(find "$OUT/2022_SLR_Data_R10_Alaska.gdb" -type f | wc -l)
echo "extracted files: $n (zip lists 1877); size: $(du -sh "$OUT" | cut -f1)"
chmod -R a-w "$OUT" "$SRC"/*.zip "$SRC"/*.jpg "$DATA"/raw/zenodo_15212258/*
echo "unzipped + locked read-only $(date)"

cd "$REPO/eda/scripts"
"$PY" inventory.py "$OUT/2022_SLR_Data_R10_Alaska.gdb"
echo "done $(date)"
