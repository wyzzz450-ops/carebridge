-- =====================================================================================
-- CareBridge | Project Part III | 08 Synthetic volume for performance testing
-- All rows are FICTIONAL and generated. Purpose: give the planner realistic volumes so the
-- physical design (indexes, partitions, clustering, materialized views) can be measured.
-- Volumes: 4 provider organizations, 40 facilities, 100 providers, 10,000 patients,
-- 100,000 slots (Jan 2026 - May 2027), ~59,000 appointments, ~33,000 claims, 15,000 quotes,
-- ~79,000 quote events. Adds roughly 130 MB, well inside the Supabase free plan (500 MB),
-- and runs in under a minute.
-- Every row passes the Part II constraints and triggers.
-- =====================================================================================
BEGIN;
SET CONSTRAINTS ALL DEFERRED;
SELECT setseed(0.42);                                         -- repeatable random numbers

-- ---------- Addresses: 2,000 in the four sample counties ----------
INSERT INTO ods.postal_address (address_id, line1, city, state_code, postal_code, county_fips, geocode_source, geocoded_at)
OVERRIDING SYSTEM VALUE
SELECT 1000 + g, g || ' Synthetic Street', c.city, c.st, c.zip, c.fips, 'SYNTHETIC', now()
FROM generate_series(1, 2000) g
JOIN (VALUES (0,'New York','NY','10001','36061'), (1,'Brooklyn','NY','11201','36047'),
             (2,'Queens','NY','11375','36081'),   (3,'Jersey City','NJ','07302','34017')) c(k, city, st, zip, fips)
  ON c.k = g % 4;

-- ---------- Provider organizations and 40 facilities ----------
INSERT INTO ods.party (party_id, party_type) OVERRIDING SYSTEM VALUE
SELECT 300000 + g, 'ORGANIZATION' FROM generate_series(1, 4) g;
INSERT INTO ods.organization (party_id, company_code, org_name, registered_address_id, org_type)
SELECT 300000 + g, 'CB01', 'Synthetic Health System ' || g, 1000 + g, CASE WHEN g <= 2 THEN 'HOSPITAL' ELSE 'CLINIC' END
FROM generate_series(1, 4) g;
INSERT INTO ods.facility (facility_id, org_party_id, facility_name, address_id, phone) OVERRIDING SYSTEM VALUE
SELECT 1000 + g, 300000 + 1 + (g - 1) / 10, 'Synthetic Site ' || g, 1000 + 4 + g, '555-01' || lpad(g::text, 2, '0')
FROM generate_series(1, 40) g;
INSERT INTO ods.facility_network (insurer_party_id, facility_id, start_date, network_status)
SELECT 1, 1000 + g, DATE '2025-01-01', CASE WHEN g % 5 = 0 THEN 'OUT_OF_NETWORK' ELSE 'IN_NETWORK' END
FROM generate_series(1, 40) g;

-- ---------- 100 providers ----------
INSERT INTO ods.party (party_id, party_type) OVERRIDING SYSTEM VALUE
SELECT 100000 + g, 'PERSON' FROM generate_series(1, 100) g;
INSERT INTO ods.person (party_id, last_name, first_name, date_of_birth, sex_at_birth)
SELECT 100000 + g,
       (ARRAY['Adler','Baker','Chen','Diaz','Evans','Fischer','Garcia','Haddad','Ito','Jensen','Kim','Lopez','Mehta','Nguyen','Okafor','Patel','Quinn','Rossi','Singh','Tanaka'])[1 + g % 20] || '-' || g,
       (ARRAY['Alex','Sam','Jordan','Taylor','Morgan','Casey','Riley','Avery'])[1 + g % 8],
       DATE '1960-01-01' + (random() * 10000)::int, (ARRAY['F','M'])[1 + g % 2]
