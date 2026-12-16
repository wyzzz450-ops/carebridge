-- =====================================================================================
-- CareBridge | Project Part III | 07 Physical database design
-- Target: PostgreSQL 15+ (deployed on Supabase; production target Azure Database for
-- PostgreSQL - Flexible Server). Runs after Part II 01-05 and Part III 06.
-- Each decision is tagged [P1]..[P12]; report Section 2 explains every tag.
-- =====================================================================================

-- Supabase keeps extensions in schema "extensions" (already on its search_path);
-- add it here too so explicit operator classes such as gin_trgm_ops resolve anywhere.
SET search_path = "$user", public, extensions;

-- pg_trgm powers fuzzy name search; Supabase keeps extensions in schema "extensions"
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'extensions') THEN
        EXECUTE 'CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA extensions';
    ELSE
        EXECUTE 'CREATE EXTENSION IF NOT EXISTS pg_trgm';
    END IF;
END $$;

-- =====================================================================================
-- PARTITIONING
-- Rule we followed: partition only tables that (a) grow without bound with time,
-- (b) are almost always read for a recent time window, and (c) are not the target of
-- foreign keys (a partitioned table's primary key must contain the partition key, which
-- would force that column into every referencing table).
-- =====================================================================================

-- [P1] ods.quote_event: append-only workflow log, read by month -> RANGE by month.
ALTER TABLE ods.quote_event RENAME TO quote_event_unpartitioned;
CREATE TABLE ods.quote_event (
    quote_id    BIGINT      NOT NULL REFERENCES ods.quote ON DELETE CASCADE,
    event_seq   INTEGER     NOT NULL CHECK (event_seq > 0),
    event_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    event_type  VARCHAR(20) NOT NULL CHECK (event_type IN
        ('STARTED','DETAILS_ENTERED','ADDRESS_VERIFIED','PRICED','PRESENTED','ACCEPTED','DECLINED',
         'EXPIRED','IDENTITY_VERIFIED','PAYMENT_SET_UP','POLICY_ISSUED')),
    actor       VARCHAR(10) NOT NULL CHECK (actor IN ('CUSTOMER','SYSTEM','AGENT','UNDERWRITER')),
    detail      JSONB       NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (quote_id, event_seq, event_at)          -- must include the partition key
) PARTITION BY RANGE (event_at);
INSERT INTO ods.quote_event SELECT * FROM ods.quote_event_unpartitioned;  -- (empty on a fresh build)
DROP TABLE ods.quote_event_unpartitioned;

-- The Part II feature view reads county_indicator; drop it here and recreate it unchanged below.
DROP VIEW insight.v_patient_features;

-- [P2] ext.county_indicator: one release per year, queries ask for the latest year,
-- old releases are archived -> RANGE by period_year (yearly partitions can be detached).
ALTER TABLE ext.county_indicator RENAME TO county_indicator_unpartitioned;
ALTER INDEX ext.ix_county_ind_measure RENAME TO ix_county_ind_measure_old;
ALTER TABLE ext.county_indicator_unpartitioned RENAME CONSTRAINT county_indicator_pkey TO county_indicator_old_pkey;
CREATE TABLE ext.county_indicator (
    county_fips CHAR(5)       NOT NULL REFERENCES ref.county,
    measure_id  VARCHAR(40)   NOT NULL REFERENCES ref.measure,
    period_year SMALLINT      NOT NULL CHECK (period_year BETWEEN 1990 AND 2100),
    value_type  VARCHAR(12)   NOT NULL CHECK (value_type IN ('CRUDE','AGE_ADJUSTED','PERCENT','RATE','INDEX','COUNT','MEDIAN')),
    value       NUMERIC(14,4) NOT NULL,
    ci_low      NUMERIC(14,4),
    ci_high     NUMERIC(14,4),
    asset_id    BIGINT        NOT NULL REFERENCES lake.data_asset,
    PRIMARY KEY (period_year, measure_id, county_fips, value_type),   -- partition key first
    CHECK (ci_low IS NULL OR ci_high IS NULL OR ci_low <= ci_high)
) PARTITION BY RANGE (period_year);
CREATE TABLE ext.county_indicator_y2022 PARTITION OF ext.county_indicator FOR VALUES FROM (2022) TO (2023);
CREATE TABLE ext.county_indicator_y2023 PARTITION OF ext.county_indicator FOR VALUES FROM (2023) TO (2024);
CREATE TABLE ext.county_indicator_y2024 PARTITION OF ext.county_indicator FOR VALUES FROM (2024) TO (2025);
CREATE TABLE ext.county_indicator_y2025 PARTITION OF ext.county_indicator FOR VALUES FROM (2025) TO (2026);
CREATE TABLE ext.county_indicator_older PARTITION OF ext.county_indicator DEFAULT;
INSERT INTO ext.county_indicator SELECT * FROM ext.county_indicator_unpartitioned;
DROP TABLE ext.county_indicator_unpartitioned;
CREATE INDEX ix_county_ind_county ON ext.county_indicator (county_fips, measure_id);

