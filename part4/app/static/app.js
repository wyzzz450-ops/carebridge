/* CareBridge Part IV front end: every screen reads and writes the live database through the API. */
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const usd = v => v == null ? "-" : "$" + Number(v).toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2});
const day = v => v ? String(v).slice(0, 10) : "-";
const when = v => v ? new Date(v).toLocaleString("en-US", {month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit"}) : "-";
const pill = s => `<span class="pill ${esc(s)}">${esc(s)}</span>`;
let META = null;
const NICE = {age: "age", female: "sex", bmi: "body-mass index", waist_cm: "waist", current_smoker: "smoking", former_smoker: "smoking",
  drinks_per_day: "drinking", active_minutes_week: "activity", sedentary_minutes_day: "sitting time", sleep_hours: "sleep",
  phq9_score: "mood questionnaire", income_poverty_ratio: "income"};
const nice = a => [...new Set(a.map(x => NICE[x] || x))].join(", ");

async function api(method, url, body) {
  const t = performance.now();
  const r = await fetch(url, {method, headers: {"content-type": "application/json"}, body: body ? JSON.stringify(body) : undefined});
  const d = await r.json().catch(() => ({}));
  $("#sb").innerHTML = `${esc(method)} ${esc(url.split("?")[0])} &rarr; <b>${r.status}</b> &middot; ${r.headers.get("X-SQL-Statements") ?? "?"} SQL statements, ${r.headers.get("X-SQL-Ms") ?? "?"} ms in DB &middot; ${Math.round(performance.now() - t)} ms total`;
  if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`);
  return d;
}

/* ------------------------------------------------------------------ routing and roles */
const VIEWS = ["login", "quote", "doctors", "provider", "facility", "account", "doctor", "clinic", "billing", "claims", "insights", "pipeline", "rates", "users"];
const TABS = {   // what each role sees; the API enforces the same rules on the server
  GUEST: [["quote", "Get a quote"], ["doctors", "Find care"], ["login", "Sign in"]],
  PATIENT: [["account", "My dashboard"], ["doctors", "Find care"], ["quote", "Get a quote"]],
  DOCTOR: [["doctor", "My schedule"], ["doctors", "Find care"]],
  CLINIC_STAFF: [["clinic", "Clinic dashboard"], ["doctors", "Find care"]],
  BILLING_STAFF: [["billing", "Claims queue"], ["claims", "Claims dashboard"], ["insights", "Insights"]],
  ADMIN: [["pipeline", "Pipeline & models"], ["rates", "Rates"], ["insights", "Insights"], ["claims", "Claims"], ["users", "Users"]],
};
const ROLE_NAME = {PATIENT: "Patient", DOCTOR: "Doctor", CLINIC_STAFF: "Clinic staff", BILLING_STAFF: "Insurance billing staff", ADMIN: "Administrator"};
const role = () => META.user ? META.user.role : "GUEST";
function renderTabs() {
  $("#tabs").innerHTML = TABS[role()].map(([v, l]) => `<a href="#${v}" data-v="${v}">${l}</a>`).join("") +
    (META.user ? `<a href="#" id="signout">Sign out</a>` : "");
  if ($("#signout")) $("#signout").onclick = async e => { e.preventDefault(); await api("POST", "/api/logout"); META.user = null; renderTabs(); renderWho(); location.hash = "#quote"; route(); };
}
function renderWho() {
  $("#who").innerHTML = META.user ? `Signed in as <b>${esc(META.user.name)}</b> (${ROLE_NAME[META.user.role]}) · driver ${esc(META.driver)}`
    : `Not signed in: you can get a quote and browse doctors, hospitals and clinics · driver ${esc(META.driver)}`;
}
function route() {
  const [v0, arg] = location.hash.slice(1).split("/");
  const v = VIEWS.includes(v0) ? v0 : TABS[role()][0][0];
  VIEWS.forEach(x => { $("#v-" + x).hidden = x !== v; });
  document.querySelectorAll("#tabs a").forEach(a => a.setAttribute("aria-current", a.dataset.v === v ? "page" : "false"));
  ({account: loadAccount, claims: loadClaims, insights: loadInsights, pipeline: loadPipeline, rates: loadRates, login: loadLogin,
    provider: () => loadProvider(arg), facility: () => loadFacility(arg), doctor: loadDoctor, clinic: loadClinic,
    billing: loadBilling, users: loadUsers, quote: renderMembersForUser})[v]?.();
}

/* ------------------------------------------------------------------ UC-A sign in */
function loadLogin() {
  $("#lu").value = ""; $("#lp").value = "";
  $("#demoUsers").innerHTML = [["elena", "Patient (Elena Corhon)"], ["dr.ito", "Doctor (Dr Morgan Ito-28)"], ["clinic", "Clinic staff (Synthetic Site 29)"],
    ["billing", "Insurance billing staff"], ["admin", "Administrator"]].map(([u, l]) => `<button class="chip" data-u="${u}">${l}: <b>${u}</b></button>`).join("");
  document.querySelectorAll("[data-u]").forEach(b => b.onclick = () => { $("#lu").value = b.dataset.u; $("#lp").value = "carebridge"; });
}
async function signIn() {
  $("#lErr").hidden = true;
  try {
    const r = await api("POST", "/api/login", {username: $("#lu").value, password: $("#lp").value});
    META.user = r.user; renderTabs(); renderWho(); location.hash = "#" + TABS[role()][0][0]; route();
  } catch (e) { $("#lErr").textContent = e.message; $("#lErr").hidden = false; }
}

/* ------------------------------------------------------------------ UC-Q quote */
let plan = 1, rows = [];
function renderPlans() {
  $("#plans").innerHTML = META.plans.map(p => `<button type="button" class="plan" aria-pressed="${p.plan_id === plan}" data-id="${p.plan_id}">
    <b>${esc(p.plan_name)}</b><small>${esc(p.plan_type)} &middot; ${esc(p.plan_code)}</small>
    <ul>${p.benefits.map(b => `<li>${esc(b.benefit_name)}: copay ${usd(b.copay)}${b.coverage_limit ? `, limit ${usd(b.coverage_limit)}` : ""}</li>`).join("")}</ul></button>`).join("");
  document.querySelectorAll(".plan").forEach(b => b.onclick = () => { plan = +b.dataset.id; renderPlans(); });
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
    ${m.me ? `<div style="grid-column:span 2"><label>Applicant</label><b>${esc(META.user.name)}</b> <span class="mini">(signed-in member ${META.user.party_id})</span></div>` :
    `<div><label>First name</label><input type="text" data-i="${i}" data-k="first_name" value="${esc(m.first_name)}"></div>
     <div><label>Last name</label><input type="text" data-i="${i}" data-k="last_name" value="${esc(m.last_name)}"></div>`}
    ${m.me ? "" : `<div><label>Date of birth</label><input type="date" data-i="${i}" data-k="date_of_birth" value="${esc(m.date_of_birth)}"></div>`}
    <div><label>Role</label><select data-i="${i}" data-k="role">${["APPLICANT", "SPOUSE", "CHILD", "DEPENDENT"].map(r => `<option ${m.role === r ? "selected" : ""}>${r}</option>`).join("")}</select></div>
    <label class="chk"><input type="checkbox" data-i="${i}" data-k="tobacco" ${m.tobacco ? "checked" : ""}> Tobacco</label>
    ${i ? `<button class="x" type="button" data-del="${i}" aria-label="Remove">&times;</button>` : "<span></span>"}</div>`).join("");
  document.querySelectorAll("#members [data-k]").forEach(el => el.oninput = () => {
    const m = rows[+el.dataset.i]; m[el.dataset.k] = el.type === "checkbox" ? el.checked : el.value; });
  document.querySelectorAll("#members [data-del]").forEach(b => b.onclick = () => { rows.splice(+b.dataset.del, 1); renderMembers(); });
}
async function getQuote() {
  $("#qErr").hidden = true;
  const members = rows.map(m => m.me ? {role: m.role, party_id: META.user.party_id, tobacco: !!m.tobacco}
    : {role: m.role, first_name: m.first_name, last_name: m.last_name, date_of_birth: m.date_of_birth, sex: "X", tobacco: !!m.tobacco});
  try {
    const d = await api("POST", "/api/quotes", {plan_id: plan, county_fips: $("#county").value, effective_date: $("#start").value, members});
    showQuote(d.quote.quote_number, d);
  } catch (e) { $("#qErr").textContent = e.message; $("#qErr").hidden = false; }
}
async function showQuote(num, priced) {
  const d = await api("GET", `/api/quotes/${num}`);
  const q = d.quote;
  $("#qno").textContent = q.quote_number;
  $("#status").outerHTML = `<span class="pill ${q.status}" id="status">${q.status}</span>`;
  $("#total").innerHTML = `${usd(q.monthly_premium)} <small>/ month</small>`;
  $("#meta").textContent = `${d.plan} · rating area ${q.rating_area_code} · starts ${day(q.requested_effective_date)} · offer valid until ${day(q.expires_at)}`;
  const lines = priced ? priced.lines : null;
  $("#lines").innerHTML = d.members.map(m => {
    const l = lines && lines.find(x => x.name === m.name);
    return `<tr><td>${esc(m.name)}<br><span class="mini">${m.member_role}</span></td><td>${m.age_at_quote}</td><td class="n">${m.tobacco_user ? "tobacco" : "-"}</td><td class="n">${l ? usd(l.monthly_rate) + `<br><span class="mini">${l.rate_revision_id}</span>` : ""}</td></tr>`; }).join("");
  $("#log").innerHTML = d.events.map(e => `<li><span>${e.event_seq}</span><span>${e.event_type} <span class="mini">${e.actor}</span></span><span>${new Date(e.event_at).toLocaleTimeString()}</span></li>`).join("");
  $("#decide").innerHTML = q.status === "PRESENTED"
    ? `<p class="hint">The price comes from the rate book in force on the start date (ods.rate_for). Accepting issues the policy in one transaction.</p>
       <div class="acts"><button class="btn" id="acc">Accept and issue policy</button><button class="btn no" id="dec">Decline</button></div>`
    : q.status === "CONVERTED" ? `<div class="done"><b>Policy issued</b>Policy id ${q.policy_id}. Owner, payer, covered members, benefits and the first premium were written in one transaction.</div>` : `<p>Quote ${q.status.toLowerCase()}.</p>`;
  if ($("#acc")) $("#acc").onclick = async () => { try { await api("POST", `/api/quotes/${num}/accept`); showQuote(num, priced); } catch (e) { alertBox(e); } };
  if ($("#dec")) $("#dec").onclick = async () => { await api("POST", `/api/quotes/${num}/decline`); showQuote(num, priced); };
}
function alertBox(e) { $("#qErr").textContent = e.message; $("#qErr").hidden = false; }

/* ------------------------------------------------------------------ UC-B doctors */
async function searchDoctors() {
  const p = new URLSearchParams({specialty: $("#spec").value, county: $("#dcounty").value, day: $("#dday").value});
  const d = await api("GET", "/api/doctors?" + p);
  $("#docs").innerHTML = d.length ? d.map(x => `<div class="doc"><b><a href="#provider/${x.provider_party_id}">Dr ${esc(x.first_name)} ${esc(x.last_name)}</a></b>
     <small>${esc(x.specialty_name)} · <a href="#facility/${x.facility_id}">${esc(x.facility_name)}</a>, ${esc(x.city)} · fee ${usd(x.consult_fee)} · ${x.in_network ? "in network" : "out of network"}${x.online ? " · online visits" : ""}</small>
     <div class="slots">${x.slots.length ? x.slots.map(s => `<button class="chip" data-p="${x.provider_party_id}" data-s="${esc(s.start)}">${new Date(s.start).toLocaleTimeString([], {hour: "numeric", minute: "2-digit"})} ${s.mode === "ONLINE" ? "online" : "in person"}</button>`).join("") : '<span class="mini">no open slots that day</span>'}</div></div>`).join("")
    : "<p>No doctors match.</p>";
  wireBooking("#docs", "#booked", searchDoctors);
}
function wireBooking(scope, out, refresh) {
  document.querySelectorAll(scope + " .chip[data-s]").forEach(b => b.onclick = async () => {
    if (role() !== "PATIENT") { $(out).innerHTML = `<p class="err">Please <a href="#login">sign in as a patient</a> to book.</p>`; return; }
    try {
      const r = await api("POST", "/api/appointments", {provider_party_id: +b.dataset.p, slot_start: b.dataset.s,
        visit_type: $("#vtype").value, reason: $("#reason").value || META.visit_types[$("#vtype").value]});
      const a = r.appointment;
      $(out).innerHTML = `<div class="done"><b>Booked ${esc(a.appointment_number)}: ${esc(META.visit_types[a.visit_type])}</b>${when(a.slot_start_time)}${a.meeting_link ? ` · <a style="color:#fff" href="${esc(a.meeting_link)}">${esc(a.meeting_link)}</a>` : ""}<div class="acts"><button class="btn ghost" style="background:#fff" id="cx">Cancel this visit</button></div></div>`;
      $("#cx").onclick = async () => { await api("POST", `/api/appointments/${a.appointment_number}/cancel`); $(out).innerHTML = `<div class="ok">${esc(a.appointment_number)} cancelled; the slot is open again.</div>`; refresh(); };
      refresh();
    } catch (e) { $(out).innerHTML = `<p class="err">${esc(e.message)}</p>`; }
  });
}
const slotChip = (pid, st, mode, place) => `<button class="chip" data-p="${pid}" data-s="${esc(st)}">${new Date(st).toLocaleString([], {weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit"})} · ${mode === "ONLINE" ? "online" : esc(place || "in person")}</button>`;

/* ------------------------------------------------------------------ UC-C hospitals, clinics and profiles */
let careMode = "doctors";
function setCareMode(m) {
  careMode = m;
  $("#modeDoc").setAttribute("aria-pressed", m === "doctors"); $("#modeFac").setAttribute("aria-pressed", m === "facilities");
  $("#docFilters").hidden = m !== "doctors"; $("#facFilters").hidden = m !== "facilities";
  $("#docs").innerHTML = ""; $("#booked").innerHTML = "";
  (m === "doctors" ? searchDoctors : searchFacilities)();
}
async function searchFacilities() {
  const p = new URLSearchParams({q: $("#fq").value, type: $("#ftype").value, county: $("#fcounty").value, specialty: $("#fspec").value});
  const d = await api("GET", "/api/facilities?" + p);
  $("#docs").innerHTML = d.length ? d.map(f => `<div class="doc"><b><a href="#facility/${f.facility_id}">${esc(f.facility_name)}</a></b>
     <small>${f.org_type === "HOSPITAL" ? "Hospital" : "Clinic"} · ${esc(f.org_name)} · ${esc(f.city)} · ${f.phone} · ${f.doctors} doctors · ${f.in_network ? "in network" : "out of network"}</small>
     <small>${(f.specialties || []).filter(Boolean).map(esc).join(", ")}</small></div>`).join("") : "<p>No hospitals or clinics match.</p>";
}
async function loadFacility(id) {
  const d = await api("GET", "/api/facilities/" + id), f = d.facility;
  $("#facBox").innerHTML = `<p class="mini"><a href="#doctors">&larr; back to search</a></p>
    <h2 class="big">${esc(f.facility_name)}</h2><p>${f.org_type === "HOSPITAL" ? "Hospital" : "Clinic"} of ${esc(f.org_name)} · ${esc(f.line1)}, ${esc(f.city)}, ${esc(f.state_code)} ${esc(f.postal_code)} · ${esc(f.phone)}</p>
    <p class="hint">Insurance networks: ${d.networks.map(n => `${esc(n.org_name)} (${n.network_status.toLowerCase().replace("_", " ")} since ${day(n.start_date)})`).join("; ") || "none"}</p>
    <div class="box"><h3>Doctors here</h3><table><thead><tr><th>Doctor</th><th>Specialty</th><th class="n">Fee</th><th>Visits</th><th class="n">Open slots (14 days)</th></tr></thead><tbody>
    ${d.doctors.map(x => `<tr><td><a href="#provider/${x.provider_party_id}">Dr ${esc(x.first_name)} ${esc(x.last_name)}</a></td><td>${esc(x.specialty_name)}</td><td class="n">${usd(x.consult_fee)}</td><td>${[x.in_person && "in person", x.online && "online"].filter(Boolean).join(", ")}</td><td class="n">${x.open_slots}</td></tr>`).join("")}</tbody></table></div>`;
}
async function loadProvider(id) {
  const d = await api("GET", "/api/providers/" + id), p = d.provider;
  const render = () => {
    $("#provBox").innerHTML = `<p class="mini"><a href="#doctors">&larr; back to search</a></p>
    <h2 class="big">Dr ${esc(p.first_name)} ${esc(p.last_name)}</h2>
    <p>${d.specialties.map(x => esc(x.specialty_name) + (x.is_primary ? " (primary)" : "")).join(", ")} · in practice since ${p.practice_start_year} (${p.years_in_practice} years) · NPI ${esc(p.npi)} · licence ${pill(p.verification_status)} · ${d.visits_completed.toLocaleString()} visits completed with CareBridge members</p>
    <div class="grid2"><div class="box"><h3>Where</h3><table><thead><tr><th>Facility</th><th>City</th><th class="n">Fee</th><th>Visits</th></tr></thead><tbody>
    ${d.facilities.map(f => `<tr><td><a href="#facility/${f.facility_id}">${esc(f.facility_name)}</a></td><td>${esc(f.city)}</td><td class="n">${usd(f.consult_fee)}</td><td>${[f.in_person && "in person", f.online && "online"].filter(Boolean).join(", ")}</td></tr>`).join("")}</tbody></table></div>
    <div class="box"><h3>Book a visit (next 14 days)</h3><div class="filters"><div><label for="vtype2">Visit type</label><select id="vtype2">${Object.entries(META.visit_types).map(([k, v]) => `<option value="${k}" ${k === $("#vtype").value ? "selected" : ""}>${v}</option>`).join("")}</select></div></div>
    <div class="slots" id="pslots">${d.slots.map(s => slotChip(p.party_id, s.start_time, s.visit_mode, s.facility_name)).join("") || '<span class="mini">no open slots</span>'}</div><div id="pbooked"></div></div></div>`;
    $("#vtype2").onchange = () => { $("#vtype").value = $("#vtype2").value; };
    wireBooking("#pslots", "#pbooked", async () => { const n = await api("GET", "/api/providers/" + id); d.slots = n.slots; });
  };
  render();
}

/* ------------------------------------------------------------------ UC-D role dashboards */
async function loadDoctor() {
  const d = await api("GET", "/api/doctor"), p = d.profile, now = new Date();
  $("#docBox").innerHTML = `<h2 class="big">Dr ${esc(p.first_name)} ${esc(p.last_name)}: schedule</h2>
    <p class="hint">Visits from a week ago to three weeks ahead (index ix_appt_provider_time). Close a visit after it has started. <a href="#provider/${p.party_id}">My public profile</a></p>
    <div class="kpis">${d.stats.map(x => `<div class="kpi"><b>${x.n}</b><span>${x.status.toLowerCase().replace("_", " ")} visits (all time)</span></div>`).join("")}</div>
    <div class="box"><table><thead><tr><th>When</th><th>Patient</th><th>Type</th><th>Reason</th><th>Status</th></tr></thead><tbody>
    ${d.schedule.map(a => `<tr><td>${when(a.slot_start_time)}</td><td>${esc(a.patient)}, ${a.age}</td><td>${esc(META.visit_types[a.visit_type])}${a.rescheduled_from ? `<br><span class="mini">moved from ${esc(a.rescheduled_from)}</span>` : ""}</td><td>${esc(a.visit_reason)}</td>
      <td>${pill(a.status)}${a.status === "BOOKED" && new Date(a.slot_start_time) <= now ? ` <button class="chip" data-out="COMPLETED" data-n="${a.appointment_number}">Completed</button><button class="chip" data-out="NO_SHOW" data-n="${a.appointment_number}">No-show</button>` : ""}</td></tr>`).join("")}</tbody></table></div>`;
  document.querySelectorAll("[data-out]").forEach(b => b.onclick = async () => { await api("POST", `/api/doctor/appointments/${b.dataset.n}/${b.dataset.out}`); loadDoctor(); });
}
async function loadClinic() {
  const d = await api("GET", "/api/clinic"), f = d.facility;
  $("#clinicBox").innerHTML = `<h2 class="big">${esc(f.facility_name)}: clinic dashboard</h2><p class="hint">${esc(f.org_name)} · ${esc(f.city)} · next 14 days</p>
    <div class="grid2"><div class="box"><h3>Doctors' slots</h3><table><thead><tr><th>Doctor</th><th class="n">Open</th><th class="n">Booked</th><th class="n">Blocked</th></tr></thead><tbody>
    ${d.utilisation.map(u => `<tr><td>${esc(u.doctor)}</td><td class="n">${u.open}</td><td class="n">${u.booked}</td><td class="n">${u.blocked}</td></tr>`).join("")}</tbody></table>
    <h3 style="margin-top:12px">Add a slot</h3><div class="filters"><div><label for="sdoc">Doctor</label><select id="sdoc">${d.utilisation.map(u => `<option value="${u.provider_party_id}">${esc(u.doctor)}</option>`).join("")}</select></div>
    <div><label for="sstart">Start</label><input type="datetime-local" id="sstart"></div><div><button class="btn" id="saddBtn">Add open slot</button></div></div><p class="mini" id="sMsg"></p></div>
    <div class="box"><h3>Booked visits</h3><table><thead><tr><th>When</th><th>Doctor</th><th>Patient</th><th>Type</th></tr></thead><tbody>
    ${d.upcoming.map(a => `<tr><td>${when(a.slot_start_time)}</td><td>${esc(a.doctor)}</td><td>${esc(a.patient)}</td><td>${esc(META.visit_types[a.visit_type])}</td></tr>`).join("")}</tbody></table></div></div>`;
  const t = new Date(Date.now() + 3 * 864e5); t.setHours(17, 15, 0, 0);
  $("#sstart").value = new Date(t.getTime() - t.getTimezoneOffset() * 6e4).toISOString().slice(0, 16);
  $("#saddBtn").onclick = async () => {
    try { const r = await api("POST", "/api/clinic/slots", {provider_party_id: +$("#sdoc").value, start: new Date($("#sstart").value).toISOString()});
      $("#sMsg").textContent = `Added: ${when(r.slot.start_time)}, now bookable by patients.`; }
    catch (e) { $("#sMsg").textContent = e.message; } };
}
async function loadBilling() {
  const d = await api("GET", "/api/billing");
  $("#billBox").innerHTML = `<h2 class="big">Claims queue</h2><p class="hint">Submitted claims, oldest first (partial index ix_claim_submitted). Each decision is one transaction; CHECK constraints keep amounts valid.</p>
    <div class="kpis">${d.counts.map(x => `<div class="kpi"><b>${x.n.toLocaleString()}</b><span>${x.status.toLowerCase().replace("_", " ")}</span></div>`).join("")}</div>
    <div class="box"><table><thead><tr><th>Claim</th><th>Submitted</th><th>Member and plan</th><th>Visit</th><th class="n">Billed</th><th>Decision</th></tr></thead><tbody>
    ${d.queue.map(c => `<tr><td>${esc(c.claim_number)}</td><td>${day(c.submitted_at)}</td><td>${esc(c.member)}<br><span class="mini">${esc(c.plan_name)}</span></td><td>${esc(META.visit_types[c.visit_type])} with ${esc(c.doctor)}</td><td class="n">${usd(c.billed_amount)}</td>
      <td><button class="chip" data-c="${c.claim_number}" data-d="APPROVED">Approve</button><button class="chip" data-c="${c.claim_number}" data-d="PARTLY_APPROVED">Part</button><button class="chip" data-c="${c.claim_number}" data-d="DENIED">Deny</button></td></tr>`).join("")}</tbody></table><p class="mini" id="bMsg"></p></div>
    <div class="box"><h3>Recent decisions</h3><table><tbody>${d.recent.map(c => `<tr><td>${esc(c.claim_number)}</td><td>${pill(c.status)}</td><td class="n">${usd(c.approved_amount)}</td><td>${when(c.decided_at)}</td></tr>`).join("")}</tbody></table></div>`;
  document.querySelectorAll("[data-c]").forEach(b => b.onclick = async () => {
    let amount = null;
    if (b.dataset.d === "PARTLY_APPROVED") { amount = prompt("Approved amount (USD)?"); if (!amount) return; }
    try { await api("POST", `/api/billing/claims/${b.dataset.c}`, {decision: b.dataset.d, amount}); loadBilling(); }
    catch (e) { $("#bMsg").textContent = e.message; } });
}
async function loadUsers() {
  const d = await api("GET", "/api/admin/users");
  $("#usersBox").innerHTML = `<table><thead><tr><th>User</th><th>Role</th><th>Person</th><th>Facility</th><th>Last sign-in</th><th class="n">Sign-ins</th></tr></thead><tbody>
    ${d.map(u => `<tr><td>${esc(u.username)}</td><td>${ROLE_NAME[u.role]}</td><td>${esc(u.name)} (${u.party_id})</td><td>${esc(u.facility_name || "-")}</td><td>${when(u.last_login_at)}</td><td class="n">${u.logins}</td></tr>`).join("")}</tbody></table>`;
}

/* ------------------------------------------------------------------ UC-M account */
async function loadAccount() {
  const d = await api("GET", "/api/me");
  const p = d.person, active = d.consents.find(c => c.consent_type === "ANALYTICS" && !c.revoked_at);
  $("#acct").innerHTML = `
  <div class="acct">
   <div class="prof"><h3>${esc(p.first_name)} ${esc(p.last_name)}</h3><dl>
     <dt>Member id</dt><dd>${p.party_id}</dd><dt>Age</dt><dd>${p.age}</dd>
     ${d.policies.map(x => `<dt>Policy</dt><dd>${esc(x.policy_number)} ${pill(x.status)}<br><span class="mini">${esc(x.plan)} · since ${day(x.effective_date)} · ${x.roles.join(", ").toLowerCase()}</span></dd>`).join("")}
     <dt>Data use</dt><dd>${active ? `Analytics consent since ${day(active.granted_at)}` : "No analytics consent"}</dd></dl>
     <div class="acts">${active ? '<button class="btn no" id="rev">Withdraw analytics consent</button>' : '<button class="btn" id="gr">Give analytics consent</button>'}</div>
   </div>
   <div class="p"><h3>Diabetes prevention check</h3>${d.risk.length ? d.risk.map(r => `
     <p>${pill(r.risk_band)} risk band <span class="mini">score ${Number(r.risk_score).toFixed(2)} · ${esc(r.model_id)} · ${when(r.scored_at)}</span></p>
     <p class="hint">Based on what your visit notes record: ${esc(nice(r.top_factors.inputs_observed))}, plus your age and sex. Not known for you: ${esc(nice(r.top_factors.inputs_imputed))} (the model assumes typical values).</p>
     <div class="note">${r.risk_band === "HIGH" ? "You may be invited to our free diabetes prevention programme. " : ""}This score is used <b>only</b> to offer prevention support. It never changes your premium or a claim decision, and you can withdraw consent at any time.</div>`).join("")
     : `<p class="hint">${active ? "No score yet: we score members only when their records hold enough lifestyle information, and only with an approved model." : "Not scored: you have not given analytics consent."}</p>`}
   </div>
  </div>
  <div class="grid2">
   <div class="box"><h3>Health data we hold about you</h3><p class="hint">Extracted from visit notes by NLP-RF-1. Each value links to the note and the exact words it came from.</p>
     <table><thead><tr><th>Item</th><th>Value</th><th>Seen</th><th>Source</th></tr></thead><tbody>
     ${d.health_data.map(f => `<tr><td>${esc(f.factor_name)}</td><td>${esc(f.value_text ?? Number(f.value_numeric))} ${esc(f.unit && f.value_numeric != null ? f.unit : "")}</td><td>${day(f.observed_on)}</td><td class="mini">${esc(f.source)}${f.confidence ? ` · conf ${f.confidence}` : ""}${f.span_start != null ? ` · chars ${f.span_start}-${f.span_end}` : ""}</td></tr>`).join("") || '<tr><td colspan="4">None</td></tr>'}</tbody></table></div>
   <div class="box"><h3>Visits and claims</h3><table><thead><tr><th>Visit</th><th>When</th><th>Doctor</th><th>Status</th><th>Claim</th></tr></thead><tbody>
     ${d.visits.map(v => `<tr><td>${esc(v.appointment_number)}<br><span class="mini">${esc(v.visit_type_label)}: ${esc(v.visit_reason)}${v.rescheduled_from ? ` · moved from ${esc(v.rescheduled_from)}` : ""}</span></td><td>${when(v.slot_start_time)}</td><td><a href="#provider/${v.provider_party_id}">${esc(v.doctor)}</a></td><td>${pill(v.status)}${v.status === "BOOKED" ? ` <button class="chip" data-rs="${esc(v.appointment_number)}" data-p="${v.provider_party_id}">Reschedule</button><button class="chip" data-cx="${esc(v.appointment_number)}">Cancel</button><div class="slots" id="rs-${esc(v.appointment_number)}"></div>` : ""}</td><td>${v.claims.map(c => `${esc(c.claim_number)} ${pill(c.status)} ${usd(c.approved_amount)}`).join("<br>") || "-"}</td></tr>`).join("")}</tbody></table>
     <h3 style="margin-top:14px">Quotes</h3><table><tbody>${d.quotes.map(q => `<tr><td>${esc(q.quote_number)}</td><td>${esc(q.plan)}</td><td>${pill(q.status)}</td><td class="n">${usd(q.monthly_premium)}</td></tr>`).join("")}</tbody></table></div>
  </div>
  <div class="box"><h3>Activity (ods.v_member_activity)</h3><ul class="tl">${d.activity.map(a => `<li><time>${day(a.at)}</time><span><span class="k">${esc(a.kind)}</span>${esc(a.ref)} · ${esc(a.what)}</span></li>`).join("")}</ul></div>`;
  if ($("#rev")) $("#rev").onclick = async () => { const r = await api("POST", "/api/me/consent/revoke"); loadAccount(); };
  if ($("#gr")) $("#gr").onclick = async () => { await api("POST", "/api/me/consent/grant"); loadAccount(); };
  document.querySelectorAll("[data-cx]").forEach(b => b.onclick = async () => { await api("POST", `/api/appointments/${b.dataset.cx}/cancel`); loadAccount(); });
  document.querySelectorAll("[data-rs]").forEach(b => b.onclick = async () => {
    const sl = await api("GET", `/api/providers/${b.dataset.p}/slots`), box = $("#rs-" + b.dataset.rs);
    box.innerHTML = sl.length ? sl.slice(0, 8).map(x => `<button class="chip" data-new="${esc(x.start_time)}">${new Date(x.start_time).toLocaleString([], {month: "short", day: "numeric", hour: "numeric", minute: "2-digit"})}</button>`).join("") : '<span class="mini">no other open slots</span>';
    box.querySelectorAll("[data-new]").forEach(c => c.onclick = async () => {
      try { await api("POST", `/api/appointments/${b.dataset.rs}/reschedule`, {slot_start: c.dataset.new}); loadAccount(); }
      catch (e) { box.innerHTML = `<span class="err">${esc(e.message)}</span>`; } });
  });
}

/* ------------------------------------------------------------------ claims */
async function loadClaims() {
  const d = await api("GET", "/api/claims");
  const months = [...new Set(d.rows.map(r => r.month))];
  const plans = [...new Set(d.rows.map(r => r.plan_name))];
  const col = ["#00a86b", "#2563eb"];
  const by = {};
  d.rows.forEach(r => { by[r.month] ??= {}; by[r.month][r.plan_name] = (by[r.month][r.plan_name] || 0) + Number(r.approved_amount || 0); });
  const max = Math.max(...months.map(m => plans.reduce((a, p) => a + (by[m][p] || 0), 0)));
  $("#claimsChart").innerHTML = `<div class="legend">${plans.map((p, i) => `<span><i style="background:${col[i]}"></i>${esc(p)}</span>`).join("")}</div>` +
    months.map(m => { const tot = plans.reduce((a, p) => a + (by[m][p] || 0), 0);
      return `<div class="hbar"><span>${m}</span><span class="t">${plans.map((p, i) => `<span style="width:${(by[m][p] || 0) / max * 100}%;background:${col[i]}" title="${esc(p)} ${usd(by[m][p])}"></span>`).join("")}</span><span class="n">${usd(tot)}</span></div>`; }).join("");
  const st = {};
  d.rows.forEach(r => { st[r.status] = (st[r.status] || 0) + r.claims; });
  $("#claimKpis").innerHTML = Object.entries(st).map(([k, v]) => `<div class="kpi"><b>${v.toLocaleString()}</b><span>${esc(k)} claims</span></div>`).join("");
}

/* ------------------------------------------------------------------ insights */
async function loadInsights() {
  const d = await api("GET", "/api/insights");
  $("#segs").innerHTML = d.segments.length ? d.segments.map(s => `<div class="sg"><h3>Segment S${s.segment_no}</h3><p class="lab">${esc(s.segment_label)}</p>
     ${["DIABETES", "OBESITY", "LPA", "CSMOKING", "ACCESS2"].map(k => `<div class="mrow"><span>${({DIABETES: "Diabetes", OBESITY: "Obesity", LPA: "Inactivity", CSMOKING: "Smoking", ACCESS2: "Uninsured"})[k]}</span><span class="tr"><span style="width:${Math.min(100, s.mean_profile[k] * 2.5)}%"></span></span><span class="v">${s.mean_profile[k]}%</span></div>`).join("")}
     <p class="who">${s.counties.toLocaleString()} US counties · ${s.population_m}M people · <b>${s.members.toLocaleString()} CareBridge members</b></p><p class="mini">${esc(s.model_id)}</p></div>`).join("")
    : '<p class="hint">No approved segmentation model yet. Approve COUNTY-SEG on the Pipeline tab.</p>';
  $("#bands").innerHTML = d.risk_bands.map(b => `<div class="kpi"><b>${b.n.toLocaleString()}</b><span>${pill(b.risk_band)} members · avg score ${b.avg_score} · ${esc(b.model_id)}</span></div>`).join("") || '<p class="hint">No scores from an approved model yet.</p>';
  $("#outreach").innerHTML = d.outreach.map(o => `<tr><td>${o.patient_party_id}</td><td>${esc(o.name)}</td><td class="n">${Number(o.risk_score).toFixed(3)}</td><td class="mini">${esc(nice(o.inputs || []))}</td></tr>`).join("") || '<tr><td colspan="4">None</td></tr>';
}

/* ------------------------------------------------------------------ pipeline and models (staff) */
let pollT = null;
async function loadPipeline() {
  const d = await api("GET", "/api/admin/pipeline");
  $("#pkpis").innerHTML = [
    [d.documents.notes, "visit notes in the lake"], [d.documents.entities, "entities extracted"], [d.documents.factors, "risk factors stored"],
    [d.models.filter(m => m.status === "APPROVED").length, "approved models"], [d.runs.length ? d.runs[0].run_id : 0, "pipeline runs"]]
    .map(([v, l]) => `<div class="kpi"><b>${Number(v).toLocaleString()}</b><span>${l}</span></div>`).join("");
  $("#runBtn").disabled = d.running;
  $("#runBtn").textContent = d.running ? "Running..." : "Run pipeline now";
  $("#runs").innerHTML = d.runs.map(r => `<tr><td>${r.run_id}</td><td>${esc(r.trigger)}</td><td>${when(r.started_at)}</td><td>${pill(r.status)}</td>
     <td>${esc(r.summary || "")}<details><summary class="mini">steps</summary><ul class="steps">${(r.steps || []).map(s => `<li><b>${esc(s.step)}</b> ${esc(Object.entries(s).filter(([k]) => !["step", "at", "trace"].includes(k)).map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`).join(", "))}</li>`).join("")}</ul></details></td></tr>`).join("");
  $("#models").innerHTML = d.models.map(m => {
    const mt = m.metrics || {};
    const gate = mt.quality_gate, cmp = mt.champion_comparison;
    const fair = mt.fairness_gaps ? Object.entries(mt.fairness_gaps).map(([k, v]) => `${k}: TPR gap ${v.tpr_gap}, AUC gap ${v.auc_gap}`).join("; ") : "";
    return `<div class="doc"><div class="kh"><b>${esc(m.model_id)} ${pill(m.status)}</b><span class="mini">${esc(m.model_task)}${m.trained_by_run ? ` · trained by run ${m.trained_by_run}` : " · Part II sample row"}</span></div>
      <small>${esc(m.model_name)} · ${esc(m.algorithm || "")}${m.training_rows ? ` · ${m.training_rows.toLocaleString()} training rows · ${m.features.length} inputs` : ""}${m.scores ? ` · ${m.scores.toLocaleString()} member scores` : ""}</small>
      ${m.features ? `<small>Inputs: ${m.features.map(esc).join(", ")}</small>` : ""}
      ${gate ? `<small>Quality gate ${JSON.stringify(gate.rules)}: ${gate.passed ? "passed" : "FAILED"}${cmp ? ` · vs champion ${esc(cmp.champion)}: ${cmp.challenger_value} vs ${cmp.champion_value} (${cmp.delta >= 0 ? "+" : ""}${cmp.delta})` : " · no champion yet"}</small>` : ""}
      ${fair ? `<small>Fairness (held-out test set): ${esc(fair)}</small>` : ""}
      ${m.status === "APPROVED" ? `<small>Approved by ${esc(m.approved_by)} on ${when(m.approved_at)}${m.approval_note ? `: "${esc(m.approval_note)}"` : ""}</small>` : ""}
      ${m.status === "VALIDATED" ? `<div><label for="n-${m.model_id}">Approval note (required: why this model may be used, limits)</label><textarea id="n-${m.model_id}"></textarea>
        <div class="acts"><button class="btn" data-ap="${esc(m.model_id)}">Approve ${esc(m.model_id)}</button></div></div>` : ""}</div>`; }).join("");
  document.querySelectorAll("[data-ap]").forEach(b => b.onclick = async () => {
    try { await api("POST", `/api/admin/models/${b.dataset.ap}/approve`, {note: $("#n-" + b.dataset.ap).value}); loadPipeline(); poll(); }
    catch (e) { $("#pMsg").textContent = e.message; } });
  $("#assets").innerHTML = d.assets.map(a => `<tr><td>${esc(a.source_id)}</td><td>${esc(a.zone)}</td><td class="n">${a.files}</td><td class="n">${Number(a.rows || 0).toLocaleString()}</td><td>${when(a.last_ingested)}</td><td class="n">${a.quarantined}</td></tr>`).join("");
  if (d.running) poll();
}
function poll() { clearTimeout(pollT); pollT = setTimeout(() => { if (location.hash === "#pipeline") loadPipeline(); }, 2500); }

/* ------------------------------------------------------------------ rates (staff) */
async function loadRates() {
  const p = new URLSearchParams({plan_id: $("#rplan").value, county: $("#rcounty").value, on: $("#ron").value});
  const [card, ev] = await Promise.all([api("GET", "/api/rates?" + p), api("GET", "/api/rate-revisions/evidence?plan_id=" + $("#rplan").value)]);
  $("#rcard").innerHTML = card.map(r => `<tr><td>${r.age_from}-${r.age_to}</td><td>${r.tobacco_user ? "yes" : "no"}</td><td class="n">${usd(r.monthly_rate)}</td><td>${day(r.effective_date)} to ${r.end_date ? day(r.end_date) : "open"}</td><td>${esc(r.rate_revision_id)}</td></tr>`).join("");
  const max = Math.max(...ev.claims_trend.map(t => Number(t.approved)));
  $("#evid").innerHTML = `<p class="hint">Approved claim cost per month for this plan (ods.mv_claim_month). Average monthly cost Jul-Nov vs Jan-Jun: <b>${ev.h2_vs_h1_monthly_cost_pct > 0 ? "+" : ""}${ev.h2_vs_h1_monthly_cost_pct}%</b>.</p>` +
    ev.claims_trend.map(t => `<div class="hbar"><span>${t.month}</span><span class="t"><span style="width:${t.approved / max * 100}%;background:var(--em)"></span></span><span class="n">${usd(t.approved)}</span></div>`).join("") +
    (ev.member_segments.length ? `<p class="hint" style="margin-top:10px">Members by county health segment (approved COUNTY-SEG model): ${ev.member_segments.map(s => `S${s.segment_no} ${s.members.toLocaleString()}`).join(" · ")}</p>` : "");
  const m = await api("GET", "/api/meta");
  $("#revs").innerHTML = m.rate_revisions.map(r => `<tr><td>${esc(r.rate_revision_id)}</td><td>${day(r.effective_date)}</td><td>${r.plan_id ? esc(META.plans.find(p => p.plan_id === r.plan_id)?.plan_name) : "all plans"}</td><td class="n">${r.pct_change > 0 ? "+" : ""}${r.pct_change}%</td><td>${pill(r.status)}</td><td class="mini">${esc(r.rationale)}</td></tr>`).join("");
}
async function publishRevision() {
  $("#rErr").hidden = true;
  try {
    const r = await api("POST", "/api/rate-revisions", {plan_id: $("#rplan").value, pct_change: +$("#rpct").value, effective_date: $("#reff").value, rationale: $("#rwhy").value});
    $("#rDone").innerHTML = `<div class="ok"><b>${esc(r.revision.rate_revision_id)} published.</b> ${r.rates_replaced} rates end on ${day(r.revision.effective_date)} and their successors start that day. Quotes for earlier start dates keep the old prices.</div>`;
    $("#ron").value = $("#reff").value; loadRates();
  } catch (e) { $("#rErr").textContent = e.message; $("#rErr").hidden = false; }
}

/* ------------------------------------------------------------------ start */
(async function init() {
  META = await api("GET", "/api/meta");
  renderTabs(); renderWho();
  const counties = Object.entries(META.counties).map(([k, v]) => `<option value="${k}" ${k === "36047" ? "selected" : ""}>${esc(v)}</option>`).join("");
  $("#county").innerHTML = counties; $("#dcounty").innerHTML = `<option value="">Any</option>` + counties; $("#rcounty").innerHTML = counties;
  $("#fcounty").innerHTML = `<option value="">Any</option>` + counties;
  const specs = META.specialties.map(s => `<option value="${s.specialty_code}">${esc(s.specialty_name)}</option>`).join("");
  $("#spec").innerHTML = `<option value="">Any specialty</option>` + specs; $("#fspec").innerHTML = `<option value="">Any specialty</option>` + specs;
  $("#vtype").innerHTML = Object.entries(META.visit_types).map(([k, v]) => `<option value="${k}">${v}</option>`).join("");
  $("#vtype").value = "CONSULTATION";
  $("#rplan").innerHTML = META.plans.map(p => `<option value="${p.plan_id}">${esc(p.plan_name)}</option>`).join("");
  const t = new Date(META.today + "T12:00:00");
  const next1 = new Date(t.getFullYear(), t.getMonth() + 1, 1), next2 = new Date(t.getFullYear(), t.getMonth() + 2, 1);
  const iso = x => x.toISOString().slice(0, 10);
  $("#start").value = iso(next1); $("#ron").value = META.today; $("#reff").value = iso(next2);
  $("#dday").value = iso(new Date(t.getTime() + 2 * 864e5));
  renderPlans(); renderMembersForUser();
  $("#addM").onclick = () => { rows.push({role: "CHILD", first_name: "", last_name: "", date_of_birth: "", tobacco: false}); renderMembers(); };
  $("#newApp").onclick = () => { rows = [{role: "APPLICANT", first_name: "", last_name: "", date_of_birth: "", tobacco: false}]; renderMembers(); };
  $("#price").onclick = getQuote;
  $("#find").onclick = searchDoctors; $("#ffind").onclick = searchFacilities;
  $("#modeDoc").onclick = () => setCareMode("doctors"); $("#modeFac").onclick = () => setCareMode("facilities");
  $("#lBtn").onclick = signIn; $("#lp").onkeydown = e => { if (e.key === "Enter") signIn(); };
  $("#runBtn").onclick = async () => { try { await api("POST", "/api/admin/pipeline/run"); $("#pMsg").textContent = "Run started."; } catch (e) { $("#pMsg").textContent = e.message; } loadPipeline(); };
  $("#upBtn").onclick = async () => {
    const txt = $("#upText").value, m = txt.match(/Appointment:\s*(\S+)/);
    try { const r = await api("POST", "/api/admin/notes", {text: txt, appointment_number: m ? m[1] : ""}); $("#upMsg").textContent = `Saved to ${r.saved}. The next run (or the watcher) will process it.`; }
    catch (e) { $("#upMsg").textContent = e.message; } };
  ["#rplan", "#rcounty", "#ron"].forEach(s => $(s).onchange = loadRates);
  $("#pub").onclick = publishRevision;
  addEventListener("hashchange", route);
  route();
})();
