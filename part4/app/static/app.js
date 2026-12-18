/* CareBridge Part IV front end: every screen reads and writes the live database through the API.
   Member screens: quote (UC-Q), find a doctor and book (UC-B), my account (UC-M).
   Staff screens: claims, insights, pipeline and models (UC-P), rates (UC-R).
   "Technical details" in the header shows the SQL and use-case notes (elements with class tech-only). */
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const usd = v => v == null ? "-" : "$" + Number(v).toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2});
const usd0 = v => "$" + Math.round(Number(v) || 0).toLocaleString("en-US");
const kusd = v => v >= 1e6 ? "$" + (v / 1e6).toFixed(1) + "M" : "$" + Math.round(v / 1000) + "k";
/* "2026-02-08" is a calendar date: build it in local time, so it never shows as the day before */
const toDate = v => { const s = String(v); return /^\d{4}-\d{2}-\d{2}$/.test(s) ? new Date(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10)) : new Date(s); };
const day = v => v ? toDate(v).toLocaleDateString("en-US", {month: "short", day: "numeric", year: "numeric"}) : "-";
const time = v => v ? new Date(v).toLocaleTimeString("en-US", {hour: "numeric", minute: "2-digit"}) : "";
const when = v => v ? `${day(v)}, ${time(v)}` : "-";
const plural = (n, one, many = one + "s") => `${Number(n).toLocaleString()} ${n === 1 ? one : many}`;
const list = a => a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + " and " + a[a.length - 1];

/* Status codes from the database, shown as plain words with a symbol as well as a colour. */
const STATUS = {
  ACTIVE: ["✓ Active", "good"], APPROVED: ["✓ Approved", "good"], SUCCEEDED: ["✓ Succeeded", "good"], COMPLETED: ["✓ Completed", "good"],
  CONVERTED: ["✓ Became policy", "good"], PAID: ["✓ Paid", "good"], ACCEPTED: ["✓ Accepted", "good"],
  PARTLY_APPROVED: ["◐ Partly approved", "warn"], BOOKED: ["◷ Booked", "wait"], PRESENTED: ["◷ Ready to accept", "wait"],
  SUBMITTED: ["◷ Awaiting review", "wait"], RUNNING: ["◷ Running", "wait"], PENDING: ["◷ Pending", "wait"],
  VALIDATED: ["◆ Needs approval", "info"], DRAFT: ["Draft", "off"], RETIRED: ["Retired", "off"], CANCELLED: ["Cancelled", "off"],
  EXPIRED: ["Expired", "off"], NO_CHANGE: ["No change", "off"], LAPSED: ["Lapsed", "off"],
  DECLINED: ["✕ Declined", "bad"], DENIED: ["✕ Denied", "bad"], FAILED: ["✕ Failed", "bad"], QUARANTINED: ["✕ Held back", "bad"],
  NO_SHOW: ["✕ Missed", "bad"], LOW: ["● Low risk", "good"], MODERATE: ["▲ Moderate risk", "warn"], HIGH: ["◆ High risk", "bad"]};
const label = s => (STATUS[s] || [String(s ?? "").replace(/_/g, " ").toLowerCase()])[0].replace(/^[^A-Za-z]+/, "");
const pill = s => { const [t, c] = STATUS[s] || [String(s).replace(/_/g, " ").toLowerCase(), "off"]; return `<span class="pill ${c}" title="${esc(s)}">${esc(t)}</span>`; };
const BAND_COLOR = {LOW: "var(--em)", MODERATE: "var(--amber)", HIGH: "var(--warn)"};

let META = null;
const NICE = {age: "age", female: "sex", bmi: "body-mass index", waist_cm: "waist", current_smoker: "smoking", former_smoker: "smoking",
  drinks_per_day: "drinking", active_minutes_week: "activity", sedentary_minutes_day: "sitting time", sleep_hours: "sleep",
  phq9_score: "mood", income_poverty_ratio: "income"};
const nice = a => list([...new Set((a || []).map(x => NICE[x] || x))]);

