#!/bin/bash
#SBATCH --job-name=slr-extentgap
#SBATCH --partition=t1small
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=16G
#SBATCH --time=02:00:00
#SBATCH --output=/import/beegfs/SNAP/jdpaul3/sea_level_rise_data/logs/extent_gap_%j.log

# DATA_ISSUES #4 figure: clip High/2100 polygons near Utqiagvik and Attu (cached), then plot.
set -euo pipefail
E=/import/home/jdpaul3/micromamba/envs/slr-eda
export PROJ_DATA=$E/share/proj MPLCONFIGDIR=$HOME/tmp/mpl
cd /import/home/jdpaul3/sea_level_rise/eda/scripts
"$E/bin/python" extent_gap.py
