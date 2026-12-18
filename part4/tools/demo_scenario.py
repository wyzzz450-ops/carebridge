#!/usr/bin/env python3
"""End-to-end demo of Part IV, driven through the real web UI (Playwright) and the pipeline watcher.
Takes the screenshots used in the report (figures/screens/). Assumes: a freshly built database, the
first delivery in data_lake/landing and pipeline run 1 done, the app on :8000 and the watcher running.

Scenario
  A  staff approve the first two models      -> members are scored (pipeline run, trigger APP)
  B  second delivery lands (PAQ_L, SLQ_L + Jul-Nov notes) -> watcher retrains Model A only
  C  staff compare challenger with champion and approve v2 -> v1 retired, members re-scored
  D  nothing new: a manual run reports NO_CHANGE
  E  member flows: quote -> policy; doctor search -> booking; rate revision; account; corrected note;
     consent withdrawal
"""
import asyncio
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from carebridge.cbdb import Database  # noqa: E402

SHOTS = ROOT / "figures" / "screens"
SHOTS.mkdir(parents=True, exist_ok=True)
URL = "http://localhost:8000"
NHANES_SRC = Path(os.environ.get("NHANES_XPT", "/home/claude/p3/ml/bronze_nhanes"))
db = Database()


def wait_runs(min_runs: int, timeout=600):
    """Wait until at least min_runs runs exist and none is RUNNING."""
    t = time.time()
    while time.time() - t < timeout:
        r = db.connection().query("""SELECT count(*) AS n, count(*) FILTER (WHERE status = 'RUNNING') AS busy
                                     FROM insight.pipeline_run""")[0]
        if r["n"] >= min_runs and r["busy"] == 0:
            time.sleep(1.5)
            return r["n"]
        time.sleep(2)
    raise TimeoutError("pipeline did not finish")


def runs():
    return db.connection().query("SELECT count(*) AS n FROM insight.pipeline_run")[0]["n"]


async def shot(pg, name, full=True, el=None):
    await pg.wait_for_timeout(700)
    if el:
        await pg.locator(el).screenshot(path=str(SHOTS / f"{name}.png"))
    else:
        await pg.screenshot(path=str(SHOTS / f"{name}.png"), full_page=full)
    print("  shot", name)


async def go(pg, tab):
    await pg.goto(f"{URL}/#{tab}")
    await pg.wait_for_timeout(1500)


