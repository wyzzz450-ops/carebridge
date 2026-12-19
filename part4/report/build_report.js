// Builds CareBridge_Final_Report.docx (docx-js). Run: node build_report.js
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun, AlignmentType,
  HeadingLevel, WidthType, ShadingType, BorderStyle, LevelFormat, PageOrientation, PageBreak,
  Footer, PageNumber, TableOfContents, ExternalHyperlink,
} = require("docx");

const ROOT = path.join(__dirname, "..");
const NAVY = "14213D", GREY = "556070", LINE = "B7C0CC", HEAD_FILL = "E8EDF4";
const FONT = "Calibri";

// ---------- inline markup: **bold**, `code` ----------
function runs(text, base = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), ...base }));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ text: t.slice(2, -2), bold: true, ...base }));
    else out.push(new TextRun({ text: t.slice(1, -1), font: "Consolas", size: (base.size || 22) - 2, ...base, }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), ...base }));
  return out;
}
const P = (t, opts = {}) => new Paragraph({ children: runs(t, opts.run || {}), spacing: { after: 120 }, ...opts.para });
const H1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] });
const H2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] });
const H3 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(t)] });
const B = (t, level = 0) => new Paragraph({ numbering: { reference: "bullets", level }, children: runs(t), spacing: { after: 60 } });
let numInst = 0;
const NL = () => { numInst += 1; return []; };
const N = (t) => new Paragraph({ numbering: { reference: "numbers", level: 0, instance: numInst }, children: runs(t), spacing: { after: 60 } });
const Caption = (t) => new Paragraph({ children: [new TextRun({ text: t, italics: true, size: 19, color: GREY })], spacing: { before: 60, after: 200 } });
const Break = () => new Paragraph({ children: [new PageBreak()] });

function Code(lines) {
  return lines.map((l, i) => new Paragraph({
    children: [new TextRun({ text: l === "" ? " " : l, font: "Consolas", size: 17 })],
    shading: { type: ShadingType.CLEAR, fill: "F3F5F8", color: "auto" },
    spacing: { after: 0, line: 240 }, indent: { left: 120, right: 120 },
    ...(i === lines.length - 1 ? { spacing: { after: 160 } } : {}),
  }));
}

const border = { style: BorderStyle.SINGLE, size: 4, color: LINE };
const borders = { top: border, bottom: border, left: border, right: border };
function Tbl(headers, rows, widths, opts = {}) {
  const noHead = headers === null;
  const total = widths.reduce((a, b) => a + b, 0);
  const size = opts.size || 18;
  const cell = (t, w, head, fill) => new TableCell({
    width: { size: w, type: WidthType.DXA }, borders,
    shading: head ? { type: ShadingType.CLEAR, fill: HEAD_FILL, color: "auto" } : (fill ? { type: ShadingType.CLEAR, fill, color: "auto" } : undefined),
    margins: { top: 50, bottom: 50, left: 90, right: 90 },
    children: String(t).split("\n").map((line) => new Paragraph({ children: runs(line, { size, bold: head || undefined }), spacing: { after: 0 } })),
  });
  return new Table({
    width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: [
      ...(noHead ? [] : [new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, widths[i], true)) })]),
      ...rows.map((r) => new TableRow({ children: r.map((c, i) => cell(c, widths[i], !!(opts.firstColFill && i === 0), opts.fill && opts.fill(r))) })),
    ],
  });
}
const Gap = () => new Paragraph({ children: [], spacing: { after: 120 } });

function Img(file, wPx, hPx, widthIn) {
  const w = widthIn * 96, h = w * hPx / wPx;
  return new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120, after: 0 }, keepNext: true,
    children: [new ImageRun({ type: "png", data: fs.readFileSync(path.join(ROOT, file)), transformation: { width: w, height: h } })] });
}
function Note(t) {
  return new Table({ width: { size: 10080, type: WidthType.DXA }, columnWidths: [10080], rows: [new TableRow({ children: [
    new TableCell({ width: { size: 10080, type: WidthType.DXA }, borders: { top: border, bottom: border, left: { style: BorderStyle.SINGLE, size: 24, color: NAVY }, right: border },
      shading: { type: ShadingType.CLEAR, fill: "F3F5F8", color: "auto" }, margins: { top: 90, bottom: 90, left: 160, right: 160 },
      children: [new Paragraph({ children: runs(t, { size: 20 }), spacing: { after: 0 } })] })] })] });
}
function Todo(t) {
  return new Table({ width: { size: 10080, type: WidthType.DXA }, columnWidths: [10080], rows: [new TableRow({ children: [
    new TableCell({ width: { size: 10080, type: WidthType.DXA }, borders,
      shading: { type: ShadingType.CLEAR, fill: "FFF4C2", color: "auto" }, margins: { top: 90, bottom: 90, left: 160, right: 160 },
      children: [new Paragraph({ children: runs(t, { size: 20 }), spacing: { after: 0 } })] })] })] });
}
const Link = (text, url) => new ExternalHyperlink({ link: url, children: [new TextRun({ text, style: "Hyperlink", size: 19 })] });
const Ref = (n, label, url) => new Paragraph({ spacing: { after: 60 }, children: [new TextRun({ text: `[${n}] ${label}. `, size: 19 }), Link(url, url)] });



// =========================================================================================
// CareBridge Project Part IV (final) - content
// =========================================================================================
const GH = "https://github.com/wyzzz450-ops/carebridge";
const BENCH = JSON.parse(fs.readFileSync(path.join(ROOT, "data_lake", "gold", "benchmarks", "p4_benchmark.json"), "utf8"));
const NLPCH = JSON.parse(fs.readFileSync(path.join(ROOT, "data_lake", "gold", "models", "NLP-RF-1", "challenge_set.json"), "utf8"));
const NLPEV = JSON.parse(fs.readFileSync(path.join(ROOT, "data_lake", "gold", "models", "NLP-RF-1", "evaluation.json"), "utf8"));
const ms = (x) => Number(x).toFixed(x < 1 ? 3 : 1) + " ms";

const cover = [
  new Paragraph({ children: [new TextRun({ text: "DATABASE SYSTEMS · PROJECT PART IV (FINAL) · DATA-DRIVEN WORKFLOW APPLICATION, ML PIPELINE AND FINAL ARCHITECTURE", bold: true, size: 20, color: GREY })], spacing: { after: 240 } }),
  new Paragraph({ children: [new TextRun({ text: "CareBridge", bold: true, size: 52, color: NAVY })], spacing: { after: 60 } }),
  new Paragraph({ children: [new TextRun({ text: "A working application on our database: quotes become policies, rates are revised with evidence, visits are booked, and a pipeline turns new files and visit notes into approved, governed risk scores", size: 28, color: NAVY })], spacing: { after: 300 } }),
  Tbl(null, [
    ["Course", "CSCI-GA.2433-001, Database Systems, Prof. Jean-Claude Franchitti"],
    ["Team", "Lalit Dev Jakher (lj2692), Kaung Khant Sein (kks9886), Yunzhen Wu (yw9965)"],
    ["Due", "December 18, 2026"],
    ["Software (Parts I-IV)", GH + "  (folders part1/ to part4/; see Appendix A)"],
    ["Builds on", "Part I conceptual model; Part II logical schema, lake and Supabase deployment; Part III physical design, quote workflow, two ML models and the reference architecture"],
    ["In this archive", "This report (Word); the full Part IV source tree (sql/, carebridge/, pipeline/, app/, tools/, figures/) with README; the zip mirrors the part4/ folder of the repository"],
  ], [2200, 7880], { size: 20, firstColFill: true }),
  Gap(),
  new Paragraph({ children: [new TextRun({ text: "Contents", bold: true, size: 26, color: NAVY })], spacing: { before: 200, after: 100 } }),
  ...["1. What Part IV asks and what we built", "2. Business use cases and processes (Figures 1 and 2)", "3. Application design (Figure 3)",
      "4. The data-driven module: pipeline, unstructured data and re-training", "5. The end-to-end application, with screenshots",
      "6. Query optimization, denormalization and ORM optimizations", "7. Final reference architecture and governance (Figure 4)",
      "8. Limits, honest notes and next steps", "Appendix A. Repository, archive contents and how to run", "Appendix B. API of the web application",
      "Appendix C. How Parts I-III lead to Part IV", "Appendix D. Every screen of the application", "References"].map((t) => new Paragraph({ children: [new TextRun({ text: t, size: 21 })], spacing: { after: 40 } })),
  Break(),
];

