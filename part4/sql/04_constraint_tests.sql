-- =====================================================================================
-- CareBridge Part II | Constraint tests
-- Run after 02_optimized_schema.sql and 03_sample_data.sql. Each test tries to break one
-- business rule; the test PASSES when PostgreSQL rejects the statement. Nothing is kept:
-- every attempt runs in its own sub-transaction and is rolled back.
-- =====================================================================================
CREATE TEMP TABLE test_result (test_no INT, rule TEXT, outcome TEXT, sqlstate TEXT, message TEXT);

CREATE OR REPLACE FUNCTION pg_temp.expect_error(p_no INT, p_rule TEXT, p_sql TEXT) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    BEGIN
        EXECUTE p_sql;
        SET CONSTRAINTS ALL IMMEDIATE;      -- fire deferred constraint triggers now
        INSERT INTO test_result VALUES (p_no, p_rule, 'FAIL (accepted)', NULL, NULL);
        RAISE EXCEPTION 'rollback-marker';
    EXCEPTION WHEN OTHERS THEN
        IF SQLERRM = 'rollback-marker' THEN RETURN; END IF;
        INSERT INTO test_result VALUES (p_no, p_rule, 'PASS (rejected)', SQLSTATE, left(SQLERRM, 90));
    END;
END $$;

SELECT pg_temp.expect_error(1, 'Subtypes are disjoint: an ORGANIZATION party cannot get a PERSON row',
  $q$INSERT INTO ods.person (party_id, last_name, first_name, date_of_birth) VALUES (1,'X','Y','1990-01-01')$q$);

SELECT pg_temp.expect_error(2, 'Subtypes are total: a party must have a PERSON or ORGANIZATION row',
  $q$INSERT INTO ods.party (party_type) VALUES ('PERSON')$q$);

SELECT pg_temp.expect_error(3, 'Only an INSURER organization can offer a plan',
  $q$INSERT INTO ods.insurance_plan (insurer_party_id, plan_code, plan_name, plan_type) VALUES (2,'X','Hospital plan','PPO')$q$);

SELECT pg_temp.expect_error(4, 'An IN_PERSON slot must have a facility',
  $q$INSERT INTO ods.appointment_slot VALUES (13,'2026-12-02 09:00-05','2026-12-02 09:30-05','IN_PERSON',NULL,'OPEN')$q$);

SELECT pg_temp.expect_error(5, 'A slot can only be at a facility where its provider works',
  $q$INSERT INTO ods.appointment_slot VALUES (13,'2026-12-02 09:00-05','2026-12-02 09:30-05','IN_PERSON',2,'OPEN')$q$);

SELECT pg_temp.expect_error(6, 'A provider cannot have overlapping slots',
  $q$INSERT INTO ods.appointment_slot VALUES (13,'2026-10-05 09:15-04','2026-10-05 09:45-04','ONLINE',NULL,'OPEN')$q$);

SELECT pg_temp.expect_error(7, 'A slot has at most one appointment that is not cancelled',
  $q$INSERT INTO ods.appointment (appointment_number, provider_party_id, slot_start_time, patient_party_id) VALUES ('A-X',13,'2026-10-05 09:00-04',12)$q$);

SELECT pg_temp.expect_error(8, 'A policy can only include benefits of its own plan',
  $q$WITH b AS (INSERT INTO ods.insurance_benefit VALUES (2,'WELL','Wellness visit',0,NULL) RETURNING plan_id)
     INSERT INTO ods.policy_benefit SELECT 1,'WELL',plan_id,DATE '2026-01-01',NULL FROM b$q$);

SELECT pg_temp.expect_error(9, 'A benefit can only cover a party on the same policy',
  $q$WITH p AS (INSERT INTO ods.insurance_policy (plan_id, policy_number, effective_date, status)
                VALUES (1,'QHP-OTHER','2026-01-01','ACTIVE') RETURNING policy_id),
          pp AS (INSERT INTO ods.policy_party (policy_id, party_id, party_role, role_start_date)
                 SELECT policy_id, 12, 'OWNER', DATE '2026-01-01' FROM p RETURNING policy_party_id)
     INSERT INTO ods.benefit_coverage SELECT 1,'LAB',policy_party_id,DATE '2026-01-01',NULL FROM pp$q$);

