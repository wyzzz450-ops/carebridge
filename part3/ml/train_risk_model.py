#!/usr/bin/env python3
"""Model A: person-level type 2 diabetes risk from lifestyle factors (NHANES 2021-2023).

Business use: voluntary prevention outreach and product design (e.g. a diabetes-prevention
benefit), NOT individual pricing or claim decisions (ACA rating rules; report Section 5.6).

Features are only what CareBridge could learn with consent from its app, intake form or a
wearable: age, sex, BMI, waist, smoking, drinking, activity, sleep, depressive symptoms,
income ratio. Lab values (HbA1c) define the label and are never features.

Compares three algorithms with 5-fold stratified cross-validation, picks the best, then
reports on a held-out test set: AUC, Brier score, calibration, permutation importance,
and a fairness audit by sex, age band and race/ethnicity (race is never a feature).
Usage: python3 train_risk_model.py silver/nhanes_adults.csv outputs/
"""
import json
import pickle
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score, roc_curve
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "silver/nhanes_adults.csv")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "outputs")
OUT.mkdir(parents=True, exist_ok=True)
SEED = 7
FEATURES = ["age", "female", "bmi", "waist_cm", "current_smoker", "former_smoker", "drinks_per_day",
            "active_minutes_week", "sedentary_minutes_day", "sleep_hours", "phq9_score", "income_poverty_ratio"]
LABEL = "diabetes"
NICE = {"age": "Age", "female": "Female sex", "bmi": "Body-mass index", "waist_cm": "Waist size",
        "current_smoker": "Current smoker", "former_smoker": "Former smoker", "drinks_per_day": "Drinks per day",
        "active_minutes_week": "Active minutes / week", "sedentary_minutes_day": "Sitting minutes / day",
        "sleep_hours": "Sleep hours", "phq9_score": "Depressive symptoms (PHQ-9)", "income_poverty_ratio": "Income-to-poverty ratio"}
COLORS = ["#2F5D8A", "#C0782F", "#5E8C61", "#8A4F7D"]


