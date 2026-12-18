"""CareBridge web application: JSON API + single-page front end (Flask).

Run:  CAREBRIDGE_DSN="postgresql://..." python3 -m app.server      ->  http://localhost:8000

Every request gets its own ORM Session (= one database transaction) that commits when the
handler returns and rolls back on any error. The response header X-SQL-Statements tells how
many SQL statements the request needed, which is how we check the ORM is not doing N+1 work.
"""
from __future__ import annotations

import datetime as dt
import decimal
import json
import os
import sys
import threading
from pathlib import Path

import functools
import secrets

from flask import Flask, Response, g, jsonify, request, send_from_directory, session as cookie

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import services as uc  # noqa: E402
from carebridge.cbdb import Database, DatabaseError  # noqa: E402
from carebridge.cborm import Model, Session  # noqa: E402
from pipeline.run import LAKE, Pipeline, approve  # noqa: E402

db = Database()
app = Flask(__name__, static_folder=str(Path(__file__).parent / "static"))
app.secret_key = os.environ.get("CAREBRIDGE_SECRET") or secrets.token_hex(32)   # signs the session cookie
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
ROLES = ("PATIENT", "DOCTOR", "CLINIC_STAFF", "BILLING_STAFF", "ADMIN")


def user() -> dict | None:
    return cookie.get("user")


def requires(*roles):
    """Server-side role check: the page hides tabs, but the API is what actually enforces access."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*a, **k):
            u = user()
            if u is None:
                return jsonify(error="please sign in"), 401
            if roles and u["role"] not in roles:
                return jsonify(error=f"not allowed for role {u['role']}"), 403
            return fn(*a, **k)
        return wrapper
    return deco


class Enc(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, decimal.Decimal):
            return float(o)
        if isinstance(o, (dt.date, dt.datetime)):
            return o.isoformat()
        if isinstance(o, Model):
            return o.to_dict()
        return super().default(o)


app.json.default = Enc().default  # type: ignore[attr-defined]
app.json.sort_keys = False         # keep the order of option lists (e.g. visit types: Consultation first)


@app.before_request
def open_session():
    g.s = None


def session() -> Session:
    if g.s is None:
        g.s = Session(db)
    return g.s


@app.after_request
def close_session(resp: Response):
    s = g.get("s")
    if s is not None and s.open:
        try:
            if resp.status_code < 400:
                s.commit()
            else:
                s.rollback()
        except DatabaseError as e:          # deferred constraints fire at COMMIT
            s.open = False
            s.cx.execute("ROLLBACK")
            resp = jsonify(error=str(e).split("\n")[0]); resp.status_code = 409
        st = s.stats()
        resp.headers["X-SQL-Statements"] = str(st["statements"])
        resp.headers["X-SQL-Ms"] = str(st["ms"])
    return resp


@app.teardown_request
def release_connection(_exc):
    db.release()                       # every request runs on its own thread: give its connection back


@app.errorhandler(uc.UseCaseError)
def use_case_error(e):
    return jsonify(error=str(e)), e.status


@app.errorhandler(DatabaseError)
def db_error(e):
    code = {"23505": 409, "23P01": 409, "23514": 422, "P0001": 422}.get(e.sqlstate, 500)
    return jsonify(error=str(e).split("\n")[0].replace("ERROR:  ", ""), sqlstate=e.sqlstate), code


def body() -> dict:
    return request.get_json(force=True, silent=True) or {}


# ---------------------------------------------------------------------------- pages
@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/meta")
def meta():
    s = session()
    return jsonify({**uc.catalogue(s), "user": user(), "driver": db.driver, "visit_types": uc.VISIT_TYPES,
                    "specialties": s.execute("SELECT specialty_code, specialty_name FROM ref.specialty ORDER BY 2"),
                    "today": dt.date.today().isoformat()})


# ---------------------------------------------------------------------------- UC-A sign in
@app.post("/api/login")
def login():
    b = body()
    u = uc.sign_in(session(), b.get("username", ""), b.get("password", ""))
    quotes = cookie.get("quotes")                  # quotes priced before signing in stay with this browser
    cookie.clear()
    cookie["user"] = u
    if quotes:
        cookie["quotes"] = quotes
    return jsonify(user=u)


@app.post("/api/logout")
def logout():
    cookie.clear()
    return jsonify(ok=True)


# ---------------------------------------------------------------------------- UC-Q quotes and policies
# Anyone may price a quote, signed in or not. What a visitor may NOT do is use the quote routes to
# look at other people: an existing person can only be named by that person (signed in as a patient),
# and a quote can only be opened, accepted or declined from the browser that priced it or by the
# signed-in patient who is its applicant.
def _own_quote(number: str):
    u = user()
    mine = number in cookie.get("quotes", [])
    if not mine and u is not None and u["role"] == "PATIENT":
        mine = bool(session().execute("SELECT 1 FROM ods.quote WHERE quote_number = $1 AND prospect_party_id = $2",
                                      [number, u["party_id"]]))
    if not mine:
        raise uc.UseCaseError("unknown quote", 404)


@app.post("/api/quotes")
def create_quote():
    b, u = body(), user()
    for m in b.get("members") or []:
        if isinstance(m, dict) and m.get("party_id") and not (
                u is not None and u["role"] == "PATIENT" and str(m["party_id"]) == str(u["party_id"])):
            raise uc.UseCaseError("sign in as a patient to add yourself; other people are added by name", 403)
    d = uc.quote_and_price(session(), b)
    cookie["quotes"] = (cookie.get("quotes", []) + [d["quote"]["quote_number"]])[-20:]
    return jsonify(d), 201


@app.get("/api/quotes/<number>")
def get_quote(number):
    _own_quote(number)
    return jsonify(uc.quote_detail(session(), number))


@app.post("/api/quotes/<number>/accept")
def accept_quote(number):
    _own_quote(number)
    return jsonify(uc.issue_policy(session(), number)), 201


@app.post("/api/quotes/<number>/decline")
def decline_quote(number):
    _own_quote(number)
    return jsonify(uc.decline_quote(session(), number))


@app.get("/api/rates")
def rates():
    a = request.args
    return jsonify(uc.rate_card(session(), int(a.get("plan_id", 1)), a.get("county", "36047"),
                                a.get("on", dt.date.today().isoformat())))


@app.get("/api/rate-revisions/evidence")
@requires("ADMIN")
def evidence():
    pid = request.args.get("plan_id")
    return jsonify(uc.rate_evidence(session(), int(pid) if pid else None))


@app.post("/api/rate-revisions")
@requires("ADMIN")
def new_revision():
    return jsonify(uc.publish_rate_revision(session(), body(), filed_by=user()["name"])), 201


# ---------------------------------------------------------------------------- UC-B doctors
@app.get("/api/doctors")
def doctors():
    a = request.args
    return jsonify(uc.find_doctors(session(), a.get("specialty") or None, a.get("county") or None, a.get("day") or None))


@app.get("/api/me/insurance")
@requires("PATIENT")
def my_insurance():
    """The signed-in member's own card details, so the booking form can offer "use my saved policy"."""
    return jsonify(uc.saved_insurance(session(), user()["party_id"]))