// -----------------------------------------------------------------------------------------
const s1 = [
  H1("1. What Part IV asks and what we built"),
  P("Parts I-III designed CareBridge: a health-insurance and care-booking business whose operational data (members, policies, rates, visits, claims) sits next to a data lake of public health data, with models that inform products, rates and prevention. Part IV makes it run. Everything below works against one PostgreSQL database built from our own SQL files, and every number in this report comes from that database or from the logs of the programs we wrote."),
  Tbl(["Requirement in the brief", "Where", "What we delivered"], [
    ["1. Select, design and implement business use cases for a data-driven, workflow-based application (e.g. quotes and policies; products and rates updated on an ongoing basis)", "Sections 2, 5", "34 use cases in eight groups: quote to policy, rate revisions with evidence, care search and booking (visit type, paying with insurance, rescheduling), member self-service with consent, the data pipeline with model approval, insight, sign-in with five roles, and a dashboard per role. All are implemented and shown working"],
    ["2. Document the use cases, the processes and the application design", "Sections 2, 3", "UML use-case diagram (Figure 1), BPMN-style pipeline process (Figure 2), model life cycle, layered application design (Figure 3), API list (Appendix B)"],
    ["3. A data-driven program module that uses the ML model, manages the pipeline for unstructured data and re-trains seamlessly when the data changes", "Section 4", "pipeline/: change detection by content hash, versioned bronze copies, NLP on visit notes, re-training only of the model whose files changed, quality gate, champion vs challenger, human approval, scoring, drift check, run log; runs on a file watcher, a schedule or a button"],
    ["4. An end-to-end workflow application using a database connectivity framework, integrating module 3; extra credit for an ORM", "Sections 3, 5", "Flask web application over our ORM (cborm: declarative models, session with identity map and unit of work, lazy and eager loading) and our driver layer (cbdb: psycopg2 or libpq)"],
    ["5. Document the application with screenshots; explain query optimization, denormalization and ORM optimizations", "Sections 5, 6", "22 screenshots from a scripted run through the real user interface; EXPLAIN ANALYZE with and without indexes; materialized views and snapshots; N+1 vs eager loading; set-based bulk writes"],
    ["6. Finalize the reference architecture: business, application, DIKW and infrastructure; principles, framework, methods; governance incl. quality, leakage, life cycle, bias, fairness, accountability, transparency, limits on decision power", "Section 7", "Final architecture figure and one table per view; principles; plan / deliver / operate methods; governance controls with the evidence for each"],
  ], [3500, 1000, 5580]),
  Gap(),
  Note("**Team size.** The specification says teams have at most two people. Our team has had three members since Part I, as agreed earlier in the term; we list all three on every deliverable."),
  Gap(),
  Note("**About the ORM.** Our build environment could not install packages (no network access), so SQLAlchemy and psycopg2 were not available. We therefore wrote a small ORM (cborm, 340 lines) on the same patterns as SQLAlchemy's ORM, and a driver layer (cbdb) that uses psycopg2 when it is installed and otherwise calls libpq, PostgreSQL's own C client library, directly. The application code would read the same with SQLAlchemy; Section 6.3 explains each ORM optimization and how we measured it."),
  H2("1.1 How to see it run"),
  B("**Build the database:** `./setup_db.sh \"<connection string>\"` runs Part II files 01-05, Part III files 06-08 and Part IV files 10-14 (about 25 seconds). We ran Part IV on a local PostgreSQL 16 server; files 01-09 already ran on Supabase in Parts II-III, and 10-14 use only standard PostgreSQL features and pgcrypto, which Supabase provides."),
  B("**Run the pipeline once:** `tools/reset_demo.sh` lands the first delivery (11 NHANES files, CDC PLACES, 1,200 visit notes) and runs `python -m pipeline run`."),
  B("**Start the application and the watcher:** `python -m app.server` (http://localhost:8000) and `python -m pipeline watch`."),
  B("**Sign in:** demo accounts `elena` (patient), `dr.ito` (doctor), `clinic` (clinic staff), `billing` (insurance billing staff) and `admin`, all with password `carebridge` (synthetic people). Guests can get a quote and search for care."),
  B("**Replay the whole demo:** `python tools/demo_scenario.py` drives the user interface with a headless browser and recreates every screenshot in this report."),
  Note("**Added after team review (December 17-18).** Paying for a visit with the member's insurance when booking, with a coverage check first (files 12-13), and a redesigned, plainer front end. Then, at our teammates' request: sign-in with five roles and a separate dashboard for patients, hospital/clinic staff and insurance staff; a choice between consultation, follow-up, check-up and second opinion when booking; rescheduling; and searching hospitals and clinics with doctor and facility profile pages (file 14, Section 5.7). Finally, database rules that keep rescheduling honest, a front-desk check-in for clinic staff, quotes that only their owner can open, and a test suite for the roles and workflows (file 15, tools/test_roles_and_workflows.py)."),
];

// -----------------------------------------------------------------------------------------
const s2 = [
  H1("2. Business use cases and processes"),
  H2("2.1 Which use cases, and why these"),
  P("We chose use cases where the data changes the decision, so that the application is data-driven in the sense of the brief, and where the database itself can enforce the business rules. They come from the Part III quote workflow (implemented now, not only specified), from the Part III idea that models inform rates and prevention, and from the Part II design for member consent and the lake."),
  Tbl(["Group", "Use cases", "Data that drives the decision", "Rule the database enforces"], [
    ["Sell and keep policies", "UC-Q1 browse plans; UC-Q2 request and price a quote; UC-Q3 accept and issue the policy; UC-Q4 decline or expire", "Rate book in force on the requested start date; household ages and tobacco use as of that date", "Policy must have an OWNER (deferred trigger); one applicant per quote (partial unique index); CONVERTED quote must point to a policy (CHECK)"],
    ["Rates", "UC-R1 view the rate card on any date; UC-R2 review evidence; UC-R3 file and publish a revision", "Approved claim cost per month (materialized view) and member mix by county health segment (approved model)", "No two prices for the same cell may overlap in time (EXCLUDE constraint); each rate row names its revision (foreign key)"],
    ["Care and self-service", "UC-B1 find a doctor; UC-B2 book (choosing consultation, follow-up, check-up or second opinion) or cancel; UC-B3 pay with insurance after a coverage check; UC-B4 reschedule; UC-M1 account; UC-M2 give or withdraw consent", "Directory (materialized view) and live open slots", "No double booking (partial unique index); an insured visit must name a policy that is ACTIVE and covers this patient on the visit date (trigger) and the member never pays more than the fee (CHECK); visit type CHECK; a rescheduled visit points to the original (foreign key); scores only with consent (trigger)"],
    ["Hospitals, clinics and profiles", "UC-C1 search hospitals and clinics (name, type, county, specialty); UC-C2 facility profile; UC-C3 doctor profile with open slots", "Facilities, their organisation and networks; doctors' specialties, fees and availability", "Networks and fees come from the same rows the claims use"],
    ["Sign-in and role dashboards", "UC-A1 sign in (patient, doctor, clinic staff, billing staff, admin); UC-D1 doctor schedule and visit outcome; UC-D2 clinic dashboard and new slots; UC-D3 claims queue and decisions; UC-D4 users and sign-ins", "Who is signed in decides what they may read and change", "bcrypt hashes (pgcrypto); a DOCTOR account must be a provider and a PATIENT account a patient (trigger); clinic staff need a facility (CHECK); claim amounts within limits (CHECK); every sign-in logged"],
    ["Data pipeline and governance", "UC-P1 land a file or note; UC-P2 ingest; UC-P3 extract risk factors; UC-P4 retrain on change; UC-P5 approve; UC-P6 score; UC-P7 drift and run log", "New public data files, new or corrected visit notes, model metrics and fairness", "APPROVED or RETIRED models need an approver and a fairness report (CHECK); only APPROVED risk models may score (trigger)"],
    ["Insight and operations", "UC-I1 county segments with members; UC-I2 prevention outreach list; UC-I3 claims dashboard", "Approved models only; HIGH band of consented members", "Outreach list joins consent and approved model status at query time"],
  ], [1500, 2900, 2800, 2880]),
  Gap(),
  Img("figures/fig_p4_use_cases.png", 3000, 1920, 6.9),
  Caption("Figure 1. UML use-case diagram of the core Part IV use cases. Actors on the left use the member-facing functions; actuaries, the model approver and two system actors (the watcher and the data feeds) are on the right. The use cases added after team review (UC-A, UC-B3, UC-B4, UC-C, UC-D) are in the table above and in Section 5.7."),
  H2("2.2 Process 1: quote to policy (implemented from the Part III BPMN model)"),
  P("The Part III process had five lanes and eleven steps. The application now carries them out in two transactions. **Pricing** (UC-Q2) creates the prospect if they are new, the quote, one row per covered person with their age and tobacco use frozen as of the start date, the benefits of the plan, and four workflow events (STARTED, DETAILS_ENTERED, PRICED, PRESENTED); the premium is the sum of `ods.rate_for(plan, area, tobacco, age, start date)` for each person. **Acceptance** (UC-Q3) adds ACCEPTED, IDENTITY_VERIFIED, PAYMENT_SET_UP and POLICY_ISSUED events and writes the policy, its owner, payer and covered members, its benefits, coverage per member and benefit, and the first premium. A deferred constraint trigger checks at COMMIT that the policy has an owner; if anything fails, nothing is written."),
  H2("2.3 Process 2: a rate revision (products and rates updated on an ongoing basis)"),
  P("An actuary opens the rate card for a plan, county and date, and the evidence panel: approved claim cost per month for the plan (complete months only) and how many CareBridge members live in each county health segment of the approved segmentation model. In our data the average monthly cost for July-November 2026 is **5.2% above** January-June. The actuary files a revision with a percentage, a future effective date and a rationale. One SQL statement then ends every rate in force on that date and inserts its successor; the evidence is stored with the revision as JSON, so the filing can be audited later. Quotes for earlier start dates keep their prices because the rate lookup is by date. The application limits one revision to ±15% and refuses effective dates in the past."),
  H2("2.4 Process 3: the data-driven pipeline"),
  P("Figure 2 shows one run. A run starts when the watcher sees a new file, on a schedule, or from a button; a database advisory lock makes sure only one run happens at a time. The run ingests what changed, reads new visit notes, retrains only the model whose training files changed, puts the candidate through an automatic quality gate, scores members with the approved model, checks drift and logs every step."),
  Img("figures/fig_p4_pipeline_process.png", 3400, 1640, 6.9),
  Caption("Figure 2. Pipeline process (BPMN-style). Gateways decide what work is needed; the human approval in the bottom lane is the only way a model can start scoring members."),
  H3("Model life cycle"),
  Tbl(["Status", "Meaning", "Who sets it", "Enforced by"], [
    ["DRAFT", "Trained, but failed the quality gate (e.g. test AUC < 0.75 for the risk model, silhouette < 0.12 for segments)", "Pipeline", "CHECK on status values"],
    ["VALIDATED", "Passed the gate; metrics, fairness report, artifact hash and training files recorded; waits for a person", "Pipeline", "model_version_info row, model_training_asset links"],
    ["APPROVED", "A named person approved it with a written note; the only status that may score members", "Model approver in the web app (or CLI)", "CHECK: approver, approval time and fairness report present; trigger on patient_risk_score"],
    ["RETIRED", "Replaced by a newer approved version of the same family; history and old scores kept", "Automatically, in the approval transaction", "Same CHECKs as APPROVED (an approver existed)"],
  ], [1400, 4200, 2100, 2380]),
];

