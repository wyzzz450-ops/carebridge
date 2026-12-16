-- =====================================================================================
-- CareBridge | Project Part IV | 11 Extension for the end-to-end application and pipeline
-- Runs after Part II files 01-05 and Part III files 06-08 (10 is replaced by the pipeline,
-- which now trains the models and publishes their outputs itself).
-- Adds: rate revisions as first-class records, pipeline run log, model version details,
-- the segment tables from Part III file 10, two risk factors the note extractor produces,
-- and the indexes and views the application's queries need. Tagged [A1]..[A9].
-- =====================================================================================
SET search_path = "$user", public, extensions;

-- [A1] Rate revisions: every change to the rate book is a filed, dated, explained record.
CREATE TABLE ods.rate_revision (
    rate_revision_id VARCHAR(20)  PRIMARY KEY,                -- e.g. RR-2027-01
    effective_date   DATE         NOT NULL,
    plan_id          BIGINT       REFERENCES ods.insurance_plan,   -- NULL = every plan
    pct_change       NUMERIC(6,2) NOT NULL CHECK (pct_change BETWEEN -50 AND 50),
    rationale        VARCHAR(500) NOT NULL,
    evidence         JSONB        NOT NULL DEFAULT '{}'::jsonb,  -- e.g. claims trend, segment mix
    status           VARCHAR(10)  NOT NULL DEFAULT 'FILED' CHECK (status IN ('DRAFT','FILED','ACTIVE','WITHDRAWN')),
    filed_by         VARCHAR(80)  NOT NULL,
    filed_at         TIMESTAMPTZ  NOT NULL DEFAULT now()
);
INSERT INTO ods.rate_revision (rate_revision_id, effective_date, plan_id, pct_change, rationale, status, filed_by, filed_at)
VALUES ('RR-2026-01', DATE '2026-01-01', NULL, 0, 'Initial 2026 rate book (Part III sample)', 'ACTIVE', 'Actuarial team', TIMESTAMPTZ '2025-10-01');
ALTER TABLE ods.plan_rate ADD CONSTRAINT fk_plan_rate_revision
      FOREIGN KEY (rate_revision_id) REFERENCES ods.rate_revision;
CREATE INDEX ix_plan_rate_revision ON ods.plan_rate (rate_revision_id);

-- [A2] Pipeline run log: one row per run of the data-driven module (watch, schedule or manual).
CREATE TABLE insight.pipeline_run (
    run_id      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trigger     VARCHAR(10)  NOT NULL CHECK (trigger IN ('MANUAL','WATCH','SCHEDULE','APP')),
    started_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    status      VARCHAR(10)  NOT NULL DEFAULT 'RUNNING' CHECK (status IN ('RUNNING','SUCCEEDED','NO_CHANGE','FAILED')),
    steps       JSONB        NOT NULL DEFAULT '[]'::jsonb,   -- what each step did, in order
    summary     VARCHAR(500),
    CHECK (finished_at IS NULL OR finished_at >= started_at)
);
CREATE INDEX ix_pipeline_run_started ON insight.pipeline_run (started_at DESC);

-- [A3] Model version details kept beside the Part II registry (artifact, data, metrics, lineage).
ALTER TABLE insight.model_registry DROP CONSTRAINT IF EXISTS model_registry_model_task_check;
ALTER TABLE insight.model_registry ADD CONSTRAINT model_registry_model_task_check
      CHECK (model_task IN ('RISK_SCORE','AREA_FORECAST','NLP_EXTRACTION','AREA_SEGMENT'));
CREATE TABLE insight.model_version_info (
    model_id         VARCHAR(40)  PRIMARY KEY REFERENCES insight.model_registry ON DELETE CASCADE,
    model_family     VARCHAR(40)  NOT NULL,                  -- e.g. T2D-LIFESTYLE, COUNTY-SEG
    version_no       INTEGER      NOT NULL CHECK (version_no > 0),
    artifact_uri     VARCHAR(400) NOT NULL CHECK (artifact_uri ~ '^(abfss|s3)://'),
    artifact_sha256  CHAR(64)     NOT NULL,
    trained_at       TIMESTAMPTZ  NOT NULL,
    training_rows    INTEGER      NOT NULL CHECK (training_rows > 0),
    features         JSONB        NOT NULL,
    metrics          JSONB        NOT NULL,                  -- AUC, Brier, fairness gaps, silhouette ...
    replaces_model_id VARCHAR(40) REFERENCES insight.model_registry,
    trained_by_run   BIGINT       REFERENCES insight.pipeline_run,
    approval_note    VARCHAR(500),
    UNIQUE (model_family, version_no)
);