def main() -> None:
    df = pd.read_csv(SRC)
    feats = [f for f in FEATURES if f in df and df[f].notna().mean() > 0.5]   # drop columns this cycle lacks
    data = df.dropna(subset=[LABEL]).copy()
    X, y = data[feats], data[LABEL].astype(int)
    print(f"{len(data):,} adults with a diabetes label; prevalence {y.mean():.1%}; features: {feats}")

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
    cv_results = {}
    for name, m in models.items():
        s = cross_val_score(m, X_tr, y_tr, cv=cv, scoring="roc_auc")
        cv_results[name] = {"cv_auc_mean": round(s.mean(), 4), "cv_auc_sd": round(s.std(), 4)}
        print(f"  {name:20s} CV AUC {s.mean():.3f} +/- {s.std():.3f}")
    best_name = max(cv_results, key=lambda k: cv_results[k]["cv_auc_mean"])
    print("Selected:", best_name)

    # fit all on the training split for the test-set comparison and the ROC chart
    test = {}
    fig, ax = plt.subplots(figsize=(5.4, 4.6))
    for i, (name, m) in enumerate(models.items()):
        m.fit(X_tr, y_tr)
        p = m.predict_proba(X_te)[:, 1]
        test[name] = {"test_auc": round(roc_auc_score(y_te, p), 4), "brier": round(brier_score_loss(y_te, p), 4)}
        fpr, tpr, _ = roc_curve(y_te, p)
        ax.plot(fpr, tpr, color=COLORS[i], lw=2, label=f"{name} (AUC {test[name]['test_auc']:.3f})")
    ax.plot([0, 1], [0, 1], ls="--", color="#999999", lw=1)
    ax.set_xlabel("False positive rate"); ax.set_ylabel("True positive rate")
    ax.set_title("Diabetes risk: ROC on held-out test set"); ax.legend(loc="lower right", fontsize=8.5, frameon=False)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout(); fig.savefig(OUT / "risk_roc.png", dpi=170); plt.close(fig)

    best = models[best_name]
    p_te = best.predict_proba(X_te)[:, 1]
    # threshold: top 25% of predicted risk is invited to the prevention programme
    thr = float(np.quantile(p_te, 0.75))

    # calibration
    frac_pos, mean_pred = calibration_curve(y_te, p_te, n_bins=10, strategy="quantile")
    fig, ax = plt.subplots(figsize=(5.0, 4.4))
    ax.plot(mean_pred, frac_pos, marker="o", color=COLORS[0], lw=2, label=best_name)
    ax.plot([0, 1], [0, 1], ls="--", color="#999999", lw=1, label="Perfect calibration")
    ax.set_xlabel("Predicted risk (score)"); ax.set_ylabel("Observed share with diabetes")
    ax.set_title("Calibration (10 risk deciles)"); ax.legend(frameon=False, fontsize=8.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout(); fig.savefig(OUT / "risk_calibration.png", dpi=170); plt.close(fig)

    # permutation importance (what drives the score)
    imp = permutation_importance(best, X_te, y_te, scoring="roc_auc", n_repeats=10, random_state=SEED)
    importance = (pd.DataFrame({"feature": feats, "auc_drop": imp.importances_mean, "sd": imp.importances_std})
                  .sort_values("auc_drop", ascending=True))
    fig, ax = plt.subplots(figsize=(5.6, 4.4))
    ax.barh([NICE.get(f, f) for f in importance.feature], importance.auc_drop, xerr=importance.sd, color=COLORS[0], height=0.6)
    ax.set_xlabel("Drop in test AUC when the feature is shuffled"); ax.set_title("What drives the risk score")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout(); fig.savefig(OUT / "risk_importance.png", dpi=170); plt.close(fig)

    # fairness audit by group (race/ethnicity never used as a feature)
    te = data.loc[idx_te].copy()
    te["score"], te["flagged"] = p_te, (p_te >= thr).astype(int)
    te["age_band"] = pd.cut(te.age, [19, 39, 59, 120], labels=["20-39", "40-59", "60+"])
    te["sex"] = np.where(te.female == 1, "Female", "Male")
    rows = []
    for dim in ("sex", "age_band", "race_eth"):
        for g, sub in te.groupby(dim, observed=True):
            if len(sub) < 40 or sub[LABEL].nunique() < 2:
                continue
            pos = sub[sub[LABEL] == 1]
            rows.append({"dimension": dim, "group": str(g), "n": len(sub), "prevalence": round(sub[LABEL].mean(), 3),
                         "auc": round(roc_auc_score(sub[LABEL], sub.score), 3),
                         "mean_score": round(sub.score.mean(), 3),
                         "true_positive_rate": round(pos.flagged.mean(), 3) if len(pos) else None,
                         "flag_rate": round(sub.flagged.mean(), 3)})
    fairness = pd.DataFrame(rows)
    fairness.to_csv(OUT / "risk_fairness.csv", index=False)
    gaps = {d: {"auc_gap": round(g.auc.max() - g.auc.min(), 3),
                "tpr_gap": round(g.true_positive_rate.max() - g.true_positive_rate.min(), 3)}
            for d, g in fairness.groupby("dimension")}

    # logistic regression odds ratios (interpretable view, per 1 SD)
    lr = models["Logistic regression"]
    coefs = pd.Series(lr[-1].coef_[0], index=feats)
    odds = np.exp(coefs).round(2).sort_values(ascending=False)

    metrics = {
        "model_id": "NHANES-T2D-1", "label": "diabetes (diagnosed or HbA1c >= 6.5%)",
        "data": "NHANES August 2021-August 2023, adults 20+", "rows_with_label": int(len(data)),
        "prevalence": round(float(y.mean()), 4), "features": feats, "cross_validation": cv_results,
        "test_set": test, "selected_model": best_name, "selected_test_auc": test[best_name]["test_auc"],
        "outreach_threshold_top25pct": round(thr, 4),
        "lift_top25pct": round(float(y_te[p_te >= thr].mean() / y_te.mean()), 2),
        "fairness_gaps": gaps, "lr_odds_ratio_per_sd": odds.to_dict(),
        "importance_auc_drop": importance.set_index("feature").auc_drop.round(4).to_dict(),
    }
    json.dump(metrics, open(OUT / "risk_metrics.json", "w"), indent=2)
    with open(OUT / "risk_model.pkl", "wb") as f:
        pickle.dump({"model": best, "features": feats, "threshold": thr}, f)
    print(json.dumps({k: metrics[k] for k in ("selected_model", "test_set", "lift_top25pct", "fairness_gaps")}, indent=2))
    print(fairness.to_string(index=False))


if __name__ == "__main__":
    main()
