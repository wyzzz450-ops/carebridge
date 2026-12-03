#!/usr/bin/env python3
"""Bar chart of 09_benchmark.sql results (local PostgreSQL 16 run, test volume from 08)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

rows = [  # (label, with design ms, without ms) -- Supabase run, 1 Dec 2026 (screenshot G)
    ("Q1 Patient visit history [P10]", 0.02, 5.25),
    ("Q2 Open cardiology slots [P5][P6][P11]", 0.14, 12.75),
    ("Q3 Claims in one week, BRIN [P7]", 5.22, 3.63),
    ("Q4 Monthly claims dashboard [P11]", 0.10, 214.94),
    ("Q5 Feature rows for scoring [P11]", 4.03, 37.96),
    ("Q6 Quote funnel, one month [P1]", 2.78, 14.41),
    ("Q7 Fuzzy name search, trigram [P8]", 0.07, 10.86),
    ("Q8 Nightly quote expiry [P9]", 0.26, 3.21),
]
rows = rows[::-1]
fig, ax = plt.subplots(figsize=(7.6, 4.4))
y = range(len(rows))
ax.barh([i + 0.2 for i in y], [r[2] for r in rows], height=0.38, color="#B9C3CF", label="Without the design choice")
ax.barh([i - 0.2 for i in y], [r[1] for r in rows], height=0.38, color="#2F5D8A", label="With the design choice")
for i, r in enumerate(rows):
    ratio = r[2] / r[1]
    ax.text(max(r[1], r[2]) * 1.25, i, f"{ratio:,.0f}x faster" if ratio >= 1.5 else "no gain at test volume",
            va="center", fontsize=8, color="#14213D" if ratio >= 1.5 else "#B5463C")
ax.set_xscale("log")
ax.set_xlim(0.005, 3000)
ax.set_yticks(list(y), [r[0] for r in rows], fontsize=8.5)
ax.set_xlabel("Best of 3 runs, milliseconds (log scale)")
ax.set_title("Physical design benchmark on Supabase (09_benchmark.sql)", fontsize=10.5)
ax.legend(frameon=False, fontsize=8.5, loc="lower right")
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
fig.tight_layout()
fig.savefig("fig_benchmark.png", dpi=180)
print("ok")