FROM generate_series(1, 100) g;
INSERT INTO ods.provider (party_id, npi, practice_start_year, verification_status)
SELECT 100000 + g, '2' || lpad(g::text, 9, '0'), 1990 + g % 30, 'VERIFIED' FROM generate_series(1, 100) g;
INSERT INTO ods.provider_specialty (provider_party_id, specialty_code, is_primary)
SELECT 100000 + g, (ARRAY['207R00000X','207Q00000X','207RC0000X','207RE0101X','207RP1001X'])[1 + g % 5], TRUE
FROM generate_series(1, 100) g;
INSERT INTO ods.provider_facility (provider_party_id, facility_id, consult_fee, in_person, online)
SELECT 100000 + g, 1000 + 1 + (g % 40), 120 + (g % 7) * 20, TRUE, g % 3 <> 0 FROM generate_series(1, 100) g;

-- ---------- 10,000 patients with residences ----------
INSERT INTO ods.party (party_id, party_type) OVERRIDING SYSTEM VALUE
SELECT 200000 + g, 'PERSON' FROM generate_series(1, 10000) g;
INSERT INTO ods.person (party_id, last_name, first_name, date_of_birth, sex_at_birth)
SELECT 200000 + g,
       initcap((ARRAY['al','bar','cor','del','es','far','gon','hal','ish','jor','kel','lam','mor','nev','or','par','quin','ros','sal','tor'])[1 + floor(random() * 20)::int]
            || (ARRAY['ba','den','fi','ga','ho','ka','li','mo','na','pe','ri','sa','to','vu','we','xa','yo','zi','ra','lo'])[1 + floor(random() * 20)::int]
            || (ARRAY['n','s','ton','ez','ov','ski','ard','man','ley','ich'])[1 + floor(random() * 10)::int]),
       (ARRAY['Ana','Ben','Chloe','David','Elena','Farid','Grace','Hiro','Ivy','Jamal'])[1 + g % 10],
       DATE '1945-01-01' + (random() * 21900)::int, (ARRAY['F','M'])[1 + floor(random() * 2)::int]
FROM generate_series(1, 10000) g;
INSERT INTO ods.patient (party_id, preferred_language)
SELECT 200000 + g, CASE WHEN g % 6 = 0 THEN 'es' WHEN g % 17 = 0 THEN 'zh' ELSE 'en' END FROM generate_series(1, 10000) g;
INSERT INTO ods.party_address (party_id, address_type, start_date, address_id)
SELECT 200000 + g, 'RESIDENCE', DATE '2020-01-01', 1000 + 45 + (g % 1955) FROM generate_series(1, 10000) g;

-- ---------- One individual policy per patient (OWNER, PAYER, COVERED_MEMBER) ----------
INSERT INTO ods.insurance_policy (policy_id, plan_id, policy_number, effective_date, status) OVERRIDING SYSTEM VALUE
SELECT 1000 + g, 1 + (g % 2), 'SYN-' || lpad(g::text, 6, '0'), DATE '2026-01-01', 'ACTIVE' FROM generate_series(1, 10000) g;
INSERT INTO ods.policy_party (policy_party_id, policy_id, party_id, party_role, role_start_date, relation_to_owner) OVERRIDING SYSTEM VALUE
SELECT 10000 + 3 * g + r.k, 1000 + g, 200000 + g, r.role, DATE '2026-01-01', 'SELF'
FROM generate_series(1, 10000) g
CROSS JOIN (VALUES (0,'OWNER'), (1,'PAYER'), (2,'COVERED_MEMBER')) r(k, role);
INSERT INTO ods.policy_benefit (policy_id, benefit_code, plan_id, start_date)
SELECT 1000 + g, 'OFFICE', 1 + (g % 2), DATE '2026-01-01' FROM generate_series(1, 10000) g;
INSERT INTO ods.benefit_coverage (policy_id, benefit_code, policy_party_id, start_date)
SELECT 1000 + g, 'OFFICE', 10000 + 3 * g + 2, DATE '2026-01-01' FROM generate_series(1, 10000) g;