// -----------------------------------------------------------------------------------------
const s3 = [
  H1("3. Application design"),
  P("Figure 3 shows the layers. Each layer has one job, and the optimizations in Section 6 sit where they belong: indexes and materialized views in the database, batching in the ORM, set-based writes in the pipeline."),
  Img("figures/fig_p4_app_design.png", 3000, 1360, 6.9),
  Caption("Figure 3. Application design. The web application and the pipeline share the same driver and ORM and the same database."),
  H2("3.1 Layers"),
  Tbl(["Layer", "Files", "Design decisions"], [
    ["Presentation", "app/static/index.html, app.js (about 1,100 lines)", "One page in plain JavaScript; the menu shows the screens of the signed-in role. Members see plain wording; a \"Technical details\" switch adds table names, model ids and a strip with the SQL statements and database time of the last request (X-SQL-Statements, X-SQL-Ms headers). Dark mode; changes that matter (accept a policy, publish a revision, withdraw consent) ask for confirmation. No business rule lives in the browser."],
    ["API", "app/server.py", "Flask. Sign-in sets a signed, HTTP-only session cookie with the user's role; a `requires(role...)` check on every endpoint enforces what each role may do (401 if not signed in, 403 if the role is wrong), whatever the page shows. One ORM session per request = one database transaction: commit when the handler succeeds, roll back on any error. Database errors are mapped by SQLSTATE: unique or exclusion violation -> 409 Conflict, check or trigger violation -> 422."],
    ["Use cases", "app/services.py", "One function per business transaction (Section 2). They work on mapped objects and drop to set-based SQL only where a whole set is changed at once (rate revisions) or read for a report."],
    ["Persistence", "carebridge/cborm.py, models.py", "Declarative mapping of 30 tables; Session with identity map and unit of work; ManyToOne / OneToMany relationships with lazy or selectin loading; query builder that always uses bind parameters."],
    ["Connectivity", "carebridge/cbdb.py", "DB-API-style connection and transaction API; psycopg2 if installed, otherwise libpq through ctypes (PQexecParams sends values separately from the SQL text, so input cannot change a statement); decodes numeric, dates, JSON and arrays; one connection per thread."],
    ["Pipeline", "pipeline/ (run.py, nlp.py, ml.py, prepare_nhanes.py, __main__.py)", "Command line run / watch / approve / score / status. Uses the same cbdb and cborm; writes large batches with one INSERT ... SELECT FROM unnest(...) per table."],
  ], [1500, 2600, 5980]),
  H2("3.2 Database changes in Part IV (sql/11_p4_extension.sql)"),
  Tbl(["Tag", "Object", "Purpose"], [
    ["A1", "ods.rate_revision + foreign key from plan_rate.rate_revision_id", "Every rate change is a filed, dated, explained record with its evidence (UC-R3)"],
    ["A2", "insight.pipeline_run", "One row per run: trigger, status (RUNNING, SUCCEEDED, NO_CHANGE, FAILED), steps as JSON, summary"],
    ["A3", "insight.model_version_info; AREA_SEGMENT task", "Model family, version, artifact URI and SHA-256, training rows, inputs, metrics, the model it replaces, the run that trained it, the approval note"],
    ["A4", "insight.county_segment_profile, county_segment", "Segments now written by the pipeline (in Part III by a generated SQL file)"],
    ["A5", "ref.risk_factor: WAIST_CM, ACTIVE_MINUTES", "Two values the note extractor finds that Part II had not listed"],
    ["A6", "6 indexes", "Access paths of the application: claims by member, scores by member, factors by note, entities by model, assets by source"],
    ["A7", "ods.rate_for()", "The pricing lookup as one SQL function, used by the application"],
    ["A8, A9", "ods.v_member_activity, insight.v_latest_risk", "Member timeline across quotes, visits and claims; latest score per member and condition"],
    ["A10", "Part II sample models retired", "The pipeline now owns the model families; the illustrative Part II rows are kept as history"],
    ["A11 (file 12)", "ods.appointment_insurance + trigger", "Which policy pays for a visit and what the member pays; hangs off the visit's ods.visit_coverage row; the trigger checks the policy is ACTIVE and covers this patient on the visit date. File 13 holds 7 constraint tests for it (run by setup_db.sh)"],
    ["B1 (file 14)", "ods.app_user + trigger", "One account per person and role (PATIENT, DOCTOR, CLINIC_STAFF, BILLING_STAFF, ADMIN); bcrypt password hash; the trigger checks a doctor is a provider and a patient is a patient"],
    ["B2", "ods.app_login", "Every sign-in attempt, successful or not"],
    ["B3", "appointment.visit_type, rescheduled_from", "Consultation, follow-up, check-up or second opinion; a rescheduled visit points to the one it replaced"],
    ["B4", "ix_appt_provider_time, ix_claim_submitted (partial)", "A doctor's schedule; the billing queue of submitted claims, oldest first"],
    ["C1 (file 15)", "UNIQUE and CHECKs on rescheduled_from; deferred constraint trigger trg_appt_reschedule; appointment.checked_in_at + CHECK", "A visit can be replaced only once and never by itself; it can only replace a CANCELLED visit of the same patient (checked at COMMIT, so the order of the two writes does not matter); the front desk records arrival, and a cancelled or missed visit cannot carry a check-in"],
    ["B5", "Demo accounts", "Five synthetic users, one per role"],
  ], [900, 3700, 5480]),
  P("File 10 is now only the reference geography (51 states, 3,144 counties) taken from Part III; the model outputs that Part III loaded from SQL are produced by the pipeline instead."),
];

