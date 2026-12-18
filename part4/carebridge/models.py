"""Mapped classes: the parts of the CareBridge schema the application reads and writes."""
from .cborm import Column, ManyToOne, Model, OneToMany


# ---------------------------------------------------------------- parties
class Party(Model):
    __table__ = "ods.party"
    party_id = Column(pk=True, generated=True)
    party_type = Column()
    status = Column(db_default=True)
    created_at = Column(db_default=True)


class Person(Model):
    __table__ = "ods.person"
    party_id = Column(pk=True)
    party_type = Column(db_default=True)
    last_name = Column()
    first_name = Column()
    date_of_birth = Column()
    sex_at_birth = Column()

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"


class Patient(Model):
    __table__ = "ods.patient"
    party_id = Column(pk=True)
    preferred_language = Column(db_default=True)


class Consent(Model):
    __table__ = "ods.data_use_consent"
    patient_party_id = Column(pk=True)
    consent_type = Column(pk=True)
    granted_at = Column(pk=True)
    revoked_at = Column()


# ---------------------------------------------------------------- products and rates
class Plan(Model):
    __table__ = "ods.insurance_plan"
    plan_id = Column(pk=True, generated=True)
    insurer_party_id = Column()
    insurer_org_type = Column(db_default=True)
    plan_code = Column()
    plan_name = Column()
    plan_type = Column()
    benefits = OneToMany("Benefit", ("plan_id",), ("plan_id",), order_by="benefit_code")


class Benefit(Model):
    __table__ = "ods.insurance_benefit"
    plan_id = Column(pk=True)
    benefit_code = Column(pk=True)
    benefit_name = Column()
    copay = Column()
    coverage_limit = Column()


class RateRevision(Model):
    __table__ = "ods.rate_revision"
    rate_revision_id = Column(pk=True)
    effective_date = Column()
    plan_id = Column()
    pct_change = Column()
    rationale = Column()
    evidence = Column(db_default=True, json=True)
    status = Column(db_default=True)
    filed_by = Column()
    filed_at = Column(db_default=True)


class PlanRate(Model):
    __table__ = "ods.plan_rate"
    plan_id = Column(pk=True)
    rating_area_code = Column(pk=True)
    tobacco_user = Column(pk=True)
    age_from = Column(pk=True)
    effective_date = Column(pk=True)
    age_to = Column()
    end_date = Column()
    monthly_rate = Column()
    rate_revision_id = Column()


# ---------------------------------------------------------------- quotes and policies
class Quote(Model):
    __table__ = "ods.quote"
    quote_id = Column(pk=True, generated=True)
    quote_number = Column()
    prospect_party_id = Column()
    plan_id = Column()
    rating_area_code = Column()
    requested_effective_date = Column()
    status = Column(db_default=True)
    monthly_premium = Column()
    channel = Column(db_default=True)
    created_at = Column(db_default=True)
    priced_at = Column()
    expires_at = Column()
    decided_at = Column()
    policy_id = Column()
    plan = ManyToOne("Plan", ("plan_id",), ("plan_id",))
    prospect = ManyToOne("Person", ("prospect_party_id",), ("party_id",))
    members = OneToMany("QuoteMember", ("quote_id",), ("quote_id",), order_by="member_role")
    events = OneToMany("QuoteEvent", ("quote_id",), ("quote_id",), order_by="event_seq")


class QuoteMember(Model):
    __table__ = "ods.quote_member"
    quote_id = Column(pk=True)
    party_id = Column(pk=True)
    member_role = Column()
    age_at_quote = Column()
    tobacco_user = Column()
    person = ManyToOne("Person", ("party_id",), ("party_id",))


class QuoteBenefit(Model):
    __table__ = "ods.quote_benefit"
    quote_id = Column(pk=True)
    plan_id = Column(pk=True)
    benefit_code = Column(pk=True)


class QuoteEvent(Model):
    __table__ = "ods.quote_event"
    quote_id = Column(pk=True)
    event_seq = Column(pk=True)
    event_at = Column(pk=True, db_default=True)
    event_type = Column()
    actor = Column()
    detail = Column(db_default=True, json=True)


class Policy(Model):
    __table__ = "ods.insurance_policy"
    policy_id = Column(pk=True, generated=True)
    plan_id = Column()
    policy_number = Column()
    group_party_id = Column()
    effective_date = Column()
    end_date = Column()
    status = Column()
    plan = ManyToOne("Plan", ("plan_id",), ("plan_id",))
    parties = OneToMany("PolicyParty", ("policy_id",), ("policy_id",), order_by="policy_party_id")


class PolicyParty(Model):
    __table__ = "ods.policy_party"
    policy_party_id = Column(pk=True, generated=True)
    policy_id = Column()
    party_id = Column()
    party_role = Column()
    role_start_date = Column()
    role_end_date = Column()
    relation_to_owner = Column()
    policy = ManyToOne("Policy", ("policy_id",), ("policy_id",))
    person = ManyToOne("Person", ("party_id",), ("party_id",))


class PolicyBenefit(Model):
    __table__ = "ods.policy_benefit"
    policy_id = Column(pk=True)
    benefit_code = Column(pk=True)
    plan_id = Column()
    start_date = Column()
    end_date = Column()


class BenefitCoverage(Model):
    __table__ = "ods.benefit_coverage"
    policy_id = Column(pk=True)
    benefit_code = Column(pk=True)
    policy_party_id = Column(pk=True)
    start_date = Column()
    end_date = Column()


class Premium(Model):
    __table__ = "ods.policy_premium"
    policy_id = Column(pk=True)
    benefit_code = Column(pk=True)
    due_date = Column(pk=True)
    amount = Column()
    paid_date = Column()
    payer_policy_party_id = Column()
    payer_role = Column(db_default=True)


