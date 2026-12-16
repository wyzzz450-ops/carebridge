#!/usr/bin/env python3
"""Part IV diagrams as SVG: use cases, pipeline process, application design, reference architecture.
Convert with: python3 figures/svg_to_png.py"""
from pathlib import Path
from xml.sax.saxutils import escape

INK, LINE, FONT = "#14213D", "#34495E", "Helvetica,Arial,sans-serif"
OUT = Path(__file__).parent


class Svg:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}">',
                  f'<rect width="{w}" height="{h}" fill="#fff"/>',
                  '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
                  f'<path d="M0,0 L10,5 L0,10 z" fill="{LINE}"/></marker>'
                  '<marker id="o" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto">'
                  f'<path d="M0,0 L10,5 L0,10" fill="none" stroke="{LINE}" stroke-width="1.4"/></marker></defs>']

    def text(self, x, y, s, size=12, weight="normal", anchor="middle", fill=INK, italic=False):
        st = ' font-style="italic"' if italic else ""
        self.o.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" fill="{fill}"{st}>{escape(s)}</text>')

    def lines(self, x, y, rows, size=11.5, bold_first=False, fill=INK, gap=14, anchor="middle"):
        y0 = y - (len(rows) - 1) * gap / 2 + 4
        for i, r in enumerate(rows):
            self.text(x, y0 + i * gap, r, size, "bold" if (bold_first and i == 0) else "normal", anchor, fill)

    def rect(self, x, y, w, h, fill="#fff", rx=7, stroke=LINE, dash=False, sw=1.2):
        d = ' stroke-dasharray="6,4"' if dash else ""
        self.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def box(self, x, y, w, h, rows, fill="#fff", size=11.5, bold_first=True, gap=14):
        self.rect(x, y, w, h, fill)
        self.lines(x + w / 2, y + h / 2, rows, size, bold_first, gap=gap)
        return (x, y, w, h)

    def line(self, x1, y1, x2, y2, dash=False, arrow="a", width=1.3):
        d = ' stroke-dasharray="6,4"' if dash else ""
        m = f' marker-end="url(#{arrow})"' if arrow else ""
        self.o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{LINE}" stroke-width="{width}"{d}{m}/>')

    def path(self, pts, arrow="a", dash=False):
        d = ' stroke-dasharray="6,4"' if dash else ""
        m = f' marker-end="url(#{arrow})"' if arrow else ""
        self.o.append(f'<polyline points="{" ".join(f"{x},{y}" for x, y in pts)}" fill="none" stroke="{LINE}" stroke-width="1.3"{m}{d}/>')

    def save(self, name):
        (OUT / name).write_text("\n".join(self.o + ["</svg>"]))


