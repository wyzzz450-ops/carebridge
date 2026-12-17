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

from flask import Flask, Response, g, jsonify, request, send_from_directory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import services as uc  # noqa: E402
from carebridge.cbdb import Database, DatabaseError  # noqa: E402
from carebridge.cborm import Model, Session  # noqa: E402
from pipeline.run import LAKE, Pipeline, approve  # noqa: E402

DEMO_MEMBER = 200124          # Elena Corhon (test data): the signed-in member in this demo
DEMO_STAFF = 13               # Priya Natarajan (test data): staff member who approves models
db = Database()
app = Flask(__name__, static_folder=str(Path(__file__).parent / "static"))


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
    me = s.execute("SELECT first_name || ' ' || last_name AS name FROM ods.person WHERE party_id = $1", [DEMO_MEMBER])
    staff = s.execute("SELECT first_name || ' ' || last_name AS name FROM ods.person WHERE party_id = $1", [DEMO_STAFF])
    return jsonify({**uc.catalogue(s), "member": {"party_id": DEMO_MEMBER, "name": me[0]["name"]},
                    "staff": {"party_id": DEMO_STAFF, "name": staff[0]["name"]}, "driver": db.driver,
                    "specialties": s.execute("SELECT specialty_code, specialty_name FROM ref.specialty ORDER BY 2"),
                    "today": dt.date.today().isoformat()})


# ---------------------------------------------------------------------------- UC-Q quotes and policies
@app.post("/api/quotes")
def create_quote():
    return jsonify(uc.quote_and_price(session(), body())), 201


@app.get("/api/quotes/<number>")
def get_quote(number):
    return jsonify(uc.quote_detail(session(), number))


@app.post("/api/quotes/<number>/accept")
def accept_quote(number):
    return jsonify(uc.issue_policy(session(), number)), 201


@app.post("/api/quotes/<number>/decline")
def decline_quote(number):
    return jsonify(uc.decline_quote(session(), number))


@app.get("/api/rates")
def rates():
    a = request.args
    return jsonify(uc.rate_card(session(), int(a.get("plan_id", 1)), a.get("county", "36047"),
                                a.get("on", dt.date.today().isoformat())))


@app.get("/api/rate-revisions/evidence")
def evidence():
    pid = request.args.get("plan_id")
    return jsonify(uc.rate_evidence(session(), int(pid) if pid else None))


@app.post("/api/rate-revisions")
def new_revision():
    return jsonify(uc.publish_rate_revision(session(), body(), filed_by="Actuarial team (demo)")), 201


# ---------------------------------------------------------------------------- UC-B doctors
@app.get("/api/doctors")
def doctors():
    a = request.args
    return jsonify(uc.find_doctors(session(), a.get("specialty") or None, a.get("county") or None, a.get("day") or None))


@app.get("/api/me/insurance")
def my_insurance():
    """The signed-in member's own card details, so the booking form can offer "use my saved policy"."""
    return jsonify(uc.saved_insurance(session(), DEMO_MEMBER))


@app.post("/api/insurance/check")
def insurance_check():
    b = body()
    b["patient_party_id"] = DEMO_MEMBER
    if not b.get("provider_party_id") or not b.get("slot_start"):
        raise uc.UseCaseError("choose a doctor and a time first", 422)
    return jsonify(uc.check_coverage(session(), b))


@app.post("/api/appointments")
def book():
    b = body()
    b["patient_party_id"] = DEMO_MEMBER
    return jsonify(uc.book_visit(session(), b)), 201


@app.post("/api/appointments/<number>/cancel")
def cancel(number):
    return jsonify(uc.cancel_visit(session(), number, DEMO_MEMBER))


# ---------------------------------------------------------------------------- UC-M account
@app.get("/api/me")
def me():
    return jsonify(uc.member_account(session(), DEMO_MEMBER))


@app.post("/api/me/consent/revoke")
def revoke():
    return jsonify(uc.revoke_consent(session(), DEMO_MEMBER))


@app.post("/api/me/consent/grant")
def grant():
    return jsonify(uc.grant_consent(session(), DEMO_MEMBER))


# ---------------------------------------------------------------------------- dashboards
@app.get("/api/claims")
def claims():
    return jsonify(uc.claims_dashboard(session()))


@app.get("/api/insights")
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
def pipeline_overview():
    return jsonify({**uc.pipeline_overview(session()), "running": RUNNING.locked()})


@app.post("/api/admin/pipeline/run")
def pipeline_run():
    if RUNNING.locked():
        return jsonify(error="a pipeline run is already in progress"), 409
    _background(lambda: Pipeline(Database(db.dsn), trigger="APP").run())
    return jsonify(started=True), 202


@app.post("/api/admin/models/<model_id>/approve")
def approve_model(model_id):
    try:
        res = approve(model_id, DEMO_STAFF, body().get("note", ""), db)
    except (ValueError, LookupError) as e:
        return jsonify(error=str(e)), 409
    if model_id.startswith("T2D"):                 # score members with the newly approved model
        _background(lambda: Pipeline(Database(db.dsn), trigger="APP").run(score_only=True))
    return jsonify(res)


@app.post("/api/admin/notes")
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
def sql_log():
    cx = db.connection()
    return jsonify([{"sql": q[:300], "ms": round(ms, 2)} for q, ms in cx.log[-int(request.args.get("n", 30)):]])


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"CareBridge on http://localhost:{port}  (driver: {db.driver})")
    app.run(host="0.0.0.0", port=port, threaded=True)
