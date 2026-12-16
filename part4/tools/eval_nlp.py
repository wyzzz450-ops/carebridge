#!/usr/bin/env python3
"""Measure NLP-RF-1 against the ground truth written by make_visit_notes.py.

Precision = share of extracted values that are correct; recall = share of true values found.
Prints a table and writes data_lake/gold/models/NLP-RF-1/evaluation.json.
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from carebridge.cbdb import Database  # noqa: E402
from pipeline.run import LAKE  # noqa: E402

FIELDS = {"BMI": "bmi", "WAIST_CM": "waist_cm", "SMOKING_STATUS": "smoking", "ACTIVE_MINUTES": "active_minutes",
          "SLEEP_HOURS": "sleep_hours", "ALCOHOL_USE": "drinks_week", "FAMILY_HISTORY": "family_history"}


def main():
    truth = pd.read_csv(LAKE / "_truth" / "visit_notes_truth.csv", dtype=str).drop_duplicates("appointment_number", keep="last")
    db = Database()
    got = db.connection().query("""
        SELECT ad.appointment_number, f.factor_code, f.value_numeric, f.value_text
        FROM ods.patient_risk_factor f JOIN lake.appointment_document ad USING (document_id)
        WHERE f.source = 'NLP_EXTRACTED'""")
    conds = db.connection().query("""
        SELECT ad.appointment_number, string_agg(e.code, ';' ORDER BY e.code) AS codes
        FROM lake.document_entity e JOIN lake.appointment_document ad USING (document_id)
        WHERE e.entity_type = 'CONDITION' GROUP BY 1""")
    ext = {}
    for r in got:
        v = r["value_text"] if r["value_text"] is not None else float(r["value_numeric"])
        ext[(r["appointment_number"], r["factor_code"])] = v
    processed = {r["appointment_number"] for r in got} | {r["appointment_number"] for r in conds}
    truth = truth[truth.appointment_number.isin(processed)]
    rows = []
    for code, col in FIELDS.items():
        tp = fp = fn = 0
        for _, t in truth.iterrows():
            tv = t[col]
            ev = ext.get((t.appointment_number, code))
            has_t = isinstance(tv, str) and tv != ""
            if ev is None:
                fn += has_t
                continue
            if not has_t:
                fp += 1
                continue
            ok = (str(ev) == tv) if isinstance(ev, str) else abs(float(tv) - ev) < 0.051
            tp += ok
            fp += not ok
            fn += not ok
        rows.append({"field": code, "true_values": tp + fn, "extracted": tp + fp,
                     "precision": round(tp / (tp + fp), 3) if tp + fp else None,
                     "recall": round(tp / (tp + fn), 3) if tp + fn else None})
    cmap = {r["appointment_number"]: set(r["codes"].split(";")) for r in conds}
    tp = fp = fn = 0
    for _, t in truth.iterrows():
        tc = set(t.conditions.split(";")) if isinstance(t.conditions, str) and t.conditions else set()
        ec = cmap.get(t.appointment_number, set())
        tp += len(tc & ec); fp += len(ec - tc); fn += len(tc - ec)
    rows.append({"field": "CONDITION (ICD-10)", "true_values": tp + fn, "extracted": tp + fp,
                 "precision": round(tp / (tp + fp), 3), "recall": round(tp / (tp + fn), 3)})
    df = pd.DataFrame(rows)
    print(f"{len(truth)} notes evaluated\n" + df.to_string(index=False))
    out = LAKE / "gold" / "models" / "NLP-RF-1"
    out.mkdir(parents=True, exist_ok=True)
    json.dump({"notes": int(len(truth)), "fields": rows}, open(out / "evaluation.json", "w"), indent=2)


if __name__ == "__main__":
    main()
