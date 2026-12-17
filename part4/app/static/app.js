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

/* ------------------------------------------------------------------ routing */
const VIEWS = ["quote", "doctors", "account", "claims", "insights", "pipeline", "rates"];
function route() {
  const v = VIEWS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "quote";
  VIEWS.forEach(x => { $("#v-" + x).hidden = x !== v; });
  document.querySelectorAll(".tabs a").forEach(a => a.setAttribute("aria-current", a.dataset.v === v ? "page" : "false"));
  ({account: loadAccount, claims: loadClaims, insights: loadInsights, pipeline: loadPipeline, rates: loadRates})[v]?.();
}

/* ------------------------------------------------------------------ UC-Q quote */
let plan = 1, rows = [];
function renderPlans() {
  $("#plans").innerHTML = META.plans.map(p => `<button type="button" class="plan" aria-pressed="${p.plan_id === plan}" data-id="${p.plan_id}">
    <b>${esc(p.plan_name)}</b><small>${esc(p.plan_type)} &middot; ${esc(p.plan_code)}</small>
    <ul>${p.benefits.map(b => `<li>${esc(b.benefit_name)}: copay ${usd(b.copay)}${b.coverage_limit ? `, limit ${usd(b.coverage_limit)}` : ""}</li>`).join("")}</ul></button>`).join("");
  document.querySelectorAll(".plan").forEach(b => b.onclick = () => { plan = +b.dataset.id; renderPlans(); });
}
function renderMembers() {
  $("#members").innerHTML = rows.map((m, i) => `<div class="mrow2">
    ${m.me ? `<div style="grid-column:span 2"><label>Applicant</label><b>${esc(META.member.name)}</b> <span class="mini">(signed-in member ${META.member.party_id})</span></div>` :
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
  const members = rows.map(m => m.me ? {role: m.role, party_id: META.member.party_id, tobacco: !!m.tobacco}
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
  $("#docs").innerHTML = d.length ? d.map(x => `<div class="doc"><b>Dr ${esc(x.first_name)} ${esc(x.last_name)}</b>
     <small>${esc(x.specialty_name)} · ${esc(x.facility_name)}, ${esc(x.city)} · fee ${usd(x.consult_fee)} · ${x.in_network ? "in network" : "out of network"}${x.online ? " · online visits" : ""}</small>
     <div class="slots">${x.slots.length ? x.slots.map(s => `<button class="chip" data-p="${x.provider_party_id}" data-s="${esc(s.start)}">${new Date(s.start).toLocaleTimeString([], {hour: "numeric", minute: "2-digit"})} ${s.mode === "ONLINE" ? "online" : "in person"}</button>`).join("") : '<span class="mini">no open slots that day</span>'}</div></div>`).join("")
    : "<p>No doctors match.</p>";
  document.querySelectorAll("#docs .chip").forEach(b => b.onclick = () =>
    openBooking(d.find(x => x.provider_party_id === +b.dataset.p), b.dataset.s));
}

/* UC-B3: choose how to pay, give insurance details, see what you will pay, then confirm. */
let SAVED_INS = null;
async function openBooking(doc, start) {
  const slot = doc.slots.find(s => s.start === start) || {};
  const online = slot.mode === "ONLINE";
  const name = `Dr ${esc(doc.first_name)} ${esc(doc.last_name)}`;
  $("#booked").innerHTML = `<section class="box bookp" aria-labelledby="bkH">
    <h3 id="bkH">Book ${name}</h3>
    <p class="hint">${when(start)} · ${online ? "online visit" : "in person at " + esc(doc.facility_name)} · visit fee ${usd(doc.consult_fee)}</p>
    <fieldset class="payw"><legend>How will you pay?</legend>
      <label class="chk"><input type="radio" name="pay" value="ins" checked> Use my insurance</label>
      <label class="chk"><input type="radio" name="pay" value="self"> Pay the full fee myself (${usd(doc.consult_fee)})</label>
    </fieldset>
    <div id="insF">
      <p class="hint">Enter the details from your CareBridge insurance card.</p>
      <div id="insSaved" class="acts"></div>
      <div class="filters">
        <div><label for="insPol">Policy number</label><input type="text" id="insPol" autocomplete="off" placeholder="e.g. SYN-000124"></div>
        <div><label for="insMem">Member ID</label><input type="text" id="insMem" inputmode="numeric" autocomplete="off" placeholder="e.g. 200124"></div>
        <div><button class="btn ghost" type="button" id="insChk">Check my coverage</button></div>
      </div>
      <div id="insRes" aria-live="polite"></div>
    </div>
    <div class="acts"><button class="btn" type="button" id="bkGo">Confirm booking</button><button class="btn ghost" type="button" id="bkX">Choose another time</button></div>
    <p class="err" id="bkErr" hidden></p></section>`;
  $("#booked").scrollIntoView({block: "nearest"});
  const payIns = () => document.querySelector('input[name="pay"]:checked').value === "ins";
  const details = () => ({policy_number: $("#insPol").value.trim(), member_id: $("#insMem").value.trim()});
  const showErr = m => { $("#bkErr").textContent = m; $("#bkErr").hidden = !m; };
  document.querySelectorAll('input[name="pay"]').forEach(r => r.onchange = () => { $("#insF").hidden = !payIns(); showErr(""); });
  ["#insPol", "#insMem"].forEach(s => $(s).oninput = () => { $("#insRes").innerHTML = ""; showErr(""); });
  $("#bkX").onclick = () => { $("#booked").innerHTML = ""; };

  try { SAVED_INS ??= await api("GET", "/api/me/insurance"); } catch { SAVED_INS = []; }
  $("#insSaved").innerHTML = SAVED_INS.map((c, i) => `<button class="chip" type="button" data-i="${i}">Use my saved card: ${esc(c.policy_number)} · ${esc(c.plan_name)}</button>`).join("");
  document.querySelectorAll("#insSaved [data-i]").forEach(b => b.onclick = () => {
    const c = SAVED_INS[+b.dataset.i]; $("#insPol").value = c.policy_number; $("#insMem").value = c.member_id; $("#insRes").innerHTML = ""; });

  $("#insChk").onclick = async () => {
    showErr("");
    try {
      const c = await api("POST", "/api/insurance/check", {...details(), provider_party_id: doc.provider_party_id, slot_start: start});
      $("#insRes").innerHTML = coverageHtml(c);
    } catch (e) { $("#insRes").innerHTML = ""; showErr(e.message); }
  };
  $("#bkGo").onclick = async () => {
    showErr("");
    const req = {provider_party_id: doc.provider_party_id, slot_start: start, reason: $("#reason").value || "Consultation"};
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
      $("#booked").innerHTML = `<div class="done"><b>Booked ${esc(a.appointment_number)}</b>${when(a.slot_start_time)} with ${name}${a.meeting_link ? ` · <a style="color:#fff" href="${esc(a.meeting_link)}">${esc(a.meeting_link)}</a>` : ""}<br>${pays}.<div class="acts"><button class="btn ghost" style="background:#fff" id="cx">Cancel this visit</button></div></div>`;
      $("#cx").onclick = async () => { await api("POST", `/api/appointments/${a.appointment_number}/cancel`); $("#booked").innerHTML = `<div class="ok">${esc(a.appointment_number)} cancelled; the slot is open again.</div>`; searchDoctors(); };
      searchDoctors();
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
     ${d.visits.map(v => `<tr><td>${esc(v.appointment_number)}<br><span class="mini">${esc(v.visit_reason)}</span></td><td>${when(v.slot_start_time)}</td><td>${esc(v.doctor)}</td><td>${pill(v.status)}${v.status === "BOOKED" ? ` <button class="chip" data-cx="${esc(v.appointment_number)}">Cancel</button>` : ""}${v.insurance ? `<br><span class="mini">Insurance ${esc(v.insurance.policy_number)} · you pay ${usd(v.insurance.member_pays)}</span>` : ""}</td><td>${v.claims.map(c => `${esc(c.claim_number)} ${pill(c.status)} ${usd(c.approved_amount)}`).join("<br>") || "-"}</td></tr>`).join("")}</tbody></table>
     <h3 style="margin-top:14px">Quotes</h3><table><tbody>${d.quotes.map(q => `<tr><td>${esc(q.quote_number)}</td><td>${esc(q.plan)}</td><td>${pill(q.status)}</td><td class="n">${usd(q.monthly_premium)}</td></tr>`).join("")}</tbody></table></div>
  </div>
  <div class="box"><h3>Activity (ods.v_member_activity)</h3><ul class="tl">${d.activity.map(a => `<li><time>${day(a.at)}</time><span><span class="k">${esc(a.kind)}</span>${esc(a.ref)} · ${esc(a.what)}</span></li>`).join("")}</ul></div>`;
  if ($("#rev")) $("#rev").onclick = async () => { const r = await api("POST", "/api/me/consent/revoke"); loadAccount(); };
  if ($("#gr")) $("#gr").onclick = async () => { await api("POST", "/api/me/consent/grant"); loadAccount(); };
  document.querySelectorAll("[data-cx]").forEach(b => b.onclick = async () => { await api("POST", `/api/appointments/${b.dataset.cx}/cancel`); loadAccount(); });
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
  $("#who").innerHTML = `Signed in as member <b>${esc(META.member.name)}</b> · staff screens as <b>${esc(META.staff.name)}</b> · driver ${esc(META.driver)}`;
  const counties = Object.entries(META.counties).map(([k, v]) => `<option value="${k}" ${k === "36047" ? "selected" : ""}>${esc(v)}</option>`).join("");
  $("#county").innerHTML = counties; $("#dcounty").innerHTML = `<option value="">Any</option>` + counties; $("#rcounty").innerHTML = counties;
  $("#spec").innerHTML = `<option value="">Any specialty</option>` + META.specialties.map(s => `<option value="${s.specialty_code}">${esc(s.specialty_name)}</option>`).join("");
  $("#rplan").innerHTML = META.plans.map(p => `<option value="${p.plan_id}">${esc(p.plan_name)}</option>`).join("");
  const t = new Date(META.today + "T12:00:00");
  const next1 = new Date(t.getFullYear(), t.getMonth() + 1, 1), next2 = new Date(t.getFullYear(), t.getMonth() + 2, 1);
  const iso = x => x.toISOString().slice(0, 10);
  $("#start").value = iso(next1); $("#ron").value = META.today; $("#reff").value = iso(next2);
  $("#dday").value = iso(new Date(t.getTime() + 2 * 864e5));
  rows = [{me: true, role: "APPLICANT", tobacco: false}];
  renderPlans(); renderMembers();
  $("#addM").onclick = () => { rows.push({role: "CHILD", first_name: "", last_name: "", date_of_birth: "", tobacco: false}); renderMembers(); };
  $("#newApp").onclick = () => { rows = [{role: "APPLICANT", first_name: "", last_name: "", date_of_birth: "", tobacco: false}]; renderMembers(); };
  $("#price").onclick = getQuote;
  $("#find").onclick = searchDoctors;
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
