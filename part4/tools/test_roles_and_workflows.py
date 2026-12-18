#!/usr/bin/env python3
"""Tests for sign-in and roles, rescheduling, the hospital and clinic search, the profile pages,
the role dashboards (sql/14) and the visit rules and check-in (sql/15).

Runs against the database in CAREBRIDGE_DSN, as the app does. Use-case cases run in their own
transaction that is rolled back, so the database is left unchanged. The HTTP cases call the real
Flask routes with a test client; they write nothing except what a sign-in itself records
(ods.app_login, last_login_at). The demo password is read from part4/README.md.
Usage: python3 tools/test_roles_and_workflows.py      (exit code 1 if any case fails)
"""
import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import services as uc  # noqa: E402
from app.server import app  # noqa: E402
from carebridge.cbdb import Database, DatabaseError  # noqa: E402
from carebridge.cborm import Session  # noqa: E402

MEMBER = 200124                  # the demo member (test data), account "elena"
PASSWORD = re.search(r"Demo accounts \(synthetic people\), password `([^`]+)`", (ROOT / "README.md").read_text()).group(1)
ACCOUNTS = {"elena": "PATIENT", "dr.ito": "DOCTOR", "clinic": "CLINIC_STAFF", "billing": "BILLING_STAFF", "admin": "ADMIN"}
db = Database()
results = []


def record(name, fn, *args):
    try:
        note = fn(*args)
        results.append(("SKIP" if note else "PASS", name, note or ""))
    except AssertionError as e:
        results.append(("FAIL", name, str(e) or "assertion failed"))
    except Exception as e:      # noqa: BLE001 - an unexpected error is a failed case too
        results.append(("FAIL", name, f"{type(e).__name__}: {e}"))


def case(name):
    """Run the decorated function in a fresh session and always roll back."""
    def run(fn):
        s = Session(db)
        try:
            record(name, fn, s)
        finally:
            if s.open:
                s.rollback()
        return fn
    return run


def http(name):
    def run(fn):
        record(name, fn)
        return fn
    return run


def refused(status, fn, *a, **kw):
    try:
        fn(*a, **kw)
    except uc.UseCaseError as e:
        assert e.status == status, f"expected {status}, got {e.status}: {e}"
        return str(e)
    raise AssertionError(f"expected a refusal with status {status}, but the call was accepted")


def db_refused(s, sql, params=()):
    """The statement, or the deferred check it triggers, must be rejected by PostgreSQL."""
    s.cx.execute("SAVEPOINT t")
    try:
        s.cx.execute(sql, list(params))
        s.cx.execute("SET CONSTRAINTS ALL IMMEDIATE")
    except DatabaseError as e:
        s.cx.execute("ROLLBACK TO SAVEPOINT t")
        return e.sqlstate
    raise AssertionError("the database accepted a row that breaks a rule")


def account(s, username):
    return s.execute("SELECT username, role, party_id, facility_id FROM ods.app_user WHERE username = $1", [username])[0]


def a_doctor_with_two_open_times(s):
    for row in s.execute("""SELECT provider_party_id FROM ods.v_slot_status
                            WHERE slot_status = 'OPEN' AND start_time > now() + interval '1 day'
                            GROUP BY 1 HAVING count(*) >= 2 ORDER BY 1 LIMIT 1"""):
        slots = [x["start_time"] for x in uc.open_slots(s, row["provider_party_id"], 60) if x["start_time"] > dt.datetime.now().astimezone() + dt.timedelta(days=1)]
        return row["provider_party_id"], slots[0], slots[1]
    raise AssertionError("no doctor with two open future times; rebuild the database")


def book(s, doctor, start, insured=False):
    req = {"provider_party_id": doctor, "slot_start": start.isoformat(), "patient_party_id": MEMBER, "reason": "Test visit"}
    if insured:
        card = uc.saved_insurance(s, MEMBER)[0]
        req["insurance"] = {"policy_number": card["policy_number"], "member_id": str(card["member_id"])}
    return uc.book_visit(s, req)["appointment"]["appointment_number"]