-- Part II feature view, recreated unchanged on top of the partitioned table
CREATE VIEW insight.v_patient_features AS
WITH consented AS (
    SELECT DISTINCT patient_party_id FROM ods.data_use_consent
    WHERE consent_type = 'ANALYTICS' AND revoked_at IS NULL
),
latest_factor AS (
    SELECT DISTINCT ON (patient_party_id, factor_code) patient_party_id, factor_code, value_numeric, value_text
    FROM ods.patient_risk_factor
    ORDER BY patient_party_id, factor_code, observed_on DESC
),
county_latest AS (
    SELECT DISTINCT ON (county_fips, measure_id) county_fips, measure_id, value
    FROM ext.county_indicator WHERE value_type IN ('CRUDE','MEDIAN','PERCENT')
    ORDER BY county_fips, measure_id, period_year DESC
)
SELECT p.party_id AS patient_party_id,
       date_part('year', age(p.date_of_birth))::INT AS age_years,
       p.sex_at_birth,
       cc.county_fips,
       MAX(cl.value) FILTER (WHERE cl.measure_id = 'PLACES.OBESITY')   AS county_obesity_pct,
       MAX(cl.value) FILTER (WHERE cl.measure_id = 'PLACES.CSMOKING')  AS county_smoking_pct,
       MAX(cl.value) FILTER (WHERE cl.measure_id = 'PLACES.LPA')       AS county_inactivity_pct,
       MAX(cl.value) FILTER (WHERE cl.measure_id = 'AQI.MEDIAN')       AS county_median_aqi,
       MAX(lf.value_text)    FILTER (WHERE lf.factor_code = 'SMOKING_STATUS')      AS smoking_status,
       MAX(lf.value_numeric) FILTER (WHERE lf.factor_code = 'PHYSICAL_ACTIVITY')   AS daily_steps,
       MAX(lf.value_numeric) FILTER (WHERE lf.factor_code = 'SLEEP_HOURS')         AS sleep_hours,
       MAX(lf.value_numeric) FILTER (WHERE lf.factor_code = 'BMI')                 AS bmi,
       BOOL_OR(lf.factor_code = 'FAMILY_HISTORY')                                  AS any_family_history
FROM consented c
JOIN ods.person p                         ON p.party_id = c.patient_party_id
LEFT JOIN ods.v_patient_current_county cc ON cc.patient_party_id = p.party_id
LEFT JOIN county_latest cl                ON cl.county_fips = cc.county_fips
LEFT JOIN latest_factor lf                ON lf.patient_party_id = p.party_id
GROUP BY p.party_id, p.date_of_birth, p.sex_at_birth, cc.county_fips;
COMMENT ON VIEW insight.v_patient_features IS 'Hybrid structured + lake feature set; consenting patients only';

