// Builds CareBridge_Part3_Report.docx (docx-js). Run: node build_report.js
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
  return new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120, after: 0 },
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
// MODEL RESULTS (filled from ml/outputs/report_inputs.json when the models have been trained)
// =========================================================================================
const INPUTS = path.join(ROOT, "ml", "outputs", "report_inputs.json");
const R = fs.existsSync(INPUTS) ? JSON.parse(fs.readFileSync(INPUTS, "utf8")) : null;
const pct = (x, d = 1) => (100 * x).toFixed(d) + "%";
const f3 = (x) => Number(x).toFixed(3);
const FEATURE_NAMES = {
  age: "age", female: "sex", bmi: "body-mass index", waist_cm: "waist size", current_smoker: "current smoking",
  former_smoker: "former smoking", drinks_per_day: "drinks per day", active_minutes_week: "active minutes per week",
  sedentary_minutes_day: "sitting minutes per day", sleep_hours: "sleep hours", phq9_score: "depressive symptoms (PHQ-9)",
  income_poverty_ratio: "income-to-poverty ratio",
};
const fname = (f) => FEATURE_NAMES[f] || f;
const PENDING = "Pending: this part is filled in automatically when the NHANES and PLACES files are loaded and ml/run_all.sh has been run.";

// =========================================================================================
// CONTENT
// =========================================================================================
const cover = [
  new Paragraph({ children: [new TextRun({ text: "DATABASE SYSTEMS · PROJECT PART III · PHYSICAL DESIGN, WORKFLOW, MACHINE LEARNING AND BIG DATA", bold: true, size: 20, color: GREY })], spacing: { after: 240 } }),
  new Paragraph({ children: [new TextRun({ text: "CareBridge", bold: true, size: 52, color: NAVY })], spacing: { after: 60 } }),
  new Paragraph({ children: [new TextRun({ text: "From logical schema to a tuned database, a quote-to-policy workflow and models that inform products, rates and risk", size: 28, color: NAVY })], spacing: { after: 300 } }),
  Tbl(null, [
    ["Course", "CSCI-GA.2433-001, Database Systems, Prof. Jean-Claude Franchitti"],
    ["Team", "Lalit Dev Jakher (lj2692), Kaung Khant Sein (kks9886), Yunzhen Wu (yw9965)"],
    ["Due", "December 3, 2026"],
    ["Builds on", "Part I conceptual model; Part II logical schema (53 tables, 5 schemas), data lake and Supabase deployment"],
    ["In this archive", "This report; physical_model/ (SQL 06-09 and the Supabase guide); workflow/ (use-case and BPMN diagrams); ml/ (data preparation, two models, outputs, SQL 10 that loads them); bigquery/ (cloud analytics SQL and guide); figures/; p2_logical_model_ref/ (Part II files 01-05 the new files run on)"],
  ], [2200, 7880], { size: 20, firstColFill: true }),
  Gap(),
  new Paragraph({ children: [new TextRun({ text: "Contents", bold: true, size: 26, color: NAVY })], spacing: { before: 200, after: 100 } }),
  ...["1. What Part III asks and how it builds on Part II", "2. Physical database design (Figure 1)", "3. Quote-to-policy workflow (Figures 2 and 3)",
      "4. Big Data use cases, refined and evaluated", "5. Machine learning for business decisions (Figures 4-7)", "6. Growing the data lake into a Big Data platform",
      "7. Reference architecture, elaborated (Figure 8)", "8. Cloud Big Data analytics and streaming", "9. Assumptions, limits and next steps",
      "Appendix A. Archive contents and how to run", "Appendix B. Part II cloud deployment that Part III runs on", "Appendix C. Front-end prototype of the quote workflow", "References"].map((t) => new Paragraph({ children: [new TextRun({ text: t, size: 21 })], spacing: { after: 40 } })),
  Break(),
];

const s1 = [
  H1("1. What Part III asks and how it builds on Part II"),
  P("Part II gave CareBridge a logical schema (PostgreSQL, 53 tables in the schemas ref, ods, lake, ext and insight), a bronze / silver / gold data lake and a cloud deployment on Supabase. Part III takes that schema as given and does three new kinds of work: it decides how the data is physically stored and accessed, it designs the business process that sells a policy, and it turns the lake into models and analytics that support insurance decisions. Nothing in Part II is rewritten: every Part III file runs after Part II files 01-05, and the 22 Part II constraint tests still pass afterwards."),
  Tbl(["Requirement in the brief", "Where", "What we delivered"], [
    ["2.1 Physical database design: indexing, partitioning, clustering, selective materialization, on an RDBMS, ideally in the cloud", "Section 2", "07_physical_design.sql: 3 partitioned tables, 20 new indexes of 5 kinds (19 in this file, one in file 06), clustering and storage settings, 4 materialized views with a refresh routine; test volume (08) and a benchmark (09); deployed on Supabase (managed PostgreSQL)"],
    ["2.2 Business use cases and a process model for a customer who gets an insurance quote and a policy", "Section 3", "11 use cases (UML) and a BPMN process with 5 lanes; 06_quote_extension.sql adds the tables the process needs (rate book, quote, members, benefits, event log)"],
    ["3.1 Refine the use cases; evaluate Big Data ideas for the short, medium and long term", "Section 4", "10 use cases scored on value, data readiness, effort and risk, placed on a three-horizon roadmap"],
    ["3.2 Select and train machine-learning algorithms for business decisions (new products, rate revisions, risk)", "Section 5", "Model A: person-level diabetes risk from lifestyle data (NHANES), three algorithms compared, fairness audit. Model B: county risk segments (CDC PLACES, K-means). Both registered in the database"],
    ["3.3 Keep developing the data lake / Big Data platform, show how insights feed into the EDA (Enterprise Data Architecture), design for growth", "Section 6", "New bronze, silver and gold objects; model results loaded into the insight schema (file 10); growth plan (volume, velocity, variety)"],
    ["3.4 Elaborate the reference architecture: business, application, DIKW, infrastructure, governance", "Section 7", "Updated architecture figure and one table per view"],
    ["3.5 Use cloud Big Data analytics and streaming services to extract, filter, store, analyze and present", "Section 8", "BigQuery (free sandbox) pipeline with BigQuery ML, run and compared with Python; streaming design for quote and wearable events"],
  ], [3300, 1100, 5680]),
  Gap(),
  Note("**Cloud platforms.** Azure remains the production target described in Part II. NYU's Microsoft tenant blocks Azure for Students sign-up, so we implement on services we can use without a credit card: **Supabase** (managed PostgreSQL 16, the same engine as Azure Database for PostgreSQL) for the database, and the **Google BigQuery sandbox** for Big Data analytics. The design uses standard PostgreSQL features that Azure Database for PostgreSQL also offers (Section 7.4); we did not run it on Azure."),
];

