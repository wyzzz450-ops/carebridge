-- =====================================================================================
-- CareBridge | Project Part IV | 15 Rules for rescheduled visits, and check-in
-- Runs after 14. File 14 added ods.appointment.rescheduled_from; the application cancels the old
-- visit and books the new one in one transaction. This file moves those rules into the database,
-- as in Parts II-IV, so no program can break them:
--   [C1] a visit can be replaced only once, and never by itself;
--   [C2] a visit can only replace a CANCELLED visit of the SAME patient (checked at COMMIT);
--   [C3] ods.appointment.checked_in_at: the front desk records that the patient arrived;
--        a cancelled or missed visit cannot carry a check-in.
-- =====================================================================================
SET search_path = "$user", public, extensions;

-- [C1] [C3]
ALTER TABLE ods.appointment
    ADD COLUMN checked_in_at TIMESTAMPTZ,
    ADD CONSTRAINT uq_appt_rescheduled_from  UNIQUE (rescheduled_from),
    ADD CONSTRAINT ck_appt_not_own_successor CHECK (rescheduled_from <> appointment_number),
    ADD CONSTRAINT ck_appt_check_in          CHECK (checked_in_at IS NULL OR status IN ('BOOKED','COMPLETED'));

-- [C2] Deferred to COMMIT, so it does not matter whether the application cancels the old visit
-- before or after it writes the new one.
CREATE OR REPLACE FUNCTION ods.check_reschedule() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE prev RECORD;
BEGIN
    IF NEW.rescheduled_from IS NULL THEN
        RETURN NULL;
    END IF;
    SELECT patient_party_id, status INTO prev FROM ods.appointment WHERE appointment_number = NEW.rescheduled_from;
    IF prev.patient_party_id <> NEW.patient_party_id THEN
        RAISE EXCEPTION 'visit % cannot replace visit %: different patient', NEW.appointment_number, NEW.rescheduled_from;
    END IF;
    IF prev.status <> 'CANCELLED' THEN
        RAISE EXCEPTION 'visit % cannot replace visit %: the earlier visit is still %',
              NEW.appointment_number, NEW.rescheduled_from, prev.status;
    END IF;
    RETURN NULL;
END $$;

CREATE CONSTRAINT TRIGGER trg_appt_reschedule
    AFTER INSERT OR UPDATE OF rescheduled_from, patient_party_id ON ods.appointment
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION ods.check_reschedule();

SELECT 'Reschedule rules and check-in installed' AS status;
