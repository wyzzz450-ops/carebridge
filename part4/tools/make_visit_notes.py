#!/usr/bin/env python3
"""Generate SYNTHETIC visit notes (test data) and drop them into the lake's landing zone.

CareBridge has no real clinical notes, and real ones must never be used for coursework. This
script writes one free-text note per selected COMPLETED appointment of a member who granted
ANALYTICS consent. The clinical values in each note are copied from a randomly drawn real
NHANES adult of the same sex and age band (public, de-identified), so the values are
realistic; the wording is varied on purpose so the extractor has to cope with free text.

The ground truth for every note goes to data_lake/_truth/ (outside the landing zone). The
pipeline never reads it; tools/eval_nlp.py uses it to measure extraction accuracy.

Usage: python3 tools/make_visit_notes.py --from 2026-01-01 --to 2026-07-01 --patients 1200 --seed 1
"""
import argparse
import csv
import os
import random
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from carebridge.cbdb import Database  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LAKE = Path(os.environ.get("CAREBRIDGE_LAKE", ROOT / "data_lake"))
SILVER = Path(os.environ.get("NHANES_SILVER", ROOT / "data_lake/reference/nhanes_adults_sample.csv"))
MUST_INCLUDE = ["S-39864"]          # the demo member's visit (Elena Corhon, party 200124)

REL = ["Mother", "Father", "Sister", "Brother", "Maternal grandmother", "Paternal grandfather"]


def r1(x):
    return round(float(x), 1)