// -----------------------------------------------------------------------------------------
const s4 = [
  H1("4. The data-driven module: pipeline, unstructured data and re-training"),
  H2("4.1 Lake layout and change detection"),
  Tbl(["Zone", "Path", "Rule"], [
    ["landing", "data_lake/landing/<source>/<partition>/<file>", "Where deliveries arrive (public data downloads, EHR exports of visit notes, uploads from the app). Watched for changes"],
    ["bronze", "data_lake/bronze/<source>/<partition>/v=<first 12 hex of SHA-256>/<file>", "Immutable: each content version gets its own folder and its own row in lake.data_asset with its hash, size, row count and quality status (PASSED or QUARANTINED)"],
    ["silver", "data_lake/silver/nhanes_adults/run=<run id>/", "The analysis table built from the current bronze version of every NHANES file; registered with lineage to each of them"],
    ["gold", "data_lake/gold/models/<model id>/", "model.pkl, metrics.json, fairness.csv; the registry stores the URI and SHA-256 of the artifact"],
  ], [1100, 4300, 4680]),
  P("Change detection compares the SHA-256 of each landing file with the latest catalog entry for the same logical file. Unchanged files are skipped without reading them twice; a changed file becomes a new bronze version. A file that fails its format check (an NHANES file without SEQN, a PLACES file missing a required column) is registered as QUARANTINED and does not trigger training."),
  P("Whether a model family must be retrained is decided from the catalog, not from what arrived in this run: the pipeline compares the set of current PASSED bronze files of the family's source with the files the family's latest version was trained on (insight.model_training_asset). This made the module self-healing. During development the first run failed in the training step (the data preparation did not handle a missing activity file); the files were already registered, yet the next run still saw that no model had been trained on them and retrained without re-ingesting anything."),
  H2("4.2 Unstructured data: visit notes"),
  P("CareBridge has no real clinical notes and must not use any, so `tools/make_visit_notes.py` writes **synthetic** notes (clearly marked as test data) for completed visits of members who gave analytics consent. The clinical values in each note are copied from a randomly drawn real NHANES adult of the same sex and age band, and the wording varies (several phrasings per item, items missing at random, sentences shuffled) so that extraction is not trivial. The ground truth goes to a separate folder the pipeline never reads."),
  P("**NLP-RF-1** (pipeline/nlp.py) is a rule-based extractor. For every value it finds it stores the code, the value, the character span in the note and a confidence. It extracts body-mass index, waist, smoking status, active minutes per week (normalising phrases such as \"walks about 30 minutes 5 days a week\" to 150), sleep hours, drinks per week, family history of diabetes with negation, blood pressure, and ICD-10 condition codes. The pipeline checks that the note's appointment and patient match a completed visit and that the member has consent; otherwise the note is skipped. Results go to lake.document, lake.document_entity, the link tables and ods.patient_risk_factor (source NLP_EXTRACTED, with the document id), each table in one set-based statement."),
  Tbl(["Test", "Notes", "Result", "What it means"], [
    ["Synthetic notes, against the generator's ground truth (tools/eval_nlp.py)", String(NLPEV.notes), "Precision and recall 0.999-1.000 for every field and for ICD-10 codes", "The pipeline wiring is right end to end. The rules were written for the generator's phrasings, so this is not a measure of accuracy on real notes. The 0.999 values come from the one corrected note (Section 5.6), which deliberately differs from its original truth"],
    ["Hand-written challenge set in unseen wording (tools/nlp_challenge.py)", String(NLPCH.notes), `Recall ${(NLPCH.recall * 100).toFixed(0)}% (${NLPCH.found_correctly} of ${NLPCH.values} values), precision ${(NLPCH.precision * 100).toFixed(0)}%`, "The rules miss rather than guess: \"non-smoker\", \"1 ppd\", \"jogs 3 times weekly, 45 min\" and \"T2DM\" are not recognised. By field: " + Object.entries(NLPCH.recall_by_field).map(([k, v]) => `${k} ${v}`).join(", ")],
  ], [2700, 900, 2500, 3980]),
  P("We kept the challenge set separate and did not tune the rules to it, so it stays an honest test. Before real notes are used, a labelled sample of them would be needed, and a statistical model (e.g. clinical NER) can replace the rules as a new version in the registry."),
  H2("4.3 Re-training when the data changes"),
  P("To show re-training with real data rather than invented changes, the public data arrived in two deliveries. Delivery 1 had 11 of the 13 NHANES files: the physical-activity (PAQ_L) and sleep (SLQ_L) questionnaires came later. Delivery 2 added those two files and visit notes for July-November. The training code is the Part III code (three algorithms, five-fold cross-validation, held-out test set, fairness audit), now called by the pipeline; it drops inputs that a delivery does not contain."),
  Tbl(["Run", "Trigger", "What changed", "What the pipeline did", "Result"], [
    ["1", "MANUAL", "Delivery 1: 11 NHANES files, PLACES 2025, 1,200 notes (Jan-Jun)", "Ingested 12 files; NLP on 1,200 notes (7,960 entities, 5,368 risk factors); trained both families", "T2D-LIFESTYLE-1 (random forest, 9 inputs, test AUC 0.8265) and COUNTY-SEG-1 (K-means k=4, silhouette 0.217, 2,956 counties): VALIDATED. Scoring skipped: no approved model"],
    ["2", "APP", "Approver approved both", "Scored consented members with T2D-LIFESTYLE-1", "403 members scored"],
    ["3", "WATCH", "Delivery 2: PAQ_L, SLQ_L, 900 notes (Jul-Nov)", "Ingested 2 files (1,212 unchanged skipped); NLP on 900 notes (6,036 entities, 4,035 factors); retrained only T2D-LIFESTYLE; PLACES unchanged so COUNTY-SEG not retrained; re-scored with the still-approved v1", "T2D-LIFESTYLE-2: 12 inputs, test AUC 0.8283, +0.0018 against the champion: VALIDATED. 698 members scored with v1"],
    ["4", "APP", "Approver approved v2", "v1 RETIRED in the same transaction; scored with v2", "1,160 members scored (274 HIGH, 347 MODERATE, 539 LOW)"],
    ["5", "APP", "Nothing", "Checked every file and model", "NO_CHANGE"],
    ["6", "WATCH", "A corrected visit note uploaded from the app", "NLP on 1 note (5 factors updated); re-scored", "1,160 members scored with the corrected values"],
  ], [600, 900, 2400, 3300, 2880]),
  P("Version 2 reproduces the Part III result (test AUC 0.828, lift 2.4 in the top quarter of risk). The gain over version 1 on the test set is small, because body size and age carry most of the signal; the larger business gain is coverage: with activity and sleep among the inputs, 1,160 members have enough recorded data to be scored instead of 698."),
  H2("4.4 Who gets scored"),
  B("Only with the APPROVED model of the family and only members with active ANALYTICS consent; a database trigger rejects anything else."),
  B("Members whose notes record diagnosed type 2 diabetes (E11) are not scored (245 members): they belong in care management, not prevention."),
  B("At least three measured lifestyle inputs, **one of them a body-size measure** (BMI or waist). We added the body-size rule after testing: without it, 64% of members who had no BMI on file (175 of 274) landed in the HIGH band, against 22% of members with BMI (246 of 1,094). The model filled the missing values with typical ones and the remaining inputs pushed those members up. Requiring a body-size measure removed that bias; such members are listed as \"too little data\" instead (485)."),
  B("Each score stores which inputs were measured and which were filled with typical values, the thresholds, and the allowed use (prevention outreach only). The member sees the same explanation in the app."),
  H2("4.5 Drift"),
  P("After scoring, the pipeline compares the distribution of each member input with the training data (population stability index on the training deciles; above 0.25 raises an alert). Age (0.10), BMI (0.01), waist (0.02) and activity (0.13) are stable. **Sleep hours raised an alert (PSI 1.52).** The cause is a difference in measurement, not in people: notes record sleep in half-hours, while NHANES averages weekday and weekend sleep into a continuous value. This is the kind of mismatch the check is meant to surface; the alert is in the run log and would be reviewed before the next approval (Section 8)."),
  H2("4.6 Triggers and safety of runs"),
  B("**Watch:** `python -m pipeline watch` reacts to created, changed, moved or deleted files in landing/ (not to reads, which the pipeline itself causes) and starts a run when deliveries have been quiet for a few seconds; it falls back to polling if the watchdog package is missing."),
  B("**Schedule and button:** the same run can be called by cron or pg_cron, or from the Pipeline tab; a run after approval only scores."),
  B("**One run at a time:** pg_try_advisory_lock; a second trigger is skipped, not queued twice."),
  B("**Failures are kept:** any exception marks the run FAILED with the error and the last part of the trace in its steps; registered files stay registered and the next run continues (Section 4.1)."),
];