// ------------------------------------------------------------------------------------------
const s2 = [
  H1("2. Physical database design"),
  P("A logical schema says what the data is. A physical design says how it is stored so that the queries the business runs most often are fast, and so that the database keeps working as it grows. We followed one rule throughout: **every physical structure must name the query it serves.** An index, partition or materialized view that no query needs only slows down writes and costs storage."),
  H2("2.1 Workload: the queries that matter"),
  P("We listed the operations CareBridge runs most, how often, and how fast they must be. These eight queries are the benchmark in 09_benchmark.sql."),
  Tbl(["#", "Operation", "Who runs it", "Frequency", "Needs"], [
    ["Q1", "Show one patient's visit history", "Patient app, front desk", "Very high", "< 50 ms, always current"],
    ["Q2", "Find open slots for a specialty in a county next week", "Booking screen", "Very high", "< 100 ms, slots must be live"],
    ["Q3", "Count claims submitted in a date window", "Claims operations", "High", "Fast on a table that only grows"],
    ["Q4", "Claims per plan per month", "Dashboards, forecasting", "High (many viewers)", "Minutes of staleness are fine"],
    ["Q5", "Feature rows for model scoring", "Nightly ML job", "Daily", "Consistent snapshot; consent respected"],
    ["Q6", "Quote funnel for one month", "Sales analytics", "Daily", "Read only one month of events"],
    ["Q7", "Search a member by part of a name, with typos", "Call centre", "High", "Substring match"],
    ["Q8", "Expire quotes past their date", "Nightly job", "Daily", "Touch only open quotes"],
  ], [500, 3200, 2000, 1700, 2680]),
  H2("2.2 Partitioning"),
  P("Partitioning splits one large table into smaller physical tables by a key, usually time. The planner then reads only the partitions a query needs (partition pruning), and old data can be detached or dropped as one partition instead of deleting millions of rows. In PostgreSQL the primary key of a partitioned table must contain the partition key, so we partition only tables that (a) grow fast, (b) are read by time window, and (c) are not the target of foreign keys."),
  Tbl(["Tag", "Table", "Scheme", "Why"], [
    ["P1", "ods.quote_event", "RANGE by month on event_at (18 monthly partitions + default)", "Append-only log of every workflow step; analytics read one month; old months can be archived"],
    ["P2", "ext.county_indicator", "RANGE by period_year (2022-2025 + default)", "One public release per year; queries want the latest; old releases detach to cold storage"],
    ["P3", "insight.patient_risk_score", "RANGE by quarter on scored_at", "Each scoring run appends a row per member; dashboards read the latest run; the consent trigger from Part II is re-created on the new table"],
    ["P4", "ods.claim (not partitioned)", "BRIN index instead (P7)", "Claim is referenced by claim_item, claim_diagnosis and lake.claim_document; partitioning would add a date column to all their keys. Revisit at about 100 million rows"],
  ], [600, 2100, 3000, 4380]),
  H2("2.3 Indexing"),
  P("Part II already had 22 indexes on foreign keys and lookup columns (21 B-tree, one GIN). Part III adds 20 more, each chosen for one query, and uses four index types beyond the plain B-tree:"),
  Tbl(["Tag", "Index", "Type", "Serves", "Reason"], [
    ["P5", "ix_prov_spec_cover on provider_specialty (specialty_code) INCLUDE (provider, is_primary)", "Covering B-tree", "Q2", "The query gets every column it needs from the index (index-only scan). It replaces the Part II index on specialty_code"],
    ["P6", "ix_slot_open_provider (provider, start_time) WHERE availability = 'OPEN'", "Partial B-tree", "Q2", "Only bookable slots are indexed: smaller, and booked slots never slow the search"],
    ["P7", "brin_claim_submitted, brin_quote_event_at", "BRIN", "Q3, Q6", "Stores min / max per block range: 24 kB instead of 248 kB for a B-tree on the same column. Works because claims are inserted in time order"],
    ["P8", "trgm_person_last_name, trgm_facility_name", "GIN, pg_trgm", "Q7", "A B-tree cannot answer ILIKE '%text%'; a trigram index can, and tolerates typos"],
    ["P9", "Six indexes on quote tables, incl. ix_quote_open_expiry WHERE status IN ('PRICED','PRESENTED')", "B-tree, partial", "Q8, workflow", "Prospect history, plan, area, member and benefit lookups; the expiry job reads only open quotes"],
    ["P11", "Unique index on every materialized view, plus search and GIN indexes on the provider directory", "B-tree, GIN", "Q2, Q4, Q5", "A unique index is required for REFRESH CONCURRENTLY, which lets users keep reading during a refresh"],
  ], [600, 3100, 1300, 900, 4180]),
  P("We also decided where **not** to index. There is no BRIN index on appointment.booked_at, because appointments are stored in patient order (P10) and a BRIN index only helps when physical order follows the column. Low-selectivity columns such as status are indexed only inside partial indexes."),
  H2("2.4 Clustering and storage parameters (P10)"),
  B("**CLUSTER appointment USING ix_appt_patient.** A patient's visits are read together (Q1), so they are stored together: one or two pages instead of one page per visit."),
  B("**CLUSTER appointment_slot USING its primary key** (provider, facility, start time), the order in which the booking screen reads slots."),
  B("**fillfactor 90 on appointment, 85 on quote.** Both rows change status several times. Free space on each page lets PostgreSQL rewrite the row on the same page (a HOT update) without touching any index."),
  B("**Earlier autovacuum** (5% of rows changed instead of the default 20%) on the same two tables, so dead row versions do not pile up."),
  B("**Extended statistics** on postal_address (city, state, postal code). The three columns depend on each other; without this the planner multiplies their selectivities and badly underestimates row counts."),
  P("CLUSTER is a one-time reordering; new rows are not kept in order. Production re-runs it weekly in a quiet hour (pg_cron on Supabase or Azure)."),
  H2("2.5 Selective materialization (P11, P12)"),
  P("A materialized view stores the result of a query and is refreshed on a schedule. We materialize a view only if it is (1) expensive (many joins or an aggregate), (2) read far more often than its data changes, and (3) allowed to be a little stale."),
  Tbl(["Materialized view", "Built from", "Refresh", "Used by"], [
    ["ods.mv_provider_directory", "provider, specialty, facility, address, network (5 tables)", "Hourly", "Every doctor search (Q2)"],
    ["ods.mv_claim_month", "claims, claim items, policy parties, policies", "Hourly", "Dashboards, claim forecasting (Q4)"],
    ["insight.mv_patient_features", "Part II feature view (ods + ext + risk factors)", "Nightly, before scoring", "Model scoring (Q5)"],
    ["ext.mv_county_profile", "county indicators, one column per measure", "On each data release", "Product and network analysis"],
  ], [2700, 3500, 1700, 2180]),
  P("Two views stay **live**: slot availability (a booking must never see a slot that was just taken) and a patient's current county. The function ods.refresh_materialized_views('HOURLY' | 'NIGHTLY' | 'RELEASE' | 'ALL') refreshes the right group, and a scheduler calls it. Consent is respected even between refreshes: insight.v_patient_features_current reads the materialized view but drops any member whose analytics consent was revoked a minute ago."),
  H2("2.6 Test volume and benchmark"),
  P("Physical design cannot be judged on ten sample rows, so 08_volume_data.sql generates a fictional but realistic volume with a fixed random seed (so every run produces the same data): 10,104 persons, 100,004 appointment slots, 58,578 appointments, 32,727 claims with 65,412 items and 45,535 diagnoses, 15,000 quotes and 79,200 quote events. The database grows to 121 MB locally, small enough for the Supabase free plan, and the script runs in about 20 seconds. On Supabase every count was identical except claim diagnoses (45,507 instead of 45,535: random draws follow the order in which rows are read, which can differ between PostgreSQL builds), and the database reports 165 MB because it also holds Supabase's own auth, storage and extension schemas."),
  P("09_benchmark.sql runs each query three times with the design and three times without it (index scans switched off for the session, or the plain view instead of the materialized one), keeps the best time and reports the plan the database chose. Figure 1 shows the run on Supabase (Screenshot G in Section 2.7); we also ran it on a local PostgreSQL 16 server."),
  Img("figures/fig_benchmark.png", 1368, 792, 6.6),
  Caption("Figure 1. With and without each design choice on Supabase, best of three runs (test volume from file 08). Log scale."),
  P("On Supabase seven of the eight queries are 5 to 2,149 times faster. The materialized claims view (Q4) gains the most because it replaces a four-table aggregation with a read of a few hundred rows; the clustered patient index (Q1) and the trigram index (Q7) follow. The local run gave the same picture with different absolute times (Q4 1,900x, Q1 299x). Two results need a comment:"),
  B("**Q3, BRIN: no gain at this volume** (5.2 ms against 3.6 ms on Supabase, 2.7 against 2.1 locally). At 33,000 claims the whole table fits in a few hundred pages and a full scan is cheap. BRIN pays off when the table no longer fits in memory: at 100 million claims a one-week query would read one block range out of several thousand, from an index of a few hundred kilobytes."),
  B("**Q7, trigram: the planner's choice depends on its statistics.** On Supabase the planner used the trigram index (155x faster). Locally, with the same data, it preferred a full scan of 10,000 names; when we forced the index it took 2.5 ms against 6.5 ms. The index works in both places, and the planner will choose it more consistently as the member table grows."),
  P("The other side of every index is write cost. The 20 new indexes (six of them on the materialized views) take about 6.8 MB at this volume, and each insert into appointment or quote updates a few more index entries. That is acceptable because CareBridge reads these tables far more often than it writes them."),
  H2("2.7 Deployment on Supabase"),
  P("The same files ran in the Supabase SQL Editor on the Part II project (guide: physical_model/supabase_part3_steps.md)."),
  Img("figures/screens/E_07_physical_design.png", 1495, 500, 6.6),
  Caption("Screenshot E. Supabase after 07_physical_design.sql: the summary query at the end of the file returns 27 rows (first rows shown: new indexes)."),
  Gap(),
  Img("figures/screens/F_08_volume_data.png", 469, 471, 3.2),
  Caption("Screenshot F. Supabase after 08_volume_data.sql: row counts of the test volume."),
  Gap(),
  Img("figures/screens/G_09_benchmark.png", 1513, 366, 6.8),
  Caption("Screenshot G. Supabase after 09_benchmark.sql: times with and without each design choice, and the plan chosen."),
];