# ============================================================================ 1. use cases
def use_cases():
    s = Svg(1500, 960)
    s.text(750, 32, "CareBridge application, Part IV: UML use-case diagram", 18, "bold")
    uc = {}

    def actor(x, y, label, system=False):
        if system:
            s.rect(x - 70, y - 28, 140, 56, "#F2F2F2", rx=4)
            s.text(x, y - 9, "«system»", 10, italic=True)
            s.lines(x, y + 9, label.split("|"), 11.5, gap=13)
        else:
            s.o.append(f'<circle cx="{x}" cy="{y-34}" r="10" fill="#fff" stroke="{LINE}" stroke-width="1.4"/>')
            s.line(x, y - 24, x, y + 4, arrow=None); s.line(x - 16, y - 14, x + 16, y - 14, arrow=None)
            s.line(x, y + 4, x - 13, y + 24, arrow=None); s.line(x, y + 4, x + 13, y + 24, arrow=None)
            s.lines(x, y + 44, label.split("|"), 11.5, gap=13)

    def group(x, y, w, h, title, fill):
        s.rect(x, y, w, h, fill, rx=10)
        s.text(x + 12, y + 20, title, 13, "bold", "start")

    def u(key, x, y, label, w=250, h=52, fill="#fff"):
        s.o.append(f'<ellipse cx="{x}" cy="{y}" rx="{w/2}" ry="{h/2}" fill="{fill}" stroke="{LINE}" stroke-width="1.3"/>')
        s.lines(x, y, label.split("|"), 11.2, gap=13)
        uc[key] = (x, y, w / 2)

    s.rect(250, 55, 1000, 890, "#FAFBFD", rx=12)
    s.text(750, 80, "CareBridge web application + data pipeline (one PostgreSQL database)", 14, "bold")
    group(270, 95, 470, 270, "Sell and keep policies", "#EAF1FB")
    u("q1", 505, 150, "UC-Q1 Browse plans and benefits")
    u("q2", 505, 215, "UC-Q2 Request and price a quote|(rate in force on the start date)")
    u("q3", 505, 285, "UC-Q3 Accept: issue policy, parties,|benefits, coverage, first premium")
    u("q4", 505, 342, "UC-Q4 Decline or let a quote expire", h=38)
    group(760, 95, 470, 270, "Rates (actuarial)", "#FBF3E4")
    u("r1", 995, 160, "UC-R1 View the rate card in force|on any date")
    u("r2", 995, 230, "UC-R2 Review evidence: claim trend,|member mix by county segment")
    u("r3", 995, 305, "UC-R3 File and publish a rate|revision (dated, explained)")
    group(270, 385, 470, 250, "Care and member self-service", "#EAF6EE")
    u("b1", 505, 435, "UC-B1 Find a doctor with open slots")
    u("b2", 505, 495, "UC-B2 Book or cancel a visit|(no double booking)")
    u("m1", 505, 560, "UC-M1 See account, visits, claims,|quotes, activity and own health data")
    u("m2", 505, 615, "UC-M2 Give or withdraw analytics consent", h=34, w=290)
    group(760, 385, 470, 540, "Data pipeline and model governance", "#F1ECF9")
    u("p1", 995, 440, "UC-P1 Land a file or a visit note|(public data, EHR export)")
    u("p2", 995, 510, "UC-P2 Ingest: hash, version, quality|check, catalog (bronze)")
    u("p3", 995, 580, "UC-P3 Extract risk factors from notes|(NLP-RF-1, consent checked)")
    u("p4", 995, 650, "UC-P4 Retrain a model when its|training data changed")
    u("p5", 995, 720, "UC-P5 Review and approve a model|(champion vs challenger, fairness)")
    u("p6", 995, 790, "UC-P6 Score consented members|with the APPROVED model")
    u("p7", 995, 860, "UC-P7 Check drift; log every run|(insight.pipeline_run)")
    group(270, 655, 470, 270, "Insight and operations", "#F6F6F6")
    u("i1", 505, 710, "UC-I1 County health segments with|CareBridge members")
    u("i2", 505, 780, "UC-I2 Prevention outreach list|(HIGH band, consented)")
    u("i3", 505, 850, "UC-I3 Claims dashboard by month|and plan")

    def assoc(ax, ay, key):
        x, y, rx = uc[key]
        ex = x - rx if ax < x else x + rx
        s.line(ax, ay, ex, y, arrow=None, width=1.1)

    def inc(a, b, label="«include»"):
        x1, y1, _ = uc[a]; x2, y2, _ = uc[b]
        s.line(x1, y1 + 24, x2, y2 - 24, dash=True, arrow="o", width=1.1)
        s.text(x1 + 70, (y1 + y2) / 2 + 4, label, 10, italic=True, anchor="start")

    actor(110, 190, "Member or|prospect")
    actor(110, 520, "Member")
    actor(110, 800, "Care manager")
    actor(1390, 210, "Actuary")
    actor(1390, 700, "Model approver|(named staff)")
    actor(1390, 480, "Watcher /|scheduler", system=True)
    actor(1390, 880, "EHR / CDC|data feeds", system=True)
    for k in ("q1", "q2", "q3", "q4"):
        assoc(140, 200, k)
    for k in ("b1", "b2", "m1", "m2"):
        assoc(140, 530, k)
    for k in ("i1", "i2", "i3"):
        assoc(140, 810, k)
    for k in ("r1", "r2", "r3"):
        assoc(1360, 220, k)
    assoc(1360, 710, "p5")
    for k in ("p2", "p3", "p4", "p6", "p7"):
        assoc(1320, 480, k)
    assoc(1320, 880, "p1")
    inc("q2", "q3", "«extend»")
    inc("p5", "p6", "«precedes»")
    s.save("fig_p4_use_cases.svg")