// -----------------------------------------------------------------------------------------
const shot = (file, w, h, inch, cap) => [Img("figures/report/" + file, w, h, inch), Caption(cap)];
const s5 = [
  H1("5. The end-to-end application, with screenshots"),
  P("All screenshots come from `tools/demo_scenario.py`, which rebuilds nothing by hand: it clicks through the real pages in a headless Chromium browser while the watcher runs, so the order of events is the order shown. The front end shown is the redesigned one (plain wording, role menus); the \"Technical details\" switch was off. The script signs in as each role in turn: the patient Elena Corhon (party 200124), the doctor Morgan Ito-28, clinic staff at Synthetic Site 29, insurance billing staff, and the administrator Priya Natarajan (party 13), who approves models and rates. Names and health data are synthetic. The dark strip under the header reports the SQL statements and database time of the last request."),
  H2("5.1 Pipeline: first delivery and approval"),
  ...shot("P01_pipeline_run1_validated.png", 1366, 1300, 5.0, "Screenshot 1. After run 1: both models are VALIDATED and wait for approval; the steps show 12 files and 1,200 notes ingested and that scoring was skipped because no model was approved."),
  H2("5.2 Pipeline: second delivery, re-training and champion vs challenger"),
  ...shot("P04_watch_run_challenger.png", 1366, 1200, 5.2, "Screenshot 2. Run 3 was started by the watcher when the activity and sleep files and 900 notes landed. Only the diabetes model was retrained; the new version shows its comparison with the champion and its fairness gaps, and waits for a note and a click."),
  ...shot("P05_v2_approved_v1_retired.png", 1366, 750, 5.8, "Screenshot 3. After approval: T2D-LIFESTYLE-2 is approved with the approver's name, date and note, and its comparison with v1 (0.8283 vs 0.8265); version 1 is retired. The fairness gaps appear with the \"Technical details\" switch."),
  H2("5.3 Insights from approved models"),
  ...shot("P07_insights_v2.png", 1366, 1200, 5.0, "Screenshot 4. County segments from COUNTY-SEG-1 with the number of CareBridge members in each, risk bands from T2D-LIFESTYLE-2, and the outreach list (HIGH band, consented members only)."),
  H2("5.4 Quote to policy"),
  ...shot("Q01_quote_priced.png", 1366, 1409, 4.4, "Screenshot 5. A new prospect quotes for herself and her child. The card shows each person's rate and the revision it came from, and the workflow events written so far."),
  ...shot("Q02_policy_issued.png", 1366, 1409, 4.4, "Screenshot 6. After Accept (the app asks for confirmation first): the quote became a policy, issued in one transaction (25 SQL statements, about 18 ms)."),
  H2("5.5 Rates and booking"),
  ...shot("R02_revision_published.png", 1366, 1660, 4.2, "Screenshot 7. The actuary publishes RR-2027-01 (+4.5% for Gold PPO from 1 February 2027) on the evidence shown; 28 rates were replaced in one statement. The rate card on 1 February shows the new prices."),
  P("A quote for the same family with a start date of 1 February 2027 is then priced at $1,063.97 a month from RR-2027-01, while the earlier quote for 1 January keeps $1,018.16 from RR-2026-01 (screenshot in figures/screens/Q03)."),
  ...shot("B01_doctor_search.png", 1366, 900, 5.2, "Screenshot 8. Find care, signed in as the patient: endocrinologists in Brooklyn with open times on the chosen day, from the directory view and the live slot view in one query. The type of visit (here a consultation) is chosen in the search and again when booking."),
  ...shot("B02_coverage_checked.png", 1132, 621, 5.0, "Screenshot 9. Booking with insurance: the saved card fills the policy number and member ID, and \"Check my coverage\" shows what the member will pay (in network, office-visit copay) before anything is written. The booking then records the visit's coverage row and the price shown; a second booking of the same slot returns 409."),
  H2("5.6 Member account, corrected data and consent"),
  ...shot("M02_account_after_corrected_note.png", 1366, 1180, 5.0, "Screenshot 10. The member's account after a corrected note for her February visit was dropped into the lake from the Pipeline tab: the watcher's run updated BMI to 31.2 and waist to 104 cm and re-scored her (LOW band). Each value shows its source note position and confidence. The page needed 12 SQL statements."),
  ...shot("M03_consent_withdrawn.png", 1366, 900, 5.0, "Screenshot 11. After she withdraws analytics consent: her scores are deleted in the same transaction, and the database trigger will refuse new ones."),
  P("Further screenshots in figures/screens/ show the claims dashboard, the run list with NO_CHANGE, the booking confirmation and the state of the pipeline page after each step."),
  H2("5.7 Sign-in, roles and dashboards (added after team review)"),
  P("Each role sees only its own tabs, and the server checks the role again on every request: a patient who calls the admin pipeline endpoint gets 403. Passwords are compared with their bcrypt hash inside PostgreSQL, so the application never handles stored passwords."),
  Tbl(["Role", "Dashboard", "Can do"], [
    ["Guest", "Get a quote, Find care", "Quote and accept a policy as a new prospect; search doctors, hospitals and clinics; view profiles"],
    ["Patient", "My dashboard, Find care, Get a quote", "Book with a visit type, reschedule or cancel; see policies, claims, quotes, own health data and score; withdraw consent"],
    ["Doctor", "My schedule", "See visits from a week ago to three weeks ahead; mark a started visit COMPLETED or NO_SHOW; public profile"],
    ["Clinic staff", "Clinic dashboard", "Slots per doctor (open, booked, blocked) and booked visits at their facility for 14 days; add a slot; block a free slot; check a patient in on the day of the visit (a checked-in visit cannot then be cancelled, moved or marked as missed)"],
    ["Insurance billing staff", "Claims queue, Claims dashboard, Insights", "Approve, partly approve or deny submitted claims; claim statistics"],
    ["Administrator", "Pipeline & models, Rates, Insights, Claims, Users", "Run the pipeline, approve models, publish rate revisions, see users and sign-ins"],
  ], [1900, 2900, 5280], { size: 18 }),
  ...shot("F00_sign_in.png", 1366, 650, 5.4, "Screenshot 12. Sign-in with the five demo accounts (password carebridge). Guests see only the quote and care-search tabs."),
  ...shot("F02_doctor_profile.png", 1366, 900, 5.2, "Screenshot 13. Doctor profile: specialty, years in practice, NPI and licence status, where the doctor works and at what fee, and open times for the next 14 days; clicking a time opens the same booking panel (type of visit, insurance)."),
  ...shot("F03_clinic_search.png", 1366, 1058, 5.0, "Screenshot 14. Searching hospitals and clinics by type, county, name or specialty, with the number of doctors and whether the facility is in the CareBridge network."),
  ...shot("F04_clinic_profile.png", 1366, 900, 5.2, "Screenshot 15. Facility profile: address, organisation, insurance networks, and each doctor with specialty, fee, visit modes and open slots."),
  ...shot("F06_rescheduled.png", 1366, 480, 5.6, "Screenshot 16. After rescheduling: the new visit W-000002 shows \"moved from S-10427\" and the original is cancelled, both in one transaction (a visit paid by insurance keeps its policy). The insured visit W-000001 shows the policy and the $25.00 the member pays."),
  ...shot("F07_doctor_schedule.png", 1366, 1100, 5.0, "Screenshot 17. Doctor dashboard: all-time visit counts and the schedule with patient, visit type and reason; visits that have started can be closed as completed or no-show."),
  ...shot("F08_clinic_dashboard.png", 1366, 1100, 5.0, "Screenshot 18. Clinic staff dashboard for Synthetic Site 29: slots per doctor, booked visits for 14 days, and a new open slot just added (bookable by patients at once)."),
  ...shot("F09_billing_queue.png", 1366, 1100, 5.0, "Screenshot 19. Insurance billing staff: claim counts by status and the queue of submitted claims, oldest first, with one-click decisions."),
  ...shot("F10_users.png", 1366, 600, 5.4, "Screenshot 20. Administrator's view of users, roles and sign-ins (ods.app_user, ods.app_login)."),
];

// -----------------------------------------------------------------------------------------
const OL = BENCH.orm_loading, BI = BENCH.bulk_insert, MV = BENCH.materialized_views, IX = BENCH.indexes;
const ixRow = (name, label) => {
  const v = IX[name];
  return [label, v.index ? v.index.split(".")[1] : "(existing)", `${ms(v.with_index.execution_ms)}\n${v.with_index.main_access.replace(/^-> +/, "").replace(/ \(actual.*$/, "")}`,
    v.without_index ? `${ms(v.without_index.execution_ms)}\n${v.without_index.main_access.replace(/^-> +/, "").replace(/ \(actual.*$/, "")}` : "-"];
};
const s6 = [
  H1("6. Query optimization, denormalization and ORM optimizations"),
  P("All measurements come from `tools/benchmark_p4.py` on the demo database (local PostgreSQL 16, test volume from Part III file 08 plus the pipeline's data). Every test runs inside a transaction that is rolled back; times are medians."),
  H2("6.1 Query optimization"),
  P("Part III tuned the workload of the operational database (40+ indexes, partitions, clustering, materialized views; benchmark speed-ups of 5x to 2,149x on Supabase). Part IV added the access paths the application and pipeline need, and checked each with EXPLAIN ANALYZE with and without the index (the index is dropped inside a rolled-back transaction)."),
  Tbl(["Query (who runs it)", "Index", "With index", "Without"], [
    ixRow("member_claims", "Claims of one member (account page)"),
    ixRow("factors_from_a_note", "Risk factors from one note (pipeline, audit of a value)"),
    ixRow("latest_risk_for_member", "Latest score of one member (account, outreach)"),
    ixRow("price_lookup (body of ods.rate_for)", "Rate for one person (every quote)"),
    ixRow("open_slots_for_a_doctor_and_day", "Open slots of a doctor on a day (booking)"),
  ], [2900, 2000, 2600, 2580], { size: 17 }),
  B(`**Indexes that pay off now:** claims by member (${Math.round(IX.member_claims.without_index.execution_ms / IX.member_claims.with_index.execution_ms)}x faster, a bitmap scan instead of reading all 32,700 claims) and factors by note (${Math.round(IX.factors_from_a_note.without_index.execution_ms / IX.factors_from_a_note.with_index.execution_ms)}x).`),
  B("**Partition pruning plus index:** the latest-score query touches only the partitions of insight.patient_risk_score and uses the new (member, condition, scored_at DESC) index; the primary key would also work, which is why the difference is small at this size."),
  B("**Where the planner rightly ignores an index:** the rate book has about a hundred rows, so a sequential scan is cheaper than any index. The primary key (plan, area, tobacco, age band, start date) becomes useful when the rate book grows with revisions and areas."),
  B("**Statements the application sends are parameterized,** so PostgreSQL can reuse plans and input cannot change a query. Set-based statements replace loops: one statement publishes a revision for the whole rate book; the doctor search is one query that joins the directory to live slots and aggregates the slots per doctor as JSON."),
  H2("6.2 Denormalization: where we store data twice, and why it is safe"),
  Tbl(["Denormalized data", "Instead of", "Why", "How it stays correct"], [
    ["ods.mv_claim_month (Part III materialized view)", "Joining claims, items, policy parties and policies per request", `Dashboard and rate evidence: ${ms(MV.claims_by_month.materialized_ms)} instead of ${ms(MV.claims_by_month.live_join_ms)} (${MV.claims_by_month.speedup}x)`, "Refreshed hourly (REFRESH CONCURRENTLY with a unique index); minutes of staleness are acceptable"],
    ["ods.mv_provider_directory", "Five-table join per search", `${ms(MV.doctor_directory_brooklyn.materialized_ms)} vs ${ms(MV.doctor_directory_brooklyn.live_join_ms)} for one county at this volume; the gain grows with providers and facilities`, "Slots are not materialized: they are joined live so a taken slot is never offered"],
    ["quote_member.age_at_quote, tobacco_user", "Computing age from date of birth later", "The price must be reproducible as quoted", "Snapshot by design; the rate revision id is shown per line"],
    ["rate_revision.evidence (JSON)", "Recomputing the trend later", "An audit must see what the actuary saw at filing time", "Written once in the filing transaction"],
    ["patient_risk_score.top_factors (JSON)", "Re-deriving inputs from current data", "Explain each score exactly as it was made (inputs measured and imputed, thresholds, allowed use)", "Written with the score; scores are append-only and partitioned"],
    ["model_version_info.metrics (JSON)", "Reading metrics from files", "Approval screen reads one row per model", "Artifact SHA-256 in the same row ties the metrics to the file"],
  ], [2300, 2000, 3000, 2780], { size: 17 }),
  P("We did **not** denormalize the member timeline: ods.v_member_activity is a plain view over quote events, appointments and claims, because the account page must show a booking the moment it is made and the view is fast enough with the indexes on each table."),
  H2("6.3 ORM optimizations"),
  Tbl(["Optimization", "What cborm does", "Measured effect"], [
    ["Eager loading (selectin) instead of lazy N+1", "`query(Quote).options(selectin(\"plan\"), selectin(\"members\"), selectin(\"events\"))` loads each relationship for the whole result with one `WHERE key = ANY($1)` query", `100 quotes with plan, members and events: ${OL.lazy.statements} statements, ${ms(OL.lazy.median_ms)} lazily; ${OL.selectin.statements} statements, ${ms(OL.selectin.median_ms)} with selectin (${(OL.lazy.median_ms / OL.selectin.median_ms).toFixed(1)}x)`],
    ["Identity map", "One Python object per row in a session; `session.get()` of a row already loaded sends no SQL", "Lazy loading of the same plan for 100 quotes costs 2 queries, not 100"],
    ["Unit of work and dirty tracking", "New objects are INSERTed in order at flush (RETURNING fills identity columns and defaults); for loaded objects only changed columns are UPDATEd", "Accepting a two-person quote writes about 20 rows (events, policy, 4 policy parties, benefits, coverage, premium) in 25 statements, one transaction"],
    ["One transaction per request", "The session commits when the handler succeeds and rolls back on error; deferred constraints are checked at COMMIT", "No half-issued policies; a constraint error becomes a 409"],
    ["Set-based writes where rows are many", "The pipeline writes documents, entities and factors with one INSERT ... SELECT FROM unnest(arrays) per table", `${BI.rows.toLocaleString()} entity rows: ${BI.orm_row_by_row.statements.toLocaleString()} statements, ${ms(BI.orm_row_by_row.median_ms)} through the ORM; 1 statement, ${ms(BI.set_based_unnest.median_ms)} set-based (${BI.speedup}x)`],
    ["Bind parameters, typed decoding, statement counter", "All values go as parameters; numeric -> Decimal, jsonb -> dict, arrays -> lists; each session counts statements and time (API headers)", "No SQL injection; money is never a float; a new N+1 is visible on screen"],
  ], [2300, 4200, 3580], { size: 17 }),
];