-- ---------- 100,000 slots: 1,000 per provider, 2 a day, Jan 2026 - May 2027 ----------
INSERT INTO ods.appointment_slot (provider_party_id, start_time, end_time, visit_mode, facility_id, availability)
SELECT 100000 + p,
       TIMESTAMPTZ '2026-01-05 09:00-05' + (k / 2) * INTERVAL '1 day' + (k % 2) * INTERVAL '3 hours',
       TIMESTAMPTZ '2026-01-05 09:30-05' + (k / 2) * INTERVAL '1 day' + (k % 2) * INTERVAL '3 hours',
       CASE WHEN k % 5 = 4 THEN 'ONLINE' ELSE 'IN_PERSON' END,
       CASE WHEN k % 5 = 4 THEN NULL ELSE 1000 + 1 + (p % 40) END,
       CASE WHEN k % 50 = 0 THEN 'BLOCKED' ELSE 'OPEN' END
FROM generate_series(1, 100) p, generate_series(0, 999) k;

-- ---------- appointments on about 60% of the open slots ----------
CREATE TEMP TABLE tmp_appt AS
SELECT 'S-' || row_number() OVER (ORDER BY s.provider_party_id, s.start_time) AS appointment_number,
       s.provider_party_id, s.start_time AS slot_start_time,
       200000 + 1 + (random() * 9999)::int AS patient_party_id,
       CASE WHEN s.start_time >= TIMESTAMPTZ '2026-12-01' THEN 'BOOKED'
            WHEN random() < 0.85 THEN 'COMPLETED' WHEN random() < 0.6 THEN 'CANCELLED' ELSE 'NO_SHOW' END AS status,
       s.start_time - (1 + random() * 20) * INTERVAL '1 day' AS booked_at
FROM ods.appointment_slot s
WHERE s.provider_party_id > 100000 AND s.availability = 'OPEN' AND random() < 0.6;
INSERT INTO ods.appointment (appointment_number, provider_party_id, slot_start_time, patient_party_id, visit_reason, status, booked_at)
SELECT appointment_number, provider_party_id, slot_start_time, patient_party_id,
       (ARRAY['Annual check-up','Follow-up','Blood pressure review','Blood sugar review','Cough','Back pain'])[1 + floor(random() * 6)::int],
       status, booked_at
FROM tmp_appt;

-- ---------- Coverage check and a claim for each completed visit ----------
INSERT INTO ods.visit_coverage (appointment_number, policy_party_id, patient_party_id, coverage_result, checked_at, priority)
SELECT a.appointment_number, 10000 + 3 * (a.patient_party_id - 200000) + 2, a.patient_party_id, 'ELIGIBLE', a.booked_at, 'PRIMARY'
FROM tmp_appt a WHERE a.status = 'COMPLETED';

INSERT INTO ods.claim (claim_number, appointment_number, policy_party_id, status, approved_amount, submitted_at, decided_at)
SELECT 'SC-' || substr(a.appointment_number, 3), a.appointment_number, 10000 + 3 * (a.patient_party_id - 200000) + 2,
       x.status, CASE WHEN x.status IN ('APPROVED','PAID') THEN round((80 + random() * 220)::numeric, 2)
                      WHEN x.status = 'PARTLY_APPROVED' THEN round((30 + random() * 80)::numeric, 2) END,
       a.slot_start_time + INTERVAL '1 day',
       CASE WHEN x.status IN ('SUBMITTED') THEN NULL ELSE a.slot_start_time + INTERVAL '8 days' END
FROM tmp_appt a
CROSS JOIN LATERAL (SELECT CASE WHEN r < 0.70 THEN 'PAID' WHEN r < 0.82 THEN 'APPROVED' WHEN r < 0.90 THEN 'PARTLY_APPROVED'
                                WHEN r < 0.96 THEN 'DENIED' ELSE 'SUBMITTED' END AS status
                    FROM (SELECT random() + 0 * length(a.appointment_number) AS r) q) x   -- per-row random
WHERE a.status = 'COMPLETED'
ORDER BY a.slot_start_time;   -- claims arrive in time order, which is what makes the BRIN index [P7] useful

