"""Model training used by the pipeline. Same methods as Part III (ml/train_risk_model.py and
ml/county_segments.py), refactored into functions that return everything the registry needs.

Model A  T2D-LIFESTYLE  person-level 3-year type 2 diabetes risk from lifestyle factors (NHANES)
Model B  COUNTY-SEG     county health-risk segments from CDC PLACES (K-means)
"""
from __future__ import annotations

import hashlib
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score, silhouette_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SEED = 7
FEATURES = ["age", "female", "bmi", "waist_cm", "current_smoker", "former_smoker", "drinks_per_day",
            "active_minutes_week", "sedentary_minutes_day", "sleep_hours", "phq9_score", "income_poverty_ratio"]
LABEL = "diabetes"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def train_t2d(silver_csv: Path, out_dir: Path) -> dict:
    """Train, select and audit Model A. Writes model.pkl, fairness.csv, metrics.json to out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(silver_csv)
    feats = [f for f in FEATURES if f in df and df[f].notna().mean() > 0.5]     # drop what this delivery lacks
    data = df.dropna(subset=[LABEL]).copy()
    X, y = data[feats], data[LABEL].astype(int)
    models = {
        "Logistic regression": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                             LogisticRegression(max_iter=2000, class_weight="balanced")),
        "Random forest": make_pipeline(SimpleImputer(strategy="median"),
                                       RandomForestClassifier(n_estimators=400, min_samples_leaf=20, class_weight="balanced",
                                                              random_state=SEED, n_jobs=-1)),
        "Gradient boosting": HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=15,
                                                            l2_regularization=1.0, class_weight="balanced", random_state=SEED),
    }
    X_tr, X_te, y_tr, y_te, idx_tr, idx_te = train_test_split(X, y, data.index, test_size=0.25, stratify=y, random_state=SEED)
    cv = StratifiedKFold(5, shuffle=True, random_state=SEED)
    cv_res, test = {}, {}
    for name, m in models.items():
        s = cross_val_score(m, X_tr, y_tr, cv=cv, scoring="roc_auc")
        cv_res[name] = round(float(s.mean()), 4)
        m.fit(X_tr, y_tr)
        p = m.predict_proba(X_te)[:, 1]
        test[name] = {"test_auc": round(float(roc_auc_score(y_te, p)), 4), "brier": round(float(brier_score_loss(y_te, p)), 4)}
    best_name = max(cv_res, key=cv_res.get)
    best = models[best_name]
    p_te = best.predict_proba(X_te)[:, 1]
    hi = float(np.quantile(p_te, 0.75))            # top 25% of risk -> HIGH (outreach)
    mid = float(np.quantile(p_te, 0.50))           # above median -> MODERATE

    te = data.loc[idx_te].copy()
    te["score"], te["flagged"] = p_te, (p_te >= hi).astype(int)
    te["age_band"] = pd.cut(te.age, [19, 39, 59, 120], labels=["20-39", "40-59", "60+"])
    te["sex"] = np.where(te.female == 1, "Female", "Male")
    rows = []
    for dim in ("sex", "age_band", "race_eth"):
        for g, sub in te.groupby(dim, observed=True):
            if len(sub) < 40 or sub[LABEL].nunique() < 2:
                continue
            pos = sub[sub[LABEL] == 1]
            rows.append({"dimension": dim, "group": str(g), "n": int(len(sub)),
                         "prevalence": round(float(sub[LABEL].mean()), 3),
                         "auc": round(float(roc_auc_score(sub[LABEL], sub.score)), 3),
                         "true_positive_rate": round(float(pos.flagged.mean()), 3) if len(pos) else None,
                         "flag_rate": round(float(sub.flagged.mean()), 3)})
    fair = pd.DataFrame(rows)
    fair.to_csv(out_dir / "fairness.csv", index=False)
    gaps = {d: {"auc_gap": round(float(g.auc.max() - g.auc.min()), 3),
                "tpr_gap": round(float(g.true_positive_rate.max() - g.true_positive_rate.min()), 3)}
            for d, g in fair.groupby("dimension")}
    # reference distributions of each feature, kept for drift checks when the model is used
    ref = {f: [round(float(q), 3) for q in np.nanquantile(X_tr[f], np.linspace(0, 1, 11))] for f in feats}
    metrics = {"selected": best_name, "test_auc": test[best_name]["test_auc"], "brier": test[best_name]["brier"],
               "cv_auc": cv_res, "test": test, "rows": int(len(data)), "prevalence": round(float(y.mean()), 4),
               "lift_top25": round(float(y_te[p_te >= hi].mean() / y_te.mean()), 2),
               "thresholds": {"HIGH": round(hi, 4), "MODERATE": round(mid, 4)}, "fairness_gaps": gaps,
               "feature_deciles": ref}
    with open(out_dir / "model.pkl", "wb") as f:
        pickle.dump({"model": best, "features": feats, "thresholds": metrics["thresholds"]}, f)
    json.dump(metrics, open(out_dir / "metrics.json", "w"), indent=2)
    return {"features": feats, "metrics": metrics, "rows": int(len(data)),
            "artifact": out_dir / "model.pkl", "fairness": fair}


BEHAVIOUR = ["CSMOKING", "BINGE", "LPA", "SLEEP", "OBESITY", "DEPRESSION"]
OUTCOME = ["DIABETES", "CHD", "COPD", "BPHIGH", "HIGHCHOL", "CANCER"]
ACCESS = ["ACCESS2", "CHECKUP"]
NAMES = {"CSMOKING": "smoking", "BINGE": "binge drinking", "LPA": "inactivity", "SLEEP": "short sleep",
         "OBESITY": "obesity", "DEPRESSION": "depression", "DIABETES": "diabetes", "CHD": "heart disease",
         "COPD": "COPD", "BPHIGH": "high BP", "HIGHCHOL": "high cholesterol", "CANCER": "cancer",
         "ACCESS2": "uninsured", "CHECKUP": "checkups"}


def segment_counties(places_csv: Path, out_dir: Path) -> dict:
    """Model B. Returns the segment profiles and county assignments (also written to out_dir)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = pd.read_csv(places_csv, dtype=str)
    raw.columns = [c.lower() for c in raw.columns]
    raw["locationid"] = raw["locationid"].str.zfill(5)
    if "datavaluetypeid" in raw:
        raw = raw[raw.datavaluetypeid == "AgeAdjPrv"]
    raw["data_value"] = pd.to_numeric(raw.data_value, errors="coerce")
    raw["totalpopulation"] = pd.to_numeric(raw.totalpopulation.str.replace(",", ""), errors="coerce")
    wide = raw.pivot_table(index=["locationid", "locationname", "stateabbr"], columns="measureid",
                           values="data_value", aggfunc="first").reset_index()
    wide["population"] = wide.locationid.map(raw.groupby("locationid").totalpopulation.first())
    cols = [c for c in BEHAVIOUR + OUTCOME + ACCESS if c in wide]
    excluded = int(len(wide) - len(wide.dropna(subset=cols)))
    wide = wide.dropna(subset=cols)
    Z = StandardScaler().fit_transform(wide[cols])
    sil = {}
    for k in range(3, 9):
        km = KMeans(k, n_init=20, random_state=SEED).fit(Z)
        sil[k] = round(float(silhouette_score(Z, km.labels_, sample_size=min(3000, len(Z)), random_state=SEED)), 4)
    best_sil = max(sil.values())
    k = min(kk for kk, v in sil.items() if v >= best_sil - 0.01)
    km = KMeans(k, n_init=50, random_state=SEED).fit(Z)
    wide["segment"] = km.labels_
    wide["distance"] = np.linalg.norm(Z - km.cluster_centers_[km.labels_], axis=1).round(4)
    order = wide.groupby("segment").DIABETES.mean().sort_values().index.tolist()
    wide["segment"] = wide.segment.map({old: new for new, old in enumerate(order)})
    prof = wide.groupby("segment")[cols].mean().round(1)
    prof["counties"] = wide.groupby("segment").size()
    prof["population_m"] = (wide.groupby("segment").population.sum() / 1e6).round(1)
    national, sd = wide[cols].mean(), wide[cols].std()
    labels = {}
    for s, row in prof.iterrows():
        z = (row[cols] - national) / sd
        hi = [c for c in z.sort_values(ascending=False).index if z[c] > 0.5][:3]
        lo = [c for c in z.sort_values().index if z[c] < -0.5][:2]
        parts = (["lower " + ", ".join(NAMES[c] for c in lo)] if lo else []) + \
                (["higher " + ", ".join(NAMES[c] for c in hi)] if hi else [])
        text = "; ".join(parts) if parts else "near national average"
        labels[int(s)] = text[0].upper() + text[1:]
    profiles = [{"segment_no": int(s), "segment_label": labels[int(s)], "counties": int(prof.loc[s, "counties"]),
                 "population_m": float(prof.loc[s, "population_m"]),
                 "mean_profile": {c: float(prof.loc[s, c]) for c in cols}} for s in prof.index]
    assign = wide[["locationid", "segment", "distance"]].rename(columns={"locationid": "county_fips"})
    assign.to_csv(out_dir / "county_segments.csv", index=False)
    metrics = {"k": int(k), "silhouette_by_k": sil, "silhouette": sil[k], "counties": int(len(wide)),
               "excluded_counties": excluded, "measures": cols}
    with open(out_dir / "model.pkl", "wb") as f:
        pickle.dump({"kmeans": km, "measures": cols}, f)
    json.dump({**metrics, "segments": profiles}, open(out_dir / "metrics.json", "w"), indent=2)
    return {"features": cols, "metrics": metrics, "rows": int(len(wide)), "artifact": out_dir / "model.pkl",
            "profiles": profiles, "assign": assign}