// -----------------------------------------------------------------------------------------
const s7fig = [
  H1("7. Final reference architecture and governance"),
  Img("figures/fig_p4_reference_architecture.png", 3400, 1690, 9.9),
  Caption("Figure 4. Final CareBridge reference architecture: sources, lake, processing and learning, serving database and decisions, with the DIKW levels across the top and governance across the bottom. Azure is the production target; the course build runs on PostgreSQL (Supabase or local) and Python."),
];
const s7 = [
  P("Figure 4 brings together the Part II lake and schema, the Part III physical design and models, and the Part IV application and pipeline. This section states the principles behind it, the framework we used to organise it, the methods to plan, deliver and operate it, and the governance that keeps it trustworthy."),
  H2("7.1 Foundational principles"),
  N("**The database enforces the business rules.** Overlapping prices, double bookings, policies without an owner and scores without consent are impossible because constraints and triggers forbid them, not because every program remembers to check."),
  N("**One source of truth per fact, copies only with a reason.** Denormalized data (Section 6.2) is either a refreshable view or a deliberate snapshot."),
  N("**Raw data is never changed.** Every delivery is kept as an immutable, hashed bronze version; everything downstream can be rebuilt from it."),
  N("**Do only the work that changed.** Hashes decide what to ingest, the catalog decides what to retrain, new inputs decide whom to re-score."),
  N("**Models advise, people decide.** No model reaches a member without a named person's approval, and scores are used for prevention support only."),
  N("**Explain every number.** Each value links to its source words, each score lists its inputs, each model links to its training files and approval note, each run logs its steps."),
  N("**Privacy by default.** Analytics only with consent, public de-identified data for training, synthetic data for testing, withdrawal deletes scores."),
  H2("7.2 Organizing framework: four views"),
  Tbl(["View", "Final content"], [
    ["Business", "Capabilities: sell and issue policies; revise rates with evidence; deliver care (booking); pay claims; prevent chronic disease; govern data and models. Owners: sales and underwriting, actuarial, member services, claims, care management, the data steward and the model approver"],
    ["Application", "Web application (Flask API, use-case layer, cborm, cbdb) for members and staff; pipeline module (watch / run / approve / score); PostgreSQL as the single system of record; lake folders for files"],
    ["DIKW", "Data: NHANES files, PLACES, notes, quotes, claims. Information: silver tables, extracted risk factors, materialized views, segments with member counts. Knowledge: risk model, segments, claim trend, drift. Wisdom: approve a model with limits, launch prevention outreach, file a rate revision, never price individuals by health"],
    ["Infrastructure", "Target: Azure Database for PostgreSQL, ADLS Gen2, Azure ML, Event Hubs, App Service. Built: PostgreSQL 16 (Supabase or local), lake folders with s3-style URIs (Supabase Storage in Part II), Python (Flask, scikit-learn, watchdog). Same engine and SQL features in both"],
  ], [1600, 8480]),
  H2("7.3 Methods to plan, deliver and operate"),
  Tbl(["Stage", "Method", "In CareBridge"], [
    ["Plan", "Use cases first; each physical structure names its query; each model names its decision and its limits", "Parts I-III use cases and workload; Part IV use-case table (Section 2.1)"],
    ["Deliver", "Everything as code in one repository; numbered SQL files run in order; a build script; a scripted end-to-end demo", "setup_db.sh, tools/reset_demo.sh, tools/demo_scenario.py"],
    ["Test", "Constraint tests (Part II, 22; booking insurance, 7), use-case tests (14 booking + 14 roles and workflows, incl. a check that every route has a sign-in and role guard), benchmarks (Parts III, IV), NLP evaluation and challenge set, quality gate for models", "04_constraint_tests.sql, 13_booking_insurance_tests.sql, tools/test_booking_insurance.py, tools/test_roles_and_workflows.py, 09_benchmark.sql, tools/benchmark_p4.py, tools/eval_nlp.py, tools/nlp_challenge.py"],
    ["Operate", "Event-driven runs with a lock; run log; drift alert; materialized-view refresh schedule; partition maintenance", "insight.pipeline_run, PSI step, refresh_materialized_views() from Part III"],
    ["Improve", "Champion vs challenger with human approval; versioned models and data", "model_version_info, model_training_asset, approvals with notes"],
  ], [1200, 4300, 4580]),
  H2("7.4 Governance"),
  Tbl(["Area", "Control", "Evidence in our build", "Remaining gap"], [
    ["Data quality", "Format checks and quarantine at ingest; quality gate before VALIDATED; extraction accuracy measured", "lake.data_asset.quality_status; metrics.quality_gate; evaluation and challenge results (Section 4.2)", "No labelled real notes; challenge-set recall 61%"],
    ["Loss and leakage prevention", "Append-only bronze with hashes; PHI only in ods/lake; public data for training; parameterized SQL; sign-in with bcrypt hashes and a role check on every API call; least-privilege database roles (Supabase RLS from Part II)", "bronze/v=<hash>/; bind parameters in cbdb; 401/403 from requires(); no PHI in model artifacts", "No multi-factor sign-in or password reset yet; HTTPS and encryption at rest come from the platform"],
    ["Data life cycle", "landing -> bronze -> silver -> gold; partitions by time; model statuses DRAFT -> VALIDATED -> APPROVED -> RETIRED with history", "Catalog and lineage tables; partitioned scores and events; retired models keep their scores", "Retention periods not yet automated"],
    ["Bias", "Race never a feature; imputation bias checked and corrected; drift by input", "Body-size rule (64% vs 22% HIGH before the fix); sleep drift alert", "Measurement differences between notes and NHANES need a mapping study"],
    ["Fairness", "AUC and true-positive rate by sex, age band and race/ethnicity for every version, shown at approval", "v2: TPR gap 0.07 by sex, 0.39 by race/ethnicity, 0.70 by age band (older adults flagged far more often)", "Gaps are reported, not yet mitigated; use is limited to voluntary outreach because of them"],
    ["Accountability", "Named approver, time and note in the registry; who filed each rate revision (the signed-in user); every run and every sign-in logged; each role can do only its own tasks", "insight.model_registry, model_version_info.approval_note, ods.rate_revision.filed_by, insight.pipeline_run, ods.app_login", "Changes to claims and visits are not yet versioned row by row"],
    ["Transparency", "Members see their extracted data with the source position and confidence, their score with the inputs used and not used, and the allowed use", "Account page (Screenshot 10)", "A correction request workflow would follow"],
    ["Limiting decision power", "Scores only offer prevention support; never pricing, underwriting or claims; rates use only age, tobacco, area, household; consent withdrawal deletes scores; a model cannot score until a person approves it", "Rate tables have no health columns (Part III); score trigger; consent deletion (Screenshot 11)", "Outreach contact rules (frequency, opt-out) to be added"],
  ], [1600, 3000, 3000, 2480], { size: 17 }),
];

