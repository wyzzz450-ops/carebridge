#!/usr/bin/env python3
"""Hand-written notes in wording the generator never uses: an honest check of NLP-RF-1 on unseen phrasing.

The synthetic notes come from templates the rules were written for, so the extractor scores perfectly on
them. These 12 notes were written separately, the way clinicians actually write, to show where the rules
break. Usage: python3 tools/nlp_challenge.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline.nlp import extract  # noqa: E402

H = "Appointment: X-{n}\nPatient ID: 1\nVisit date: 2026-12-01\n\n"
CASES = [
    ("Pt is a non-smoker. BMI 27.3. Jogs 3 times weekly, 45 min each.",
     {"SMOKING_STATUS": "NEVER", "BMI": 27.3, "ACTIVE_MINUTES": 135}),
    ("Quit tobacco 10 yrs ago. Body mass index: 33. Waist 109cm.",
     {"SMOKING_STATUS": "FORMER", "BMI": 33.0, "WAIST_CM": 109}),
    ("Smokes 1 ppd. Sleeping 5-6 hours, wakes often. Wt 92 kg, BMI 30.1.",
     {"SMOKING_STATUS": "CURRENT", "SLEEP_HOURS": 5.5, "BMI": 30.1}),
    ("Former smoker. Exercises 150 minutes per week. No alcohol.",
     {"SMOKING_STATUS": "FORMER", "ACTIVE_MINUTES": 150, "ALCOHOL_USE": 0}),
    ("Denies tobacco use. Sleeps about 7 hours a night. BMI: 24.8 kg/m2. Waist circumference 86 cm.",
     {"SMOKING_STATUS": "NEVER", "SLEEP_HOURS": 7.0, "BMI": 24.8, "WAIST_CM": 86}),
    ("Father had T2DM. Walks dog daily ~20 min. BMI 29.",
     {"FAMILY_HISTORY": "Y", "ACTIVE_MINUTES": 140, "BMI": 29.0}),
    ("FHx: mother - diabetes. Current smoker, 10 cigarettes/day. Alcohol: 4 drinks per week.",
     {"FAMILY_HISTORY": "Y", "SMOKING_STATUS": "CURRENT", "ALCOHOL_USE": 4}),
    ("Patient states she never smoked. Gets ~8h sleep. A1c 6.1, consistent with prediabetes.",
     {"SMOKING_STATUS": "NEVER", "SLEEP_HOURS": 8.0}),
    ("No family history of diabetes. Sedentary job, no regular exercise. BMI 35.6.",
     {"FAMILY_HISTORY": "N", "ACTIVE_MINUTES": 0, "BMI": 35.6}),
    ("Ex-smoker since 2015. Drinks 2 glasses of wine nightly (~14/week). Waist 101 cm.",
     {"SMOKING_STATUS": "FORMER", "ALCOHOL_USE": 14, "WAIST_CM": 101}),
    ("Says he gets around 6 hours of sleep. BMI 26.4. Plays soccer twice a week (90 min).",
     {"SLEEP_HOURS": 6.0, "BMI": 26.4, "ACTIVE_MINUTES": 180}),
    ("Hx of smoking, stopped last year. Sleep: ~6.5 hrs/night. BMI 31.",
     {"SMOKING_STATUS": "FORMER", "SLEEP_HOURS": 6.5, "BMI": 31.0}),
]


def main():
    tp = fp = fn = 0
    per = {}
    misses = []
    for i, (txt, want) in enumerate(CASES, 1):
        got = {e.code: (e.value_text if e.value_text is not None else e.value_numeric)
               for e in extract(H.format(n=i) + "Subjective: " + txt).entities if e.entity_type == "RISK_FACTOR"}
        for k, v in want.items():
            g = got.get(k)
            ok = g is not None and (g == v if isinstance(v, str) else abs(float(g) - v) < 0.051)
            d = per.setdefault(k, [0, 0])
            d[0] += ok
            d[1] += 1
            tp += ok
            fn += not ok
            if not ok:
                misses.append(f"note {i}: {k} expected {v}, got {g}")
        for k in got:
            if k not in want:
                fp += 1
                misses.append(f"note {i}: unexpected {k}={got[k]}")
            elif got[k] is not None and not (got[k] == want[k] if isinstance(want[k], str) else abs(float(got[k]) - want[k]) < 0.051):
                fp += 1
    res = {"notes": len(CASES), "values": tp + fn, "found_correctly": tp, "recall": round(tp / (tp + fn), 3),
           "precision": round(tp / (tp + fp), 3) if tp + fp else None,
           "recall_by_field": {k: f"{a}/{b}" for k, (a, b) in sorted(per.items())}, "misses": misses}
    print(json.dumps(res, indent=2))
    out = Path(__file__).resolve().parents[1] / "data_lake" / "gold" / "models" / "NLP-RF-1"
    out.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(out / "challenge_set.json", "w"), indent=2)


if __name__ == "__main__":
    main()
