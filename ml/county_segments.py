#!/usr/bin/env python3
"""Model B: county health-risk segments from CDC PLACES (unsupervised, K-means + PCA).

Business use: decide where to offer which product (e.g. a diabetes-prevention or
smoking-cessation benefit), how to plan the provider network, and which rating areas need a
rate review. Area-level only: no individual is scored.

Steps: pivot PLACES to one row per county -> standardize behaviour and outcome measures ->
choose k by silhouette (k = 3..8) -> K-means -> profile segments -> PCA map.
Outputs a CSV for ext/insight and SQL to load segments into the database.
Usage: python3 county_segments.py places_county_2025.csv outputs/
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "places_county_2025.csv")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "outputs")
OUT.mkdir(parents=True, exist_ok=True)
SEED = 7
BEHAVIOUR = ["CSMOKING", "BINGE", "LPA", "SLEEP", "OBESITY", "DEPRESSION"]
OUTCOME = ["DIABETES", "CHD", "COPD", "BPHIGH", "HIGHCHOL", "CANCER"]
ACCESS = ["ACCESS2", "CHECKUP"]
NAMES = {"CSMOKING": "smoking", "BINGE": "binge drinking", "LPA": "inactivity", "SLEEP": "short sleep",
         "OBESITY": "obesity", "DEPRESSION": "depression", "DIABETES": "diabetes", "CHD": "heart disease",
         "COPD": "COPD", "BPHIGH": "high BP", "HIGHCHOL": "high cholesterol", "CANCER": "cancer",
         "ACCESS2": "uninsured", "CHECKUP": "checkups"}
COLORS = ["#2F5D8A", "#C0782F", "#5E8C61", "#8A4F7D", "#B5463C", "#6B7B8C", "#C9A227", "#3E8E9E"]


def main() -> None:
    raw = pd.read_csv(SRC, dtype=str)
    raw.columns = [c.lower() for c in raw.columns]
    raw["locationid"] = raw["locationid"].str.zfill(5)
    if "datavaluetypeid" in raw:                       # compare counties on age-adjusted rates, not crude ones
        raw = raw[raw.datavaluetypeid == "AgeAdjPrv"]
    raw["data_value"] = pd.to_numeric(raw.data_value, errors="coerce")
    raw["totalpopulation"] = pd.to_numeric(raw.totalpopulation.str.replace(",", ""), errors="coerce")
    wide = raw.pivot_table(index=["locationid", "locationname", "stateabbr"], columns="measureid",
                           values="data_value", aggfunc="first").reset_index()
    pop = raw.groupby("locationid").totalpopulation.first()
    wide["population"] = wide.locationid.map(pop)
    cols = [c for c in BEHAVIOUR + OUTCOME + ACCESS if c in wide]
    wide = wide.dropna(subset=cols)
    print(f"{len(wide):,} counties x {len(cols)} measures: {cols}")

    Z = StandardScaler().fit_transform(wide[cols])
    sil = {}
    for k in range(3, 9):
        km = KMeans(k, n_init=20, random_state=SEED).fit(Z)
        sil[k] = round(silhouette_score(Z, km.labels_, sample_size=min(3000, len(Z)), random_state=SEED), 4)
    # prefer the smallest k within 0.01 of the best silhouette (simpler segments for the business)
    best_sil = max(sil.values())
    k = min(kk for kk, v in sil.items() if v >= best_sil - 0.01)
    km = KMeans(k, n_init=50, random_state=SEED).fit(Z)
    wide["segment"] = km.labels_
    wide["distance"] = np.linalg.norm(Z - km.cluster_centers_[km.labels_], axis=1).round(4)
    print("silhouette by k:", sil, "-> k =", k)

    # order segments from healthiest to least healthy by mean diabetes prevalence, name them
    order = wide.groupby("segment").DIABETES.mean().sort_values().index.tolist()
    remap = {old: new for new, old in enumerate(order)}
    wide["segment"] = wide.segment.map(remap)
    prof = wide.groupby("segment")[cols].mean().round(1)
    prof["counties"] = wide.groupby("segment").size()
    prof["population_m"] = (wide.groupby("segment").population.sum() / 1e6).round(1)
    national = wide[cols].mean()
    labels = {}
    for s, row in prof.iterrows():
        z = (row[cols] - national) / wide[cols].std()
        hi = [c for c in z.sort_values(ascending=False).index if z[c] > 0.5][:3]
        lo = [c for c in z.sort_values().index if z[c] < -0.5][:2]
        parts = []
        if lo:
            parts.append("lower " + ", ".join(NAMES[c] for c in lo))
        if hi:
            parts.append("higher " + ", ".join(NAMES[c] for c in hi))
        text = "; ".join(parts) if parts else "near national average"
        labels[s] = text[0].upper() + text[1:]
    prof.insert(0, "label", prof.index.map(labels))
    wide["segment_label"] = wide.segment.map(labels)
    prof.to_csv(OUT / "county_segment_profile.csv")
    wide.to_csv(OUT / "county_segments.csv", index=False)

    # PCA map coloured by segment
    pcs = PCA(2, random_state=SEED).fit(Z)
    P = pcs.transform(Z)
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    for s in sorted(wide.segment.unique()):
        m = (wide.segment == s).values
        ax.scatter(P[m, 0], P[m, 1], s=7, alpha=0.6, color=COLORS[s % len(COLORS)], label=f"S{s}: {labels[s]}")
    ax.set_xlabel(f"PC1 ({pcs.explained_variance_ratio_[0]:.0%} of variance)")
    ax.set_ylabel(f"PC2 ({pcs.explained_variance_ratio_[1]:.0%})")
    ax.set_title("US counties by health-risk profile (K-means segments)")
    ax.legend(fontsize=7, frameon=False, loc="best", markerscale=2)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout(); fig.savefig(OUT / "county_segments_pca.png", dpi=170); plt.close(fig)

    # heat map of segment profiles (z-scores vs national county mean)
    zprof = ((prof[cols] - national) / wide[cols].std()).astype(float)
    fig, ax = plt.subplots(figsize=(7.2, 0.55 * k + 1.6))
    im = ax.imshow(zprof.values, cmap="RdBu_r", vmin=-2, vmax=2, aspect="auto")
    ax.set_xticks(range(len(cols)), [NAMES[c] for c in cols], rotation=45, ha="right", fontsize=8)
    ax.set_yticks(range(k), [f"S{s} ({int(prof.loc[s, 'counties'])} counties)" for s in prof.index], fontsize=8)
    for i in range(k):
        for j in range(len(cols)):
            ax.text(j, i, f"{prof.iloc[i][cols[j]]:.0f}", ha="center", va="center", fontsize=7,
                    color="white" if abs(zprof.iloc[i, j]) > 1.2 else "#14213D")
    ax.set_title("Segment profiles: mean prevalence %, colour = distance from national county mean", fontsize=9)
    fig.colorbar(im, ax=ax, fraction=0.025, pad=0.02, label="z-score")
    fig.tight_layout(); fig.savefig(OUT / "county_segment_heatmap.png", dpi=170); plt.close(fig)

    json.dump({"model_id": "PLACES-KMEANS-1", "counties": int(len(wide)), "measures": cols, "silhouette_by_k": sil,
               "k": int(k), "pca_variance": [round(float(v), 3) for v in pcs.explained_variance_ratio_],
               "segments": {int(s): {"label": labels[s], "counties": int(prof.loc[s, "counties"]),
                                     "population_m": float(prof.loc[s, "population_m"])} for s in prof.index}},
              open(OUT / "county_metrics.json", "w"), indent=2)
    print(prof.to_string())


if __name__ == "__main__":
    main()
