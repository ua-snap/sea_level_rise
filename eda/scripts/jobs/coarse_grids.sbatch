#!/bin/bash
#SBATCH --job-name=slr-coarse
#SBATCH --partition=t1small
#SBATCH --array=0-69%20
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=12G
#SBATCH --time=01:00:00
#SBATCH --output=/import/beegfs/SNAP/jdpaul3/sea_level_rise_data/logs/coarse_grids_%A_%a.log

# Coarse (32 px, ~1 km) wet / new / lost / min-depth grids + depth histograms, one COG per task.
set -euo pipefail
E=/import/home/jdpaul3/micromamba/envs/slr-eda
export PROJ_DATA=$E/share/proj GDAL_CACHEMAX=2048 MPLCONFIGDIR=$HOME/tmp/mpl
cd /import/home/jdpaul3/sea_level_rise/eda/scripts
"$E/bin/python" coarse_grids.py "$SLURM_ARRAY_TASK_ID"
