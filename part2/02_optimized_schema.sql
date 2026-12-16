-- =====================================================================================
-- CareBridge  |  Project Part II  |  Optimized logical schema (hybrid ODS + data lake)
-- Target DBMS : PostgreSQL 15+ (tested on PostgreSQL 16 locally and on Supabase's managed PostgreSQL;
--               production target: Azure Database for PostgreSQL - Flexible Server)
-- Prerequisite: on Azure, allow-list the extension first:
--               az postgres flexible-server parameter set --name azure.extensions --value BTREE_GIST ...
-- Schemas     : ref      code sets and geography shared by every subject area
--               ods      operational data store (the Part I model, optimized)
--               lake     metadata catalog for files held in Azure Data Lake Storage Gen2
--               ext      curated external facts loaded from the lake's silver zone
--               insight  model registry and model outputs fed back to the ODS (gold zone)
-- Each optimization step is tagged [O1]..[O14]; the report (Section 4) explains each tag.
-- =====================================================================================

DROP SCHEMA IF EXISTS insight CASCADE;
DROP SCHEMA IF EXISTS ext CASCADE;
DROP SCHEMA IF EXISTS lake CASCADE;
DROP SCHEMA IF EXISTS ods CASCADE;
DROP SCHEMA IF EXISTS ref CASCADE;

-- btree_gist lets EXCLUDE constraints mix "=" and "&&". Supabase keeps extensions in a schema
-- named "extensions" (already on its search_path); elsewhere the default schema is used.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'extensions') THEN
        EXECUTE 'CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA extensions';
    ELSE
        EXECUTE 'CREATE EXTENSION IF NOT EXISTS btree_gist';
    END IF;
END $$;

CREATE SCHEMA ref;
CREATE SCHEMA ods;
CREATE SCHEMA lake;
CREATE SCHEMA ext;
CREATE SCHEMA insight;

-- =====================================================================================
-- REF: reference data. [O9] code sets that grow or carry descriptions become lookup
-- tables; short, stable value lists stay as CHECK constraints in the owning table.
-- =====================================================================================
CREATE TABLE ref.us_state (
    state_code  CHAR(2)     PRIMARY KEY,                -- USPS abbreviation, e.g. NY
    state_fips  CHAR(2)     NOT NULL UNIQUE CHECK (state_fips ~ '^[0-9]{2}$'),
    state_name  VARCHAR(60) NOT NULL UNIQUE
);

CREATE TABLE ref.county (                               -- [O3] geography is the join key to the lake
    county_fips CHAR(5)     PRIMARY KEY CHECK (county_fips ~ '^[0-9]{5}$'),
    state_code  CHAR(2)     NOT NULL REFERENCES ref.us_state,
    county_name VARCHAR(80) NOT NULL,
    CONSTRAINT uq_county_state UNIQUE (county_fips, state_code)   -- target of a composite FK
);

CREATE TABLE ref.specialty (                            -- [O9] key changed from name to code
    specialty_code VARCHAR(10)  PRIMARY KEY,            -- NUCC taxonomy code, e.g. 207R00000X
    specialty_name VARCHAR(100) NOT NULL UNIQUE,
    description    VARCHAR(500)
);

CREATE TABLE ref.chronic_condition (                    -- the six disease groups in the Part II brief
    condition_code VARCHAR(20)  PRIMARY KEY,
    condition_name VARCHAR(100) NOT NULL UNIQUE,
    ccw_reference  VARCHAR(200)                         -- matching CMS CCW algorithm, where one exists
);

CREATE TABLE ref.icd10_cm (
    icd10_code  VARCHAR(8)   PRIMARY KEY CHECK (icd10_code ~ '^[A-Z][0-9][0-9A-Z](\.[0-9A-Z]{1,4})?$'),
    description VARCHAR(300) NOT NULL,
    is_billable BOOLEAN      NOT NULL DEFAULT TRUE
);

CREATE TABLE ref.icd10_condition_map (                  -- many-to-many: one code can count toward two groups
    icd10_code     VARCHAR(8)  NOT NULL REFERENCES ref.icd10_cm,
    condition_code VARCHAR(20) NOT NULL REFERENCES ref.chronic_condition,
    PRIMARY KEY (icd10_code, condition_code)
);

CREATE TABLE ref.risk_factor (                          -- factors from the chronic-disease diagram
    factor_code  VARCHAR(30)  PRIMARY KEY,
    factor_name  VARCHAR(100) NOT NULL UNIQUE,
    factor_group VARCHAR(30)  NOT NULL
        CHECK (factor_group IN ('CHANGEABLE','UNCHANGEABLE','HARD_TO_CHANGE','SOCIAL_ENVIRONMENTAL')),
    value_type   VARCHAR(10)  NOT NULL CHECK (value_type IN ('NUMERIC','CATEGORY','BOOLEAN')),
    unit         VARCHAR(30)
);

-- =====================================================================================
-- LAKE (part 1): sources must exist before measures and indicators can cite them
-- =====================================================================================
CREATE TABLE lake.data_source (
    source_id       VARCHAR(30)  PRIMARY KEY,           -- e.g. CDC_PLACES
    source_name     VARCHAR(200) NOT NULL,
    publisher       VARCHAR(120) NOT NULL,
    landing_url     VARCHAR(300) NOT NULL,
    license         VARCHAR(120) NOT NULL,
    refresh_cadence VARCHAR(30)  NOT NULL,
    geo_grain       VARCHAR(30)  NOT NULL CHECK (geo_grain IN ('NATION','STATE','COUNTY','TRACT','ZIP','PERSON','DOCUMENT','NONE')),
    data_class      VARCHAR(15)  NOT NULL CHECK (data_class IN ('PUBLIC','INTERNAL','CONFIDENTIAL','PHI')),
    steward         VARCHAR(80)  NOT NULL               -- accountable owner (governance)
);

CREATE TABLE ref.measure (                              -- one row per measure published by a source
    measure_id     VARCHAR(40)  PRIMARY KEY,            -- namespaced: PLACES.DIABETES, AQI.MEDIAN ...
    source_id      VARCHAR(30)  NOT NULL REFERENCES lake.data_source,
    measure_name   VARCHAR(200) NOT NULL,
    unit           VARCHAR(30)  NOT NULL,
    factor_code    VARCHAR(30)  REFERENCES ref.risk_factor,        -- measure describes a risk factor ...
    condition_code VARCHAR(20)  REFERENCES ref.chronic_condition   -- ... or the prevalence of a condition
);

