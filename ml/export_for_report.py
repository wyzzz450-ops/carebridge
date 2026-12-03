#!/usr/bin/env python3
"""Collect model outputs into outputs/report_inputs.json for report/build_report.js."""
import json
import sys
from pathlib import Path

import pandas as pd

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "outputs")
risk = json.load(open(OUT / "risk_metrics.json"))
seg = json.load(open(OUT / "county_metrics.json"))
fair = pd.read_csv(OUT / "risk_fairness.csv")
prof = pd.read_csv(OUT / "county_segment_profile.csv")
cols = ["DIABETES", "OBESITY", "CSMOKING", "LPA", "DEPRESSION", "ACCESS2"]
json.dump({
    "risk": risk,
    "fairness": fair.where(fair.notna(), None).to_dict("records"),
    "county": seg,
    "segments": [{"segment": int(r["segment"]), "label": r["label"], "counties": int(r["counties"]),
                  "population_m": float(r["population_m"]), **{c: float(r[c]) for c in cols if c in r}}
                 for _, r in prof.iterrows()],
    "silver": json.load(open(OUT / "silver_summary.json")) if (OUT / "silver_summary.json").exists() else None,
}, open(OUT / "report_inputs.json", "w"), indent=1)
print("wrote", OUT / "report_inputs.json")