INSERT INTO ods.claim_item (claim_number, line_number, service_code, service_description, quantity, amount)
SELECT c.claim_number, l, (ARRAY['99213','99214','83036','80061','93000'])[l + (random() * 2)::int],
       (ARRAY['Office visit','Office visit, extended','HbA1c test','Lipid panel','ECG'])[l + (random() * 2)::int],
       1, round((25 + random() * 175)::numeric, 2)
FROM ods.claim c, generate_series(1, 3) l
WHERE c.claim_number LIKE 'SC-%' AND l <= 1 + (abs(hashtext(c.claim_number)) % 3);

INSERT INTO ods.claim_diagnosis (claim_number, dx_sequence, icd10_code)
SELECT c.claim_number, d.seq, d.code
FROM ods.claim c
CROSS JOIN LATERAL (
    SELECT row_number() OVER () AS seq, code FROM (
        SELECT DISTINCT (ARRAY['Z00.00','I10','E11.9','E78.5','E66.9','J45.909','E11.65','I25.10','J44.9','C50.911'])
               [1 + least(9, floor(-ln(1 - random() * 0.999) * 2.2))::int] AS code
        FROM generate_series(1, 1 + (abs(hashtext(c.claim_number || 'dx')) % 2))) u) d
WHERE c.claim_number LIKE 'SC-%';

-- ---------- 15,000 quotes and their workflow events ----------
INSERT INTO ods.quote (quote_id, quote_number, prospect_party_id, plan_id, rating_area_code, requested_effective_date,
                       status, monthly_premium, channel, created_at, priced_at, expires_at, decided_at, policy_id)
OVERRIDING SYSTEM VALUE
SELECT q, 'Q-' || lpad(q::text, 6, '0'), 200000 + 1 + (q - 1) % 10000, 1 + (q % 2),
       CASE WHEN (q % 4) = 3 THEN 'NJ-RA1' ELSE 'NY-RA4' END,
       (date_trunc('month', t.created) + INTERVAL '1 month')::date,
       s.status, round((300 + random() * 900)::numeric, 2),
       (ARRAY['WEB','MOBILE','AGENT','EMPLOYER'])[1 + q % 4],
       t.created, t.created + INTERVAL '2 minutes', t.created + INTERVAL '30 days',
       CASE WHEN s.status IN ('ACCEPTED','DECLINED','CONVERTED') THEN t.created + (1 + random() * 10) * INTERVAL '1 day'
            WHEN s.status = 'EXPIRED' THEN t.created + INTERVAL '30 days' END,
       CASE WHEN s.status = 'CONVERTED' THEN 1000 + q END
FROM generate_series(1, 15000) q
CROSS JOIN LATERAL (SELECT TIMESTAMPTZ '2026-01-01' + (random() * 330 + 0 * q) * INTERVAL '1 day' AS created) t   -- per-row random
CROSS JOIN LATERAL (SELECT CASE WHEN q <= 3000 THEN 'CONVERTED'
                                WHEN q % 10 = 1 THEN 'ACCEPTED' WHEN q % 10 IN (2,3) THEN 'DECLINED'
                                WHEN q % 10 IN (4,5,6) THEN 'EXPIRED' ELSE 'PRESENTED' END AS status) s;

INSERT INTO ods.quote_member (quote_id, party_id, member_role, age_at_quote, tobacco_user)
SELECT q.quote_id, q.prospect_party_id, 'APPLICANT',
       least(120, date_part('year', age(q.created_at::date, p.date_of_birth)))::int, (q.quote_id % 7 = 0)
FROM ods.quote q JOIN ods.person p ON p.party_id = q.prospect_party_id
WHERE q.quote_number LIKE 'Q-%';

INSERT INTO ods.quote_benefit (quote_id, plan_id, benefit_code)
SELECT quote_id, plan_id, 'OFFICE' FROM ods.quote WHERE quote_number LIKE 'Q-%';