-- =====================================================================================
-- ODS: Party subject area
-- =====================================================================================
CREATE TABLE ods.postal_address (                       -- [O3] one address entity replaces 5 free-text columns
    address_id     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    line1          VARCHAR(120) NOT NULL,
    line2          VARCHAR(120),
    city           VARCHAR(80)  NOT NULL,
    state_code     CHAR(2)      NOT NULL REFERENCES ref.us_state,
    postal_code    VARCHAR(10)  NOT NULL CHECK (postal_code ~ '^[0-9]{5}(-[0-9]{4})?$'),
    county_fips    CHAR(5),                              -- filled by geocoding
    census_tract   CHAR(11) CHECK (census_tract ~ '^[0-9]{11}$'),
    latitude       NUMERIC(9,6) CHECK (latitude  BETWEEN -90  AND 90),
    longitude      NUMERIC(9,6) CHECK (longitude BETWEEN -180 AND 180),
    geocode_source VARCHAR(40),
    geocoded_at    TIMESTAMPTZ,
    -- the county must lie in the address's state (removes the transitive dependency risk)
    CONSTRAINT fk_address_county FOREIGN KEY (county_fips, state_code) REFERENCES ref.county (county_fips, state_code),
    CONSTRAINT ck_tract_in_county CHECK (census_tract IS NULL OR left(census_tract, 5) = county_fips),
    CONSTRAINT uq_address UNIQUE NULLS NOT DISTINCT (line1, line2, city, state_code, postal_code)
);

CREATE TABLE ods.party (
    party_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    party_type VARCHAR(12) NOT NULL CHECK (party_type IN ('PERSON','ORGANIZATION')),
    status     VARCHAR(12) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','INACTIVE','MERGED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_party_type UNIQUE (party_id, party_type)  -- [O5] target for the subtype FKs
);

CREATE TABLE ods.person (
    party_id      BIGINT       PRIMARY KEY,
    party_type    VARCHAR(12)  NOT NULL DEFAULT 'PERSON' CHECK (party_type = 'PERSON'),
    last_name     VARCHAR(80)  NOT NULL,
    first_name    VARCHAR(80)  NOT NULL,
    date_of_birth DATE         NOT NULL CHECK (date_of_birth > DATE '1900-01-01'),
    sex_at_birth  CHAR(1)      CHECK (sex_at_birth IN ('F','M','X')),  -- [O12] "age and gender" factor
    -- [O5] a PERSON row can only attach to a party whose party_type is PERSON (disjoint subtypes)
    CONSTRAINT fk_person_party FOREIGN KEY (party_id, party_type) REFERENCES ods.party (party_id, party_type) ON DELETE CASCADE
);

CREATE TABLE ods.organization (
    party_id              BIGINT       PRIMARY KEY,
    party_type            VARCHAR(12)  NOT NULL DEFAULT 'ORGANIZATION' CHECK (party_type = 'ORGANIZATION'),
    company_code          VARCHAR(10)  NOT NULL,
    org_name              VARCHAR(150) NOT NULL,
    registered_address_id BIGINT       NOT NULL REFERENCES ods.postal_address,
    org_type              VARCHAR(12)  NOT NULL CHECK (org_type IN ('HOSPITAL','CLINIC','EMPLOYER','INSURER','TRUST')),
    CONSTRAINT fk_org_party FOREIGN KEY (party_id, party_type) REFERENCES ods.party (party_id, party_type) ON DELETE CASCADE,
    CONSTRAINT ak_organization UNIQUE (company_code, org_name, registered_address_id),   -- Part I case 6
    CONSTRAINT uq_org_type UNIQUE (party_id, org_type)       -- [O5] lets children require an org_type
);

CREATE TABLE ods.party_address (                        -- [O3] dated residence history (needed for county features)
    party_id     BIGINT      NOT NULL REFERENCES ods.party ON DELETE CASCADE,
    address_type VARCHAR(12) NOT NULL CHECK (address_type IN ('RESIDENCE','MAILING','WORK')),
    start_date   DATE        NOT NULL,
    end_date     DATE,
    address_id   BIGINT      NOT NULL REFERENCES ods.postal_address,
    PRIMARY KEY (party_id, address_type, start_date),
    CHECK (end_date IS NULL OR end_date > start_date),
    -- [O13] no two addresses of the same type overlap in time for one party
    EXCLUDE USING gist (party_id WITH =, address_type WITH =, daterange(start_date, end_date, '[)') WITH &&)
);

CREATE TABLE ods.party_relationship (
    from_party_id     BIGINT      NOT NULL REFERENCES ods.party,
    to_party_id       BIGINT      NOT NULL REFERENCES ods.party,
    relationship_type VARCHAR(20) NOT NULL CHECK (relationship_type IN
        ('SPOUSE_OF','CHILD_OF','DEPENDENT_OF','EMPLOYEE_OF','MEMBER_OF','ADMINISTRATOR_FOR')),
    start_date        DATE        NOT NULL,
    end_date          DATE,
    scope             VARCHAR(200),
    PRIMARY KEY (from_party_id, to_party_id, relationship_type, start_date),
    CHECK (from_party_id <> to_party_id),
    CHECK (end_date IS NULL OR end_date >= start_date)
);

CREATE TABLE ods.party_alias (                          -- [O2] key minimized to the source record id
    alias_source      VARCHAR(30)  NOT NULL,
    alias_id          VARCHAR(60)  NOT NULL,
    party_id          BIGINT       NOT NULL REFERENCES ods.party,
    alias_name        VARCHAR(150) NOT NULL,
    alias_address_raw VARCHAR(300),                      -- kept verbatim on purpose: it is the source record
    merged_at         TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (alias_source, alias_id)
);

CREATE TABLE ods.patient (
    party_id           BIGINT      PRIMARY KEY REFERENCES ods.person ON DELETE CASCADE,
    preferred_language VARCHAR(10) NOT NULL DEFAULT 'en'      -- BCP 47 tag
);