-- [P3] insight.patient_risk_score: every scoring run appends a row per member and
-- condition; dashboards read the latest run -> RANGE by quarter of scored_at.
ALTER TABLE insight.patient_risk_score RENAME TO patient_risk_score_unpartitioned;
ALTER TABLE insight.patient_risk_score_unpartitioned RENAME CONSTRAINT patient_risk_score_pkey TO patient_risk_score_old_pkey;
DROP TRIGGER trg_score_allowed ON insight.patient_risk_score_unpartitioned;
CREATE TABLE insight.patient_risk_score (
    patient_party_id BIGINT       NOT NULL REFERENCES ods.patient ON DELETE CASCADE,
    condition_code   VARCHAR(20)  NOT NULL REFERENCES ref.chronic_condition,
    model_id         VARCHAR(40)  NOT NULL REFERENCES insight.model_registry,
    scored_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    risk_score       NUMERIC(5,4) NOT NULL CHECK (risk_score BETWEEN 0 AND 1),
    risk_band        VARCHAR(8)   NOT NULL CHECK (risk_band IN ('LOW','MODERATE','HIGH')),
    top_factors      JSONB        NOT NULL DEFAULT '[]'::jsonb,
    PRIMARY KEY (patient_party_id, condition_code, model_id, scored_at)
) PARTITION BY RANGE (scored_at);
CREATE TABLE insight.patient_risk_score_2026q3 PARTITION OF insight.patient_risk_score FOR VALUES FROM ('2026-07-01') TO ('2026-10-01');
CREATE TABLE insight.patient_risk_score_2026q4 PARTITION OF insight.patient_risk_score FOR VALUES FROM ('2026-10-01') TO ('2027-01-01');
CREATE TABLE insight.patient_risk_score_2027q1 PARTITION OF insight.patient_risk_score FOR VALUES FROM ('2027-01-01') TO ('2027-04-01');
CREATE TABLE insight.patient_risk_score_other  PARTITION OF insight.patient_risk_score DEFAULT;
CREATE TRIGGER trg_score_allowed BEFORE INSERT OR UPDATE ON insight.patient_risk_score
    FOR EACH ROW EXECUTE FUNCTION insight.check_score_allowed();     -- consent + approved model, as in Part II
INSERT INTO insight.patient_risk_score SELECT * FROM insight.patient_risk_score_unpartitioned;
DROP TABLE insight.patient_risk_score_unpartitioned;

-- Monthly partitions for quote_event: 2026-01 .. 2027-06, plus a default catch-all.
DO $$
DECLARE m DATE := DATE '2026-01-01';
BEGIN
    WHILE m < DATE '2027-07-01' LOOP
        EXECUTE format('CREATE TABLE ods.quote_event_%s PARTITION OF ods.quote_event FOR VALUES FROM (%L) TO (%L)',
                       to_char(m, 'YYYY_MM'), m, (m + INTERVAL '1 month')::date);
        m := (m + INTERVAL '1 month')::date;
    END LOOP;
    EXECUTE 'CREATE TABLE ods.quote_event_default PARTITION OF ods.quote_event DEFAULT';
END $$;

-- [P4] Claims are NOT partitioned (yet). CLAIM is referenced by CLAIM_ITEM,
-- CLAIM_DIAGNOSIS and lake.claim_document; partitioning would add a date column to
-- all of their keys. At CareBridge's volume (millions of rows, not billions) a BRIN
-- index on submitted_at [P7] gives most of the time-window benefit. Revisit at ~100M rows.

-- =====================================================================================
-- INDEXES (added on top of the 22 from Part II)
-- =====================================================================================
-- [P5] Covering index for "find a doctor": specialty -> providers, without a heap visit.
CREATE INDEX ix_prov_spec_cover ON ods.provider_specialty (specialty_code) INCLUDE (provider_party_id, is_primary);
DROP INDEX ods.ix_prov_spec_specialty;                  -- superseded by the covering index

-- [P6] Partial index for bookable slots: only OPEN slots, ordered per provider and time.
CREATE INDEX ix_slot_open_provider ON ods.appointment_slot (provider_party_id, start_time) WHERE availability = 'OPEN';

-- [P7] BRIN indexes on columns that grow with time on append-mostly tables: tiny
-- (a few pages) yet prune whole block ranges for date-window scans.
CREATE INDEX brin_claim_submitted ON ods.claim USING brin (submitted_at);
-- (No BRIN on appointment.booked_at: appointments are clustered by patient [P10], so
--  their physical order does not follow time and a BRIN index there would not prune.)
CREATE INDEX brin_quote_event_at  ON ods.quote_event USING brin (event_at);

-- [P8] Trigram indexes for fuzzy name search (typos, partial names) in the directory.
CREATE INDEX trgm_person_last_name ON ods.person USING gin (last_name gin_trgm_ops);
CREATE INDEX trgm_facility_name    ON ods.facility USING gin (facility_name gin_trgm_ops);

