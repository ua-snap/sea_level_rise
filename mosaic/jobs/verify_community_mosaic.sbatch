#!/bin/bash
#SBATCH --job-name=slr-mosaic-verify
#SBATCH --partition=t1small
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --output=/import/beegfs/SNAP/jdpaul3/sea_level_rise_data/logs/verify_community_mosaic_%j.log

# GeoServer mosaic granules for the community SLR layers -> <DATA>/preprocessed/community_mosaic/
set -euo pipefail
E=/import/home/jdpaul3/micromamba/envs/slr-eda
export PATH=$E/bin:$PATH PROJ_DATA=$E/share/proj
cd /import/home/jdpaul3/sea_level_rise/mosaic
"$E/bin/python" verify_community_mosaic.py
