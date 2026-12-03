# Deploying the Part III physical design on Supabase

Same project as Part II (`carebridge`). Part II files 01-05 are already loaded there.
If the project was paused, open it in the dashboard and click **Restore** first.

SQL Editor -> New query -> paste a whole file -> **Run**. If Supabase warns about
destructive operations or Row Level Security, choose **Run without RLS** (these schemas
are not exposed through the Supabase API).

| Order | File | Expected result |
|---|---|---|
| 1 | `physical_model/06_quote_extension.sql` | Success (quote tables, rating areas, rate book) |
| 2 | `physical_model/07_physical_design.sql` | 27 rows on Supabase: partitioned tables, 4 materialized views and the 19 indexes this file creates (the 20th new index, `uq_one_applicant`, is in file 06) -> **Screenshot E** |
| 3 | `physical_model/08_volume_data.sql` | row counts (about 10k people, 100k slots, 59k appointments, 33k claims, 15k quotes, 79k quote events) -> **Screenshot F** |
| 4 | `physical_model/09_benchmark.sql` | 8 rows, time with and without each design choice -> **Screenshot G** |
| 5 | `ml/outputs/10_load_model_outputs.sql` | models registered, ~3,000 county segments loaded -> **Screenshot H** |

File 08 takes about 20 seconds locally; on the Supabase free plan allow a minute.
Timings in file 09 will differ from run to run; the ratio between the two
columns is what to compare.

Re-running: files 06-08 are written for a database that already has Part II loaded once.
To start over, re-run Part II files 01-03 first (they drop and rebuild their schemas).