def visit(s, number):
    return s.execute("SELECT status, rescheduled_from, checked_in_at, visit_type FROM ods.appointment WHERE appointment_number = $1", [number])[0]


# ---------------------------------------------------------------- rescheduling (sql/14 [B3], sql/15 [C1] [C2])
@case("reschedule: old visit cancelled, new visit booked and linked; the database accepts it at commit")
def _(s):
    doctor, t1, t2 = a_doctor_with_two_open_times(s)
    old = book(s, doctor, t1)
    r = uc.reschedule_visit(s, old, MEMBER, t2.isoformat())
    new = r["appointment"]["appointment_number"]
    assert r["cancelled"] == old and visit(s, old)["status"] == "CANCELLED"
    assert visit(s, new)["status"] == "BOOKED" and visit(s, new)["rescheduled_from"] == old
    s.cx.execute("SET CONSTRAINTS ALL IMMEDIATE")          # trg_appt_reschedule passes


@case("reschedule: an insured visit stays insured; someone else's or a cancelled visit is refused")
def _(s):
    doctor, t1, t2 = a_doctor_with_two_open_times(s)
    old = book(s, doctor, t1, insured=True)
    refused(404, uc.reschedule_visit, s, old, MEMBER + 1, t2.isoformat())
    new = uc.reschedule_visit(s, old, MEMBER, t2.isoformat())["appointment"]["appointment_number"]
    assert s.execute("SELECT 1 FROM ods.appointment_insurance WHERE appointment_number = $1", [new])
    refused(409, uc.reschedule_visit, s, old, MEMBER, t1.isoformat())          # the old visit is cancelled now


@case("database rules: a visit replaces only a cancelled visit of the same patient, once, never itself")
def _(s):
    doctor, t1, t2 = a_doctor_with_two_open_times(s)
    old = book(s, doctor, t1)
    s.flush()
    ins = """INSERT INTO ods.appointment (appointment_number, provider_party_id, slot_start_time, patient_party_id, status, rescheduled_from)
             VALUES ($1, $2, $3, $4, 'BOOKED', $5)"""
    assert db_refused(s, ins, ["T-NEW1", doctor, t2, MEMBER, old]) == "P0001"                 # old visit still BOOKED
    s.cx.execute("UPDATE ods.appointment SET status = 'CANCELLED' WHERE appointment_number = $1", [old])
    other = s.execute("SELECT party_id FROM ods.patient WHERE party_id <> $1 LIMIT 1", [MEMBER])[0]["party_id"]
    assert db_refused(s, ins, ["T-NEW2", doctor, t2, other, old]) == "P0001"                  # different patient
    assert db_refused(s, "UPDATE ods.appointment SET rescheduled_from = appointment_number WHERE appointment_number = $1", [old]) == "23514"
    s.cx.execute(ins, ["T-NEW3", doctor, t2, MEMBER, old])                                    # the valid replacement
    s.cx.execute("SET CONSTRAINTS ALL IMMEDIATE")
    s.cx.execute("UPDATE ods.appointment SET status = 'CANCELLED' WHERE appointment_number = 'T-NEW3'")
    assert db_refused(s, ins, ["T-NEW4", doctor, t2, MEMBER, old]) == "23505"                 # replaced only once


# ---------------------------------------------------------------- hospitals, clinics, profiles
@case("hospitals and clinics: search by county, name and type; profile lists the doctors")
def _(s):
    everything = uc.find_facilities(s, None, None, None, None)
    assert everything and all(f["doctors"] is not None for f in everything)
    county = everything[0]["county_fips"]
    some = uc.find_facilities(s, None, None, county, None)
    assert some and all(f["county_fips"] == county for f in some)
    word = everything[0]["facility_name"].split()[0]
    assert all(word.lower() in (f["facility_name"] + " " + f["org_name"]).lower() for f in uc.find_facilities(s, word, None, None, None))
    assert all(f["org_type"] == "CLINIC" for f in uc.find_facilities(s, None, "CLINIC", None, None))
    with_doctors = next(f for f in everything if f["doctors"] > 0)
    p = uc.facility_profile(s, with_doctors["facility_id"])
    assert p["facility"]["facility_name"] == with_doctors["facility_name"] and p["doctors"]
    refused(404, uc.facility_profile, s, 987654321)


