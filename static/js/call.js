// HAQ call simulator: a feature phone in the browser driving the real dialog engine.
const $ = (s) => document.querySelector(s);
const S = { turn: 0, cfg: null, sid: null, expect: "speech", inCall: false, phase: "idle", keyBuf: "", t0: 0,
            cancelSpeak: null, cancelListen: null, turnSent: false, sections: {} };
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const STEPS = ["Describe", "Identify", "Confirm", "Lookup", "File", "SMS"];
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const inr = (n, dp) => "₹" + Number(n).toLocaleString("en-IN", { minimumFractionDigits: dp ?? (n % 1 ? 2 : 0), maximumFractionDigits: 2 });
function next(html) { const n = $("#next"); n.innerHTML = html; n.classList.remove("pulse"); void n.offsetWidth; n.classList.add("pulse"); }
function callLabel(t) { $("#callLabel").textContent = t; }
// Every browser gets its own test phone number, so judges testing at the same time never
// see each other's calls, and "call again" follows up on *your* complaint.
function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (_) { return null; } }
function freshPhone() { return "9" + String(Math.floor(1e8 + Math.random() * 9e8)); }
// One test number per test case: switching cases always starts a fresh first call,
// calling again on the same case gives the follow-up.
function phones() { try { return JSON.parse(store("haq_phones") || "{}"); } catch (_) { return {}; } }
function phoneFor(caseId, fresh = false) {
  const m = phones(); if (fresh || !m[caseId]) { m[caseId] = freshPhone(); store("haq_phones", JSON.stringify(m)); }
  return m[caseId];
}
function showPhone() { $("#myNum").textContent = S.phone.replace(/(\d{5})(\d{5})/, "$1 $2"); }
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

// ---------- boot ----------
(async function boot() {
  S.cfg = await (await fetch("/api/config")).json();
  showPhone();
  const keyed = S.cfg.stt === "sarvam";
  $("#mode").className = "chip ok";
  $("#mode").innerHTML = `<span class="dot"></span>${keyed ? "Sarvam voice" : SR ? "Free mode · browser voice" : "Use Chrome for voice"}`;
  $("#steps").innerHTML = STEPS.map((s) => `<li><span class="dot"></span>${s}</li>`).join("");
  $("#btnHang").disabled = true;
  idle(); emptyStates();
  const tick = () => { $("#clock").textContent = new Date().toTimeString().slice(0, 5); }; tick(); setInterval(tick, 1000);
  if ("speechSynthesis" in window) speechSynthesis.getVoices();
})();

// ---------- views ----------
const body = () => $("#screenBody");
function view(html) { body().innerHTML = `<div class="view">${html}</div>`; }
function idle() {
  view(`<div class="center-view"><div class="big">HAQ</div><div class="num">1800 XXX 4242</div><div class="hint">Give a missed call.<br>HAQ calls you back for free.</div></div>`);
}
function emptyStates() {
  $("#transcript").innerHTML = `<div class="empty"><div class="glyph">📞</div><div>Press the green button to give HAQ a missed call, then speak in Hindi or Bundeli.</div></div>`;
  $("#detail").innerHTML = `<div class="empty" style="margin-top:60px"><div class="glyph">🔎</div><div>The lookup, the wage and compensation maths, and the filed grievance appear here.</div></div>`;
  $("#foundTag").textContent = "Waiting for a call";
}
function caption(text, you = false) {
  body().insertAdjacentHTML("beforeend", `<p class="caption ${you ? "you" : ""}">${esc(text)}</p>`);
  body().scrollTop = 1e6;
}
function timer() {
  const s = Math.floor((Date.now() - S.t0) / 1000);
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}
setInterval(() => { const t = document.querySelector(".callstate .t"); if (t && S.inCall) t.textContent = timer(); }, 500);

