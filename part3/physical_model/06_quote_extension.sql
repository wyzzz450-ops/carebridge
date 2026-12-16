-- =====================================================================================
-- CareBridge | Project Part III | 06 Logical extension for the quote-and-policy workflow
-- Runs after Part II files 01-05. Adds what a customer needs to get a quote and turn it
-- into a policy (report Section 3). Rating uses ONLY the factors the Affordable Care Act
-- allows for individual and small-group plans: age, tobacco use, rating area and family
-- size. No health-status column exists anywhere in the quote tables, by design.
-- =====================================================================================

-- ---------- Rating areas: groups of counties that share one rate ----------
CREATE TABLE ref.rating_area (
    rating_area_code VARCHAR(12)  PRIMARY KEY,          -- e.g. NY-RA4
    state_code       CHAR(2)      NOT NULL REFERENCES ref.us_state,
    area_name        VARCHAR(80)  NOT NULL
);

CREATE TABLE ref.county_rating_area (
    county_fips      CHAR(5)     PRIMARY KEY REFERENCES ref.county,
    rating_area_code VARCHAR(12) NOT NULL REFERENCES ref.rating_area
);

-- ---------- Rate book: the price list a quote is computed from ----------
CREATE TABLE ods.plan_rate (
    plan_id          BIGINT        NOT NULL REFERENCES ods.insurance_plan,
    rating_area_code VARCHAR(12)   NOT NULL REFERENCES ref.rating_area,
    tobacco_user     BOOLEAN       NOT NULL,
    age_from         SMALLINT      NOT NULL CHECK (age_from BETWEEN 0 AND 120),
    age_to           SMALLINT      NOT NULL,
    effective_date   DATE          NOT NULL,
    end_date         DATE,
    monthly_rate     NUMERIC(10,2) NOT NULL CHECK (monthly_rate > 0),
    rate_revision_id VARCHAR(20)   NOT NULL,             -- the filing that set this rate
    -- key order matches the lookup: plan -> area -> tobacco -> age -> date
    PRIMARY KEY (plan_id, rating_area_code, tobacco_user, age_from, effective_date),
    CHECK (age_to >= age_from),
    CHECK (end_date IS NULL OR end_date > effective_date),
    -- one rate per plan, area, tobacco status, age and day
    EXCLUDE USING gist (plan_id WITH =, rating_area_code WITH =, tobacco_user WITH =,
                        int4range(age_from, age_to, '[]') WITH &&,
                        daterange(effective_date, end_date, '[)') WITH &&)
);

-- ---------- Quote ----------
CREATE TABLE ods.quote (
    quote_id                 BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    quote_number             VARCHAR(20)   NOT NULL UNIQUE,
    prospect_party_id        BIGINT        NOT NULL REFERENCES ods.party,   -- person, or employer for a group quote
    plan_id                  BIGINT        NOT NULL REFERENCES ods.insurance_plan,
    rating_area_code         VARCHAR(12)   NOT NULL REFERENCES ref.rating_area,  -- snapshot at quote time
    requested_effective_date DATE          NOT NULL,
    status                   VARCHAR(10)   NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','PRICED','PRESENTED','ACCEPTED','DECLINED','EXPIRED','CONVERTED')),
    monthly_premium          NUMERIC(10,2) CHECK (monthly_premium > 0),
    channel                  VARCHAR(10)   NOT NULL DEFAULT 'WEB' CHECK (channel IN ('WEB','MOBILE','AGENT','EMPLOYER')),
    created_at               TIMESTAMPTZ   NOT NULL DEFAULT now(),
    priced_at                TIMESTAMPTZ,
    expires_at               TIMESTAMPTZ,
    decided_at               TIMESTAMPTZ,
    policy_id                BIGINT        UNIQUE REFERENCES ods.insurance_policy,  -- set when CONVERTED
    CONSTRAINT uq_quote_plan UNIQUE (quote_id, plan_id),        -- target for QUOTE_BENEFIT
    CHECK ((status = 'CONVERTED') = (policy_id IS NOT NULL)),
    CHECK (status IN ('DRAFT') OR (monthly_premium IS NOT NULL AND priced_at IS NOT NULL)),
    CHECK (expires_at IS NULL OR expires_at > created_at)
);

