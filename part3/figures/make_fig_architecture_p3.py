#!/usr/bin/env python3
"""Hand-laid SVG of the CareBridge reference architecture (Figure 8 in the report)."""
W, H = 1700, 745
FONT = "Helvetica,Arial,sans-serif"
INK, LINE = "#14213D", "#34495E"
out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">',
       f'<rect width="{W}" height="{H}" fill="#fff"/>',
       '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
       f'<path d="M0,0 L10,5 L0,10 z" fill="{LINE}"/></marker></defs>']


def text(x, y, s, size=12, weight="normal", anchor="middle", fill=INK):
    out.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" fill="{fill}">{s}</text>')


def box(x, y, w, h, lines, fill="#fff", bold_first=True, size=11.5):
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" fill="{fill}" stroke="{LINE}" stroke-width="1.2"/>')
    n = len(lines)
    y0 = y + h / 2 - (n - 1) * 7.5 + 4
    for i, s in enumerate(lines):
        text(x + w / 2, y0 + i * 15, s, size, "bold" if (i == 0 and bold_first) else "normal")
    return (x, y, w, h)


def lane(x, y, w, h, title, fill, sub=None):
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="#9aa5b1" stroke-width="1"/>')
    text(x + w / 2, y + 22, title, 13.5, "bold")
    if sub:
        text(x + w / 2, y + 39, sub, 11, fill="#2F3A4A")