// voice bar: "speaking" animates on its own; "listening" follows the real microphone level
const bars = () => document.querySelectorAll("#voice .bars i");
function voice(state, label = "", sub = "") {
  const v = $("#voice");
  v.classList.toggle("on", !!state); v.classList.toggle("speaking", state === "speaking"); v.classList.toggle("listening", state === "listening");
  $("#vlabel").innerHTML = `${esc(label)}${sub ? `<small>${esc(sub)}</small>` : ""}`;
  if (state !== "listening") bars().forEach((b) => b.style.removeProperty("--lvl"));
}
const SHAPE = [.55, .8, 1, .9, 1, .75, .5];
function level(rms) {
  const l = Math.min(1, rms * 14);
  bars().forEach((b, i) => b.style.setProperty("--lvl", Math.max(.12, l * SHAPE[i] * (0.75 + Math.random() * .5)).toFixed(2)));
}

function setStep(i) {
  document.querySelectorAll("#steps li").forEach((li, k) => { li.className = k < i ? "done" : k === i ? "now" : ""; });
  $("#fill").style.width = `${Math.max(0, Math.min(1, i / (STEPS.length - 1))) * 100}%`;
}
function clearEmpty(el) { const e = el.querySelector(".empty"); if (e) e.remove(); }
function sys(text, warn = false) { clearEmpty($("#transcript")); $("#transcript").insertAdjacentHTML("beforeend", `<div class="sys ${warn ? "warn" : ""}">${esc(text)}</div>`); scrollT(); }
function scrollT() { const t = $("#transcript"); t.scrollTop = t.scrollHeight; }
function addMsg(who, hi, en, meta) {
  clearEmpty($("#transcript")); typing(false);
  $("#transcript").insertAdjacentHTML("beforeend",
    `<div class="msg ${who}"><div class="hi">${esc(hi)}</div>${en ? `<div class="en">${esc(en)}</div>` : ""}${meta ? `<div class="meta">${esc(meta)}</div>` : ""}</div>`);
  scrollT();
}
function typing(on) {
  const t = $("#typing"); if (t) t.remove();
  if (on) { $("#transcript").insertAdjacentHTML("beforeend", `<div class="msg haq typing" id="typing"><i></i><i></i><i></i></div>`); scrollT(); }
}
$("#showEn").addEventListener("change", (e) => $("#transcript").classList.toggle("hide-en", !e.target.checked));

// ---------- audio: ring tones + speech ----------
let actx;
function tone(freqs, ms, gain = 0.06) {
  actx = actx || new (window.AudioContext || window.webkitAudioContext)();
  const g = actx.createGain(); g.gain.value = gain; g.connect(actx.destination);
  const os = freqs.map((f) => { const o = actx.createOscillator(); o.frequency.value = f; o.connect(g); o.start(); return o; });
  setTimeout(() => os.forEach((o) => o.stop()), ms);
}
let ringTimer;
function ring(on) {
  clearInterval(ringTimer);
  $("#stage").classList.toggle("ringing", on);
  if (on) { const r = () => { tone([400, 450], 400); setTimeout(() => tone([400, 450], 400), 600); }; r(); ringTimer = setInterval(r, 2200); }
}
function pickVoice() {
  const vs = speechSynthesis.getVoices();
  return vs.find((v) => v.lang === "hi-IN" && /google/i.test(v.name)) || vs.find((v) => v.lang && v.lang.startsWith("hi")) || null;
}
function speakLine(line) {
  return new Promise(async (resolve) => {
    let done = false; const fin = () => { if (!done) { done = true; S.cancelSpeak = null; resolve(); } };
    caption(line.hi); next("HAQ is speaking"); voice("speaking", "HAQ is speaking", line.slow ? "धीरे बोल रहा है" : "");
    if (S.cfg.tts === "sarvam") {
      try {
        const r = await fetch("/api/tts?text=" + encodeURIComponent(line.hi));
        if (r.status === 200) {
          const a = $("#player"); a.src = URL.createObjectURL(await r.blob());
          a.onended = fin; a.onerror = fin; S.cancelSpeak = () => { a.pause(); fin(); };
          a.onloadedmetadata = () => setTimeout(fin, (isFinite(a.duration) ? a.duration * 1000 : 8000) + 1500);
          setTimeout(fin, 4000 + line.hi.length * 180); // never let a stalled player freeze the call
          await a.play(); return;
        }
      } catch (_) { /* fall back to the browser voice */ }
    }
    if (!("speechSynthesis" in window)) { setTimeout(fin, 1200); return; }
    const u = new SpeechSynthesisUtterance(line.hi);
    u.lang = "hi-IN"; const v = pickVoice(); if (v) u.voice = v;
    u.rate = line.slow ? 0.78 : 0.92; u.onend = fin; u.onerror = fin;
    S.cancelSpeak = () => { speechSynthesis.cancel(); fin(); };
    speechSynthesis.speak(u);
    setTimeout(fin, 2500 + line.hi.length * 140); // safety net: some browsers never fire onend
  });
}