// ------------------------------------------------------------------------------------------
const s3 = [
  H1("3. Quote-to-policy workflow"),
  P("The brief asks for the business use cases and a process model of a workflow application in which a customer gets an insurance quote and then a policy. No program is required, so we specify the process and build only the data layer it runs on."),
  H2("3.1 Business use cases"),
  P("Three kinds of customers start a quote: a person buying for a household, an employer's benefits administrator buying for staff, and an insurance agent acting for either. Four other parties take part: the rating engine (part of CareBridge), an identity service, a payment provider, and an underwriter who reviews exceptions."),
  Tbl(["Use case", "Goal", "Main rule"], [
    ["UC1 Browse plans and benefits", "Compare plans before asking for a price", "Shows the plans and benefits from Part II"],
    ["UC2 Request a quote", "Get a price for one plan", "Includes UC3, UC4 and UC5"],
    ["UC3 Enter household members", "Say who is covered", "Exactly one applicant; age and tobacco use are recorded at quote time"],
    ["UC4 Verify address, derive rating area", "Find which price list applies", "County -> rating area (ref.county_rating_area)"],
    ["UC5 Price from the rate book", "Compute the monthly premium", "Only age, tobacco use, rating area and family size (ACA)"],
    ["UC6 Review and accept", "Decide", "Quote valid until expires_at"],
    ["UC7 Decline or let expire", "End without a policy", "Extends UC6; nightly job expires old quotes (Q8)"],
    ["UC8 Enrol and issue the policy", "Become a member", "Includes UC9, UC10 and UC11"],
    ["UC9 Verify identity", "Prevent fraud", "External identity service"],
    ["UC10 Set up premium payment", "Pay the first premium", "External payment provider"],
    ["UC11 Create policy, parties, benefits, first premium", "Turn the quote into Part II records", "Quote status CONVERTED if and only if it points to a policy"],
  ], [3100, 2700, 4280]),
  Img("workflow/fig_use_cases.png", 1960, 1204, 6.8),
  Caption("Figure 2. Use cases of the quote-to-policy workflow (UML use-case diagram)."),
  H2("3.2 Process model"),
  P("Figure 3 models the same workflow in BPMN with five lanes: customer, CareBridge app, rating and scheduling, policy administration, and underwriting and external services. Each task names the table it writes. Two gateways carry the business decisions: whether the customer accepts the quote, and whether the identity check passes (if not, an underwriter reviews the case by hand). A 30-day timer on the presented quote expires it if the customer never answers. Each step also appends a row to ods.quote_event, so the process can be measured later (Q6)."),
];
const s3fig = [
  Img("workflow/fig_quote_process.png", 2288, 1313, 9.3),
  Caption("Figure 3. Quote-to-policy process (BPMN). Table names show where each step writes."),
];
const s3b = [
  H2("3.3 Data the workflow needs (06_quote_extension.sql)"),
  Tbl(["Table", "Holds", "Key rules enforced by the database"], [
    ["ref.rating_area, ref.county_rating_area", "Groups of counties that share one price list", "A county maps to at most one rating area; the sample maps four counties"],
    ["ods.plan_rate", "The rate book: monthly rate per plan, area, tobacco status, age band and date", "An EXCLUDE constraint forbids two rates whose age bands and date ranges overlap; each rate records the filing (rate_revision_id) that set it"],
    ["ods.quote", "One price offer for one plan", "Status is one of 7 values; a priced quote must have a premium; CONVERTED if and only if policy_id is set; one quote creates at most one policy"],
    ["ods.quote_member", "Who the quote covers", "At most one applicant per quote; age and tobacco use stored as at quote time so the price can be reproduced"],
    ["ods.quote_benefit", "Benefits chosen", "Composite foreign keys make it impossible to choose a benefit of another plan"],
    ["ods.quote_event", "Every step of the process", "Append-only by design (not enforced by a rule); partitioned by month (P1)"],
  ], [2700, 3200, 4180]),
  Gap(),
  P("**Premium rule.** Monthly premium = sum over quote members of plan_rate(plan, rating area, tobacco status, age band, effective date). The sample rate book uses a base rate per plan, an age curve from 0.64 (age 0-20) to 3.00 (65+), a 1.10 area factor for New York City and a 1.25 tobacco factor; all numbers are fictional. The quote tables have **no health-status column at all**: under the Affordable Care Act an individual or small-group premium may vary only by age, tobacco use, rating area and family size [15]. This matters for Section 5: models may guide products and prevention, but they never price one person."),
];

