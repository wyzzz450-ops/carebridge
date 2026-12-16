#!/usr/bin/env python3
"""Bronze -> silver: build one analysis table from the NHANES August 2021-August 2023 files.

One row per adult participant (age 20+) with
  * the factors from the brief's chronic-disease diagram that an insurer's app could know
    (age, sex, BMI, waist, smoking, drinking, physical activity, sleep, depressive symptoms,
    income relative to poverty), and
  * outcome labels: diabetes (diagnosed, or HbA1c >= 6.5%), hypertension, high cholesterol,
    cardiovascular disease.
Race/ethnicity is kept ONLY for the fairness audit; it is never a model feature.

Used by the pipeline (pipeline/run.py) as build_silver(src_dir, out_csv); unchanged logic from Part III.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SRC = Path("data")
OUT = Path("silver/nhanes_adults.csv")
NA_CODES = [7, 9, 77, 99, 777, 999, 7777, 9999, 77777, 99999]


def load(name: str, cols=None) -> pd.DataFrame:
    path = next((p for p in SRC.glob("*") if p.name.upper().endswith(f"{name}.XPT")), None)
    if path is None:
        print(f"  missing {name}.xpt - skipped")
        return pd.DataFrame(columns=["SEQN"])
    df = pd.read_sas(path, format="xport")
    df.columns = [c.upper() for c in df.columns]
    num = df.select_dtypes("number").columns
    df[num] = df[num].round(6)          # SAS transport stores 0 as 5.4e-79; make it a real 0
    keep = ["SEQN"] + [c for c in (cols or df.columns) if c in df.columns and c != "SEQN"]
    missing = [c for c in (cols or []) if c not in df.columns]
    print(f"  {name}: {len(df):,} rows" + (f"; not in this cycle: {missing}" if missing else ""))
    return df[keep]


def clean(s: pd.Series, codes=NA_CODES) -> pd.Series:
    return s.where(~s.isin(codes))


def first_present(df, names):
    for n in names:
        if n in df.columns:
            return df[n]
    return pd.Series(np.nan, index=df.index)


def build_silver(src, out) -> pd.DataFrame:
    global SRC, OUT
    SRC, OUT = Path(src), Path(out)
    print("Reading NHANES files from", SRC)
    demo = load("DEMO_L", ["RIAGENDR", "RIDAGEYR", "RIDRETH3", "INDFMPIR", "WTMEC2YR", "SDMVPSU", "SDMVSTRA"])
    ghb = load("GHB_L", ["LBXGH"])
    bmx = load("BMX_L", ["BMXBMI", "BMXWAIST"])
    bpx = load("BPXO_L", ["BPXOSY1", "BPXOSY2", "BPXOSY3", "BPXODI1", "BPXODI2", "BPXODI3"])
    tch = load("TCHOL_L", ["LBXTC"])
    diq = load("DIQ_L", ["DIQ010"])
    bpq = load("BPQ_L", ["BPQ020", "BPQ080", "BPQ101D"])
    mcq = load("MCQ_L", ["MCQ160B", "MCQ160C", "MCQ160D", "MCQ160E", "MCQ160F", "MCQ220", "MCQ010"])
    smq = load("SMQ_L", ["SMQ020", "SMQ040"])
    alq = load("ALQ_L", ["ALQ111", "ALQ121", "ALQ130"])
    paq = load("PAQ_L", ["PAD680", "PAD790Q", "PAD790U", "PAD800", "PAD810Q", "PAD810U", "PAD820"])
    slq = load("SLQ_L", ["SLD012", "SLD013"])
    dpq = load("DPQ_L", [f"DPQ0{i}0" for i in range(1, 10)])

    df = demo
    for part in (ghb, bmx, bpx, tch, diq, bpq, mcq, smq, alq, paq, slq, dpq):
        df = df.merge(part, on="SEQN", how="left")
    df = df[df["RIDAGEYR"] >= 20].copy()

    out = pd.DataFrame({"seqn": df["SEQN"].astype(int)})
    # ---- unchangeable factors
    out["age"] = df["RIDAGEYR"]
    out["female"] = (df["RIAGENDR"] == 2).astype(int)
    # ---- hard-to-change factor (living standard)
    out["income_poverty_ratio"] = df["INDFMPIR"]
    # ---- changeable factors
    out["bmi"] = df["BMXBMI"]
    out["waist_cm"] = df["BMXWAIST"]
    smq020, smq040 = clean(df.get("SMQ020")), clean(df.get("SMQ040"))
    out["current_smoker"] = np.where(smq020 == 2, 0, np.where(smq040.isin([1, 2]), 1, np.where(smq040 == 3, 0, np.nan)))
    out["former_smoker"] = np.where((smq020 == 1) & (smq040 == 3), 1, np.where(smq020.notna(), 0, np.nan))
    drinks = clean(first_present(df, ["ALQ130"]))
    never_drank = clean(first_present(df, ["ALQ111"])) == 2
    none_past_year = clean(first_present(df, ["ALQ121"])) == 0      # drank before, not in the last 12 months
    out["drinks_per_day"] = np.where(never_drank | none_past_year, 0, drinks)
    # leisure-time moderate + vigorous minutes per week (PAD790/810 frequency x PAD800/820 minutes)
    def weekly(freq_col, unit_col, min_col):
        f, u, m = clean(first_present(df, [freq_col])), first_present(df, [unit_col]), clean(first_present(df, [min_col]))
        u = u.astype(str).str.strip().str.upper().str.replace("B'", "").str.replace("'", "")
        per_week = f * u.map({"D": 7, "W": 1, "M": 12 / 52, "Y": 1 / 52}).astype(float)
        return (per_week * m).fillna(0).where(f.notna() | (f == 0), np.nan)
    pa = weekly("PAD790Q", "PAD790U", "PAD800").fillna(0) + weekly("PAD810Q", "PAD810U", "PAD820").fillna(0)
    # a delivery without the activity file (PAQ_L) gives no activity data at all: keep it missing, not 0
    out["active_minutes_week"] = pa.where(df["PAD790Q"].notna()) if "PAD790Q" in df else np.nan
    out["sedentary_minutes_day"] = clean(first_present(df, ["PAD680"]), [7777, 9999])
    sl_wd, sl_we = first_present(df, ["SLD012"]), first_present(df, ["SLD013"])
    out["sleep_hours"] = (5 * sl_wd + 2 * sl_we) / 7
    dp = df[[c for c in df.columns if c.startswith("DPQ0") and c != "DPQ100"]].apply(lambda s: clean(s, [7, 9]))
    out["phq9_score"] = dp.sum(axis=1, min_count=9)            # depressive symptoms (emotional status)
    # ---- clinical measures (labels / descriptive only, not features of the lifestyle model)
    out["hba1c"] = df["LBXGH"]
    sys_bp = df[[c for c in ["BPXOSY1", "BPXOSY2", "BPXOSY3"] if c in df]].mean(axis=1)
    dia_bp = df[[c for c in ["BPXODI1", "BPXODI2", "BPXODI3"] if c in df]].mean(axis=1)
    out["systolic_bp"], out["diastolic_bp"] = sys_bp, dia_bp
    out["total_cholesterol"] = df.get("LBXTC")
    # ---- outcome labels
    told_dm = clean(df.get("DIQ010"))
    out["diabetes"] = np.where((told_dm == 1) | (df["LBXGH"] >= 6.5), 1,
                               np.where(told_dm.isin([2, 3]) & df["LBXGH"].notna(), 0, np.nan))
    told_bp = clean(first_present(df, ["BPQ020"]))
    out["hypertension"] = np.where((told_bp == 1) | (sys_bp >= 140) | (dia_bp >= 90), 1,
                                   np.where(told_bp == 2, 0, np.nan))
    told_chol = clean(first_present(df, ["BPQ080", "BPQ101D"]))
    out["high_cholesterol"] = np.where((told_chol == 1) | (out["total_cholesterol"] >= 240), 1,
                                       np.where(told_chol == 2, 0, np.nan))
    cvd_cols = [c for c in ["MCQ160B", "MCQ160C", "MCQ160D", "MCQ160E", "MCQ160F"] if c in df]
    cvd = df[cvd_cols].apply(clean)
    out["cardiovascular"] = np.where((cvd == 1).any(axis=1), 1, np.where((cvd == 2).all(axis=1), 0, np.nan))
    out["obesity"] = np.where(out["bmi"] >= 30, 1, np.where(out["bmi"].notna(), 0, np.nan))
    # ---- fairness audit and survey design (never model features)
    out["race_eth"] = df["RIDRETH3"].map({1: "Mexican American", 2: "Other Hispanic", 3: "Non-Hispanic White",
                                          4: "Non-Hispanic Black", 6: "Non-Hispanic Asian", 7: "Other/Multi"})
    out["exam_weight"] = df["WTMEC2YR"]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False)
    print(f"  wrote {OUT.name}: {len(out):,} adults, {out.shape[1]} columns")
    return out


if __name__ == "__main__":
    build_silver(sys.argv[1], sys.argv[2])
