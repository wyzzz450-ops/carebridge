-- =====================================================================================
-- CareBridge | Project Part IV | 14 Sign-in, roles, visit types and rescheduling
-- Added after team review (Dec 18): login with five roles and a dashboard per role,
-- a visit type chosen at booking (consultation, follow-up, ...), and rescheduling that keeps
-- the link to the original booking. Tagged [B1]..[B5].
-- =====================================================================================
SET search_path = "$user", public, extensions;
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;     -- crypt() / gen_salt('bf')

-- [B1] Application users. Passwords are stored only as bcrypt hashes; each user is a party.
CREATE TABLE ods.app_user (
    username      VARCHAR(40)  PRIMARY KEY CHECK (username ~ '^[a-z0-9._-]{3,40}$'),
    password_hash TEXT         NOT NULL,
    role          VARCHAR(16)  NOT NULL CHECK (role IN ('PATIENT','DOCTOR','CLINIC_STAFF','BILLING_STAFF','ADMIN')),
    party_id      BIGINT       NOT NULL REFERENCES ods.party,
    facility_id   BIGINT       REFERENCES ods.facility,              -- where clinic staff work
    active        BOOLEAN      NOT NULL DEFAULT true,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    last_login_at TIMESTAMPTZ,
    CHECK (role <> 'CLINIC_STAFF' OR facility_id IS NOT NULL)
);
CREATE INDEX ix_app_user_party ON ods.app_user (party_id);

-- a doctor account must belong to a provider, a patient account to a patient
CREATE OR REPLACE FUNCTION ods.trg_app_user_party() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.role = 'DOCTOR' AND NOT EXISTS (SELECT 1 FROM ods.provider WHERE party_id = NEW.party_id) THEN
        RAISE EXCEPTION 'a DOCTOR account must belong to a provider (party %)', NEW.party_id;
    END IF;
    IF NEW.role = 'PATIENT' AND NOT EXISTS (SELECT 1 FROM ods.patient WHERE party_id = NEW.party_id) THEN
        RAISE EXCEPTION 'a PATIENT account must belong to a patient (party %)', NEW.party_id;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_app_user_party BEFORE INSERT OR UPDATE ON ods.app_user
    FOR EACH ROW EXECUTE FUNCTION ods.trg_app_user_party();

-- [B2] Sign-in events (accountability: who used which role, when)
CREATE TABLE ods.app_login (
    username   VARCHAR(40) NOT NULL REFERENCES ods.app_user,
    at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    succeeded  BOOLEAN     NOT NULL,
    PRIMARY KEY (username, at)
);

-- [B3] Visit type chosen at booking, and the link from a rescheduled visit to the original
ALTER TABLE ods.appointment
    ADD COLUMN visit_type VARCHAR(16) NOT NULL DEFAULT 'CONSULTATION'
        CHECK (visit_type IN ('CONSULTATION','FOLLOW_UP','CHECK_UP','SECOND_OPINION')),
    ADD COLUMN rescheduled_from VARCHAR(20) REFERENCES ods.appointment;
UPDATE ods.appointment SET visit_type = 'FOLLOW_UP' WHERE visit_reason ILIKE '%follow%';
UPDATE ods.appointment SET visit_type = 'CHECK_UP'  WHERE visit_reason ILIKE '%check%';

-- [B4] Indexes for the role dashboards
CREATE INDEX ix_appt_provider_time ON ods.appointment (provider_party_id, slot_start_time);   -- doctor's schedule
CREATE INDEX ix_claim_submitted    ON ods.claim (submitted_at) WHERE status = 'SUBMITTED';    -- billing queue

-- [B5] Demo accounts (SYNTHETIC people; password for all: carebridge)
DO $$
DECLARE s BIGINT; b BIGINT;
BEGIN
    INSERT INTO ods.party (party_type) VALUES ('PERSON') RETURNING party_id INTO s;
    INSERT INTO ods.person (party_id, first_name, last_name, date_of_birth, sex_at_birth)
    VALUES (s, 'Sam', 'Okafor', DATE '1991-04-12', 'M');
    INSERT INTO ods.party (party_type) VALUES ('PERSON') RETURNING party_id INTO b;
    INSERT INTO ods.person (party_id, first_name, last_name, date_of_birth, sex_at_birth)
    VALUES (b, 'Dana', 'Whitfield', DATE '1986-09-30', 'F');
    INSERT INTO ods.app_user (username, password_hash, role, party_id, facility_id) VALUES
      ('elena',   crypt('carebridge', gen_salt('bf')), 'PATIENT',       200124, NULL),
      ('dr.ito',  crypt('carebridge', gen_salt('bf')), 'DOCTOR',        100028, NULL),
      ('clinic',  crypt('carebridge', gen_salt('bf')), 'CLINIC_STAFF',  s,      1029),
      ('billing', crypt('carebridge', gen_salt('bf')), 'BILLING_STAFF', b,      NULL),
      ('admin',   crypt('carebridge', gen_salt('bf')), 'ADMIN',         13,     NULL);
END $$;

SELECT 'Roles, visit types and rescheduling installed' AS status;
