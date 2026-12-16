#!/usr/bin/env python3
"""Evidence for the report's optimisation section. Everything runs inside transactions that are
rolled back, so the database is left unchanged.

1. ORM loading strategies: lazy (N+1) vs selectin, statements and time
2. Bulk loading: one set-based INSERT ... SELECT FROM unnest(...) vs one ORM INSERT per row
3. Index use: EXPLAIN ANALYZE for the application's hot queries, with and without the Part IV indexes
4. Denormalisation: materialized views vs the live joins they replace
Usage: python3 tools/benchmark_p4.py   (writes data_lake/gold/benchmarks/p4_benchmark.json)
"""
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from carebridge.cbdb import Database  # noqa: E402
from carebridge.cborm import Session, selectin  # noqa: E402
from carebridge.models import DocumentEntity, Quote  # noqa: E402

db = Database()
cx = db.connection()
OUT = {}


def timed(fn, n=7):
    ts = []
    for _ in range(n):
        t = time.perf_counter()
        r = fn()
        ts.append((time.perf_counter() - t) * 1000)
    return round(statistics.median(ts), 2), r


# ---------------------------------------------------------------- 1. ORM loading strategies
def quotes(eager):
    s = Session(db)
    q = s.query(Quote).where("created_at >= $1", "2026-11-01").order_by("created_at DESC").limit(100)
    if eager:
        q = q.options(selectin("plan"), selectin("members"), selectin("events"))
    for x in q.all():
        _ = (x.plan.plan_name, len(x.members), len(x.events))
    st = s.stats()
    s.rollback()
    return st


lazy_ms, lazy = timed(lambda: quotes(False))
eager_ms, eager = timed(lambda: quotes(True))
OUT["orm_loading"] = {"task": "100 recent quotes with plan, members and events",
                      "lazy": {"statements": lazy["statements"], "median_ms": lazy_ms},
                      "selectin": {"statements": eager["statements"], "median_ms": eager_ms}}

# ---------------------------------------------------------------- 2. bulk insert vs row-by-row
doc = cx.query("""SELECT document_id FROM ods.patient_risk_factor WHERE document_id IS NOT NULL
                   ORDER BY document_id DESC LIMIT 1""")[0]["document_id"]
N = 2000


def row_by_row():
    s = Session(db)
    for i in range(N):
        s.add(DocumentEntity(document_id=doc, entity_seq=10000 + i, entity_type="OBSERVATION", code_system="NONE",
                             code="BENCH", span_start=0, span_end=1, confidence=0.5, model_id="NLP-RF-1"))
    s.flush()
    st = s.stats()
    s.rollback()
    return st


def set_based():
    s = Session(db)
    s.execute("""INSERT INTO lake.document_entity (document_id, entity_seq, entity_type, code_system, code,
                                                   span_start, span_end, confidence, model_id)
                 SELECT $1, 10000 + g, 'OBSERVATION', 'NONE', 'BENCH', 0, 1, 0.5, 'NLP-RF-1'
                 FROM unnest($2::int[]) AS g""", [doc, list(range(N))])
    st = s.stats()
    s.rollback()
    return st


rb_ms, rb = timed(row_by_row, 3)
sb_ms, sb = timed(set_based, 5)
OUT["bulk_insert"] = {"rows": N, "orm_row_by_row": {"statements": rb["statements"], "median_ms": rb_ms},
                      "set_based_unnest": {"statements": sb["statements"], "median_ms": sb_ms},
                      "speedup": round(rb_ms / sb_ms, 1)}


# ---------------------------------------------------------------- 3. indexes on the hot paths
def explain(sql, params, drop=None):
    cx.execute("BEGIN")
    try:
        if drop:
            cx.execute(f"DROP INDEX {drop}")
        plan = [r["QUERY PLAN"] for r in cx.query("EXPLAIN (ANALYZE, BUFFERS, COSTS OFF) " + sql, params)]
        plan = [r["QUERY PLAN"] for r in cx.query("EXPLAIN (ANALYZE, BUFFERS, COSTS OFF) " + sql, params)]  # warm
    finally:
        cx.execute("ROLLBACK")
    ms = float(next(p for p in plan if p.startswith("Execution Time")).split(":")[1].split()[0])
    scans = [p.strip() for p in plan if "Scan" in p and "rows=0" not in p]
    scan = scans[0] if scans else plan[0].strip()
    return {"execution_ms": ms, "main_access": scan.split("  (")[0][:140], "plan": plan[:14]}


