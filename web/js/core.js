// core.js - shared basics: API calls, app state, formatting helpers, tooltip.
// Loaded first; every other script uses these globals.

// The server puts a per-run token in the page; every POST /api/* call must send it back.
const TOKEN = document.querySelector('meta[name="yff-token"]').content;
const $ = id => document.getElementById(id);
let STATUS = {}, DATA = {columns:[], rows:[]}, sortCol = null, sortDir = 1;

async function call(path, body={}) {
  const r = await fetch(path, {method:"POST", headers:{"Content-Type":"application/json","X-Token":TOKEN},
                               body: JSON.stringify(body)});
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
function showErr(el, e) { el.textContent = e ? (e.message || e) : ""; el.classList.toggle("hidden", !e); }
function opts(sel, items, keep) {
  const prev = sel.value; sel.innerHTML = "";
  for (const [v, t] of items) { const o = document.createElement("option"); o.value = v; o.textContent = t; sel.appendChild(o); }
  if (keep && [...sel.options].some(o => o.value === prev)) sel.value = prev;
}

// ============================================================ formatting
const fmt = (n, d=1) => Number(n).toLocaleString(undefined, {minimumFractionDigits:d, maximumFractionDigits:d});
const esc2 = s => String(s ?? "").replace(/[&<>"]/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[ch]));
const card = (k, v, d = "", cls = "") => `<div class="card ${cls}"><div class="k">${esc2(k)}</div><div class="v">${v}</div><div class="d">${d}</div></div>`;
const N = v => { const x = parseFloat(v); return isNaN(x) ? 0 : x; };
const f1 = v => fmt(v, 1);
const tipAttr = s => `data-tip="${esc2(s)}"`;
const ordinal = n => n == null ? "—" : n + (["th", "st", "nd", "rd"][(n % 100 - 20) % 10] || ["th", "st", "nd", "rd"][n % 100] || "th");

// tooltip
document.addEventListener("mousemove", e => {
  const t = e.target.closest && e.target.closest("[data-tip]"), tip = $("tip");
  if (!t) { tip.style.display = "none"; return; }
  tip.textContent = t.getAttribute("data-tip"); tip.style.display = "block";
  const x = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8), y = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8);
  tip.style.left = x + "px"; tip.style.top = y + "px";
});
