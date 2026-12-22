#!/bin/bash
#SBATCH --job-name=slr-cov-build
#SBATCH --partition=t1small
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=02:00:00
#SBATCH --output=/import/beegfs/SNAP/jdpaul3/sea_level_rise_data/logs/build_community_coverage_%j.log

# Community-centred depth coverage netCDF -> <DATA>/preprocessed/community_coverage/
set -euo pipefail
E=/import/home/jdpaul3/micromamba/envs/slr-eda
export PROJ_DATA=$E/share/proj
cd /import/home/jdpaul3/sea_level_rise/coverage
"$E/bin/python" build_community_coverage.py
