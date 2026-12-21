#!/bin/bash
#SBATCH --job-name=slr-community
#SBATCH --partition=t1small
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=03:00:00
#SBATCH --output=/import/beegfs/SNAP/jdpaul3/sea_level_rise_data/logs/community_inundation_%j.log

# Step 5: inundation metrics for all 566 SNAP points x 70 scenario/year layers.
set -euo pipefail
E=/import/home/jdpaul3/micromamba/envs/slr-eda
export PROJ_DATA=$E/share/proj GDAL_CACHEMAX=1024 MPLCONFIGDIR=$HOME/tmp/mpl
cd /import/home/jdpaul3/sea_level_rise/eda/scripts
"$E/bin/python" community_inundation.py 8