CREATE TABLE ods.quote_member (                          -- who the quote covers; family size = row count
    quote_id      BIGINT      NOT NULL REFERENCES ods.quote ON DELETE CASCADE,
    party_id      BIGINT      NOT NULL REFERENCES ods.person,
    member_role   VARCHAR(10) NOT NULL CHECK (member_role IN ('APPLICANT','SPOUSE','CHILD','DEPENDENT')),
    age_at_quote  SMALLINT    NOT NULL CHECK (age_at_quote BETWEEN 0 AND 120),  -- snapshot: rate must be reproducible
    tobacco_user  BOOLEAN     NOT NULL,
    PRIMARY KEY (quote_id, party_id)
);
CREATE UNIQUE INDEX uq_one_applicant ON ods.quote_member (quote_id) WHERE member_role = 'APPLICANT';

CREATE TABLE ods.quote_benefit (                         -- benefits chosen; must belong to the quoted plan
    quote_id     BIGINT      NOT NULL,
    plan_id      BIGINT      NOT NULL,
    benefit_code VARCHAR(20) NOT NULL,
    PRIMARY KEY (quote_id, benefit_code),
    FOREIGN KEY (quote_id, plan_id) REFERENCES ods.quote (quote_id, plan_id) ON DELETE CASCADE,
    FOREIGN KEY (plan_id, benefit_code) REFERENCES ods.insurance_benefit (plan_id, benefit_code)
);

-- Workflow event log: every step a quote goes through (append-only; partitioned in 07)
CREATE TABLE ods.quote_event (
    quote_id    BIGINT      NOT NULL,
    event_seq   INTEGER     NOT NULL CHECK (event_seq > 0),
    event_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    event_type  VARCHAR(20) NOT NULL CHECK (event_type IN
        ('STARTED','DETAILS_ENTERED','ADDRESS_VERIFIED','PRICED','PRESENTED','ACCEPTED','DECLINED',
         'EXPIRED','IDENTITY_VERIFIED','PAYMENT_SET_UP','POLICY_ISSUED')),
    actor       VARCHAR(10) NOT NULL CHECK (actor IN ('CUSTOMER','SYSTEM','AGENT','UNDERWRITER')),
    detail      JSONB       NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (quote_id, event_seq)
);

COMMENT ON TABLE ods.plan_rate     IS 'Rate book. Only ACA-allowed factors: age band, tobacco, rating area (family size = quote members)';
COMMENT ON TABLE ods.quote         IS 'A price offer for one plan; becomes a policy when CONVERTED';
COMMENT ON TABLE ods.quote_event   IS 'Append-only workflow log of a quote, source for process analytics';

-- ---------- Reference rows for the Part II sample (fictional rates) ----------
INSERT INTO ref.rating_area VALUES ('NY-RA4','NY','New York City'), ('NJ-RA1','NJ','New Jersey statewide');
INSERT INTO ref.county_rating_area VALUES ('36061','NY-RA4'), ('36047','NY-RA4'), ('36081','NY-RA4'), ('34017','NJ-RA1');

INSERT INTO ods.plan_rate (plan_id, rating_area_code, tobacco_user, age_from, age_to, effective_date, monthly_rate, rate_revision_id)
SELECT p.plan_id, a.rating_area_code, t.tob, b.lo, b.hi, DATE '2026-01-01',
       round((CASE p.plan_code WHEN 'GOLD-PPO' THEN 520 ELSE 340 END)
             * b.factor * (CASE WHEN a.rating_area_code = 'NY-RA4' THEN 1.10 ELSE 1.00 END)
             * (CASE WHEN t.tob THEN 1.25 ELSE 1.00 END), 2),
       'RR-2026-01'
FROM ods.insurance_plan p
CROSS JOIN ref.rating_area a
CROSS JOIN (VALUES (FALSE), (TRUE)) t(tob)
CROSS JOIN (VALUES (0,20,0.64),(21,29,1.00),(30,39,1.14),(40,49,1.42),(50,59,2.05),(60,64,2.71),(65,120,3.00)) b(lo,hi,factor);
