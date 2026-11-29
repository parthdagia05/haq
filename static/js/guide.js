// Click-by-click guide: puts a pulsing ring and a short tooltip on the exact thing to click next.
// Shared by both pages; progress is remembered per browser so it continues across pages.
const Guide = (() => {
  let tip, target, raf;
  const KEY = "haq_guide", OFF = "haq_guide_off";
  const get = (k) => { try { return localStorage.getItem(k); } catch (_) { return null; } };
  const set = (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (_) {} };

  function ensureTip() {
    if (tip) return tip;
    tip = document.createElement("div");
    tip.className = "guide-tip"; tip.setAttribute("role", "status");
    document.body.appendChild(tip);
    return tip;
  }
  function place() {
    if (!tip || !target || !document.body.contains(target)) return;
    const r = target.getBoundingClientRect(), t = tip.getBoundingClientRect(), m = 14, vw = innerWidth, vh = innerHeight;
    let side = r.bottom + t.height + m < vh ? "below" : r.top - t.height - m > 0 ? "above" : r.right + t.width + m < vw ? "right" : "left";
    let x, y;
    if (side === "below" || side === "above") {
      x = Math.min(vw - t.width - 8, Math.max(8, r.left + r.width / 2 - t.width / 2));
      y = side === "below" ? r.bottom + m : r.top - t.height - m;
    } else {
      y = Math.min(vh - t.height - 8, Math.max(8, r.top + r.height / 2 - t.height / 2));
      x = side === "right" ? r.right + m : r.left - t.width - m;
    }
    tip.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
    tip.dataset.side = side;
    const ax = Math.min(t.width - 18, Math.max(18, r.left + r.width / 2 - x));
    const ay = Math.min(t.height - 18, Math.max(18, r.top + r.height / 2 - y));
    tip.style.setProperty("--ax", ax + "px"); tip.style.setProperty("--ay", ay + "px");
  }
  function loop() { place(); raf = requestAnimationFrame(loop); }

  function point(el, step, html) {
    clear();
    if (get(OFF) || !el) return;
    target = el; el.classList.add("guide-spot");
    const t = ensureTip();
    t.innerHTML = `${step ? `<span class="guide-step">${step}</span>` : ""}<span class="guide-text">${html}</span><button class="guide-x" title="Hide the guide" aria-label="Hide the guide">×</button>`;
    t.querySelector(".guide-x").onclick = (e) => { e.stopPropagation(); set(OFF, "1"); clear(); };
    t.classList.remove("show"); void t.offsetWidth; t.classList.add("show");
    if (el.getBoundingClientRect().bottom > innerHeight || el.getBoundingClientRect().top < 0) el.scrollIntoView({ behavior: "smooth", block: "center" });
    cancelAnimationFrame(raf); loop();
  }
  function clear() {
    cancelAnimationFrame(raf);
    if (target) target.classList.remove("guide-spot");
    target = null;
    if (tip) tip.classList.remove("show");
  }
  return {
    point, clear,
    stage: (v) => (v === undefined ? get(KEY) : set(KEY, v)),
    restart: () => { set(OFF, null); set(KEY, null); },
    off: () => !!get(OFF),
  };
})();
