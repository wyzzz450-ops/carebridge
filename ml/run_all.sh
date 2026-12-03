#!/usr/bin/env bash
# Runs the whole Part III machine-learning pipeline.
# Usage: bash run_all.sh <folder with NHANES *_L.xpt files> <places_county_2025.csv>
set -euo pipefail
cd "$(dirname "$0")"
NHANES_DIR=${1:?folder with NHANES .xpt files}
PLACES=${2:?places_county_2025.csv}
mkdir -p silver outputs
python3 prepare_nhanes.py "$NHANES_DIR" silver/nhanes_adults.csv     # bronze -> silver
python3 train_risk_model.py silver/nhanes_adults.csv outputs         # Model A
python3 county_segments.py "$PLACES" outputs                         # Model B
python3 make_load_sql.py "$PLACES" outputs                           # -> outputs/10_load_model_outputs.sql
python3 export_for_report.py outputs                                 # -> outputs/report_inputs.json
echo "done: see outputs/"
