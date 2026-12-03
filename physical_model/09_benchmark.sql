-- =====================================================================================
-- CareBridge | Project Part III | 09 Measuring the physical design
-- Runs eight typical queries twice each and reports the best of three runs:
--   WITH the design    : normal planner settings, materialized views, partitions
--   WITHOUT the design : index/bitmap scans switched off for the session, or the plain
--                        (non-materialized) view instead of the materialized view
-- Output is ONE result set, so it shows in full in the Supabase SQL Editor.
-- Times depend on the machine; the ratio between the two variants is what matters.
-- =====================================================================================
CREATE OR REPLACE FUNCTION pg_temp.time_query(p_sql TEXT, p_no_index BOOLEAN)
RETURNS TABLE (best_ms NUMERIC, access_path TEXT) LANGUAGE plpgsql AS $$
DECLARE j JSONB; t NUMERIC; i INT;
BEGIN
    best_ms := NULL;
    IF p_no_index THEN
        PERFORM set_config('enable_indexscan', 'off', true);
        PERFORM set_config('enable_indexonlyscan', 'off', true);
        PERFORM set_config('enable_bitmapscan', 'off', true);
    END IF;
    FOR i IN 1..3 LOOP
        EXECUTE 'EXPLAIN (ANALYZE, FORMAT JSON) ' || p_sql INTO j;
        t := (j->0->>'Execution Time')::NUMERIC;
        best_ms := CASE WHEN best_ms IS NULL OR t < best_ms THEN t ELSE best_ms END;
    END LOOP;
    -- the scan nodes the plan used, e.g. "Index Scan(ix_appt_patient)", "Seq Scan(claim)"
    SELECT string_agg(DISTINCT n->>'Node Type' || '(' || COALESCE(n->>'Index Name', n->>'Relation Name') || ')', ', ')
      INTO access_path
      FROM jsonb_path_query(j, 'strict $.**') AS n
     WHERE jsonb_typeof(n) = 'object' AND n->>'Node Type' LIKE '%Scan%' AND n ? 'Relation Name' OR n ? 'Index Name' AND n->>'Node Type' LIKE '%Scan%';
    PERFORM set_config('enable_indexscan', 'on', true);
    PERFORM set_config('enable_indexonlyscan', 'on', true);
    PERFORM set_config('enable_bitmapscan', 'on', true);
    best_ms := round(best_ms, 2);
    RETURN NEXT;
END $$;

CREATE TEMP TABLE bench (q_no INT, query TEXT, design TEXT, variant TEXT, sql_with TEXT, sql_without TEXT, no_index BOOLEAN);
INSERT INTO bench VALUES
 (1, 'A patient''s visit history', '[P10] cluster + index', 'index vs full scan',
  $q$SELECT appointment_number, slot_start_time, status FROM ods.appointment WHERE patient_party_id = 205000 ORDER BY slot_start_time$q$, NULL, TRUE),
 (2, 'Open cardiology slots in Queens next 7 days', '[P5][P6][P11] directory MV + partial index', 'design vs base tables, no index',
  $q$SELECT d.last_name, d.facility_name, s.start_time FROM ods.mv_provider_directory d
     JOIN ods.appointment_slot s ON s.provider_party_id = d.provider_party_id AND s.facility_id = d.facility_id
     WHERE d.specialty_code = '207RC0000X' AND d.county_fips = '36081' AND s.availability = 'OPEN'
       AND s.start_time >= TIMESTAMPTZ '2026-12-07' AND s.start_time < TIMESTAMPTZ '2026-12-14' ORDER BY s.start_time$q$,
  $q$SELECT pe.last_name, f.facility_name, s.start_time FROM ods.provider_specialty ps
     JOIN ods.provider_facility pf ON pf.provider_party_id = ps.provider_party_id
     JOIN ods.person pe ON pe.party_id = ps.provider_party_id
     JOIN ods.facility f ON f.facility_id = pf.facility_id
     JOIN ods.postal_address a ON a.address_id = f.address_id
     JOIN ods.appointment_slot s ON s.provider_party_id = pf.provider_party_id AND s.facility_id = pf.facility_id
     WHERE ps.specialty_code = '207RC0000X' AND a.county_fips = '36081' AND s.availability = 'OPEN'
       AND s.start_time >= TIMESTAMPTZ '2026-12-07' AND s.start_time < TIMESTAMPTZ '2026-12-14' ORDER BY s.start_time$q$, TRUE),
 (3, 'Claims submitted in one week', '[P7] BRIN on submitted_at', 'BRIN vs full scan',
  $q$SELECT status, count(*) FROM ods.claim WHERE submitted_at >= TIMESTAMPTZ '2026-06-01' AND submitted_at < TIMESTAMPTZ '2026-06-08' GROUP BY status$q$, NULL, TRUE),
 (4, 'Monthly claims dashboard by plan', '[P11] mv_claim_month', 'MV vs live aggregation',
  $q$SELECT plan_id, claim_month, sum(claims) AS claims, sum(billed_amount) AS billed FROM ods.mv_claim_month GROUP BY plan_id, claim_month ORDER BY 1, 2$q$,
  $q$SELECT ip.plan_id, date_trunc('month', c.submitted_at) AS m, count(*), sum(s.billed_amount) FROM ods.claim c
     JOIN ods.v_claim_summary s USING (claim_number) JOIN ods.policy_party pp ON pp.policy_party_id = c.policy_party_id
     JOIN ods.insurance_policy ip ON ip.policy_id = pp.policy_id WHERE c.submitted_at IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 2$q$, FALSE),
 (5, 'Feature rows for model scoring', '[P11] mv_patient_features', 'MV vs live view',
  $q$SELECT * FROM insight.v_patient_features_current$q$, $q$SELECT * FROM insight.v_patient_features$q$, FALSE),
 (6, 'Quote funnel for one month', '[P1] monthly partitions', 'pruning (1 partition) vs all partitions',
  $q$SELECT event_type, count(*) FROM ods.quote_event WHERE event_at >= TIMESTAMPTZ '2026-06-01' AND event_at < TIMESTAMPTZ '2026-07-01' GROUP BY event_type$q$,
  $q$SELECT event_type, count(*) FROM ods.quote_event WHERE event_at + INTERVAL '0' >= TIMESTAMPTZ '2026-06-01' AND event_at + INTERVAL '0' < TIMESTAMPTZ '2026-07-01' GROUP BY event_type$q$, FALSE),
 (7, 'Fuzzy member name search', '[P8] trigram GIN', 'trigram index vs full scan',
  $q$SELECT party_id, last_name FROM ods.person WHERE last_name ILIKE '%quinvu%'$q$, NULL, TRUE),
 (8, 'Nightly quote-expiry job', '[P9] partial index', 'partial index vs full scan',
  $q$SELECT quote_id FROM ods.quote WHERE status IN ('PRICED','PRESENTED') AND expires_at < TIMESTAMPTZ '2026-03-01'$q$, NULL, TRUE);

SELECT b.q_no AS "#", b.query, b.design,
       w.best_ms AS with_design_ms, wo.best_ms AS without_design_ms,
       CASE WHEN w.best_ms > 0 THEN round(wo.best_ms / w.best_ms, 1) END AS speedup_x,
       w.access_path AS plan_with_design, wo.access_path AS plan_without_design
FROM bench b
CROSS JOIN LATERAL pg_temp.time_query(b.sql_with, FALSE) w
CROSS JOIN LATERAL pg_temp.time_query(COALESCE(b.sql_without, b.sql_with), b.no_index) wo
ORDER BY b.q_no;
