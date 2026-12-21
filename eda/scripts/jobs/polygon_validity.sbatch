#!/bin/bash
#SBATCH --job-name=slr-polyvalid
#SBATCH --partition=t1small
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=96G
#SBATCH --time=03:00:00
#SBATCH --output=/import/beegfs/SNAP/jdpaul3/sea_level_rise_data/logs/polygon_validity_%j.log

# Geometry validity of the 70 Area polygon layers + wet-outside-polygon diagnostics.
set -euo pipefail
E=/import/home/jdpaul3/micromamba/envs/slr-eda
export PROJ_DATA=$E/share/proj MPLCONFIGDIR=$HOME/tmp/mpl
cd /import/home/jdpaul3/sea_level_rise/eda/scripts
"$E/bin/python" polygon_validity.py 12