async function api(method, url, body) {
  const t = performance.now();
  const r = await fetch(url, {method, headers: {"content-type": "application/json"}, body: body ? JSON.stringify(body) : undefined});
  const d = await r.json().catch(() => ({}));
  $("#sb").innerHTML = `${esc(method)} ${esc(url.split("?")[0])} &rarr; <b>${r.status}</b> &middot; ${esc(r.headers.get("X-SQL-Statements") ?? "?")} SQL statements, ${esc(r.headers.get("X-SQL-Ms") ?? "?")} ms in DB &middot; ${Math.round(performance.now() - t)} ms total`;
  if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`);
  return d;
}
const store = (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch {} };

/* ------------------------------------------------------------------ header: routing, menu, theme, technical details */
const VIEWS = ["login", "quote", "doctors", "provider", "facility", "account", "doctor", "clinic", "billing", "claims", "insights", "pipeline", "rates", "users"];
/* What each role sees. The server checks the same rules on every request (401 / 403). */
const NAV = {
  GUEST: ["Guest", [["quote", "Get a quote"], ["doctors", "Find care"], ["login", "Sign in"]]],
  PATIENT: ["Patient", [["account", "My account"], ["doctors", "Find care"], ["quote", "Get a quote"]]],
  DOCTOR: ["Doctor", [["doctor", "My schedule"], ["doctors", "Find care"]]],
  CLINIC_STAFF: ["Clinic staff", [["clinic", "Clinic dashboard"], ["doctors", "Find care"]]],
  BILLING_STAFF: ["Insurance staff", [["billing", "Claims queue"], ["claims", "Claims"], ["insights", "Insights"]]],
  ADMIN: ["Admin", [["pipeline", "Pipeline & models"], ["rates", "Rates"], ["insights", "Insights"], ["claims", "Claims"], ["users", "Users"]]],
};
const ROLE_NAME = {PATIENT: "patient", DOCTOR: "doctor", CLINIC_STAFF: "clinic staff", BILLING_STAFF: "insurance billing staff", ADMIN: "administrator"};
const role = () => META.user ? META.user.role : "GUEST";
function renderNav() {
  const [grp, links] = NAV[role()];
  $("#navs").innerHTML = `<nav aria-label="${esc(grp)} screens"><span class="grp">${esc(grp)}</span>${links.map(([v, t]) => `<a class="nl" href="#${v}" data-v="${v}">${esc(t)}</a>`).join("")}</nav>`;
  $("#who").innerHTML = META.user ? `${esc(META.user.name)} · ${ROLE_NAME[META.user.role]} <button class="hb" type="button" id="signout" style="display:inline-flex;margin-left:6px">Sign out</button>` : "Not signed in";
  if ($("#signout")) $("#signout").onclick = async () => { await api("POST", "/api/logout"); META.user = null; SAVED_INS = null; renderNav(); location.hash = "#quote"; route(); };
}
function route() {
  const [v0, arg] = location.hash.slice(1).split("/");
  const v = VIEWS.includes(v0) ? v0 : NAV[role()][1][0][0];
  VIEWS.forEach(x => { $("#v-" + x).hidden = x !== v; });
  $$(".nl").forEach(a => a.dataset.v === v ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  setMenu(false);
  ({account: loadAccount, claims: loadClaims, insights: loadInsights, pipeline: loadPipeline, rates: loadRates, login: loadLogin,
    provider: () => loadProvider(arg), facility: () => loadFacility(arg), doctor: loadDoctor, clinic: loadClinic,
    billing: loadBilling, users: loadUsers, quote: renderMembersForUser})[v]?.();
}

/* ------------------------------------------------------------------ UC-A sign in */
function loadLogin() {
  $("#lu").value = ""; $("#lp").value = ""; $("#lErr").hidden = true;
  $("#demoUsers").innerHTML = [["elena", "Patient: Elena Corhon"], ["dr.ito", "Doctor: Dr Morgan Ito-28"], ["clinic", "Clinic staff: Synthetic Site 29"],
    ["billing", "Insurance billing staff"], ["admin", "Administrator"]].map(([u, l]) => `<button class="chip" type="button" data-u="${u}">${esc(l)} (${u})</button>`).join("");
  $$("#demoUsers [data-u]").forEach(b => b.onclick = () => { $("#lu").value = b.dataset.u; $("#lp").value = "carebridge"; });
}
async function signIn(e) {
  e?.preventDefault?.();
  $("#lErr").hidden = true;
  try {
    const r = await api("POST", "/api/login", {username: $("#lu").value, password: $("#lp").value});
    META.user = r.user; SAVED_INS = null; rowsFor = null; renderNav();
    location.hash = "#" + NAV[role()][1][0][0]; route();
  } catch (err) { $("#lErr").textContent = err.message; $("#lErr").hidden = false; }
}
function setMenu(open) { $("#top").classList.toggle("open", open); $("#menuBtn").setAttribute("aria-expanded", String(open)); }
const isDark = () => document.documentElement.dataset.theme ? document.documentElement.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
function showTheme() { $("#themeBtn").setAttribute("aria-label", isDark() ? "Switch to light mode" : "Switch to dark mode"); }
function showTech() { $("#techBtn").setAttribute("aria-pressed", String(document.documentElement.classList.contains("tech"))); }

/* ------------------------------------------------------------------ UC-Q quote */
let plan = 1, rows = [], QUOTE = null, PRICED = null, stale = false;
function renderSteps() {
  const st = QUOTE?.status, done = st === "CONVERTED", priced = !!st;
  $("#qsteps").innerHTML = ["Plan", "Who is covered", "Where and when", "Review"].map((l, i) => {
    const cur = priced ? (i === 3 && !done) : i === 0, ok = priced && (i < 3 || done);
    return `<li class="${cur ? "cur" : ok ? "ok" : ""}"${cur ? ' aria-current="step"' : ""}><i>${ok ? "✓" : i + 1}</i>${l}</li>`; }).join("");
}
function renderPlans() {
  $("#plans").innerHTML = META.plans.map(p => `<button type="button" class="plan" aria-pressed="${p.plan_id === plan}" data-id="${p.plan_id}">
    <span class="ph"><b>${esc(p.plan_name)}</b><span class="mini">${esc(p.plan_type)}</span></span>
    <ul>${p.benefits.map(b => `<li>${esc(b.benefit_name)}: ${Number(b.copay) ? usd(b.copay) + " copay" : "no copay"}${b.coverage_limit ? `, up to ${usd0(b.coverage_limit)}` : ""}</li>`).join("")}</ul></button>`).join("");
  $$(".plan").forEach(b => b.onclick = () => { plan = +b.dataset.id; renderPlans(); markStale(); });
}
let rowsFor = null;
function renderMembersForUser() {
  const key = META.user ? META.user.username : "guest";
  if (rowsFor === key) return;
  rowsFor = key;
  rows = META.user && META.user.role === "PATIENT" ? [{me: true, role: "APPLICANT", tobacco: false}]
    : [{role: "APPLICANT", first_name: "", last_name: "", date_of_birth: "", tobacco: false}];
  renderMembers();
}
function renderMembers() {
  $("#members").innerHTML = rows.map((m, i) => `<div class="mrow2">
    ${m.me ? `<div class="me"><b>${esc(META.user.name)}</b><div class="mini">Applicant (you) · member ${META.user.party_id}</div></div>` :
    `<div><label for="m${i}f">First name</label><input type="text" id="m${i}f" data-i="${i}" data-k="first_name" value="${esc(m.first_name)}"></div>
     <div><label for="m${i}l">Last name</label><input type="text" id="m${i}l" data-i="${i}" data-k="last_name" value="${esc(m.last_name)}"></div>
     <div><label for="m${i}d">Date of birth</label><input type="date" id="m${i}d" data-i="${i}" data-k="date_of_birth" value="${esc(m.date_of_birth)}"></div>`}
    <div><label for="m${i}r">Role</label><select id="m${i}r" data-i="${i}" data-k="role">${[["APPLICANT", "Applicant"], ["SPOUSE", "Spouse"], ["CHILD", "Child"], ["DEPENDENT", "Other dependant"]].map(([v, t]) => `<option value="${v}" ${m.role === v ? "selected" : ""}>${t}</option>`).join("")}</select></div>
    <label class="chk"><input type="checkbox" data-i="${i}" data-k="tobacco" ${m.tobacco ? "checked" : ""}> Uses tobacco</label>
    ${i ? `<button class="btn ghost sm" type="button" data-del="${i}">Remove</button>` : "<span></span>"}</div>`).join("");
  $$("#members [data-k]").forEach(el => el.oninput = el.onchange = () => {
    const m = rows[+el.dataset.i]; m[el.dataset.k] = el.type === "checkbox" ? el.checked : el.value; markStale(); });
  $$("#members [data-del]").forEach(b => b.onclick = () => { rows.splice(+b.dataset.del, 1); renderMembers(); markStale(); });
}
/* Pricing writes a quote to the database, so it runs on the button, not on every keystroke;
   a change after pricing says the price is out of date. */
function markStale() {
  if (QUOTE?.status !== "PRESENTED" || stale) return;
  stale = true;
  $("#meta").innerHTML = `<b style="color:var(--warn)">You changed your choices.</b> Press Get my price again for an up-to-date price.`;
}
async function getQuote() {
  $("#qErr").hidden = true;
  const members = rows.map(m => m.me ? {role: m.role, party_id: META.user.party_id, tobacco: !!m.tobacco}
    : {role: m.role, first_name: m.first_name, last_name: m.last_name, date_of_birth: m.date_of_birth, sex: "X", tobacco: !!m.tobacco});
  $("#price").disabled = true;
  try {
    const d = await api("POST", "/api/quotes", {plan_id: plan, county_fips: $("#county").value, effective_date: $("#start").value, members});
    PRICED = d; await showQuote(d.quote.quote_number);
  } catch (e) { $("#qErr").textContent = e.message; $("#qErr").hidden = false; }
  $("#price").disabled = false;
}
async function showQuote(num, confirming = false) {
  const d = await api("GET", `/api/quotes/${num}`);
  const q = QUOTE = d.quote; stale = false;
  const n = d.members.length, county = META.counties[$("#county").value] || "";
  $("#qno").textContent = `Your quote · ${q.quote_number}`;
  $("#status").outerHTML = pill(q.status).replace("<span ", '<span id="status" ');
  $("#total").innerHTML = `${usd(q.monthly_premium)} <small>a month</small>`;
  $("#meta").textContent = `${d.plan} · ${county} · starts ${day(q.requested_effective_date)} · offer valid until ${day(q.expires_at)}`;
  const lines = PRICED?.lines || [];
  const roleName = {APPLICANT: "Applicant", SPOUSE: "Spouse", CHILD: "Child", DEPENDENT: "Dependant"};
  $("#lines").innerHTML = d.members.map(m => { const l = lines.find(x => x.name === m.name);
    return `<tr><td>${esc(m.name)}<div class="mini">${roleName[m.member_role] || esc(m.member_role)} · ${m.tobacco_user ? "tobacco rate" : "standard rate"}</div></td><td>${m.age_at_quote}</td>
      <td class="r nw">${l ? usd(l.monthly_rate) : ""}${l ? `<div class="mini tech-only">${esc(l.rate_revision_id)}</div>` : ""}</td></tr>`; }).join("");
  $("#log").innerHTML = d.events.map(e => `<li><span>${e.event_seq}</span><span>${esc(e.event_type)} <span class="mini">${esc(e.actor)}</span></span><span>${new Date(e.event_at).toLocaleTimeString()}</span></li>`).join("");
  $("#qbar").hidden = false; $("#qbarPlan").textContent = d.plan; $("#qbarTotal").textContent = `${usd(q.monthly_premium)} a month`;
  renderSteps();
  const who = n === 1 ? "1 person" : `${n} people`;
  $("#decide").innerHTML = q.status === "PRESENTED" ? (confirming
      ? `<div class="ask" role="alertdialog" aria-labelledby="cfq"><b id="cfq">Issue this policy?</b><p>${esc(d.plan)} for ${who}, ${usd(q.monthly_premium)} a month, starting ${day(q.requested_effective_date)}.</p>
         <div class="acts"><button class="btn" id="accYes" type="button">Yes, issue policy</button><button class="btn ghost" id="accNo" type="button">Go back</button></div></div>`
      : `<p class="hint">This offer is valid until ${day(q.expires_at)}. Accepting issues your policy straight away.</p>
         <p class="techline tech-only">The price comes from the rate book in force on the start date (ods.rate_for). Accepting issues the policy in one transaction.</p>
         <div class="acts"><button class="btn" id="acc" type="button">Accept and issue policy</button><button class="btn no" id="dec" type="button">Decline</button></div>`)
    : q.status === "CONVERTED" ? `<div class="done" role="status"><b class="t">Policy issued</b>Your policy starts ${day(q.requested_effective_date)}. Your member card and first bill are in <a href="#account">My account</a>.<p class="techline tech-only" style="color:inherit">policy_id ${q.policy_id}: owner, payer, covered members, benefits and the first premium written in one transaction</p></div>`
    : `<div class="note" role="status">This quote is ${label(q.status).toLowerCase()}. <button class="btn ghost sm" id="again" type="button">Start again</button></div>`;
  if ($("#acc")) $("#acc").onclick = () => showQuote(num, true);
  if ($("#accNo")) $("#accNo").onclick = () => showQuote(num);
  if ($("#accYes")) $("#accYes").onclick = async () => { try { await api("POST", `/api/quotes/${num}/accept`); showQuote(num); } catch (e) { $("#qErr").textContent = e.message; $("#qErr").hidden = false; } };
  if ($("#dec")) $("#dec").onclick = async () => { await api("POST", `/api/quotes/${num}/decline`); showQuote(num); };
  if ($("#again")) $("#again").onclick = resetQuote;
}
function resetQuote() {
  QUOTE = PRICED = null; stale = false;
  $("#qno").textContent = "Your quote"; $("#status").outerHTML = '<span class="pill off" id="status">Not priced yet</span>';
  $("#total").textContent = "-"; $("#meta").textContent = "Fill in the steps and press Get my price."; $("#lines").innerHTML = ""; $("#log").innerHTML = "";
  $("#decide").innerHTML = '<p class="hint">Get your price first.</p>'; $("#qbar").hidden = true; renderSteps();
}

/* ------------------------------------------------------------------ UC-B doctors */
let DOCS = [], dLimit = 8;
const firstSlot = x => x.slots.length ? x.slots[0].start : "9999";
async function searchDoctors(e) {
  e?.preventDefault?.();
  const p = new URLSearchParams({specialty: $("#spec").value, county: $("#dcounty").value, day: $("#dday").value});
  DOCS = await api("GET", "/api/doctors?" + p); dLimit = 8;
  renderDoctors();
}
function renderDoctors() {
  const inn = $("#fInn").getAttribute("aria-pressed") === "true", onl = $("#fOnl").getAttribute("aria-pressed") === "true";
  const bySoon = (a, b) => firstSlot(a).localeCompare(firstSlot(b)) || a.consult_fee - b.consult_fee;
  const open = DOCS.filter(x => x.slots.length && (!inn || x.in_network) && (!onl || x.online))
    .sort($("#dsort").value === "fee" ? (a, b) => a.consult_fee - b.consult_fee || bySoon(a, b) : bySoon);
  const none = DOCS.filter(x => !x.slots.length);
  $("#dbar").hidden = false;
  $("#dsum").textContent = `${plural(open.length, "doctor")} with open times on ${toDate($("#dday").value).toLocaleDateString("en-US", {weekday: "short", month: "short", day: "numeric"})}`;
  $("#docs").innerHTML = open.slice(0, dLimit).map(x => `<article class="doc">
     <div class="dh"><h3><a href="#provider/${x.provider_party_id}">Dr ${esc(x.first_name)} ${esc(x.last_name)}</a></h3><b class="nw">${usd0(x.consult_fee)} visit</b></div>
     <div class="mini">${esc(x.specialty_name)} · <a href="#facility/${x.facility_id}">${esc(x.facility_name)}</a>, ${esc(x.city)}</div>
     <div class="badges">${x.in_network ? '<span class="badge in">In network</span>' : '<span class="badge out">Out of network</span>'}${x.online ? '<span class="badge onl">Online visits</span>' : ""}</div>
     <div class="slots">${x.slots.map(s => `<button class="chip slot" type="button" data-p="${x.provider_party_id}" data-s="${esc(s.start)}">${time(s.start)} · ${s.mode === "ONLINE" ? "online" : "in person"}</button>`).join("")}</div></article>`).join("")
    || `<p class="hint">No doctors with open times match. Try another day${inn || onl ? " or turn off a filter" : ""}.</p>`;
  $$("#docs .chip").forEach(b => b.onclick = () => openBooking(DOCS.find(x => x.provider_party_id === +b.dataset.p), b.dataset.s));
  $("#dmore").hidden = open.length <= dLimit; $("#dmore").textContent = `Show ${Math.min(8, open.length - dLimit)} more`;
  $("#dnone").hidden = !none.length;
  $("#dnoneS").textContent = `${plural(none.length, "doctor has", "doctors have")} no open times that day`;
  $("#dnoneL").innerHTML = none.map(x => `<li>Dr ${esc(x.first_name)} ${esc(x.last_name)} · ${esc(x.specialty_name)} · ${usd0(x.consult_fee)} visit</li>`).join("");
}

/* UC-B3: choose how to pay, give insurance details, see what you will pay, then confirm. */
let SAVED_INS = null;
async function openBooking(doc, start, out = "#booked", refresh = searchDoctors) {
  const slot = doc.slots.find(s => s.start === start) || {};
  const online = slot.mode === "ONLINE";
  const name = `Dr ${esc(doc.first_name)} ${esc(doc.last_name)}`;
  const B = $(out);
  if (role() !== "PATIENT") {
    B.innerHTML = `<div class="note">To book ${name} at ${when(start)}, please <a href="#login">sign in as a patient</a>.</div>`;
    return;
  }
  B.innerHTML = `<section class="box bookp" aria-labelledby="bkH">
    <h2 id="bkH">Book ${name}</h2>
    <p class="hint">${when(start)} · ${online ? "online visit" : "in person at " + esc(slot.facility_name || doc.facility_name)} · visit fee ${usd(doc.consult_fee)}</p>
    <div class="filters" style="margin-bottom:8px"><div><label for="bkType">Type of visit</label><select id="bkType">${Object.entries(META.visit_types).map(([k, v]) => `<option value="${k}" ${k === ($("#vtype")?.value || "CONSULTATION") ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></div>
      <div><label for="bkWhy">Reason (optional)</label><input type="text" id="bkWhy" value="${esc($("#reason")?.value || "")}" placeholder="For example, blood sugar results"></div></div>
    <fieldset class="payw"><legend>How will you pay?</legend>
      <label class="chk"><input type="radio" name="pay" value="ins" checked> Use my insurance</label>
      <label class="chk"><input type="radio" name="pay" value="self"> Pay the full fee myself (${usd(doc.consult_fee)})</label>
    </fieldset>
    <div id="insF">
      <p class="hint">Enter the details from your CareBridge insurance card, or use your saved card.</p>
      <div id="insSaved" class="acts" style="margin:0 0 12px"></div>
      <div class="filters">
        <div><label for="insPol">Policy number</label><input type="text" id="insPol" autocomplete="off" placeholder="For example, SYN-000124"></div>
        <div><label for="insMem">Member ID</label><input type="text" id="insMem" inputmode="numeric" autocomplete="off" placeholder="For example, 200124"></div>
        <div><button class="btn ghost" type="button" id="insChk" style="width:100%">Check my coverage</button></div>
      </div>
      <div id="insRes" aria-live="polite"></div>
    </div>
    <div class="acts"><button class="btn" type="button" id="bkGo">Confirm booking</button><button class="btn ghost" type="button" id="bkX">Choose another time</button></div>
    <p class="err" id="bkErr" hidden></p></section>`;
  B.scrollIntoView({block: "nearest"});
  const payIns = () => $('input[name="pay"]:checked').value === "ins";
  const details = () => ({policy_number: $("#insPol").value.trim(), member_id: $("#insMem").value.trim()});
  const showErr = m => { $("#bkErr").textContent = m; $("#bkErr").hidden = !m; };
  $$('input[name="pay"]').forEach(r => r.onchange = () => { $("#insF").hidden = !payIns(); showErr(""); });
  ["#insPol", "#insMem"].forEach(s => $(s).oninput = () => { $("#insRes").innerHTML = ""; showErr(""); });
  $("#bkX").onclick = () => { B.innerHTML = ""; };

  try { SAVED_INS ??= await api("GET", "/api/me/insurance"); } catch { SAVED_INS = []; }
  $("#insSaved").innerHTML = SAVED_INS.map((c, i) => `<button class="chip" type="button" data-i="${i}">Use my saved card: ${esc(c.policy_number)} · ${esc(c.plan_name)}</button>`).join("");
  $$("#insSaved [data-i]").forEach(b => b.onclick = () => {
    const c = SAVED_INS[+b.dataset.i]; $("#insPol").value = c.policy_number; $("#insMem").value = c.member_id; $("#insRes").innerHTML = ""; showErr(""); });

  $("#insChk").onclick = async () => {
    showErr("");
    try {
      const c = await api("POST", "/api/insurance/check", {...details(), provider_party_id: doc.provider_party_id, slot_start: start});
      $("#insRes").innerHTML = coverageHtml(c);
    } catch (e) { $("#insRes").innerHTML = ""; showErr(e.message); }
  };
  $("#bkGo").onclick = async () => {
    showErr("");
    const req = {provider_party_id: doc.provider_party_id, slot_start: start, visit_type: $("#bkType").value,
                 reason: $("#bkWhy").value.trim() || META.visit_types[$("#bkType").value]};
    if (payIns()) {
      const d = details();
      if (!d.policy_number || !d.member_id) return showErr("Enter your policy number and member ID, or choose to pay the fee yourself.");
      req.insurance = d;
    }
    $("#bkGo").disabled = true;
    try {
      const r = await api("POST", "/api/appointments", req);
      const a = r.appointment, ins = r.insurance;
      const pays = ins ? `You pay ${usd(ins.member_pays)} with policy ${esc(ins.policy_number)}${Number(ins.insurance_saves) > 0 ? ` (insurance covers ${usd(ins.insurance_saves)})` : ` - ${esc(ins.note)}`}`
                       : `You pay the full fee of ${usd(doc.consult_fee)}`;
      B.innerHTML = `<div class="done" role="status"><b class="t">Booked: ${esc(META.visit_types[a.visit_type] || "Visit")} with ${name}, ${when(a.slot_start_time)}</b>Visit ${esc(a.appointment_number)}${a.meeting_link ? ` · join online at <a href="${esc(a.meeting_link)}">${esc(a.meeting_link)}</a>` : ""}<br>${pays}.
        <div class="acts"><button class="btn" id="cx" type="button">Cancel this visit</button></div></div>`;
      $("#cx").onclick = async () => { await api("POST", `/api/appointments/${a.appointment_number}/cancel`); B.innerHTML = `<div class="ok" role="status">Visit ${esc(a.appointment_number)} cancelled; the time is open again.</div>`; refresh(); };
      refresh();
    } catch (e) { showErr(e.message); $("#bkGo").disabled = false; }
  };
}
function coverageHtml(c) {
  const good = c.covered && c.in_network;
  return `<div class="${good ? "ok" : "note"}"><b>${esc(c.plan)} · policy ${esc(c.policy_number)}</b>
    <ul class="covl"><li>${c.covered ? "✓" : "✕"} ${esc(c.benefit || "This visit")} ${c.covered ? "covered" : "not covered"}</li>
    <li>${c.in_network ? "✓ Doctor is in network" : "✕ Doctor is out of network"}</li></ul>
    <p class="covp">You pay <b>${usd(c.member_pays)}</b> of the ${usd(c.consult_fee)} fee. ${esc(c.note)}</p></div>`;
}

/* ------------------------------------------------------------------ UC-M account */
const ROLE = {OWNER: "the owner", PAYER: "the payer", COVERED_MEMBER: "a covered member", BENEFICIARY: "a beneficiary"};
const QEVENT = {STARTED: "Started", DETAILS_ENTERED: "Details entered", PRICED: "Priced", PRESENTED: "Presented", ACCEPTED: "Accepted",
  IDENTITY_VERIFIED: "Identity checked", PAYMENT_SET_UP: "Payment set up", POLICY_ISSUED: "Policy issued", EXPIRED: "Expired", DECLINED: "Declined"};
let SHOW_ALL_ACTIVITY = false;
/* One line per quote, visit or claim. The view gives a visit as "BOOKED <current status>". */
function activityItems(acts, quotes) {
  const groups = [];
  for (const a of acts) {
    let g = groups.find(x => x.kind === a.kind && x.ref === a.ref);
    if (!g) groups.push(g = {kind: a.kind, ref: a.ref, at: a.at, events: []});
    g.events.push(a); if (a.at > g.at) g.at = a.at;
  }
  return groups.sort((a, b) => String(b.at).localeCompare(String(a.at))).map(g => {
    const last = [...g.events].sort((a, b) => String(a.at).localeCompare(String(b.at))).pop().what;
    let text;
    if (g.kind === "VISIT") {
      const st = last.replace(/^BOOKED\s*/, "");
      text = `You booked visit ${esc(g.ref)}${st && st !== "BOOKED" ? ` <span class="mini">(now ${esc(label(st).toLowerCase())})</span>` : ""}`;
    } else if (g.kind === "CLAIM") {
      text = `Claim ${esc(g.ref)}: ${esc(label(last).toLowerCase())}`;
    } else {
      const q = quotes.find(x => x.quote_number === g.ref);
      const what = {POLICY_ISSUED: "became your policy", EXPIRED: "expired without a decision", DECLINED: "was declined", ACCEPTED: "was accepted"}[last];
      text = `${q ? `Quote for ${esc(q.plan)}, ${usd(q.monthly_premium)} a month` : "Quote"} <span class="mini">(${esc(g.ref)})</span>${what ? ` ${what}` : last === "PRESENTED" ? ", ready to accept" : ""}`;
      if (g.events.length > 1) text += `<details><summary>${g.events.length} steps</summary><span class="mini">${g.events.slice().reverse().map(e => esc(QEVENT[e.what] || e.what)).join(" · ")}</span></details>`;
    }
    return `<li><time>${day(g.at)}</time><span>${text}</span></li>`;
  });
}
async function loadAccount(confirmWithdraw = false) {
  const d = await api("GET", "/api/me");
  const p = d.person, active = d.consents.find(c => c.consent_type === "ANALYTICS" && !c.revoked_at);
  const r = d.risk[0];
  const items = activityItems(d.activity, d.quotes);
  $("#acct").innerHTML = `
  <div class="grid2">
   <section class="box"><h2>${esc(p.first_name)} ${esc(p.last_name)}</h2><dl class="prof">
     <dt>Member ID</dt><dd>${p.party_id}</dd><dt>Age</dt><dd>${p.age}</dd>
     ${d.policies.map(x => `<dt>Plan</dt><dd><b>${esc(x.plan)}</b> ${pill(x.status)}<div class="mini">Policy ${esc(x.policy_number)} · since ${day(x.effective_date)} · you are ${list(x.roles.map(r => ROLE[r] || r.toLowerCase()))}</div></dd>`).join("") || "<dt>Plan</dt><dd>No policy yet</dd>"}
     <dt>Data use</dt><dd>${active ? `Analytics consent since ${day(active.granted_at)}` : "No analytics consent"}</dd></dl>
     ${active ? (confirmWithdraw
        ? `<div class="askno" role="alertdialog" aria-labelledby="wq"><b id="wq">Withdraw consent?</b><p>We will stop using your visit notes for prevention checks and delete your risk score. Your cover and premium do not change.</p>
           <div class="acts"><button class="btn no" id="revYes" type="button" style="background:var(--pinkink);color:var(--pink)">Yes, withdraw</button><button class="btn ghost" id="revNo" type="button">Keep consent</button></div></div>`
        : '<div class="acts"><button class="btn no" id="rev" type="button">Withdraw analytics consent</button></div>')
      : '<div class="acts"><button class="btn" id="gr" type="button">Give analytics consent</button></div>'}
   </section>
   <section class="box"><h2>Diabetes prevention check</h2>${r ? `
     <div class="acts" style="margin:0">${pill(r.risk_band)}<span class="mini">Checked ${day(r.scored_at)}</span></div>
     <div class="scale" aria-hidden="true">${["LOW", "MODERATE", "HIGH"].map(b => `<span style="background:${BAND_COLOR[b]}"${b === r.risk_band ? ' class="on"' : ""}></span>`).join("")}</div>
     <div class="scalel" aria-hidden="true"><span>Low</span><span>Moderate</span><span>High</span></div>
     <p>Based on your ${esc(nice(r.top_factors.inputs_observed))} from your visit notes, plus your age and sex.${r.top_factors.inputs_imputed?.length ? ` We don't know your ${esc(nice(r.top_factors.inputs_imputed))}, so the check assumes typical values.` : ""}</p>
     <p class="techline tech-only">score ${Number(r.risk_score).toFixed(2)} · ${esc(r.model_id)} · insight.patient_risk_score</p>
     <div class="note">${r.risk_band === "HIGH" ? "You may be invited to our free diabetes prevention programme. " : ""}Used <b>only</b> to offer prevention support. It never changes your premium or a claim.</div>`
     : `<p class="hint">${active ? "Not checked yet: we check members only when their visit notes hold enough lifestyle information, and only with an approved model." : "Not checked: you have not given analytics consent."}</p>`}
   </section>
  </div>
  <div class="grid2">
   <section class="box"><h2>Health information we hold</h2><p class="hint">Read from your doctors' visit notes. Something wrong? Ask your doctor to correct the note.</p>
     <div class="scroll"><table style="min-width:460px"><thead><tr><th scope="col">Item</th><th scope="col">Value</th><th scope="col">Recorded</th><th scope="col">From</th></tr></thead><tbody>
     ${d.health_data.map(f => { const note = (String(f.storage_uri || "").match(/([^/]+)\.txt$/) || [])[1];
        return `<tr><th scope="row">${esc(f.factor_name)}</th><td>${esc(f.value_text ?? Number(f.value_numeric))} ${esc(f.unit && f.value_numeric != null ? f.unit : "")}</td><td class="nw">${day(f.observed_on)}</td>
        <td>${note ? `Visit note<br><span class="nw">${esc(note)}</span>` : esc(label(f.source))}<div class="techline tech-only">${esc(f.source)}${f.confidence ? ` · conf ${f.confidence}` : ""}${f.span_start != null ? ` · chars ${f.span_start}–${f.span_end}` : ""}</div></td></tr>`; }).join("") || '<tr><td colspan="4">None</td></tr>'}</tbody></table></div></section>
   <section class="box"><h2>Visits and claims</h2>
     <div class="scroll"><table style="min-width:480px"><thead><tr><th scope="col">Visit</th><th scope="col">When</th><th scope="col">Doctor</th><th scope="col">Status</th></tr></thead><tbody>
     ${d.visits.map(v => `<tr><td><b>${esc(v.visit_type_label)}</b><div class="mini">${esc(v.visit_reason)}</div><div class="mini nw">${esc(v.appointment_number)}${v.rescheduled_from ? ` · moved from ${esc(v.rescheduled_from)}` : ""}</div></td><td class="nw">${day(v.slot_start_time)}<br>${time(v.slot_start_time)}</td><td><a href="#provider/${v.provider_party_id}">Dr ${esc(v.doctor)}</a></td>
       <td>${pill(v.status)}${v.insurance ? `<div class="mini">Insurance ${esc(v.insurance.policy_number)} · you pay ${usd(v.insurance.member_pays)}</div>` : ""}
       ${v.claims.map(c => `<div style="font-size:14px;margin-top:4px">Claim ${esc(c.claim_number)} ${esc(label(c.status).toLowerCase())}${c.approved_amount != null ? `, ${usd(c.approved_amount)}` : ""}</div>`).join("")}
       ${v.status === "BOOKED" ? `<div class="acts" style="margin-top:6px"><button class="btn ghost sm" type="button" data-rs="${esc(v.appointment_number)}" data-p="${v.provider_party_id}">Reschedule</button><button class="btn ghost sm" type="button" data-cx="${esc(v.appointment_number)}">Cancel visit</button></div><div class="slots" id="rs-${esc(v.appointment_number)}"></div>` : ""}</td></tr>`).join("") || '<tr><td colspan="4">No visits yet</td></tr>'}</tbody></table></div>
     <h3 style="margin:18px 0 8px">Quotes</h3>
     <div class="scroll"><table><thead><tr><th scope="col">Quote</th><th scope="col">Plan</th><th scope="col">Status</th><th scope="col" class="r">Per month</th></tr></thead><tbody>
     ${d.quotes.map(q => `<tr><td class="nw">${esc(q.quote_number)}</td><td>${esc(q.plan)}</td><td>${pill(q.status)}</td><td class="r">${usd(q.monthly_premium)}</td></tr>`).join("") || '<tr><td colspan="4">None</td></tr>'}</tbody></table></div></section>
  </div>
  <section class="box"><h2>Recent activity</h2><ul class="tl">${items.slice(0, SHOW_ALL_ACTIVITY ? items.length : 8).join("")}</ul>
   ${items.length > 8 && !SHOW_ALL_ACTIVITY ? `<button class="btn ghost" type="button" id="moreAct" style="margin-top:12px">Show older activity (${items.length - 8})</button>` : ""}
   <p class="techline tech-only">ods.v_member_activity</p></section>`;
  if ($("#rev")) $("#rev").onclick = () => loadAccount(true);
  if ($("#revNo")) $("#revNo").onclick = () => loadAccount();
  if ($("#revYes")) $("#revYes").onclick = async () => { await api("POST", "/api/me/consent/revoke"); loadAccount(); };
  if ($("#gr")) $("#gr").onclick = async () => { await api("POST", "/api/me/consent/grant"); loadAccount(); };
  if ($("#moreAct")) $("#moreAct").onclick = () => { SHOW_ALL_ACTIVITY = true; loadAccount(); };
  $$("[data-cx]").forEach(b => b.onclick = async () => { await api("POST", `/api/appointments/${b.dataset.cx}/cancel`); loadAccount(); });
  $$("[data-rs]").forEach(b => b.onclick = async () => {
    const sl = await api("GET", `/api/providers/${b.dataset.p}/slots`), box = $("#rs-" + b.dataset.rs);
    box.innerHTML = sl.length ? `<span class="mini" style="width:100%">Pick a new time with the same doctor:</span>` + sl.slice(0, 8).map(x => `<button class="chip" type="button" data-new="${esc(x.start_time)}">${day(x.start_time)}, ${time(x.start_time)}</button>`).join("") : '<span class="mini">No other open times in the next 14 days.</span>';
    $$("[data-new]", box).forEach(c => c.onclick = async () => {
      try { await api("POST", `/api/appointments/${b.dataset.rs}/reschedule`, {slot_start: c.dataset.new}); loadAccount(); }
      catch (e) { box.innerHTML = `<span class="err">${esc(e.message)}</span>`; } });
  });
}

/* ------------------------------------------------------------------ UC-C hospitals, clinics and profiles */
function setCareMode(m) {
  $("#modeDoc").setAttribute("aria-pressed", String(m === "doctors")); $("#modeFac").setAttribute("aria-pressed", String(m === "facilities"));
  $("#dform").hidden = m !== "doctors"; $("#fform").hidden = m !== "facilities";
  $("#dbar").hidden = true; $("#docs").innerHTML = ""; $("#booked").innerHTML = ""; $("#dmore").hidden = true; $("#dnone").hidden = true;
  m === "doctors" ? searchDoctors() : searchFacilities();
}
async function searchFacilities(e) {
  e?.preventDefault?.();
  const p = new URLSearchParams({q: $("#fq").value, type: $("#ftype").value, county: $("#fcounty").value, specialty: $("#fspec").value});
  const d = await api("GET", "/api/facilities?" + p);
  $("#dbar").hidden = false; $("#dsum").textContent = plural(d.length, "hospital or clinic", "hospitals and clinics");
  $("#docs").innerHTML = d.map(f => `<article class="doc"><div class="dh"><h3><a href="#facility/${f.facility_id}">${esc(f.facility_name)}</a></h3><b class="nw">${plural(f.doctors, "doctor")}</b></div>
     <div class="mini">${f.org_type === "HOSPITAL" ? "Hospital" : "Clinic"} · ${esc(f.org_name)} · ${esc(f.city)} · ${esc(f.phone)}</div>
     <div class="badges">${f.in_network ? '<span class="badge in">In network</span>' : '<span class="badge out">Out of network</span>'}</div>
     <div class="mini">${esc((f.specialties || []).filter(Boolean).join(", "))}</div></article>`).join("") || '<p class="hint">No hospitals or clinics match.</p>';
}
async function loadFacility(id) {
  const d = await api("GET", "/api/facilities/" + id), f = d.facility;
  $("#facBox").innerHTML = `<p class="mini"><a href="#doctors">&larr; Back to search</a></p>
    <h1>${esc(f.facility_name)}</h1><p class="lead">${f.org_type === "HOSPITAL" ? "Hospital" : "Clinic"} of ${esc(f.org_name)} · ${esc(f.line1)}, ${esc(f.city)}, ${esc(f.state_code)} ${esc(f.postal_code)} · ${esc(f.phone)}</p>
    <p class="hint">Insurance networks: ${d.networks.map(n => `${esc(n.org_name)} (${esc(label(n.network_status).toLowerCase())} since ${day(n.start_date)})`).join("; ") || "none"}</p>
    <p class="techline tech-only">UC-C2 · ods.facility, ods.organization, ods.facility_network, ods.mv_provider_directory</p>
    <section class="box"><h2>Doctors here</h2><div class="scroll"><table><thead><tr><th scope="col">Doctor</th><th scope="col">Specialty</th><th scope="col" class="r">Fee</th><th scope="col">Visits</th><th scope="col" class="r">Open times (14 days)</th></tr></thead><tbody>
    ${d.doctors.map(x => `<tr><td><a href="#provider/${x.provider_party_id}">Dr ${esc(x.first_name)} ${esc(x.last_name)}</a></td><td>${esc(x.specialty_name)}</td><td class="r">${usd(x.consult_fee)}</td><td>${[x.in_person && "in person", x.online && "online"].filter(Boolean).join(", ")}</td><td class="r">${x.open_slots}</td></tr>`).join("")}</tbody></table></div></section>`;
}
async function loadProvider(id) {
  const d = await api("GET", "/api/providers/" + id), p = d.provider, f0 = d.facilities[0] || {};
  const doc = {provider_party_id: p.party_id, first_name: p.first_name, last_name: p.last_name, facility_name: f0.facility_name,
               consult_fee: Math.max(0, ...d.facilities.map(f => Number(f.consult_fee))),
               slots: d.slots.map(s => ({start: s.start_time, mode: s.visit_mode, facility_name: s.facility_name}))};
  $("#provBox").innerHTML = `<p class="mini"><a href="#doctors">&larr; Back to search</a></p>
    <h1>Dr ${esc(p.first_name)} ${esc(p.last_name)}</h1>
    <p class="lead">${esc(d.specialties.map(x => x.specialty_name + (x.is_primary && d.specialties.length > 1 ? " (main)" : "")).join(", "))} · in practice since ${p.practice_start_year} (${p.years_in_practice} years) · licence ${pill(p.verification_status === "VERIFIED" ? "ACTIVE" : p.verification_status)} · ${plural(d.visits_completed, "visit")} with CareBridge members</p>
    <p class="techline tech-only">UC-C3 · NPI ${esc(p.npi)} · ods.provider, ods.provider_specialty, ods.provider_facility, ods.v_slot_status</p>
    <div class="grid2"><section class="box"><h2>Where</h2><div class="scroll"><table><thead><tr><th scope="col">Facility</th><th scope="col">City</th><th scope="col" class="r">Fee</th><th scope="col">Visits</th></tr></thead><tbody>
    ${d.facilities.map(f => `<tr><td><a href="#facility/${f.facility_id}">${esc(f.facility_name)}</a></td><td>${esc(f.city)}</td><td class="r">${usd(f.consult_fee)}</td><td>${[f.in_person && "in person", f.online && "online"].filter(Boolean).join(", ")}</td></tr>`).join("")}</tbody></table></div></section>
    <section class="box"><h2>Open times, next 14 days</h2><div class="slots" id="pslots">${doc.slots.map(s => `<button class="chip slot" type="button" data-s="${esc(s.start)}">${day(s.start)}, ${time(s.start)} · ${s.mode === "ONLINE" ? "online" : "in person"}</button>`).join("") || '<span class="mini">No open times.</span>'}</div></section></div>
    <div id="pbooked"></div>`;
  $$("#pslots [data-s]").forEach(b => b.onclick = () => openBooking(doc, b.dataset.s, "#pbooked", () => {}));
}

/* ------------------------------------------------------------------ UC-D role dashboards */
const VT = k => esc(META.visit_types[k] || k);
async function loadDoctor() {
  const d = await api("GET", "/api/doctor"), p = d.profile, now = new Date();
  $("#docBox").innerHTML = `<h1>Dr ${esc(p.first_name)} ${esc(p.last_name)}</h1><p class="lead">Your visits from a week ago to three weeks ahead. Close a visit once it has started. <a href="#provider/${p.party_id}">Your public profile</a></p>
    <p class="techline tech-only">UC-D1 · index ix_appt_provider_time · a doctor can only change their own visits (403 otherwise)</p>
    <div class="kpis">${d.stats.map(x => `<div class="kpi"><b>${x.n.toLocaleString()}</b><span>${esc(label(x.status).toLowerCase())} (all time)</span></div>`).join("")}</div>
    <section class="box"><h2>Schedule</h2><div class="scroll"><table><thead><tr><th scope="col">When</th><th scope="col">Patient</th><th scope="col">Type</th><th scope="col">Reason</th><th scope="col">Status</th></tr></thead><tbody>
    ${d.schedule.map(a => `<tr><td class="nw">${day(a.slot_start_time)}<br>${time(a.slot_start_time)}</td><td>${esc(a.patient)}, ${a.age}</td><td>${VT(a.visit_type)}${a.rescheduled_from ? `<div class="mini">moved from ${esc(a.rescheduled_from)}</div>` : ""}</td><td>${esc(a.visit_reason)}</td>
      <td>${pill(a.status)}${a.status === "BOOKED" && new Date(a.slot_start_time) <= now ? `<div class="acts" style="margin-top:4px"><button class="btn ghost sm" type="button" data-out="COMPLETED" data-n="${a.appointment_number}">Completed</button><button class="btn ghost sm" type="button" data-out="NO_SHOW" data-n="${a.appointment_number}">No-show</button></div>` : ""}</td></tr>`).join("")}</tbody></table></div></section>`;
  $$("[data-out]").forEach(b => b.onclick = async () => { await api("POST", `/api/doctor/appointments/${b.dataset.n}/${b.dataset.out}`); loadDoctor(); });
}
async function loadClinic() {
  const d = await api("GET", "/api/clinic"), f = d.facility;
  $("#clinicBox").innerHTML = `<h1>${esc(f.facility_name)}</h1><p class="lead">${esc(f.org_name)} · ${esc(f.city)} · the next 14 days</p>
    <p class="techline tech-only">UC-D2 · ods.v_slot_status, ods.appointment_slot · staff see and change only their own facility</p>
    <div class="grid2"><section class="box"><h2>Doctors' times</h2><div class="scroll"><table><thead><tr><th scope="col">Doctor</th><th scope="col" class="r">Open</th><th scope="col" class="r">Booked</th><th scope="col" class="r">Blocked</th></tr></thead><tbody>
    ${d.utilisation.map(u => `<tr><td>${esc(u.doctor)}</td><td class="r">${u.open}</td><td class="r">${u.booked}</td><td class="r">${u.blocked}</td></tr>`).join("")}</tbody></table></div>
    <h3 style="margin:18px 0 8px">Add an open time</h3><div class="filters"><div><label for="sdoc">Doctor</label><select id="sdoc">${d.utilisation.map(u => `<option value="${u.provider_party_id}">${esc(u.doctor)}</option>`).join("")}</select></div>
    <div><label for="sstart">Start</label><input type="datetime-local" id="sstart"></div><div><button class="btn" type="button" id="saddBtn" style="width:100%">Add</button></div></div><p class="mini" id="sMsg" aria-live="polite"></p></section>
    <section class="box"><h2>Booked visits</h2><p class="hint">On the day of a visit, check the patient in when they arrive.</p><div class="scroll"><table><thead><tr><th scope="col">When</th><th scope="col">Doctor</th><th scope="col">Patient</th><th scope="col">Type</th></tr></thead><tbody>
    ${d.upcoming.map(a => `<tr><td class="nw">${day(a.slot_start_time)}, ${time(a.slot_start_time)}${a.checked_in_at ? `<div style="margin-top:6px"><span class="pill good">✓ Arrived ${time(a.checked_in_at)}</span></div>` : new Date(a.slot_start_time).toDateString() === new Date().toDateString() ? `<div style="margin-top:6px"><button class="btn sm" type="button" data-in="${esc(a.appointment_number)}">Check in</button></div>` : ""}</td><td>${esc(a.doctor)}</td><td>${esc(a.patient)}</td><td>${VT(a.visit_type)}</td></tr>`).join("")}</tbody></table></div><p class="err" id="ciMsg" role="alert" hidden></p></section></div>`;
  $$("#clinicBox [data-in]").forEach(b => b.onclick = async () => {
    try { await api("POST", `/api/clinic/appointments/${b.dataset.in}/check-in`); loadClinic(); }
    catch (e) { $("#ciMsg").textContent = e.message; $("#ciMsg").hidden = false; } });
  const t = new Date(Date.now() + 3 * 864e5); t.setHours(17, 15, 0, 0);
  $("#sstart").value = new Date(t.getTime() - t.getTimezoneOffset() * 6e4).toISOString().slice(0, 16);
  $("#saddBtn").onclick = async () => {
    try { const r = await api("POST", "/api/clinic/slots", {provider_party_id: +$("#sdoc").value, start: new Date($("#sstart").value).toISOString()});
      $("#sMsg").textContent = `Added ${day(r.slot.start_time)}, ${time(r.slot.start_time)}. Patients can book it now.`; }
    catch (e) { $("#sMsg").textContent = e.message; } };
}
async function loadBilling() {
  const d = await api("GET", "/api/billing");
  $("#billBox").innerHTML = `<h1>Claims queue</h1><p class="lead">Claims waiting for a decision, oldest first.</p>
    <p class="techline tech-only">UC-D3 · partial index ix_claim_submitted · each decision is one transaction; CHECK constraints keep amounts valid</p>
    <div class="kpis">${d.counts.map(x => `<div class="kpi"><b>${x.n.toLocaleString()}</b><span>${esc(label(x.status).toLowerCase())}</span></div>`).join("")}</div>
    <section class="box"><div class="scroll"><table><thead><tr><th scope="col">Claim</th><th scope="col">Received</th><th scope="col">Member and plan</th><th scope="col">Visit</th><th scope="col" class="r">Billed</th><th scope="col">Decision</th></tr></thead><tbody>
    ${d.queue.map(c => `<tr><td class="nw">${esc(c.claim_number)}</td><td class="nw">${day(c.submitted_at)}</td><td>${esc(c.member)}<div class="mini">${esc(c.plan_name)}</div></td><td>${VT(c.visit_type)} with ${esc(c.doctor)}</td><td class="r">${usd(c.billed_amount)}</td>
      <td><div class="acts" style="margin:0"><button class="btn ghost sm" type="button" data-c="${c.claim_number}" data-d="APPROVED">Approve</button><button class="btn ghost sm" type="button" data-c="${c.claim_number}" data-d="PARTLY_APPROVED" data-b="${c.billed_amount}">Part</button><button class="btn ghost sm" type="button" data-c="${c.claim_number}" data-d="DENIED">Deny</button></div></td></tr>`).join("")}</tbody></table></div>
    <p class="err" id="bMsg" hidden></p></section>
    <section class="box"><h2>Recent decisions</h2><div class="scroll"><table><tbody>${d.recent.map(c => `<tr><td>${esc(c.claim_number)}</td><td>${pill(c.status)}</td><td class="r">${usd(c.approved_amount)}</td><td>${when(c.decided_at)}</td></tr>`).join("")}</tbody></table></div></section>`;
  $$("[data-c]").forEach(b => b.onclick = async () => {
    let amount = null;
    if (b.dataset.d === "PARTLY_APPROVED") {
      const td = b.closest("td");
      if (!td.querySelector("input")) { td.insertAdjacentHTML("beforeend", `<div class="acts" style="margin-top:4px"><input type="number" step="0.01" min="0" style="width:110px" aria-label="Approved amount" value="${(Number(b.dataset.b) / 2).toFixed(2)}"><button class="btn sm" type="button">Save</button></div>`);
        td.querySelector(".btn.sm:last-child").onclick = () => decide(b.dataset.c, "PARTLY_APPROVED", td.querySelector("input").value); }
      return;
    }
    decide(b.dataset.c, b.dataset.d, amount);
  });
  async function decide(n, dec, amount) {
    try { await api("POST", `/api/billing/claims/${n}`, {decision: dec, amount}); loadBilling(); }
    catch (e) { $("#bMsg").textContent = e.message; $("#bMsg").hidden = false; }
  }
}
async function loadUsers() {
  const d = await api("GET", "/api/admin/users");
  $("#usersBox").innerHTML = `<div class="scroll"><table><thead><tr><th scope="col">User</th><th scope="col">Role</th><th scope="col">Person</th><th scope="col">Facility</th><th scope="col">Last sign-in</th><th scope="col" class="r">Sign-ins</th></tr></thead><tbody>
    ${d.map(u => `<tr><td>${esc(u.username)}</td><td>${esc(ROLE_NAME[u.role])}</td><td>${esc(u.name)} <span class="mini">(${u.party_id})</span></td><td>${esc(u.facility_name || "-")}</td><td>${when(u.last_login_at)}</td><td class="r">${u.logins}</td></tr>`).join("")}</tbody></table></div>`;
}

/* ------------------------------------------------------------------ claims (staff) */
let CLAIMS = null, CPLAN = "all";
const PLAN_COLORS = ["var(--gold)", "var(--bronze)", "var(--amber)", "var(--pinkink)"];
const niceMax = v => { const p = 10 ** Math.floor(Math.log10(v || 1)), m = v / p; return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p; };
async function loadClaims() { CLAIMS = await api("GET", "/api/claims"); renderClaims(); }
function renderClaims() {
  const all = CLAIMS.rows, plans = [...new Set(all.map(r => r.plan_name))].sort().reverse();
  const rows = all.filter(r => CPLAN === "all" || r.plan_name === CPLAN);
  const shown = CPLAN === "all" ? plans : [CPLAN];
  $("#cplan").innerHTML = [["all", plans.length === 2 ? "Both plans" : "All plans"], ...plans.map(p => [p, p.replace(/^Quillan /, "")])]
    .map(([v, t]) => `<button type="button" data-p="${esc(v)}" aria-pressed="${v === CPLAN}">${esc(t)}</button>`).join("");
  $$("#cplan button").forEach(b => b.onclick = () => { CPLAN = b.dataset.p; renderClaims(); });
  const st = {}; rows.forEach(r => { st[r.status] = (st[r.status] || 0) + r.claims; });
  const KPI = [["SUBMITTED", "Submitted, awaiting review"], ["APPROVED", "Approved"], ["PARTLY_APPROVED", "Partly approved"], ["PAID", "Paid"], ["DENIED", "Denied"], ["DRAFT", "Draft"]];
  $("#claimKpis").innerHTML = KPI.filter(([k]) => st[k] != null).map(([k, t]) => `<div class="kpi"><b>${st[k].toLocaleString()}</b><span>${t}</span></div>`).join("");
  const months = [...new Set(all.map(r => r.month))].sort(), by = {};
  rows.forEach(r => { by[r.month] ??= {}; by[r.month][r.plan_name] = (by[r.month][r.plan_name] || 0) + Number(r.approved_amount || 0); });
  const tot = m => shown.reduce((a, p) => a + (by[m]?.[p] || 0), 0);
  const max = niceMax(Math.max(...months.map(tot), 1)), step = max / 5;
  const ticks = [0, 1, 2, 3, 4, 5].map(i => i * step);
  const cur = META.today.slice(0, 7), years = [...new Set(months.map(m => m.slice(0, 4)))];
  const mname = m => toDate(m + "-01").toLocaleDateString("en-US", {month: "short"});
  $("#clead").textContent = `Claims received in ${list(years)} and the approved cost each month.`;
  $("#clegend").innerHTML = shown.map(p => `<span><i style="background:${PLAN_COLORS[plans.indexOf(p)]}"></i>${esc(p)}</span>`).join("") +
    (months.includes(cur) ? '<span><i style="border:1px dashed var(--mute)"></i>Partial month</span>' : "");
  $("#claimsChart").innerHTML = `<div class="crow" aria-hidden="true"><span></span><div class="plot ax">${ticks.map(t => `<span class="tk" style="left:${t / max * 100}%">${t ? kusd(t) : "$0"}</span>`).join("")}</div><span></span></div>` +
    months.map(m => `<div class="crow${m === cur ? " partial" : ""}"><span>${mname(m)} ${m === cur ? `(to ${+META.today.slice(8)}th)` : m.slice(0, 4)}</span>
      <div class="plot">${ticks.slice(1).map(t => `<span class="grid" style="left:${t / max * 100}%"></span>`).join("")}<div class="bars">${shown.map(p => `<span style="width:${(by[m]?.[p] || 0) / max * 100}%;background:${PLAN_COLORS[plans.indexOf(p)]}" title="${esc(p)} ${usd0(by[m]?.[p])}"></span>`).join("")}</div></div>
      <span class="r nw">${usd0(tot(m))}</span></div>`).join("");
  $("#ctotal").innerHTML = `Total: <b style="color:var(--ink)">${usd0(months.reduce((a, m) => a + tot(m), 0))}</b>`;
  $("#cnote").textContent = months.includes(cur) ? `${mname(cur)} runs only to ${day(META.today)}, so its bar is not comparable with full months.` : "";
}

/* ------------------------------------------------------------------ insights (staff) */
let OUT = [], OPAGE = 0;
async function loadInsights() {
  const d = await api("GET", "/api/insights");
  const M = {DIABETES: "Diabetes", OBESITY: "Obesity", LPA: "Inactivity", CSMOKING: "Smoking", ACCESS2: "Uninsured"};
  $("#segs").innerHTML = d.segments.length
    ? `<section class="box"><h2>County health segments</h2><div class="segs" style="margin-top:12px">${d.segments.map(s => `<div class="sg"><h3>Segment ${s.segment_no}</h3><p class="lab">${esc(s.segment_label)}</p>
       ${Object.keys(M).map(k => `<div class="mrow"><span>${M[k]}</span><span class="tr"><span style="width:${Math.min(100, s.mean_profile[k] * 2.5)}%"></span></span><span class="r">${s.mean_profile[k]}%</span></div>`).join("")}
       <p class="mini">${s.counties.toLocaleString()} US counties · ${s.population_m}M people · <b>${s.members.toLocaleString()} CareBridge members</b></p><p class="techline tech-only">${esc(s.model_id)}</p></div>`).join("")}</div></section>`
    : `<section class="empty"><div><h2>County health segments are waiting for approval</h2><p>The county segment model groups US counties by health risk using CDC PLACES. It shows here once a staff member approves it.</p></div><a class="btn" href="#pipeline">Review on Pipeline &amp; models</a></section>`;
  const order = ["LOW", "MODERATE", "HIGH"], bands = order.map(b => d.risk_bands.find(x => x.risk_band === b)).filter(Boolean);
  const n = bands.reduce((a, b) => a + b.n, 0);
  $("#bmodel").textContent = bands[0] ? bands[0].model_id : "";
  $("#bands").innerHTML = n ? `<div class="stack" aria-hidden="true">${bands.map(b => `<span style="width:${b.n / n * 100}%;background:${BAND_COLOR[b.risk_band]}"></span>`).join("")}</div>
     <div class="kpis" style="margin:12px 0 0">${bands.map(b => `<div class="kpi" style="background:var(--bg)"><span style="font-weight:800;color:${BAND_COLOR[b.risk_band]}">${esc(STATUS[b.risk_band][0])}</span><b>${b.n.toLocaleString()}</b><span>${Math.round(b.n / n * 100)}% of scored · average score ${Number(b.avg_score).toFixed(2)}</span></div>`).join("")}</div>
     <p class="mini" style="margin:12px 0 0">${plural(n, "member")} scored with an approved model.</p>`
    : '<p class="hint">No member has been scored by an approved model yet.</p>';
  OUT = d.outreach; OPAGE = 0; renderOutreach();
}
function renderOutreach() {
  const per = 8, pages = Math.max(1, Math.ceil(OUT.length / per)); OPAGE = Math.min(OPAGE, pages - 1);
  $("#outreach").innerHTML = OUT.slice(OPAGE * per, OPAGE * per + per).map(o => `<tr><td><b>${esc(o.name)}</b><div class="mini">Member ${o.patient_party_id}</div></td>
    <td><div class="sbar"><span class="t"><span style="width:${o.risk_score * 100}%"></span></span><span>${Number(o.risk_score).toFixed(2)}</span></div></td>
    <td>${esc(nice(o.inputs).replace(/^./, c => c.toUpperCase()))}</td></tr>`).join("") || '<tr><td colspan="3">No one is on the list.</td></tr>';
  $("#opage").textContent = OUT.length ? `Showing ${OPAGE * per + 1}–${Math.min(OUT.length, OPAGE * per + per)} of ${OUT.length}` : "";
  $("#oprev").disabled = OPAGE === 0; $("#onext").disabled = OPAGE >= pages - 1;
}

/* ------------------------------------------------------------------ pipeline and models (staff) */
let pollT = null;
const METRIC = {test_auc: "test AUC", silhouette: "silhouette", cv_auc: "cross-validated AUC"};
const ZONE = {BRONZE: "Raw", SILVER: "Cleaned", GOLD: "Ready", LANDING: "Arriving"};
const SOURCE = {CDC_NHANES: "CDC NHANES", CDC_PLACES: "CDC PLACES", CAREBRIDGE_APP: "Visit notes (CareBridge)"};
function gateText(m) {
  const mt = m.metrics || {}, g = mt.quality_gate;
  if (!g) return "";
  const rules = Object.entries(g.rules || {}).map(([k, v]) => `${METRIC[k] || k} ${mt[k] != null ? Number(mt[k]).toFixed(2) : "?"} (needs ${v})`).join(", ");
  const cmp = mt.champion_comparison;
  return `Quality check ${g.passed ? "passed" : "failed"}: ${rules}${cmp ? `; vs the model in use ${esc(cmp.champion)}: ${cmp.challenger_value} vs ${cmp.champion_value}` : ""}`;
}
async function loadPipeline(keepNotes) {
  const notes = {}; $$("#approvals textarea").forEach(t => { notes[t.id] = t.value; });
  const d = await api("GET", "/api/admin/pipeline");
  const scored = d.models.reduce((a, m) => a + (m.status === "APPROVED" ? m.scores || 0 : 0), 0);
  $("#pkpis").innerHTML = [[d.documents.notes, "visit notes read"], [d.documents.factors, "risk factors found"], [scored, "members scored"],
    [d.models.filter(m => m.status === "APPROVED").length, "models in use"], [d.runs.length ? d.runs[0].run_id : 0, "pipeline runs"]]
    .map(([v, l]) => `<div class="kpi"><b>${Number(v).toLocaleString()}</b><span>${l}</span></div>`).join("");
  $("#runBtn").disabled = d.running;
  $("#runBtn").textContent = d.running ? "Running…" : "Run pipeline now";
  if (!$("#pMsg").dataset.keep) $("#pMsg").textContent = d.running ? "Checking the lake for new files" : d.runs.length ? `Last run ${when(d.runs[0].started_at)}` : "";
  $("#approvals").innerHTML = d.models.filter(m => m.status === "VALIDATED").map(m => `<section class="approve" aria-labelledby="ap-${esc(m.model_id)}">
     <div class="hh">${pill("VALIDATED")}<h2 id="ap-${esc(m.model_id)}">${esc(m.model_id)} · ${esc(m.model_name)}</h2></div>
     <p class="hint" style="margin-top:8px">${esc(m.algorithm || "")}${m.training_rows ? ` over ${m.training_rows.toLocaleString()} rows and ${m.features?.length || 0} inputs` : ""}. ${esc(gateText(m))}. Approving it lets it score and show its results.</p>
     <label for="n-${esc(m.model_id)}">Approval note (required): why this model may be used, and its limits</label>
     <textarea id="n-${esc(m.model_id)}" rows="3" placeholder="For example: for prevention planning and rate evidence only; not used for individual pricing.">${esc(notes["n-" + m.model_id] || "")}</textarea>
     <div class="acts"><button class="btn" type="button" data-ap="${esc(m.model_id)}">Approve ${esc(m.model_id)}</button><span class="err" id="e-${esc(m.model_id)}" style="margin:0"></span></div></section>`).join("");
  $$("[data-ap]").forEach(b => b.onclick = async () => {
    const id = b.dataset.ap, note = $("#n-" + id).value.trim();
    if (note.length < 10) { $("#e-" + id).textContent = "Write at least 10 characters: why it may be used, and its limits."; return; }
    try { await api("POST", `/api/admin/models/${id}/approve`, {note}); $("#pMsg").textContent = `${id} approved.`; loadPipeline(); poll(); }
    catch (e) { $("#e-" + id).textContent = e.message; } });
  $("#runs").innerHTML = d.runs.map(r => `<tr><td>${r.run_id}</td><td class="nw">${when(r.started_at)}<div class="mini">${esc(label(r.trigger))}</div></td><td>${pill(r.status)}</td>
     <td>${esc(r.summary || "")}<details><summary class="mini">Steps</summary><ul class="steps">${(r.steps || []).map(s => `<li><b>${esc(s.step)}</b> ${esc(Object.entries(s).filter(([k]) => !["step", "at", "trace"].includes(k)).map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`).join(", "))}</li>`).join("")}</ul></details></td></tr>`).join("")
    || '<tr><td colspan="4">No runs yet.</td></tr>';
  $("#models").innerHTML = d.models.map(m => {
    const mt = m.metrics || {}, fair = mt.fairness_gaps ? Object.entries(mt.fairness_gaps).map(([k, v]) => `${k}: TPR gap ${v.tpr_gap}, AUC gap ${v.auc_gap}`).join("; ") : "";
    const note = m.status === "APPROVED" ? (m.approved_by ? `Approved by ${esc(m.approved_by)}, ${day(m.approved_at)}` : "In use")
      : m.status === "VALIDATED" ? "Waiting for approval (above)" : m.status === "RETIRED" ? "Replaced" : m.status === "DRAFT" ? (m.trained_by_run ? "Failed its quality check" : "Not trained") : "";
    return `<tr><td><b>${esc(m.model_id)}</b><div class="mini">${esc(m.model_name)}</div></td>
      <td style="font-size:14px">${esc(m.algorithm || "")}${m.training_rows ? ` · ${m.training_rows.toLocaleString()} rows · ${m.features.length} inputs` : ""}${gateText(m) ? `<div class="mini">${esc(gateText(m))}</div>` : ""}
        ${m.features ? `<div class="techline tech-only">inputs: ${m.features.map(esc).join(", ")}</div>` : ""}${fair ? `<div class="techline tech-only">fairness (held-out test set): ${esc(fair)}</div>` : ""}</td>
      <td>${pill(m.status)}</td><td style="font-size:14px">${note}${m.approval_note ? `<div class="mini">"${esc(m.approval_note)}"</div>` : ""}</td></tr>`; }).join("");
  $("#assets").innerHTML = d.assets.map(a => `<tr><td>${esc(SOURCE[a.source_id] || a.source_id)}</td><td>${esc(ZONE[a.zone] || a.zone)}</td><td class="r">${a.files}</td><td class="r">${Number(a.rows || 0).toLocaleString()}</td><td class="nw">${when(a.last_ingested)}</td><td class="r">${a.quarantined}</td></tr>`).join("");
  if (d.running) poll();
}
function poll() { clearTimeout(pollT); pollT = setTimeout(() => { if (location.hash === "#pipeline") loadPipeline(); }, 2500); }

/* ------------------------------------------------------------------ rates (staff) */
let RCARD = [];
const band = r => r.age_to == null || r.age_to >= 120 ? `${r.age_from} and over` : `${r.age_from}–${r.age_to}`;
async function loadRates() {
  const p = new URLSearchParams({plan_id: $("#rplan").value, county: $("#rcounty").value, on: $("#ron").value});
  const [card, ev, m] = await Promise.all([api("GET", "/api/rates?" + p), api("GET", "/api/rate-revisions/evidence?plan_id=" + $("#rplan").value), api("GET", "/api/meta")]);
  RCARD = card;
  const ages = [...new Map(card.map(r => [r.age_from, r])).values()].sort((a, b) => a.age_from - b.age_from);
  const rate = (a, t) => card.find(r => r.age_from === a && r.tobacco_user === t)?.monthly_rate;
  $("#rcard").innerHTML = ages.map(a => `<tr><th scope="row">${band(a)}</th><td class="r">${usd(rate(a.age_from, false))}</td><td class="r">${usd(rate(a.age_from, true))}</td></tr>`).join("")
    || '<tr><td colspan="3">No rates in force on that date.</td></tr>';
  $("#rsince").textContent = card[0] ? `In force since ${day(card[0].effective_date)} · ${card[0].rate_revision_id}` : "";
  const planName = $("#rplan").selectedOptions[0]?.textContent || "";
  const tr = ev.claims_trend, max = Math.max(...tr.map(t => Number(t.approved)), 1), half = Math.ceil(tr.length / 2);
  const mn = t => toDate(t.month + "-01").toLocaleDateString("en-US", {month: "short"});
  const pct = Number(ev.h2_vs_h1_monthly_cost_pct);
  $("#evid").innerHTML = tr.length ? `<p class="hint">Approved claim cost per month for ${esc(planName)}. ${mn(tr[half])}–${mn(tr[tr.length - 1])} averaged <b style="color:var(--ink)">${Math.abs(pct)}% ${pct >= 0 ? "more" : "less"}</b> than ${mn(tr[0])}–${mn(tr[half - 1])}.</p>` +
      tr.map((t, i) => `<div class="hbar"><span>${mn(t)}</span><span class="t"><span style="width:${t.approved / max * 100}%;background:${i >= half ? "var(--gold)" : "#8fa8e8"}"></span></span><span class="r">${kusd(t.approved)}</span></div>`).join("") +
      `<div class="legend" style="margin-top:10px"><span><i style="background:#8fa8e8"></i>${mn(tr[0])}–${mn(tr[half - 1])}</span><span><i style="background:var(--gold)"></i>${mn(tr[half])}–${mn(tr[tr.length - 1])}</span></div>` +
      (ev.member_segments.length ? `<p class="hint" style="margin-top:10px">Members by county health segment: ${ev.member_segments.map(s => `segment ${s.segment_no}: ${s.members.toLocaleString()}`).join(" · ")}</p>` : "")
    : '<p class="hint">No approved claims for this plan yet.</p>';
  $("#revs").innerHTML = m.rate_revisions.map(r => `<tr><td class="nw">${esc(r.rate_revision_id)}</td><td class="nw">${day(r.effective_date)}</td><td>${r.plan_id ? esc(META.plans.find(p => p.plan_id === r.plan_id)?.plan_name) : "All plans"}</td><td class="r">${r.pct_change > 0 ? "+" : ""}${r.pct_change}%</td><td>${pill(r.status)}</td><td class="mini">${esc(r.rationale)}</td></tr>`).join("");
  $("#rConfirm").innerHTML = "";
  ratePreview();
}
function ratePreview() {
  const f = 1 + (Number($("#rpct").value) || 0) / 100;
  const r = RCARD.find(x => x.age_from <= 39 && (x.age_to == null || x.age_to >= 39) && !x.tobacco_user), t = RCARD.find(x => x.age_from === r?.age_from && x.tobacco_user);
  $("#rprev").innerHTML = r ? `For a 39-year-old: no tobacco ${usd(r.monthly_rate)} → <b>${usd(r.monthly_rate * f)}</b>${t ? ` · tobacco ${usd(t.monthly_rate)} → <b>${usd(t.monthly_rate * f)}</b>` : ""}. Every rate on the card changes by the same percentage.` : "";
}
function askPublish() {
  $("#rErr").hidden = true; $("#rDone").innerHTML = "";
  const pct = Number($("#rpct").value), plan = $("#rplan").selectedOptions[0]?.textContent;
  if (!$("#reff").value || !$("#rwhy").value.trim()) { $("#rErr").textContent = "Give an effective date and a rationale."; $("#rErr").hidden = false; return; }
  const end = toDate($("#reff").value); end.setDate(end.getDate() - 1);
  $("#rConfirm").innerHTML = `<div class="ask" role="alertdialog" aria-labelledby="rq"><b id="rq">Publish a ${pct > 0 ? "+" : ""}${pct}% change to ${esc(plan)} rates from ${day($("#reff").value)}?</b>
    <p>The rates in force end on ${end.toLocaleDateString("en-US", {month: "short", day: "numeric", year: "numeric"})}. This can't be undone, only replaced by another revision.</p>
    <div class="acts"><button class="btn" id="pubYes" type="button">Yes, publish</button><button class="btn ghost" id="pubNo" type="button">Go back</button></div></div>`;
  $("#pubNo").onclick = () => { $("#rConfirm").innerHTML = ""; };
  $("#pubYes").onclick = publishRevision;
}
async function publishRevision() {
  $("#rErr").hidden = true;
  try {
    const r = await api("POST", "/api/rate-revisions", {plan_id: $("#rplan").value, pct_change: +$("#rpct").value, effective_date: $("#reff").value, rationale: $("#rwhy").value});
    $("#ron").value = $("#reff").value; await loadRates();
    $("#rDone").innerHTML = `<div class="done" role="status"><b class="t">${esc(r.revision.rate_revision_id)} published.</b>${plural(r.rates_replaced, "rate")} end the day before ${day(r.revision.effective_date)} and their replacements start that day. Quotes for earlier start dates keep their prices.</div>`;
  } catch (e) { $("#rConfirm").innerHTML = ""; $("#rErr").textContent = e.message; $("#rErr").hidden = false; }
}

/* ------------------------------------------------------------------ start */
(async function init() {
  $("#techBtn").onclick = () => { const on = document.documentElement.classList.toggle("tech"); store("cb-tech", on ? "1" : null); showTech(); };
  $("#themeBtn").onclick = () => { const t = isDark() ? "light" : "dark"; document.documentElement.dataset.theme = t; store("cb-theme", t); showTheme(); };
  $("#menuBtn").onclick = () => setMenu(!$("#top").classList.contains("open"));
  showTech(); showTheme();
  META = await api("GET", "/api/meta");
  renderNav();
  const counties = Object.entries(META.counties).map(([k, v]) => `<option value="${k}" ${k === "36047" ? "selected" : ""}>${esc(v)}</option>`).join("");
  $("#county").innerHTML = counties; $("#dcounty").innerHTML = `<option value="">Any county</option>` + counties; $("#rcounty").innerHTML = counties;
  $("#dcounty").value = "36047";
  const specs = META.specialties.map(s => `<option value="${esc(s.specialty_code)}">${esc(s.specialty_name)}</option>`).join("");
  $("#spec").innerHTML = `<option value="">Any specialty</option>` + specs; $("#fspec").innerHTML = `<option value="">Any specialty</option>` + specs;
  $("#fcounty").innerHTML = `<option value="">Any county</option>` + counties; $("#fcounty").value = "36047";
  $("#vtype").innerHTML = Object.entries(META.visit_types).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join(""); $("#vtype").value = "CONSULTATION";
  $("#rplan").innerHTML = META.plans.map(p => `<option value="${p.plan_id}">${esc(p.plan_name)}</option>`).join("");
  const t = toDate(META.today);
  const iso = x => `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`;
  $("#start").value = iso(new Date(t.getFullYear(), t.getMonth() + 1, 1)); $("#ron").value = META.today;
  $("#reff").value = iso(new Date(t.getFullYear(), t.getMonth() + 2, 1));
  $("#dday").value = iso(new Date(t.getFullYear(), t.getMonth(), t.getDate() + 1));
  renderPlans(); renderMembersForUser(); renderSteps();
  $("#addM").onclick = () => { rows.push({role: "CHILD", first_name: "", last_name: "", date_of_birth: "", tobacco: false}); renderMembers(); markStale(); };
  $("#newApp").onclick = () => { rows = [{role: "APPLICANT", first_name: "", last_name: "", date_of_birth: "", tobacco: false}]; renderMembers(); markStale(); };
  ["#county", "#start"].forEach(s => $(s).addEventListener("change", markStale));
  $("#price").onclick = getQuote;
  $("#dform").onsubmit = searchDoctors; $("#fform").onsubmit = searchFacilities; $("#lform").onsubmit = signIn;
  $("#modeDoc").onclick = () => setCareMode("doctors"); $("#modeFac").onclick = () => setCareMode("facilities");
  ["#fInn", "#fOnl"].forEach(s => $(s).onclick = () => { $(s).setAttribute("aria-pressed", String($(s).getAttribute("aria-pressed") !== "true")); dLimit = 8; renderDoctors(); });
  $("#dsort").onchange = renderDoctors;
  $("#dmore").onclick = () => { dLimit += 8; renderDoctors(); };
  $("#oprev").onclick = () => { OPAGE--; renderOutreach(); };
  $("#onext").onclick = () => { OPAGE++; renderOutreach(); };
  $("#runBtn").onclick = async () => { try { await api("POST", "/api/admin/pipeline/run"); $("#pMsg").textContent = "Run started."; } catch (e) { $("#pMsg").textContent = e.message; } loadPipeline(); };
  $("#upBtn").onclick = async () => {
    const txt = $("#upText").value, m = txt.match(/Appointment:\s*(\S+)/);
    try { const r = await api("POST", "/api/admin/notes", {text: txt, appointment_number: m ? m[1] : ""}); $("#upMsg").textContent = `Saved. The next run (or the watcher) will read it.`; $("#upMsg").title = r.saved; }
    catch (e) { $("#upMsg").textContent = e.message; } };
  ["#rplan", "#rcounty", "#ron"].forEach(s => $(s).onchange = loadRates);
  $("#rpct").oninput = () => { ratePreview(); $("#rConfirm").innerHTML = ""; };
  $("#pub").onclick = askPublish;
  addEventListener("hashchange", route);
  route();
})();
