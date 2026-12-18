-- =====================================================================================
-- CareBridge | Project Part IV | 12 Insurance on a booked visit
-- Runs after 11. A member can name the CareBridge policy that pays for a visit when they
-- book it. The visit is checked against the policy (active, covers this person, covers the
-- kind of visit) and the doctor's network, and the amount the member pays is recorded with it.
-- The link from visit to policy is the existing ods.visit_coverage row (PRIMARY), the same
-- row a claim for the visit references; this file adds the price the member was shown.
-- Tagged [A11].
-- =====================================================================================
SET search_path = "$user", public, extensions;

-- [A11] One row per visit paid through insurance; a self-paid visit has no row. It hangs off
-- the visit's coverage row, so it can only name a policy party that ods.visit_coverage accepts
-- (a COVERED_MEMBER who is the appointment's patient).
CREATE TABLE ods.appointment_insurance (
    appointment_number VARCHAR(20)   PRIMARY KEY,
    policy_party_id    BIGINT        NOT NULL,                              -- the covered member
    benefit_code       VARCHAR(20)   NOT NULL CHECK (benefit_code IN ('OFFICE','TELE')),  -- in person / online
    in_network         BOOLEAN       NOT NULL,
    consult_fee        NUMERIC(10,2) NOT NULL CHECK (consult_fee >= 0),
    member_pays        NUMERIC(10,2) NOT NULL CHECK (member_pays >= 0 AND member_pays <= consult_fee),
    verified_at        TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT fk_appt_ins_coverage FOREIGN KEY (appointment_number, policy_party_id)
        REFERENCES ods.visit_coverage (appointment_number, policy_party_id) ON DELETE CASCADE
);
CREATE INDEX ix_appt_ins_policy_party ON ods.appointment_insurance (policy_party_id);

-- The database, not the application, guarantees the policy really covers this patient on the
-- day of the visit: the policy party must be a COVERED_MEMBER who is the appointment's patient,
-- the role and the policy must be in force on the visit date, and the policy must be ACTIVE.
CREATE OR REPLACE FUNCTION ods.check_appointment_insurance() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE ok BOOLEAN;
BEGIN
    SELECT EXISTS (
        SELECT 1
        FROM ods.appointment a
        JOIN ods.policy_party pp ON pp.policy_party_id = NEW.policy_party_id
        JOIN ods.insurance_policy p ON p.policy_id = pp.policy_id
        WHERE a.appointment_number = NEW.appointment_number
          AND pp.party_id = a.patient_party_id
          AND pp.party_role = 'COVERED_MEMBER'
          AND pp.role_start_date <= a.slot_start_time::date
          AND (pp.role_end_date IS NULL OR pp.role_end_date > a.slot_start_time::date)
          AND p.status = 'ACTIVE'
          AND p.effective_date <= a.slot_start_time::date
          AND (p.end_date IS NULL OR p.end_date > a.slot_start_time::date)
    ) INTO ok;
    IF NOT ok THEN
        RAISE EXCEPTION 'policy party % does not cover the patient of appointment % on the visit date',
              NEW.policy_party_id, NEW.appointment_number;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_appointment_insurance_covers
    BEFORE INSERT OR UPDATE ON ods.appointment_insurance
    FOR EACH ROW EXECUTE FUNCTION ods.check_appointment_insurance();