async def approve(pg, model_id, note):
    await go(pg, "pipeline")
    await pg.fill(f"#n-{model_id}", note)
    await pg.click(f"[data-ap='{model_id}']")
    await pg.wait_for_timeout(800)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1366, "height": 900})
        await pg.route("**/fonts.googleapis.com/**", lambda r: r.abort())
        pg.on("pageerror", lambda e: print("pageerror:", e))

        print("A. first models await approval")
        await go(pg, "pipeline")
        await pg.locator("#runs details summary").first.click()
        await shot(pg, "P01_pipeline_run1_validated")
        n = runs()
        await approve(pg, "COUNTY-SEG-1", "Segments reviewed with the network team: plausible and stable (silhouette 0.22). "
                                          "Area-level only; no person is scored. Use for product and network planning.")
        await approve(pg, "T2D-LIFESTYLE-1", "AUC and calibration reviewed; fairness gaps by age and race noted (see report). "
                                             "Approved for voluntary prevention outreach only, never pricing or claims.")
        wait_runs(n + 1)
        await go(pg, "pipeline")
        await shot(pg, "P02_pipeline_approved_scored")
        await go(pg, "insights")
        await shot(pg, "P03_insights_v1")

        print("B. second delivery lands; the watcher reacts")
        n = runs()
        land = ROOT / "data_lake" / "landing" / "cdc_nhanes" / "cycle=2021-2023"
        subprocess.run([sys.executable, str(ROOT / "tools" / "make_visit_notes.py"), "--from", "2026-07-01",
                        "--to", "2026-12-01", "--patients", "900", "--seed", "2"], check=True)
        for f in ("PAQ_L.xpt", "SLQ_L.xpt"):
            shutil.copy(NHANES_SRC / f, land / f)
            os.chmod(land / f, 0o644)
        wait_runs(n + 1)
        await go(pg, "pipeline")
        await pg.locator("#runs details summary").first.click()
        await shot(pg, "P04_watch_run_challenger")

        print("C. approve the challenger")
        n = runs()
        await approve(pg, "T2D-LIFESTYLE-2", "Challenger adds activity and sleep inputs from the new NHANES files; test AUC "
                                             "improved over v1. Same use limits as v1: prevention outreach only.")
        wait_runs(n + 1)
        await go(pg, "pipeline")
        await shot(pg, "P05_v2_approved_v1_retired")

        print("D. nothing new")
        n = runs()
        await pg.click("#runBtn")
        wait_runs(n + 1)
        await go(pg, "pipeline")
        await shot(pg, "P06_no_change", full=False, el="#runs")
        await go(pg, "insights")
        await shot(pg, "P07_insights_v2")

        print("E. member and staff flows")
        await go(pg, "quote")
        await pg.click("#newApp")
        await pg.fill("[data-i='0'][data-k='first_name']", "Mia")
        await pg.fill("[data-i='0'][data-k='last_name']", "Lopez")
        await pg.fill("[data-i='0'][data-k='date_of_birth']", "1990-05-04")
        await pg.click("#addM")
        await pg.fill("[data-i='1'][data-k='first_name']", "Leo")
        await pg.fill("[data-i='1'][data-k='last_name']", "Lopez")
        await pg.fill("[data-i='1'][data-k='date_of_birth']", "2018-02-01")
        await pg.click("#price")
        await pg.wait_for_timeout(1200)
        await shot(pg, "Q01_quote_priced")
        await pg.click("#acc")
        await pg.click("#accYes")  # the app asks for confirmation first
        await pg.wait_for_timeout(1200)
        await shot(pg, "Q02_policy_issued")

        await go(pg, "doctors")
        await pg.select_option("#spec", "207RE0101X")
        await pg.fill("#reason", "Prediabetes follow-up")
        await pg.click("#find")
        await pg.wait_for_timeout(1200)
        await shot(pg, "B01_doctor_search")
        await pg.locator("#docs .chip.slot").first.click()
        await pg.wait_for_timeout(800)
        await pg.locator("#insSaved .chip").first.click()  # pay with the saved policy
        await pg.click("#insChk")
        await pg.wait_for_timeout(800)
        await shot(pg, "B02_coverage_checked", full=False, el="#booked")
        await pg.click("#bkGo")
        await pg.wait_for_timeout(1200)
        await shot(pg, "B03_booked", full=False)

        await go(pg, "rates")
        await shot(pg, "R01_rates_evidence")
        await pg.click("#pub")
        await pg.click("#pubYes")
        await pg.wait_for_timeout(1500)
        await shot(pg, "R02_revision_published")
        await go(pg, "quote")
        await pg.fill("#start", f"{time.localtime().tm_year + 1}-02-01")
        await pg.click("#price")
        await pg.wait_for_timeout(1200)
        await shot(pg, "Q03_quote_after_revision", full=False, el="aside.card")

        await go(pg, "account")
        await shot(pg, "M01_account")
        n = runs()
        await go(pg, "pipeline")
        await pg.click("#upBtn")
        wait_runs(n + 1)
        await go(pg, "account")
        await shot(pg, "M02_account_after_corrected_note")
        await pg.click("#rev")
        await pg.click("#revYes")
        await pg.wait_for_timeout(1200)
        await shot(pg, "M03_consent_withdrawn", full=False)
        await go(pg, "claims")
        await shot(pg, "C01_claims")
        await go(pg, "pipeline")
        await shot(pg, "P08_pipeline_final")
        await b.close()


if __name__ == "__main__":
    asyncio.run(main())