$("#newNum").addEventListener("click", () => {
  if (S.inCall) return;
  S.phone = phoneFor(S.caseId, true); S.returning = false; showPhone();
  emptyStates(); idle(); setStep(-1); next("New number. HAQ will treat you as a first-time caller");
  Guide.restart(); guideIdle();
});

// ---------- click-by-click guide ----------
const SAY_TIP = {
  PROBLEM: () => `Playing <b>${esc(currentCase().title)}</b>. Say this in Hindi, or <b>click it</b>.`,
  CONFIRM_ID: () => "HAQ read the record back. <b>Click yes</b> to confirm.",
  CONFIRM_JC: () => "HAQ read the number back digit by digit. <b>Click yes</b>.",
  OFFER: () => "See what's owed on the right. Now <b>click this</b> so HAQ files the complaint.",
};
function guideIdle() {
  const st = Guide.stage();
  if (st === "callback") Guide.point($("#btnCall"), "Step 9", "<b>Click Call</b> again: HAQ will read out the status you just set.");
  else if (st === "ops") Guide.point($("#navOps"), "Step 4", "Complaint filed! <b>Click here</b> to play the officer and update it.");
  else Guide.point($("#btnCall"), "Step 1", `Test case <b>${esc(currentCase().title)}</b> is selected (change it on the right). <b>Click Call</b> to give HAQ a missed call.`);
}
$("#helpBtn").addEventListener("click", () => { Guide.restart(); S.inCall ? guideSay() : S.phase === "ringing" ? guideRing() : guideIdle(); });
function guideRing() { Guide.point($("#btnCall"), "Step 2", "HAQ is calling you back. <b>Click Answer.</b>"); }
function guideSay() {
  if ($("#suggest").hidden) return Guide.clear();
  Guide.point($("#suggestList .say") || $("#suggest"), "Step 3", (SAY_TIP[S.state] || (() => "Say it in Hindi, or <b>click it</b>."))());
}
setTimeout(() => { if (!S.inCall) guideIdle(); }, 600);

// ---------- call lifecycle ----------
$("#btnCall").addEventListener("click", async () => {
  if (S.phase === "ringing") return answer();
  if (S.inCall || S.phase === "missed") return;
  S.phase = "missed"; Guide.clear(); renderCases();
  try { await Recorder.ensure(); } catch (e) { sys("Microphone blocked. You can still use the keypad or type.", true); }
  $("#transcript").innerHTML = ""; $("#detail").innerHTML = ""; S.sections = {}; setStep(-1); S.returning = false; S.state = null;
  $("#foundTag").textContent = "Listening";
  view(`<div class="center-view"><div class="eyebrow" style="color:inherit;opacity:.7">Calling</div><div class="who">HAQ</div><div class="num">1800 XXX 4242</div></div>`);
  sys(`Missed call from ${S.phone}. HAQ cuts it, so the caller pays nothing.`);
  next("Missed call sent. HAQ will call back.");
  tone([425], 900);
  setTimeout(() => {
    view(`<div class="center-view ring"><div class="icon">📞</div><div class="who">HAQ</div><div>is calling you back</div><div class="hint" style="margin-top:14px">Tap Answer</div></div>`);
    sys("HAQ calls back within seconds. The call is free for the worker.");
    S.phase = "ringing"; $("#btnCall").classList.add("ring"); ring(true);
    callLabel("Answer"); next("HAQ is calling. Tap <b>Answer</b>"); guideRing();
  }, 1400);
});

async function answer() {
  ring(false); $("#btnCall").classList.remove("ring"); $("#btnCall").disabled = true; $("#btnHang").disabled = false;
  S.phase = "call"; S.inCall = true; S.t0 = Date.now(); callLabel("Call"); next("On call. Listen, then speak"); Guide.clear();
  view(`<div class="callstate"><span class="live"></span>HAQ · <span class="t">00:00</span></div>`);
  typing(true);
  const r = await fetch("/api/call/start", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ phone: S.phone }) });
  handle(await r.json());
}