CREATE TABLE ods.provider (
    party_id            BIGINT      PRIMARY KEY REFERENCES ods.person ON DELETE CASCADE,
    npi                 CHAR(10)    UNIQUE CHECK (npi ~ '^[0-9]{10}$'),   -- [O12] link to CMS NPPES data
    practice_start_year SMALLINT    CHECK (practice_start_year BETWEEN 1950 AND 2100), -- [O7] was years_experience
    verification_status VARCHAR(12) NOT NULL DEFAULT 'PENDING' CHECK (verification_status IN ('PENDING','VERIFIED','REJECTED'))
);

CREATE TABLE ods.provider_license (
    state_code        CHAR(2)     NOT NULL REFERENCES ref.us_state,
    license_number    VARCHAR(30) NOT NULL,
    provider_party_id BIGINT      NOT NULL REFERENCES ods.provider,
    issue_date        DATE        NOT NULL,
    expiry_date       DATE        NOT NULL,
    PRIMARY KEY (state_code, license_number),
    CHECK (expiry_date > issue_date)
);

CREATE TABLE ods.billing_account (                      -- [O1] surrogate replaces (name, free-text address)
    billing_account_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    billing_name       VARCHAR(150) NOT NULL,
    address_id         BIGINT       NOT NULL REFERENCES ods.postal_address,
    tax_id             VARCHAR(20)  NOT NULL,
    CONSTRAINT ak_billing_account UNIQUE (billing_name, address_id)
);

CREATE TABLE ods.org_billing_account (
    org_party_id       BIGINT      NOT NULL REFERENCES ods.organization,
    billing_account_id BIGINT      NOT NULL REFERENCES ods.billing_account,
    product_line       VARCHAR(12) NOT NULL CHECK (product_line IN ('HEALTH','LIFE','DENTAL','VISION','FSA')),
    employee_group     VARCHAR(12) NOT NULL CHECK (employee_group IN ('ALL','SALARIED','HOURLY')),
    start_date         DATE        NOT NULL,
    end_date           DATE,
    PRIMARY KEY (org_party_id, billing_account_id, product_line, employee_group),
    CHECK (end_date IS NULL OR end_date >= start_date)
);

-- =====================================================================================
-- ODS: Directory and visits
-- =====================================================================================
CREATE TABLE ods.facility (                             -- [O1] surrogate replaces (org, free-text name)
    facility_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    org_party_id  BIGINT       NOT NULL REFERENCES ods.organization,
    facility_name VARCHAR(150) NOT NULL,
    address_id    BIGINT       NOT NULL REFERENCES ods.postal_address,   -- [O3]
    phone         VARCHAR(20),
    CONSTRAINT ak_facility UNIQUE (org_party_id, facility_name)
);

CREATE TABLE ods.provider_specialty (
    provider_party_id BIGINT      NOT NULL REFERENCES ods.provider ON DELETE CASCADE,
    specialty_code    VARCHAR(10) NOT NULL REFERENCES ref.specialty,
    is_primary        BOOLEAN     NOT NULL DEFAULT FALSE,
    PRIMARY KEY (provider_party_id, specialty_code)
);
-- at most one primary specialty per provider
CREATE UNIQUE INDEX uq_one_primary_specialty ON ods.provider_specialty (provider_party_id) WHERE is_primary;

CREATE TABLE ods.provider_facility (
    provider_party_id BIGINT        NOT NULL REFERENCES ods.provider ON DELETE CASCADE,
    facility_id       BIGINT        NOT NULL REFERENCES ods.facility,
    consult_fee       NUMERIC(10,2) NOT NULL CHECK (consult_fee >= 0),
    in_person         BOOLEAN       NOT NULL,
    online            BOOLEAN       NOT NULL,
    PRIMARY KEY (provider_party_id, facility_id),
    CHECK (in_person OR online)
);

CREATE TABLE ods.appointment_slot (
    provider_party_id BIGINT      NOT NULL REFERENCES ods.provider,
    start_time        TIMESTAMPTZ NOT NULL,
    end_time          TIMESTAMPTZ NOT NULL,
    visit_mode        VARCHAR(10) NOT NULL CHECK (visit_mode IN ('IN_PERSON','ONLINE')),
    facility_id       BIGINT,
    availability      VARCHAR(8)  NOT NULL DEFAULT 'OPEN' CHECK (availability IN ('OPEN','BLOCKED')), -- [O6]
    PRIMARY KEY (provider_party_id, start_time),
    -- the slot's facility must be one where this provider works (Part I rule, kept structural)
    CONSTRAINT fk_slot_place FOREIGN KEY (provider_party_id, facility_id) REFERENCES ods.provider_facility (provider_party_id, facility_id),
    CONSTRAINT ck_slot_mode_facility CHECK ((visit_mode = 'IN_PERSON') = (facility_id IS NOT NULL)),  -- Part I rule
    CONSTRAINT ck_slot_times CHECK (end_time > start_time),
    -- [O13] a provider cannot have two overlapping slots
    CONSTRAINT ex_slot_overlap EXCLUDE USING gist (provider_party_id WITH =, tstzrange(start_time, end_time) WITH &&)
);

CREATE TABLE ods.appointment (
    appointment_number VARCHAR(20)  PRIMARY KEY,
    provider_party_id  BIGINT       NOT NULL,
    slot_start_time    TIMESTAMPTZ  NOT NULL,
    patient_party_id   BIGINT       NOT NULL REFERENCES ods.patient,
    visit_reason       VARCHAR(500),                     -- short text; long notes go to the lake [O11]
    status             VARCHAR(10)  NOT NULL DEFAULT 'BOOKED' CHECK (status IN ('BOOKED','CANCELLED','COMPLETED','NO_SHOW')),
    meeting_link       VARCHAR(300),
    booked_at          TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT fk_appt_slot FOREIGN KEY (provider_party_id, slot_start_time) REFERENCES ods.appointment_slot (provider_party_id, start_time),
    CONSTRAINT uq_appt_patient UNIQUE (appointment_number, patient_party_id)   -- target for VISIT_COVERAGE
);
-- Part I rule "a slot has at most one appointment that is not cancelled", now declarative
CREATE UNIQUE INDEX uq_slot_one_active_booking ON ods.appointment (provider_party_id, slot_start_time)
    WHERE status <> 'CANCELLED';