// ------------------------------------------------------------------------------------------
const s4 = [
  H1("4. Big Data use cases, refined and evaluated"),
  P("Part II listed the data CareBridge can collect. Here we turn it into concrete uses and decide which to build first. Each use case is scored from 1 (low) to 3 (high) on business value and data readiness, and on effort and risk (privacy, fairness, regulation), where low is better."),
  Tbl(["Use case", "Decision it supports", "Data", "Value", "Ready", "Effort", "Risk", "Horizon"], [
    ["U1 County risk segments", "Where to sell which product; network planning", "PLACES (public)", "3", "3", "1", "1", "Short: built in Part III"],
    ["U2 Diabetes-risk model for prevention outreach", "Who to invite to a prevention benefit", "NHANES; later member intake and wearables", "3", "2", "2", "2", "Short: built in Part III"],
    ["U3 Quote funnel analytics", "Where customers drop out; pricing tests", "quote_event", "2", "3", "1", "1", "Short: data model and partitions ready"],
    ["U4 Claims forecasting by plan and month", "Reserves, cash flow", "mv_claim_month", "3", "2", "2", "1", "Short to medium"],
    ["U5 Rate-revision support", "Evidence for the next rate filing per rating area", "Claims experience + segments", "3", "2", "2", "2", "Medium"],
    ["U6 Wearable streaming for a wellness programme", "Rewards and coaching", "Device events (stream)", "2", "1", "3", "3", "Medium"],
    ["U7 NLP on visit notes", "Risk factors missing from claims", "Lake documents", "2", "1", "3", "3", "Medium"],
    ["U8 Claim anomaly and fraud detection", "Which claims to review", "Claims, providers", "3", "2", "2", "2", "Medium"],
    ["U9 Environmental risk (air quality, heat)", "Products for climate-related conditions", "EPA, NOAA", "2", "2", "2", "1", "Long"],
    ["U10 Federated learning with partner clinics", "Better models without moving clinical data", "Partner EHRs", "3", "1", "3", "2", "Long"],
  ], [2300, 2300, 1500, 600, 600, 650, 550, 1580], { size: 17 }),
  Gap(),
  P("**How we chose.** Short-term uses rely on data we already have or can download freely, need no personal data, and are cheap to build; we built U1 and U2 and laid the groundwork for U3 and U4. Medium-term uses need member data at scale and a consent and privacy review (U5-U8). Long-term uses depend on partners or research results (U9, U10). Two ideas were rejected outright: pricing an individual from a risk score (forbidden by the ACA rating rules) and scraping social media for lifestyle signals (no consent, low reliability)."),
];