def arrow(x1, y1, x2, y2, dash=False, label=None):
    d = ' stroke-dasharray="5,4"' if dash else ""
    out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{LINE}" stroke-width="1.3" marker-end="url(#a)"{d}/>')
    if label:
        text((x1 + x2) / 2, (y1 + y2) / 2 - 5, label, 10.5, fill="#2F3A4A")


def R(b):  # right-middle
    return b[0] + b[2], b[1] + b[3] / 2


def L(b):
    return b[0], b[1] + b[3] / 2


text(W / 2, 30, "CareBridge reference architecture, Part III: target on Azure, implemented on Supabase + BigQuery", 16, "bold")
# DIKW ribbon
for x, w, s, c in [(250, 270, "DATA", "#E8E8E8"), (530, 250, "INFORMATION", "#DCE6F2"),
                   (790, 520, "KNOWLEDGE", "#E6DDF3"), (1320, 360, "WISDOM (decisions)", "#F6EBD6")]:
    out.append(f'<rect x="{x}" y="48" width="{w}" height="24" rx="4" fill="{c}"/>')
    text(x + w / 2, 65, s, 12, "bold")
text(130, 65, "DIKW view", 12, "bold")

TOP, LH = 85, 515
lane(20, TOP, 210, LH, "Sources", "#F4F4F4", "business view")
lane(250, TOP, 270, LH, "Ingest + data lake", "#EFEAF8", "ADLS Gen2 | built: Supabase Storage")
lane(530, TOP, 250, LH, "Process + learn", "#F4F4F4", "Azure ML | built: scikit-learn, BigQuery ML")
lane(790, TOP, 520, LH, "Serve: PostgreSQL (Azure | built: Supabase)", "#EAF1FB", "partitions, materialized views, 40+ indexes")
lane(1320, TOP, 360, LH, "Decide", "#FBF3E4", "who uses the knowledge")

s1 = box(35, 140, 180, 62, ["CareBridge app", "bookings, claims,", "quotes and enrolment"])
s2 = box(35, 222, 180, 62, ["App documents", "visit notes, intake forms,", "wearable exports, PDFs"])
s3 = box(35, 304, 180, 62, ["Public health data", "CDC PLACES, NHANES", "2021-23, BRFSS, CDI"])
s4 = box(35, 386, 180, 62, ["Social &amp; environment", "ACS, EPA AirData,", "USDA Food Atlas, RUCC"])
s5 = box(35, 468, 180, 62, ["Synthetic patients", "Synthea (no real PHI)"])

ing = box(265, 140, 240, 50, ["Ingest: batch + stream", "files; wearable / quote events"])
b = box(265, 230, 240, 70, ["BRONZE", "raw files, immutable,", "checksummed"], "#F7F4FC")
sv = box(265, 340, 240, 70, ["SILVER", "typed, FIPS-keyed tables;", "de-identified text"], "#F7F4FC")
g = box(265, 450, 240, 70, ["GOLD", "features, forecasts,", "model cards"], "#F7F4FC")

p1 = box(545, 230, 220, 62, ["Curation", "quality rules Q1-Q6,", "quarantine on failure"])
p2 = box(545, 312, 220, 62, ["BigQuery analytics", "reshape, correlate,", "BigQuery ML k-means + logit"])
p3 = box(545, 450, 220, 70, ["Model training", "diabetes risk (NHANES);", "county segments (PLACES)"])

o1 = box(805, 140, 240, 70, ["ods", "party, visits, insurance,", "quotes, rate book"])
o2 = box(1055, 140, 240, 70, ["ref + ext", "code sets, county &amp; state", "indicators (from silver)"])
o3 = box(805, 340, 240, 70, ["Materialized views", "directory, claim months,", "features, county profile"])
o4 = box(1055, 450, 240, 70, ["insight", "model registry, risk scores,", "county segments"])
o5 = box(805, 450, 240, 70, ["insight.v_patient_features", "ods + ext + factors,", "consented members only"], "#fff")

u1 = box(1340, 140, 320, 62, ["Quote and enrol", "price from rate book: age, tobacco,", "rating area, family size only"])
u2 = box(1340, 230, 320, 62, ["Product design &amp; rate review", "by county segment / rating area"])
u3 = box(1340, 320, 320, 62, ["Prevention outreach", "top-risk consented members, human review"])
u4 = box(1340, 410, 320, 62, ["Dashboards, claims forecasting", "&amp; provider network planning"])

for s in (s2, s3, s4, s5):
    arrow(*R(s), ing[0], ing[1] + ing[3] / 2 + 8)
out.append(f'<polyline points="215,190 245,212 790,212 805,195" fill="none" stroke="{LINE}" stroke-width="1.3" marker-end="url(#a)"/>')
arrow(385, 190, 385, 230)
arrow(*R(b), *L(p1)); arrow(R(b)[0], R(b)[1] + 15, *L(p2))
arrow(p1[0], p1[1] + 50, sv[0] + sv[2], sv[1] + 15)
arrow(*L(p2), sv[0] + sv[2], sv[1] + 45)
arrow(385, 410, 385, 450, label="")
arrow(*R(g), *L(p3))
arrow(sv[0] + sv[2], sv[1] + 10, o2[0] + 30, o2[1] + o2[3], label="load ext")
arrow(*R(p3), *L(o5))
arrow(o5[0] + o5[2], o5[1] + 35, *L(o4), label="")
arrow(925, 210, 925, 340, dash=True)
text(990, 280, "refreshed hourly /", 10.5, fill="#2F3A4A")
text(990, 294, "nightly / per release", 10.5, fill="#2F3A4A")
arrow(o1[0] + 60, o1[1] + o1[3], o5[0] + 60, o5[1], dash=True)
arrow(o2[0] + 120, o2[1] + o2[3], o5[0] + o5[2] - 20, o5[1], dash=True)
arrow(*R(o2), u1[0], u1[1] + 40)
arrow(o1[0] + o1[2], o1[1] + 55, u2[0], u2[1] + 30)
arrow(o4[0] + o4[2], o4[1] + 10, u3[0], u3[1] + 40)
arrow(o4[0] + o4[2], o4[1] + 30, u4[0], u4[1] + 40)
arrow(o4[0] + o4[2], o4[1] + 5, u1[0], u1[1] + 55)

# infrastructure note inside Decide lane
text(1500, 525, "Target: Azure (Data Factory, Event Hubs,", 11, fill="#2F3A4A")
text(1500, 540, "Databricks, Azure ML, PostgreSQL).", 11, fill="#2F3A4A")
text(1500, 555, "Built: Supabase + BigQuery sandbox", 11, fill="#2F3A4A")

# governance band
out.append(f'<rect x="20" y="620" width="{W-40}" height="105" rx="10" fill="#34495E"/>')
text(W / 2, 645, "Governance across every layer (keeps the lake from becoming a data swamp)", 14, "bold", fill="#fff")
items = [("Metadata", "Microsoft Purview catalog,", "lake.data_asset, lineage"),
         ("Quality", "rules Q1-Q6, quarantine,", "provenance on every value"),
         ("Security &amp; privacy", "Entra ID, RBAC + ACLs, Key Vault,", "encryption, HIPAA retention"),
         ("Consent", "data_use_consent checked by", "views and triggers"),
         ("Responsible AI", "model registry, fairness report,", "human approval, no health-status rating")]
for i, (h, a, c) in enumerate(items):
    x = 40 + i * 328
    text(x + 160, 673, h, 12.5, "bold", fill="#fff")
    text(x + 160, 691, a, 11, fill="#E8EEF5")
    text(x + 160, 706, c, 11, fill="#E8EEF5")
out.append("</svg>")
open("fig_reference_architecture_p3.svg", "w").write("\n".join(out))