@case("doctor profile: specialties, places with fees, open times in the future only")
def _(s):
    doctor = account(s, "dr.ito")["party_id"]
    p = uc.provider_profile(s, doctor)
    assert p["provider"]["last_name"] and p["specialties"] and p["facilities"]
    assert all(x["consult_fee"] is not None for x in p["facilities"])
    assert all(x["start_time"] > dt.datetime.now().astimezone() for x in p["slots"])
    refused(404, uc.provider_profile, s, MEMBER)                                   # a patient is not a doctor


# ---------------------------------------------------------------- accounts
@case("accounts: five demo accounts, one per role; only bcrypt hashes are stored")
def _(s):
    rows = {u["username"]: u["role"] for u in uc.users(s)}
    assert all(rows.get(name) == role for name, role in ACCOUNTS.items()), rows
    assert not s.execute("SELECT 1 FROM ods.app_user WHERE password_hash !~ '^[$]2[aby][$]'")
    assert PASSWORD not in "".join(r["password_hash"] for r in s.execute("SELECT password_hash FROM ods.app_user"))


@case("database rules: the role must fit the person, and clinic staff need a facility")
def _(s):
    ins = "INSERT INTO ods.app_user (username, password_hash, role, party_id, facility_id) VALUES ($1, 'x', $2, $3, $4)"
    doctor = account(s, "dr.ito")["party_id"]
    assert db_refused(s, ins, ["t.patient", "PATIENT", doctor, None]) in ("P0001", "23503")   # a provider who is no patient
    assert db_refused(s, ins, ["t.doctor", "DOCTOR", MEMBER, None]) == "P0001"                # not a provider
    assert db_refused(s, ins, ["t.desk", "CLINIC_STAFF", MEMBER, None]) == "23514"            # no facility
    assert db_refused(s, ins, ["elena", "ADMIN", MEMBER, None]) == "23505"                    # name taken
    assert db_refused(s, ins, ["Bad Name", "ADMIN", MEMBER, None]) == "23514"
    assert db_refused(s, ins, ["t.owner", "OWNER", MEMBER, None]) == "23514"


# ---------------------------------------------------------------- doctor, clinic staff, billing staff
@case("doctor: sees only own visits; cannot close another doctor's visit or a visit that has not started")
def _(s):
    doctor = account(s, "dr.ito")["party_id"]
    sched = uc.doctor_dashboard(s, doctor)["schedule"]
    mine = {r["appointment_number"] for r in s.execute("SELECT appointment_number FROM ods.appointment WHERE provider_party_id = $1", [doctor])}
    assert sched and all(v["appointment_number"] in mine for v in sched)
    other, t1, _t2 = a_doctor_with_two_open_times(s)
    future = book(s, other, t1)
    s.flush()
    refused(403, uc.set_visit_outcome, s, future, doctor if doctor != other else doctor + 1, "COMPLETED")
    refused(409, uc.set_visit_outcome, s, future, other, "COMPLETED")              # it has not started yet
    refused(400, uc.set_visit_outcome, s, future, other, "CANCELLED")


