# CareBridge — Database Systems project (CSCI-GA.2433-001, Fall 2026)

Team: Lalit Dev Jakher (lj2692), Kaung Khant Sein (kks9886), Yunzhen Wu (yw9965)

CareBridge is a health-insurance and care-booking business with a data lake of public health data and
models that inform products, rates and prevention. The four parts build on each other:

| Folder | Part | What is in it |
|---|---|---|
| `part1/` | I — conceptual model | The conceptual model as data (`part1_conceptual_model.json`) and the generator that turns it into the baseline schema (`generate_baseline.py` -> `part2/01_baseline_generated.sql`) |
| `part2/` | II — logical model | `01`-`05`: baseline and optimized schema (53 tables in ref, ods, lake, ext, insight), sample data, 22 constraint tests, Supabase asset registration |
| `part3/` | III — physical design, workflow, ML, Big Data | `06`-`09` SQL, quote workflow diagrams, NHANES and PLACES models, BigQuery, front-end prototype, report |
| `part4/` | IV — final | Data-driven workflow application (Flask + our ORM), ML pipeline with re-training on change, final architecture, report |

Start with `part4/README.md`: `part4/setup_db.sh` builds the whole database (Parts II-IV) in one step.