# ============================================================================ 2. pipeline process
def pipeline_process():
    s = Svg(1700, 820)
    s.text(850, 30, "Data-driven pipeline: process model (BPMN-style). One run = one row in insight.pipeline_run", 17, "bold")
    lanes = [("Data feeds / EHR", "#F4F4F4"), ("Pipeline (pipeline/run.py)", "#EFEAF8"),
             ("Database (PostgreSQL)", "#EAF1FB"), ("Model approver (web app)", "#FBF3E4")]
    LY, LH = 50, 185
    for i, (t, c) in enumerate(lanes):
        s.rect(10, LY + i * LH, 1680, LH - 8, c, rx=6)
        s.o.append(f'<text x="30" y="{LY + i * LH + LH / 2}" font-size="13" font-weight="bold" fill="{INK}" '
                   f'transform="rotate(-90 30 {LY + i * LH + LH / 2})" text-anchor="middle">{escape(t)}</text>')

    def cy(l):
        return LY + l * LH + (LH - 8) / 2

    def task(x, l, rows, w=150, h=74):
        y = cy(l) - h / 2
        s.box(x, y, w, h, rows, "#fff", 10.8, gap=13)
        return (x, y, w, h)

    def gw(x, l, label, r=26):
        y = cy(l)
        s.o.append(f'<polygon points="{x},{y-r} {x+r},{y} {x},{y+r} {x-r},{y}" fill="#fff" stroke="{LINE}" stroke-width="1.3"/>')
        s.text(x, y + 5, "×", 18, "bold")
        s.lines(x, y - r - 16, label.split("|"), 10.5, gap=12)
        return x, y

    def ev(x, l, kind, label):
        y = cy(l)
        sw = 3 if kind == "end" else 1.4
        s.o.append(f'<circle cx="{x}" cy="{y}" r="17" fill="#fff" stroke="{LINE}" stroke-width="{sw}"/>')
        s.lines(x, y + 36, label.split("|"), 10.5, gap=12)
        return x, y

    # lane 0
    e0 = ev(70, 0, "start", "file lands in|landing/")
    t_land = task(120, 0, ["New delivery", "NHANES .xpt, PLACES .csv,", "visit notes .txt"], w=170)
    # lane 1
    trg = task(120, 1, ["Trigger", "watcher (file event),", "schedule, button"], w=150)
    ing = task(300, 1, ["Ingest", "SHA-256 vs catalog;", "copy to bronze/v=hash;", "quality check"], w=160, h=86)
    g1 = gw(510, 1, "new notes?")
    nlp = task(570, 1, ["NLP-RF-1", "extract values + spans;", "skip if no consent"], w=160)
    g2 = gw(790, 1, "training files of a|model family changed?")
    ret = task(850, 1, ["Retrain family", "silver table -> 3", "algorithms, CV, audit"], w=160)
    gate = gw(1070, 1, "quality gate|passed?")
    sc = task(1270, 1, ["Score members", "APPROVED model,", "consent, >=3 inputs", "incl. body size"], w=160, h=86)
    dr = task(1470, 1, ["Drift check", "PSI per input vs", "training deciles"], w=140)
    # lane 2
    dbA = task(300, 2, ["lake.data_asset", "lake.asset_lineage"], w=160, h=56)
    dbN = task(570, 2, ["lake.document, document_entity,", "ods.patient_risk_factor"], w=200, h=56)
    dbM = task(880, 2, ["model_registry: VALIDATED", "or DRAFT; model_version_info,", "model_training_asset"], w=200, h=66)
    dbS = task(1270, 2, ["insight.patient_risk_score", "trigger: APPROVED model", "+ ANALYTICS consent"], w=180, h=66)
    log = task(1470, 2, ["insight.pipeline_run", "steps + summary"], w=150, h=56)
    endE = ev(1655, 2, "end", "run|logged")
    # lane 3
    rev = task(1000, 3, ["Review challenger", "AUC vs champion,", "fairness gaps"], w=160)
    apv = task(1210, 3, ["Approve with note", "VALIDATED->APPROVED;", "champion -> RETIRED"], w=170)
    s.text(1400, cy(3) + 60, "a human decision: no model scores anyone without it", 11, italic=True, anchor="start")

    def R(b): return b[0] + b[2], b[1] + b[3] / 2
    def Lp(b): return b[0], b[1] + b[3] / 2
    def T(b): return b[0] + b[2] / 2, b[1]
    def Bm(b): return b[0] + b[2] / 2, b[1] + b[3]
    s.line(e0[0] + 17, e0[1], t_land[0], cy(0))
    s.line(*Bm(t_land), *T(trg))
    s.line(*R(trg), *Lp(ing))
    s.line(*R(ing), g1[0] - 26, g1[1])
    s.line(*Bm(ing), *T(dbA))
    s.line(g1[0] + 26, g1[1], nlp[0], cy(1)); s.text(548, cy(1) - 6, "yes", 10)
    s.path([(g1[0], g1[1] + 26), (g1[0], cy(1) + 60), (g2[0], cy(1) + 60), (g2[0], g2[1] + 26)]); s.text(520, cy(1) + 56, "no", 10)
    s.line(*Bm(nlp), *T(dbN))
    s.line(*R(nlp), g2[0] - 26, g2[1])
    s.line(g2[0] + 26, g2[1], ret[0], cy(1)); s.text(828, cy(1) - 6, "yes", 10)
    s.path([(g2[0], g2[1] - 26), (g2[0], cy(1) - 70), (sc[0] + 40, cy(1) - 70), (sc[0] + 40, sc[1])]); s.text(1000, cy(1) - 74, "no: keep the approved model", 10)
    s.line(*R(ret), gate[0] - 26, gate[1])
    s.path([(gate[0], gate[1] + 26), (gate[0], cy(2) - 50), (980, cy(2) - 50), (980, dbM[1])]); s.text(1080, cy(1) + 46, "yes: VALIDATED / no: DRAFT", 10, anchor="start")
    s.path([(dbM[0] + dbM[2], cy(2) + 10), (1080, cy(2) + 10), (1080, rev[1])])
    s.line(*R(rev), *Lp(apv))
    s.path([(apv[0] + apv[2], cy(3)), (1458, cy(3)), (1458, cy(1) + 30), (sc[0] + sc[2], cy(1) + 30)], dash=True)
    s.text(1466, cy(3) - 10, "approval starts a scoring run", 10.5, anchor="start")
    s.line(gate[0] + 26, gate[1], sc[0], cy(1)); s.text(1170, cy(1) - 6, "continue", 10)
    s.line(sc[0] + 50, sc[1] + sc[3], sc[0] + 50, dbS[1])
    s.line(*R(sc), *Lp(dr))
    s.line(*Bm(dr), *T(log))
    s.line(*R(log), endE[0] - 17, endE[1])
    s.save("fig_p4_pipeline_process.svg")