@case("clinic staff: own facility only; check-in once, on the day; then no cancel, move or missed visit")
def _(s):
    today = s.execute("""SELECT a.appointment_number, sl.facility_id, a.patient_party_id, a.provider_party_id
                         FROM ods.appointment a JOIN ods.appointment_slot sl
                              ON sl.provider_party_id = a.provider_party_id AND sl.start_time = a.slot_start_time
                         WHERE a.status = 'BOOKED' AND sl.facility_id IS NOT NULL
                           AND a.slot_start_time >= current_date AND a.slot_start_time < current_date + 1
                         ORDER BY a.slot_start_time LIMIT 1""")
    doctor, t1, _t2 = a_doctor_with_two_open_times(s)
    later = book(s, doctor, t1)
    s.flush()
    place = s.execute("SELECT facility_id FROM ods.appointment_slot WHERE provider_party_id = $1 AND start_time = $2", [doctor, t1])[0]["facility_id"]
    if place is not None:
        refused(409, uc.check_in, s, place, later)                                 # not the day of the visit
    refused(404, uc.check_in, s, 987654321, later)
    if not today:
        return "no booked in-person visit today in this database, so the check-in itself was not exercised"
    v = today[0]
    assert any(r["appointment_number"] == v["appointment_number"] for r in uc.clinic_dashboard(s, v["facility_id"])["upcoming"])
    refused(404, uc.check_in, s, v["facility_id"] + 987654, v["appointment_number"])   # another facility's desk
    assert uc.check_in(s, v["facility_id"], v["appointment_number"])["appointment"]["checked_in_at"] is not None
    s.flush()
    refused(409, uc.check_in, s, v["facility_id"], v["appointment_number"])
    refused(409, uc.cancel_visit, s, v["appointment_number"], v["patient_party_id"])
    refused(409, uc.reschedule_visit, s, v["appointment_number"], v["patient_party_id"], t1.isoformat())
    assert db_refused(s, "UPDATE ods.appointment SET status = 'NO_SHOW' WHERE appointment_number = $1", [v["appointment_number"]]) == "23514"
    return None


@case("billing staff: a submitted claim is decided once; a partial amount lies below the billed amount")
def _(s):
    q = uc.billing_queue(s)["queue"]
    assert q, "no submitted claims in this database"
    c = q[0]
    refused(400, uc.decide_claim, s, c["claim_number"], "MAYBE")
    refused(400, uc.decide_claim, s, c["claim_number"], "PARTLY_APPROVED", c["billed_amount"])
    uc.decide_claim(s, c["claim_number"], "APPROVED")
    s.flush()
    row = s.execute("SELECT status, approved_amount FROM ods.claim WHERE claim_number = $1", [c["claim_number"]])[0]
    assert row["status"] == "APPROVED" and row["approved_amount"] == c["billed_amount"]
    refused(409, uc.decide_claim, s, c["claim_number"], "DENIED")
    refused(404, uc.decide_claim, s, "CLM-NOPE", "DENIED")


# ---------------------------------------------------------------- HTTP: sign-in and the guard of every route
PUBLIC = {"/", "/static/<path:filename>", "/api/meta", "/api/login", "/api/logout", "/api/doctors", "/api/facilities",
          "/api/facilities/<int:fid>", "/api/providers/<int:pid>", "/api/providers/<int:pid>/slots", "/api/rates",
          "/api/quotes", "/api/quotes/<number>", "/api/quotes/<number>/accept", "/api/quotes/<number>/decline"}
ROLE_GETS = {"/api/me": {"PATIENT"}, "/api/me/insurance": {"PATIENT"}, "/api/doctor": {"DOCTOR"}, "/api/clinic": {"CLINIC_STAFF"},
             "/api/billing": {"BILLING_STAFF", "ADMIN"}, "/api/claims": {"BILLING_STAFF", "ADMIN"},
             "/api/insights": {"BILLING_STAFF", "ADMIN"}, "/api/admin/users": {"ADMIN"}, "/api/admin/pipeline": {"ADMIN"},
             "/api/rate-revisions/evidence": {"ADMIN"}}


def client(username=None):
    c = app.test_client()
    if username:
        r = c.post("/api/login", json={"username": username, "password": PASSWORD})
        assert r.status_code == 200, f"sign-in as {username} failed: {r.status_code}"
    return c


@http("every route that is not on the public list answers 401 without sign-in")
def _():
    c, open_routes = client(), []
    for rule in app.url_map.iter_rules():
        if rule.rule in PUBLIC:
            continue
        path = re.sub(r"<[^>]+>", "1", rule.rule)
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            code = c.open(path, method=method, json={} if method != "GET" else None).status_code
            if code != 401:
                open_routes.append(f"{method} {rule.rule} -> {code}")
    assert not open_routes, "not guarded: " + "; ".join(open_routes)


