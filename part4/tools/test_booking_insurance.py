#!/usr/bin/env python3
"""Use-case tests for paying a visit with insurance (UC-B3 check_coverage, UC-B2 book_visit).

Runs against the database in CAREBRIDGE_DSN, as the app does. Every case runs in its own
transaction that is rolled back, so the database is left unchanged. The cases pick their doctors
and slots from the data, so they work on any database built by setup_db.sh.
Usage: python3 tools/test_booking_insurance.py      (exit code 1 if any case fails)
"""
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import services as uc  # noqa: E402
from carebridge.cbdb import Database  # noqa: E402
from carebridge.cborm import Session  # noqa: E402

MEMBER = 200124                  # the demo member (test data), covered by policy SYN-000124
db = Database()
results = []


def case(name):
    """Run the decorated function in a fresh session, record PASS/FAIL, always roll back."""
    def run(fn):
        s = Session(db)
        try:
            fn(s)
            results.append(("PASS", name, ""))
        except AssertionError as e:
            results.append(("FAIL", name, str(e)))
        except Exception as e:      # noqa: BLE001 - an unexpected error is a failed case too
            results.append(("FAIL", name, f"{type(e).__name__}: {e}"))
        finally:
            s.rollback()
        return fn
    return run


def expect_error(fn, status, contains=""):
    try:
        fn()
    except uc.UseCaseError as e:
        assert e.status == status, f"expected status {status}, got {e.status}: {e}"
        assert contains in str(e), f"expected {contains!r} in {str(e)!r}"
        return str(e)
    raise AssertionError(f"expected a {status} error, got none")


# ------------------------------------------------------------------ test data, chosen from the db
s0 = Session(db)
card = uc.saved_insurance(s0, MEMBER)
assert card, f"member {MEMBER} has no active policy: run setup_db.sh first"
POLICY = card[0]["policy_number"]
POLICY_DAY = s0.execute("""
    SELECT GREATEST(p.effective_date, current_date + 1) AS d
    FROM ods.insurance_policy p WHERE p.policy_number = $1""", [POLICY])[0]["d"]
INSURER = s0.execute("""
    SELECT pl.insurer_party_id FROM ods.insurance_policy p JOIN ods.insurance_plan pl USING (plan_id)
    WHERE p.policy_number = $1""", [POLICY])[0]["insurer_party_id"]


def open_slot(in_network: bool, mode: str = "IN_PERSON"):
    """An open slot on or after the policy start, at a facility that is (not) in the plan's network."""
    rows = s0.execute("""
        SELECT v.provider_party_id, v.start_time, d.consult_fee
        FROM ods.v_slot_status v
        JOIN ods.mv_provider_directory d
          ON d.provider_party_id = v.provider_party_id
         AND (v.visit_mode = 'ONLINE' OR d.facility_id = v.facility_id)
        WHERE v.slot_status = 'OPEN' AND v.visit_mode = $1 AND v.start_time::date >= $2
          AND ($3::bigint = ANY(d.in_network_insurers)) = $4
          AND NOT EXISTS (SELECT 1 FROM ods.mv_provider_directory o        -- one clear answer per doctor
                          WHERE o.provider_party_id = v.provider_party_id
                            AND ($3::bigint = ANY(o.in_network_insurers)) <> $4)
        ORDER BY v.start_time, v.provider_party_id LIMIT 1""", [mode, POLICY_DAY, INSURER, in_network])
    return rows[0] if rows else None


IN_NET, OUT_NET, ONLINE = open_slot(True), open_slot(False), open_slot(True, "ONLINE")
OTHER_POLICY = s0.execute("""
    SELECT p.policy_number FROM ods.insurance_policy p
    WHERE NOT EXISTS (SELECT 1 FROM ods.policy_party pp WHERE pp.policy_id = p.policy_id AND pp.party_id = $1)
    ORDER BY p.policy_id LIMIT 1""", [MEMBER])[0]["policy_number"]
s0.rollback()
assert IN_NET and OUT_NET, "no open in-network and out-of-network slots found after the policy start"


def req(slot, **ins):
    return {"provider_party_id": slot["provider_party_id"], "slot_start": slot["start_time"].isoformat(),
            "patient_party_id": MEMBER, **ins}


def mine(**over):
    return {"policy_number": POLICY, "member_id": str(MEMBER), **over}


# ----------------------------------------------------------------------------------- the cases
@case("saved card lists the member's active policy")
def _(s):
    assert card[0]["member_id"] == MEMBER and card[0]["plan_name"], card


@case("in-network doctor: covered, member pays the copay (never more than the fee)")
def _(s):
    c = uc.check_coverage(s, req(IN_NET, **mine()))
    assert c["covered"] and c["in_network"], c
    assert c["benefit_code"] == "OFFICE", c
    assert c["member_pays"] == min(c["copay"], c["consult_fee"]), c
    assert c["insurance_saves"] == c["consult_fee"] - c["member_pays"], c


@case("policy number is matched case-insensitively and trimmed")
def _(s):
    c = uc.check_coverage(s, req(IN_NET, **mine(policy_number=f"  {POLICY.lower()} ")))
    assert c["policy_number"] == POLICY, c