// ------------------------------------------------------------------------------------------
function mlSection() {
  const out = [
    H1("5. Machine learning for business decisions"),
    P("The brief names three decisions: introducing new products, revising rates, and handling risk. We trained two models that support them. Both use public data only, so no member data leaves CareBridge and no real patient is identifiable."),
    Tbl(["", "Model A: diabetes risk", "Model B: county risk segments"], [
      ["Question", "Which people are most likely to have diabetes, judging only from data CareBridge could collect with consent?", "Which US counties share a similar health-risk profile?"],
      ["Learning type", "Supervised classification", "Unsupervised clustering"],
      ["Data", "NHANES August 2021-August 2023, adults 20+ [4]", "CDC PLACES county data, 2025 release [1]"],
      ["Algorithms", "Logistic regression, random forest, gradient boosting (compared)", "K-means (k chosen by silhouette), PCA to plot"],
      ["Decision supported", "New product: a diabetes-prevention benefit and who to invite. Risk: expected cost of the programme", "New products by region; network planning; rate-revision evidence per rating area"],
      ["Never used for", "Pricing or accepting an individual (ACA)", "Pricing an individual"],
    ], [1800, 4140, 4140]),
    Gap(),
  ];
  out.push(H2("5.1 Model A: diabetes risk from lifestyle factors"));
  out.push(P("**Data preparation (ml/prepare_nhanes.py).** NHANES combines an interview, a physical exam and laboratory tests for a national sample. We merged 13 files of the 2021-2023 cycle on the respondent number and kept adults aged 20 or older: 7,809 people. The label is **diabetes**: told by a doctor that one has diabetes, or HbA1c of 6.5% or more in the lab test (which also catches undiagnosed cases). The features are only things CareBridge could learn from an intake form, a member app or a wearable: age, sex, body-mass index, waist size, smoking (current, former), drinks per day, active minutes per week, sitting minutes per day, sleep hours, depressive symptoms (PHQ-9) and income-to-poverty ratio. Lab values define the label and are never features; race and ethnicity are kept only for the fairness check."));
  if (!R) { out.push(Todo(PENDING)); }
  else {
    const r = R.risk, cv = r.cross_validation, ts = r.test_set;
    out.push(P(`**Training.** ${r.rows_with_label.toLocaleString("en-US")} adults have a label; ${pct(r.prevalence)} of them have diabetes. We held out 25% as a test set (stratified by label) and compared three algorithms with 5-fold cross-validation on the remaining 75%. Class weights balance the minority class; missing values are imputed with the median of the training data inside each fold (gradient boosting handles missing values itself), so no information leaks from the test data.`));
    out.push(Tbl(["Algorithm", "Why we tried it", "CV AUC (mean ± sd)", "Test AUC", "Brier score"],
      Object.keys(cv).map((k) => [k,
        { "Logistic regression": "Interpretable baseline; odds ratios explain the score", "Random forest": "Captures interactions; robust to outliers", "Gradient boosting": "Usually the strongest on tabular data" }[k] || "",
        `${f3(cv[k].cv_auc_mean)} ± ${f3(cv[k].cv_auc_sd)}`, f3(ts[k].test_auc), f3(ts[k].brier)]),
      [2000, 3700, 1700, 1300, 1380]));
    out.push(Gap());
    const imp = Object.entries(r.importance_auc_drop).sort((a, b) => b[1] - a[1]);
    out.push(P(`**Result.** ${r.selected_model} has the best cross-validated AUC and is selected (test AUC ${f3(r.selected_test_auc)}). AUC is the probability that a randomly chosen person with diabetes gets a higher score than one without; 0.5 is chance, 1.0 is perfect. The strongest drivers (Figure 5) are ${imp.slice(0, 3).map(([f]) => fname(f)).join(", ")}; ${imp.slice(-2).map(([f]) => fname(f)).join(" and ")} add little. If CareBridge invites the top 25% of scores to a prevention programme, the invited group contains ${r.lift_top25pct}x as many people with diabetes as a random group of the same size.`));
    out.push(Img("ml/outputs/risk_roc.png", 918, 782, 4.0));
    out.push(Caption("Figure 4. ROC curves of the three algorithms on the held-out test set."));
    out.push(Img("ml/outputs/risk_importance.png", 952, 748, 4.2));
    out.push(Caption("Figure 5. Permutation importance: how much test AUC drops when one feature is shuffled."));
    out.push(P("**Calibration.** A score is only useful for planning if a predicted 30% means about 30% of such people have the condition. The calibration curve (ml/outputs/risk_calibration.png) compares predicted and observed rates in ten risk groups. Our scores rank people well but overstate risk: people scored around 0.5 have diabetes about 28% of the time. This is the expected effect of the class weights we used to balance the training data. Scores are therefore used only to rank members, and the programme budget is planned from the observed rate in each score decile."));
    out.push(H3("Fairness audit"));
    out.push(P("Race and ethnicity are not features, but a model can still work better for some groups than for others. We measured AUC, the share flagged, and the true-positive rate (the share of people with diabetes who are invited) in each group of the test set:"));
    out.push(Tbl(["Dimension", "Group", "n", "Prevalence", "AUC", "Flagged", "True-positive rate"],
      R.fairness.map((g) => [{ sex: "Sex", age_band: "Age", race_eth: "Race / ethnicity" }[g.dimension], g.group, g.n, pct(g.prevalence), f3(g.auc), pct(g.flag_rate, 0), g.true_positive_rate == null ? "-" : pct(g.true_positive_rate, 0)]),
      [1700, 2600, 800, 1200, 1000, 1200, 1580], { size: 17 }));
    out.push(Gap());
    const gaps = r.fairness_gaps;
    out.push(P(`The largest AUC gap between groups is ${f3(Math.max(...Object.values(gaps).map((g) => g.auc_gap)))} and the largest true-positive-rate gap is ${Math.round(100*Math.max(...Object.values(gaps).map((g) => g.tpr_gap)))} percentage points (both between age groups). Differences between men and women are small. Two gaps matter. First, **Non-Hispanic Asian adults**: the model finds only about a quarter of those with diabetes, against about two thirds of Non-Hispanic White adults. Asian Americans tend to develop type 2 diabetes at a lower body weight, and the model leans on waist size and BMI, which is a likely reason it under-scores them; clinical screening guidance uses a lower BMI cut-off for Asian Americans for the same reason. Second, **adults aged 20-39** are almost never flagged, because few of them have diabetes and age is the strongest feature. Both groups would be under-served by a single top-25% rule. Before approval, a reviewer must accept these gaps or ask for group-specific thresholds; until then the model stays in status VALIDATED, not APPROVED, in insight.model_registry, and the Part II trigger refuses to store scores from a model that is not approved.`));
  }
  out.push(H2("5.2 Model B: county health-risk segments"));
  out.push(P("**Data and method (ml/county_segments.py).** CDC PLACES estimates, for every US county, the share of adults with each of about 40 health measures. We pivoted it to one row per county and used 14 measures: six behaviours (smoking, binge drinking, physical inactivity, short sleep, obesity, depression), six outcomes (diabetes, coronary heart disease, COPD, high blood pressure, high cholesterol, cancer) and two access measures (no health insurance, routine check-up). Each measure is standardized (mean 0, standard deviation 1) so that no measure dominates. We ran K-means for k = 3 to 8 and chose the smallest k whose silhouette score is within 0.01 of the best, because fewer segments are easier for product teams to act on."));
  if (!R) { out.push(Todo(PENDING)); }
  else {
    const c = R.county;
    out.push(P(`**Result.** ${c.counties.toLocaleString("en-US")} counties have all 14 measures. Silhouette scores by k: ${Object.entries(c.silhouette_by_k).map(([k, v]) => `k=${k}: ${f3(v)}`).join(", ")}; we use **k = ${c.k}**. Segments are numbered from lowest to highest diabetes prevalence and named by the measures where they differ most from the national county average.`));
    out.push(Tbl(["Segment", "Profile", "Counties", "Population (M)", "Diabetes %", "Obesity %", "Smoking %", "Inactivity %", "Uninsured %"],
      R.segments.map((s) => [`S${s.segment}`, s.label, s.counties.toLocaleString("en-US"), s.population_m.toFixed(1), s.DIABETES.toFixed(1), s.OBESITY.toFixed(1), s.CSMOKING.toFixed(1), s.LPA.toFixed(1), s.ACCESS2.toFixed(1)]),
      [950, 2450, 900, 1050, 950, 950, 950, 950, 930], { size: 17 }));
    out.push(Img("ml/outputs/county_segments_pca.png", 1088, 816, 5.2));
    out.push(Caption("Figure 6. Counties projected on the first two principal components, coloured by segment."));
    out.push(Img("ml/outputs/county_segment_heatmap.png", 1224, 0.55 * c.k * 170 + 272, 6.4));
    out.push(Caption("Figure 7. Segment profiles: mean prevalence in each cell, colour = distance from the national county mean."));
    out.push(P("Measures are age-adjusted so that counties with older populations compare fairly. 188 counties (120 in Kentucky, 67 in Pennsylvania and one in Texas) lack some measures in the 2025 release and are left out rather than imputed. The silhouette scores are modest (about 0.2): US counties form a continuum more than sharply separated groups, so segments are a planning tool, not hard categories."));
    out.push(P("**What it means for CareBridge.** Brooklyn, Queens and Hudson County (NJ), where most of our test members live, fall in segment S2 (higher uninsured rate, more diabetes and inactivity, fewer routine check-ups), as do the Bronx, Los Angeles and Harris County (Houston). Manhattan falls in S0. S2 is where a prevention benefit and outreach to uninsured people are most needed, and where the provider network should add primary care. The query at the end of file 10 places our test members and quotes in the segments. It also shows an average quoted premium of about $749 a month in both segments that have members, but that number carries no meaning: file 08 draws test premiums at random. What keeps health risk out of pricing is the design: the quote and rate tables have no health-status column (Section 3.3)."));
  }
  out.push(H2("5.3 From models to decisions"));
  out.push(Tbl(["Decision (brief)", "How the models are used", "Guardrail"], [
    ["New product", "Offer a diabetes-prevention benefit first in high-risk segments; size it with Model A's prevalence by risk decile", "Product filed with the regulator like any other plan"],
    ["Rate revision", "When a rating area's claims experience changes, Model B shows whether its counties moved segment, which supports or questions the next filing (rate_revision_id in the rate book)", "Rates still vary only by age, tobacco, area and family size"],
    ["Risk", "Expected programme cost and claims; provider network gaps in high-risk segments", "Area-level and aggregate only"],
    ["Prevention outreach", "Invite members in the top 25% of Model A scores, if they gave analytics consent", "Human review; opt-out; never affects coverage or price"],
  ], [1800, 5300, 2980]),
  Gap());
  out.push(P("**Into the database (ml/outputs/10_load_model_outputs.sql).** The models' outputs go back into the Part II schema so that applications use them through SQL: both models are registered in insight.model_registry (a new task type AREA_SEGMENT is added to its CHECK constraint); ref.us_state and ref.county are completed to every US county; new tables insight.county_segment_profile and insight.county_segment hold the segments. The file ends with a query that places CareBridge's members and quotes in the segments."));
  out.push(Img("figures/screens/H_10_model_outputs.png", 1498, 227, 6.8));
  out.push(Caption("Screenshot H. Supabase after 10_load_model_outputs.sql: US counties, CareBridge members, quotes and average quoted premium per segment."));
  out.push(P("The result is identical on Supabase and locally. CareBridge's test members sit in segments S0 and S2 only. The average quoted premium is about the same in both ($749.4 to $749.8 a month) only because file 08 draws test premiums at random, so it is not evidence about pricing."));
  return out;
}
const s5 = mlSection();