$("#btnHang").addEventListener("click", () => hangup("You hung up"));
function hangup(why) {
  S.inCall = false; S.phase = "idle"; ring(false); typing(false); $("#suggest").hidden = true;
  S.cancelSpeak && S.cancelSpeak(); S.cancelListen && S.cancelListen(); voice(null);
  $("#btnCall").disabled = false; $("#btnHang").disabled = true; $("#btnCall").classList.remove("ring");
  callLabel("Call"); next("Call ended. Tap <b>Call</b> to call again"); setTimeout(renderCases, 0);
  if (Guide.stage() !== "done") setTimeout(guideIdle, 700);
  const cs = body().querySelector(".callstate");
  if (cs) cs.innerHTML = `Call ended · <span>${timer()}</span>`;
  sys(why);
}

async function handle(r) {
  if (!S.inCall) return;
  const my = ++S.turn;
  S.turnSent = false;
  typing(false);
  S.sid = r.session; S.expect = r.expect; S.keyBuf = "";
  setStep(r.step);
  if (r.flags?.some((f) => f.startsWith("retry"))) sys("Not understood. Asking again with a keypad option.", true);
  for (const l of r.say) addMsg("haq", l.hi, l.en);
  if (r.card) renderCard(r.card);
  if (r.card?.type === "status") S.returning = true;
  S.state = r.state;
  if (!r.end) { suggest(r.state); guideSay(); } // reply options right away; tapping interrupts HAQ
  else Guide.clear();
  if (r.grievance) Guide.stage("ops");
  if (r.card?.type === "status" && Guide.stage() === "callback") { Guide.stage("done"); setTimeout(() => Guide.point($("#detail"), "Done", "That's the update you set as the officer, read back in Hindi. That's the full loop!"), 400); }
  if (r.grievance) renderGrievance(r.grievance);
  for (const f of r.flags || []) if (f.startsWith("escalated")) sys("Flagged for a human volunteer. Recording kept, no guessing.", true);
  for (const l of r.say) { if (!S.inCall || my !== S.turn) return; await speakLine(l); }
  if (my !== S.turn) return;
  voice(null);
  if (r.sms) showSms(r.sms);
  if (r.end) { $("#suggest").hidden = true; setStep(r.grievance ? STEPS.length : r.step); setTimeout(() => S.inCall && hangup("HAQ ended the call"), 600); return; }
  listen();
}

function showSms(text) {
  tone([880], 120); setTimeout(() => tone([1175], 160), 150);
  body().insertAdjacentHTML("beforeend", `<div class="sms"><b>✉ SMS FROM HAQ</b>${esc(text)}</div>`);
  body().scrollTop = 1e6;
  sys("Hindi SMS sent with the reference number, so anyone nearby can help.");
}

// Interrupt HAQ mid-sentence (tap or keypad), like talking over someone on a real call.
function bargeIn() { S.turn++; S.cancelSpeak && S.cancelSpeak(); S.cancelListen && S.cancelListen(); voice(null); }

