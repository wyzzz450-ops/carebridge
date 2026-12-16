# Part II — logical model

Run in order on PostgreSQL 16 (local or Supabase): `01_baseline_generated.sql` (generated from Part I),
`02_optimized_schema.sql`, `03_sample_data.sql`, `04_constraint_tests.sql` (22 tests, all must pass),
`05_register_supabase_assets.sql`. Part III files (`../part3/physical_model/06-09`) run after these;
`../part4/setup_db.sh` runs everything.
