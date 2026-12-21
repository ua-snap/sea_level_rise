#!/bin/bash
#SBATCH --job-name=slr-convert
#SBATCH --partition=t1small
#SBATCH --array=0-69%10
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=24G
#SBATCH --time=01:30:00
#SBATCH --output=/import/beegfs/SNAP/jdpaul3/sea_level_rise_data/logs/convert_depth_%A_%a.log

# Convert all 70 Alaska depth rasters (FGDB) -> COG on a canonical grid. One layer per array task.
set -euo pipefail
E=/import/home/jdpaul3/micromamba/envs/slr-eda
export PROJ_DATA=$E/share/proj GDAL_CACHEMAX=4096 MPLCONFIGDIR=$HOME/tmp/mpl
cd /import/home/jdpaul3/sea_level_rise/eda/scripts
"$E/bin/python" convert_depth.py "$SLURM_ARRAY_TASK_ID"
