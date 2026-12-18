"""Use-case layer: each function is one business transaction, written against the ORM.

UC-Q  quote -> price -> accept -> issue policy           (quote_and_price, issue_policy)
UC-R  file and publish a rate revision                    (publish_rate_revision)
UC-B  find a doctor, check insurance, book / cancel      (find_doctors, check_coverage, book_visit, cancel_visit)
UC-M  member account: policies, visits, claims, data      (member_account, revoke_consent)
UC-P  pipeline oversight: runs, model approval            (pipeline_overview; pipeline.run.approve)
UC-A  sign in with one of five roles                      (sign_in)
UC-C  find hospitals and clinics, facility and doctor profiles (find_facilities, facility_profile, provider_profile)
UC-D  role dashboards: doctor, clinic staff, billing staff, admin (doctor_dashboard, clinic_dashboard, billing_queue, users)
"""
from __future__ import annotations

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal

from carebridge.cbdb import DatabaseError
from carebridge.cborm import Session, selectin
from carebridge.models import (Appointment, AppointmentInsurance, AppUser, BenefitCoverage, Claim, Consent, Party,
                               Person, Plan, Policy, PolicyBenefit, PolicyParty, Premium, Quote, QuoteBenefit,
                               QuoteEvent, QuoteMember, RateRevision, Slot, VisitCoverage)

TOBACCO_FACTOR_NOTE = "tobacco users pay the tobacco rate from the rate book"
VISIT_TYPES = {"CONSULTATION": "Consultation", "FOLLOW_UP": "Follow-up", "CHECK_UP": "Check-up",
               "SECOND_OPINION": "Second opinion"}
COUNTIES = {"36061": "New York County (Manhattan), NY", "36047": "Kings County (Brooklyn), NY",
            "36081": "Queens County, NY", "34017": "Hudson County, NJ"}