@case("out-of-network doctor: member pays the full fee")
def _(s):
    c = uc.check_coverage(s, req(OUT_NET, **mine()))
    assert c["covered"] and not c["in_network"], c
    assert c["member_pays"] == c["consult_fee"] == Decimal(str(OUT_NET["consult_fee"])).quantize(Decimal("0.01")), c


@case("online visit uses the TELE benefit")
def _(s):
    if ONLINE is None:
        return                       # this database has no open online slot after the policy start
    c = uc.check_coverage(s, req(ONLINE, **mine()))
    assert c["benefit_code"] == "TELE", c


@case("unknown policy and someone else's policy give the same answer (no probing)")
def _(s):
    a = expect_error(lambda: uc.check_coverage(s, req(IN_NET, **mine(policy_number="SYN-NOPE"))), 404)
    b = expect_error(lambda: uc.check_coverage(s, req(IN_NET, **mine(policy_number=OTHER_POLICY))), 404)
    assert a.replace("SYN-NOPE", "X") == b.replace(OTHER_POLICY, "X"), (a, b)


@case("another person's member ID is refused")
def _(s):
    expect_error(lambda: uc.check_coverage(s, req(IN_NET, **mine(member_id="200125"))), 422, "not yours")


@case("missing or non-numeric details are refused with 422")
def _(s):
    expect_error(lambda: uc.check_coverage(s, req(IN_NET, **mine(member_id=""))), 422)
    expect_error(lambda: uc.check_coverage(s, req(IN_NET, **mine(member_id="20-0124"))), 422, "digits")
    expect_error(lambda: uc.check_coverage(s, {**req(IN_NET, **mine()), "provider_party_id": "x"}), 422)
    expect_error(lambda: uc.check_coverage(s, {**req(IN_NET, **mine()), "slot_start": ""}), 422)


@case("booking with insurance writes the visit, a PRIMARY coverage row and the price")
def _(s):
    r = uc.book_visit(s, req(IN_NET, insurance=mine()))
    num, c = r["appointment"]["appointment_number"], r["insurance"]
    vc = s.execute("SELECT * FROM ods.visit_coverage WHERE appointment_number = $1", [num])
    ai = s.execute("SELECT * FROM ods.appointment_insurance WHERE appointment_number = $1", [num])
    assert len(vc) == 1 and vc[0]["priority"] == "PRIMARY" and vc[0]["coverage_result"] == "ELIGIBLE", vc
    assert len(ai) == 1 and ai[0]["member_pays"] == c["member_pays"], ai
    assert vc[0]["policy_party_id"] == ai[0]["policy_party_id"] == c["policy_party_id"]


@case("out-of-network booking is marked NEEDS_REVIEW")
def _(s):
    r = uc.book_visit(s, req(OUT_NET, insurance=mine()))
    vc = s.execute("SELECT coverage_result FROM ods.visit_coverage WHERE appointment_number = $1",
                   [r["appointment"]["appointment_number"]])
    assert vc and vc[0]["coverage_result"] == "NEEDS_REVIEW", vc


@case("self-paid booking writes no coverage or price row")
def _(s):
    r = uc.book_visit(s, req(IN_NET))
    num = r["appointment"]["appointment_number"]
    assert r["insurance"] is None
    assert not s.execute("SELECT 1 FROM ods.visit_coverage WHERE appointment_number = $1", [num])


@case("bad insurance details stop the booking before anything is written")
def _(s):
    before = s.execute("SELECT count(*) AS n FROM ods.appointment")[0]["n"]
    expect_error(lambda: uc.book_visit(s, req(IN_NET, insurance=mine(policy_number="SYN-NOPE"))), 404)
    expect_error(lambda: uc.book_visit(s, req(IN_NET, insurance="SYN-000124")), 422)
    assert s.execute("SELECT count(*) AS n FROM ods.appointment")[0]["n"] == before


@case("a slot can't be booked twice")
def _(s):
    uc.book_visit(s, req(IN_NET, insurance=mine()))
    expect_error(lambda: uc.book_visit(s, req(IN_NET)), 409)


@case("My account shows the policy and amount on the insured visit")
def _(s):
    r = uc.book_visit(s, req(IN_NET, insurance=mine()))
    num = r["appointment"]["appointment_number"]
    v = next(v for v in uc.member_account(s, MEMBER)["visits"] if v["appointment_number"] == num)
    assert v["insurance"]["policy_number"] == POLICY, v["insurance"]
    assert v["insurance"]["member_pays"] == r["insurance"]["member_pays"], v["insurance"]


# ------------------------------------------------------------------------------------- report
width = max(len(n) for _, n, _ in results)
for outcome, name, why in results:
    print(f"{outcome}  {name:<{width}}  {why}")
failed = sum(o == "FAIL" for o, _, _ in results)
print(f"\n{len(results) - failed} / {len(results)} passed"
      f"  (in network: doctor {IN_NET['provider_party_id']}, out of network: doctor {OUT_NET['provider_party_id']}"
      f"{', online: doctor ' + str(ONLINE['provider_party_id']) if ONLINE else ', no online slot'})")
sys.exit(1 if failed else 0)