// ------------------------------------------------------------------------------------------
const s6 = [
  H1("6. Growing the data lake into a Big Data platform"),
  H2("6.1 What Part III added to the lake"),
  Tbl(["Zone", "New object", "Produced by"], [
    ["Bronze", "nhanes_2021_2023/*.xpt (13 SAS transport files), places/places_county_2025.csv", "Downloaded unchanged from CDC (links in README.md); not included in this archive"],
    ["Silver", "nhanes_adults.csv: one typed row per adult, features + labels, documented codes", "ml/prepare_nhanes.py"],
    ["Silver", "county_profile: one row per county, 14 measures", "BigQuery block [1] and ml/county_segments.py"],
    ["Gold", "Model artefacts (risk_model.pkl), metrics, fairness report, segment files, charts", "ml/train_risk_model.py, ml/county_segments.py"],
    ["Gold -> SQL", "insight.model_registry rows, insight.county_segment(_profile)", "ml/outputs/10_load_model_outputs.sql"],
  ], [1300, 5200, 3580]),
  Gap(),
  P("Each gold output can be traced to the script that made it, the silver table it read and the bronze files behind that (table above). The Part III SQL files do not yet register these new objects in the Part II catalog (lake.data_asset); that is a next step."),
  H2("6.2 How insights feed into the Enterprise Data Architecture (EDA)"),
  P("The brief asks how insights from the data feed into the EDA, the Enterprise Data Architecture designed in Part I. They enter it through the insight schema, which Part II set aside for model outputs: file 10 registers both models in insight.model_registry and stores the county segments in tables keyed to ref.county (Section 5.3). The findings so far, and the questions they raise for CareBridge's own data:"),
  ...(R ? [
    B(`Across ${R.county.counties.toLocaleString("en-US")} counties, the segments differ by ${(Math.max(...R.segments.map((s) => s.DIABETES)) - Math.min(...R.segments.map((s) => s.DIABETES))).toFixed(1)} percentage points in adult diabetes prevalence, together with obesity, inactivity and smoking. Next step: does CareBridge's own claim cost per member follow the same ordering?`),
    B(`At person level, ${fname(Object.entries(R.risk.importance_auc_drop).sort((a, b) => b[1] - a[1])[0][0])} carries most of the signal for diabetes. Next step: which features can CareBridge actually collect, and how many members would share them?`),
  ] : [Todo(PENDING)]),
  B("Quote events (Q6) give the funnel: how many quotes reach PRICED, PRESENTED, ACCEPTED and POLICY_ISSUED, by channel and month. Next step: where do customers drop out, and does the rating area or premium level explain it?"),
  B("The BigQuery correlation query (Section 8) ranks behaviours by how strongly they move with diabetes across counties; correlation is a starting point for analysis, not proof of cause."),
  H2("6.3 Designed for growth"),
  Tbl(["Dimension", "Today", "Design that scales"], [
    ["Volume", "121 MB test database; about 100 MB of public files", "Object storage for the lake (Supabase Storage / ADLS / Cloud Storage) grows without limit; BigQuery scans terabytes; time partitions in PostgreSQL keep hot data small; old partitions detach to the lake"],
    ["Velocity", "Batch loads; quote events written by the app", "Event streaming for quote and wearable events (Section 8.2) with the database receiving only aggregates and state changes"],
    ["Variety", "Tables, CSV, SAS transport files, JSONB event details", "Bronze keeps any format; silver standardizes on columnar formats (Parquet) keyed by FIPS code and party id"],
    ["Veracity", "Quality rules Q1-Q6 from Part II", "Same rules run in BigQuery before data reaches gold; failures go to quarantine"],
  ], [1400, 3200, 5480]),
];

// ------------------------------------------------------------------------------------------
const s7fig = [
  Img("figures/fig_reference_architecture_p3.png", 2720, 1192, 9.4),
  Caption("Figure 8. CareBridge reference architecture after Part III. Target services on Azure; the services we actually built on are named after 'built:'."),
];
const s7 = [
  H1("7. Reference architecture, elaborated"),
  P("Figure 8 updates the Part II architecture with what Part III added: the quote workflow as a source and a decision, the physical design in the serving layer, BigQuery analytics and model training in the processing layer, and streaming ingestion. The tables below describe it from the five viewpoints the brief asks for."),
  H2("7.1 Business view"),
  Tbl(["Capability", "Business owner", "Supported by"], [
    ["Sell and issue policies", "Sales, underwriting", "Quote workflow (Section 3), rate book"],
    ["Book and deliver care", "Member services, providers", "Part I/II operational schema, physical design Q1-Q2"],
    ["Pay claims", "Claims operations", "Claims tables, BRIN and claim-month view"],
    ["Design products, file rates", "Actuarial, product", "County segments, claims forecasting, rate_revision_id"],
    ["Prevent chronic disease", "Care management", "Risk model, consent, outreach"],
  ], [3000, 2600, 4480]),
  H2("7.2 Application view"),
  Tbl(["Application", "Reads", "Writes"], [
    ["Member and agent app (booking, quoting, enrolment)", "mv_provider_directory, live slots, plan_rate", "appointment, quote, quote_member, quote_event, policy"],
    ["Rating engine", "plan_rate, county_rating_area", "quote.monthly_premium, quote_event"],
    ["Claims system", "policy, coverage", "claim, claim_item, claim_diagnosis"],
    ["Analytics and ML", "Lake silver zone, BigQuery, mv_patient_features", "Lake gold zone, insight schema"],
    ["Dashboards", "mv_claim_month, mv_county_profile, county_segment", "-"],
  ], [3300, 3500, 3280]),
  H2("7.3 DIKW view"),
  Tbl(["Level", "In CareBridge", "Example from Part III"], [
    ["Data", "Raw records and files", "NHANES .xpt files; quote events; claims rows"],
    ["Information", "Cleaned, linked, organized", "nhanes_adults silver table; county_profile; mv_claim_month"],
    ["Knowledge", "Patterns and models", "Diabetes-risk model; K-means segments; correlation of behaviours with diabetes"],
    ["Wisdom", "Decisions taken with judgement and rules", "Launch a prevention benefit in high-risk segments; support a rate filing; never price individuals by risk"],
  ], [1500, 3200, 5380]),
  H2("7.4 Infrastructure view"),
  Tbl(["Layer", "Target (Azure)", "Built for the course", "Equivalent because"], [
    ["Operational database", "Azure Database for PostgreSQL Flexible Server", "Supabase (PostgreSQL 16)", "Same engine; partitions, BRIN, pg_trgm, materialized views, pg_cron work on both"],
    ["Data lake", "ADLS Gen2", "Supabase Storage (bronze / silver / gold buckets)", "S3-style object storage with folders and access policies"],
    ["Analytics warehouse", "Azure Synapse / Databricks SQL", "Google BigQuery sandbox", "Serverless SQL over large tables, pay per query"],
    ["Machine learning", "Azure Machine Learning", "scikit-learn + BigQuery ML", "Same algorithms; registry kept in the database"],
    ["Streaming", "Azure Event Hubs + Stream Analytics", "Designed, not built (Section 8.2)", "BigQuery sandbox does not allow streaming"],
  ], [1800, 2600, 2600, 3080]),
  H2("7.5 Governance view"),
  Tbl(["Concern", "Control", "Where it is enforced"], [
    ["Consent", "Only members with active ANALYTICS consent are scored or used for features", "v_patient_features_current; Part II trigger on patient_risk_score"],
    ["Fair and lawful pricing", "Rates use only age, tobacco, rating area, family size; no health status in quote tables", "06 schema (no health-status column; comment on ods.plan_rate)"],
    ["Model accountability", "Every model registered with version, algorithm, fairness report; scores only from APPROVED models", "insight.model_registry and its CHECK constraints"],
    ["Fairness", "AUC and true-positive rate per sex, age band, race / ethnicity before approval", "ml/outputs/risk_fairness.csv"],
    ["Privacy", "Public de-identified data for training; synthetic members; no PHI in BigQuery", "Lake zones and access policies"],
    ["Data quality and lineage", "Quality rules, quarantine, data_asset catalog", "Part II lake catalog"],
    ["Retention", "Old partitions detached and archived", "P1-P3 partitioning"],
  ], [2000, 4600, 3480]),
];