-- [P9] Quote workflow access paths.
CREATE INDEX ix_quote_prospect ON ods.quote (prospect_party_id, created_at DESC);
CREATE INDEX ix_quote_open_expiry ON ods.quote (expires_at) WHERE status IN ('PRICED','PRESENTED');  -- nightly expiry job
CREATE INDEX ix_quote_member_party ON ods.quote_member (party_id);
CREATE INDEX ix_quote_benefit_benefit ON ods.quote_benefit (plan_id, benefit_code);
CREATE INDEX ix_quote_plan ON ods.quote (plan_id);
CREATE INDEX ix_quote_area ON ods.quote (rating_area_code);

-- =====================================================================================
-- [P10] CLUSTERING and storage parameters
-- =====================================================================================
-- A patient's history is read together, so store appointments in patient order.
CLUSTER ods.appointment USING ix_appt_patient;
-- Slots are read per provider and time window (booking screen): store in key order.
CLUSTER ods.appointment_slot USING appointment_slot_pkey;
-- Appointments change status (BOOKED -> COMPLETED); leave 10% free space per page so
-- updates stay on the same page (HOT updates, no index churn).
ALTER TABLE ods.appointment SET (fillfactor = 90);
ALTER TABLE ods.quote       SET (fillfactor = 85);   -- status changes several times
-- Vacuum hot tables earlier than the 20% default.
ALTER TABLE ods.appointment SET (autovacuum_vacuum_scale_factor = 0.05, autovacuum_analyze_scale_factor = 0.02);
ALTER TABLE ods.quote       SET (autovacuum_vacuum_scale_factor = 0.05, autovacuum_analyze_scale_factor = 0.02);
-- City, state and ZIP are correlated; tell the planner so it does not multiply selectivities.
CREATE STATISTICS st_address_geo (dependencies, ndistinct) ON city, state_code, postal_code FROM ods.postal_address;
-- (CLUSTER is a one-time reorder; production re-runs it weekly at low traffic, e.g. with pg_cron.)

-- =====================================================================================
-- [P11] SELECTIVE MATERIALIZATION
-- Materialize only views that are (1) expensive (multi-join or aggregate), (2) read far
-- more often than the data changes, and (3) tolerant of minutes-to-hours of staleness.
-- Not materialized: ods.v_slot_status (bookings need live data), ods.v_patient_current_county.
-- Each materialized view has a UNIQUE index so it can be refreshed CONCURRENTLY.
-- =====================================================================================

-- Feature table for model training and scoring (refresh nightly, before scoring).
CREATE MATERIALIZED VIEW insight.mv_patient_features AS
SELECT * FROM insight.v_patient_features;
CREATE UNIQUE INDEX uq_mv_patient_features ON insight.mv_patient_features (patient_party_id);
-- Governance guard: a member who revokes consent drops out at read time, even before
-- the next refresh.
CREATE VIEW insight.v_patient_features_current AS
SELECT f.* FROM insight.mv_patient_features f
WHERE EXISTS (SELECT 1 FROM ods.data_use_consent c
              WHERE c.patient_party_id = f.patient_party_id AND c.consent_type = 'ANALYTICS'
                AND c.revoked_at IS NULL);

-- Monthly claims by plan and status, for dashboards and claim forecasting (refresh hourly).
CREATE MATERIALIZED VIEW ods.mv_claim_month AS
SELECT ip.plan_id, date_trunc('month', c.submitted_at)::date AS claim_month, c.status,
       count(*) AS claims, sum(s.billed_amount) AS billed_amount, sum(c.approved_amount) AS approved_amount
FROM ods.claim c
JOIN ods.v_claim_summary s USING (claim_number)
JOIN ods.policy_party pp ON pp.policy_party_id = c.policy_party_id
JOIN ods.insurance_policy ip ON ip.policy_id = pp.policy_id
WHERE c.submitted_at IS NOT NULL
GROUP BY ip.plan_id, date_trunc('month', c.submitted_at), c.status;
CREATE UNIQUE INDEX uq_mv_claim_month ON ods.mv_claim_month (plan_id, claim_month, status);

-- One wide row per county with the latest value of each measure (refresh per data release).
CREATE MATERIALIZED VIEW ext.mv_county_profile AS
SELECT county_fips,
       max(value) FILTER (WHERE measure_id = 'PLACES.DIABETES') AS diabetes_pct,
       max(value) FILTER (WHERE measure_id = 'PLACES.OBESITY')  AS obesity_pct,
       max(value) FILTER (WHERE measure_id = 'PLACES.CHD')      AS chd_pct,
       max(value) FILTER (WHERE measure_id = 'PLACES.COPD')     AS copd_pct,
       max(value) FILTER (WHERE measure_id = 'PLACES.CSMOKING') AS smoking_pct,
       max(value) FILTER (WHERE measure_id = 'PLACES.LPA')      AS inactivity_pct,
       max(value) FILTER (WHERE measure_id = 'PLACES.SLEEP')    AS short_sleep_pct,
       max(value) FILTER (WHERE measure_id = 'AQI.MEDIAN')      AS median_aqi,
       max(period_year) AS latest_year
