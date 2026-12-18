# CareBridge, Project Part IV (final) — Jakher, Sein, Wu

Report: `report/CareBridge_Final_Report.docx`

A working, data-driven application on the CareBridge database:

* **Web application** (`app/`): sign-in with five roles (patient, doctor, clinic staff, insurance billing staff, admin), each with its own dashboard; quote → price → issue policy; rate revisions with evidence; search doctors, hospitals and clinics with profile pages; booking with a visit type (consultation, follow-up, check-up, second opinion), rescheduling and cancelling; member dashboard with own health data and consent; claims queue; pipeline and model-approval screens.
* **Data-driven ML module** (`pipeline/`): watches the lake, ingests only changed files (SHA-256), reads visit notes with NLP, retrains only the model whose training data changed, quality gate, champion vs challenger, human approval, scoring with consent, drift check, run log.
* **Connectivity and ORM** (`carebridge/`): `cbdb` (psycopg2 if installed, otherwise libpq through ctypes) and `cborm` (declarative models, session with identity map and unit of work, lazy and `selectin` loading).

| Folder | Content |
|---|---|
| `sql/` | 01-05 Part II, 06-09 Part III (unchanged), 10 reference geography, 11 Part IV extension, 12 sign-in, roles, visit types, rescheduling |
| `setup_db.sh` | Builds the database from 01-08, 10-12 into an empty PostgreSQL 16 database (local or Supabase) |
| `carebridge/` | `cbdb.py`, `cborm.py`, `models.py` |
| `pipeline/` | `run.py` (the module), `nlp.py` (NLP-RF-1), `ml.py` (training), `prepare_nhanes.py`, CLI in `__main__.py` |
| `app/` | `server.py` (Flask API), `services.py` (use cases), `static/` (front end) |
| `tools/` | synthetic visit notes, NLP evaluation and challenge set, benchmarks, demo reset, scripted demo with screenshots |
| `figures/` | diagrams (`draw_p4.py`), `screens/` (all screenshots), `report/` (crops used in the report) |
| `data_lake/reference/` | NHANES silver table used only to give synthetic notes realistic values |

## Quick start

```bash
pip install flask pandas scikit-learn watchdog psycopg2-binary      # + playwright for screenshots
export CAREBRIDGE_DSN="host=localhost port=5432 dbname=carebridge user=postgres"
#   Supabase: postgresql://postgres:<password>@db.<project>.supabase.co:5432/postgres
./setup_db.sh "$CAREBRIDGE_DSN"

# public data (see part3/README.md for download links)
export NHANES_XPT=~/data/nhanes            # the 13 *_L.xpt files
export PLACES_CSV=~/data/places_county_2025.csv
tools/reset_demo.sh                        # first delivery (11 NHANES files, PLACES, 1,200 notes) + pipeline run 1

python -m app.server &                     # http://localhost:8000
python -m pipeline watch &                 # re-runs when files land in data_lake/landing
python tools/demo_scenario.py              # optional: replays the report's demo and screenshots
```

Demo accounts (synthetic people), password `carebridge`: `elena` (patient), `dr.ito` (doctor), `clinic` (clinic staff),
`billing` (insurance billing staff), `admin`. Set `CAREBRIDGE_SECRET` to a long random string in production.

Pipeline commands: `python -m pipeline run | watch | approve MODEL --by 13 --note "..." | score | status`.

Evidence scripts: `python tools/eval_nlp.py`, `python tools/nlp_challenge.py`, `python tools/benchmark_p4.py`.

All member-level data and visit notes are **synthetic test data**; NHANES and CDC PLACES are real public data.