// -----------------------------------------------------------------------------------------
const s8 = [
  H1("8. Limits, honest notes and next steps"),
  B("**Synthetic members and notes.** Member-level data (Part III file 08) and visit notes are generated test data with fixed seeds; only NHANES and PLACES are real public data. Scores of synthetic members are not findings about people."),
  B("**The NLP rules are not yet good enough for real notes** (61% recall on our challenge set). The next step is a labelled sample of de-identified notes and a statistical extractor registered as NLP-RF-2."),
  B("**Fairness gaps remain.** The risk model flags older adults much more often and finds fewer true cases among Asian adults (Part III); we restrict its use rather than claim it is fair. Next: per-group thresholds evaluated with the care-management team."),
  B("**Sleep drift alert** should be resolved before the next approval, by recording sleep in notes the way NHANES does or by mapping one to the other."),
  B("**Sign-in is basic.** Five roles with bcrypt passwords and server-side checks; production would add password reset, multi-factor sign-in, HTTPS only, separate actuary and model-steward roles, and the Part II row-level security policies."),
  B("**Claims from visits.** Completing a visit does not yet create its claim automatically, and cancelling an insured visit keeps its coverage row; claims in the demo come from the Part III test data."),
  B("**Prospect matching.** A new prospect is a new party each time; the Part II alias table is not yet used to match returning people."),
  B("**Our own ORM and driver.** They cover what the application needs and are tested by the demo, but SQLAlchemy and psycopg would be used in production; cbdb already prefers psycopg2 when it is installed."),
];