# ============================================================================ 3. application design
def app_design():
    s = Svg(1500, 680)
    s.text(750, 30, "Application design: layers, and where each optimisation lives", 17, "bold")
    col = [("Presentation", "#F4F4F4"), ("API + use cases", "#EAF1FB"), ("Persistence (ORM)", "#EFEAF8"),
           ("Connectivity", "#F4F4F4"), ("Database + lake", "#EAF6EE")]
    y = 55
    rows = [
        ("Browser single-page app", ["app/static/index.html + app.js: 7 tabs (quote, doctors, account, claims,",
                                     "insights, pipeline and models, rates). Shows SQL statements per request."]),
        ("Flask JSON API + use-case layer", ["app/server.py: one ORM Session = one transaction per request; commit on 2xx,",
                                             "rollback on error; SQLSTATE -> HTTP (23505/23P01 -> 409, check -> 422).",
                                             "app/services.py: one function per business transaction (UC-Q, UC-R, UC-B, UC-M, UC-P)."]),
        ("cborm (our ORM)", ["Declarative models (carebridge/models.py, 30 classes) | Session: identity map, unit of work,",
                             "dirty tracking (UPDATE only changed columns) | relationships: lazy or selectin (one IN query)",
                             "| query builder with bind parameters | statement log -> X-SQL-Statements header"]),
        ("cbdb (DB-API-style driver)", ["psycopg2 when installed; otherwise libpq via ctypes (PQexecParams: server-side",
                                        "parameters, no string-built SQL) | type decoding (numeric, dates, json, arrays) | per-thread connections"]),
        ("PostgreSQL 16 (Supabase or local) + data_lake/", ["ods / ref / lake / ext / insight schemas (Parts II-IV) | constraints, triggers, EXCLUDE, partial unique",
                                                            "indexes enforce the rules | materialized views, partitions, indexes (Part III) | files: landing -> bronze -> silver -> gold"]),
    ]
    for i, ((name, desc), (lab, fill)) in enumerate(zip(rows, col)):
        h = 98
        s.rect(20, y, 200, h, fill)
        s.lines(120, y + h / 2, [lab], 13, True)
        s.rect(240, y, 900, h, "#fff")
        s.text(255, y + 24, name, 13.5, "bold", "start")
        for j, d in enumerate(desc):
            s.text(255, y + 46 + j * 17, d, 11.5, anchor="start")
        if i < 4:
            s.line(690, y + h, 690, y + h + 24)
        y += h + 24
    # pipeline column
    s.rect(1170, 55, 310, 466, "#F1ECF9")
    s.text(1325, 80, "Pipeline module (pipeline/)", 13.5, "bold")
    for j, t in enumerate(["python -m pipeline run | watch | approve", "| score | status", "",
                           "run.py: ingest, NLP, retrain, score,", "drift, run log; advisory lock so", "only one run at a time",
                           "nlp.py: NLP-RF-1 rules with spans", "ml.py: Model A (3 algorithms, CV,", "fairness) and Model B (K-means)",
                           "prepare_nhanes.py: bronze -> silver", "", "Writes in bulk: one INSERT ... SELECT", "FROM unnest(arrays) per table",
                           "Registers models through the ORM", "(unit of work, one transaction)"]):
        s.text(1185, 108 + j * 18, t, 11.3, anchor="start")
    s.path([(1325, 521), (1325, 600), (1140, 600)])
    s.text(1330, 560, "same cbdb / cborm", 11, anchor="start")
    s.save("fig_p4_app_design.svg")