INSERT INTO ods.quote_event (quote_id, event_seq, event_at, event_type, actor)
SELECT q.quote_id, e.seq, q.created_at + e.seq * INTERVAL '1 minute' + CASE WHEN e.seq >= 5 THEN (q.decided_at - q.created_at) ELSE INTERVAL '0' END,
       e.event_type, e.actor
FROM ods.quote q
CROSS JOIN LATERAL (
    SELECT * FROM (VALUES (1,'STARTED','CUSTOMER'), (2,'DETAILS_ENTERED','CUSTOMER'), (3,'PRICED','SYSTEM'), (4,'PRESENTED','SYSTEM'),
                          (5, CASE q.status WHEN 'DECLINED' THEN 'DECLINED' WHEN 'EXPIRED' THEN 'EXPIRED' ELSE 'ACCEPTED' END,
                              CASE q.status WHEN 'EXPIRED' THEN 'SYSTEM' ELSE 'CUSTOMER' END),
                          (6,'IDENTITY_VERIFIED','SYSTEM'), (7,'PAYMENT_SET_UP','CUSTOMER'), (8,'POLICY_ISSUED','SYSTEM')) v(seq, event_type, actor)
    WHERE v.seq <= CASE WHEN q.status = 'CONVERTED' THEN 8 WHEN q.status IN ('ACCEPTED','DECLINED','EXPIRED') THEN 5 ELSE 4 END) e
WHERE q.quote_number LIKE 'Q-%';

-- ---------- Consent for half the members (governance: only these appear in features) ----------
INSERT INTO ods.data_use_consent (patient_party_id, consent_type, granted_at)
SELECT 200000 + g, 'ANALYTICS', TIMESTAMPTZ '2026-01-02' FROM generate_series(1, 10000) g WHERE g % 2 = 0;

-- Keep identity sequences ahead of the explicit ids used above
SELECT setval(pg_get_serial_sequence('ods.party','party_id'), (SELECT max(party_id) FROM ods.party));
SELECT setval(pg_get_serial_sequence('ods.postal_address','address_id'), (SELECT max(address_id) FROM ods.postal_address));
SELECT setval(pg_get_serial_sequence('ods.facility','facility_id'), (SELECT max(facility_id) FROM ods.facility));
SELECT setval(pg_get_serial_sequence('ods.insurance_policy','policy_id'), (SELECT max(policy_id) FROM ods.insurance_policy));
SELECT setval(pg_get_serial_sequence('ods.policy_party','policy_party_id'), (SELECT max(policy_party_id) FROM ods.policy_party));
SELECT setval(pg_get_serial_sequence('ods.quote','quote_id'), (SELECT max(quote_id) FROM ods.quote));
COMMIT;

-- Re-apply clustering on the loaded data, refresh the materialized views, update statistics
CLUSTER ods.appointment;
CLUSTER ods.appointment_slot;
SELECT ods.refresh_materialized_views('ALL');
ANALYZE;

-- Row counts (one result set)
SELECT 'ods.person' AS table_name, count(*) AS row_count FROM ods.person
UNION ALL SELECT 'ods.appointment_slot', count(*) FROM ods.appointment_slot
UNION ALL SELECT 'ods.appointment', count(*) FROM ods.appointment
UNION ALL SELECT 'ods.claim', count(*) FROM ods.claim
UNION ALL SELECT 'ods.claim_item', count(*) FROM ods.claim_item
UNION ALL SELECT 'ods.claim_diagnosis', count(*) FROM ods.claim_diagnosis
UNION ALL SELECT 'ods.quote', count(*) FROM ods.quote
UNION ALL SELECT 'ods.quote_event', count(*) FROM ods.quote_event
UNION ALL SELECT 'insight.mv_patient_features', count(*) FROM insight.mv_patient_features
UNION ALL SELECT 'ods.mv_provider_directory', count(*) FROM ods.mv_provider_directory
UNION ALL SELECT 'database size (MB)', (pg_database_size(current_database()) / 1048576)::bigint;
