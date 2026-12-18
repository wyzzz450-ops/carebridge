-- =====================================================================================
-- CareBridge | Project Part IV | 13 Tests for insurance on a booked visit (sql/12, [A11])
-- Same idea as 04_constraint_tests.sql: each test tries to break one rule and PASSES when
-- PostgreSQL rejects it; test 7 checks that a valid row IS accepted. Every attempt runs in its
-- own sub-transaction and is rolled back, so nothing is kept. Uses the Part II sample data:
-- policy 1 is ACTIVE from 2026-01-01; party 11 is its covered member (policy party 3), party 12
-- (policy party 4) too; A-2026-0001 is party 11's visit on 2026-10-05 with coverage row 3.
-- =====================================================================================
SET search_path = "$user", public, extensions;
CREATE TEMP TABLE test_result (test_no INT, rule TEXT, outcome TEXT, sqlstate TEXT, message TEXT);

-- Runs p_sql in a sub-transaction that is always rolled back, and records the outcome AFTER the
-- rollback (a row written inside it would be rolled back with it). p_expect_ok: whether the
-- statement should be accepted.
CREATE OR REPLACE FUNCTION pg_temp.try_sql(p_no INT, p_rule TEXT, p_sql TEXT, p_expect_ok BOOLEAN) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE accepted BOOLEAN := false; state TEXT; msg TEXT;
BEGIN
    BEGIN
        EXECUTE p_sql;
        SET CONSTRAINTS ALL IMMEDIATE;      -- fire deferred constraint triggers now
        accepted := true;
        RAISE EXCEPTION 'rollback-marker';
    EXCEPTION WHEN OTHERS THEN
        IF NOT accepted THEN state := SQLSTATE; msg := left(SQLERRM, 90); END IF;
    END;
    INSERT INTO test_result VALUES (p_no, p_rule,
        CASE WHEN accepted = p_expect_ok THEN 'PASS' ELSE 'FAIL' END
        || CASE WHEN accepted THEN ' (accepted)' ELSE ' (rejected)' END, state, msg);
END $$;
CREATE OR REPLACE FUNCTION pg_temp.expect_error(p_no INT, p_rule TEXT, p_sql TEXT) RETURNS void
LANGUAGE sql AS $$ SELECT pg_temp.try_sql(p_no, p_rule, p_sql, false) $$;
CREATE OR REPLACE FUNCTION pg_temp.expect_ok(p_no INT, p_rule TEXT, p_sql TEXT) RETURNS void
LANGUAGE sql AS $$ SELECT pg_temp.try_sql(p_no, p_rule, p_sql, true) $$;

SELECT pg_temp.expect_error(1, 'A price row needs the visit''s coverage row (A-2026-0003 has none)',
  $q$INSERT INTO ods.appointment_insurance (appointment_number, policy_party_id, benefit_code, in_network, consult_fee, member_pays)
     VALUES ('A-2026-0003',3,'OFFICE',true,160,25)$q$);

SELECT pg_temp.expect_error(2, 'A price row must name the same policy party as the coverage row',
  $q$INSERT INTO ods.appointment_insurance (appointment_number, policy_party_id, benefit_code, in_network, consult_fee, member_pays)
     VALUES ('A-2026-0001',4,'OFFICE',true,160,25)$q$);

SELECT pg_temp.expect_error(3, 'The member never pays more than the fee',
  $q$INSERT INTO ods.appointment_insurance (appointment_number, policy_party_id, benefit_code, in_network, consult_fee, member_pays)
     VALUES ('A-2026-0001',3,'OFFICE',true,100,150)$q$);

SELECT pg_temp.expect_error(4, 'Only visit benefits (OFFICE, TELE) can pay for a visit',
  $q$INSERT INTO ods.appointment_insurance (appointment_number, policy_party_id, benefit_code, in_network, consult_fee, member_pays)
     VALUES ('A-2026-0001',3,'LAB',true,160,25)$q$);

SELECT pg_temp.expect_error(5, 'The policy must be ACTIVE (a LAPSED policy cannot pay)',
  $q$UPDATE ods.insurance_policy SET status = 'LAPSED' WHERE policy_id = 1;
     INSERT INTO ods.appointment_insurance (appointment_number, policy_party_id, benefit_code, in_network, consult_fee, member_pays)
     VALUES ('A-2026-0001',3,'OFFICE',true,160,25)$q$);

SELECT pg_temp.expect_error(6, 'The member''s role must be in force on the visit date',
  $q$UPDATE ods.policy_party SET role_end_date = '2026-06-01' WHERE policy_party_id = 3;
     INSERT INTO ods.appointment_insurance (appointment_number, policy_party_id, benefit_code, in_network, consult_fee, member_pays)
     VALUES ('A-2026-0001',3,'OFFICE',true,160,25)$q$);

SELECT pg_temp.expect_ok(7, 'A covered member''s visit on an active policy is accepted',
  $q$INSERT INTO ods.appointment_insurance (appointment_number, policy_party_id, benefit_code, in_network, consult_fee, member_pays)
     VALUES ('A-2026-0001',3,'OFFICE',true,160,25)$q$);

SELECT test_no AS "#", rule, outcome, sqlstate,
       count(*) FILTER (WHERE outcome LIKE 'PASS%') OVER () || ' / ' || count(*) OVER () AS passed_total
FROM test_result ORDER BY test_no;

-- Stop setup_db.sh (which hides this output) if any rule is not enforced.
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM test_result WHERE outcome LIKE 'FAIL%') THEN
        RAISE EXCEPTION 'booking-insurance tests failed: %',
            (SELECT string_agg(test_no || ' ' || rule, '; ') FROM test_result WHERE outcome LIKE 'FAIL%');
    END IF;
END $$;
