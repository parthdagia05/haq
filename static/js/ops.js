const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const inr = (n) => "₹" + Number(n).toLocaleString("en-IN", { maximumFractionDigits: 2 });
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const LEVEL_COLOR = () => ({ panchayat: css("--panchayat"), state: css("--state"), centre: css("--centre"), bank: css("--bank") });
const STATUSES = [["registered", "Registered"], ["under_enquiry", "Under enquiry"], ["escalated", "Escalated"], ["fto_signed", "Payment order signed"], ["paid", "Paid with compensation"]];
const statusLabel = (s) => STATUSES.find((x) => x[0] === s)?.[1] || s;
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
const empty = (cols, text) => `<tr><td colspan="${cols}" class="note" style="text-align:center;padding:28px">${text}</td></tr>`;

let map = null, layer = null, lastMap = null;
let myPhones = []; try { myPhones = Object.values(JSON.parse(localStorage.getItem("haq_phones") || "{}")); } catch (_) {}
const isMine = (phone) => myPhones.includes(phone);
// Reset wipes everyone's demo data, so only offer it on the machine running the app.
if (!["localhost", "127.0.0.1"].includes(location.hostname)) $("#reset").remove();

// ---------- tabs with a sliding indicator ----------
function moveInd() {
  const on = document.querySelector(".tabs button.on"); if (!on) return;
  const ind = $("#ind"); ind.style.width = on.offsetWidth + "px"; ind.style.transform = `translateX(${on.offsetLeft}px)`;
}
// ---------- click-by-click guide (continues from the simulator) ----------
function guideOps() {
  const st = Guide.stage();
  if (st === "callback") return Guide.point($("#navCall"), "Step 8", "Status set. <b>Click here</b>, then call again as the worker.");
  if (st !== "ops") return Guide.clear();
  const on = document.querySelector(".tabs button.on")?.dataset.t;
  if (on !== "grievances") return Guide.point(document.querySelector('.tabs button[data-t="grievances"]'), "Step 5", "<b>Click Grievances</b> to see the complaint HAQ filed.");
  const row = document.querySelector("#gTable tr.mine") || document.querySelector("#gTable tr.click");
  if (row) Guide.point(row, "Step 6", "<b>Click your complaint</b> to act as the officer.");
}
$("#helpBtn").addEventListener("click", () => {
  Guide.restart();
  Guide.stage(document.querySelector("#gTable tr.mine") ? "ops" : null);
  if (!Guide.stage()) Guide.point($("#navCall"), "Step 1", "Start here: <b>click Call simulator</b> and make a call first.");
  else guideOps();
});

function tab(t) {
  document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("on", b.dataset.t === t));
  document.querySelectorAll(".pane").forEach((p) => p.classList.toggle("on", p.id === "p-" + t));
  moveInd();
  if (t === "map" && map) setTimeout(() => map.invalidateSize(), 60);
  setTimeout(guideOps, 80);
}
document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => { history.replaceState(null, "", "#" + b.dataset.t); tab(b.dataset.t); }));
window.addEventListener("resize", moveInd);
tab((location.hash || "#map").slice(1));
setTimeout(moveInd, 450);

// ---------- numbers ----------
function countTo(el, to) {
  const from = Number(el.dataset.v || 0); el.dataset.v = to;
  if (reduced || from === to) { el.textContent = Number(to).toLocaleString("en-IN"); return; }
  const t0 = performance.now(), dur = 900;
  const step = (t) => { const p = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - p, 3);
    el.textContent = Math.round(from + (to - from) * e).toLocaleString("en-IN"); if (p < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}

// ---------- map (Leaflet loads async so the page never waits on the CDN) ----------
function initMap() {
  try {
    map = L.map("map", { scrollWheelZoom: false }).setView([24.85, 79.75], 9);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 13, attribution: "© OpenStreetMap" }).addTo(map);
    layer = L.layerGroup().addTo(map);
    if (lastMap) drawMap(lastMap, true);
  } catch (e) { mapOffline(); }
}
function mapOffline() { $("#map").innerHTML = "<p class='note' style='padding:24px'>Map tiles need internet access. The block table works offline.</p>"; }