-- =====================================================================================
-- ODS: Insurance and claims
-- =====================================================================================
CREATE TABLE ods.insurance_plan (                       -- [O1] plan_id replaces (insurer, plan_code) in 8 children
    plan_id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    insurer_party_id BIGINT       NOT NULL,
    insurer_org_type VARCHAR(12)  NOT NULL DEFAULT 'INSURER' CHECK (insurer_org_type = 'INSURER'),
    plan_code        VARCHAR(20)  NOT NULL,
    plan_name        VARCHAR(150) NOT NULL,
    plan_type        VARCHAR(10)  NOT NULL CHECK (plan_type IN ('HMO','PPO','EPO','POS','HDHP')),
    -- [O5] Part I rule "the insurer of a plan has org_type INSURER", now declarative
    CONSTRAINT fk_plan_insurer FOREIGN KEY (insurer_party_id, insurer_org_type) REFERENCES ods.organization (party_id, org_type),
    CONSTRAINT ak_insurance_plan UNIQUE (insurer_party_id, plan_code)
);

CREATE TABLE ods.insurance_benefit (
    plan_id        BIGINT        NOT NULL REFERENCES ods.insurance_plan,
    benefit_code   VARCHAR(20)   NOT NULL,
    benefit_name   VARCHAR(150)  NOT NULL,
    copay          NUMERIC(10,2) NOT NULL CHECK (copay >= 0),
    coverage_limit NUMERIC(12,2) CHECK (coverage_limit > 0),
    PRIMARY KEY (plan_id, benefit_code)
);

CREATE TABLE ods.insurance_policy (
    policy_id      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    plan_id        BIGINT      NOT NULL REFERENCES ods.insurance_plan,
    policy_number  VARCHAR(30) NOT NULL,
    group_party_id BIGINT      REFERENCES ods.organization,
    effective_date DATE        NOT NULL,
    end_date       DATE,
    status         VARCHAR(10) NOT NULL CHECK (status IN ('PENDING','ACTIVE','LAPSED','CANCELLED')),
    CONSTRAINT ak_insurance_policy UNIQUE (plan_id, policy_number),
    CONSTRAINT uq_policy_plan UNIQUE (policy_id, plan_id),          -- [O4] target for POLICY_BENEFIT
    CHECK (end_date IS NULL OR end_date >= effective_date)
);

CREATE TABLE ods.policy_party (                         -- [O1] policy_party_id replaces a 6-column key
    policy_party_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    policy_id         BIGINT      NOT NULL REFERENCES ods.insurance_policy ON DELETE CASCADE,
    party_id          BIGINT      NOT NULL REFERENCES ods.party,
    party_role        VARCHAR(15) NOT NULL CHECK (party_role IN ('OWNER','PAYER','COVERED_MEMBER','BENEFICIARY')),
    role_start_date   DATE        NOT NULL,
    role_end_date     DATE,
    relation_to_owner VARCHAR(20) CHECK (relation_to_owner IN ('SELF','SPOUSE','CHILD','DEPENDENT','TRUST','OTHER')),
    CONSTRAINT ak_policy_party UNIQUE (policy_id, party_id, party_role, role_start_date),  -- the Part I key
    -- [O4] targets for composite FKs that keep the Part I "same policy / right role" rules
    CONSTRAINT uq_pp_policy      UNIQUE (policy_party_id, policy_id),
    CONSTRAINT uq_pp_policy_role UNIQUE (policy_party_id, policy_id, party_role),
    CONSTRAINT uq_pp_party_role  UNIQUE (policy_party_id, party_id, party_role),
    CHECK (role_end_date IS NULL OR role_end_date >= role_start_date)
);

CREATE TABLE ods.policy_benefit (
    policy_id    BIGINT      NOT NULL,
    benefit_code VARCHAR(20) NOT NULL,
    plan_id      BIGINT      NOT NULL,       -- [O4] shared column: policy and benefit must agree on the plan
    start_date   DATE        NOT NULL,
    end_date     DATE,
    PRIMARY KEY (policy_id, benefit_code),
    CONSTRAINT fk_pb_policy  FOREIGN KEY (policy_id, plan_id) REFERENCES ods.insurance_policy (policy_id, plan_id) ON DELETE CASCADE,
    CONSTRAINT fk_pb_benefit FOREIGN KEY (plan_id, benefit_code) REFERENCES ods.insurance_benefit (plan_id, benefit_code),
    CHECK (end_date IS NULL OR end_date >= start_date)
);

CREATE TABLE ods.benefit_coverage (
    policy_id       BIGINT      NOT NULL,    -- [O4] shared column: benefit and party are on the same policy
    benefit_code    VARCHAR(20) NOT NULL,
    policy_party_id BIGINT      NOT NULL,
    start_date      DATE        NOT NULL,
    end_date        DATE,
    PRIMARY KEY (policy_id, benefit_code, policy_party_id),
    CONSTRAINT fk_bc_benefit FOREIGN KEY (policy_id, benefit_code) REFERENCES ods.policy_benefit (policy_id, benefit_code) ON DELETE CASCADE,
    CONSTRAINT fk_bc_party   FOREIGN KEY (policy_party_id, policy_id) REFERENCES ods.policy_party (policy_party_id, policy_id) ON DELETE CASCADE,
    CHECK (end_date IS NULL OR end_date >= start_date)
);

CREATE TABLE ods.policy_premium (
    policy_id             BIGINT        NOT NULL,
    benefit_code          VARCHAR(20)   NOT NULL,
    due_date              DATE          NOT NULL,
    amount                NUMERIC(12,2) NOT NULL CHECK (amount > 0),
    paid_date             DATE,
    payer_policy_party_id BIGINT        NOT NULL,
    payer_role            VARCHAR(15)   NOT NULL DEFAULT 'PAYER' CHECK (payer_role = 'PAYER'),
    PRIMARY KEY (policy_id, benefit_code, due_date),
    CONSTRAINT fk_prem_benefit FOREIGN KEY (policy_id, benefit_code) REFERENCES ods.policy_benefit (policy_id, benefit_code) ON DELETE CASCADE,
    -- [O4] Part I rule "the payer holds the PAYER role on the same policy", now declarative
    CONSTRAINT fk_prem_payer FOREIGN KEY (payer_policy_party_id, policy_id, payer_role)
        REFERENCES ods.policy_party (policy_party_id, policy_id, party_role)
);

