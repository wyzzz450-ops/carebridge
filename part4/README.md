# CareBridge, Project Part IV (final) — Jakher, Sein, Wu

Report: `report/CareBridge_Final_Report.docx`

A working, data-driven application on the CareBridge database:

* **Web application** (`app/`): sign-in with five roles (patient, doctor, clinic staff, insurance billing staff, admin), each with its own dashboard; quote → price → issue policy; rate revisions with evidence; search doctors, hospitals and clinics with profile pages; booking with a visit type (consultation, follow-up, check-up, second opinion), paid by the member's insurance or by themselves, rescheduling and cancelling; member dashboard with own health data and consent; claims queue; pipeline and model-approval screens.
* **Data-driven ML module** (`pipeline/`): watches the lake, ingests only changed files (SHA-256), reads visit notes with NLP, retrains only the model whose training data changed, quality gate, champion vs challenger, human approval, scoring with consent, drift check, run log.
* **Connectivity and ORM** (`carebridge/`): `cbdb` (psycopg2 if installed, otherwise libpq through ctypes) and `cborm` (declarative models, session with identity map and unit of work, lazy and `selectin` loading).

| Folder | Content |
|---|---|
| `sql/` | 01-05 Part II, 06-09 Part III (unchanged), 10 reference geography, 11 Part IV extension, 12 insurance on a booked visit, 13 its tests, 14 sign-in, roles, visit types, rescheduling, 15 rules for rescheduled visits and check-in |
| `setup_db.sh` | Builds the database from 01-08, 10-15 into an empty PostgreSQL 16 database (local or Supabase) |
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

Tests: `sql/04_constraint_tests.sql` and `sql/13_booking_insurance_tests.sql` run inside `setup_db.sh`; `python tools/test_booking_insurance.py` tests the booking use cases against the database and rolls everything back. `python tools/test_roles_and_workflows.py` tests rescheduling, the hospital and clinic search, the profile pages, sign-in, the role dashboards and check-in the same way, and calls every route to check its sign-in and role guard.

## Front end

One page with plain JavaScript (`app/static/index.html`, `app/static/app.js`), no build step. The tabs depend on who is signed in: guests see Get a quote and Find care; patients My account, Find care and Get a quote; doctors My schedule; clinic staff the Clinic dashboard; insurance billing staff the Claims queue, Claims and Insights; the administrator Pipeline & models, Rates, Insights, Claims and Users. The API checks the same role on every request. Two header switches are saved in the browser:

- **Technical details** shows the table names, model ids, note offsets and the per-request SQL timing bar, for grading and debugging. Members see plain wording without it.
- **Dark mode**.

Actions that change records (accept a policy, publish a rate revision, withdraw consent) ask for confirmation first. Below 760px wide the tabs fold into a menu and the quote price stays at the top of the screen.


## Paying for a visit with insurance (UC-B3)

When a member books a slot, they choose **Use my insurance** or **Pay the fee myself**. With insurance they give the policy number and member ID from their card (or pick their saved card), and **Check my coverage** shows what they will pay before they confirm.

* `POST /api/insurance/check` (`check_coverage`) writes nothing. The visit is covered when the policy is ACTIVE on the visit date, the member is its COVERED_MEMBER on that date, and their coverage includes the visit's benefit (OFFICE in person, TELE online). In network and covered, the member pays the copay (never more than the fee); otherwise the full fee. An unknown policy and a policy that does not cover the member get the same answer, so the form cannot be used to find policy numbers.
* `POST /api/appointments` with `"insurance": {"policy_number": ..., "member_id": ...}` checks again before writing, then records the visit's PRIMARY `ods.visit_coverage` row (the row a claim references; ELIGIBLE, NEEDS_REVIEW when out of network, NOT_ELIGIBLE when the plan lacks the benefit) and an `ods.appointment_insurance` row with the price shown.
* `GET /api/me/insurance` lists the member's active policies for the saved-card button.
* The database checks it again: `ods.appointment_insurance` must point at the visit's coverage row, and a trigger refuses a policy that is not ACTIVE or a member role that is not in force on the visit date (sql/12).

Not covered yet: completing a visit does not create its claim, and cancelling a visit keeps its coverage row.

All member-level data and visit notes are **synthetic test data**; NHANES and CDC PLACES are real public data.