function drawMap(blocks, grow) {
  if (!layer) return;
  const C = LEVEL_COLOR();
  layer.clearLayers();
  blocks.forEach((b, i) => {
    const col = C[b.worst_level] || "#888", r = 8 + Math.sqrt(b.cases) * 2.2;
    const c = L.circleMarker([b.lat, b.lon], { radius: grow && !reduced ? 0.1 : r, color: col, fillColor: col, fillOpacity: .4, weight: 2 });
    c.bindPopup(`<b>${esc(b.block)} (${esc(b.block_hi)})</b><br>${b.cases} cases · median ${b.median_days_late} days late<br>` +
      Object.entries(b.levels).map(([k, v]) => `${k}: ${v}`).join(" · ") + (b.from_calls ? `<br><b>${b.from_calls} from HAQ calls</b>` : ""));
    c.bindTooltip(b.block, { permanent: true, direction: "top", offset: [0, -6] });
    c.addTo(layer);
    if (grow && !reduced) {
      const t0 = performance.now() + i * 90;
      const step = (t) => { const p = Math.max(0, Math.min(1, (t - t0) / 700)); c.setRadius(Math.max(.1, r * (1 - Math.pow(1 - p, 3)))); if (p < 1) requestAnimationFrame(step); };
      requestAnimationFrame(step);
    }
    if (b.from_calls) L.marker([b.lat, b.lon], { icon: L.divIcon({ className: "", html: '<div class="live-pin"></div>', iconSize: [14, 14] }), interactive: false }).addTo(layer);
  });
}

async function loadMap(d) {
  const blocks = d.blocks.sort((a, b) => b.cases - a.cases);
  countTo($("#tCases"), blocks.reduce((n, b) => n + b.cases, 0));
  countTo($("#tGriev"), d.grievances); countTo($("#tEsc"), d.escalations_open);
  const meds = blocks.map((b) => b.median_days_late).sort((a, b) => a - b);
  countTo($("#tDelay"), meds.length ? Math.round(meds[Math.floor(meds.length / 2)]) : 0);
  const first = !lastMap; lastMap = blocks; drawMap(blocks, first);
  const C = LEVEL_COLOR();
  $("#blockTable").innerHTML = "<tr><th>Block</th><th>Cases</th><th>Late</th><th>Stuck at</th></tr>" + blocks.map((b, i) => {
    const bar = Object.entries(b.levels).map(([k, v]) => `<span title="${k}: ${v}" data-w="${b.cases ? (v / b.cases) * 100 : 0}" style="background:${C[k]}"></span>`).join("");
    return `<tr style="--i:${i}"><td><b>${esc(b.block)}</b> ${b.from_calls ? `<span class="pill">+${b.from_calls} live</span>` : ""}<br><span class="note">${esc(b.block_hi)}</span></td><td>${b.cases}</td><td>${b.median_days_late}d</td><td><div class="bar">${bar}</div></td></tr>`;
  }).join("");
  setTimeout(() => document.querySelectorAll("#blockTable .bar span").forEach((s) => (s.style.width = s.dataset.w + "%")), first ? 120 : 0);
}

function loadGrievances(g) {
  $("#gTable").innerHTML = "<tr><th>Ref</th><th>Worker</th><th>Block</th><th>Owed + comp.</th><th>Stuck</th><th>Sent to</th><th>Status</th></tr>" +
    (g.length ? g.map((r, i) => `<tr class="click${isMine(r.phone) ? " mine" : ""}" style="--i:${i}" data-ref="${esc(r.ref)}"><td><b>${esc(r.ref)}</b>${isMine(r.phone) ? ' <span class="pill" style="border-color:var(--accent);color:var(--accent)">Yours</span>' : ""}<br><span class="note">${esc(r.channel_ref)}</span></td><td>${esc(r.name_en)}<br><span class="note">${esc(r.jobcard)}</span></td><td>${esc(r.block_en)}</td><td>${inr(r.wages_owed)} + ${inr(r.compensation)}<br><span class="note">${r.days_late} days late</span></td><td><span class="level ${r.stage_level}">${r.stage_level}</span></td><td style="max-width:240px">${esc(r.authority)}<br><span class="note">${esc(r.channel)}</span></td><td><span class="pill">${esc(statusLabel(r.status))}</span></td></tr>`).join("")
      : empty(7, "No grievances yet. Make a call from the simulator."));
  document.querySelectorAll("#gTable tr.click").forEach((tr) => tr.addEventListener("click", () => openG(tr.dataset.ref)));
  guideOps();
}