CREATE TABLE ods.facility_network (
    insurer_party_id BIGINT      NOT NULL,
    insurer_org_type VARCHAR(12) NOT NULL DEFAULT 'INSURER' CHECK (insurer_org_type = 'INSURER'),
    facility_id      BIGINT      NOT NULL REFERENCES ods.facility,
    start_date       DATE        NOT NULL,
    end_date         DATE,
    network_status   VARCHAR(15) NOT NULL CHECK (network_status IN ('IN_NETWORK','OUT_OF_NETWORK')),
    PRIMARY KEY (insurer_party_id, facility_id, start_date),
    CONSTRAINT fk_fn_insurer FOREIGN KEY (insurer_party_id, insurer_org_type) REFERENCES ods.organization (party_id, org_type),
    CHECK (end_date IS NULL OR end_date > start_date),
    EXCLUDE USING gist (insurer_party_id WITH =, facility_id WITH =, daterange(start_date, end_date, '[)') WITH &&)  -- [O13]
);

CREATE TABLE ods.visit_coverage (
    appointment_number VARCHAR(20) NOT NULL,
    policy_party_id    BIGINT      NOT NULL,
    patient_party_id   BIGINT      NOT NULL,     -- [O4] shared column: the member IS the patient
    member_role        VARCHAR(15) NOT NULL DEFAULT 'COVERED_MEMBER' CHECK (member_role = 'COVERED_MEMBER'),
    coverage_result    VARCHAR(15) NOT NULL CHECK (coverage_result IN ('ELIGIBLE','NOT_ELIGIBLE','NEEDS_REVIEW')),
    checked_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    priority           VARCHAR(10) NOT NULL CHECK (priority IN ('PRIMARY','SECONDARY')),
    PRIMARY KEY (appointment_number, policy_party_id),
    CONSTRAINT fk_vc_appt   FOREIGN KEY (appointment_number, patient_party_id) REFERENCES ods.appointment (appointment_number, patient_party_id),
    -- Part I rule "the party is a COVERED_MEMBER and is the patient of the appointment", now declarative
    CONSTRAINT fk_vc_member FOREIGN KEY (policy_party_id, patient_party_id, member_role)
        REFERENCES ods.policy_party (policy_party_id, party_id, party_role),
    CONSTRAINT uq_vc_priority UNIQUE (appointment_number, priority)   -- one primary, one secondary
);

CREATE TABLE ods.claim (
    claim_number       VARCHAR(20)   PRIMARY KEY,
    appointment_number VARCHAR(20)   NOT NULL,
    policy_party_id    BIGINT        NOT NULL,
    status             VARCHAR(16)   NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','SUBMITTED','APPROVED','PARTLY_APPROVED','DENIED','PAID')),
    approved_amount    NUMERIC(12,2) CHECK (approved_amount >= 0),
    submitted_at       TIMESTAMPTZ,
    decided_at         TIMESTAMPTZ,
    -- [O6] billed_amount removed: it is SUM(claim_item.amount); see ods.v_claim_summary
    CONSTRAINT fk_claim_coverage FOREIGN KEY (appointment_number, policy_party_id)
        REFERENCES ods.visit_coverage (appointment_number, policy_party_id),
    CHECK (decided_at IS NULL OR submitted_at IS NOT NULL)
);

CREATE TABLE ods.claim_item (
    claim_number        VARCHAR(20)   NOT NULL REFERENCES ods.claim ON DELETE CASCADE,
    line_number         SMALLINT      NOT NULL CHECK (line_number > 0),
    service_code        VARCHAR(10),                       -- HCPCS / CPT code
    service_description VARCHAR(300)  NOT NULL,
    quantity            INTEGER       NOT NULL CHECK (quantity > 0),
    amount              NUMERIC(12,2) NOT NULL CHECK (amount >= 0),
    PRIMARY KEY (claim_number, line_number)
);

CREATE TABLE ods.claim_diagnosis (                      -- [O8] repeating group "diagnoses" in its own table
    claim_number VARCHAR(20) NOT NULL REFERENCES ods.claim ON DELETE CASCADE,
    dx_sequence  SMALLINT    NOT NULL CHECK (dx_sequence BETWEEN 1 AND 12),   -- 1 = principal diagnosis
    icd10_code   VARCHAR(8)  NOT NULL REFERENCES ref.icd10_cm,
    PRIMARY KEY (claim_number, dx_sequence),
    CONSTRAINT uq_claim_dx UNIQUE (claim_number, icd10_code)
);

-- =====================================================================================
-- ODS: hybrid extensions that tie a patient to factor data [O10]
-- =====================================================================================
CREATE TABLE ods.data_use_consent (                     -- [O14] governance: no consent, no analytics
    patient_party_id BIGINT      NOT NULL REFERENCES ods.patient ON DELETE CASCADE,
    consent_type     VARCHAR(20) NOT NULL CHECK (consent_type IN ('ANALYTICS','RISK_OUTREACH','WEARABLE_SHARING','RESEARCH')),
    granted_at       TIMESTAMPTZ NOT NULL,
    revoked_at       TIMESTAMPTZ,
    PRIMARY KEY (patient_party_id, consent_type, granted_at),
    CHECK (revoked_at IS NULL OR revoked_at > granted_at)
);

-- =====================================================================================
-- INSIGHT (part 1): model registry, needed by LAKE.document_entity
-- =====================================================================================
CREATE TABLE insight.model_registry (                   -- [O14] accountability for every model output
    model_id             VARCHAR(40)  PRIMARY KEY,
    model_name           VARCHAR(120) NOT NULL,
    model_version        VARCHAR(20)  NOT NULL,
    model_task           VARCHAR(20)  NOT NULL CHECK (model_task IN ('RISK_SCORE','AREA_FORECAST','NLP_EXTRACTION')),
    target_condition     VARCHAR(20)  REFERENCES ref.chronic_condition,
    algorithm            VARCHAR(80)  NOT NULL,
    fairness_report_uri  VARCHAR(300),
    status               VARCHAR(10)  NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','VALIDATED','APPROVED','RETIRED')),
    approved_by_party_id BIGINT       REFERENCES ods.person,
    approved_at          TIMESTAMPTZ,
    UNIQUE (model_name, model_version),
    CHECK (status NOT IN ('APPROVED','RETIRED') OR (approved_by_party_id IS NOT NULL AND approved_at IS NOT NULL)),
    CHECK (status NOT IN ('APPROVED','RETIRED') OR fairness_report_uri IS NOT NULL)
);

