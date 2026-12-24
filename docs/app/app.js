/* SMEP Materials Tracker: guided demo UI.
   Loads the fictional JSON exports from ./data, keeps changes in this browser only,
   and applies the same business rules as the Python pipeline. */
{
const FILES = ["users", "items", "suppliers", "budget_codes", "projects", "purchase_orders", "requests", "warehouse"];
const KEY = "smep-demo-v1", ME_KEY = "smep-demo-me";
const WAREHOUSE = "Maduchara Engineering Hub";
const ROLE = {admin: "Admin", project_engineer: "Project engineer", construction_engineer: "Site engineer",
              supply_chain: "Supply chain", warehouse: "Warehouse"};
const DEMO = [
  ["construction_engineer", "zahid.hasan@smep.example", "Fill in a site diary, request materials, confirm deliveries, return leftovers."],
  ["project_engineer", "sabrina.chowdhury@smep.example", "Approve the request waiting for you, follow plan against actual, create a project."],
  ["warehouse", "delwar.hossain@smep.example", "Dispatch approved requests (try a partial one), restock low items, run a stock take."],
  ["supply_chain", "monir.hossain@smep.example", "Approve the restock request waiting for you and dispatch it from purchase orders."],
  ["admin", "tanvir.ahmed@smep.example", "See every user, project and request, and send the daily approval digests."],
];
const NAV = {
  admin: [["home", "Home"], ["projects", "Projects"], ["requests", "All requests"], ["users", "Users"], ["catalog", "Items and suppliers"], ["stock", "Warehouse stock"]],
  project_engineer: [["home", "Home"], ["projects", "My projects"], ["approvals", "Approvals"], ["newproject", "New project"]],
  construction_engineer: [["home", "Home"], ["diary", "Site diary"], ["request", "Request materials"], ["deliveries", "Deliveries"], ["release", "Return or transfer"], ["projects", "My projects"]],
  supply_chain: [["home", "Home"], ["restock", "Restock requests"], ["pos", "Purchase orders"], ["catalog", "Items and suppliers"]],
  warehouse: [["home", "Home"], ["dispatch", "Dispatch queue"], ["incoming", "Incoming"], ["stock", "Stock"], ["stocktake", "Stock take"]],
};
const GUIDE = {
  construction_engineer: [["diary", "Fill in today's site diary for one of your projects"], ["request", "Request materials for a project"],
    ["receive", "Confirm a delivery once the warehouse has dispatched it"], ["release", "Return unused items, or transfer them to another project"]],
  project_engineer: [["decide", "Approve or reject the request waiting for you"], ["viewproject", "Open a project to compare plan and actual"],
    ["newproject", "Create a new project with activities, weights and a bill of quantities"]],
  warehouse: [["dispatch", "Dispatch an approved request (try sending less than asked: a follow-up is created)"],
    ["restock", "Raise a restock request for an item below its minimum"], ["receive_wh", "Receive an incoming restock or deliver a return"],
    ["stocktake", "Run a stock take and record what you count"]],
  supply_chain: [["decide", "Approve or reject the restock request waiting for you"], ["po_dispatch", "Dispatch an approved restock from purchase orders"],
    ["newpo", "Add a purchase order"]],
  admin: [["view_users", "Look at users and the projects they are attached to"], ["view_requests", "Review all requests and their history"],
    ["nextday", "Press Next day to move the clock and send the daily approval digests"]],
};

let S = null, me = null, view = "home", arg = null, flash = null;
const app = document.getElementById("app");

// ---------- helpers ----------
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const n = (v, d = 1) => (Math.round((+v || 0) * 10 ** d) / 10 ** d).toLocaleString("en-GB");
const bdt = v => v >= 1e6 ? `BDT ${(v / 1e6).toFixed(2)}M` : `BDT ${Math.round(v).toLocaleString("en-GB")}`;
const dfmt = s => s ? new Date(s + "T00:00:00Z").toLocaleDateString("en-GB", {day: "numeric", month: "short", year: "numeric", timeZone: "UTC"}) : "";
const chip = (t, k = "info") => `<span class="chip ${k}">${esc(t)}</span>`;
const item = id => S.items.find(i => i.item_id === id) || {name: id + " (unknown item)", unit: "", unit_price_bdt: 0, category: "material"};
const qtyu = (v, unit) => /^\d/.test(unit) ? `${n(v)} x ${unit}` : `${n(v)} ${unit === "bag" && +v !== 1 ? "bags" : unit}`;
const user = e => S.users.find(u => u.email === e) || {name: e, role: "", projects: []};
const uname = e => e === "system" ? "System" : user(e).name;
const proj = no => S.projects.find(p => p.project_no === no);
const req = id => S.requests.find(q => q.request_id === id);
const materials = () => S.items.filter(i => i.category === "material" && S.warehouse.stock.some(s => s.item_id === i.item_id));
const role = () => user(me).role;
const myProjects = () => S.projects.filter(p => p.project_engineer === me || p.site_engineers.includes(me));
const dispatched = q => { const m = {}; q.dispatches.forEach(d => d.lines.forEach(l => m[l.item_id] = (m[l.item_id] || 0) + l.qty)); return m; };
const nextId = k => { S.seq[k]++; return `${k}-${String(S.seq[k]).padStart(k === "REQ" || k === "DIA" ? 5 : k === "ST" ? 3 : 4, "0")}`; };
const log = ev => S.log.push({ev, role: role(), by: me, date: S.asOf});
const done = ev => S.log.some(e => e.ev === ev && e.role === role());
const hist = (q, status, note) => q.history.push({status, date: S.asOf, by: me, ...(note ? {note} : {})});
const notify = (to, kind, text) => S.notifications.push({to, kind, text, date: S.asOf, read: false});
function addDays(s, k) { const d = new Date(s + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + k); return d.toISOString().slice(0, 10); }
function nextWorkday(s) { let d = addDays(s, 1); while (new Date(d + "T00:00:00Z").getUTCDay() === 5) d = addDays(d, 1); return d; }
function save() { try { localStorage.setItem(KEY, JSON.stringify(S)); localStorage.setItem(ME_KEY, me || ""); } catch (e) {} }

// ---------- rules (same logic as smep/rules.py) ----------
function actDone(p) { const m = {}; p.site_diary.forEach(d => d.progress.forEach(g => m[g.activity_id] = (m[g.activity_id] || 0) + g.qty_done)); return m; }
function projPct(p) { const d = actDone(p); return p.activities.reduce((s, a) => s + Math.min(1, (d[a.activity_id] || 0) / a.planned_qty) * a.weight_pct, 0); }
function projCost(p) {
  const planned = p.boq.reduce((s, b) => s + b.qty * item(b.item_id).unit_price_bdt, 0);
  const actual = p.site_diary.reduce((s, d) => s + d.consumed.reduce((t, c) => t + c.qty * item(c.item_id).unit_price_bdt, 0), 0);
  return {planned, actual};
}
function used(p) { const m = {}; p.site_diary.forEach(d => d.consumed.forEach(c => m[c.item_id] = (m[c.item_id] || 0) + c.qty)); return m; }
function siteStock(no) {
  const m = {}, add = (k, v) => m[k] = (m[k] || 0) + v;
  S.requests.forEach(q => {
    if (q.type === "site" && q.project_no === no && q.status === "received") Object.entries(dispatched(q)).forEach(([k, v]) => add(k, v));
    if (q.type === "transfer" && q.to_project_no === no && q.status === "delivered") q.lines.forEach(l => add(l.item_id, l.qty_requested));
    if ((q.type === "return" || q.type === "transfer") && q.project_no === no) q.lines.forEach(l => add(l.item_id, -l.qty_requested));
  });
  const u = used(proj(no));
  Object.entries(u).forEach(([k, v]) => { if (item(k).category === "material") add(k, -v); });
  Object.keys(m).forEach(k => { if (m[k] < 0.05) delete m[k]; });
  return m;
}
const whStock = id => (S.warehouse.stock.find(s => s.item_id === id) || {}).system_balance || 0;
function poBalance(po, id) {
  const ordered = po.items.filter(i => i.item_id === id).reduce((s, i) => s + i.qty, 0);
  const sent = po.dispatches.reduce((s, d) => s + d.lines.filter(l => l.item_id === id).reduce((t, l) => t + l.qty, 0), 0);
  return ordered - sent;
}
const poOpen = po => po.expiry_date >= S.asOf;
const pendingFor = email => S.requests.filter(q => q.approver === email && q.status === "submitted");
function makeRequest(type, project_no, lines, approver, follows) {
  const q = {request_id: nextId("REQ"), type, project_no, to_project_no: null, requested_by: me, approver, created_on: S.asOf,
    follows_request: follows || null, status: follows ? "approved" : "submitted",
    lines: Object.entries(lines).map(([item_id, qty]) => ({item_id, unit: item(item_id).unit, qty_requested: +qty})),
    history: [{status: "submitted", date: S.asOf, by: me}], dispatches: [], received_on: null};
  if (follows) q.history.push({status: "approved", date: S.asOf, by: "system", note: `Automatic follow-up for the balance of ${follows}`});
  else { q.history.push({status: "notified", date: S.asOf, by: "system", note: `Phone notification sent to ${approver}`});
         notify(approver, "phone", `New ${type} request ${q.request_id} from ${uname(me)} is waiting for your approval.`); }
  S.requests.push(q);
  return q;
}
function remaining(q) { const d = dispatched(q), m = {}; q.lines.forEach(l => { const r = l.qty_requested - (d[l.item_id] || 0); if (r > 0.001 && S.items.some(i => i.item_id === l.item_id)) m[l.item_id] = r; }); return m; }
function finishDispatch(q, given, remBefore) {
  const short = {};
  Object.entries(remBefore).forEach(([k, v]) => { const r = v - (given[k] || 0); if (r > 0.001) short[k] = +r.toFixed(2); });
  q.status = "dispatched";
  hist(q, "dispatched", Object.keys(short).length ? "Partial dispatch" : "Full dispatch");
  if (Object.keys(short).length) {
    const owner = me; me = q.requested_by;
    const fu = makeRequest(q.type, q.project_no, short, q.approver, q.request_id);
    me = owner; fu.history[0].by = q.requested_by;
    q.history.push({status: "follow_up_created", date: S.asOf, by: "system", note: fu.request_id});
    return fu;
  }
  return null;
}

// ---------- boot ----------
async function boot() {
  try { const saved = JSON.parse(localStorage.getItem(KEY)); if (saved && saved.version === 1) S = saved; me = localStorage.getItem(ME_KEY) || null; } catch (e) {}
  if (!S) await loadSeed();
  if (me && !S.users.some(u => u.email === me)) me = null;
  render();
}
async function loadSeed() {
  const raw = {};
  for (const f of FILES) raw[f] = await (await fetch(`data/${f}.json`)).json();
  const seq = {REQ: 0, PO: 0, DIA: 0, ST: 0};
  const bump = (k, id) => { const v = parseInt(String(id).split("-").pop(), 10); if (v > seq[k]) seq[k] = v; };
  raw.requests.records.forEach(q => bump("REQ", q.request_id));
  raw.purchase_orders.records.forEach(p => bump("PO", p.po_no));
  raw.projects.records.forEach(p => p.site_diary.forEach(d => bump("DIA", d.diary_id)));
  raw.warehouse.records.stock_takes.forEach(s => bump("ST", s.stock_take_id));
  S = {version: 1, asOf: raw.projects.meta.exported_on, users: raw.users.records, items: raw.items.records,
       suppliers: raw.suppliers.records, budgetCodes: raw.budget_codes.records, projects: raw.projects.records,
       pos: raw.purchase_orders.records, requests: raw.requests.records, warehouse: raw.warehouse.records,
       notifications: [], log: [], seq};
}
async function resetDemo() { localStorage.removeItem(KEY); S = null; await loadSeed(); view = "home"; flash = ["Demo data reset to the original sample.", ""]; save(); render(); }

// ---------- layout ----------
function render() {
  if (!me) { app.innerHTML = loginPage(); return; }
  const r = role(), nav = NAV[r];
  if (!nav.some(([k]) => k === view) && !["project", "notes"].includes(view)) view = "home";
  const body = (PAGES[view] || PAGES.home)();
  const unread = S.notifications.filter(x => x.to === me && !x.read).length;
  app.innerHTML = `
  <header class="top"><div class="wrap">
    <b class="brand">SMEP Materials Tracker</b>
    <span class="who">${esc(user(me).name)} · ${esc(ROLE[r])} · ${dfmt(S.asOf)}</span>
    <button class="sm" data-act="go" data-v="notes">Notifications${unread ? ` (${unread})` : ""}</button>
    <button class="sm" data-act="nextday" title="Move the clock to the next working day">Next day</button>
    <button class="sm" data-act="logout">Switch user</button>
  </div></header>
  <nav class="tabs"><div class="wrap">${nav.map(([k, l]) => `<button class="${k === view || (view === "project" && k === "projects") ? "on" : ""}" data-act="go" data-v="${k}">${l}</button>`).join("")}</div></nav>
  <main class="wrap">
    ${flash ? `<div class="flash ${flash[1]}" role="status">${esc(flash[0])}</div>` : ""}
    ${body}
    <p class="sub" style="margin-top:28px">Fictional data, saved in this browser only. Not affiliated with IOM, UNHCR or WFP. <button class="sm" data-act="reset">Reset demo</button>
    · <a href="../index.html">Pipeline dashboard</a> · <a href="https://github.com/IHKashif/smep-materials-tracker">Code on GitHub</a></p>
  </main>`;
  flash = null;
}

function loginPage() {
  return `<div class="login">
  <p class="sub">SMEP Materials Tracker · interactive demo · fictional data · portfolio project by Ilhamul Huq, not affiliated with IOM, UNHCR or WFP</p>
  <h1>Sign in as one of the SMEP roles</h1>
  <p>This is a working mini version of the materials and project tracker used on the Site Maintenance and Engineering Project in Cox's Bazar.
  Each email opens a different role with its own dashboard and functions. No password is needed.</p>
  <form class="card" data-form="login">
    <label for="email">Email</label>
    <div class="row"><input id="email" name="email" type="email" required placeholder="name@smep.example" style="flex:1 1 260px" autocomplete="off">
    <button class="pri" type="submit">Sign in</button></div>
  </form>
  <h2>Demo accounts</h2>
  <div class="grid">${DEMO.map(([r, e, t]) => `<button class="acct" data-act="pick" data-v="${e}">
    ${chip(ROLE[r])}<b>${esc(user(e).name)}</b><span class="sub">${esc(e)}</span><span>${esc(t)}</span></button>`).join("")}</div>
  <div class="card" style="margin-top:18px"><h2>Follow one request from start to finish</h2><ol class="tour">
    <li>Sign in as <b>Zahid Hasan</b> (site engineer) and request materials for SMEP-P-014.</li>
    <li>Switch to <b>Sabrina Chowdhury</b> (project engineer) and approve it.</li>
    <li>Switch to <b>Delwar Hossain</b> (warehouse) and dispatch it. Send less than asked to see the automatic follow-up request.</li>
    <li>Back as Zahid, confirm the delivery, then fill in the site diary using the new stock.</li>
    <li>Press <b>Next day</b> at any point to send the daily email digest to anyone with requests still waiting.</li>
  </ol></div>
  <p class="sub">Any other user in the data works too. Changes stay in your browser; "Reset demo" brings back the original sample.
  <a href="../index.html">See the pipeline dashboard</a>.</p></div>`;
}

function guide() {
  const steps = GUIDE[role()] || [];
  const k = steps.filter(([ev]) => done(ev)).length;
  return `<div class="card guide"><div class="row between"><h3>Things to try as ${esc(ROLE[role()]).toLowerCase()}</h3><span class="sub">${k} of ${steps.length} done</span></div>
  <ol>${steps.map(([ev, t]) => `<li class="${done(ev) ? "done" : ""}">${esc(t)}</li>`).join("")}</ol></div>`;
}
const kpis = list => `<div class="kpis">${list.map(([v, l]) => `<div class="kpi"><b>${v}</b><span>${esc(l)}</span></div>`).join("")}</div>`;
const statusKind = s => ({submitted: "warn", approved: "info", dispatched: "info", pinged: "warn", received: "good", delivered: "good", rejected: "bad"}[s] || "info");

function reqCard(q, actions = "") {
  const d = dispatched(q);
  const where = q.type === "transfer" ? `${q.project_no} → ${q.to_project_no}` : q.type === "return" ? `${q.project_no} → ${WAREHOUSE}` : (q.project_no || WAREHOUSE);
  return `<div class="card"><div class="row between"><h3>${esc(q.request_id)} · ${esc(q.type)} · ${esc(where)}</h3>${chip(q.status, statusKind(q.status))}</div>
  <p class="sub">Requested by ${esc(uname(q.requested_by))} on ${dfmt(q.created_on)}${q.approver ? ` · approver ${esc(uname(q.approver))}` : ""}${q.follows_request ? ` · follow-up of ${esc(q.follows_request)}` : ""}</p>
  <div class="scroll"><table><thead><tr><th>Item</th><th>Requested</th><th>Dispatched</th></tr></thead><tbody>
  ${q.lines.map(l => `<tr><td>${esc(item(l.item_id).name)}</td><td class="num">${esc(qtyu(l.qty_requested, l.unit))}</td><td class="num">${d[l.item_id] ? esc(qtyu(d[l.item_id], l.unit)) : ""}</td></tr>`).join("")}
  </tbody></table></div>
  <details><summary>History (${q.history.length})</summary><ul class="notes">${q.history.map(h => `<li>${dfmt(h.date)} · ${esc(h.status)} · ${esc(uname(h.by))}${h.note ? " · " + esc(h.note) : ""}</li>`).join("")}</ul></details>
  ${actions}</div>`;
}

function projTable(list) {
  return `<div class="scroll"><table class="stack"><thead><tr><th>Project</th><th>Status</th><th>Progress</th><th>Planned cost</th><th>Actual cost</th><th></th></tr></thead><tbody>
  ${list.map(p => { const pct = projPct(p), c = projCost(p); return `<tr>
    <td data-l="Project"><b>${esc(p.project_no)}</b><br><span class="sub">${esc(p.name)}</span></td>
    <td data-l="Status">${chip(p.status.replace("_", " "), p.status === "completed" ? "good" : p.status === "planned" ? "warn" : "info")}</td>
    <td data-l="Progress"><div class="row"><div class="bar" style="width:100px"><span style="width:${Math.min(pct, 100)}%"></span></div><span class="num">${n(pct)}%</span></div></td>
    <td data-l="Planned" class="num">${bdt(c.planned)}</td><td data-l="Actual" class="num">${bdt(c.actual)}</td>
    <td><button class="sm" data-act="open" data-v="${esc(p.project_no)}">Open</button></td></tr>`; }).join("")}
  </tbody></table></div>`;
}

// ---------- pages ----------
const PAGES = {
  home() {
    const r = role();
    return guide() + (HOME[r] ? HOME[r]() : "");
  },

  notes() {
    const mine = S.notifications.filter(x => x.to === me).slice().reverse();
    mine.forEach(x => x.read = true); save();
    return `<div class="card"><h2>Notifications</h2>${mine.length ? `<ul class="notes" style="list-style:none;padding:0">${mine.map(x =>
      `<li>${chip(x.kind === "email" ? "daily email" : x.kind === "phone" ? "phone" : "ping")} ${dfmt(x.date)} · ${esc(x.text)}</li>`).join("")}</ul>`
      : `<p class="sub">Nothing yet. New requests send a phone notification to the approver, and Next day sends the daily email digest.</p>`}</div>`;
  },

  projects() {
    const list = role() === "admin" ? S.projects : myProjects();
    return `<div class="card"><h2>${role() === "admin" ? "All projects" : "My projects"}</h2>${projTable(list)}</div>`;
  },

  project() {
    const p = proj(arg); if (!p) return "<p>Project not found.</p>";
    const d = actDone(p), u = used(p), ss = siteStock(p.project_no), pct = projPct(p), c = projCost(p);
    const wsum = p.activities.reduce((s, a) => s + a.weight_pct, 0);
    return `<p><button class="sm" data-act="go" data-v="projects">← Back to projects</button></p>
    <div class="card"><h2>${esc(p.project_no)} · ${esc(p.name)}</h2>
    <p class="sub">Budget code ${esc(p.budget_code)} · Project engineer ${esc(uname(p.project_engineer))} · Site engineers ${p.site_engineers.map(e => esc(uname(e))).join(", ")}
    · Planned ${dfmt(p.planned_start)} to ${dfmt(p.planned_end)} · Files: ${(p.files || []).map(f => esc(f.name)).join(", ") || "none yet"}</p>
    ${kpis([[n(pct) + "%", "complete (weighted by activity)"], [bdt(c.planned), "planned cost (BOQ)"], [bdt(c.actual), "actual cost so far"],
            [c.actual ? n(c.planned * pct / 100 / c.actual, 2) : "-", "cost performance (earned / actual)"]])}
    ${wsum !== 100 ? `<p class="bad">Activity weights add up to ${wsum}%, so this project can never show 100% complete.</p>` : ""}
    <h3>Work plan</h3><div class="scroll"><table class="stack"><thead><tr><th>Activity</th><th>Planned</th><th>Done</th><th>Progress</th><th>Weight</th><th>Adds to project</th></tr></thead><tbody>
    ${p.activities.map(a => { const x = d[a.activity_id] || 0, ap = x / a.planned_qty * 100; return `<tr><td data-l="Activity">${esc(a.activity)}</td>
      <td data-l="Planned" class="num">${n(a.planned_qty)} ${esc(a.unit)}</td><td data-l="Done" class="num">${n(x)} ${esc(a.unit)}</td>
      <td data-l="Progress"><div class="row"><div class="bar" style="width:90px"><span style="width:${Math.min(ap, 100)}%"></span></div><span class="num">${n(ap)}%</span></div></td>
      <td data-l="Weight" class="num">${a.weight_pct}%</td><td data-l="Adds" class="num">${n(Math.min(ap, 100) * a.weight_pct / 100, 2)}%</td></tr>`; }).join("")}</tbody></table></div>
    <h3 style="margin-top:18px">Bill of quantities against use</h3><div class="scroll"><table class="stack"><thead><tr><th>Item</th><th>BOQ</th><th>Used</th><th>Used %</th><th>On site now</th></tr></thead><tbody>
    ${p.boq.map(b => { const x = u[b.item_id] || 0, up = b.qty ? x / b.qty * 100 : 0; return `<tr><td data-l="Item">${esc(item(b.item_id).name)}</td>
      <td data-l="BOQ" class="num">${esc(qtyu(b.qty, b.unit))}</td><td data-l="Used" class="num">${n(x)}</td>
      <td data-l="Used %" class="num ${up > pct + 15 ? "warn" : ""}">${n(up)}%</td><td data-l="On site" class="num">${item(b.item_id).category === "material" ? n(ss[b.item_id] || 0) : ""}</td></tr>`; }).join("")}</tbody></table></div>
    <p class="sub">Used % above progress + 15 points is shown in amber: materials are being used faster than the work is advancing.</p></div>
    <div class="card"><h3>Latest site diary entries</h3>${p.site_diary.slice(-6).reverse().map(e => `<p><b>${dfmt(e.date)}</b> · ${esc(uname(e.by))} · ${e.progress.map(g => `${esc(g.activity)} ${n(g.qty_done)} ${esc(g.unit)}`).join("; ") || "no progress"}<br>
      <span class="sub">${esc(e.note)} · ${(e.photos || []).length} photo(s)</span></p>`).join("") || `<p class="sub">No entries yet.</p>`}</div>`;
  },

  approvals() {
    const mine = pendingFor(me);
    return `<h2>Requests waiting for your approval</h2>${mine.length ? mine.map(q => reqCard(q, decideForm(q))).join("") : `<p class="card sub">Nothing waiting. New requests appear here with a phone notification.</p>`}
    <h2>Decided recently</h2>${S.requests.filter(q => q.approver === me && q.status !== "submitted").slice(-5).reverse().map(q => reqCard(q)).join("")}`;
  },

  newproject() {
    const ses = S.users.filter(u => u.role === "construction_engineer");
    const rows = k => Array.from({length: k}, (_, i) => i);
    return `<form class="card" data-form="newproject"><h2>New project</h2>
    <p class="sub">The work plan lists activities with a unit, a planned quantity and a weight. Weights must add up to 100%. The bill of quantities lists materials, man-days and machine-days; costs use the item list prices.</p>
    <div class="form-grid">
      <label>Project name<input name="name" required placeholder="Drainage channel strengthening"></label>
      <label>Camp<select name="camp">${rows(32).map(i => `<option>${i + 1}</option>`).join("")}</select></label>
      <label>Budget code<select name="budget_code">${S.budgetCodes.map(b => `<option value="${esc(b.budget_code)}">${esc(b.budget_code)} · ${esc(b.description)}</option>`).join("")}</select></label>
      <label>Planned start<input type="date" name="start" value="${S.asOf}" required></label>
      <label>Planned end<input type="date" name="end" value="${addDays(S.asOf, 56)}" required></label>
    </div>
    <label style="margin-top:12px">Description<textarea name="description" placeholder="Scope of works"></textarea></label>
    <h3 style="margin-top:14px">Site engineers</h3><div class="row">${ses.map(u => `<label class="row" style="font-weight:400"><input type="checkbox" name="se" value="${esc(u.email)}" style="width:auto;min-height:auto"> ${esc(u.name)}</label>`).join("")}</div>
    <h3 style="margin-top:14px">Work plan</h3><div class="scroll"><table><thead><tr><th>Activity</th><th>Unit</th><th>Planned qty</th><th>Weight %</th></tr></thead><tbody>
    ${rows(5).map(i => `<tr><td><input name="a_name_${i}" style="max-width:none"></td><td><input name="a_unit_${i}" placeholder="m3"></td><td><input name="a_qty_${i}" type="number" min="0" step="any"></td><td><input name="a_w_${i}" type="number" min="0" max="100"></td></tr>`).join("")}
    </tbody></table></div>
    <h3 style="margin-top:14px">Bill of quantities</h3><div class="scroll"><table><thead><tr><th>Item</th><th>Quantity</th></tr></thead><tbody>
    ${rows(6).map(i => `<tr><td><select name="b_item_${i}"><option value="">-</option>${S.items.map(it => `<option value="${esc(it.item_id)}">${esc(it.name)} (${esc(it.unit)})</option>`).join("")}</select></td><td><input name="b_qty_${i}" type="number" min="0" step="any"></td></tr>`).join("")}
    </tbody></table></div>
    <p><button class="pri" type="submit">Create project</button></p></form>`;
  },

  diary() {
    const active = myProjects().filter(p => p.status !== "completed");
    if (!active.length) return `<p class="card">You have no active projects.</p>`;
    const p = proj(arg) && active.includes(proj(arg)) ? proj(arg) : active[0];
    const d = actDone(p), ss = siteStock(p.project_no);
    const consumable = [...new Set(p.boq.map(b => b.item_id))];
    return `<form class="card" data-form="diary" data-p="${esc(p.project_no)}"><h2>Site diary · ${dfmt(S.asOf)}</h2>
    <label>Project<select data-act="pickproj" name="project">${active.map(x => `<option value="${esc(x.project_no)}" ${x === p ? "selected" : ""}>${esc(x.project_no)} · ${esc(x.name)}</option>`).join("")}</select></label>
    <h3 style="margin-top:14px">Work done today</h3><p class="sub">Enter the quantity done. It updates the activity's progress, and through its weight the project's.</p>
    <div class="scroll"><table class="stack"><thead><tr><th>Activity</th><th>Done so far</th><th>Today</th></tr></thead><tbody>
    ${p.activities.map(a => `<tr><td data-l="Activity">${esc(a.activity)}</td><td data-l="So far" class="num">${n(d[a.activity_id] || 0)} / ${n(a.planned_qty)} ${esc(a.unit)}</td>
      <td data-l="Today"><input name="act_${esc(a.activity_id)}" type="number" min="0" step="any" placeholder="${esc(a.unit)}" ${(d[a.activity_id] || 0) >= a.planned_qty ? "disabled" : ""}></td></tr>`).join("")}</tbody></table></div>
    <h3 style="margin-top:14px">Materials, labour and machinery used</h3><p class="sub">Materials can't exceed what is on site.</p>
    <div class="scroll"><table class="stack"><thead><tr><th>Item</th><th>On site</th><th>Used today</th></tr></thead><tbody>
    ${consumable.map(id => `<tr><td data-l="Item">${esc(item(id).name)}</td><td data-l="On site" class="num">${item(id).category === "material" ? esc(qtyu(ss[id] || 0, item(id).unit)) : esc(item(id).unit)}</td>
      <td data-l="Used"><input name="use_${esc(id)}" type="number" min="0" step="any"></td></tr>`).join("")}</tbody></table></div>
    <div class="form-grid" style="margin-top:12px"><label>What was done, and anything to raise<textarea name="note" required placeholder="Excavated the north stretch. Need a pump tomorrow."></textarea></label>
    <label>Site photos<input type="file" name="photos" accept="image/*" multiple></label></div>
    <p><button class="pri" type="submit">Save diary entry</button></p></form>`;
  },

  request() {
    const active = myProjects().filter(p => p.status !== "completed");
    if (!active.length) return `<p class="card">You have no active projects.</p>`;
    const p = proj(arg) && active.includes(proj(arg)) ? proj(arg) : active[0];
    const u = used(p), ss = siteStock(p.project_no);
    const mats = p.boq.filter(b => item(b.item_id).category === "material");
    return `<form class="card" data-form="request" data-p="${esc(p.project_no)}"><h2>Request materials</h2>
    <p class="sub">The request goes to ${esc(uname(p.project_engineer))} for approval (phone notification), then to the warehouse.</p>
    <label>Project<select data-act="pickproj" name="project">${active.map(x => `<option value="${esc(x.project_no)}" ${x === p ? "selected" : ""}>${esc(x.project_no)} · ${esc(x.name)}</option>`).join("")}</select></label>
    <div class="scroll"><table class="stack" style="margin-top:12px"><thead><tr><th>Item</th><th>BOQ</th><th>Used</th><th>On site</th><th>At warehouse</th><th>Request</th></tr></thead><tbody>
    ${mats.map(b => `<tr><td data-l="Item">${esc(item(b.item_id).name)}</td><td data-l="BOQ" class="num">${esc(qtyu(b.qty, b.unit))}</td>
      <td data-l="Used" class="num">${n(u[b.item_id] || 0)}</td><td data-l="On site" class="num">${n(ss[b.item_id] || 0)}</td><td data-l="Warehouse" class="num">${n(whStock(b.item_id))}</td>
      <td data-l="Request"><input name="q_${esc(b.item_id)}" type="number" min="0" step="any"></td></tr>`).join("")}</tbody></table></div>
    <p><button class="pri" type="submit">Submit request</button></p></form>
    ${S.requests.filter(q => q.type === "site" && q.project_no === p.project_no && !["received", "rejected"].includes(q.status)).map(q => reqCard(q)).join("")}`;
  },

  deliveries() {
    const mine = myProjects().map(p => p.project_no);
    const list = S.requests.filter(q => q.type === "site" && mine.includes(q.project_no) && q.status === "dispatched");
    return `<h2>Deliveries to confirm</h2>${list.length ? list.map(q => reqCard(q, `<p><button class="pri" data-act="receive" data-v="${q.request_id}">Confirm received</button></p>`)).join("")
      : `<p class="card sub">Nothing on the way. Once the warehouse dispatches one of your requests, confirm it here so the items count as on site.</p>`}`;
  },

  release() {
    const active = myProjects().filter(p => p.status !== "completed");
    if (!active.length) return `<p class="card">You have no active projects.</p>`;
    const p = proj(arg) && active.includes(proj(arg)) ? proj(arg) : active[0];
    const ss = siteStock(p.project_no), others = S.projects.filter(x => x.status !== "completed" && x !== p);
    return `<form class="card" data-form="release" data-p="${esc(p.project_no)}"><h2>Return or transfer unused items</h2>
    <p class="sub">The warehouse gets a ping and arranges the delivery.</p>
    <div class="form-grid"><label>From project<select data-act="pickproj" name="project">${active.map(x => `<option value="${esc(x.project_no)}" ${x === p ? "selected" : ""}>${esc(x.project_no)}</option>`).join("")}</select></label>
    <label>Send to<select name="to"><option value="">${WAREHOUSE} (return)</option>${others.map(x => `<option value="${esc(x.project_no)}">${esc(x.project_no)} · ${esc(x.name)}</option>`).join("")}</select></label></div>
    ${Object.keys(ss).length ? `<div class="scroll"><table class="stack" style="margin-top:12px"><thead><tr><th>Item</th><th>On site</th><th>Send</th></tr></thead><tbody>
    ${Object.entries(ss).map(([id, v]) => `<tr><td data-l="Item">${esc(item(id).name)}</td><td data-l="On site" class="num">${esc(qtyu(v, item(id).unit))}</td>
      <td data-l="Send"><input name="r_${esc(id)}" type="number" min="0" max="${v}" step="any"></td></tr>`).join("")}</tbody></table></div>
    <p><button class="pri" type="submit">Release items</button></p>` : `<p class="sub">No materials on site for this project.</p>`}</form>`;
  },

  dispatch() {
    const list = S.requests.filter(q => q.type === "site" && q.status === "approved");
    return `<h2>Approved requests to dispatch</h2><p class="sub">Send what you have. If you send less than asked, the balance becomes an automatic follow-up request.</p>
    ${list.length ? list.map(q => { const rem = remaining(q); return reqCard(q, `<form data-form="dispatch" data-v="${q.request_id}"><div class="scroll"><table><thead><tr><th>Item</th><th>Still to send</th><th>In stock</th><th>Send now</th></tr></thead><tbody>
      ${Object.entries(rem).map(([id, v]) => `<tr><td>${esc(item(id).name)}</td><td class="num">${n(v)}</td><td class="num ${whStock(id) < v ? "warn" : ""}">${n(whStock(id))}</td>
      <td><input name="s_${esc(id)}" type="number" min="0" step="any" value="${Math.max(0, Math.min(v, Math.floor(whStock(id))))}"></td></tr>`).join("")}</tbody></table></div>
      <p class="sub">Deliver to ${esc(proj(q.project_no)?.name || q.project_no)}</p><button class="pri" type="submit">Dispatch</button></form>`); }).join("")
      : `<p class="card sub">Nothing approved is waiting. Requests appear here after a project engineer approves them.</p>`}`;
  },

  incoming() {
    const rs = S.requests.filter(q => q.type === "restock" && q.status === "dispatched");
    const pings = S.requests.filter(q => (q.type === "return" || q.type === "transfer") && q.status === "pinged");
    return `<h2>Restocks on the way from supply chain</h2>${rs.length ? rs.map(q => reqCard(q, `<p><button class="pri" data-act="receive_wh" data-v="${q.request_id}">Receive into stock</button></p>`)).join("") : `<p class="card sub">No restocks on the way.</p>`}
    <h2>Returns and transfers to arrange</h2>${pings.length ? pings.map(q => reqCard(q, `<p><button class="pri" data-act="deliver" data-v="${q.request_id}">Mark delivered</button></p>`)).join("") : `<p class="card sub">No pings from sites.</p>`}`;
  },

  stock() {
    const canEdit = role() === "warehouse";
    const open = {};
    S.requests.filter(q => q.type === "restock" && ["submitted", "approved", "dispatched"].includes(q.status)).forEach(q => q.lines.forEach(l => open[l.item_id] = (open[l.item_id] || 0) + l.qty_requested));
    return `<form class="card" data-form="stock"><h2>${esc(WAREHOUSE)} stock</h2>
    <p class="sub">Tick items to restock. The suggested quantity brings stock back to three times the minimum.</p>
    <div class="scroll"><table class="stack"><thead><tr><th>Item</th><th>Balance</th><th>Minimum</th><th>On order</th><th>Status</th>${canEdit ? "<th>Restock</th>" : ""}</tr></thead><tbody>
    ${S.warehouse.stock.map(s => { const low = s.system_balance < s.min_level; return `<tr><td data-l="Item">${esc(item(s.item_id).name)}</td>
      <td data-l="Balance" class="num">${esc(qtyu(s.system_balance, s.unit))}</td>
      <td data-l="Minimum">${canEdit ? `<input name="min_${esc(s.item_id)}" type="number" min="0" value="${s.min_level}">` : n(s.min_level)}</td>
      <td data-l="On order" class="num">${open[s.item_id] ? n(open[s.item_id]) : ""}</td>
      <td data-l="Status">${low ? chip(open[s.item_id] ? "below minimum, on order" : "below minimum", open[s.item_id] ? "warn" : "bad") : chip("ok", "good")}</td>
      ${canEdit ? `<td data-l="Restock"><label class="row" style="font-weight:400"><input type="checkbox" name="rs_${esc(s.item_id)}" ${low && !open[s.item_id] ? "checked" : ""} style="width:auto;min-height:auto">
      <input name="rq_${esc(s.item_id)}" type="number" min="0" value="${Math.max(0, Math.ceil(s.min_level * 3 - s.system_balance))}"></label></td>` : ""}</tr>`; }).join("")}
    </tbody></table></div>
    ${canEdit ? `<p class="row"><button class="pri" type="submit" name="do" value="restock">Send restock request to supply chain</button><button type="submit" name="do" value="mins">Save minimum levels</button></p>` : ""}</form>`;
  },

  stocktake() {
    return `<form class="card" data-form="stocktake"><h2>Stock take · ${dfmt(S.asOf)}</h2><p class="sub">Count each item and enter what you find. Differences adjust the system balance and are recorded.</p>
    <div class="scroll"><table class="stack"><thead><tr><th>Item</th><th>System</th><th>Counted</th></tr></thead><tbody>
    ${S.warehouse.stock.map(s => `<tr><td data-l="Item">${esc(item(s.item_id).name)}</td><td data-l="System" class="num">${esc(qtyu(s.system_balance, s.unit))}</td>
      <td data-l="Counted"><input name="c_${esc(s.item_id)}" type="number" min="0" step="any" value="${s.system_balance}"></td></tr>`).join("")}</tbody></table></div>
    <p><button class="pri" type="submit">Record stock take</button></p></form>
    <div class="card"><h3>Earlier stock takes</h3>${S.warehouse.stock_takes.slice(-5).reverse().map(t => { const diffs = t.lines.filter(l => l.counted_qty !== l.system_qty);
      return `<p><b>${esc(t.stock_take_id)}</b> · ${dfmt(t.date)} · ${esc(uname(t.counted_by))} · ${diffs.length ? diffs.map(l => `${esc(item(l.item_id).name)} ${l.counted_qty - l.system_qty > 0 ? "+" : ""}${n(l.counted_qty - l.system_qty)}`).join(", ") : "no differences"}</p>`; }).join("")}</div>`;
  },

  restock() {
    const sub = S.requests.filter(q => q.type === "restock" && q.status === "submitted");
    const appr = S.requests.filter(q => q.type === "restock" && q.status === "approved");
    return `<h2>Restock requests to approve</h2>${sub.length ? sub.map(q => reqCard(q, decideForm(q))).join("") : `<p class="card sub">Nothing waiting.</p>`}
    <h2>Approved: dispatch from purchase orders</h2><p class="sub">Items are taken from the open purchase order that expires first. If the balance is short, the rest becomes a follow-up request.</p>
    ${appr.length ? appr.map(q => { const rem = remaining(q); return reqCard(q, `<form data-form="podispatch" data-v="${q.request_id}"><div class="scroll"><table><thead><tr><th>Item</th><th>Still to send</th><th>Open PO balance</th><th>Send now</th></tr></thead><tbody>
      ${Object.entries(rem).map(([id, v]) => { const bal = S.pos.filter(poOpen).reduce((s, po) => s + Math.max(0, poBalance(po, id)), 0);
        return `<tr><td>${esc(item(id).name)}</td><td class="num">${n(v)}</td><td class="num ${bal < v ? "warn" : ""}">${n(bal)}</td><td><input name="s_${esc(id)}" type="number" min="0" step="any" value="${Math.max(0, Math.min(v, bal))}"></td></tr>`; }).join("")}
      </tbody></table></div><button class="pri" type="submit">Dispatch to ${WAREHOUSE}</button></form>`); }).join("") : `<p class="card sub">Nothing approved is waiting.</p>`}`;
  },

  pos() {
    const rows = [];
    S.pos.forEach(po => po.items.forEach(i => rows.push({po, i, bal: poBalance(po, i.item_id)})));
    return `<div class="card"><h2>Purchase orders</h2><div class="scroll"><table class="stack"><thead><tr><th>PO</th><th>Supplier</th><th>Item</th><th>Ordered</th><th>Balance</th><th>Expiry</th><th></th></tr></thead><tbody>
    ${rows.reverse().map(({po, i, bal}) => { const days = Math.round((new Date(po.expiry_date) - new Date(S.asOf)) / 864e5);
      const f = bal < -0.01 ? chip("over-dispatched", "bad") : days < 0 && bal > 0 ? chip("expired, balance unused", "warn") : days <= 30 && bal > 0 ? chip("expires within 30 days", "warn") : "";
      return `<tr><td data-l="PO">${esc(po.po_no)}</td><td data-l="Supplier">${esc((S.suppliers.find(s => s.supplier_id === po.supplier_id) || {}).name || po.supplier_id)}</td>
      <td data-l="Item">${esc(item(i.item_id).name)}</td><td data-l="Ordered" class="num">${n(i.qty)}</td><td data-l="Balance" class="num">${n(bal)}</td><td data-l="Expiry">${dfmt(po.expiry_date)}</td><td>${f}</td></tr>`; }).join("")}
    </tbody></table></div></div>
    <form class="card" data-form="newpo"><h2>New purchase order</h2><div class="form-grid">
      <label>Supplier<select name="supplier">${S.suppliers.map(s => `<option value="${esc(s.supplier_id)}">${esc(s.name)}</option>`).join("")}</select></label>
      <label>Budget code<select name="budget_code">${S.budgetCodes.map(b => `<option>${esc(b.budget_code)}</option>`).join("")}</select></label>
      <label>Expiry date<input type="date" name="expiry" value="${addDays(S.asOf, 120)}" required></label></div>
      <div class="scroll"><table style="margin-top:12px"><thead><tr><th>Item</th><th>Quantity</th></tr></thead><tbody>
      ${[0, 1, 2, 3].map(k => `<tr><td><select name="i_${k}"><option value="">-</option>${materials().map(it => `<option value="${esc(it.item_id)}">${esc(it.name)} (${esc(it.unit)})</option>`).join("")}</select></td><td><input name="q_${k}" type="number" min="0" step="any"></td></tr>`).join("")}
      </tbody></table></div><p><button class="pri" type="submit">Create purchase order</button></p></form>`;
  },

  catalog() {
    const canEdit = role() === "supply_chain";
    return `<div class="card"><h2>Item list</h2><p class="sub">One price per item across all suppliers. Used in every request, warehouse and supply chain record.</p>
    <div class="scroll"><table class="stack"><thead><tr><th>ID</th><th>Item</th><th>Unit</th><th>Price</th><th>Type</th></tr></thead><tbody>
    ${S.items.map(i => `<tr><td data-l="ID">${esc(i.item_id)}</td><td data-l="Item">${esc(i.name)}</td><td data-l="Unit">${esc(i.unit)}</td><td data-l="Price" class="num">BDT ${n(i.unit_price_bdt, 0)}</td><td data-l="Type">${esc(i.category)}</td></tr>`).join("")}
    </tbody></table></div>
    ${canEdit ? `<form data-form="newitem" class="form-grid" style="margin-top:12px"><label>Item name<input name="name" required></label><label>Unit<input name="unit" required placeholder="pcs"></label>
      <label>Price (BDT)<input name="price" type="number" min="0" required></label><label>Type<select name="category"><option>material</option><option>labour</option><option>machinery</option></select></label>
      <label>&nbsp;<button class="pri" type="submit">Add item</button></label></form>` : ""}</div>
    <div class="card"><h2>Suppliers</h2><div class="scroll"><table class="stack"><thead><tr><th>ID</th><th>Name</th><th>Contact</th><th>Email</th><th>Phone</th></tr></thead><tbody>
    ${S.suppliers.map(s => `<tr><td data-l="ID">${esc(s.supplier_id)}</td><td data-l="Name">${esc(s.name)}</td><td data-l="Contact">${esc(s.contact_person)}</td><td data-l="Email">${esc(s.email)}</td><td data-l="Phone">${esc(s.phone)}</td></tr>`).join("")}
    </tbody></table></div>
    ${canEdit ? `<form data-form="newsupplier" class="form-grid" style="margin-top:12px"><label>Name<input name="name" required></label><label>Contact person<input name="contact" required></label>
      <label>Email<input name="email" type="email" required></label><label>Phone<input name="phone" required></label><label>&nbsp;<button class="pri" type="submit">Add supplier</button></label></form>` : ""}</div>`;
  },

  users() {
    if (!done("view_users")) { log("view_users"); save(); }
    return `<div class="card"><h2>Users</h2><div class="scroll"><table class="stack"><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Projects</th></tr></thead><tbody>
    ${S.users.map(u => `<tr><td data-l="Name">${esc(u.name)}</td><td data-l="Email">${esc(u.email)}</td><td data-l="Role">${esc(ROLE[u.role])}</td>
      <td data-l="Projects">${u.projects.map(p => esc(p.project_no)).join(", ")}</td></tr>`).join("")}</tbody></table></div>
    <p class="sub">Any of these emails can be used to sign in.</p></div>`;
  },

  requests() {
    if (!done("view_requests")) { log("view_requests"); save(); }
    const f = arg || "open";
    const list = S.requests.filter(q => f === "all" || (f === "open" ? !["received", "rejected", "delivered"].includes(q.status) : q.status === f)).slice().reverse();
    return `<div class="row" style="margin-bottom:12px">${["open", "submitted", "approved", "dispatched", "rejected", "all"].map(k => `<button class="sm ${k === f ? "pri" : ""}" data-act="filter" data-v="${k}">${k}</button>`).join("")}</div>
    <p class="sub">${list.length} request(s)</p>${list.slice(0, 40).map(q => reqCard(q)).join("")}${list.length > 40 ? `<p class="sub">Showing the latest 40.</p>` : ""}`;
  },
};

function decideForm(q) {
  return `<form data-form="decide" data-v="${q.request_id}" class="row" style="margin-top:10px">
    <input name="note" placeholder="Reason (needed to reject)" style="flex:1 1 220px">
    <button class="pri" type="submit" name="do" value="approve">Approve</button><button class="bad" type="submit" name="do" value="reject">Reject</button></form>`;
}

const HOME = {
  construction_engineer() {
    const mine = myProjects(), active = mine.filter(p => p.status !== "completed"), nos = mine.map(p => p.project_no);
    const open = S.requests.filter(q => q.type === "site" && nos.includes(q.project_no) && ["submitted", "approved", "dispatched"].includes(q.status));
    const toConfirm = open.filter(q => q.status === "dispatched").length;
    const today = active.filter(p => p.site_diary.some(d => d.date === S.asOf && d.by === me)).length;
    return kpis([[active.length, "active projects"], [`${today} / ${active.length}`, "diaries filled in today"], [open.length, "open material requests"], [toConfirm, "deliveries to confirm"]]) +
      `<div class="card"><h2>My active projects</h2>${projTable(active)}<div class="row" style="margin-top:10px"><button class="pri" data-act="go" data-v="diary">Fill in site diary</button><button data-act="go" data-v="request">Request materials</button></div></div>
      <h2>Open requests</h2>${open.map(q => reqCard(q)).join("") || `<p class="card sub">No open requests.</p>`}`;
  },
  project_engineer() {
    const mine = S.projects.filter(p => p.project_engineer === me), active = mine.filter(p => p.status !== "completed");
    const pend = pendingFor(me);
    const behind = active.filter(p => { const t = (new Date(S.asOf) - new Date(p.planned_start)) / (new Date(p.planned_end) - new Date(p.planned_start)) * 100; return projPct(p) < Math.min(100, Math.max(0, t)) - 10; });
    return kpis([[active.length, "active projects"], [pend.length, "requests waiting for you"], [behind.length, "projects behind schedule"], [mine.filter(p => p.status === "completed").length, "projects finished"]]) +
      (pend.length ? `<div class="card"><div class="row between"><h2>Waiting for your approval</h2><button class="pri" data-act="go" data-v="approvals">Go to approvals</button></div>
        ${pend.map(q => `<p><b>${esc(q.request_id)}</b> · ${esc(q.project_no)} · from ${esc(uname(q.requested_by))} · ${dfmt(q.created_on)}</p>`).join("")}</div>` : "") +
      `<div class="card"><h2>My projects</h2>${projTable(mine)}</div>`;
  },
  warehouse() {
    const low = S.warehouse.stock.filter(s => s.system_balance < s.min_level);
    const q1 = S.requests.filter(q => q.type === "site" && q.status === "approved");
    const inc = S.requests.filter(q => q.type === "restock" && q.status === "dispatched").length + S.requests.filter(q => ["return", "transfer"].includes(q.type) && q.status === "pinged").length;
    const lastSt = S.warehouse.stock_takes.at(-1);
    return kpis([[q1.length, "approved requests to dispatch"], [low.length, "items below minimum"], [inc, "incoming restocks and pings"], [lastSt ? dfmt(lastSt.date) : "-", "last stock take"]]) +
      `<div class="card"><h2>Stock at ${esc(WAREHOUSE)}</h2><div class="scroll"><table class="stack"><thead><tr><th>Item</th><th>Balance against minimum</th><th></th></tr></thead><tbody>
      ${S.warehouse.stock.map(s => { const r = s.system_balance / (s.min_level * 3) * 100; return `<tr><td data-l="Item">${esc(item(s.item_id).name)}</td>
        <td data-l="Balance"><div class="row"><div class="bar" style="width:160px"><span style="width:${Math.min(100, r)}%;${s.system_balance < s.min_level ? "background:var(--bad)" : ""}"></span></div>
        <span class="num">${esc(qtyu(s.system_balance, s.unit))} / min ${n(s.min_level)}</span></div></td><td>${s.system_balance < s.min_level ? chip("below minimum", "bad") : ""}</td></tr>`; }).join("")}
      </tbody></table></div><div class="row" style="margin-top:10px"><button class="pri" data-act="go" data-v="dispatch">Dispatch queue</button><button data-act="go" data-v="stock">Restock</button><button data-act="go" data-v="stocktake">Stock take</button></div></div>`;
  },
  supply_chain() {
    const sub = S.requests.filter(q => q.type === "restock" && q.status === "submitted").length;
    const appr = S.requests.filter(q => q.type === "restock" && q.status === "approved").length;
    let expiring = 0, expired = 0;
    S.pos.forEach(po => po.items.forEach(i => { const b = poBalance(po, i.item_id), d = (new Date(po.expiry_date) - new Date(S.asOf)) / 864e5; if (b > 0 && d < 0) expired++; else if (b > 0 && d <= 30) expiring++; }));
    return kpis([[sub, "restock requests to approve"], [appr, "approved, waiting for dispatch"], [expiring, "PO lines expiring within 30 days"], [expired, "expired PO lines with unused balance"]]) +
      `<div class="card"><h2>Open purchase order balance by item</h2><div class="scroll"><table class="stack"><thead><tr><th>Item</th><th>Open PO balance</th><th>Warehouse stock</th></tr></thead><tbody>
      ${materials().map(it => `<tr><td data-l="Item">${esc(it.name)}</td><td data-l="PO balance" class="num">${esc(qtyu(S.pos.filter(poOpen).reduce((s, po) => s + Math.max(0, poBalance(po, it.item_id)), 0), it.unit))}</td>
        <td data-l="Warehouse" class="num">${esc(qtyu(whStock(it.item_id), it.unit))}</td></tr>`).join("")}</tbody></table></div>
      <div class="row" style="margin-top:10px"><button class="pri" data-act="go" data-v="restock">Restock requests</button><button data-act="go" data-v="pos">Purchase orders</button></div></div>`;
  },
  admin() {
    const active = S.projects.filter(p => p.status !== "completed");
    const pend = S.requests.filter(q => q.status === "submitted");
    const low = S.warehouse.stock.filter(s => s.system_balance < s.min_level).length;
    return kpis([[S.users.length, "users"], [`${active.length} / ${S.projects.length}`, "projects active"], [pend.length, "requests waiting for approval"], [low, "items below minimum"]]) +
      `<div class="card"><h2>Waiting for approval, by approver</h2>${pend.length ? Object.entries(pend.reduce((m, q) => (m[q.approver] = (m[q.approver] || 0) + 1, m), {})).map(([a, k]) => `<p>${esc(uname(a))} · ${k} request(s)</p>`).join("") : `<p class="sub">Nothing waiting.</p>`}
      <p class="sub">Each approver gets a phone notification per request, and a daily email when you press Next day while requests are still waiting.</p></div>
      <div class="card"><h2>All projects</h2>${projTable(S.projects)}</div>`;
  },
};

// ---------- actions ----------
function go(v, a = null) { view = v; arg = a; render(); window.scrollTo(0, 0); }
function ok(msg) { flash = [msg, ""]; save(); render(); window.scrollTo(0, 0); }
function err(msg) { flash = [msg, "err"]; render(); window.scrollTo(0, 0); }
const num = v => { const x = parseFloat(v); return isNaN(x) || x < 0 ? 0 : x; };

function nextDay() {
  S.asOf = nextWorkday(S.asOf);
  const waiting = {};
  S.requests.filter(q => q.status === "submitted" && q.created_on < S.asOf).forEach(q => (waiting[q.approver] = waiting[q.approver] || []).push(q.request_id));
  Object.entries(waiting).forEach(([a, ids]) => notify(a, "email", `Daily digest: you have ${ids.length} request(s) awaiting your response (${ids.join(", ")}).`));
  log("nextday");
  ok(`Moved to ${dfmt(S.asOf)}. ${Object.keys(waiting).length ? `Daily digest emails sent to ${Object.keys(waiting).map(uname).join(", ")}.` : "No requests are waiting, so no digest emails were sent."}`);
}

const ACTIONS = {
  go: el => go(el.dataset.v),
  open: el => { log("viewproject"); save(); go("project", el.dataset.v); },
  filter: el => go("requests", el.dataset.v),
  pick: el => { const f = document.getElementById("email"); f.value = el.dataset.v; f.focus(); },
  logout: () => { me = null; view = "home"; save(); render(); },
  reset: () => { resetDemo(); },
  nextday: nextDay,
  receive: el => {
    const q = req(el.dataset.v); q.status = "received"; q.received_on = S.asOf; hist(q, "received");
    const p = proj(q.project_no); log("receive"); ok(`${q.request_id} confirmed. The items now count as on site for ${p.project_no}.`);
  },
  receive_wh: el => {
    const q = req(el.dataset.v); q.status = "received"; q.received_on = S.asOf; hist(q, "received");
    Object.entries(dispatched(q)).forEach(([k, v]) => { const s = S.warehouse.stock.find(x => x.item_id === k); if (s) s.system_balance = +(s.system_balance + v).toFixed(2); });
    log("receive_wh"); ok(`${q.request_id} received into stock.`);
  },
  deliver: el => {
    const q = req(el.dataset.v); q.status = "delivered"; hist(q, "delivered");
    if (q.type === "return") q.lines.forEach(l => { const s = S.warehouse.stock.find(x => x.item_id === l.item_id); if (s) s.system_balance = +(s.system_balance + l.qty_requested).toFixed(2); });
    if (q.type === "transfer") notify(proj(q.to_project_no).site_engineers[0], "ping", `${q.request_id}: items from ${q.project_no} delivered to ${q.to_project_no}.`);
    log("receive_wh"); ok(`${q.request_id} delivered ${q.type === "return" ? "back to the warehouse" : "to " + q.to_project_no}.`);
  },
};

const FORMS = {
  login: fd => {
    const e = String(fd.get("email")).trim().toLowerCase();
    if (!S.users.some(u => u.email === e)) return err(`No user with the email ${e}. Pick one of the demo accounts below.`);
    me = e; view = "home"; flash = [`Signed in as ${user(e).name}, ${ROLE[user(e).role]}.`, ""]; save(); render();
  },
  decide: (fd, f, sub) => {
    const q = req(f.dataset.v), note = String(fd.get("note") || "").trim(), approve = sub?.value !== "reject";
    if (!approve && !note) return err("Add a reason before rejecting.");
    if (approve) { q.status = "approved"; hist(q, "approved", note || undefined); }
    else { q.status = "rejected"; hist(q, "rejected", note); }
    notify(q.requested_by, "phone", `${q.request_id} was ${approve ? "approved" : "rejected"} by ${uname(me)}${note ? ": " + note : ""}.`);
    log("decide");
    ok(approve ? `${q.request_id} approved. It now waits for ${q.type === "site" ? "the warehouse to dispatch" : "dispatch from purchase orders"}.` : `${q.request_id} rejected. The requester has to start a new request.`);
  },
  diary: (fd, f) => {
    const p = proj(f.dataset.p), ss = siteStock(p.project_no);
    const progress = p.activities.map(a => ({activity_id: a.activity_id, activity: a.activity, unit: a.unit, qty_done: num(fd.get("act_" + a.activity_id))})).filter(g => g.qty_done > 0);
    const consumed = [...new Set(p.boq.map(b => b.item_id))].map(id => ({item_id: id, unit: item(id).unit, qty: num(fd.get("use_" + id))})).filter(c => c.qty > 0);
    if (!progress.length && !consumed.length) return err("Enter at least one quantity done or used.");
    const over = consumed.filter(c => item(c.item_id).category === "material" && c.qty > (ss[c.item_id] || 0) + 1e-9);
    if (over.length) return err(`Not enough on site: ${over.map(c => `${item(c.item_id).name} (${n(ss[c.item_id] || 0)} available)`).join(", ")}. Request materials first.`);
    const before = projPct(p), id = nextId("DIA");
    const photos = [...(f.querySelector("[name=photos]").files || [])].map(x => x.name);
    p.site_diary.push({diary_id: id, date: S.asOf, by: me, progress, consumed, photos, note: String(fd.get("note"))});
    if (p.status === "planned") p.status = "in_progress";
    const d = actDone(p);
    if (p.activities.every(a => (d[a.activity_id] || 0) >= a.planned_qty - 0.1)) { p.status = "completed"; p.completed_on = S.asOf; }
    log("diary");
    ok(`Diary ${id} saved. ${p.project_no} moved from ${n(before)}% to ${n(projPct(p))}% complete.`);
  },
  request: (fd, f) => {
    const p = proj(f.dataset.p), lines = {};
    p.boq.forEach(b => { const v = num(fd.get("q_" + b.item_id)); if (v > 0) lines[b.item_id] = v; });
    if (!Object.keys(lines).length) return err("Enter a quantity for at least one item.");
    const q = makeRequest("site", p.project_no, lines, p.project_engineer);
    log("request"); ok(`${q.request_id} submitted. ${uname(p.project_engineer)} got a phone notification to approve it.`);
  },
  release: (fd, f) => {
    const p = proj(f.dataset.p), ss = siteStock(p.project_no), to = String(fd.get("to") || ""), lines = [];
    for (const [id, v] of Object.entries(ss)) { const x = num(fd.get("r_" + id)); if (x > v + 1e-9) return err(`Only ${n(v)} of ${item(id).name} on site.`); if (x > 0) lines.push({item_id: id, unit: item(id).unit, qty_requested: x}); }
    if (!lines.length) return err("Enter a quantity for at least one item.");
    const q = {request_id: nextId("REQ"), type: to ? "transfer" : "return", project_no: p.project_no, to_project_no: to || null, requested_by: me, approver: null,
      created_on: S.asOf, follows_request: null, status: "pinged", lines, dispatches: [], received_on: null,
      history: [{status: "released", date: S.asOf, by: me}, {status: "pinged", date: S.asOf, by: "system", note: "Warehouse notified to arrange delivery"}]};
    S.requests.push(q);
    S.users.filter(u => u.role === "warehouse").forEach(u => notify(u.email, "ping", `${q.request_id}: ${p.project_no} released items ${to ? "for " + to : "back to the warehouse"}. Please arrange delivery.`));
    log("release"); ok(`${q.request_id} sent. The warehouse got a ping to arrange delivery.`);
  },
  dispatch: (fd, f) => {
    const q = req(f.dataset.v), rem = remaining(q), given = {};
    for (const [id, v] of Object.entries(rem)) {
      const x = Math.min(num(fd.get("s_" + id)), v);
      if (x > whStock(id) + 1e-9) return err(`Only ${n(whStock(id))} of ${item(id).name} in stock.`);
      if (x > 0) given[id] = x;
    }
    if (!Object.keys(given).length) return err("Enter a quantity to send.");
    Object.entries(given).forEach(([k, v]) => { const s = S.warehouse.stock.find(x => x.item_id === k); s.system_balance = +(s.system_balance - v).toFixed(2); });
    q.dispatches.push({date: S.asOf, by: me, source: WAREHOUSE, lines: Object.entries(given).map(([item_id, qty]) => ({item_id, qty}))});
    const fu = finishDispatch(q, given, rem);
    notify(q.requested_by, "phone", `${q.request_id} is on its way to ${q.project_no}. Confirm when it arrives.`);
    const low = S.warehouse.stock.filter(s => given[s.item_id] && s.system_balance < s.min_level).map(s => item(s.item_id).name);
    log("dispatch");
    ok(`${q.request_id} dispatched.${fu ? ` Partial: ${fu.request_id} was created automatically for the balance.` : ""}${low.length ? ` Now below minimum: ${low.join(", ")}. Raise a restock from the Stock page.` : ""}`);
  },
  stock: (fd, f, sub) => {
    if (sub?.value === "mins") {
      S.warehouse.stock.forEach(s => { const v = fd.get("min_" + s.item_id); if (v !== null && v !== "") s.min_level = num(v); });
      return ok("Minimum levels saved.");
    }
    const lines = {};
    S.warehouse.stock.forEach(s => { if (fd.get("rs_" + s.item_id)) { const v = num(fd.get("rq_" + s.item_id)); if (v > 0) lines[s.item_id] = v; } });
    if (!Object.keys(lines).length) return err("Tick at least one item with a quantity.");
    const approver = S.users.find(u => u.role === "supply_chain").email;
    const q = makeRequest("restock", null, lines, approver);
    log("restock"); ok(`${q.request_id} sent to supply chain. ${uname(approver)} got a phone notification.`);
  },
  stocktake: fd => {
    const lines = S.warehouse.stock.map(s => ({item_id: s.item_id, unit: s.unit, system_qty: s.system_balance, counted_qty: num(fd.get("c_" + s.item_id))}));
    const t = {stock_take_id: nextId("ST"), date: S.asOf, counted_by: me, lines};
    S.warehouse.stock_takes.push(t);
    lines.forEach(l => { S.warehouse.stock.find(s => s.item_id === l.item_id).system_balance = l.counted_qty; });
    const diffs = lines.filter(l => l.counted_qty !== l.system_qty);
    log("stocktake"); ok(`${t.stock_take_id} recorded with ${diffs.length} difference(s). Balances now match the count.`);
  },
  podispatch: (fd, f) => {
    const q = req(f.dataset.v), rem = remaining(q), given = {}, perPo = {};
    for (const [id, v] of Object.entries(rem)) {
      let want = Math.min(num(fd.get("s_" + id)), v);
      const pos = S.pos.filter(po => poOpen(po) && poBalance(po, id) > 0).sort((a, b) => a.expiry_date.localeCompare(b.expiry_date));
      const avail = pos.reduce((s, po) => s + poBalance(po, id), 0);
      if (want > avail + 1e-9) return err(`Only ${n(avail)} of ${item(id).name} left on open purchase orders. Add a purchase order first.`);
      for (const po of pos) { if (want <= 0) break; const take = Math.min(want, poBalance(po, id)); (perPo[po.po_no] = perPo[po.po_no] || {})[id] = take; given[id] = (given[id] || 0) + take; want -= take; }
    }
    if (!Object.keys(given).length) return err("Enter a quantity to send.");
    Object.entries(perPo).forEach(([po_no, lines]) => {
      const L = Object.entries(lines).map(([item_id, qty]) => ({item_id, qty: +qty.toFixed(2)}));
      q.dispatches.push({date: S.asOf, by: me, source: po_no, lines: L});
      S.pos.find(p => p.po_no === po_no).dispatches.push({dispatch_date: S.asOf, request_id: q.request_id, to: WAREHOUSE, lines: L});
    });
    const fu = finishDispatch(q, given, rem);
    S.users.filter(u => u.role === "warehouse").forEach(u => notify(u.email, "ping", `${q.request_id}: restock dispatched from ${Object.keys(perPo).join(", ")}. Receive it when it arrives.`));
    log("po_dispatch"); ok(`${q.request_id} dispatched from ${Object.keys(perPo).join(", ")}.${fu ? ` ${fu.request_id} created for the balance.` : ""}`);
  },
  newpo: fd => {
    const items = [0, 1, 2, 3].map(k => ({item_id: String(fd.get("i_" + k) || ""), qty: num(fd.get("q_" + k))})).filter(x => x.item_id && x.qty > 0).map(x => ({...x, unit: item(x.item_id).unit}));
    if (!items.length) return err("Add at least one item with a quantity.");
    const po = {po_no: nextId("PO"), supplier_id: String(fd.get("supplier")), date: S.asOf, expiry_date: String(fd.get("expiry")), budget_code: String(fd.get("budget_code")), items, dispatches: []};
    S.pos.push(po); log("newpo"); ok(`${po.po_no} created with ${items.length} item(s).`);
  },
  newitem: fd => {
    const name = String(fd.get("name")).trim(), norm = s => s.toLowerCase().replace(/[^a-z0-9]/g, "");
    const dup = S.items.find(i => norm(i.name) === norm(name));
    if (dup) return err(`Looks like a duplicate of ${dup.item_id} (${dup.name}).`);
    const ids = S.items.filter(i => i.item_id.startsWith("IT-")).map(i => parseInt(i.item_id.slice(3), 10));
    const it = {item_id: `IT-${String(Math.max(...ids) + 1).padStart(3, "0")}`, name, unit: String(fd.get("unit")).trim(), unit_price_bdt: num(fd.get("price")), category: String(fd.get("category"))};
    S.items.push(it); ok(`${it.item_id} ${it.name} added to the item list.`);
  },
  newsupplier: fd => {
    const ids = S.suppliers.map(s => parseInt(s.supplier_id.slice(4), 10));
    const s = {supplier_id: `SUP-${String(Math.max(...ids) + 1).padStart(2, "0")}`, name: String(fd.get("name")), email: String(fd.get("email")), phone: String(fd.get("phone")), contact_person: String(fd.get("contact"))};
    S.suppliers.push(s); ok(`${s.supplier_id} ${s.name} added.`);
  },
  newproject: fd => {
    const acts = [0, 1, 2, 3, 4].map(i => ({name: String(fd.get("a_name_" + i) || "").trim(), unit: String(fd.get("a_unit_" + i) || "").trim(), qty: num(fd.get("a_qty_" + i)), w: num(fd.get("a_w_" + i))})).filter(a => a.name);
    if (!acts.length) return err("Add at least one activity.");
    if (acts.some(a => !a.unit || a.qty <= 0)) return err("Every activity needs a unit and a planned quantity.");
    const total = acts.reduce((s, a) => s + a.w, 0);
    if (Math.abs(total - 100) > 0.01) return err(`Activity weights add up to ${n(total)}%. They must add up to 100%.`);
    const boq = {};
    [0, 1, 2, 3, 4, 5].forEach(i => { const id = String(fd.get("b_item_" + i) || ""), q = num(fd.get("b_qty_" + i)); if (id && q > 0) boq[id] = (boq[id] || 0) + q; });
    if (!Object.keys(boq).length) return err("Add at least one bill of quantities line.");
    const ses = fd.getAll("se").map(String);
    if (!ses.length) return err("Attach at least one site engineer.");
    const nums = S.projects.map(p => parseInt(p.project_no.split("-").pop(), 10));
    const no = `SMEP-P-${String(Math.max(...nums) + 1).padStart(3, "0")}`;
    const camp = String(fd.get("camp")), name = String(fd.get("name")).trim();
    S.projects.push({project_no: no, budget_code: String(fd.get("budget_code")), name: `${name}, Camp ${camp}`, description: String(fd.get("description") || ""), camp: +camp,
      files: [], project_engineer: me, site_engineers: ses, planned_start: String(fd.get("start")), planned_end: String(fd.get("end")), status: "planned", completed_on: null,
      activities: acts.map((a, i) => ({activity_id: `${no}-A${i + 1}`, activity: a.name, unit: a.unit, planned_qty: a.qty, weight_pct: a.w})),
      boq: Object.entries(boq).map(([item_id, qty]) => ({item_id, unit: item(item_id).unit, qty})), site_diary: []});
    user(me).projects.push({project_no: no, role_on_project: "project_engineer"});
    ses.forEach(e => { user(e).projects.push({project_no: no, role_on_project: "site_engineer"}); notify(e, "ping", `You were attached to ${no} ${name}.`); });
    log("newproject"); view = "project"; arg = no;
    ok(`${no} created. Planned cost ${bdt(Object.entries(boq).reduce((s, [k, v]) => s + v * item(k).unit_price_bdt, 0))}. Site engineers were notified.`);
  },
};

app.addEventListener("click", e => {
  const el = e.target.closest("[data-act]");
  if (!el || el.tagName === "SELECT") return;
  const fn = ACTIONS[el.dataset.act];
  if (fn) { e.preventDefault(); fn(el); }
});
app.addEventListener("change", e => {
  if (e.target.matches("select[data-act=pickproj]")) go(view, e.target.value);
});
app.addEventListener("submit", e => {
  e.preventDefault();
  const f = e.target, fn = FORMS[f.dataset.form];
  if (fn) fn(new FormData(f), f, e.submitter);
});

boot().catch(e => { app.innerHTML = `<p class="wrap" style="padding-top:40px">The demo data could not be loaded (${esc(e.message)}). If you opened this file directly, serve the docs folder instead: <code>python -m http.server -d docs</code>.</p>`; });
}