@app.post("/api/insurance/check")
@requires("PATIENT")
def insurance_check():
    """UC-B3: what the member would pay for this slot with these insurance details. Writes nothing."""
    b = body()
    b["patient_party_id"] = user()["party_id"]
    return jsonify(uc.check_coverage(session(), b))


@app.post("/api/appointments")
@requires("PATIENT")
def book():
    b = body()
    b["patient_party_id"] = user()["party_id"]
    b.pop("rescheduled_from", None)
    return jsonify(uc.book_visit(session(), b)), 201


@app.post("/api/appointments/<number>/cancel")
@requires("PATIENT")
def cancel(number):
    return jsonify(uc.cancel_visit(session(), number, user()["party_id"]))


@app.post("/api/appointments/<number>/reschedule")
@requires("PATIENT")
def reschedule(number):
    return jsonify(uc.reschedule_visit(session(), number, user()["party_id"], body().get("slot_start"))), 201


@app.get("/api/providers/<int:pid>/slots")
def slots(pid):
    return jsonify(uc.open_slots(session(), pid, int(request.args.get("days", 14))))


# ---------------------------------------------------------------------------- UC-C hospitals, clinics, profiles
@app.get("/api/facilities")
def facilities():
    a = request.args
    return jsonify(uc.find_facilities(session(), a.get("q"), a.get("type"), a.get("county"), a.get("specialty")))


@app.get("/api/facilities/<int:fid>")
def facility(fid):
    return jsonify(uc.facility_profile(session(), fid))


@app.get("/api/providers/<int:pid>")
def provider(pid):
    return jsonify(uc.provider_profile(session(), pid))


# ---------------------------------------------------------------------------- UC-M account
@app.get("/api/me")
@requires("PATIENT")
def me():
    return jsonify(uc.member_account(session(), user()["party_id"]))