-- =====================================================================================
-- LAKE (part 2): catalog of lake objects and their links to ODS rows [O10][O11]
-- =====================================================================================
CREATE TABLE lake.data_asset (                          -- one row per file/folder registered in the lake
    asset_id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id      VARCHAR(30)  NOT NULL REFERENCES lake.data_source,
    zone           VARCHAR(6)   NOT NULL CHECK (zone IN ('BRONZE','SILVER','GOLD')),
    storage_uri    VARCHAR(400) NOT NULL UNIQUE CHECK (storage_uri ~ '^(abfss|s3)://'),  -- ADLS Gen2 or S3-compatible (Supabase Storage)
    file_format    VARCHAR(8)   NOT NULL CHECK (file_format IN ('CSV','XPT','ZIP','JSON','NDJSON','PARQUET','DELTA','PDF','TXT')),
    schema_version VARCHAR(20),
    period_start   DATE,
    period_end     DATE,
    row_count      BIGINT CHECK (row_count >= 0),
    byte_size      BIGINT CHECK (byte_size >= 0),
    sha256         CHAR(64),
    quality_status VARCHAR(12)  NOT NULL DEFAULT 'PENDING' CHECK (quality_status IN ('PENDING','PASSED','FAILED','QUARANTINED')),
    ingested_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CHECK (period_end IS NULL OR period_end >= period_start)
);

CREATE TABLE lake.asset_lineage (                       -- many-to-many lineage: silver built from bronze, etc.
    child_asset_id  BIGINT NOT NULL REFERENCES lake.data_asset ON DELETE CASCADE,
    parent_asset_id BIGINT NOT NULL REFERENCES lake.data_asset,
    transform_name  VARCHAR(120) NOT NULL,
    PRIMARY KEY (child_asset_id, parent_asset_id),
    CHECK (child_asset_id <> parent_asset_id)
);

CREATE TABLE lake.document (                            -- unstructured object stored in the lake
    document_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    asset_id      BIGINT       NOT NULL REFERENCES lake.data_asset,
    document_type VARCHAR(20)  NOT NULL CHECK (document_type IN
        ('VISIT_NOTE','CLAIM_ATTACHMENT','INTAKE_FORM','WEARABLE_EXPORT','PROVIDER_REVIEW','FHIR_BUNDLE')),
    storage_uri   VARCHAR(400) NOT NULL UNIQUE CHECK (storage_uri ~ '^(abfss|s3)://'),
    mime_type     VARCHAR(80)  NOT NULL,
    sha256        CHAR(64)     NOT NULL,
    language      VARCHAR(10),
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    metadata      JSONB        NOT NULL DEFAULT '{}'::jsonb   -- type-specific attributes [O11]
);

-- [O10] explicit link tables instead of a generic (entity_type, entity_id) pointer,
-- so every link is checked by a real foreign key
CREATE TABLE lake.appointment_document (
    appointment_number VARCHAR(20) NOT NULL REFERENCES ods.appointment ON DELETE CASCADE,
    document_id        BIGINT      NOT NULL REFERENCES lake.document ON DELETE CASCADE,
    PRIMARY KEY (appointment_number, document_id)
);
CREATE TABLE lake.claim_document (
    claim_number VARCHAR(20) NOT NULL REFERENCES ods.claim ON DELETE CASCADE,
    document_id  BIGINT      NOT NULL REFERENCES lake.document ON DELETE CASCADE,
    PRIMARY KEY (claim_number, document_id)
);
CREATE TABLE lake.patient_document (
    patient_party_id BIGINT NOT NULL REFERENCES ods.patient ON DELETE CASCADE,
    document_id      BIGINT NOT NULL REFERENCES lake.document ON DELETE CASCADE,
    PRIMARY KEY (patient_party_id, document_id)
);

CREATE TABLE lake.document_entity (                     -- what NLP extracted from a document (DIKW: information)
    document_id  BIGINT       NOT NULL REFERENCES lake.document ON DELETE CASCADE,
    entity_seq   INTEGER      NOT NULL,
    entity_type  VARCHAR(15)  NOT NULL CHECK (entity_type IN ('CONDITION','RISK_FACTOR','MEDICATION','OBSERVATION')),
    code_system  VARCHAR(12)  NOT NULL CHECK (code_system IN ('ICD10CM','RISK_FACTOR','RXNORM','LOINC','NONE')),
    code         VARCHAR(30),
    span_start   INTEGER      CHECK (span_start >= 0),
    span_end     INTEGER,
    confidence   NUMERIC(4,3) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    model_id     VARCHAR(40)  NOT NULL REFERENCES insight.model_registry,
    PRIMARY KEY (document_id, entity_seq),
    CHECK (span_end IS NULL OR span_end > span_start)
);

CREATE TABLE ods.patient_risk_factor (                  -- [O10] person-level factor observations
    patient_party_id BIGINT        NOT NULL REFERENCES ods.patient ON DELETE CASCADE,
    factor_code      VARCHAR(30)   NOT NULL REFERENCES ref.risk_factor,
    observed_on      DATE          NOT NULL,
    source           VARCHAR(16)   NOT NULL CHECK (source IN ('SELF_REPORT','WEARABLE','NLP_EXTRACTED','CLAIM_DERIVED','PROVIDER_ENTERED')),
    value_numeric    NUMERIC(10,3),
    value_text       VARCHAR(60),
    condition_code   VARCHAR(20)   REFERENCES ref.chronic_condition,   -- used by FAMILY_HISTORY
    document_id      BIGINT        REFERENCES lake.document,            -- evidence in the lake, if any
    PRIMARY KEY (patient_party_id, factor_code, observed_on, source),
    CHECK ((value_numeric IS NULL) <> (value_text IS NULL)),           -- exactly one value
    CHECK (source <> 'NLP_EXTRACTED' OR document_id IS NOT NULL)       -- extracted facts keep their evidence
);

-- =====================================================================================
-- EXT: curated external facts (silver zone, loaded into SQL for joins) [O10]
-- =====================================================================================
CREATE TABLE ext.county_indicator (
    county_fips CHAR(5)       NOT NULL REFERENCES ref.county,
    measure_id  VARCHAR(40)   NOT NULL REFERENCES ref.measure,
    period_year SMALLINT      NOT NULL CHECK (period_year BETWEEN 1990 AND 2100),
    value_type  VARCHAR(12)   NOT NULL CHECK (value_type IN ('CRUDE','AGE_ADJUSTED','PERCENT','RATE','INDEX','COUNT','MEDIAN')),
    value       NUMERIC(14,4) NOT NULL,
    ci_low      NUMERIC(14,4),
    ci_high     NUMERIC(14,4),
    asset_id    BIGINT        NOT NULL REFERENCES lake.data_asset,     -- provenance of every number
    PRIMARY KEY (county_fips, measure_id, period_year, value_type),
    CHECK (ci_low IS NULL OR ci_high IS NULL OR ci_low <= ci_high)
);