-- [A4] Segment tables (as in Part III file 10, now written by the pipeline)
CREATE TABLE IF NOT EXISTS insight.county_segment_profile (
    model_id      VARCHAR(40)  NOT NULL REFERENCES insight.model_registry,
    segment_no    SMALLINT     NOT NULL,
    segment_label VARCHAR(120) NOT NULL,
    counties      INTEGER      NOT NULL,
    population_m  NUMERIC(8,1),
    mean_profile  JSONB        NOT NULL,
    PRIMARY KEY (model_id, segment_no)
);
CREATE TABLE IF NOT EXISTS insight.county_segment (
    model_id    VARCHAR(40)  NOT NULL,
    county_fips CHAR(5)      NOT NULL REFERENCES ref.county,
    segment_no  SMALLINT     NOT NULL,
    distance    NUMERIC(8,4) NOT NULL,
    PRIMARY KEY (model_id, county_fips),
    FOREIGN KEY (model_id, segment_no) REFERENCES insight.county_segment_profile
);
CREATE INDEX IF NOT EXISTS ix_county_segment_seg ON insight.county_segment (model_id, segment_no);

-- [A5] Two factors the visit-note extractor finds that Part II had not listed
INSERT INTO ref.risk_factor VALUES
  ('WAIST_CM','Waist circumference','CHANGEABLE','NUMERIC','cm'),
  ('ACTIVE_MINUTES','Moderate or vigorous activity','CHANGEABLE','NUMERIC','min/week')
ON CONFLICT DO NOTHING;

-- [A6] Indexes for the application's own access paths
CREATE INDEX ix_claim_policy_party   ON ods.claim (policy_party_id, submitted_at DESC);   -- member's claims
CREATE INDEX ix_quote_member_quote   ON ods.quote_member (quote_id);                       -- quote detail page
CREATE INDEX ix_risk_score_latest    ON insight.patient_risk_score (patient_party_id, condition_code, scored_at DESC);
CREATE INDEX ix_doc_entity_model     ON lake.document_entity (model_id);
CREATE INDEX ix_prf_document         ON ods.patient_risk_factor (document_id) WHERE document_id IS NOT NULL;
CREATE INDEX ix_asset_source_zone    ON lake.data_asset (source_id, zone);

-- [A7] Current rate for a plan, area, tobacco status and age on a date: the pricing lookup.
--      Covered by the plan_rate primary key (plan, area, tobacco, age_from, effective_date).
CREATE OR REPLACE FUNCTION ods.rate_for(p_plan BIGINT, p_area VARCHAR, p_tob BOOLEAN, p_age INT, p_on DATE)
RETURNS TABLE (monthly_rate NUMERIC, rate_revision_id VARCHAR) LANGUAGE sql STABLE AS $$
    SELECT r.monthly_rate, r.rate_revision_id FROM ods.plan_rate r
    WHERE r.plan_id = p_plan AND r.rating_area_code = p_area AND r.tobacco_user = p_tob
      AND p_age BETWEEN r.age_from AND r.age_to
      AND r.effective_date <= p_on AND (r.end_date IS NULL OR r.end_date > p_on)
    ORDER BY r.effective_date DESC LIMIT 1
$$;

-- [A8] Member activity: one denormalized timeline over quotes, visits and claims (account page)
CREATE OR REPLACE VIEW ods.v_member_activity AS
SELECT q.prospect_party_id AS party_id, e.event_at AS at, 'QUOTE' AS kind,
       q.quote_number AS ref, e.event_type AS what, e.actor
FROM ods.quote q JOIN ods.quote_event e ON e.quote_id = q.quote_id
UNION ALL
SELECT a.patient_party_id, a.booked_at, 'VISIT', a.appointment_number, 'BOOKED ' || a.status, 'CUSTOMER'
FROM ods.appointment a
UNION ALL
SELECT pp.party_id, c.submitted_at, 'CLAIM', c.claim_number, c.status, 'SYSTEM'
FROM ods.claim c JOIN ods.policy_party pp ON pp.policy_party_id = c.policy_party_id
WHERE c.submitted_at IS NOT NULL;

-- [A9] Latest approved score per member and condition (staff outreach list)
CREATE OR REPLACE VIEW insight.v_latest_risk AS
SELECT DISTINCT ON (s.patient_party_id, s.condition_code)
       s.patient_party_id, s.condition_code, s.model_id, s.scored_at, s.risk_score, s.risk_band, s.top_factors
FROM insight.patient_risk_score s
ORDER BY s.patient_party_id, s.condition_code, s.scored_at DESC;

-- [A10] The Part II sample models were illustrative rows without artifacts. Part IV's pipeline owns the
--       model families from now on, so the two approved samples are retired (their history is kept).
UPDATE insight.model_registry SET status = 'RETIRED' WHERE model_id IN ('T2D-RISK-1', 'AREA-T2D-1');

SELECT 'Part IV extension installed' AS status;