// -----------------------------------------------------------------------------------------
const appA = [
  H1("Appendix A. Repository, archive contents and how to run"),
  P(`Repository: ${GH} . The repository holds all four parts: part1/ (conceptual model as JSON and the generator of the baseline schema), part2/ (logical schema, sample data, constraint tests, Supabase registration), part3/ (physical design, workflow, ML, BigQuery, front-end prototype, report) and part4/ (this part). The repository is public, so the course staff can open it without an invitation.`),
  Tbl(["Path (part4/)", "Contents"], [
    ["README.md", "Requirements, quick start, Supabase instructions, demo script"],
    ["setup_db.sh, sql/", "Build the database: 01-05 (Part II), 06-08 (Part III), 10 reference geography, 11 Part IV extension, 12-13 insurance on a booked visit and its tests, 14 roles and care features, 15 rules for rescheduled visits and check-in. 09 is the Part III benchmark (optional)"],
    ["carebridge/", "cbdb.py (driver layer), cborm.py (ORM), models.py (30 mapped classes)"],
    ["pipeline/", "run.py (the module), nlp.py (NLP-RF-1), ml.py (training), prepare_nhanes.py, __main__.py (CLI)"],
    ["app/", "server.py (Flask API), services.py (use cases), static/ (front end)"],
    ["tools/", "make_visit_notes.py, eval_nlp.py, nlp_challenge.py, benchmark_p4.py, reset_demo.sh, demo_scenario.py"],
    ["figures/", "Diagrams (draw_p4.py, svg_to_png.py), screens/ (all screenshots), report/ (crops used here)"],
    ["data_lake/", "Not in the repository (size, licences): created by the scripts. reference/ holds the NHANES silver sample used to generate notes"],
    ["report/", "build_report.js (this document, docx-js) and the Word file"],
  ], [2600, 7480]),
  H3("Run it"),
  ...Code([
    "# 1. Python 3.11+: pip install flask pandas scikit-learn watchdog psycopg2-binary   (playwright only for screenshots)",
    "# 2. Database (local or Supabase; the Supabase connection string is under Project Settings > Database)",
    "export CAREBRIDGE_DSN=\"postgresql://postgres:<password>@db.<project>.supabase.co:5432/postgres\"",
    "./setup_db.sh \"$CAREBRIDGE_DSN\"",
    "# 3. Public data: the 13 NHANES 2021-2023 .xpt files and CDC PLACES county 2025 (links in Part III)",
    "export NHANES_XPT=~/data/nhanes  PLACES_CSV=~/data/places_county_2025.csv",
    "tools/reset_demo.sh                 # first delivery + pipeline run 1",
    "python -m app.server &              # http://localhost:8000",
    "python -m pipeline watch &          # re-runs when files land",
    "python tools/demo_scenario.py       # optional: the scripted demo with screenshots",
  ]),
];
const appB = [
  H1("Appendix B. API of the web application"),
  Tbl(["Method and path", "Use case", "Notes"], [
    ["GET /api/meta", "UC-Q1", "Plans with benefits, counties, specialties, latest revisions, demo identities, driver in use"],
    ["POST /api/quotes", "UC-Q2", "Body: plan, county, start date, members (existing party or new person). 201 with price lines"],
    ["GET /api/quotes/<number>", "UC-Q2", "Quote with members and workflow events (5 statements). Only the browser that priced the quote, or its signed-in applicant, may open, accept or decline it (404 otherwise); an existing person can be named on a quote only by that person"],
    ["POST /api/quotes/<number>/accept | /decline", "UC-Q3, Q4", "Issue the policy in one transaction; 409 if not PRESENTED or expired"],
    ["GET /api/rates, GET /api/rate-revisions/evidence", "UC-R1, R2", "Rate card in force on a date; claim trend and segment mix"],
    ["POST /api/rate-revisions", "UC-R3", "Percent, effective date, rationale; one statement replaces the rates"],
    ["GET /api/doctors; POST /api/appointments; POST /api/appointments/<n>/cancel", "UC-B1, B2", "One query for directory + slots; 409 on a taken slot"],
    ["GET /api/me; POST /api/me/consent/revoke | grant", "UC-M1, M2", "Account in 12 statements; revoking deletes scores"],
    ["GET /api/claims; GET /api/insights", "UC-I1-I3", "From materialized views and approved models only"],
    ["GET /api/admin/pipeline; POST /api/admin/pipeline/run", "UC-P2-P7", "Runs, models, assets; start a run in the background (409 if one is running)"],
    ["POST /api/admin/models/<id>/approve", "UC-P5", "Note required; retires the champion; starts a scoring run"],
    ["POST /api/admin/notes", "UC-P1", "Saves a note into landing/ for the watcher"],
    ["POST /api/login | /api/logout", "UC-A1", "Signed session cookie with username, role, party (and facility for clinic staff)"],
    ["GET /api/facilities; GET /api/facilities/<id>; GET /api/providers/<id>; GET /api/providers/<id>/slots", "UC-C1-C3", "Public: search and profiles"],
    ["POST /api/insurance/check; GET /api/me/insurance", "UC-B3", "Patient only; what the member would pay with a policy (writes nothing); saved cards"],
    ["POST /api/appointments/<n>/reschedule", "UC-B4", "Patient only; new visit points to the old one, keeps its insurance; old one cancelled"],
    ["GET /api/doctor; POST /api/doctor/appointments/<n>/completed | no_show", "UC-D1", "Doctor only; own visits only"],
    ["GET /api/clinic; POST /api/clinic/slots; POST /api/clinic/slots/block", "UC-D2", "Clinic staff only; own facility only"],
    ["POST /api/clinic/appointments/<n>/check-in", "UC-D2", "Clinic staff only; own facility, booked visit, on the day of the visit, once"],
    ["GET /api/billing; POST /api/billing/claims/<n>", "UC-D3", "Billing staff; decision APPROVED, PARTLY_APPROVED (amount) or DENIED"],
    ["GET /api/admin/users", "UC-D4", "Administrator only"],
  ], [3600, 1200, 5280], { size: 17 }),
];
const appC = [
  H1("Appendix C. How Parts I-III lead to Part IV"),
  Tbl(["Part", "What it delivered", "How Part IV uses it"], [
    ["I", "Conceptual model of members, providers, insurers, policies, visits, claims and risk factors; business rules (e.g. every policy has an owner)", "The rules became constraints and triggers that the application relies on"],
    ["II", "Logical schema (53 tables in ref, ods, lake, ext, insight), sample data, 22 constraint tests, lake catalog, Supabase deployment, consent trigger", "The application's tables; the lake catalog and document tables the pipeline fills; the consent and model-approval rules"],
    ["III", "Physical design (partitions, indexes, materialized views), quote workflow (use cases, BPMN, quote tables), two models on NHANES and PLACES, reference architecture, front-end prototype", "The workflow is now implemented; the models are trained and governed by the pipeline; the prototype became a live application"],
  ], [700, 4900, 4480]),
];
const appD = [
  H1("Appendix D. Every screen of the application"),
  P("The screens below were taken on December 18, 2026 from the final code in the repository, in the order of the end-to-end demo (tools/demo_scenario.py): a fresh database, the first data delivery, then every role in turn. Each is the whole page as the browser shows it at 1280 pixels wide. Section 5 explains them; this appendix shows that every screen runs. A video of the same walkthrough with captions is available from the team."),
  H2("D.1 Administrator: pipeline, models and insights"),
  Img("figures/walkthrough/P01_pipeline_run1_validated.png", 1280, 2618, 4.01), Caption("Screen D1. Pipeline run 1 has trained two models (T2D-LIFESTYLE-1, COUNTY-SEG-1); they pass the quality gate and wait for human approval."),
  Img("figures/walkthrough/P02_pipeline_approved_scored.png", 1280, 1941, 5.41), Caption("Screen D2. After approval the pipeline scores the consenting members (trigger APP)."),
  Img("figures/walkthrough/P03_insights_v1.png", 1280, 1785, 5.88), Caption("Screen D3. Insights from the approved v1 models: county segments and member diabetes risk."),
  Img("figures/walkthrough/P04_watch_run_challenger.png", 1280, 2787, 3.77), Caption("Screen D4. A second delivery lands in the lake; the watcher retrains Model A only and registers challenger v2."),
  Img("figures/walkthrough/P05_v2_approved_v1_retired.png", 1280, 2282, 4.60), Caption("Screen D5. v2 approved: v1 is retired and members are re-scored."),
  Img("figures/walkthrough/P06_no_change.png", 1280, 2379, 4.41), Caption("Screen D6. A run with no new data reports NO_CHANGE and trains nothing."),
  Img("figures/walkthrough/P07_insights_v2.png", 1280, 1785, 5.88), Caption("Screen D7. Insights with model v2."),
  H2("D.2 Visitor and patient: quotes, policies, finding care, booking, rescheduling"),
  Img("figures/walkthrough/Q01_quote_priced.png", 1280, 1409, 6.60), Caption("Screen D8. A visitor prices a quote for a plan, county and start date."),
  Img("figures/walkthrough/Q02_policy_issued.png", 1280, 1409, 6.60), Caption("Screen D9. Accepting the quote issues the policy in one transaction."),
  Img("figures/walkthrough/F00_sign_in.png", 1280, 800, 6.60), Caption("Screen D10. Sign-in page with the five roles (patient, doctor, clinic staff, billing staff, admin)."),
  Img("figures/walkthrough/F01_patient_dashboard.png", 1280, 2147, 4.89), Caption("Screen D11. Patient dashboard (Elena)."),
  Img("figures/walkthrough/B01_doctor_search.png", 1280, 838, 6.60), Caption("Screen D12. Find a doctor: specialty, county, day and type of visit (consultation by default)."),
  Img("figures/walkthrough/B02_coverage_checked.png", 1280, 1470, 6.60), Caption("Screen D13. Paying with insurance: the coverage check shows what the member pays before booking."),
  Img("figures/walkthrough/B03_booked.png", 1280, 1008, 6.60), Caption("Screen D14. The visit is booked."),
  Img("figures/walkthrough/F02_doctor_profile.png", 1280, 827, 6.60), Caption("Screen D15. Doctor profile page."),
  Img("figures/walkthrough/F03_clinic_search.png", 1280, 892, 6.60), Caption("Screen D16. Search for hospitals and clinics."),
  Img("figures/walkthrough/F04_clinic_profile.png", 1280, 800, 6.60), Caption("Screen D17. Clinic profile page."),
  Img("figures/walkthrough/F06_rescheduled.png", 1280, 2429, 4.32), Caption("Screen D18. Rescheduling: the new visit points to the old one, which is cancelled; insurance carries over."),
  H2("D.3 Actuary: rates"),
  Img("figures/walkthrough/R01_rates_evidence.png", 1280, 1555, 6.60), Caption("Screen D19. Rates with the model evidence behind them."),
  Img("figures/walkthrough/R02_revision_published.png", 1280, 1712, 6.13), Caption("Screen D20. A published rate revision: dated, explained, with its evidence."),
  Img("figures/walkthrough/Q03_quote_after_revision.png", 1280, 1409, 6.60), Caption("Screen D21. A new quote uses the revised rate at once."),
  H2("D.4 Member account and the unstructured-data loop"),
  Img("figures/walkthrough/M01_account.png", 1280, 2429, 4.32), Caption("Screen D22. Member account: policy, visits, claims and the latest risk score."),
  Img("figures/walkthrough/M02_account_after_corrected_note.png", 1280, 2429, 4.32), Caption("Screen D23. After a corrected visit note lands in the lake, the pipeline re-reads it and the account shows the new score."),
  Img("figures/walkthrough/M03_consent_withdrawn.png", 1280, 2372, 4.42), Caption("Screen D24. The patient withdraws consent: no more scoring (enforced by a trigger)."),
  H2("D.5 Doctor, clinic staff, billing staff and administrator dashboards"),
  Img("figures/walkthrough/F07_doctor_schedule.png", 1280, 2821, 3.72), Caption("Screen D25. Doctor dashboard: schedule and visit outcomes."),
  Img("figures/walkthrough/F08_clinic_dashboard.png", 1280, 2341, 4.48), Caption("Screen D26. Clinic staff dashboard: doctors' times, adding an open time, booked visits for 14 days."),
  Img("figures/walkthrough/F08b_clinic_check_in.png", 1280, 2331, 4.50), Caption("Screen D27. Front-desk check-in: the patient is marked as arrived (sql/15)."),
  Img("figures/walkthrough/F09_billing_queue.png", 1280, 2575, 4.08), Caption("Screen D28. Billing staff: the claims queue, oldest first, with approve, partial and deny."),
  Img("figures/walkthrough/C01_claims.png", 1280, 951, 6.60), Caption("Screen D29. Claims list."),
  Img("figures/walkthrough/F10_users.png", 1280, 800, 6.60), Caption("Screen D30. Administrator: all accounts and roles."),
  Img("figures/walkthrough/P08_pipeline_final.png", 1280, 2511, 4.18), Caption("Screen D31. Administrator: the full history of pipeline runs."),
];
const refs = [
  H1("References"),
  Ref(1, "CDC National Center for Health Statistics, NHANES August 2021-August 2023", "https://wwwn.cdc.gov/nchs/nhanes/continuousnhanes/default.aspx?Cycle=2021-2023"),
  Ref(2, "CDC PLACES: Local Data for Better Health, county data 2025 release", "https://www.cdc.gov/places/"),
  Ref(3, "PostgreSQL 16 documentation: libpq (PQexecParams), advisory locks, exclusion constraints, partitioning", "https://www.postgresql.org/docs/16/"),
  Ref(4, "SQLAlchemy ORM documentation: Session, identity map, relationship loading (selectin)", "https://docs.sqlalchemy.org/en/20/orm/"),
  Ref(5, "Flask documentation", "https://flask.palletsprojects.com/"),
  Ref(6, "scikit-learn documentation: model selection and evaluation", "https://scikit-learn.org/stable/"),
  Ref(7, "Yurdakul, B. Statistical properties of population stability index (2018)", "https://scholarworks.wmich.edu/dissertations/3208/"),
  Ref(8, "Supabase documentation: database connection strings and row-level security", "https://supabase.com/docs"),
];

// =========================================================================================
const footer = new Footer({ children: [new Paragraph({ alignment: AlignmentType.RIGHT, children: [
  new TextRun({ text: "CareBridge · Project Part IV (final) · page ", size: 16, color: GREY }),
  new TextRun({ children: [PageNumber.CURRENT], size: 16, color: GREY })] })] });
const portrait = { page: { size: { width: 12240, height: 15840 }, margin: { top: 1080, right: 1080, bottom: 1080, left: 1080 } } };
const letterLandscape = { page: { size: { width: 12240, height: 15840, orientation: PageOrientation.LANDSCAPE }, margin: { top: 720, right: 720, bottom: 720, left: 720 } } };

const doc = new Document({
  creator: "CareBridge team", title: "CareBridge Project Part IV",
  styles: {
    default: { document: { run: { font: FONT, size: 22 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 32, bold: true, color: NAVY }, paragraph: { spacing: { before: 360, after: 140 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: NAVY }, paragraph: { spacing: { before: 240, after: 100 }, keepNext: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 23, bold: true, color: NAVY }, paragraph: { spacing: { before: 180, after: 80 }, keepNext: true, outlineLevel: 2 } },
    ],
  },
  numbering: { config: [
    { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 270 } } } },
                                     { level: 1, format: LevelFormat.BULLET, text: "–", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 1080, hanging: 270 } } } }] },
    { reference: "numbers", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] },
  ] },
  sections: [
    { properties: portrait, footers: { default: footer }, children: [...cover, ...s1, ...s2, ...s3, ...s4, ...s5, ...s6] },
    { properties: letterLandscape, footers: { default: footer }, children: s7fig },
    { properties: portrait, footers: { default: footer }, children: [...s7, ...s8, ...appA, ...appB, ...appC, ...appD, ...refs] },
  ],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync(path.join(__dirname, "CareBridge_Final_Report.docx"), buf);
  console.log("written");
});