// ------------------------------------------------------------------------------------------
const s8 = [
  H1("8. Cloud Big Data analytics and streaming"),
  H2("8.1 Batch analytics on BigQuery"),
  P("The brief asks us to use cloud services to extract, filter, store, analyze and present data. We used the BigQuery sandbox, which is free and needs no credit card, and BigQuery ML, which trains models with SQL inside the warehouse so data never leaves it. bigquery/bq_analytics.sql holds six blocks; bigquery/bq_steps.md explains each click."),
  Tbl(["Step", "Service", "What happens"], [
    ["Extract", "BigQuery data upload", "places_county_2025.csv and nhanes_adults.csv are loaded as tables with automatic schema detection"],
    ["Filter", "BigQuery SQL [1]", "Keep 14 of about 40 measures; drop national and state rows; pad FIPS codes"],
    ["Store", "BigQuery table county_profile", "CREATE TABLE AS SELECT with PIVOT: one row per county"],
    ["Analyze", "BigQuery SQL [2], BigQuery ML [3]-[6]", "Correlations; K-means with standardized features; logistic regression with a 25% evaluation split and global feature attributions"],
    ["Present", "BigQuery result grids and charts; database tables for dashboards", "Segment table and model metrics; the same results reach the operational database through file 10"],
  ], [1300, 3000, 5780]),
  Gap(),
  P("Running the same analysis in two places is deliberate: BigQuery ML shows the analysis scaling to a cloud warehouse with no infrastructure, and the Python version gives full control over validation and fairness. The screenshots below come from our BigQuery sandbox run on 1 December 2026."),
  Img("figures/screens/I_bq_county_profile.png", 1381, 631, 6.0),
  Caption("Screenshot I. Extract, filter and store: CREATE TABLE AS SELECT with PIVOT gives 2,956 counties in 49 states, the same set as the Python pipeline."),
  Img("figures/screens/J_bq_correlation.png", 1381, 829, 5.6),
  Caption("Screenshot J. Analyze: correlation of each county-level behaviour with diabetes prevalence."),
  P("Across counties, physical inactivity moves most closely with diabetes (r = 0.87), followed by short sleep, smoking and obesity (0.68-0.74) and the share without health insurance (0.63). Depression shows almost no relation (0.02), and binge drinking is negatively related (-0.65); a likely reason, which we did not test, is that it is more common in wealthier counties. These are area-level correlations, so they suggest where to look next, not what causes diabetes in a person."),
  Img("figures/screens/K_bq_kmeans.png", 1199, 750, 5.8),
  Caption("Screenshot K. BigQuery ML K-means (k = 4) and the profile of each segment."),
  Img("figures/screens/L1_bq_logreg_evaluate.png", 1299, 635, 5.8),
  Caption("Screenshot L1. BigQuery ML logistic regression on NHANES: evaluation on a 25% hold-out."),
  Img("figures/screens/L2_bq_logreg_explain.png", 1186, 862, 5.2),
  Caption("Screenshot L2. Global feature attributions of the BigQuery ML model."),
  H3("Cloud and Python results compared"),
  Tbl(["Result", "BigQuery (cloud)", "Python (scikit-learn)", "Verdict"], [
    ["Counties with all 14 measures", "2,956 in 49 states", "2,956 in 49 states", "Identical"],
    ["Correlations with diabetes", "0.873 inactivity ... -0.651 binge drinking", "Same seven values to 3 decimals", "Identical"],
    ["K-means segments (diabetes %)", "1,294 (9.3), 976 (11.6), 327 (12.8, uninsured 20.5%), 359 (15.3)", "1,083 (9.1), 985 (11.0), 293 (13.0, uninsured 21.4%), 595 (14.2)", "Same four types of county; boundaries differ"],
    ["Logistic regression AUC", "0.771 (10 features)", "0.765 (12 features)", "Agree"],
    ["Strongest drivers", "Age, waist size, income-to-poverty ratio, BMI", "Age, waist size, BMI (random forest); age, income ratio, waist (logistic odds ratios)", "Agree"],
  ], [2200, 2800, 2800, 2280], { size: 17 }),
  Gap(),
  P("The K-means boundaries differ because K-means starts from random centres and stops at a local optimum: BigQuery found a smaller, more extreme high-risk group (359 counties at 15.3% diabetes) where Python found a broader one (595 at 14.2%). Both runs find the same four kinds of county (healthier, average, high uninsured, high cardiometabolic risk), which is the finding the business uses. The logistic regression in BigQuery reaches about the same AUC as our Python logistic regression (0.771 against 0.765, on different random splits); the random forest in Python remains the better model (AUC 0.828), which is why it is the one registered in the database."),
  H2("8.2 Streaming design"),
  P("Two CareBridge data flows are streams rather than files: quote events (every click in the quote process) and, later, wearable readings for a wellness programme. We designed but did not build the streaming path, because the free BigQuery sandbox does not accept streaming inserts."),
  Tbl(["Stage", "Azure (target)", "Google Cloud equivalent", "Design rule"], [
    ["Collect", "Event Hubs", "Pub/Sub", "App publishes one JSON message per event; topic per event type"],
    ["Filter and enrich", "Stream Analytics", "Dataflow", "Drop test traffic; add rating area; window per 5 minutes"],
    ["Store raw", "ADLS bronze (Capture)", "Cloud Storage bronze", "Every event kept unchanged for replay"],
    ["Store aggregates", "PostgreSQL quote_event / Synapse", "BigQuery tables", "Database receives state changes and aggregates only, not every sensor reading"],
    ["Present", "Power BI streaming tiles", "Looker Studio", "Funnel and wellness dashboards updated every few minutes"],
  ], [1600, 2400, 2400, 3680]),
];

// ------------------------------------------------------------------------------------------
const s9 = [
  H1("9. Assumptions, limits and next steps"),
  B("**Fictional operational data.** All CareBridge members, quotes, claims and rates are generated. Benchmark numbers show relative effects at a stated volume, not production performance."),
  B("**Public training data.** NHANES is a national sample of about 12,000 people across all ages, not an insurer's members. Model A shows the method; it must be re-trained on consenting members before any use, and NHANES survey weights would be needed for population estimates."),
  B("**Cross-sectional label.** NHANES measures diabetes at one point in time, so Model A detects current (possibly undiagnosed) diabetes rather than predicting future onset. A true onset model needs follow-up data from claims."),
  B("**County level is not person level.** Segments describe places; reading them as facts about individuals would be an ecological fallacy."),
  B("**Streaming designed, not built,** because of sandbox limits."),
  P("**Next steps:** run the claim-forecasting use case on mv_claim_month; add pg_cron jobs for refresh and CLUSTER; re-train Model A on member data with survey-style follow-up; ask a reviewer to approve or reject the models based on the fairness report."),
];

const appA = [
  H1("Appendix A. Archive contents and how to run"),
  Tbl(["Path", "Content"], [
    ["p2_logical_model_ref/01-05", "Part II schema, sample data, 22 constraint tests, Supabase asset registration (unchanged)"],
    ["physical_model/06_quote_extension.sql", "Quote, rate book and rating areas"],
    ["physical_model/07_physical_design.sql", "Partitioning, indexes, clustering, storage parameters, materialized views, refresh routine"],
    ["physical_model/08_volume_data.sql", "Fixed-seed fictional test volume"],
    ["physical_model/09_benchmark.sql", "Eight queries with and without the design"],
    ["physical_model/supabase_part3_steps.md", "Cloud deployment steps"],
    ["workflow/", "Use-case and BPMN diagrams (SVG, PNG) and the script that draws them"],
    ["ml/prepare_nhanes.py, train_risk_model.py, county_segments.py", "Data preparation and the two models"],
    ["ml/make_load_sql.py, run_all.sh", "Write SQL file 10; run everything"],
    ["ml/outputs/", "Metrics (JSON), fairness and segment tables (CSV), charts, trained model, 10_load_model_outputs.sql"],
    ["bigquery/", "bq_analytics.sql and bq_steps.md"],
    ["frontend/index.html", "Clickable prototype: quote-to-policy workflow, doctor booking, claims dashboard, county insights, customer account (Appendix C)"],
    ["figures/", "Architecture and benchmark figures with their scripts; screens/ holds the Supabase and BigQuery screenshots"],
  ], [3800, 6280]),
  Gap(),
  ...Code([
    "createdb carebridge   # or: the Part II Supabase project",
    "for f in p2_logical_model_ref/0[1-5]*.sql physical_model/0[6-9]*.sql; do psql -d carebridge -f $f; done",
    "cd ml && bash run_all.sh <folder with NHANES *_L.xpt> <places_county_2025.csv>",
    "psql -d carebridge -f ml/outputs/10_load_model_outputs.sql",
  ]),
];