def note_for(appt, prof, rng, full=False):
    """Return (text, truth dict). full=True includes every item (used for the demo member)."""
    def p(x):
        return 1.0 if full else x
    t = {"appointment_number": appt["appointment_number"], "patient_party_id": appt["patient_party_id"]}
    age = int(appt["age"])
    who = {"F": "woman", "M": "man"}.get(appt["sex"], "patient")
    lines_s, lines_o, assess = [], [], []
    pron = {"F": "she", "M": "he"}.get(appt["sex"], "they")
    opening = f"{age}-year-old {who} seen for {appt['visit_reason'].lower()}."

    # activity
    if rng.random() < p(0.8) and pd.notna(prof.active_minutes_week):
        m = min(int(prof.active_minutes_week), 900)
        if m < 10:
            lines_s.append(rng.choice(["No regular exercise.", "Sedentary lifestyle, no regular exercise.",
                                       "Reports no structured physical activity."]))
            t["active_minutes"] = 0
        else:
            days = rng.randint(2, 6)
            per = max(5, round(m / days / 5) * 5)
            t["active_minutes"] = per * days
            lines_s.append(rng.choice([
                f"Walks about {per} minutes {days} days a week.",
                f"Exercises {days}x/week, roughly {per} min each time.",
                f"Reports ~{per * days} minutes of moderate activity per week.",
                f"Goes to the gym {days} times a week for {per} minutes."]))
    # sleep
    if rng.random() < p(0.75) and pd.notna(prof.sleep_hours):
        h = round(float(prof.sleep_hours) * 2) / 2
        t["sleep_hours"] = h
        hs = f"{h:g}"
        lines_s.append(rng.choice([f"Sleeps about {hs} hours a night.", f"Reports {hs} h of sleep per night.",
                                   f"Sleep: ~{hs} hrs/night.", f"Says {pron} gets around {hs} hours of sleep."]))
    # smoking
    if rng.random() < p(0.85) and pd.notna(prof.current_smoker):
        if prof.current_smoker == 1:
            c = rng.choice([5, 8, 10, 15, 20])
            t["smoking"] = "CURRENT"
            lines_s.append(rng.choice([f"Current smoker, {c} cigarettes/day.", f"Smokes {c} cigarettes a day.",
                                       f"Tobacco: current smoker (~{c}/day)."]))
        elif prof.former_smoker == 1:
            t["smoking"] = "FORMER"
            y = rng.randint(1995, 2024)
            lines_s.append(rng.choice([f"Former smoker, quit in {y}.", f"Ex-smoker since {y}.",
                                       f"Quit smoking in {y}."]))
        else:
            t["smoking"] = "NEVER"
            lines_s.append(rng.choice(["Never smoker.", "Denies tobacco use.", "Has never smoked."]))
    # alcohol (recorded, not used by the risk model)
    if rng.random() < p(0.6) and pd.notna(prof.drinks_per_day):
        n = int(min(21, round(prof.drinks_per_day * rng.choice([1, 2, 3]))))
        t["drinks_week"] = n
        lines_s.append("Denies alcohol." if n == 0 else
                       rng.choice([f"Alcohol: {n} drinks per week.", f"Drinks socially, about {n} per week."]))
    # family history of diabetes
    if rng.random() < p(0.5):
        if rng.random() < (0.9 if full else 0.35):
            t["family_history"] = "Y"
            rel = rng.choice(REL)
            lines_s.append(rng.choice([f"Family history: {rel.lower()} with type 2 diabetes.",
                                       f"FHx: {rel} - diabetes."]))
        else:
            t["family_history"] = "N"
            lines_s.append("No family history of diabetes.")
    # vitals
    if pd.notna(prof.systolic_bp) and pd.notna(prof.diastolic_bp):
        lines_o.append(f"BP {int(prof.systolic_bp)}/{int(prof.diastolic_bp)} mmHg.")
    if rng.random() < p(0.9) and pd.notna(prof.bmi):
        b = r1(prof.bmi)
        t["bmi"] = b
        lines_o.append(rng.choice([f"BMI {b}.", f"BMI: {b} kg/m2.", f"Body mass index {b}."]))
    if rng.random() < p(0.7) and pd.notna(prof.waist_cm):
        w = int(round(prof.waist_cm))
        t["waist_cm"] = w
        lines_o.append(rng.choice([f"Waist circumference {w} cm.", f"Waist {w} cm."]))
    # assessment (conditions; diabetes status comes from the NHANES record)
    conds = []
    if pd.notna(prof.hba1c) and (prof.diabetes == 1):
        conds.append(("E11.9", "Type 2 diabetes mellitus without complications"))
    elif pd.notna(prof.hba1c) and 5.7 <= prof.hba1c < 6.5:
        conds.append(("R73.03", "Prediabetes"))
    if prof.hypertension == 1:
        conds.append(("I10", "Essential hypertension"))
    if prof.high_cholesterol == 1:
        conds.append(("E78.5", "Hyperlipidemia"))
    if pd.notna(prof.bmi) and prof.bmi >= 30:
        conds.append(("E66.9", "Obesity"))
    t["conditions"] = ";".join(c for c, _ in conds)
    for code, name in conds:
        assess.append(rng.choice([f"{name} ({code}).", f"{name} - {code}."]))
    if not assess:
        assess.append("No chronic conditions identified.")
    assess.append(rng.choice(["Discussed diet and activity goals.", "Follow up in 6 months.",
                              "Labs ordered; follow up after results.", "Continue current plan."]))
    rng.shuffle(lines_s)
    text = "\n".join([
        "CareBridge visit note - SYNTHETIC TEST DATA (generated, not a real patient)",
        f"Appointment: {appt['appointment_number']}",
        f"Patient ID: {appt['patient_party_id']}",
        f"Visit date: {appt['visit_date']}",
        f"Reason: {appt['visit_reason']}",
        "",
        "Subjective: " + " ".join([opening] + lines_s),
        "Objective: " + " ".join(lines_o),
        "Assessment/Plan: " + " ".join(assess),
        ""])
    return text, t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", required=True)
    ap.add_argument("--to", dest="end", required=True)
    ap.add_argument("--patients", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    nh = pd.read_csv(SILVER)
    nh["band"] = (nh.age // 10).clip(2, 8)
    db = Database()
    appts = db.connection().query("""
        SELECT DISTINCT ON (a.patient_party_id)
               a.appointment_number, a.patient_party_id, a.visit_reason,
               (a.slot_start_time AT TIME ZONE 'America/New_York')::date AS visit_date,
               date_part('year', age(a.slot_start_time::date, p.date_of_birth))::int AS age, p.sex_at_birth AS sex
        FROM ods.appointment a
        JOIN ods.person p ON p.party_id = a.patient_party_id
        JOIN ods.data_use_consent c ON c.patient_party_id = a.patient_party_id AND c.consent_type = 'ANALYTICS'
                                   AND c.revoked_at IS NULL
        WHERE a.status = 'COMPLETED' AND a.slot_start_time >= $1 AND a.slot_start_time < $2
          AND date_part('year', age(a.slot_start_time::date, p.date_of_birth)) >= 20
        ORDER BY a.patient_party_id, a.slot_start_time DESC""", [a.start, a.end])
    rng.shuffle(appts)
    chosen = [x for x in appts if x["appointment_number"] in MUST_INCLUDE]
    chosen += [x for x in appts if x["appointment_number"] not in MUST_INCLUDE][: a.patients - len(chosen)]
    truth_path = LAKE / "_truth" / "visit_notes_truth.csv"
    truth_path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["appointment_number", "patient_party_id", "bmi", "waist_cm", "smoking", "active_minutes",
              "sleep_hours", "drinks_week", "family_history", "conditions"]
    new_file = not truth_path.exists()
    with open(truth_path, "a", newline="") as tf:
        w = csv.DictWriter(tf, fieldnames=fields)
        if new_file:
            w.writeheader()
        for ap_ in chosen:
            band = min(8, max(2, ap_["age"] // 10))
            pool = nh[(nh.band == band) & (nh.female == (1 if ap_["sex"] == "F" else 0))]
            full = ap_["appointment_number"] in MUST_INCLUDE
            if full:
                pool = pool.dropna(subset=["bmi", "waist_cm", "active_minutes_week", "sleep_hours", "hba1c", "drinks_per_day"])
                pool = pool[(pool.bmi >= 30) & (pool.hba1c.between(5.7, 6.4)) & (pool.current_smoker == 0)]
            prof = pool.iloc[rng.randrange(len(pool))]
            text, truth = note_for(ap_, prof, rng, full)
            d = ap_["visit_date"]
            out = LAKE / "landing/carebridge_app/visit_notes" / f"{d.year}" / f"{d.month:02d}" / f"{ap_['appointment_number']}.txt"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text)
            w.writerow(truth)
    print(f"wrote {len(chosen)} synthetic notes for visits {a.start} .. {a.end}")


if __name__ == "__main__":
    main()