FROM ext.county_indicator
WHERE value_type IN ('CRUDE','MEDIAN')
GROUP BY county_fips;
CREATE UNIQUE INDEX uq_mv_county_profile ON ext.mv_county_profile (county_fips);

-- Provider directory: provider x specialty x facility x county x in-network insurer,
-- the five-table join behind every search screen (refresh hourly).
CREATE MATERIALIZED VIEW ods.mv_provider_directory AS
SELECT pf.provider_party_id, pe.last_name, pe.first_name, ps.specialty_code, ps.is_primary,
       f.facility_id, f.facility_name, a.county_fips, a.city, a.state_code,
       pf.consult_fee, pf.in_person, pf.online,
       COALESCE(array_agg(DISTINCT fn.insurer_party_id) FILTER (WHERE fn.insurer_party_id IS NOT NULL), '{}') AS in_network_insurers
FROM ods.provider_facility pf
JOIN ods.person pe              ON pe.party_id = pf.provider_party_id
JOIN ods.provider_specialty ps  ON ps.provider_party_id = pf.provider_party_id
JOIN ods.facility f             ON f.facility_id = pf.facility_id
JOIN ods.postal_address a       ON a.address_id = f.address_id
LEFT JOIN ods.facility_network fn ON fn.facility_id = f.facility_id AND fn.network_status = 'IN_NETWORK'
      AND fn.start_date <= current_date AND (fn.end_date IS NULL OR fn.end_date > current_date)
GROUP BY pf.provider_party_id, pe.last_name, pe.first_name, ps.specialty_code, ps.is_primary,
         f.facility_id, f.facility_name, a.county_fips, a.city, a.state_code, pf.consult_fee, pf.in_person, pf.online;
CREATE UNIQUE INDEX uq_mv_provider_directory ON ods.mv_provider_directory (provider_party_id, specialty_code, facility_id);
CREATE INDEX ix_mv_dir_search ON ods.mv_provider_directory (specialty_code, county_fips);
CREATE INDEX ix_mv_dir_insurer ON ods.mv_provider_directory USING gin (in_network_insurers);

-- [P12] Refresh routine (called by a scheduler, e.g. pg_cron on Supabase or Azure Automation).
CREATE OR REPLACE FUNCTION ods.refresh_materialized_views(p_scope TEXT DEFAULT 'ALL') RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    IF p_scope IN ('ALL','HOURLY') THEN
        REFRESH MATERIALIZED VIEW CONCURRENTLY ods.mv_claim_month;
        REFRESH MATERIALIZED VIEW CONCURRENTLY ods.mv_provider_directory;
    END IF;
    IF p_scope IN ('ALL','NIGHTLY') THEN
        REFRESH MATERIALIZED VIEW CONCURRENTLY insight.mv_patient_features;
    END IF;
    IF p_scope IN ('ALL','RELEASE') THEN
        REFRESH MATERIALIZED VIEW CONCURRENTLY ext.mv_county_profile;
    END IF;
END $$;

ANALYZE;

-- Summary of what this file built (one result set, readable in web SQL editors)
SELECT 'partitioned table' AS object_kind, n.nspname || '.' || c.relname AS name,
       (SELECT count(*) FROM pg_inherits i WHERE i.inhparent = c.oid)::text || ' partitions' AS detail
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE c.relkind = 'p'
UNION ALL
SELECT 'materialized view', schemaname || '.' || matviewname, 'populated: ' || ispopulated FROM pg_matviews
WHERE schemaname IN ('ods','ext','insight')
UNION ALL
SELECT 'index (new in Part III)', schemaname || '.' || indexname, tablename FROM pg_indexes
WHERE indexname ~ '^(ix_prov_spec_cover|ix_slot_open_provider|brin_|trgm_|ix_quote|ix_county_ind_county|uq_mv|ix_mv)'
  AND schemaname IN ('ods','ext','insight')
ORDER BY 1, 2;