const appB = [
  H1("Appendix B. Part II cloud deployment that Part III runs on"),
  P("These screenshots come from our Part II submission. They show the Supabase project the Part III files are added to: the Part II schema with its 22 passing constraint tests, the tables, and the bronze / silver / gold storage buckets of the data lake with their catalog."),
  Img("figures/p2_screens/image4.png", 1523, 459, 6.6),
  Caption("Figure B1. Part II constraint tests on Supabase: 22 of 22 rules reject bad data."),
  Img("figures/p2_screens/image5.png", 1757, 1072, 6.0),
  Caption("Figure B2. Supabase Table Editor with the Part II tables (appointment_slot shown)."),
  Img("figures/p2_screens/image6.png", 1291, 598, 5.6),
  Caption("Figure B3. Supabase Storage buckets for the bronze, silver and gold zones of the data lake."),
  Img("figures/p2_screens/image7.png", 1512, 411, 6.4),
  Caption("Figure B4. Bronze zone with the public source folders (CDC NHANES, CDC PLACES, EPA AirData)."),
  Img("figures/p2_screens/image8.png", 1041, 369, 5.6),
  Caption("Figure B5. Lake catalog query: registered assets by store, zone and source."),
];

const appC = [
  H1("Appendix C. Front-end prototype of the quote workflow"),
  P("The brief does not ask for a program at this stage; we built a small clickable prototype so the workflow of Section 3 can be tried, not only read. It is one self-contained HTML page (frontend/index.html) with no server: the rate book, plans and counties are copied from 06_quote_extension.sql and the Part II sample data, so the prices match the database to the cent (applicant 45, spouse 43 who smokes and child 12 on Gold PPO in Queens: $2,193.62 a month in both)."),
  B("It walks through UC1-UC11: choose a plan, enter household members (exactly one applicant), pick a county, see the price, then accept, verify identity, set up payment and issue the policy, or decline, or let the quote expire after 30 days."),
  B("Each step appends an event with the same event_type and actor values as ods.quote_event, and a panel shows the INSERT and UPDATE statements the step would run against ods.quote, ods.quote_member, ods.quote_event and ods.insurance_policy."),
  B("The county's health segment from Model B is shown as a staff note and never changes the price, which is how the ACA rule from Section 3.3 looks to a user."),
  B("Four more tabs reuse the physical design of Section 2. Find a doctor searches the provider directory view (P11) and live open slots and books or cancels a visit, showing the INSERT and the partial unique index that stops a slot being booked twice. Claims dashboard draws monthly claims by status from ods.mv_claim_month. County insights shows the four county segments, where our test members live, and the two registered models with their VALIDATED status. My account is one customer profile for a test member (party 200124): her policy, visits, claims and quotes from the test data, plus a timeline of every search, booking and quote made in the prototype."),
  P("A public copy runs on GitHub Pages at https://wyzzz450-ops.github.io/carebridge-demo/ (test data only)."),
  Img("figures/screens/M_frontend_prototype.png", 1280, 1644, 5.4),
  Caption("Figure C1. The prototype after a quote was accepted and converted to policy QHP-000201."),
];

const refs = [
  H1("References"),
  Ref(1, "CDC, PLACES: Local Data for Better Health, County Data, 2025 release", "https://data.cdc.gov/500-Cities-Places/PLACES-Local-Data-for-Better-Health-County-Data-20/swc5-untb"),
  Ref(2, "CDC, PLACES methodology", "https://www.cdc.gov/places/methodology/"),
  Ref(3, "PostgreSQL 16 documentation, Table Partitioning", "https://www.postgresql.org/docs/16/ddl-partitioning.html"),
  Ref(4, "CDC NCHS, NHANES August 2021-August 2023", "https://wwwn.cdc.gov/nchs/nhanes/continuousnhanes/default.aspx?Cycle=2021-2023"),
  Ref(5, "PostgreSQL 16 documentation, BRIN Indexes", "https://www.postgresql.org/docs/16/brin.html"),
  Ref(6, "PostgreSQL 16 documentation, pg_trgm", "https://www.postgresql.org/docs/16/pgtrgm.html"),
  Ref(7, "PostgreSQL 16 documentation, Index-Only Scans and Covering Indexes", "https://www.postgresql.org/docs/16/indexes-index-only-scans.html"),
  Ref(8, "PostgreSQL 16 documentation, Materialized Views", "https://www.postgresql.org/docs/16/rules-materializedviews.html"),
  Ref(9, "PostgreSQL 16 documentation, CLUSTER", "https://www.postgresql.org/docs/16/sql-cluster.html"),
  Ref(10, "Google Cloud, BigQuery sandbox", "https://cloud.google.com/bigquery/docs/sandbox"),
  Ref(11, "Google Cloud, Introduction to BigQuery ML", "https://cloud.google.com/bigquery/docs/bqml-introduction"),
  Ref(12, "OMG, Business Process Model and Notation (BPMN) 2.0", "https://www.omg.org/spec/BPMN/2.0/"),
  Ref(13, "scikit-learn user guide", "https://scikit-learn.org/stable/user_guide.html"),
  Ref(14, "Supabase, Pricing (Free plan limits)", "https://supabase.com/pricing"),
  Ref(15, "CMS CCIIO, Market rules technical summary (ACA rating factors)", "https://www.cms.gov/cciio/resources/files/downloads/market-rules-technical-summary-2-27-2013.pdf"),
];

// =========================================================================================
const footer = new Footer({ children: [new Paragraph({ alignment: AlignmentType.RIGHT, children: [
  new TextRun({ text: "CareBridge · Project Part III · page ", size: 16, color: GREY }),
  new TextRun({ children: [PageNumber.CURRENT], size: 16, color: GREY })] })] });
const portrait = { page: { size: { width: 12240, height: 15840 }, margin: { top: 1080, right: 1080, bottom: 1080, left: 1080 } } };
const letterLandscape = { page: { size: { width: 12240, height: 15840, orientation: PageOrientation.LANDSCAPE }, margin: { top: 720, right: 720, bottom: 720, left: 720 } } };

const doc = new Document({
  creator: "CareBridge team", title: "CareBridge Project Part III",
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
    { properties: portrait, footers: { default: footer }, children: [...cover, ...s1, ...s2, ...s3] },
    { properties: letterLandscape, footers: { default: footer }, children: s3fig },
    { properties: portrait, footers: { default: footer }, children: [...s3b, ...s4, ...s5, ...s6] },
    { properties: letterLandscape, footers: { default: footer }, children: s7fig },
    { properties: portrait, footers: { default: footer }, children: [...s7, ...s8, ...s9, ...appA, ...appB, ...appC, ...refs] },
  ],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync(path.join(__dirname, "CareBridge_Part3_Report.docx"), buf);
  console.log("written", R ? "(with model results)" : "(model results pending)");
});
