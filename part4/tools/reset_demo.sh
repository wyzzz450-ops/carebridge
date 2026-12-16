#!/usr/bin/env bash
# Rebuild the database and the lake, land the FIRST delivery and run the pipeline once.
#   first delivery = 11 of the 13 NHANES files (activity PAQ_L and sleep SLQ_L arrive later),
#                    CDC PLACES 2025, and synthetic visit notes for January-June 2026.
# Needs NHANES_XPT (folder with the 13 *.xpt files) and PLACES_CSV (places_county_2025.csv).
set -euo pipefail
cd "$(dirname "$0")/.."
NHANES_XPT="${NHANES_XPT:-/home/claude/p3/ml/bronze_nhanes}"
PLACES_CSV="${PLACES_CSV:-/home/claude/p3/ml/bronze_places/places_county_2025.csv}"
./setup_db.sh "${CAREBRIDGE_DSN:-host=/tmp port=5433 dbname=p4 user=postgres}"
rm -rf data_lake/landing data_lake/bronze data_lake/silver data_lake/gold data_lake/_truth
L=data_lake/landing
mkdir -p "$L/cdc_nhanes/cycle=2021-2023" "$L/cdc_places/release=2025"
for f in "$NHANES_XPT"/*.xpt; do
  case "$(basename "$f")" in PAQ_L.xpt|SLQ_L.xpt) ;; *) cp "$f" "$L/cdc_nhanes/cycle=2021-2023/";; esac
done
cp "$PLACES_CSV" "$L/cdc_places/release=2025/"
chmod -R u+w "$L"
python3 tools/make_visit_notes.py --from 2026-01-01 --to 2026-07-01 --patients 1200 --seed 1
python3 -m pipeline run