@app.post("/api/me/consent/revoke")
@requires("PATIENT")
def revoke():
    return jsonify(uc.revoke_consent(session(), user()["party_id"]))


@app.post("/api/me/consent/grant")
@requires("PATIENT")
def grant():
    return jsonify(uc.grant_consent(session(), user()["party_id"]))


# ---------------------------------------------------------------------------- UC-D role dashboards
@app.get("/api/doctor")
@requires("DOCTOR")
def doctor_dash():
    return jsonify(uc.doctor_dashboard(session(), user()["party_id"]))


@app.post("/api/doctor/appointments/<number>/<outcome>")
@requires("DOCTOR")
def doctor_outcome(number, outcome):
    return jsonify(uc.set_visit_outcome(session(), number, user()["party_id"], outcome.upper()))


@app.get("/api/clinic")
@requires("CLINIC_STAFF")
def clinic_dash():
    return jsonify(uc.clinic_dashboard(session(), user()["facility_id"]))


@app.post("/api/clinic/appointments/<number>/check-in")
@requires("CLINIC_STAFF")
def clinic_check_in(number):
    return jsonify(uc.check_in(session(), user()["facility_id"], number))


@app.post("/api/clinic/slots")
@requires("CLINIC_STAFF")
def clinic_add_slot():
    return jsonify(uc.add_slot(session(), user()["facility_id"], body())), 201


@app.post("/api/clinic/slots/block")
@requires("CLINIC_STAFF")
def clinic_block_slot():
    return jsonify(uc.block_slot(session(), user()["facility_id"], body()))


@app.get("/api/billing")
@requires("BILLING_STAFF", "ADMIN")
def billing():
    return jsonify(uc.billing_queue(session()))


@app.post("/api/billing/claims/<number>")
@requires("BILLING_STAFF")
def billing_decide(number):
    b = body()
    return jsonify(uc.decide_claim(session(), number, b.get("decision", ""), b.get("amount")))


@app.get("/api/admin/users")
@requires("ADMIN")
def admin_users():
    return jsonify(uc.users(session()))


# ---------------------------------------------------------------------------- dashboards
@app.get("/api/claims")
@requires("BILLING_STAFF", "ADMIN")
def claims():
    return jsonify(uc.claims_dashboard(session()))


@app.get("/api/insights")
@requires("ADMIN", "BILLING_STAFF")
def insights():
    return jsonify(uc.insights(session()))


# ---------------------------------------------------------------------------- UC-P pipeline and models
RUNNING = threading.Lock()


def _background(fn):
    def go():
        with RUNNING:
            fn()
    threading.Thread(target=go, daemon=True).start()


@app.get("/api/admin/pipeline")
@requires("ADMIN")
def pipeline_overview():
    return jsonify({**uc.pipeline_overview(session()), "running": RUNNING.locked()})


@app.post("/api/admin/pipeline/run")
@requires("ADMIN")
def pipeline_run():
    if RUNNING.locked():
        return jsonify(error="a pipeline run is already in progress"), 409
    _background(lambda: Pipeline(Database(db.dsn), trigger="APP").run())
    return jsonify(started=True), 202


@app.post("/api/admin/models/<model_id>/approve")
@requires("ADMIN")
def approve_model(model_id):
    try:
        res = approve(model_id, user()["party_id"], body().get("note", ""), db)
    except (ValueError, LookupError) as e:
        return jsonify(error=str(e)), 409
    if model_id.startswith("T2D"):                 # score members with the newly approved model
        _background(lambda: Pipeline(Database(db.dsn), trigger="APP").run(score_only=True))
    return jsonify(res)


@app.post("/api/admin/notes")
@requires("ADMIN")
def upload_note():
    """Staff drop a visit note into the landing zone (as an EHR export would); the pipeline picks it up."""
    b = body()
    text, number = b.get("text", ""), b.get("appointment_number", "")
    if not number or "Appointment:" not in text:
        return jsonify(error="a note needs an 'Appointment:' header"), 400
    folder = LAKE / "landing" / "carebridge_app" / "visit_notes" / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{number}.txt").write_text(text, encoding="utf-8")
    return jsonify(saved=f"landing/carebridge_app/visit_notes/uploads/{number}.txt"), 201


@app.get("/api/admin/sql-log")
@requires("ADMIN")
def sql_log():
    cx = db.connection()
    return jsonify([{"sql": q[:300], "ms": round(ms, 2)} for q, ms in cx.log[-int(request.args.get("n", 30)):]])


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"CareBridge on http://localhost:{port}  (driver: {db.driver})")
    app.run(host="0.0.0.0", port=port, threaded=True)