// ---------- "say this, or tap it" ----------
// Works for anyone: speak the line, or tap it if you can't speak Hindi or have no mic.
// The selected test case decides which replies are suggested.
S.caseId = store("haq_case") || "sukhdev";
S.phone = phoneFor(S.caseId);
const currentCase = () => CASES.find((c) => c.id === S.caseId) || CASES[0];
function renderCases() {
  $("#caseList").innerHTML = CASES.map((c, i) => `<button class="case ${c.id === S.caseId ? "on" : ""}" role="radio" aria-checked="${c.id === S.caseId}" data-id="${c.id}" ${S.inCall || S.phase === "missed" || S.phase === "ringing" ? "disabled" : ""}><b>${i + 1}. ${esc(c.title)}</b><span>${esc(c.tag)}</span></button>`).join("");
  const c = currentCase();
  $("#caseDetail").innerHTML = `<dt>In database</dt><dd class="rec">${esc(c.record)}</dd><dt>Expect</dt><dd>${esc(c.expect)}</dd>`;
  $("#caseDetail").style.animation = "none"; void $("#caseDetail").offsetWidth; $("#caseDetail").style.animation = "";
  $("#caseList").querySelectorAll(".case").forEach((b) => b.addEventListener("click", () => {
    if (S.inCall) return;
    S.caseId = b.dataset.id; store("haq_case", S.caseId); S.phone = phoneFor(S.caseId); showPhone();
    S.returning = false; renderCases(); emptyStates(); idle(); setStep(-1);
    next(`Test case <b>${esc(currentCase().title)}</b>. Tap <b>Call</b>`);
  }));
}
renderCases();
function suggest(state) {
  let items = currentCase().say[state];
  if (state === "PROBLEM" && S.returning) items = [["नहीं, और कुछ नहीं", "No, nothing else"], ...items];
  if (!items || !S.inCall) { $("#suggest").hidden = true; return; }
  $("#suggestList").innerHTML = items.map(([hi, en]) => `<button class="say" data-t="${esc(hi)}"><span class="hi">“${esc(hi)}”</span><span class="en">${esc(en)}</span></button>`).join("");
  $("#suggestList").querySelectorAll(".say").forEach((b) => b.addEventListener("click", () => {
    if (!S.inCall || S.turnSent) return;
    bargeIn(); caption("🗣 " + b.dataset.t, true); sendTurn({ text: b.dataset.t, tapped: true });
  }));
  $("#suggest").hidden = false;
}

// ---------- listening ----------
const HINT = { yesno: "हाँ / नहीं बोलिए, या 1 / 2", digits: "नंबर बोलिए, या बटन और #", menu: "बोलिए, या 1 / 2 / 3 दबाइए", speech: "अपनी बोली में बोलिए" };
function listen() {
  if (!S.inCall) return;
  suggest(S.state);
  S.turnSent = false; S.keyBuf = "";
  voice("listening", "Listening", HINT[S.expect] || HINT.speech);
  next({ yesno: "Say <b>हाँ</b> or <b>नहीं</b>, or press <b>1</b> / <b>2</b>", digits: "Say the number, or type it and press <b>#</b>", menu: "Speak, or press <b>1</b>, <b>2</b> or <b>3</b>" }[S.expect] || "Your turn. Speak in Hindi");
  let finalText = "", conf = null;
  const recP = Recorder.record({ vad: S.cfg.stt === "sarvam", maxMs: 15000, onLevel: level }).catch(() => ({ blob: null }));
  if (S.cfg.stt === "sarvam") {
    S.cancelListen = () => { S.turnSent = true; Recorder.stop(); };
    recP.then(({ blob, spoke }) => { if (!S.turnSent) sendTurn({ blob: spoke ? blob : null }); });
    return;
  }
  if (!SR) { voice("listening", "No speech engine here", "Use the keypad or type below"); S.cancelListen = () => Recorder.stop(); return; }
  const rec = new SR(); rec.lang = "hi-IN"; rec.interimResults = true; rec.maxAlternatives = 1; rec.continuous = false;
  let interimEl = null;
  rec.onresult = (e) => {
    const res = e.results[e.results.length - 1];
    if (!interimEl) { body().insertAdjacentHTML("beforeend", `<p class="caption you"></p>`); interimEl = body().lastElementChild; }
    interimEl.textContent = "🗣 " + res[0].transcript; body().scrollTop = 1e6;
    if (res.isFinal) { finalText = res[0].transcript; conf = res[0].confidence; }
  };
  rec.onerror = (e) => { if (e.error === "not-allowed") sys("Microphone permission denied. Use the keypad or type.", true); };
  rec.onend = async () => {
    if (S.turnSent) return;
    Recorder.stop(); const { blob } = await recP;
    if (!S.turnSent) sendTurn({ text: finalText, confidence: conf, blob });
  };
  S.cancelListen = () => { S.turnSent = true; try { rec.abort(); } catch (_) {} Recorder.stop(); };
  try { rec.start(); } catch (_) {}
}

