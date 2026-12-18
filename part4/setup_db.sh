#!/usr/bin/env bash
# Build the CareBridge database from scratch: Part II (01-05), Part III (06-08), Part IV (10-15).
# Usage: ./setup_db.sh "<libpq connection string to an EMPTY database>"
#   local:    ./setup_db.sh "host=localhost port=5432 dbname=carebridge user=postgres"
#   Supabase: ./setup_db.sh "postgresql://postgres:<password>@db.<project>.supabase.co:5432/postgres"
set -euo pipefail
DSN="${1:-${CAREBRIDGE_DSN:-host=/tmp port=5433 dbname=p4 user=postgres}}"
cd "$(dirname "$0")/sql"
psql "$DSN" -q -v ON_ERROR_STOP=1 -c "CREATE SCHEMA IF NOT EXISTS extensions" \
     -c "DO \$\$ BEGIN EXECUTE format('ALTER DATABASE %I SET search_path = \"\$user\", public, extensions', current_database()); END \$\$"
for f in 01_baseline_generated.sql 02_optimized_schema.sql 03_sample_data.sql 04_constraint_tests.sql \
         05_register_supabase_assets.sql 06_quote_extension.sql 07_physical_design.sql 08_volume_data.sql \
         10_reference_geography.sql 11_p4_extension.sql 12_booking_insurance.sql \
         13_booking_insurance_tests.sql 14_roles_and_care.sql 15_visit_rules.sql; do
  echo "== $f"
  psql "$DSN" -q -v ON_ERROR_STOP=1 -f "$f" > /dev/null
done
echo "database ready"