@http("each role reaches its own screens (200) and is refused on the others (403)")
def _():
    for name, role in ACCOUNTS.items():
        c = client(name)
        for path, allowed in ROLE_GETS.items():
            want, got = (200 if role in allowed else 403), c.get(path).status_code
            assert got == want, f"{name} ({role}) GET {path}: expected {want}, got {got}"


@http("sign-in: wrong password and unknown name are refused; the cookie is HTTP-only; sign-out ends it")
def _():
    c = app.test_client()
    assert c.post("/api/login", json={"username": "elena", "password": PASSWORD + "x"}).status_code == 401
    assert c.post("/api/login", json={"username": "nobody.here", "password": PASSWORD}).status_code == 401
    assert c.get("/api/me").status_code == 401
    r = c.post("/api/login", json={"username": "elena", "password": PASSWORD})
    body = r.get_data(as_text=True)
    assert r.status_code == 200 and r.get_json()["user"]["role"] == "PATIENT" and "hash" not in body and PASSWORD not in body
    flags = r.headers.get("Set-Cookie", "")
    assert "HttpOnly" in flags and "SameSite=Lax" in flags, flags
    assert c.get("/api/me").status_code == 200
    assert c.post("/api/logout").status_code == 200 and c.get("/api/me").status_code == 401


@http("quotes: only the browser that priced a quote, or its applicant, can open, accept or decline it")
def _():
    s = Session(db)
    try:
        mine = s.execute("SELECT quote_number FROM ods.quote WHERE prospect_party_id = $1 ORDER BY 1 LIMIT 1", [MEMBER])
        theirs = s.execute("SELECT quote_number FROM ods.quote WHERE prospect_party_id <> $1 ORDER BY 1 LIMIT 1", [MEMBER])
    finally:
        s.rollback()
    assert mine and theirs, "the test data has no quotes"
    mine, theirs = mine[0]["quote_number"], theirs[0]["quote_number"]
    guest, elena = client(), client("elena")
    for c, who in ((guest, "a visitor"), (elena, "another patient")):
        assert c.get(f"/api/quotes/{theirs}").status_code == 404, f"{who} can read a stranger's quote"
        assert c.post(f"/api/quotes/{theirs}/accept", json={}).status_code == 404, f"{who} can accept a stranger's quote"
        assert c.post(f"/api/quotes/{theirs}/decline", json={}).status_code == 404, f"{who} can decline a stranger's quote"
    assert guest.get(f"/api/quotes/{mine}").status_code == 404
    assert elena.get(f"/api/quotes/{mine}").status_code == 200                       # the applicant, signed in
    with guest.session_transaction() as cookie:                                      # the browser that priced it
        cookie["quotes"] = [theirs]
    assert guest.get(f"/api/quotes/{theirs}").status_code == 200
    # an existing person can be named only by that person, signed in as a patient
    ask = {"plan_id": 1, "county_fips": "36047", "effective_date": "2099-01-01", "members": [{"role": "APPLICANT", "party_id": MEMBER}]}
    assert client().post("/api/quotes", json=ask).status_code == 403
    assert client("dr.ito").post("/api/quotes", json=ask).status_code == 403
    ask["members"][0]["party_id"] = MEMBER + 1
    assert elena.post("/api/quotes", json=ask).status_code == 403


width = max(len(n) for _, n, _ in results)
for outcome, name, why in results:
    print(f"{outcome}  {name:<{width}}  {why}")
failed = [r for r in results if r[0] == "FAIL"]
print(f"\n{len([r for r in results if r[0] == 'PASS'])} / {len(results)} passed" + (f", {len([r for r in results if r[0] == 'SKIP'])} skipped" if any(r[0] == "SKIP" for r in results) else ""))
sys.exit(1 if failed else 0)
