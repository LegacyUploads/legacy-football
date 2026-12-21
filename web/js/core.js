// core.js - shared basics: API calls, app state, formatting helpers, icons, tooltip, toast.
// Loaded first; every other script uses these globals.

// The server puts a per-run token in the page; every POST /api/* call must send it back.
const TOKEN = document.querySelector('meta[name="yff-token"]').content;
const $ = id => document.getElementById(id);
let STATUS = {}, DATA = {columns:[], rows:[]}, sortCol = null, sortDir = 1;

async function call(path, body={}) {
  const r = await fetch(path, {method:"POST", headers:{"Content-Type":"application/json","X-Token":TOKEN},
                               body: JSON.stringify(body)});
  let j;
  try { j = await r.json(); } catch (e) { j = {error: r.statusText || "The app didn't answer."}; }
  if (!r.ok) { const err = new Error(j.error || r.statusText); err.status = r.status; err.path = path; throw err; }
  return j;
}
function showErr(el, e) { el.textContent = e ? (e.message || e) : ""; el.classList.toggle("hidden", !e); }
function opts(sel, items, keep) {
  const prev = sel.value; sel.innerHTML = "";
  for (const [v, t] of items) { const o = document.createElement("option"); o.value = v; o.textContent = t; sel.appendChild(o); }
  if (keep && [...sel.options].some(o => o.value === prev)) sel.value = prev;
}