CREATE TABLE ext.state_indicator (                      -- state-level, stratified (BRFSS, CDI)
    state_code  CHAR(2)       NOT NULL REFERENCES ref.us_state,
    measure_id  VARCHAR(40)   NOT NULL REFERENCES ref.measure,
    period_year SMALLINT      NOT NULL CHECK (period_year BETWEEN 1990 AND 2100),
    value_type  VARCHAR(12)   NOT NULL CHECK (value_type IN ('CRUDE','AGE_ADJUSTED','PERCENT','RATE','INDEX','COUNT','MEDIAN')),
    stratum     VARCHAR(30)   NOT NULL DEFAULT 'OVERALL',   -- e.g. SEX:F, AGE:45-64 (used in fairness checks)
    value       NUMERIC(14,4) NOT NULL,
    ci_low      NUMERIC(14,4),
    ci_high     NUMERIC(14,4),
    asset_id    BIGINT        NOT NULL REFERENCES lake.data_asset,
    PRIMARY KEY (state_code, measure_id, period_year, value_type, stratum)
);

-- =====================================================================================
-- INSIGHT (part 2): model outputs fed back into the EDA (gold zone)
-- =====================================================================================
CREATE TABLE insight.model_training_asset (             -- which lake assets trained which model
    model_id VARCHAR(40) NOT NULL REFERENCES insight.model_registry,
    asset_id BIGINT      NOT NULL REFERENCES lake.data_asset,
    PRIMARY KEY (model_id, asset_id)
);

CREATE TABLE insight.patient_risk_score (
    patient_party_id BIGINT       NOT NULL REFERENCES ods.patient ON DELETE CASCADE,
    condition_code   VARCHAR(20)  NOT NULL REFERENCES ref.chronic_condition,
    model_id         VARCHAR(40)  NOT NULL REFERENCES insight.model_registry,
    scored_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    risk_score       NUMERIC(5,4) NOT NULL CHECK (risk_score BETWEEN 0 AND 1),
    risk_band        VARCHAR(8)   NOT NULL CHECK (risk_band IN ('LOW','MODERATE','HIGH')),
    top_factors      JSONB        NOT NULL DEFAULT '[]'::jsonb,   -- explanation shown to care managers
    PRIMARY KEY (patient_party_id, condition_code, model_id, scored_at)
);

CREATE TABLE insight.county_condition_forecast (        -- area-level forecast used for products and rate books
    county_fips         CHAR(5)      NOT NULL REFERENCES ref.county,
    condition_code      VARCHAR(20)  NOT NULL REFERENCES ref.chronic_condition,
    forecast_year       SMALLINT     NOT NULL,
    model_id            VARCHAR(40)  NOT NULL REFERENCES insight.model_registry,
    expected_prevalence NUMERIC(6,4) NOT NULL CHECK (expected_prevalence BETWEEN 0 AND 1),
    lower_bound         NUMERIC(6,4) CHECK (lower_bound BETWEEN 0 AND 1),
    upper_bound         NUMERIC(6,4) CHECK (upper_bound BETWEEN 0 AND 1),
    member_count        INTEGER      CHECK (member_count >= 0),
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (county_fips, condition_code, forecast_year, model_id),
    CHECK (lower_bound IS NULL OR upper_bound IS NULL OR lower_bound <= expected_prevalence AND expected_prevalence <= upper_bound)
);

-- =====================================================================================
-- Rules a declarative constraint cannot express: deferred constraint triggers [O5][O14]
-- =====================================================================================

-- (a) Total specialization (t): every party is a PERSON or an ORGANIZATION by commit time.
CREATE FUNCTION ods.check_party_has_subtype() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM ods.person       WHERE party_id = NEW.party_id)
       AND NOT EXISTS (SELECT 1 FROM ods.organization WHERE party_id = NEW.party_id) THEN
        RAISE EXCEPTION 'party % has no PERSON or ORGANIZATION row', NEW.party_id;
    END IF;
    RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER trg_party_total AFTER INSERT ON ods.party
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION ods.check_party_has_subtype();

-- (b) Every policy has at least one OWNER (Part I rule, checked at commit).
CREATE FUNCTION ods.check_policy_has_owner() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE pid BIGINT;
BEGIN
    pid := CASE WHEN TG_TABLE_NAME = 'insurance_policy' THEN NEW.policy_id ELSE OLD.policy_id END;
    IF EXISTS (SELECT 1 FROM ods.insurance_policy WHERE policy_id = pid)
       AND NOT EXISTS (SELECT 1 FROM ods.policy_party WHERE policy_id = pid AND party_role = 'OWNER') THEN
        RAISE EXCEPTION 'policy % has no OWNER', pid;
    END IF;
    RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER trg_policy_owner_ins AFTER INSERT ON ods.insurance_policy
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION ods.check_policy_has_owner();
CREATE CONSTRAINT TRIGGER trg_policy_owner_del AFTER DELETE OR UPDATE ON ods.policy_party
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION ods.check_policy_has_owner();

-- (c) A risk score needs an APPROVED model and the patient's active ANALYTICS consent.
CREATE FUNCTION insight.check_score_allowed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM insight.model_registry
                   WHERE model_id = NEW.model_id AND status = 'APPROVED' AND model_task = 'RISK_SCORE') THEN
        RAISE EXCEPTION 'model % is not an APPROVED risk-score model', NEW.model_id;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM ods.data_use_consent
                   WHERE patient_party_id = NEW.patient_party_id AND consent_type = 'ANALYTICS'
                     AND granted_at <= NEW.scored_at AND (revoked_at IS NULL OR revoked_at > NEW.scored_at)) THEN
        RAISE EXCEPTION 'patient % has no active ANALYTICS consent', NEW.patient_party_id;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_score_allowed BEFORE INSERT OR UPDATE ON insight.patient_risk_score
    FOR EACH ROW EXECUTE FUNCTION insight.check_score_allowed();