pp = cx.query("SELECT policy_party_id FROM ods.policy_party WHERE party_id = 200124 AND party_role = 'COVERED_MEMBER'")[0]["policy_party_id"]
HOT = {
    "member_claims": ("SELECT * FROM ods.claim WHERE policy_party_id = $1 ORDER BY submitted_at DESC", [pp],
                      "ods.ix_claim_policy_party"),
    "latest_risk_for_member": ("""SELECT DISTINCT ON (condition_code) * FROM insight.patient_risk_score
                                  WHERE patient_party_id = $1 ORDER BY condition_code, scored_at DESC""", [200124],
                               "insight.ix_risk_score_latest"),
    "factors_from_a_note": ("SELECT * FROM ods.patient_risk_factor WHERE document_id = $1", [doc], "ods.ix_prf_document"),
    "price_lookup (body of ods.rate_for)": ("""SELECT r.monthly_rate, r.rate_revision_id FROM ods.plan_rate r
        WHERE r.plan_id = 1 AND r.rating_area_code = 'NY-RA4' AND r.tobacco_user = false AND 36 BETWEEN r.age_from AND r.age_to
          AND r.effective_date <= DATE '2027-01-01' AND (r.end_date IS NULL OR r.end_date > DATE '2027-01-01')
        ORDER BY r.effective_date DESC LIMIT 1""", [], None),
    "open_slots_for_a_doctor_and_day": ("""SELECT * FROM ods.v_slot_status WHERE provider_party_id = 100028
        AND start_time >= DATE '2026-12-18' AND start_time < DATE '2026-12-19' AND slot_status = 'OPEN'""", [], None),
}
OUT["indexes"] = {}
for name, (sql, params, idx) in HOT.items():
    with_idx = explain(sql, params)
    entry = {"with_index": with_idx}
    if idx:
        entry["index"] = idx
        entry["without_index"] = explain(sql, params, drop=idx)
    OUT["indexes"][name] = entry

# ---------------------------------------------------------------- 4. denormalisation: materialized views
MV = {
    "claims_by_month": ("SELECT * FROM ods.mv_claim_month", """
        SELECT ip.plan_id, date_trunc('month', c.submitted_at)::date AS m, c.status, count(*),
               sum(s.billed_amount), sum(c.approved_amount)
        FROM ods.claim c JOIN ods.v_claim_summary s USING (claim_number)
        JOIN ods.policy_party pp ON pp.policy_party_id = c.policy_party_id
        JOIN ods.insurance_policy ip ON ip.policy_id = pp.policy_id
        WHERE c.submitted_at IS NOT NULL GROUP BY 1, 2, 3"""),
    "doctor_directory_brooklyn": ("SELECT * FROM ods.mv_provider_directory WHERE county_fips = '36047'", """
        SELECT pf.provider_party_id, pe.last_name, ps.specialty_code, f.facility_name, a.county_fips,
               array_agg(DISTINCT fn.insurer_party_id)
        FROM ods.provider_facility pf JOIN ods.person pe ON pe.party_id = pf.provider_party_id
        JOIN ods.provider_specialty ps ON ps.provider_party_id = pf.provider_party_id
        JOIN ods.facility f ON f.facility_id = pf.facility_id JOIN ods.postal_address a ON a.address_id = f.address_id
        LEFT JOIN ods.facility_network fn ON fn.facility_id = f.facility_id AND fn.network_status = 'IN_NETWORK'
        WHERE a.county_fips = '36047'
        GROUP BY 1, 2, 3, 4, 5"""),
}
OUT["materialized_views"] = {}
for name, (mv, live) in MV.items():
    a, _ = timed(lambda: cx.query(mv))
    b, _ = timed(lambda: cx.query(live))
    OUT["materialized_views"][name] = {"materialized_ms": a, "live_join_ms": b, "speedup": round(b / a, 1)}

dest = ROOT / "data_lake" / "gold" / "benchmarks"
dest.mkdir(parents=True, exist_ok=True)
json.dump(OUT, open(dest / "p4_benchmark.json", "w"), indent=2, default=str)
print(json.dumps({k: v for k, v in OUT.items() if k != "indexes"}, indent=2))
for k, v in OUT["indexes"].items():
    print(k, v["with_index"]["execution_ms"], v["with_index"]["main_access"], "|",
          v.get("without_index", {}).get("execution_ms"), v.get("without_index", {}).get("main_access"))