async function openG(ref) {
  const g = await (await fetch("/api/grievances/" + encodeURIComponent(ref))).json();
  $("#dlgBody").innerHTML = `<div class="card-h"><h3>${esc(g.ref)}</h3><span class="pill">${esc(statusLabel(g.status))}</span></div>
    <p class="note" style="margin-top:0">Set the officer's response. The worker hears it on their next missed call.</p>
    ${Guide.stage() === "ops" && !Guide.off() ? `<div class="dlg-hint"><span class="guide-step">Step 7</span><span>Pick a new status. Try <b>Payment order signed</b>.</span></div>` : ""}
    <div style="display:flex;flex-wrap:wrap;gap:8px">${STATUSES.map(([k, l]) => `<button class="btn ${k === g.status ? "primary" : ""}${k === "fto_signed" && Guide.stage() === "ops" && !Guide.off() ? " guide-spot" : ""}" data-s="${k}">${l}</button>`).join("")}</div>
    <details style="margin-top:12px"><summary>Drafted complaint</summary><div class="draft">${esc(g.draft)}</div></details>`;
  $("#dlgBody").querySelectorAll("button[data-s]").forEach((b) => b.addEventListener("click", async () => {
    await fetch(`/api/grievances/${encodeURIComponent(ref)}/status`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: b.dataset.s }) });
    $("#dlg").close(); refresh();
    if (isMine(g.phone) || Guide.stage() === "ops") { Guide.stage("callback"); setTimeout(guideOps, 300); }
  }));
  Guide.clear();
  $("#dlg").showModal();
}

function loadEsc(e) {
  $("#eTable").innerHTML = "<tr><th>When</th><th>Phone</th><th>Reason</th><th>Recording</th><th>What the caller said</th><th></th></tr>" +
    (e.length ? e.map((r, i) => {
      const t = JSON.parse(r.transcript || "[]").filter((m) => m.who === "caller").map((m) => esc(m.hi)).join("<br>");
      return `<tr style="--i:${i}"><td>${esc(r.created_at.replace("T", " "))}</td><td>${esc(r.phone)}</td><td><span class="pill">${esc(r.reason)}</span></td><td>${r.recording ? `<audio controls preload="none" src="/api/recordings/${esc(r.recording)}"></audio>` : "None"}</td><td class="hi-text">${t || "None"}</td><td>${r.status === "open" ? `<button class="btn primary" data-id="${r.id}">Mark called back</button>` : "✓ Called back"}</td></tr>`;
    }).join("") : empty(6, "Nothing in the queue."));
  document.querySelectorAll("#eTable button[data-id]").forEach((b) => b.addEventListener("click", async () => { await fetch(`/api/escalations/${b.dataset.id}/resolve`, { method: "POST" }); refresh(); }));
}

function loadSms(s) {
  $("#sTable").innerHTML = "<tr><th>When</th><th>To</th><th>Message</th></tr>" + (s.length ? s.map((r, i) => `<tr style="--i:${i}"><td>${esc(r.created_at.replace("T", " "))}</td><td>${esc(r.phone)}</td><td class="hi-text">${esc(r.body)}</td></tr>`).join("") : empty(3, "No SMS yet."));
}

$("#reset")?.addEventListener("click", async () => {
  if (confirm("Clear all grievances, callbacks, SMS and call-generated map points?")) { await fetch("/api/demo/reset", { method: "POST" }); refresh(); }
});

$("#dlg").addEventListener("close", () => setTimeout(guideOps, 200));

// Re-render a table only when its data changed, so rows don't re-animate on every poll.
const sig = {};
async function sync(key, url, fn) {
  try {
    const txt = await (await fetch(url)).text();
    if (sig[key] === txt) return; sig[key] = txt; await fn(JSON.parse(txt));
  } catch (_) { /* server briefly unavailable; try again next poll */ }
}
function refresh() {
  sync("map", "/api/map", loadMap);
  sync("g", "/api/grievances", loadGrievances);
  if (![...document.querySelectorAll("#eTable audio")].some((a) => !a.paused)) sync("e", "/api/escalations", loadEsc);
  sync("s", "/api/sms", loadSms);
}
refresh();
setInterval(() => { if (!$("#dlg").open) refresh(); }, 6000);
