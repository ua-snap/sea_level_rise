#!/bin/bash
#SBATCH --job-name=slr-cov-verify
#SBATCH --partition=t1small
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=01:00:00
#SBATCH --output=/import/beegfs/SNAP/jdpaul3/sea_level_rise_data/logs/verify_community_coverage_%j.log

# Verify the community coverage netCDF against independent reads.
set -euo pipefail
E=/import/home/jdpaul3/micromamba/envs/slr-eda
export PROJ_DATA=$E/share/proj
cd /import/home/jdpaul3/sea_level_rise/coverage
"$E/bin/python" verify_community_coverage.py