// ============================================================ remembered settings (this browser only)
const store = {
  get(k, d) { try { const v = localStorage.getItem("lf." + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem("lf." + k, JSON.stringify(v)); } catch (e) { /* private mode */ } },
};
// UI state shared by every page. season/week are the global pickers in the top bar.
const STATE = {
  season: null,          // selected season (number)
  week: store.get("week", ""),   // "" = latest
  tone: store.get("tone2", "brutal"),   // "brutal" = Brutal, the default voice; a saved choice wins (tone2: Brutal is new)
  oddsFmt: store.get("oddsFmt", "pct"),   // "pct" or "american"
  route: null,
};

// ============================================================ formatting
const fmt = (n, d=1) => Number(n).toLocaleString(undefined, {minimumFractionDigits:d, maximumFractionDigits:d});
const esc2 = s => String(s ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
const card = (k, v, d = "", cls = "") => `<div class="card ${cls}"><div class="k">${esc2(k)}</div><div class="v">${v}</div><div class="d">${d}</div></div>`;
const N = v => { const x = parseFloat(v); return isNaN(x) ? 0 : x; };
const f1 = v => fmt(v, 1);
const tipAttr = s => `data-tip="${esc2(s)}"`;
const ordinal = n => n == null ? "—" : n + (["th", "st", "nd", "rd"][(n % 100 - 20) % 10] || ["th", "st", "nd", "rd"][n % 100] || "th");
const MINUS = "−";
const signed = (v, d = 1) => { const r = +Number(v).toFixed(d); return (r > 0 ? "+" : r < 0 ? MINUS : "") + fmt(Math.abs(r), d); };
// money: "$1,200"; cents only when present; negatives use a real minus sign ("−$200")
function money(v) {
  if (v == null || v === "" || isNaN(v)) return "—";
  const n = +v, a = Math.abs(n), d = Number.isInteger(Math.round(a * 100) / 100) ? 0 : 2;
  return (n < 0 ? MINUS : "") + "$" + a.toLocaleString(undefined, {minimumFractionDigits: d, maximumFractionDigits: d});
}
const recTxt = r => r ? `${r.w}-${r.l}${r.t ? "-" + r.t : ""}` : "—";
const pctTxt = p => p == null ? "—" : p >= 0.995 && p < 1 ? ">99%" : p > 0 && p < 0.005 ? "<1%" : Math.round(100 * p) + "%";
// American odds from a probability: p < 0.5 -> +100(1-p)/p, p >= 0.5 -> -100p/(1-p).
// Shown only for 1% <= p <= 99% (no -9900-style numbers, no division by zero); "—" otherwise.
function american(p) {
  if (p == null || isNaN(p) || p < 0.01 || p > 0.99) return "—";
  const r = Math.round(p < 0.5 ? 100 * (1 - p) / p : -100 * p / (1 - p));
  return r > 0 ? "+" + r : MINUS + Math.abs(r);
}
// The odds display rule (shared with the engine). f = {clinched, out, finished}:
// 100% only when clinched (or the season is over), 0% only when eliminated (or over); otherwise ">99%" at p >= 0.995
// and "<1%" below 0.005. Meters are full or empty only in those exact cases.
function oddsView(p, f = {}) {
  if (p == null || isNaN(p)) return {pct: "—", am: "—", w: 0, sure: null};
  if (f.clinched) return {pct: "100%", am: "Clinched", w: 1, sure: 1};
  if (f.out) return {pct: "0%", am: "Out", w: 0, sure: 0};
  if (f.finished) {
    const r = Math.round(100 * p);
    return {pct: r + "%", am: r >= 100 ? "Clinched" : r <= 0 ? "Out" : american(p), w: p, sure: r >= 100 ? 1 : r <= 0 ? 0 : null};
  }
  const pct = p >= 0.995 ? ">99%" : p < 0.005 ? "<1%" : Math.round(100 * p) + "%";
  return {pct, am: american(p), w: Math.min(0.97, Math.max(0.03, p)), sure: null};
}
const oddsTxt = (p, f = {}, fmtName = STATE.oddsFmt) => { const v = oddsView(p, f); return fmtName === "american" ? v.am : v.pct; };
// odds flags for a team: kind = playoff | bye | title | last (the Plate)
function oddsFlags(od, kind, finished) {
  od = od || {};
  if (kind === "playoff") return {clinched: !!od.clinched, out: !!od.eliminated, finished};
  if (kind === "bye") return {clinched: !!od.bye_clinched, out: !!od.eliminated || !!od.bye_out, finished};
  if (kind === "title") return {clinched: !!od.title_clinched, out: !!od.eliminated, finished};
  if (kind === "last") return {clinched: !!od.plate_clinched, out: !!od.plate_safe, finished};
  return {finished};
}
// Score pairs: 1 decimal; when the two would read the same at 1 decimal, or the margin is under 0.1, both scores and
// the margin get 2 decimals (112.08-112.07, by 0.01).
const pairDec = (a, b) => { a = +a; b = +b; return a !== b && (fmt(a, 1) === fmt(b, 1) || Math.abs(a - b) < 0.1) ? 2 : 1; };
const ps = (v, a, b) => fmt(v, pairDec(a, b));                  // one score of the pair (a, b)
const pmargin = (a, b) => fmt(Math.abs(a - b), pairDec(a, b));  // the margin between them
// "The Plate" mid-sentence reads "the Plate"; titles and sentence starts keep the capital
const inSentence = name => /^The\s/.test(name || "") ? "the" + String(name).slice(3) : name;
const plural = (n, w, ws) => `${n} ${n === 1 ? w : (ws || w + "s")}`;
const by = (arr, f) => arr.length ? arr.reduce((a, b) => f(b) > f(a) ? b : a) : null;
const sum = a => a.reduce((t, x) => t + x, 0);
const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

// ============================================================ icons (inline SVG, stroke = currentColor)
const ICONS = {
  home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M10 21v-6h4v6"/>',
  news: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 8h10M7 12h6M7 16h10"/>',
  scoreboard: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M12 5v14M7 10v4M16 10h2v4h-2"/>',
  standings: '<path d="M4 6h16M4 12h16M4 18h10"/><circle cx="19" cy="18" r="1.2" fill="currentColor"/>',
  power: '<path d="M4 18 10 12l4 4 6-8"/><path d="M15 8h5v5"/>',
  odds: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/>',
  heat: '<rect x="3" y="3" width="5" height="5" rx="1"/><rect x="10" y="3" width="5" height="5" rx="1"/><rect x="17" y="3" width="4" height="5" rx="1"/><rect x="3" y="10" width="5" height="5" rx="1"/><rect x="10" y="10" width="5" height="5" rx="1"/><rect x="17" y="10" width="4" height="5" rx="1"/><rect x="3" y="17" width="5" height="4" rx="1"/><rect x="10" y="17" width="5" height="4" rx="1"/>',
  versus: '<path d="M4 5l6 7-6 7"/><path d="M20 5l-6 7 6 7"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
  roster: '<circle cx="9" cy="8" r="3.2"/><path d="M3.5 20c.6-3.4 2.8-5.5 5.5-5.5s4.9 2.1 5.5 5.5"/><path d="M16 5.5a3 3 0 0 1 0 5.6M17.5 14.8c1.7.7 2.8 2.5 3.1 5.2"/>',
  players: '<circle cx="12" cy="7.5" r="3.5"/><path d="M5 21c.8-4.2 3.6-6.5 7-6.5s6.2 2.3 7 6.5"/>',
  swapx: '<path d="M4 8h13l-3-3M20 16H7l3 3"/>',
  draft: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
  managers: '<circle cx="8" cy="9" r="3"/><circle cx="16" cy="9" r="3"/><path d="M2.5 19c.5-3 2.6-4.8 5.5-4.8s5 1.8 5.5 4.8M10.5 19c.5-3 2.6-4.8 5.5-4.8s5 1.8 5.5 4.8"/>',
  trophy: '<path d="M8 4h8v5a4 4 0 0 1-8 0z"/><path d="M8 6H5v1.5A3 3 0 0 0 8 10.5M16 6h3v1.5a3 3 0 0 1-3 3"/><path d="M12 13v4M8.5 20h7M10 17h4v3h-4z"/>',
  book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 20.5A2.5 2.5 0 0 0 6.5 23H20v-5"/>',
  h2h: '<circle cx="7" cy="8" r="3"/><circle cx="17" cy="16" r="3"/><path d="M10 8h4a3 3 0 0 1 3 3v2M14 16h-4a3 3 0 0 1-3-3v-2"/>',
  grid: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M3 15h18M9 3v18M15 3v18"/>',
  dice: '<rect x="3.5" y="3.5" width="17" height="17" rx="3"/><circle cx="8.5" cy="8.5" r="1.3" fill="currentColor"/><circle cx="15.5" cy="15.5" r="1.3" fill="currentColor"/><circle cx="12" cy="12" r="1.3" fill="currentColor"/>',
  median: '<path d="M3 12h18" stroke-dasharray="3 3"/><path d="M6 18V8M10 18v-4M14 18V6M18 18v-8"/>',
  swap: '<path d="M7 4v16M7 4 4 7M7 4l3 3M17 20V4M17 20l-3-3M17 20l3-3"/>',
  belt: '<rect x="2.5" y="9" width="19" height="6" rx="1.5"/><circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r="1.5"/>',
  teams: '<path d="M12 3 4 6v6c0 4.5 3.4 7.8 8 9 4.6-1.2 8-4.5 8-9V6z"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  rail: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
  cast: '<rect x="2" y="4" width="20" height="13" rx="2"/><path d="M8 21h8M12 17v4"/><path d="M10 8.5v5l4-2.5z" fill="currentColor"/>',
  expand: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
  download: '<path d="M12 4v11M7 10l5 5 5-5"/><path d="M4 19h16"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>',
  alert: '<path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17v.5"/>',
  plug: '<path d="M9 3v5M15 3v5M6 8h12v4a6 6 0 0 1-12 0z"/><path d="M12 18v3"/>',
  toilet: '<path d="M6 3h5v7H6z"/><path d="M4 10h16c0 4-3 6.5-6 7l1 4H9l1-4c-3-.5-6-3-6-7z"/>',
  broken: '<path d="M8 4h8v5a4 4 0 0 1-8 0z"/><path d="M12 4l-1.5 3 2 2-1 3"/><path d="M12 13v4M8.5 20h7"/>',
  pennant: '<path d="M6 3v18"/><path d="M6 4h12l-3.5 4L18 12H6"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
  cash: '<rect x="2.5" y="6" width="19" height="12" rx="2"/><circle cx="12" cy="12" r="2.6"/><path d="M6 9.5v5M18 9.5v5"/>',
  plate: '<rect x="2.5" y="6" width="19" height="12" rx="2.2"/><circle cx="6.6" cy="9.2" r="1" fill="currentColor" stroke="none"/><circle cx="17.4" cy="9.2" r="1" fill="currentColor" stroke="none"/><path d="M7.5 14.2h9"/>',
  play: '<path d="M7 4v16l13-8z" fill="currentColor" stroke="none"/>',
  pause: '<path d="M7 4h4v16H7zM13 4h4v16h-4z" fill="currentColor" stroke="none"/>',
  prev: '<path d="M15 5l-7 7 7 7"/>',
  next: '<path d="M9 5l7 7-7 7"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  star: '<path d="M12 3.5l2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z"/>',
  flame: '<path d="M12 3c1 4 5 5.5 5 10a5 5 0 0 1-10 0c0-2.5 1.5-4 2.5-5 .3 1.8 1 2.6 2 3 .5-3-.5-5.5.5-8z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.8 2.8L16.5 9.5"/>',
};
const icon = (name, cls = "") => `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${ICONS[name] || ""}</svg>`;

// ============================================================ tooltip (hover and keyboard focus)
function tipAt(t, x, y) {
  const tip = $("tip");
  tip.textContent = t.getAttribute("data-tip"); tip.style.display = "block";
  tip.style.left = Math.max(8, Math.min(x + 14, innerWidth - tip.offsetWidth - 8)) + "px";
  tip.style.top = Math.max(8, Math.min(y + 14, innerHeight - tip.offsetHeight - 8)) + "px";
}
document.addEventListener("mousemove", e => {
  const t = e.target.closest && e.target.closest("[data-tip]");
  if (!t) { $("tip").style.display = "none"; return; }
  tipAt(t, e.clientX, e.clientY);
});
document.addEventListener("focusin", e => {
  const t = e.target.closest && e.target.closest("[data-tip]");
  if (!t) { $("tip").style.display = "none"; return; }
  const r = t.getBoundingClientRect(); tipAt(t, r.left, r.bottom);
});
document.addEventListener("scroll", () => { $("tip").style.display = "none"; }, true);

// ============================================================ toast
function toast(msg, ms = 2600) {
  const t = $("toast"); t.textContent = msg; t.classList.add("on");
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove("on"), ms);
}
async function copyText(txt) {
  try { await navigator.clipboard.writeText(txt); return true; }
  catch (e) {  // clipboard API needs focus/permission; fall back to a hidden textarea
    const ta = document.createElement("textarea"); ta.value = txt; ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select(); let ok = false; try { ok = document.execCommand("copy"); } catch (e2) { ok = false; }
    ta.remove(); return ok;
  }
}

// ============================================================ motion helpers
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)");
const COUNTED = new Set();   // count-up runs once per page load per key
function countUp(root = document) {
  root.querySelectorAll("[data-count]").forEach(el => {
    const key = el.getAttribute("data-count-key") || el.textContent;
    if (REDUCED.matches || COUNTED.has(key)) return;
    COUNTED.add(key);
    const target = parseFloat(el.getAttribute("data-count")), dec = +(el.getAttribute("data-dec") || 0), final = el.textContent;
    if (isNaN(target)) return;
    const t0 = performance.now(), dur = 520;
    const step = now => {
      const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3);
      el.textContent = fmt(target * e, dec);
      if (k < 1) requestAnimationFrame(step); else el.textContent = final;
    };
    requestAnimationFrame(step);
  });
}
