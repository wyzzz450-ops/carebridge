# CareBridge, Project Part III (Jakher, Sein, Wu)

Report: `report/CareBridge_Part3_Report.docx`

| Folder | Content |
|---|---|
| `../part2/` | Part II files 01-05 are in ../part2 (part1/generate_baseline.py writes 01); Part III files run after them |
| `physical_model/` | 06 quote extension, 07 physical design, 08 test volume, 09 benchmark, Supabase guide |
| `workflow/` | Use-case and BPMN diagrams of the quote-to-policy workflow |
| `ml/` | NHANES preparation, diabetes-risk model, county segments, SQL loader; `outputs/` holds results and `10_load_model_outputs.sql` |
| `bigquery/` | Cloud analytics with BigQuery and BigQuery ML, plus click-by-click guide |
| `figures/` | Architecture and benchmark figures and their scripts; `screens/` holds the Supabase and BigQuery screenshots used in the report |
| `frontend/` | Clickable prototype of the quote-to-policy workflow (report Appendix C): open `index.html` in a browser |

Build order (PostgreSQL 16 or Supabase): 01-05, 06-09, then `ml/outputs/10_load_model_outputs.sql`.

## Raw public data (not included because of size, about 75 MB; free download)

| Source | Files | Download |
|---|---|---|
| CDC NHANES, August 2021-August 2023 | DEMO_L, GHB_L, BMX_L, BPXO_L, TCHOL_L, DIQ_L, BPQ_L, MCQ_L, SMQ_L, ALQ_L, PAQ_L, SLQ_L, DPQ_L (`.xpt`) | https://wwwn.cdc.gov/nchs/nhanes/continuousnhanes/default.aspx?Cycle=2021-2023 |
| CDC PLACES, County Data, 2025 release | one CSV (Export -> CSV), saved as `places_county_2025.csv` | https://data.cdc.gov/500-Cities-Places/PLACES-Local-Data-for-Better-Health-County-Data-20/swc5-untb |

The cleaned NHANES table (`ml/silver/nhanes_adults.csv`) and all model outputs are included.
To rebuild everything from the raw files: `bash ml/run_all.sh <folder with the .xpt files> <places_county_2025.csv>`.