SELECT pg_temp.expect_error(10, 'The payer of a premium must hold the PAYER role on that policy',
  $q$INSERT INTO ods.policy_premium (policy_id, benefit_code, due_date, amount, payer_policy_party_id) VALUES (1,'OFFICE','2026-11-01',310,4)$q$);

SELECT pg_temp.expect_error(11, 'Visit coverage: the covered member must be the patient of the appointment',
  $q$INSERT INTO ods.visit_coverage (appointment_number, policy_party_id, patient_party_id, coverage_result, priority) VALUES ('A-2026-0001',4,12,'ELIGIBLE','SECONDARY')$q$);

SELECT pg_temp.expect_error(12, 'Visit coverage: the party must hold the COVERED_MEMBER role',
  $q$INSERT INTO ods.visit_coverage (appointment_number, policy_party_id, patient_party_id, coverage_result, priority) VALUES ('A-2026-0002',5,12,'ELIGIBLE','SECONDARY')$q$);

SELECT pg_temp.expect_error(13, 'Every policy has an OWNER (checked at commit)',
  $q$INSERT INTO ods.insurance_policy (plan_id, policy_number, effective_date, status) VALUES (1,'QHP-NOOWNER','2026-01-01','ACTIVE')$q$);

SELECT pg_temp.expect_error(14, 'No risk score without active ANALYTICS consent',
  $q$INSERT INTO insight.patient_risk_score (patient_party_id, condition_code, model_id, risk_score, risk_band) VALUES (12,'DIABETES','T2D-RISK-1',0.3,'MODERATE')$q$);

SELECT pg_temp.expect_error(15, 'No risk score from a model that is not APPROVED',
  $q$INSERT INTO insight.patient_risk_score (patient_party_id, condition_code, model_id, risk_score, risk_band) VALUES (11,'DIABETES','T2D-RISK-2',0.3,'MODERATE')$q$);

SELECT pg_temp.expect_error(16, 'A model cannot be APPROVED without a fairness report',
  $q$UPDATE insight.model_registry SET status='APPROVED', approved_by_party_id=13, approved_at=now() WHERE model_id='T2D-RISK-2'$q$);

SELECT pg_temp.expect_error(17, 'An address''s county must be in the address''s state',
  $q$INSERT INTO ods.postal_address (line1, city, state_code, postal_code, county_fips) VALUES ('1 Test St','Queens','NJ','11375','36081')$q$);

SELECT pg_temp.expect_error(18, 'An NLP-extracted factor must point to its evidence document',
  $q$INSERT INTO ods.patient_risk_factor VALUES (11,'SMOKING_STATUS','2026-11-01','NLP_EXTRACTED',NULL,'CURRENT',NULL,NULL)$q$);

SELECT pg_temp.expect_error(19, 'Network periods for one insurer and facility cannot overlap',
  $q$INSERT INTO ods.facility_network (insurer_party_id, facility_id, start_date, network_status) VALUES (1,1,'2026-03-01','OUT_OF_NETWORK')$q$);

SELECT pg_temp.expect_error(20, 'Residence periods for one person cannot overlap',
  $q$INSERT INTO ods.party_address VALUES (11,'RESIDENCE','2020-01-01',NULL,2)$q$);

SELECT pg_temp.expect_error(21, 'Lake objects must live in the lake (abfss:// or s3:// URI)',
  $q$INSERT INTO lake.data_asset (source_id, zone, storage_uri, file_format) VALUES ('CDC_PLACES','BRONZE','C:\temp\places.csv','CSV')$q$);

SELECT pg_temp.expect_error(22, 'Every external indicator value cites a registered lake asset',
  $q$INSERT INTO ext.county_indicator VALUES ('36047','PLACES.LPA',2023,'CRUDE',30.1,NULL,NULL,999)$q$);

-- One result set, so web SQL editors that show only the last result (e.g. Supabase) show everything.
SELECT test_no AS "#", rule, outcome, sqlstate,
       count(*) FILTER (WHERE outcome LIKE 'PASS%') OVER () || ' / ' || count(*) OVER () AS passed_total
FROM test_result ORDER BY test_no;