-- =====================================================================================
-- Indexes on foreign keys and common search paths. PostgreSQL indexes PK and UNIQUE
-- columns automatically, but not FK columns; only FKs that are not a PK/UNIQUE prefix
-- are listed here.
-- =====================================================================================
CREATE INDEX ix_address_county        ON ods.postal_address (county_fips);
CREATE INDEX ix_party_address_addr    ON ods.party_address (address_id);
CREATE INDEX ix_party_rel_to          ON ods.party_relationship (to_party_id);
CREATE INDEX ix_party_alias_party     ON ods.party_alias (party_id);
CREATE INDEX ix_license_provider      ON ods.provider_license (provider_party_id);
CREATE INDEX ix_facility_address      ON ods.facility (address_id);
CREATE INDEX ix_prov_spec_specialty   ON ods.provider_specialty (specialty_code);   -- "find a cardiologist"
CREATE INDEX ix_prov_fac_facility     ON ods.provider_facility (facility_id);
CREATE INDEX ix_slot_open             ON ods.appointment_slot (start_time) WHERE availability = 'OPEN';
CREATE INDEX ix_appt_patient          ON ods.appointment (patient_party_id, slot_start_time);
CREATE INDEX ix_policy_group          ON ods.insurance_policy (group_party_id);
CREATE INDEX ix_policy_party_party    ON ods.policy_party (party_id);
CREATE INDEX ix_bc_party              ON ods.benefit_coverage (policy_party_id);
CREATE INDEX ix_vc_member             ON ods.visit_coverage (policy_party_id);
CREATE INDEX ix_claim_coverage        ON ods.claim (appointment_number, policy_party_id);
CREATE INDEX ix_claim_dx_code         ON ods.claim_diagnosis (icd10_code);
CREATE INDEX ix_doc_asset             ON lake.document (asset_id);
CREATE INDEX ix_doc_metadata          ON lake.document USING gin (metadata jsonb_path_ops);
CREATE INDEX ix_risk_factor_code      ON ods.patient_risk_factor (factor_code, observed_on);
CREATE INDEX ix_county_ind_measure    ON ext.county_indicator (measure_id, period_year);

-- =====================================================================================
-- Views: derived data is computed, not stored [O6]; hybrid joins are named [O10]
-- =====================================================================================
CREATE VIEW ods.v_claim_summary AS
SELECT c.claim_number, c.appointment_number, c.policy_party_id, c.status,
       COALESCE(SUM(i.amount), 0)::NUMERIC(12,2) AS billed_amount,
       c.approved_amount, COUNT(i.line_number) AS line_count
FROM ods.claim c LEFT JOIN ods.claim_item i USING (claim_number)
GROUP BY c.claim_number;

CREATE VIEW ods.v_slot_status AS                        -- replaces the stored slot_status BOOKED value
SELECT s.*, CASE WHEN s.availability = 'BLOCKED' THEN 'BLOCKED'
                 WHEN a.appointment_number IS NOT NULL THEN 'BOOKED'
                 ELSE 'OPEN' END AS slot_status,
       a.appointment_number
FROM ods.appointment_slot s
LEFT JOIN ods.appointment a
       ON a.provider_party_id = s.provider_party_id AND a.slot_start_time = s.start_time AND a.status <> 'CANCELLED';

CREATE VIEW ods.v_patient_current_county AS
SELECT pa.party_id AS patient_party_id, ad.county_fips, ad.census_tract, ad.state_code
FROM ods.party_address pa
JOIN ods.patient pt ON pt.party_id = pa.party_id
JOIN ods.postal_address ad USING (address_id)
WHERE pa.address_type = 'RESIDENCE' AND pa.end_date IS NULL;

CREATE VIEW insight.v_member_condition_year AS          -- claims -> chronic-condition labels
SELECT DISTINCT pp.party_id AS patient_party_id, m.condition_code,
       EXTRACT(YEAR FROM a.slot_start_time)::SMALLINT AS service_year
FROM ods.claim c
JOIN ods.claim_diagnosis d       USING (claim_number)
JOIN ref.icd10_condition_map m   USING (icd10_code)
JOIN ods.policy_party pp         ON pp.policy_party_id = c.policy_party_id
JOIN ods.appointment a           ON a.appointment_number = c.appointment_number
WHERE c.status IN ('APPROVED','PARTLY_APPROVED','PAID');

-- The hybrid feature view: structured member data + lake-derived county facts + person-level
-- factors, restricted to members with active ANALYTICS consent. Training and scoring read this.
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

-- =====================================================================================
-- Documentation stored in the catalog (visible in any SQL client and in Microsoft Purview)
-- =====================================================================================
COMMENT ON SCHEMA ref     IS 'Code sets and geography shared by all subject areas';
COMMENT ON SCHEMA ods     IS 'Operational data store: optimized CareBridge Part I model';
COMMENT ON SCHEMA lake    IS 'Catalog of objects stored in ADLS Gen2 and their links to ODS rows';
COMMENT ON SCHEMA ext     IS 'Curated external indicators loaded from the lake silver zone';
COMMENT ON SCHEMA insight IS 'Model registry and model outputs (lake gold zone) fed back to the EDA';
COMMENT ON TABLE ods.postal_address     IS 'Deduplicated, geocoded address; county_fips is the join key to public data';
COMMENT ON TABLE ods.policy_benefit     IS 'plan_id is a deliberate shared column: it forces policy and benefit to belong to the same plan';
COMMENT ON TABLE ods.claim_diagnosis    IS 'ICD-10-CM codes on a claim; mapped to chronic conditions through ref.icd10_condition_map';
COMMENT ON TABLE lake.data_asset        IS 'Every file in the lake is registered here; prevents a data swamp';
COMMENT ON TABLE lake.document          IS 'Unstructured object (note, PDF, wearable export) held in the lake (ADLS Gen2 or Supabase Storage)';
COMMENT ON TABLE ext.county_indicator   IS 'County measures from CDC PLACES, EPA AirData, USDA Food Atlas, ACS; every value cites its lake asset';
COMMENT ON TABLE insight.patient_risk_score IS 'Output of an APPROVED model for a consenting patient. Never used to set premiums or deny claims.';
COMMENT ON VIEW insight.v_patient_features  IS 'Hybrid structured + lake feature set; consenting patients only';