async function sendTurn({ text = "", dtmf = "", confidence = null, blob = null, tapped = false }) {
  if (!S.inCall || !S.sid) return;
  S.turnSent = true; S.cancelListen = null; voice(null); $("#suggest").hidden = true;
  const fd = new FormData();
  fd.append("text", text); fd.append("dtmf", dtmf);
  if (confidence > 0) fd.append("confidence", confidence);
  if (blob) fd.append("audio", blob, "turn.wav");
  if (S.cfg.stt !== "sarvam") fd.append("stt_mode", "browser");
  if (dtmf) { addMsg("caller", `⌨ ${dtmf}`, "Keypad (DTMF)"); caption(`⌨ ${dtmf}`, true); }
  else if (text) addMsg("caller", text, "", `${tapped ? "tapped suggestion" : SR && S.cfg.stt !== "sarvam" ? "browser speech" : "typed"}${confidence ? " · confidence " + Number(confidence).toFixed(2) : ""}`);
  typing(true);
  let r;
  try { r = await (await fetch(`/api/call/${S.sid}/turn`, { method: "POST", body: fd })).json(); }
  catch (_) { typing(false); sys("Network hiccup. Listening again.", true); S.turnSent = false; return listen(); }
  if (r.stt_failed) {
    // Cloud speech is down or out of credit: switch to the browser's speech, never count it as "misheard".
    typing(false); S.cfg.stt = "browser";
    sys(SR ? "Cloud speech unavailable. Switched to browser speech, please say it again." : "Speech unavailable in this browser. Tap a suggestion or use the keypad.", true);
    return listen();
  }
  if (r.detail) { typing(false); sys("This call expired. Tap Call to start again.", true); return hangup("Call reset"); }
  if (!dtmf && !text) {
    if (r.heard) { addMsg("caller", r.heard, "", r.stt || ""); caption("🗣 " + r.heard, true); typing(true); }
    else sys("Silence, nothing recognised", true);
  }
  handle(r);
}

// ---------- keypad (DTMF) ----------
document.querySelectorAll("#keypad button").forEach((b) => b.addEventListener("click", () => {
  const k = b.dataset.k; tone([697 + Number(k || 0) * 20, 1209], 120, 0.04);
  b.classList.add("hit"); setTimeout(() => b.classList.remove("hit"), 160);
  if (!S.inCall || S.turnSent) return;
  const single = S.expect === "yesno" || S.expect === "menu" || (S.expect === "speech" && !S.keyBuf && "123".includes(k));
  if (single && k !== "#" && k !== "*") { bargeIn(); return sendTurn({ dtmf: k }); }
  if (k === "#") { if (S.keyBuf) { bargeIn(); return sendTurn({ dtmf: S.keyBuf }); } return; }
  if (k === "*") { S.keyBuf = ""; return; }
  S.keyBuf += k; voice("listening", `⌨ ${S.keyBuf}`, "अंत में # दबाइए");
}));

$("#typedForm").addEventListener("submit", (e) => {
  e.preventDefault(); const v = $("#typedInput").value.trim(); if (!v || !S.inCall) return;
  $("#typedInput").value = ""; bargeIn(); caption("🗣 " + v, true); sendTurn({ text: v });
});