class UseCaseError(Exception):
    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.status = status


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def age_on(dob: dt.date, on: dt.date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def _date(x) -> dt.date:
    return x if isinstance(x, dt.date) else dt.date.fromisoformat(str(x))


# ------------------------------------------------------------------------------- catalogue
def catalogue(s: Session) -> dict:
    plans = s.query(Plan).order_by("plan_id").options(selectin("benefits")).all()
    revs = s.query(RateRevision).order_by("effective_date DESC, filed_at DESC").limit(10).all()
    return {"plans": [p.to_dict("benefits") for p in plans], "counties": COUNTIES,
            "rate_revisions": [r.to_dict() for r in revs]}


def rate_card(s: Session, plan_id: int, county: str, on) -> list[dict]:
    return s.execute("""
        SELECT r.age_from, r.age_to, r.tobacco_user, r.monthly_rate, r.effective_date, r.end_date, r.rate_revision_id
        FROM ods.plan_rate r JOIN ref.county_rating_area c ON c.rating_area_code = r.rating_area_code
        WHERE r.plan_id = $1 AND c.county_fips = $2 AND r.effective_date <= $3
          AND (r.end_date IS NULL OR r.end_date > $3)
        ORDER BY r.age_from, r.tobacco_user""", [plan_id, county, _date(on)])


# ------------------------------------------------------------------------------- UC-Q quotes
def _next_number(s: Session, prefix: str, table: str, col: str) -> str:
    n = s.execute(f"SELECT count(*) + 1 AS n FROM {table} WHERE {col} LIKE $1", [prefix + "%"])[0]["n"]
    return f"{prefix}{n:06d}"


def _event(s: Session, q: Quote, kind: str, actor: str, detail: dict | None = None, seq: list | None = None):
    seq[0] += 1
    s.add(QuoteEvent(quote_id=q.quote_id, event_seq=seq[0], event_type=kind, actor=actor, detail=detail or {}))


def quote_and_price(s: Session, req: dict) -> dict:
    """Create the prospect (if new), the quote, its members and benefits, and price it from the rate book
    in force on the requested start date. One transaction: either everything is stored or nothing."""
    plan = s.get(Plan, int(req["plan_id"]))
    if plan is None:
        raise UseCaseError("unknown plan")
    county = req.get("county_fips")
    area = s.execute("SELECT rating_area_code FROM ref.county_rating_area WHERE county_fips = $1", [county])
    if not area:
        raise UseCaseError("we do not sell plans in that county yet")
    area = area[0]["rating_area_code"]
    start = _date(req["effective_date"])
    today = dt.date.today()
    if start <= today or start > today + dt.timedelta(days=120):
        raise UseCaseError("coverage must start within the next 120 days")
    members = req.get("members") or []
    if not members or sum(1 for m in members if m.get("role") == "APPLICANT") != 1:
        raise UseCaseError("a quote needs exactly one applicant")
    people = []
    for m in members:                                    # existing member or a new prospect
        if m.get("party_id"):
            p = s.get(Person, int(m["party_id"]))
            if p is None:
                raise UseCaseError(f"unknown person {m['party_id']}")
        else:
            if not (m.get("first_name") and m.get("last_name") and m.get("date_of_birth")):
                raise UseCaseError("name and date of birth are required for each new person")
            party = s.add(Party(party_type="PERSON"))
            s.flush()
            p = s.add(Person(party_id=party.party_id, first_name=m["first_name"].strip(),
                             last_name=m["last_name"].strip(), date_of_birth=_date(m["date_of_birth"]),
                             sex_at_birth=m.get("sex") or "X"))
        people.append((p, m))
    s.flush()
    applicant = next(p for p, m in people if m["role"] == "APPLICANT")
    q = s.add(Quote(quote_number=_next_number(s, "Q-W", "ods.quote", "quote_number"),
                    prospect_party_id=applicant.party_id, plan_id=plan.plan_id, rating_area_code=area,
                    requested_effective_date=start, status="DRAFT", channel="WEB"))
    s.flush()
    seq = [0]
    _event(s, q, "STARTED", "CUSTOMER", {"county_fips": county}, seq)
    lines, total = [], Decimal("0")
    for p, m in people:
        age = age_on(_date(p.date_of_birth), start)
        tob = bool(m.get("tobacco"))
        s.add(QuoteMember(quote_id=q.quote_id, party_id=p.party_id, member_role=m["role"], age_at_quote=age,
                          tobacco_user=tob))
        r = s.execute("SELECT monthly_rate, rate_revision_id FROM ods.rate_for($1, $2, $3, $4, $5)",
                      [plan.plan_id, area, tob, age, start])
        if not r:
            raise UseCaseError(f"no rate on file for age {age} on {start}")
        rate = money(r[0]["monthly_rate"])
        total += rate
        lines.append({"name": p.full_name, "role": m["role"], "age": age, "tobacco": tob, "monthly_rate": rate,
                      "rate_revision_id": r[0]["rate_revision_id"]})
    _event(s, q, "DETAILS_ENTERED", "CUSTOMER", {"members": len(people)}, seq)
    for b in plan.benefits:
        s.add(QuoteBenefit(quote_id=q.quote_id, plan_id=plan.plan_id, benefit_code=b.benefit_code))
    now = dt.datetime.now().astimezone()
    q.status, q.monthly_premium, q.priced_at, q.expires_at = "PRESENTED", money(total), now, now + dt.timedelta(days=30)
    _event(s, q, "PRICED", "SYSTEM", {"lines": [{k: str(v) for k, v in ln.items()} for ln in lines]}, seq)
    _event(s, q, "PRESENTED", "SYSTEM", {}, seq)
    s.flush()
    return {"quote": q.to_dict(), "plan": plan.plan_name, "rating_area": area, "lines": lines}


def issue_policy(s: Session, quote_number: str) -> dict:
    """Accept a presented quote and issue the policy: policy, parties (OWNER, PAYER, COVERED_MEMBER),
    benefits, coverage per member and the first premium. The deferred trigger checks the policy has an
    OWNER at COMMIT."""
    q = s.query(Quote).filter_by(quote_number=quote_number).options(selectin("members")).first()
    if q is None:
        raise UseCaseError("unknown quote", 404)
    if q.status != "PRESENTED":
        raise UseCaseError(f"quote is {q.status}; only a PRESENTED quote can be accepted", 409)
    if q.expires_at and q.expires_at < dt.datetime.now().astimezone():
        q.status, q.decided_at = "EXPIRED", dt.datetime.now().astimezone()
        raise UseCaseError("quote has expired", 409)
    seq = [s.execute("SELECT max(event_seq) AS m FROM ods.quote_event WHERE quote_id = $1", [q.quote_id])[0]["m"]]
    _event(s, q, "ACCEPTED", "CUSTOMER", {}, seq)
    _event(s, q, "IDENTITY_VERIFIED", "SYSTEM", {}, seq)
    _event(s, q, "PAYMENT_SET_UP", "CUSTOMER", {}, seq)
    start = _date(q.requested_effective_date)
    pol = s.add(Policy(plan_id=q.plan_id, policy_number=_next_number(s, "CB-", "ods.insurance_policy", "policy_number"),
                       effective_date=start, status="ACTIVE"))
    s.flush()
    owner = q.prospect_party_id
    rel = {"APPLICANT": "SELF", "SPOUSE": "SPOUSE", "CHILD": "CHILD", "DEPENDENT": "DEPENDENT"}
    s.add(PolicyParty(policy_id=pol.policy_id, party_id=owner, party_role="OWNER", role_start_date=start,
                      relation_to_owner="SELF"))
    payer = s.add(PolicyParty(policy_id=pol.policy_id, party_id=owner, party_role="PAYER", role_start_date=start,
                              relation_to_owner="SELF"))
    covered = [s.add(PolicyParty(policy_id=pol.policy_id, party_id=m.party_id, party_role="COVERED_MEMBER",
                                 role_start_date=start, relation_to_owner=rel[m.member_role])) for m in q.members]
    s.flush()
    benefits = s.execute("SELECT benefit_code FROM ods.quote_benefit WHERE quote_id = $1 ORDER BY benefit_code",
                         [q.quote_id])
    for b in benefits:
        s.add(PolicyBenefit(policy_id=pol.policy_id, benefit_code=b["benefit_code"], plan_id=q.plan_id,
                            start_date=start))
    s.flush()
    for b in benefits:
        for c in covered:
            s.add(BenefitCoverage(policy_id=pol.policy_id, benefit_code=b["benefit_code"],
                                  policy_party_id=c.policy_party_id, start_date=start))
    core = "OFFICE" if any(b["benefit_code"] == "OFFICE" for b in benefits) else benefits[0]["benefit_code"]
    s.add(Premium(policy_id=pol.policy_id, benefit_code=core, due_date=start, amount=q.monthly_premium,
                  payer_policy_party_id=payer.policy_party_id))
    q.status, q.decided_at, q.policy_id = "CONVERTED", dt.datetime.now().astimezone(), pol.policy_id
    _event(s, q, "POLICY_ISSUED", "SYSTEM", {"policy_number": pol.policy_number}, seq)
    s.flush()
    return {"policy": pol.to_dict(), "quote": q.to_dict(), "covered": len(covered)}


def decline_quote(s: Session, quote_number: str) -> dict:
    q = s.query(Quote).filter_by(quote_number=quote_number).first()
    if q is None or q.status != "PRESENTED":
        raise UseCaseError("only a PRESENTED quote can be declined", 409)
    seq = [s.execute("SELECT max(event_seq) AS m FROM ods.quote_event WHERE quote_id = $1", [q.quote_id])[0]["m"]]
    _event(s, q, "DECLINED", "CUSTOMER", {}, seq)
    q.status, q.decided_at = "DECLINED", dt.datetime.now().astimezone()
    return {"quote": q.to_dict()}


def quote_detail(s: Session, quote_number: str) -> dict:
    q = s.query(Quote).filter_by(quote_number=quote_number).options(selectin("members"), selectin("events"),
                                                                     selectin("plan")).first()
    if q is None:
        raise UseCaseError("unknown quote", 404)
    s.query(Person).where("party_id = ANY($1)", [m.party_id for m in q.members]).all()
    return {"quote": q.to_dict(), "plan": q.plan.plan_name,
            "members": [{**m.to_dict(), "name": s.get(Person, m.party_id).full_name} for m in q.members],
            "events": [e.to_dict() for e in q.events]}


# ------------------------------------------------------------------------------- UC-R rates
def rate_evidence(s: Session, plan_id: int | None) -> dict:
    """What a rate filing rests on: claim cost trend and the member mix by county segment."""
    trend = s.execute("""
        SELECT to_char(claim_month, 'YYYY-MM') AS month, sum(claims)::int AS claims,
               round(sum(approved_amount), 2) AS approved
        FROM ods.mv_claim_month WHERE ($1::bigint IS NULL OR plan_id = $1) AND status IN ('APPROVED','PARTLY_APPROVED','PAID')
          AND claim_month < date_trunc('month', current_date)          -- complete months only
        GROUP BY 1 ORDER BY 1""", [plan_id])
    seg = s.execute("""
        SELECT cs.segment_no, p.segment_label, count(DISTINCT pa.party_id)::int AS members
        FROM insight.county_segment cs
        JOIN insight.model_registry r ON r.model_id = cs.model_id AND r.status = 'APPROVED' AND r.model_task = 'AREA_SEGMENT'
        JOIN insight.county_segment_profile p ON p.model_id = cs.model_id AND p.segment_no = cs.segment_no
        JOIN ods.postal_address a ON a.county_fips = cs.county_fips
        JOIN ods.party_address pa ON pa.address_id = a.address_id AND pa.end_date IS NULL
        GROUP BY 1, 2 ORDER BY 1""")
    h1 = [float(t["approved"]) for t in trend if t["month"] <= "2026-06"]
    h2 = [float(t["approved"]) for t in trend if "2026-06" < t["month"] <= "2026-11"]
    change = round((sum(h2) / len(h2)) / (sum(h1) / len(h1)) * 100 - 100, 1) if h1 and h2 else None
    return {"claims_trend": trend, "h2_vs_h1_monthly_cost_pct": change, "member_segments": seg}


def publish_rate_revision(s: Session, req: dict, filed_by: str) -> dict:
    """File a revision and publish it: current rates end the day before the effective date and new rows
    start on it. The EXCLUDE constraint on ods.plan_rate guarantees no two prices overlap in time."""
    pct = Decimal(str(req["pct_change"]))
    if not (Decimal("-15") <= pct <= Decimal("15")):
        raise UseCaseError("a single revision may change rates by at most 15%")
    eff = _date(req["effective_date"])
    if eff <= dt.date.today():
        raise UseCaseError("a revision must take effect in the future (rates already quoted stay valid)")
    if len((req.get("rationale") or "").strip()) < 15:
        raise UseCaseError("explain the revision (at least 15 characters)")
    plan_id = int(req["plan_id"]) if req.get("plan_id") else None
    n = s.execute("SELECT count(*) + 1 AS n FROM ods.rate_revision WHERE rate_revision_id LIKE $1", [f"RR-{eff.year}-%"])
    rid = f"RR-{eff.year}-{n[0]['n']:02d}"
    rev = s.add(RateRevision(rate_revision_id=rid, effective_date=eff, plan_id=plan_id, pct_change=pct,
                             rationale=req["rationale"].strip(), evidence=rate_evidence(s, plan_id),
                             status="FILED", filed_by=filed_by))
    s.flush()
    # set-based: ONE statement closes the rates in force and inserts their successors, for the whole
    # rate book whatever its size (no row-by-row loop in Python)
    new = s.execute("""
        WITH closed AS (
            UPDATE ods.plan_rate r SET end_date = $2
            WHERE ($1::bigint IS NULL OR r.plan_id = $1) AND r.effective_date < $2
              AND (r.end_date IS NULL OR r.end_date > $2)
            RETURNING r.*),
        added AS (
            INSERT INTO ods.plan_rate (plan_id, rating_area_code, tobacco_user, age_from, age_to, effective_date,
                                       end_date, monthly_rate, rate_revision_id)
            SELECT plan_id, rating_area_code, tobacco_user, age_from, age_to, $2, NULL,
                   round(monthly_rate * (1 + $3::numeric / 100), 2), $4
            FROM closed RETURNING 1)
        SELECT count(*)::int AS n FROM added""", [plan_id, eff, pct, rid])[0]["n"]
    if new == 0:
        raise UseCaseError("no rates in force on that date to revise", 409)
    rev.status = "ACTIVE"
    return {"revision": rev.to_dict(), "rates_replaced": new}


# ------------------------------------------------------------------------------- UC-B doctors and visits
def find_doctors(s: Session, specialty: str | None, county: str | None, day: str | None, insurer: int = 1) -> list[dict]:
    day = _date(day) if day else dt.date.today() + dt.timedelta(days=1)
    rows = s.execute("""
        SELECT d.provider_party_id, d.first_name, d.last_name, d.specialty_code, sp.specialty_name,
               d.facility_id, d.facility_name, d.city, d.county_fips, d.consult_fee, d.online,
               $4 = ANY(d.in_network_insurers) AS in_network,
               coalesce(json_agg(json_build_object('start', v.start_time, 'mode', v.visit_mode)
                                 ORDER BY v.start_time) FILTER (WHERE v.start_time IS NOT NULL), '[]') AS slots
        FROM ods.mv_provider_directory d
        JOIN ref.specialty sp ON sp.specialty_code = d.specialty_code
        LEFT JOIN ods.v_slot_status v ON v.provider_party_id = d.provider_party_id AND v.slot_status = 'OPEN'
             AND v.start_time >= $3::date AND v.start_time < $3::date + 1
             AND (v.facility_id = d.facility_id OR v.visit_mode = 'ONLINE')
        WHERE ($1::text IS NULL OR d.specialty_code = $1) AND ($2::text IS NULL OR d.county_fips = $2)
        GROUP BY d.provider_party_id, d.first_name, d.last_name, d.specialty_code, sp.specialty_name, d.facility_id,
                 d.facility_name, d.city, d.county_fips, d.consult_fee, d.online, d.in_network_insurers
        ORDER BY count(v.start_time) DESC, d.last_name LIMIT 25""", [specialty, county, day, insurer])
    return rows


def _slot(s: Session, provider_party_id: int, start) -> dict:
    slot = s.execute("""SELECT slot_status, visit_mode, facility_id, start_time FROM ods.v_slot_status
                        WHERE provider_party_id = $1 AND start_time = $2::timestamptz""", [provider_party_id, start])
    if not slot:
        raise UseCaseError("no such slot", 404)
    return slot[0]


def _int(value, what: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        raise UseCaseError(f"{what} is missing or not a number", 422) from None


def check_coverage(s: Session, req: dict) -> dict:
    """UC-B3: check the insurance details a member gives for a visit, before or while booking.

    The member names a CareBridge policy number and their member ID. The visit is covered when the
    policy is ACTIVE on the visit date, the member is a COVERED_MEMBER of it on that date, and their
    coverage includes the benefit for this kind of visit (OFFICE in person, TELE online). In network
    = the plan's insurer is in the doctor's networks at the slot's facility (for an online visit, at
    any of the doctor's facilities). In network and covered: the member pays the plan's copay, never
    more than the fee; otherwise the full fee. Nothing is written here: book_visit records the result."""
    policy_number = str(req.get("policy_number") or "").strip().upper()
    member_raw = str(req.get("member_id") or "").strip()
    if not policy_number or not member_raw:
        raise UseCaseError("enter the policy number and the member ID from your insurance card", 422)
    if not member_raw.isdigit():
        raise UseCaseError("the member ID is the number on your insurance card, digits only", 422)
    member_id = int(member_raw)
    patient = _int(req.get("patient_party_id"), "patient")
    pid = _int(req.get("provider_party_id"), "doctor")
    if not req.get("slot_start"):
        raise UseCaseError("choose a time for the visit first", 422)
    if member_id != patient:
        raise UseCaseError("that member ID is not yours - you can only use insurance that covers you", 422)
    slot = _slot(s, pid, req["slot_start"])
    visit_day = slot["start_time"].date()

    # One answer for "no such policy" and "policy does not cover you", so the form cannot be used
    # to find out which policy numbers exist.
    pol = s.query(Policy).filter_by(policy_number=policy_number).first()
    pp = None if pol is None else s.query(PolicyParty).filter_by(
        policy_id=pol.policy_id, party_id=member_id, party_role="COVERED_MEMBER").first()
    if pp is None:
        raise UseCaseError(f"policy {policy_number} does not cover member {member_id} - "
                           "check both numbers on your card", 404)
    in_force = (pol.status == "ACTIVE" and _date(pol.effective_date) <= visit_day
                and (pol.end_date is None or _date(pol.end_date) > visit_day)
                and _date(pp.role_start_date) <= visit_day
                and (pp.role_end_date is None or _date(pp.role_end_date) > visit_day))
    if not in_force:
        raise UseCaseError(f"policy {policy_number} is not in force on {visit_day.isoformat()}", 422)

    plan = pol.plan
    benefit_code = "TELE" if slot["visit_mode"] == "ONLINE" else "OFFICE"
    benefit = next((b for b in plan.benefits if b.benefit_code == benefit_code), None)
    covered = benefit is not None and bool(s.execute("""
        SELECT 1 FROM ods.benefit_coverage
        WHERE policy_id = $1 AND benefit_code = $2 AND policy_party_id = $3
          AND start_date <= $4 AND (end_date IS NULL OR end_date > $4)""",
        [pol.policy_id, benefit_code, pp.policy_party_id, visit_day]))
    # In person: the fee and network at the slot's facility. Online: the doctor's highest fee, and
    # in network if the insurer is in network at any of the doctor's facilities.
    doc = s.execute("""
        SELECT max(consult_fee) AS consult_fee, bool_or($3 = ANY(in_network_insurers)) AS in_network
        FROM ods.mv_provider_directory
        WHERE provider_party_id = $1 AND ($2::bigint IS NULL OR facility_id = $2)
        HAVING count(*) > 0""",
        [pid, None if slot["visit_mode"] == "ONLINE" else slot["facility_id"], plan.insurer_party_id])
    if not doc:
        raise UseCaseError("this doctor is not in the CareBridge directory", 404)
    fee, in_network = money(doc[0]["consult_fee"]), bool(doc[0]["in_network"])
    copay = money(benefit.copay) if benefit is not None else None
    pays = min(copay, fee) if covered and in_network else fee
    if not covered:
        note = (f"Your plan does not cover {'online' if benefit_code == 'TELE' else 'office'} visits, "
                f"so you pay the full fee.")
    elif not in_network:
        note = "This doctor is out of network for your plan, so you pay the full fee."
    else:
        note = f"In network: you pay your {benefit.benefit_name.lower()} copay."
    return {"policy_number": pol.policy_number, "plan": plan.plan_name, "member_id": member_id,
            "policy_party_id": pp.policy_party_id, "benefit_code": benefit_code,
            "benefit": benefit.benefit_name if benefit is not None else None, "covered": covered,
            "in_network": in_network, "consult_fee": fee, "copay": copay, "member_pays": pays,
            "insurance_saves": fee - pays, "note": note}


def coverage_result(cover: dict) -> str:
    """How the visit's ods.visit_coverage row is marked: ELIGIBLE when covered and in network,
    NEEDS_REVIEW when covered but out of network, NOT_ELIGIBLE when the plan lacks the benefit."""
    if cover["covered"]:
        return "ELIGIBLE" if cover["in_network"] else "NEEDS_REVIEW"
    return "NOT_ELIGIBLE"


def saved_insurance(s: Session, party_id: int) -> list[dict]:
    """The member's active CareBridge policies on which they are a covered member (their insurance cards)."""
    return s.execute("""
        SELECT p.policy_number, pl.plan_name, pp.party_id AS member_id
        FROM ods.policy_party pp
        JOIN ods.insurance_policy p ON p.policy_id = pp.policy_id
        JOIN ods.insurance_plan pl ON pl.plan_id = p.plan_id
        WHERE pp.party_id = $1 AND pp.party_role = 'COVERED_MEMBER' AND p.status = 'ACTIVE'
          AND (pp.role_end_date IS NULL OR pp.role_end_date > current_date)
          AND (p.end_date IS NULL OR p.end_date > current_date)
        ORDER BY p.effective_date DESC""", [party_id])


def book_visit(s: Session, req: dict) -> dict:
    """UC-B2: book an open slot, optionally paid through the member's insurance (see check_coverage).

    With insurance, the visit gets its PRIMARY ods.visit_coverage row (the row a claim references)
    and an ods.appointment_insurance row with the price the member was shown. The coverage is
    checked before anything is written, and the database checks it again (sql/12)."""
    pid, patient = _int(req.get("provider_party_id"), "doctor"), _int(req.get("patient_party_id"), "patient")
    start = req.get("slot_start")
    if not start:
        raise UseCaseError("choose a time for the visit first", 422)
    insurance = req.get("insurance")
    if insurance is not None and not isinstance(insurance, dict):
        raise UseCaseError("insurance must give a policy_number and a member_id", 422)
    slot = _slot(s, pid, start)
    if slot["slot_status"] != "OPEN":
        raise UseCaseError("that slot was just taken - please pick another", 409)
    vtype = req.get("visit_type") or "CONSULTATION"
    if vtype not in VISIT_TYPES:
        raise UseCaseError("unknown visit type", 422)
    cover = None
    if insurance:
        cover = check_coverage(s, {**insurance, "provider_party_id": pid, "slot_start": start,
                                   "patient_party_id": patient})
    num = _next_number(s, "W-", "ods.appointment", "appointment_number")
    a = s.add(Appointment(appointment_number=num, provider_party_id=pid, slot_start_time=start,
                          patient_party_id=patient,
                          visit_reason=(req.get("reason") or VISIT_TYPES[vtype]).strip()[:200],
                          visit_type=vtype, rescheduled_from=req.get("rescheduled_from"), status="BOOKED",
                          meeting_link=f"https://meet.carebridge.example/{num}" if slot["visit_mode"] == "ONLINE" else None))
    try:
        s.flush()                                    # uq_slot_one_active_booking stops double booking
    except DatabaseError as e:
        if e.sqlstate == "23505":
            raise UseCaseError("that slot was just taken - please pick another", 409)
        raise
    if cover:
        # Flushed in order: the price row's foreign key points at the coverage row.
        s.add(VisitCoverage(appointment_number=num, policy_party_id=cover["policy_party_id"],
                            patient_party_id=patient, coverage_result=coverage_result(cover),
                            priority="PRIMARY"))
        s.flush()
        s.add(AppointmentInsurance(appointment_number=num, policy_party_id=cover["policy_party_id"],
                                   benefit_code=cover["benefit_code"], in_network=cover["in_network"],
                                   consult_fee=cover["consult_fee"], member_pays=cover["member_pays"]))
        s.flush()
    return {"appointment": a.to_dict(), "insurance": cover}


def reschedule_visit(s: Session, number: str, party_id: int, new_start: str) -> dict:
    """Move a booked visit to another open slot of the same doctor: the new booking points to the old
    one (rescheduled_from) and the old one is cancelled, in one transaction."""
    old = s.get(Appointment, number)
    if old is None or old.patient_party_id != party_id:
        raise UseCaseError("unknown appointment", 404)
    if old.status != "BOOKED":
        raise UseCaseError(f"appointment is {old.status}; only booked visits can be rescheduled", 409)
    if old.checked_in_at is not None:
        raise UseCaseError("you are already checked in for this visit", 409)
    insurance = None                             # a visit paid by insurance stays paid by the same policy
    ins = s.get(AppointmentInsurance, number)
    if ins is not None:
        pn = s.execute("""SELECT p.policy_number FROM ods.policy_party pp
                          JOIN ods.insurance_policy p ON p.policy_id = pp.policy_id
                          WHERE pp.policy_party_id = $1""", [ins.policy_party_id])[0]["policy_number"]
        insurance = {"policy_number": pn, "member_id": party_id}
    old.status = "CANCELLED"
    s.flush()                                    # frees the old slot before the new booking
    new = book_visit(s, {"provider_party_id": old.provider_party_id, "slot_start": new_start,
                         "patient_party_id": party_id, "reason": old.visit_reason, "insurance": insurance,
                         "visit_type": old.visit_type, "rescheduled_from": old.appointment_number})
    return {"cancelled": number, **new}


def open_slots(s: Session, provider_party_id: int, days: int = 14) -> list[dict]:
    return s.execute("""
        SELECT v.start_time, v.visit_mode, f.facility_name
        FROM ods.v_slot_status v LEFT JOIN ods.facility f ON f.facility_id = v.facility_id
        WHERE v.provider_party_id = $1 AND v.slot_status = 'OPEN'
          AND v.start_time > now() AND v.start_time < now() + make_interval(days => $2)
        ORDER BY v.start_time LIMIT 60""", [provider_party_id, days])


def cancel_visit(s: Session, number: str, party_id: int) -> dict:
    a = s.get(Appointment, number)
    if a is None or a.patient_party_id != party_id:
        raise UseCaseError("unknown appointment", 404)
    if a.status != "BOOKED":
        raise UseCaseError(f"appointment is {a.status}", 409)
    if a.checked_in_at is not None:
        raise UseCaseError("you are already checked in for this visit", 409)
    a.status = "CANCELLED"
    return {"appointment": a.to_dict()}


# ------------------------------------------------------------------------------- UC-M member account
def member_account(s: Session, party_id: int) -> dict:
    me = s.get(Person, party_id)
    if me is None:
        raise UseCaseError("unknown member", 404)
    roles = s.query(PolicyParty).filter_by(party_id=party_id).options(selectin("policy")).all()
    pols = {r.policy_id: r.policy for r in roles}
    s.query(Plan).where("plan_id = ANY($1)", [p.plan_id for p in pols.values()]).all()   # one query for all plans
    visits = s.query(Appointment).filter_by(patient_party_id=party_id).order_by("slot_start_time DESC") \
        .options(selectin("provider"), selectin("claims"), selectin("insurance")).all()
    quotes = s.query(Quote).filter_by(prospect_party_id=party_id).order_by("created_at DESC").options(selectin("plan")).all()
    consent = s.query(Consent).filter_by(patient_party_id=party_id).order_by("granted_at").all()
    factors = s.execute("""
        SELECT f.factor_code, r.factor_name, f.observed_on, f.source, f.value_numeric, f.value_text, r.unit,
               d.storage_uri, e.span_start, e.span_end, e.confidence
        FROM ods.patient_risk_factor f JOIN ref.risk_factor r USING (factor_code)
        LEFT JOIN lake.document d ON d.document_id = f.document_id
        LEFT JOIN lake.document_entity e ON e.document_id = f.document_id AND e.code = f.factor_code
        WHERE f.patient_party_id = $1 ORDER BY f.observed_on DESC, f.factor_code""", [party_id])
    score = s.execute("""SELECT v.*, r.model_name FROM insight.v_latest_risk v
                         JOIN insight.model_registry r USING (model_id)
                         WHERE v.patient_party_id = $1""", [party_id])
    activity = s.execute("SELECT * FROM ods.v_member_activity WHERE party_id = $1 ORDER BY at DESC LIMIT 40", [party_id])
    return {
        "person": {**me.to_dict(), "age": age_on(_date(me.date_of_birth), dt.date.today())},
        "policies": [{**p.to_dict(), "plan": p.plan.plan_name,
                      "roles": sorted(r.party_role for r in roles if r.policy_id == pid)} for pid, p in pols.items()],
        "visits": [{**v.to_dict(), "doctor": v.provider.full_name if v.provider else None,
                    "visit_type_label": VISIT_TYPES.get(v.visit_type, v.visit_type),
                    "claims": [c.to_dict() for c in v.claims],
                    "insurance": _visit_insurance(v.insurance, roles, pols)} for v in visits],
        "quotes": [{**q.to_dict(), "plan": q.plan.plan_name} for q in quotes],
        "consents": [c.to_dict() for c in consent],
        "health_data": factors, "risk": score, "activity": activity}


def _visit_insurance(ins, roles, pols) -> dict | None:
    if ins is None:
        return None
    pol_id = next((r.policy_id for r in roles if r.policy_party_id == ins.policy_party_id), None)
    return {**ins.to_dict(), "policy_number": pols[pol_id].policy_number if pol_id in pols else None}


def revoke_consent(s: Session, party_id: int, kind: str = "ANALYTICS") -> dict:
    rows = s.query(Consent).filter_by(patient_party_id=party_id, consent_type=kind, revoked_at=None).all()
    if not rows:
        raise UseCaseError("no active consent of that type", 409)
    for c in rows:
        c.revoked_at = dt.datetime.now().astimezone()
    s.flush()
    # the member's scores are withdrawn with the consent (the trigger already blocks new ones)
    n = s.cx.execute("DELETE FROM insight.patient_risk_score WHERE patient_party_id = $1", [party_id])
    return {"revoked": kind, "scores_deleted": n}


def grant_consent(s: Session, party_id: int, kind: str = "ANALYTICS") -> dict:
    s.add(Consent(patient_party_id=party_id, consent_type=kind, granted_at=dt.datetime.now().astimezone()))
    return {"granted": kind}


# ------------------------------------------------------------------------------- dashboards
def claims_dashboard(s: Session) -> dict:
    rows = s.execute("""SELECT to_char(m.claim_month, 'YYYY-MM') AS month, p.plan_name, m.status,
                               m.claims::int, m.billed_amount, m.approved_amount
                        FROM ods.mv_claim_month m JOIN ods.insurance_plan p USING (plan_id)
                        ORDER BY 1, 2, 3""")
    return {"rows": rows}


def insights(s: Session) -> dict:
    segs = s.execute("""
        SELECT p.model_id, p.segment_no, p.segment_label, p.counties, p.population_m, p.mean_profile,
               count(DISTINCT pa.party_id)::int AS members
        FROM insight.county_segment_profile p
        JOIN insight.model_registry r ON r.model_id = p.model_id AND r.status = 'APPROVED'
        LEFT JOIN insight.county_segment cs ON cs.model_id = p.model_id AND cs.segment_no = p.segment_no
        LEFT JOIN ods.postal_address a ON a.county_fips = cs.county_fips
        LEFT JOIN ods.party_address pa ON pa.address_id = a.address_id AND pa.end_date IS NULL
        GROUP BY p.model_id, p.segment_no, p.segment_label, p.counties, p.population_m, p.mean_profile
        ORDER BY p.segment_no""")
    bands = s.execute("""SELECT v.model_id, v.risk_band, count(*)::int AS n, round(avg(v.risk_score), 3) AS avg_score
                         FROM insight.v_latest_risk v
                         JOIN insight.model_registry r ON r.model_id = v.model_id AND r.status = 'APPROVED'
                         GROUP BY 1, 2 ORDER BY 1, 2""")
    outreach = s.execute("""
        SELECT v.patient_party_id, pe.first_name || ' ' || pe.last_name AS name, v.risk_score, v.model_id, v.scored_at,
               v.top_factors -> 'inputs_observed' AS inputs
        FROM insight.v_latest_risk v JOIN ods.person pe ON pe.party_id = v.patient_party_id
        JOIN insight.model_registry r ON r.model_id = v.model_id AND r.status = 'APPROVED'
        JOIN ods.data_use_consent c ON c.patient_party_id = v.patient_party_id AND c.consent_type = 'ANALYTICS'
             AND c.revoked_at IS NULL
        WHERE v.risk_band = 'HIGH' ORDER BY v.risk_score DESC LIMIT 15""")
    return {"segments": segs, "risk_bands": bands, "outreach": outreach}


def pipeline_overview(s: Session) -> dict:
    runs = s.execute("""SELECT run_id, trigger, started_at, finished_at, status, summary, steps
                        FROM insight.pipeline_run ORDER BY run_id DESC LIMIT 12""")
    models = s.execute("""
        SELECT r.model_id, r.model_name, r.model_task, r.algorithm, r.status, r.approved_at,
               ap.first_name || ' ' || ap.last_name AS approved_by, r.fairness_report_uri,
               i.model_family, i.version_no, i.trained_at, i.training_rows, i.features, i.metrics,
               i.replaces_model_id, i.trained_by_run, i.approval_note,
               (SELECT count(*) FROM insight.patient_risk_score s WHERE s.model_id = r.model_id)::int AS scores
        FROM insight.model_registry r LEFT JOIN insight.model_version_info i USING (model_id)
        LEFT JOIN ods.person ap ON ap.party_id = r.approved_by_party_id
        ORDER BY i.trained_at DESC NULLS LAST, r.model_id""")
    for m in models:
        if m["metrics"]:
            m["metrics"].pop("feature_deciles", None)
    assets = s.execute("""
        SELECT a.source_id, a.zone, count(*)::int AS files, sum(a.row_count)::bigint AS rows,
               max(a.ingested_at) AS last_ingested,
               count(*) FILTER (WHERE a.quality_status = 'QUARANTINED')::int AS quarantined
        FROM lake.data_asset a WHERE a.storage_uri LIKE 's3://%' AND a.sha256 IS NOT NULL OR a.source_id = 'CAREBRIDGE_APP'
        GROUP BY 1, 2 ORDER BY 1, 2""")
    docs = s.execute("""SELECT count(*)::int AS notes,
                               (SELECT count(*) FROM lake.document_entity)::int AS entities,
                               (SELECT count(*) FROM ods.patient_risk_factor WHERE source = 'NLP_EXTRACTED')::int AS factors
                        FROM lake.document WHERE document_type = 'VISIT_NOTE'""")[0]
    return {"runs": runs, "models": models, "assets": assets, "documents": docs}


# ------------------------------------------------------------------------------- UC-A sign-in
def sign_in(s: Session, username: str, password: str) -> dict:
    """Check the password against its bcrypt hash inside PostgreSQL (pgcrypto); log the attempt."""
    username = (username or "").strip().lower()
    row = s.execute("""SELECT u.username, u.role, u.party_id, u.facility_id,
                              p.first_name || ' ' || p.last_name AS name,
                              u.password_hash = crypt($2, u.password_hash) AS ok
                       FROM ods.app_user u JOIN ods.person p ON p.party_id = u.party_id
                       WHERE u.username = $1 AND u.active""", [username, password or ""])
    if not row:
        raise UseCaseError("wrong username or password", 401)
    u = row[0]
    s.execute("INSERT INTO ods.app_login (username, succeeded) VALUES ($1, $2) RETURNING 1", [username, u["ok"]])
    if not u["ok"]:
        s.commit()                              # keep the failed attempt in the log
        raise UseCaseError("wrong username or password", 401)
    acct = s.get(AppUser, username)
    acct.last_login_at = dt.datetime.now().astimezone()
    return {k: u[k] for k in ("username", "role", "party_id", "facility_id", "name")}


def users(s: Session) -> list[dict]:
    return s.execute("""
        SELECT u.username, u.role, u.party_id, p.first_name || ' ' || p.last_name AS name, f.facility_name,
               u.last_login_at, (SELECT count(*) FROM ods.app_login l WHERE l.username = u.username)::int AS logins
        FROM ods.app_user u JOIN ods.person p ON p.party_id = u.party_id
        LEFT JOIN ods.facility f ON f.facility_id = u.facility_id ORDER BY u.role, u.username""")


# ------------------------------------------------------------------------------- UC-C hospitals, clinics, profiles
def find_facilities(s: Session, q: str | None, kind: str | None, county: str | None, specialty: str | None) -> list[dict]:
    return s.execute("""
        SELECT f.facility_id, f.facility_name, o.org_name, o.org_type, a.city, a.county_fips, f.phone,
               count(DISTINCT pf.provider_party_id)::int AS doctors,
               array_agg(DISTINCT sp.specialty_name ORDER BY sp.specialty_name) AS specialties,
               bool_or(fn.insurer_party_id IS NOT NULL) AS in_network
        FROM ods.facility f
        JOIN ods.organization o ON o.party_id = f.org_party_id
        JOIN ods.postal_address a ON a.address_id = f.address_id
        LEFT JOIN ods.provider_facility pf ON pf.facility_id = f.facility_id
        LEFT JOIN ods.provider_specialty ps ON ps.provider_party_id = pf.provider_party_id AND ps.is_primary
        LEFT JOIN ref.specialty sp ON sp.specialty_code = ps.specialty_code
        LEFT JOIN ods.facility_network fn ON fn.facility_id = f.facility_id AND fn.network_status = 'IN_NETWORK'
             AND fn.insurer_party_id = 1
        WHERE ($1::text IS NULL OR f.facility_name ILIKE '%' || $1 || '%' OR o.org_name ILIKE '%' || $1 || '%')
          AND ($2::text IS NULL OR o.org_type = $2) AND ($3::text IS NULL OR a.county_fips = $3)
          AND ($4::text IS NULL OR EXISTS (SELECT 1 FROM ods.provider_facility pf2
                 JOIN ods.provider_specialty ps2 ON ps2.provider_party_id = pf2.provider_party_id
                 WHERE pf2.facility_id = f.facility_id AND ps2.specialty_code = $4))
        GROUP BY f.facility_id, f.facility_name, o.org_name, o.org_type, a.city, a.county_fips, f.phone
        ORDER BY f.facility_name LIMIT 50""", [q or None, kind or None, county or None, specialty or None])


def facility_profile(s: Session, facility_id: int) -> dict:
    f = s.execute("""
        SELECT f.facility_id, f.facility_name, f.phone, o.org_name, o.org_type,
               a.line1, a.city, a.state_code, a.postal_code, a.county_fips
        FROM ods.facility f JOIN ods.organization o ON o.party_id = f.org_party_id
        JOIN ods.postal_address a ON a.address_id = f.address_id WHERE f.facility_id = $1""", [facility_id])
    if not f:
        raise UseCaseError("unknown facility", 404)
    docs = s.execute("""
        SELECT d.provider_party_id, d.first_name, d.last_name, sp.specialty_name, d.consult_fee, d.in_person, d.online,
               (SELECT count(*) FROM ods.v_slot_status v WHERE v.provider_party_id = d.provider_party_id
                  AND v.slot_status = 'OPEN' AND v.start_time BETWEEN now() AND now() + interval '14 days')::int AS open_slots
        FROM ods.mv_provider_directory d JOIN ref.specialty sp USING (specialty_code)
        WHERE d.facility_id = $1 AND d.is_primary ORDER BY sp.specialty_name, d.last_name""", [facility_id])
    nets = s.execute("""SELECT o.org_name, fn.network_status, fn.start_date FROM ods.facility_network fn
                        JOIN ods.organization o ON o.party_id = fn.insurer_party_id
                        WHERE fn.facility_id = $1 ORDER BY 1""", [facility_id])
    return {"facility": f[0], "doctors": docs, "networks": nets}


def provider_profile(s: Session, party_id: int) -> dict:
    p = s.execute("""
        SELECT pe.party_id, pe.first_name, pe.last_name, pr.npi, pr.practice_start_year, pr.verification_status,
               date_part('year', current_date)::int - pr.practice_start_year AS years_in_practice
        FROM ods.provider pr JOIN ods.person pe USING (party_id) WHERE pr.party_id = $1""", [party_id])
    if not p:
        raise UseCaseError("unknown doctor", 404)
    return {"provider": p[0],
            "specialties": s.execute("""SELECT sp.specialty_name, ps.is_primary FROM ods.provider_specialty ps
                                        JOIN ref.specialty sp USING (specialty_code)
                                        WHERE ps.provider_party_id = $1 ORDER BY ps.is_primary DESC""", [party_id]),
            "facilities": s.execute("""SELECT f.facility_id, f.facility_name, a.city, pf.consult_fee, pf.in_person, pf.online
                                       FROM ods.provider_facility pf JOIN ods.facility f USING (facility_id)
                                       JOIN ods.postal_address a ON a.address_id = f.address_id
                                       WHERE pf.provider_party_id = $1 ORDER BY f.facility_name""", [party_id]),
            "visits_completed": s.execute("""SELECT count(*)::int AS n FROM ods.appointment
                                             WHERE provider_party_id = $1 AND status = 'COMPLETED'""", [party_id])[0]["n"],
            "slots": open_slots(s, party_id, 14)}


# ------------------------------------------------------------------------------- UC-D role dashboards
def doctor_dashboard(s: Session, party_id: int) -> dict:
    sched = s.execute("""
        SELECT a.appointment_number, a.slot_start_time, a.status, a.visit_type, a.visit_reason, a.meeting_link,
               a.rescheduled_from, a.patient_party_id, p.first_name || ' ' || p.last_name AS patient,
               date_part('year', age(p.date_of_birth))::int AS age
        FROM ods.appointment a JOIN ods.person p ON p.party_id = a.patient_party_id
        WHERE a.provider_party_id = $1 AND a.slot_start_time >= current_date - 7
          AND a.slot_start_time < current_date + 21
        ORDER BY a.slot_start_time""", [party_id])
    stats = s.execute("""SELECT status, count(*)::int AS n FROM ods.appointment WHERE provider_party_id = $1
                         GROUP BY 1 ORDER BY 1""", [party_id])
    return {"profile": provider_profile(s, party_id)["provider"], "schedule": sched, "stats": stats}


def set_visit_outcome(s: Session, number: str, doctor_party_id: int, outcome: str) -> dict:
    if outcome not in ("COMPLETED", "NO_SHOW"):
        raise UseCaseError("outcome must be COMPLETED or NO_SHOW")
    a = s.get(Appointment, number)
    if a is None or a.provider_party_id != doctor_party_id:
        raise UseCaseError("not your appointment", 403)
    if a.status != "BOOKED":
        raise UseCaseError(f"appointment is already {a.status}", 409)
    start = a.slot_start_time if isinstance(a.slot_start_time, dt.datetime) else dt.datetime.fromisoformat(str(a.slot_start_time))
    if start > dt.datetime.now().astimezone():
        raise UseCaseError("a visit can be closed only after it has started", 409)
    if outcome == "NO_SHOW" and a.checked_in_at is not None:
        raise UseCaseError("the patient was checked in, so the visit cannot be marked as missed", 409)
    a.status = outcome
    return {"appointment": a.to_dict()}


def clinic_dashboard(s: Session, facility_id: int) -> dict:
    prof = facility_profile(s, facility_id)
    today = s.execute("""
        SELECT a.appointment_number, a.slot_start_time, a.status, a.visit_type, a.checked_in_at,
               d.first_name || ' ' || d.last_name AS doctor, p.first_name || ' ' || p.last_name AS patient
        FROM ods.appointment a JOIN ods.appointment_slot sl
             ON sl.provider_party_id = a.provider_party_id AND sl.start_time = a.slot_start_time
        JOIN ods.person d ON d.party_id = a.provider_party_id JOIN ods.person p ON p.party_id = a.patient_party_id
        WHERE sl.facility_id = $1 AND a.status = 'BOOKED' AND a.slot_start_time >= current_date
          AND a.slot_start_time < current_date + 14
        ORDER BY a.slot_start_time LIMIT 80""", [facility_id])
    util = s.execute("""
        SELECT d.first_name || ' ' || d.last_name AS doctor, v.provider_party_id,
               count(*) FILTER (WHERE v.slot_status = 'OPEN')::int AS open,
               count(*) FILTER (WHERE v.slot_status = 'BOOKED')::int AS booked,
               count(*) FILTER (WHERE v.slot_status = 'BLOCKED')::int AS blocked
        FROM ods.v_slot_status v JOIN ods.person d ON d.party_id = v.provider_party_id
        WHERE v.facility_id = $1 AND v.start_time >= current_date AND v.start_time < current_date + 14
        GROUP BY 1, 2 ORDER BY 1""", [facility_id])
    return {**prof, "upcoming": today, "utilisation": util}


def check_in(s: Session, facility_id: int, number: str) -> dict:
    """The front desk records that the patient has arrived: only for a booked visit at this facility,
    on the day of the visit, and only once. The time stamp is ods.appointment.checked_in_at (sql/15)."""
    a = s.get(Appointment, number)
    if a is None or not s.execute("""SELECT 1 FROM ods.appointment_slot
                                      WHERE provider_party_id = $1 AND start_time = $2 AND facility_id = $3""",
                                  [a.provider_party_id, a.slot_start_time, facility_id]):
        raise UseCaseError("unknown appointment at your facility", 404)
    if a.status != "BOOKED":
        raise UseCaseError(f"appointment is {a.status}", 409)
    if a.checked_in_at is not None:
        raise UseCaseError("the patient is already checked in", 409)
    start = a.slot_start_time if isinstance(a.slot_start_time, dt.datetime) else dt.datetime.fromisoformat(str(a.slot_start_time))
    if start.astimezone().date() != dt.date.today():
        raise UseCaseError("a patient can be checked in only on the day of the visit", 409)
    a.checked_in_at = dt.datetime.now().astimezone()
    return {"appointment": a.to_dict()}


def add_slot(s: Session, facility_id: int, req: dict) -> dict:
    pid = int(req["provider_party_id"])
    if not s.execute("SELECT 1 FROM ods.provider_facility WHERE provider_party_id = $1 AND facility_id = $2",
                     [pid, facility_id]):
        raise UseCaseError("that doctor does not work at your facility", 403)
    start = dt.datetime.fromisoformat(req["start"]).astimezone()
    if start <= dt.datetime.now().astimezone():
        raise UseCaseError("slots must be in the future")
    sl = s.add(Slot(provider_party_id=pid, start_time=start, end_time=start + dt.timedelta(minutes=int(req.get("minutes", 30))),
                    visit_mode="IN_PERSON", facility_id=facility_id, availability="OPEN"))
    s.flush()
    return {"slot": sl.to_dict()}


def block_slot(s: Session, facility_id: int, req: dict) -> dict:
    sl = s.get(Slot, (int(req["provider_party_id"]), dt.datetime.fromisoformat(req["start"]).astimezone()))
    if sl is None or sl.facility_id != facility_id:
        raise UseCaseError("unknown slot at your facility", 404)
    if s.execute("""SELECT 1 FROM ods.appointment WHERE provider_party_id = $1 AND slot_start_time = $2
                    AND status = 'BOOKED'""", [sl.provider_party_id, sl.start_time]):
        raise UseCaseError("the slot is booked: ask the patient to reschedule first", 409)
    sl.availability = "BLOCKED"
    return {"slot": sl.to_dict()}


def billing_queue(s: Session) -> dict:
    queue = s.execute("""
        SELECT c.claim_number, c.submitted_at, c.appointment_number, v.billed_amount, v.line_count,
               pe.first_name || ' ' || pe.last_name AS member, pl.plan_name, a.visit_type,
               d.first_name || ' ' || d.last_name AS doctor
        FROM ods.claim c JOIN ods.v_claim_summary v USING (claim_number)
        JOIN ods.policy_party pp ON pp.policy_party_id = c.policy_party_id
        JOIN ods.person pe ON pe.party_id = pp.party_id
        JOIN ods.insurance_policy ip ON ip.policy_id = pp.policy_id JOIN ods.insurance_plan pl ON pl.plan_id = ip.plan_id
        JOIN ods.appointment a ON a.appointment_number = c.appointment_number
        JOIN ods.person d ON d.party_id = a.provider_party_id
        WHERE c.status = 'SUBMITTED' ORDER BY c.submitted_at LIMIT 25""")
    counts = s.execute("SELECT status, count(*)::int AS n FROM ods.claim GROUP BY 1 ORDER BY 1")
    recent = s.execute("""SELECT c.claim_number, c.status, c.approved_amount, c.decided_at FROM ods.claim c
                          WHERE c.decided_at IS NOT NULL ORDER BY c.decided_at DESC LIMIT 8""")
    return {"queue": queue, "counts": counts, "recent": recent}


def decide_claim(s: Session, number: str, decision: str, amount=None) -> dict:
    c = s.get(Claim, number)
    if c is None:
        raise UseCaseError("unknown claim", 404)
    if c.status != "SUBMITTED":
        raise UseCaseError(f"claim is {c.status}; only SUBMITTED claims are decided here", 409)
    billed = s.execute("SELECT billed_amount FROM ods.v_claim_summary WHERE claim_number = $1", [number])[0]["billed_amount"]
    if decision == "APPROVED":
        amt = billed
    elif decision == "PARTLY_APPROVED":
        amt = money(amount or 0)
        if not (0 < amt < billed):
            raise UseCaseError(f"a partial approval must be between 0 and the billed {billed}")
    elif decision == "DENIED":
        amt = Decimal("0")
    else:
        raise UseCaseError("decision must be APPROVED, PARTLY_APPROVED or DENIED")
    c.status, c.approved_amount, c.decided_at = decision, amt, dt.datetime.now().astimezone()
    return {"claim": c.to_dict(), "billed": billed}