# ---------------------------------------------------------------- care delivery
class Provider(Model):
    __table__ = "ods.provider"
    party_id = Column(pk=True)
    npi = Column()
    practice_start_year = Column()
    verification_status = Column(db_default=True)
    person = ManyToOne("Person", ("party_id",), ("party_id",))


class Slot(Model):
    __table__ = "ods.appointment_slot"
    provider_party_id = Column(pk=True)
    start_time = Column(pk=True)
    end_time = Column()
    visit_mode = Column()
    facility_id = Column()
    availability = Column(db_default=True)


class Appointment(Model):
    __table__ = "ods.appointment"
    appointment_number = Column(pk=True)
    provider_party_id = Column()
    slot_start_time = Column()
    patient_party_id = Column()
    visit_reason = Column()
    status = Column(db_default=True)
    meeting_link = Column()
    booked_at = Column(db_default=True)
    visit_type = Column(db_default=True)
    rescheduled_from = Column()
    checked_in_at = Column()             # set by the front desk when the patient arrives (sql/15)
    provider = ManyToOne("Person", ("provider_party_id",), ("party_id",))
    claims = OneToMany("Claim", ("appointment_number",), ("appointment_number",))
    insurance = ManyToOne("AppointmentInsurance", ("appointment_number",), ("appointment_number",))


class VisitCoverage(Model):
    """The policy a visit is billed to (Part II); a claim references this row."""
    __table__ = "ods.visit_coverage"
    appointment_number = Column(pk=True)
    policy_party_id = Column(pk=True)
    patient_party_id = Column()
    member_role = Column(db_default=True)
    coverage_result = Column()
    checked_at = Column(db_default=True)
    priority = Column()


class AppointmentInsurance(Model):
    """Which policy pays for a visit and what the member pays (sql/12). No row = self-paid."""
    __table__ = "ods.appointment_insurance"
    appointment_number = Column(pk=True)
    policy_party_id = Column()
    benefit_code = Column()
    in_network = Column()
    consult_fee = Column()
    member_pays = Column()
    verified_at = Column(db_default=True)


class Claim(Model):
    __table__ = "ods.claim"
    claim_number = Column(pk=True)
    appointment_number = Column()
    policy_party_id = Column()
    status = Column(db_default=True)
    approved_amount = Column()
    submitted_at = Column()
    decided_at = Column()
    items = OneToMany("ClaimItem", ("claim_number",), ("claim_number",), order_by="line_number")


class ClaimItem(Model):
    __table__ = "ods.claim_item"
    claim_number = Column(pk=True)
    line_number = Column(pk=True)
    service_code = Column()
    service_description = Column()
    quantity = Column()
    amount = Column()


class Facility(Model):
    __table__ = "ods.facility"
    facility_id = Column(pk=True)
    org_party_id = Column()
    facility_name = Column()
    address_id = Column()
    phone = Column()


class AppUser(Model):
    __table__ = "ods.app_user"
    username = Column(pk=True)
    password_hash = Column()
    role = Column()
    party_id = Column()
    facility_id = Column()
    active = Column(db_default=True)
    created_at = Column(db_default=True)
    last_login_at = Column()
    person = ManyToOne("Person", ("party_id",), ("party_id",))


# ---------------------------------------------------------------- lake and insight
class DataAsset(Model):
    __table__ = "lake.data_asset"
    asset_id = Column(pk=True, generated=True)
    source_id = Column()
    zone = Column()
    storage_uri = Column()
    file_format = Column()
    schema_version = Column()
    period_start = Column()
    period_end = Column()
    row_count = Column()
    byte_size = Column()
    sha256 = Column()
    quality_status = Column(db_default=True)
    ingested_at = Column(db_default=True)


class Document(Model):
    __table__ = "lake.document"
    document_id = Column(pk=True, generated=True)
    asset_id = Column()
    document_type = Column()
    storage_uri = Column()
    mime_type = Column()
    sha256 = Column()
    language = Column()
    created_at = Column(db_default=True)
    metadata = Column(db_default=True, json=True)
    entities = OneToMany("DocumentEntity", ("document_id",), ("document_id",), order_by="entity_seq")


class DocumentEntity(Model):
    __table__ = "lake.document_entity"
    document_id = Column(pk=True)
    entity_seq = Column(pk=True)
    entity_type = Column()
    code_system = Column()
    code = Column()
    span_start = Column()
    span_end = Column()
    confidence = Column()
    model_id = Column()


class ModelVersion(Model):
    __table__ = "insight.model_registry"
    model_id = Column(pk=True)
    model_name = Column()
    model_version = Column()
    model_task = Column()
    target_condition = Column()
    algorithm = Column()
    fairness_report_uri = Column()
    status = Column(db_default=True)
    approved_by_party_id = Column()
    approved_at = Column()
    info = ManyToOne("ModelVersionInfo", ("model_id",), ("model_id",))


class ModelVersionInfo(Model):
    __table__ = "insight.model_version_info"
    model_id = Column(pk=True)
    model_family = Column()
    version_no = Column()
    artifact_uri = Column()
    artifact_sha256 = Column()
    trained_at = Column()
    training_rows = Column()
    features = Column(json=True)
    metrics = Column(json=True)
    replaces_model_id = Column()
    trained_by_run = Column()
    approval_note = Column()


class PipelineRun(Model):
    __table__ = "insight.pipeline_run"
    run_id = Column(pk=True, generated=True)
    trigger = Column()
    started_at = Column(db_default=True)
    finished_at = Column()
    status = Column(db_default=True)
    steps = Column(db_default=True, json=True)
    summary = Column()