// ---------- findings ----------
function countUp(el) {
  const to = Number(el.dataset.to), dp = Number(el.dataset.dp || 0);
  if (reduced) { el.textContent = inr(to, dp); return; }
  const t0 = performance.now(), dur = 1100;
  const step = (t) => {
    const p = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - p, 3);
    el.textContent = inr(to * e, dp);
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
function section(key, html, tag) {
  S.sections[key] = html;
  const order = ["status", "identity", "entitlement", "grievance", "escalation"];
  $("#detail").innerHTML = order.filter((k) => S.sections[k]).map((k) => `<div class="section">${S.sections[k]}</div>`).join(`<hr class="divider">`);
  $("#detail").querySelectorAll("[data-to]").forEach(countUp);
  if (tag) $("#foundTag").textContent = tag;
}
function renderCard(c) {
  if (c.type === "identity") {
    const w = c.worker;
    section("identity", `<h4>Found in the public scheme records</h4><dl class="kv"><dt>Name</dt><dd>${esc(w.name_en)}</dd><dt>Father</dt><dd>${esc(w.father_en)}</dd><dt>Village · Block</dt><dd>${esc(w.village_en)} · ${esc(w.block_en)}</dd><dt>Job card</dt><dd>${esc(w.jobcard)}</dd><dt>Match</dt><dd>${Math.round(c.match * 100)}%, read back for a yes or no</dd></dl>`, "Identity match");
  } else if (c.type === "entitlement") {
    delete S.sections.identity;
    const dp = c.compensation % 1 ? 2 : 0;
    section("entitlement", `<h4>Entitlement, computed by rules, not AI</h4>
      <dl class="kv"><dt>Worker</dt><dd>${esc(c.worker)} · ${esc(c.jobcard)}</dd><dt>Work</dt><dd>${esc(c.work_en)} · ${esc(c.muster_no)}</dd>
      <dt>Muster closed</dt><dd>${c.muster_end}</dd><dt>Due by</dt><dd>${c.due_date} (closure + ${c.deadline_days} days)</dd></dl>
      <div class="calc">
        <div class="line" style="--i:0">Wages&nbsp;&nbsp;${c.days_worked} days × ₹${c.wage_rate} = <b>${inr(c.wages_owed)}</b></div>
        <div class="line" style="--i:1">Delay&nbsp;&nbsp;<b>${c.days_late} days</b> past the due date</div>
        <div class="line" style="--i:2">Comp.&nbsp;&nbsp;${inr(c.wages_owed)} × ${c.rate_pct}% × ${c.days_late} = <b>${inr(c.compensation)}</b></div>
        <div class="line" style="--i:3"><span class="tot">Owed <span data-to="${c.total}" data-dp="${dp}">₹0</span></span></div>
      </div>
      <h4>Where the money is stuck</h4><p style="margin:0"><span class="level ${c.stage_level}">${c.stage_level}</span> ${esc(c.stage_en)}</p>`, "Entitlement");
  } else if (c.type === "paid") {
    delete S.sections.identity;
    section("entitlement", `<h4>All wages paid ✓</h4><dl class="kv"><dt>Worker</dt><dd>${esc(c.worker)} · ${esc(c.jobcard)}</dd><dt>Last work</dt><dd>${esc(c.last_work || "None")}${c.last_end ? `, closed ${c.last_end}` : ""}</dd><dt>Paid</dt><dd>${inr(c.amount)} for ${c.days} days</dd></dl><p class="note">Nothing is pending, so HAQ files no complaint. It tells her to update her bank passbook if the money isn't showing.</p>`, "All paid");
  } else if (c.type === "status") {
    section("status", `<h4>Returning caller, status read back</h4><dl class="kv"><dt>Reference</dt><dd><b>${esc(c.ref)}</b></dd><dt>Status</dt><dd>${esc(c.status)}</dd><dt>With</dt><dd>${esc(c.authority)}</dd><dt>Updated</dt><dd>${esc(c.updated)}</dd></dl>`, "Follow-up");
  } else if (c.type === "escalation") {
    section("escalation", `<h4>Routed to a human volunteer</h4><dl class="kv"><dt>Reason</dt><dd>${esc(c.reason)}</dd><dt>Recording</dt><dd>${c.recording ? `<audio controls src="/api/recordings/${esc(c.recording)}"></audio>` : "None"}</dd></dl><p class="note">Visible in the <a href="/ops#volunteers">volunteer queue</a> for a same-day callback.</p>`, "Escalated");
  }
}
function renderGrievance(g) {
  const digits = g.ref.split("").map((ch, i) => `<span style="--i:${i}">${esc(ch)}</span>`).join("");
  section("grievance", `<div style="display:flex;justify-content:space-between;align-items:center"><h4 style="margin:0">Grievance filed</h4><span class="stamp">FILED</span></div>
    <div class="ref">${digits}</div>
    <dl class="kv"><dt>To</dt><dd>${esc(g.authority)}</dd><dt>Channel</dt><dd>${esc(g.channel)} · ref ${esc(g.channel_ref)}</dd></dl>
    <details><summary>Drafted complaint</summary><div class="draft">${esc(g.draft)}</div></details>
    <p class="note">Tracked on the <a href="/ops#grievances">ops dashboard</a>. Change its status there, then call again as the same worker to hear the update.</p>`, "Grievance filed");
}