# ============================================================================ 4. reference architecture
def ref_arch():
    s = Svg(1700, 845)
    s.text(850, 30, "CareBridge reference architecture, final (Part IV): target on Azure, implemented on PostgreSQL + Python", 16, "bold")
    for x, w, t, c in [(250, 270, "DATA", "#E8E8E8"), (530, 270, "INFORMATION", "#DCE6F2"),
                       (810, 500, "KNOWLEDGE", "#E6DDF3"), (1320, 360, "WISDOM (decisions)", "#F6EBD6")]:
        s.rect(x, 46, w, 24, c, rx=4, stroke=c)
        s.text(x + w / 2, 63, t, 12, "bold")
    s.text(130, 63, "DIKW view", 12, "bold")
    TOP, LH = 82, 560
    lanes = [(20, 210, "Sources", "#F4F4F4", "business view"), (250, 270, "Ingest + lake", "#EFEAF8", "ADLS Gen2 | built: data_lake/ folders"),
             (530, 270, "Process + learn", "#F4F4F4", "Azure ML | built: pipeline/ (sklearn)"),
             (810, 500, "Serve: PostgreSQL", "#EAF1FB", "Azure DB for PostgreSQL | built: Supabase / local 16"),
             (1320, 360, "Decide and act", "#FBF3E4", "applications + people")]
    for x, w, t, c, sub in lanes:
        s.rect(x, TOP, w, LH, c, rx=10, stroke="#9aa5b1", sw=1)
        s.text(x + w / 2, TOP + 22, t, 13.5, "bold")
        s.text(x + w / 2, TOP + 39, sub, 10.5, fill="#2F3A4A")
    B = {}
    def bx(k, x, y, w, h, rows, fill="#fff"):
        B[k] = s.box(x, y, w, h, rows, fill, 10.8, gap=13)
    bx("s1", 35, 135, 180, 60, ["Member app", "quotes, bookings, consent"])
    bx("s2", 35, 210, 180, 60, ["Providers / EHR", "visit notes (text)"])
    bx("s3", 35, 285, 180, 60, ["Claims system", "claims, items, diagnoses"])
    bx("s4", 35, 360, 180, 74, ["Public data", "CDC NHANES 2021-23,", "CDC PLACES 2025"])
    bx("s5", 35, 450, 180, 60, ["Actuarial", "rate revisions"])
    bx("l1", 265, 135, 240, 70, ["landing/", "deliveries as they arrive;", "watched for new files"])
    bx("l2", 265, 225, 240, 84, ["bronze/  (immutable)", "copy per content hash v=sha;", "quality PASSED / QUARANTINED", "catalog: lake.data_asset"])
    bx("l3", 265, 330, 240, 70, ["silver/", "nhanes_adults per run;", "lineage: lake.asset_lineage"])
    bx("l4", 265, 420, 240, 84, ["gold/", "model.pkl, metrics, fairness,", "NLP evaluation, benchmarks;", "artifact URI + SHA in registry"])
    bx("p1", 545, 135, 240, 70, ["NLP-RF-1", "notes -> risk factors", "with spans + confidence"])
    bx("p2", 545, 225, 240, 84, ["Retrain on change", "T2D-LIFESTYLE (RF / GB / LR),", "COUNTY-SEG (K-means);", "quality gate, champion vs challenger"])
    bx("p3", 545, 330, 240, 70, ["Score + drift", "approved model only;", "PSI per input"])
    bx("p4", 545, 420, 240, 70, ["Run log + lock", "insight.pipeline_run;", "one run at a time"])
    bx("d1", 825, 135, 230, 84, ["ods (operational)", "party, quote, policy, rate book,", "rate_revision, appointment,", "claim, consent, risk factors"])
    bx("d2", 825, 235, 230, 70, ["insight", "model_registry, risk scores,", "segments, pipeline_run"])
    bx("d3", 1065, 235, 230, 70, ["lake (catalog)", "data_asset, document,", "document_entity, lineage"])
    bx("d4", 1065, 135, 230, 84, ["ref / ext", "codes, counties (3,144),", "rating areas, indicators"])
    bx("d5", 825, 320, 470, 84, ["Physical design (Part III) + Part IV", "partitions, 40+ indexes (B-tree, partial, BRIN, GIN trigram), 4 materialized views,",
                                 "ix_claim_policy_party, ix_prf_document, ix_risk_score_latest; v_member_activity, v_latest_risk"], "#F7FAFE")
    bx("d6", 825, 420, 470, 84, ["Rules in the database", "EXCLUDE (no overlapping rates/addresses), partial unique (no double booking),",
                                 "deferred trigger (policy has an owner), score trigger (APPROVED model + consent),", "CHECKs (approval needs approver + fairness report)"], "#F7FAFE")
    bx("d7", 825, 520, 470, 70, ["Application access", "Flask API -> use cases -> cborm ORM (identity map, unit of work, selectin)", "-> cbdb (libpq / psycopg2, bind parameters only)"], "#F7FAFE")
    bx("w1", 1335, 135, 330, 70, ["Sell and issue policies", "quote priced from the rate in force;", "policy in one transaction"])
    bx("w2", 1335, 220, 330, 70, ["File rates with evidence", "claim trend + member segment mix;", "dated revisions, old quotes keep prices"])
    bx("w3", 1335, 305, 330, 70, ["Book care", "doctor directory, live slots,", "no double booking"])
    bx("w4", 1335, 390, 330, 84, ["Prevention outreach (not pricing)", "HIGH band of consented members;", "member sees own data and score,", "can withdraw consent"])
    bx("w5", 1335, 490, 330, 70, ["Model approval (human)", "named approver, note, fairness review;", "champion retired on approval"])
    for a, b in [("s1", "d1"), ("s3", "d1"), ("s5", "d1")]:
        pass
    s.line(215, 240, 265, 170); s.line(215, 397, 265, 255)
    s.line(385, 205, 385, 225); s.line(385, 309, 385, 330); s.line(385, 400, 385, 420)
    s.line(505, 260, 545, 170); s.line(505, 365, 545, 267); s.line(505, 455, 545, 455, dash=True)
    s.line(785, 170, 825, 177); s.line(785, 267, 825, 265); s.line(785, 365, 825, 285)
    s.path([(215, 165), (240, 165), (240, 620), (800, 620), (800, 555), (825, 555)])
    s.text(520, 614, "transactions through the web application (Flask + ORM)", 10.5)
    for yy in (170, 255, 340, 432, 525):
        s.line(1295, 555, 1335, yy)
    # governance band
    s.rect(20, 655, 1660, 175, "#FFF8E6", rx=10, stroke="#C9A227")
    s.text(850, 678, "Governance (applies to every layer)", 14, "bold")
    gov = [("Data quality", ["hash + format checks at ingest,", "quarantine, quality gate before a", "model is VALIDATED; NLP accuracy", "measured (synthetic + challenge set)"]),
           ("Loss / leakage prevention", ["bronze is append-only (versions kept);", "PHI only in ods/lake, never in public", "training data; bind parameters only;", "least-privilege roles (Supabase RLS)"]),
           ("Lifecycle", ["landing -> bronze -> silver -> gold;", "old partitions detached; models", "DRAFT -> VALIDATED -> APPROVED", "-> RETIRED, history kept"]),
           ("Bias and fairness", ["AUC and TPR by sex, age band,", "race/ethnicity on every version;", "race never a feature; imputation", "bias rule (needs body size)"]),
           ("Accountability + transparency", ["named approver + note in the registry;", "run log with every step; member sees", "inputs used and the source words", "of each extracted value"]),
           ("Limits on decision power", ["scores only offer prevention support;", "never pricing, underwriting or claims;", "rates use age, tobacco, area only;", "consent withdrawal deletes scores"])]
    w = 1640 / 6
    for i, (t, rows) in enumerate(gov):
        x = 30 + i * w
        s.rect(x, 692, w - 10, 125, "#fff")
        s.text(x + (w - 10) / 2, 714, t, 12, "bold")
        for j, r in enumerate(rows):
            s.text(x + (w - 10) / 2, 740 + j * 17, r, 10.6)
    s.save("fig_p4_reference_architecture.svg")


if __name__ == "__main__":
    use_cases(); pipeline_process(); app_design(); ref_arch()
    print("svg written")
