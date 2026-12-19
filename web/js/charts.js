// charts.js - hand-built SVG charts and chart boxes shared by every view.
// Rules (docs/DESIGN.md): never dual-axis; bars <= 24px with 4px rounded data ends; 2px lines; markers >= 8px with a
// 2px surface ring; hairline gridlines; reference lines 1.5px dashed with a label; legend only for >= 2 colored series;
// tooltips on every mark; many managers = emphasis (gold vs gray), never a rainbow.

// ============================================================ palette (validated with the dataviz validator on #0F1A2E and #15233C)
const C = {s1: "#338CED", s2: "#E76624", neg: "#EB6263", mute: "#3A4A66", grid: "#22324F", axis: "#3A4F75",
           ink: "#EAF0FA", ink2: "#A6B3CC", gold: "#F5B82E", gray: "#8796B3", surface: "#15233C",
           // darker steps of the diverging hues, for heat-map cells that carry white text
           cellPos: "#1B64BE", cellMid: "#3A4A66", cellNeg: "#B5383C"};
const DRAWN = new Set();   // charts that already played their draw-in animation this page load
// usable width of the content column; frac = share of it the chart gets (0.5 in a two-column row)
const contentW = (frac = 1) => { const m = document.getElementById("main"), w = (m ? m.clientWidth : 1200) - (innerWidth <= 820 ? 32 : 64);
  return innerWidth <= 1100 ? w : Math.round(w * frac); };
const fitW = (frac, lo, hi, pad = 44) => Math.max(lo, Math.min(hi, contentW(frac) - pad));

// horizontal bars: items [{label, value, color, tip, note}]
function hbar(items, {height = 16, gap = 6, labelW = 190, valFmt = f1, max} = {}) {
  height = Math.min(24, height);
  const W = 720, plotW = W - labelW - 80, m = max ?? Math.max(...items.map(i => i.value), 1);
  const H = items.length * (height + gap);
  const rows = items.map((it, i) => {
    const y = i * (height + gap), w = Math.max(4, plotW * Math.max(0, it.value) / m), r = Math.min(4, height / 2, w / 2);
    return `<text class="lbl" x="${labelW - 10}" y="${y + height / 2 + 4}" text-anchor="end">${esc2(it.label.length > 30 ? it.label.slice(0, 29) + "…" : it.label)}</text>
      <path d="M${labelW},${y} h${w - r} a${r},${r} 0 0 1 ${r},${r} v${height - 2 * r} a${r},${r} 0 0 1 -${r},${r} h-${w - r} z" fill="${it.color || C.s1}" ${tipAttr(it.tip || `${it.label}: ${valFmt(it.value)}`)}/>
      <text class="val" x="${labelW + w + 8}" y="${y + height / 2 + 4}">${valFmt(it.value)}${it.note ? ` <tspan style="fill:var(--text-2);font-weight:400">${esc2(it.note)}</tspan>` : ""}</text>`;
  }).join("");
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${rows}</svg>`;
}

// vertical bars around zero: items [{x, value, color, tip}]
function vbars(items, {H = 170, yLabel = ""} = {}) {
  const W = 820, L = 46, R = 10, T = 14, B = 26, n = items.length;
  const mx = Math.max(...items.map(i => Math.abs(i.value)), 1), mn = Math.min(0, ...items.map(i => i.value));
  const hasNeg = mn < 0, top = mx, bot = hasNeg ? -mx : 0;
  const y = v => T + (H - T - B) * (top - v) / (top - bot);
  const slot = (W - L - R) / n, bw = Math.max(3, Math.min(24, slot - 3));
  const ticks = hasNeg ? [top, top / 2, 0, -top / 2, -top] : [top, top / 2, 0];
  let s = ticks.map(t => `<line x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}" stroke="${t === 0 ? C.axis : C.grid}" stroke-width="1"/>
     <text x="${L - 6}" y="${y(t) + 4}" text-anchor="end">${t > 0 && hasNeg ? "+" : ""}${Math.round(t)}</text>`).join("");
  const every = Math.ceil(n / 18);
  items.forEach((it, i) => {
    const cx = L + slot * i + slot / 2, y0 = y(0), y1 = y(it.value), h = Math.max(2, Math.abs(y1 - y0)), up = it.value >= 0;
    const r = Math.min(4, bw / 2, h);
    const d = up ? `M${cx - bw / 2},${y0} v-${h - r} a${r},${r} 0 0 1 ${r},-${r} h${bw - 2 * r} a${r},${r} 0 0 1 ${r},${r} v${h - r} z`
                 : `M${cx - bw / 2},${y0} v${h - r} a${r},${r} 0 0 0 ${r},${r} h${bw - 2 * r} a${r},${r} 0 0 0 ${r},-${r} v-${h - r} z`;
    s += `<path d="${d}" fill="${it.color}" ${tipAttr(it.tip)}/><rect x="${cx - slot / 2}" y="${T}" width="${slot}" height="${H - T - B}" fill="transparent" ${tipAttr(it.tip)}/>`;
    if (i % every === 0) s += `<text x="${cx}" y="${H - 8}" text-anchor="middle">${esc2(it.x)}</text>`;
  });
  if (yLabel) s += `<text x="${L}" y="9">${esc2(yLabel)}</text>`;
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

// line chart: series [{name, color, values:[number|null]}], xs labels
function lines(series, xs, {H = 200, mark = []} = {}) {
  const W = 820, L = 46, R = 120, T = 12, B = 26;
  const all = series.flatMap(s => s.values.filter(v => v != null));
  const lo = Math.floor(Math.min(...all) / 10) * 10 - 5, hi = Math.ceil(Math.max(...all) / 10) * 10 + 5;
  const x = i => L + (W - L - R) * (xs.length < 2 ? 0.5 : i / (xs.length - 1)), y = v => T + (H - T - B) * (hi - v) / (hi - lo);
  const step = Math.ceil((hi - lo) / 5 / 10) * 10 || 10;
  let s = "";
  for (let t = Math.ceil(lo / step) * step; t <= hi; t += step)
    s += `<line x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}" stroke="${C.grid}"/><text x="${L - 6}" y="${y(t) + 4}" text-anchor="end">${t}</text>`;
  mark.forEach(i => s += `<rect x="${x(i) - 9}" y="${T}" width="18" height="${H - T - B}" fill="rgba(234,240,250,.07)" rx="4"/>`);
  const every = Math.ceil(xs.length / 18);
  xs.forEach((l, i) => { if (i % every === 0) s += `<text x="${x(i)}" y="${H - 8}" text-anchor="middle">${esc2(l)}</text>`; });
  series.forEach(se => {
    const pts = se.values.map((v, i) => v == null ? null : [x(i), y(v)]);
    let d = "", pen = false;
    pts.forEach(p => { if (!p) { pen = false; return; } d += (pen ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1); pen = true; });
    s += `<path d="${d}" fill="none" stroke="${se.color}" stroke-width="2" stroke-linejoin="round"/>`;
    pts.forEach(p => { if (p) s += `<circle cx="${p[0]}" cy="${p[1]}" r="4" fill="${se.color}" stroke="${C.surface}" stroke-width="2"/>`; });
    const li = se.values.map((v, i) => v == null ? -1 : i).filter(i => i >= 0).pop();
    if (li != null) s += `<text class="lbl" x="${x(li) + 10}" y="${y(se.values[li]) + 4}">${esc2(se.name.length > 14 ? se.name.slice(0, 13) + "…" : se.name)}</text>`;
  });
  xs.forEach((l, i) => {   // hover columns: one tooltip lists every series
    const tip = `${l}: ` + series.map(se => `${se.name} ${se.values[i] == null ? "—" : f1(se.values[i])}`).join(", ");
    const wcol = (W - L - R) / Math.max(1, xs.length - 1);
    s += `<rect x="${x(i) - wcol / 2}" y="${T}" width="${wcol}" height="${H - T - B}" fill="transparent" ${tipAttr(tip)}/>`;
  });
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

// heatmap teams x weeks. The owner's chosen scale (like his ISP packet-loss report):
// green (low) -> yellow -> orange -> red -> deep red (high).
const HEAT = ["#2E7D4F", "#6AA84F", "#C9C13A", "#F2B33A", "#F07D32", "#E0423A", "#A8161C"];
// text on each band: near-black wherever white would fall under 4.5:1
const HEAT_DARK_TEXT = new Set(["#6AA84F", "#C9C13A", "#F2B33A", "#F07D32", "#E0423A"]), HEAT_INK = "#0B0E14";
function heat(rowsL, colsL, val, {cellH = 22} = {}) {
  const cw = Math.max(34, Math.min(52, 640 / colsL.length)), L = 170, T = 20, W = L + cw * colsL.length, H = T + rowsL.length * (cellH + 2);
  const vs = []; rowsL.forEach(r => colsL.forEach(c => { const v = val(r, c); if (v != null) vs.push(v); }));
  const sorted = [...vs].sort((x, y) => x - y), q = p => sorted[Math.min(sorted.length - 1, Math.floor(p * sorted.length))];
  const lo = q(0.05), hi = q(0.95), step = (hi - lo) / (HEAT.length - 2);
  const edges = Array.from({length: HEAT.length - 1}, (_, k) => Math.round(lo + step * k));
  const band = v => { let k = 0; while (k < edges.length && v >= edges[k]) k++; return k; };
  let s = colsL.map((c, j) => `<text x="${L + cw * j + cw / 2}" y="13" text-anchor="middle">${esc2(c)}</text>`).join("");
  rowsL.forEach((r, i) => {
    const yy = T + i * (cellH + 2);
    s += `<text class="lbl" x="${L - 8}" y="${yy + cellH / 2 + 4}" text-anchor="end">${esc2(r.length > 24 ? r.slice(0, 23) + "…" : r)}</text>`;
    colsL.forEach((c, j) => {
      const v = val(r, c); if (v == null) return;
      const fill = HEAT[band(v)];
      s += `<rect x="${L + cw * j + 1}" y="${yy}" width="${cw - 2}" height="${cellH}" rx="3" fill="${fill}" ${tipAttr(`${r}, ${c}: ${f1(v)}`)}/>`;
      s += `<text x="${L + cw * j + cw / 2}" y="${yy + cellH / 2 + 4}" text-anchor="middle" style="fill:${HEAT_DARK_TEXT.has(fill) ? HEAT_INK : "#ffffff"};font-size:11px;font-weight:600;pointer-events:none">${Math.round(v)}</text>`;
    });
  });
  const labels = HEAT.map((_, k) => k === 0 ? `under ${edges[0]}` : k === HEAT.length - 1 ? `${edges[k - 1]}+` : `${edges[k - 1]}–${edges[k] - 1}`);
  const lg = `<div class="legend" style="gap:2px;align-items:stretch">${HEAT.map((c, k) => `<span style="background:${c};color:${HEAT_DARK_TEXT.has(c) ? HEAT_INK : "#fff"};padding:4px 9px;border-radius:3px;font-size:12px;font-weight:600">${labels[k]}</span>`).join("")}</div>`;
  return lg + `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}
const legendHtml = items => `<div class="legend">${items.map(([c, l, kind]) => `<span><i class="${kind || ""}" style="background:${c}"></i>${esc2(l)}</span>`).join("")}</div>`;
const box = (title, svg, extra = "") => `<div class="chartbox"><div class="ctitle">${esc2(title)}</div>${extra}${svg}</div>`;

// horizontal bars around zero, names on the left
function hdiverge(items, {valFmt = v => (v > 0 ? "+" : "") + v} = {}) {
  const W = 720, L = 190, mid = L + (W - L - 60) / 2, half = (W - L - 60) / 2, h = 18, gap = 6, H = items.length * (h + gap);
  const mx = Math.max(1, ...items.map(i => Math.abs(i.value)));
  let s = `<line x1="${mid}" x2="${mid}" y1="0" y2="${H}" stroke="${C.axis}"/>`;
  items.forEach((it, i) => {
    const y = i * (h + gap), w = Math.max(2, half * Math.abs(it.value) / mx), x = it.value >= 0 ? mid : mid - w;
    s += `<text class="lbl" x="${L - 10}" y="${y + h / 2 + 4}" text-anchor="end">${esc2(it.label)}</text>
          <rect x="${x}" y="${y}" width="${it.value ? w : 2}" height="${h}" rx="4" fill="${it.value > 0 ? C.s1 : it.value < 0 ? C.neg : C.mute}" ${tipAttr(it.tip)}/>
          <text class="val" x="${it.value > 0 ? mid + w + 6 : mid + 6}" y="${y + h / 2 + 4}" text-anchor="start">${valFmt(it.value)}</text>`;
  });
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

// ============================================================ new in 1.4
// Emphasis charts share these classes: .emph groups, gray at ~30%, the hovered/selected one turns gold.
// Bump chart: rank by week (1 at top). ranks: {pid: [rank|null per week]}
function bumpChart(weeks, ranks, o = {}) {
  const pids = Object.keys(ranks), n = Math.max(pids.length, 2), W = o.W || fitW(1, 640, 1100), L = 36, R = 110, T = 14, B = 30, rowH = o.rowH || 30;
  const H = T + B + (n - 1) * rowH, x = i => L + (W - L - R) * (weeks.length < 2 ? .5 : i / (weeks.length - 1)), y = r => T + (r - 1) * rowH;
  const key = "bump:" + (o.key || "") + pids.length + weeks.length, draw = !DRAWN.has(key) && !REDUCED.matches; DRAWN.add(key);
  let s = "";
  for (let r = 1; r <= n; r++) s += `<line x1="${L}" x2="${W - R + 8}" y1="${y(r)}" y2="${y(r)}" stroke="${C.grid}"/><text x="${L - 10}" y="${y(r) + 4}" text-anchor="end">${r}</text>`;
  const every = Math.ceil(weeks.length / 16);
  weeks.forEach((w, i) => { if (i % every === 0 || i === weeks.length - 1) s += `<text x="${x(i)}" y="${H - 8}" text-anchor="middle">Wk ${w}</text>`; });
  const order = [...pids].sort((a, b) => (a === o.sel) - (b === o.sel));
  for (const pid of order) {
    const v = ranks[pid], pts = v.map((r, i) => r == null ? null : [x(i), y(r)]).filter(Boolean);
    if (!pts.length) continue;
    const d = pts.map((p, k) => (k ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join("");
    const last = v.map((r, i) => r == null ? -1 : i).filter(i => i >= 0).pop(), lr = v[last];
    const tip = `${pname(pid)}: ` + weeks.map((w, i) => v[i] == null ? null : `Wk ${w} #${v[i]}`).filter(Boolean).slice(-6).join(", ");
    s += `<g class="emph${pid === o.sel ? " sel" : ""}" tabindex="0" role="img" aria-label="${esc2(pname(pid))}, now ranked ${lr}" ${tipAttr(tip)}>
      <path class="ln${draw ? " draw" : ""}" d="${d}" pathLength="1" fill="none" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>
      <path d="${d}" fill="none" stroke="transparent" stroke-width="14"/>
      ${pts.map(p => `<circle class="dot" cx="${p[0]}" cy="${p[1]}" r="4" stroke="${C.surface}" stroke-width="2"/>`).join("")}
      <text class="end" x="${x(last) + 14}" y="${y(lr) + 4}">${esc2(pname(pid))}</text></g>`;
  }
  return `<svg class="chart emph-chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

// Dumbbell: actual wins vs expected wins (xW). rows [{pid, wins, xw, label}]
function dumbbell(rows, o = {}) {
  const W = o.W || fitW(1, 340, 1040), L = W < 500 ? 70 : 150, R = 56, rowH = 30, T = 26, H = T + rows.length * rowH + 4;
  const mx = Math.ceil(Math.max(1, ...rows.flatMap(r => [r.wins, r.xw]))), x = v => L + (W - L - R) * v / mx;
  let s = "";
  const step = mx > 12 ? 2 : 1;
  for (let t = 0; t <= mx; t += step) s += `<line x1="${x(t)}" x2="${x(t)}" y1="${T - 6}" y2="${H - 4}" stroke="${C.grid}"/><text x="${x(t)}" y="${T - 12}" text-anchor="middle">${t}</text>`;
  rows.forEach((r, i) => {
    const yy = T + i * rowH + rowH / 2, luck = r.wins - r.xw, col = luck > 0.25 ? C.s1 : luck < -0.25 ? C.neg : C.gray;
    const tip = `${pname(r.pid)}: ${fmt(r.wins, r.wins % 1 ? 1 : 0)} actual wins, ${f1(r.xw)} expected (${signed(luck)} luck)`;
    s += `<g ${tipAttr(tip)}><rect x="0" y="${yy - rowH / 2}" width="${W}" height="${rowH}" fill="transparent"/>
      <text class="lbl" x="${L - 12}" y="${yy + 4}" text-anchor="end">${esc2(r.label || pname(r.pid))}</text>
      <line x1="${x(r.xw)}" x2="${x(r.wins)}" y1="${yy}" y2="${yy}" stroke="${col}" stroke-width="3" stroke-linecap="round"/>
      <circle cx="${x(r.xw)}" cy="${yy}" r="5.5" fill="${C.surface}" stroke="${C.ink2}" stroke-width="2"/>
      <circle cx="${x(r.wins)}" cy="${yy}" r="6" fill="${col}" stroke="${C.surface}" stroke-width="2"/>
      <text class="val" x="${W - R + 16}" y="${yy + 4}">${signed(luck)}</text></g>`;
  });
  return `<div class="legend"><span><svg width="14" height="14" style="vertical-align:-2px;margin-right:6px"><circle cx="7" cy="7" r="5" fill="none" stroke="${C.ink2}" stroke-width="2"/></svg>Expected wins (xW)</span>
    <span><i style="background:${C.s1};border-radius:50%"></i>Actual wins, luckier than expected</span><span><i style="background:${C.neg};border-radius:50%"></i>Actual wins, unluckier</span></div>` +
    `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

// Strip plot: every score in a week on one axis, median line. scores [{pid, pts}]
function stripPlot(scores, median, o = {}) {
  const W = o.W || fitW(o.frac || 1, 330, 1000), L = 20, R = 20, H = o.H || 120, mid = 56;
  if (!scores.length) return "";
  const v = scores.map(s => s.pts), lo = Math.floor(Math.min(...v) / 10) * 10 - 5, hi = Math.ceil(Math.max(...v) / 10) * 10 + 5;
  const x = p => L + (W - L - R) * (p - lo) / (hi - lo);
  let s = "";
  for (let t = Math.ceil(lo / 20) * 20; t <= hi; t += 20) s += `<line x1="${x(t)}" x2="${x(t)}" y1="18" y2="${H - 26}" stroke="${C.grid}"/><text x="${x(t)}" y="${H - 8}" text-anchor="middle">${t}</text>`;
  if (median != null) s += `<line x1="${x(median)}" x2="${x(median)}" y1="10" y2="${H - 26}" stroke="${C.ink2}" stroke-width="1.5" stroke-dasharray="6 4"/>
      <text class="halo" x="${x(median) + 6}" y="14" style="fill:var(--text-1);font-weight:600">Median ${f1(median)}</text>`;
  // simple beeswarm: push overlapping dots up/down
  const placed = [], sorted = [...scores].sort((a, b) => a.pts - b.pts);
  const top = sorted[sorted.length - 1], bot = sorted[0];
  sorted.forEach(sc => {
    const cx = x(sc.pts); let k = 0, cy = mid;
    while (placed.some(p => Math.abs(p[0] - cx) < 15 && Math.abs(p[1] - cy) < 15) && k < 8) { k++; cy = mid + (k % 2 ? -1 : 1) * Math.ceil(k / 2) * 15; }
    placed.push([cx, cy]);
    const col = median == null ? C.s1 : sc.pts > median ? C.s1 : sc.pts < median ? C.neg : C.gray;
    s += `<g ${tipAttr(`${pname(sc.pid)}: ${f1(sc.pts)}${median != null ? (sc.pts > median ? " (above the median)" : sc.pts < median ? " (below the median)" : "") : ""}`)}>
      <circle cx="${cx}" cy="${cy}" r="12" fill="transparent"/><circle cx="${cx}" cy="${cy}" r="6.5" fill="${col}" stroke="${C.surface}" stroke-width="2"/></g>`;
    if (sc === top || sc === bot) s += `<text class="lbl halo" x="${cx}" y="${cy + (sc === top ? -14 : 22)}" text-anchor="${sc === top ? "end" : "start"}" style="font-weight:600">${esc2(pname(sc.pid))} ${f1(sc.pts)}</text>`;
  });
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px" role="img" aria-label="Every score this week">${s}</svg>`;
}

// Career finishes: x = season, y = final rank (1 at top). Gold dot = title, red dot = last place.
function careerFinish(fins, o = {}) {
  const pts = fins.filter(f => f.rank != null).sort((a, b) => a.season - b.season);
  if (!pts.length) return "";
  const n = Math.max(...pts.map(f => f.teams || 10), 4), W = o.W || fitW(o.frac || 1, 330, 900), L = 40, R = 20, T = 18, B = 28, H = o.H || 230;
  const xs = pts.map(f => f.season), x = i => L + (W - L - R) * (pts.length < 2 ? .5 : i / (pts.length - 1)), y = r => T + (H - T - B) * (r - 1) / (n - 1);
  let s = "";
  for (let r = 1; r <= n; r += (n > 8 ? 3 : 1)) s += `<line x1="${L}" x2="${W - R}" y1="${y(r)}" y2="${y(r)}" stroke="${C.grid}"/><text x="${L - 10}" y="${y(r) + 4}" text-anchor="end">${ordinal(r)}</text>`;
  if (o.spots) { const yy = (y(o.spots) + y(o.spots + 1)) / 2;
    s += `<line x1="${L}" x2="${W - R}" y1="${yy}" y2="${yy}" stroke="${C.ink2}" stroke-width="1.5" stroke-dasharray="6 4"/><text x="${W - R}" y="${yy - 6}" text-anchor="end" style="fill:var(--text-2)">Playoff line</text>`; }
  s += `<path d="${pts.map((f, i) => (i ? "L" : "M") + x(i) + "," + y(f.rank)).join("")}" fill="none" stroke="#6F84AB" stroke-width="2" stroke-linejoin="round"/>`;
  pts.forEach((f, i) => {
    const col = f.last ? C.neg : f.champion || f.rank === 1 ? C.gold : C.ink2;
    s += `<g ${tipAttr(`${f.season}: finished ${ordinal(f.rank)}${f.teams ? " of " + f.teams : ""}${f.co_champion ? ", co-champion (split title)" : f.champion || f.rank === 1 ? ", champion" : ""}${f.last ? `, got ${inSentence(plateName())}` : ""}`)}>
      <circle cx="${x(i)}" cy="${y(f.rank)}" r="14" fill="transparent"/><circle cx="${x(i)}" cy="${y(f.rank)}" r="${f.rank === 1 || f.champion || f.last ? 7 : 5}" fill="${col}" stroke="${C.surface}" stroke-width="2"/></g>
      <text x="${x(i)}" y="${H - 8}" text-anchor="middle">${String(xs[i]).slice(-2) === String(xs[i]) ? xs[i] : "'" + String(xs[i]).slice(2)}</text>`;
  });
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px" role="img" aria-label="Final finish by season">${s}</svg>`;
}

// Odds small multiples: one mini chart per manager, playoff odds by week.
function oddsMultiples(hist, pids, o = {}) {
  if (!hist || !hist.length) return "";
  const W = 220, H = 70, L = 4, R = 4, T = 8, B = 6, n = hist.length;
  const x = i => L + (W - L - R) * (n < 2 ? .5 : i / (n - 1)), y = p => T + (H - T - B) * (1 - p);
  return `<div class="smult">${pids.map(pid => {
    const v = hist.map(h => (h.playoff || {})[pid] ?? null), pts = v.map((p, i) => p == null ? null : [x(i), y(p)]).filter(Boolean);
    if (!pts.length) return "";
    const d = pts.map((p, k) => (k ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join("");
    const area = d + `L${pts[pts.length - 1][0]},${y(0)}L${pts[0][0]},${y(0)}Z`, last = v.filter(p => p != null).pop();
    const tip = `${pname(pid)} playoff odds: ` + hist.map((h, i) => v[i] == null ? null : `Wk ${h.week} ${oddsView(v[i]).pct}`).filter(Boolean).join(", ");
    return `<figure class="sm" ${tipAttr(tip)}><figcaption>${mname(pid, 20)}<span class="sm-v">${oddsTxt(last, (o.flags || {})[pid] || {})}</span></figcaption>
      <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc2(pname(pid))}, playoff odds by week, now ${oddsTxt(last, (o.flags || {})[pid] || {}, "pct")}">
      <line x1="0" x2="${W}" y1="${y(.5)}" y2="${y(.5)}" stroke="${C.grid}" stroke-dasharray="3 3"/><line x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}" stroke="${C.axis}"/>
      <path d="${area}" fill="rgba(79,163,255,.12)"/><path d="${d}" fill="none" stroke="${((o.flags || {})[pid] || {}).clinched ? C.gold : "#4FA3FF"}" stroke-width="2" vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg>
      <div class="sm-x"><span>Wk ${hist[0].week}</span><span>Wk ${hist[n - 1].week}</span></div></figure>`;
  }).join("")}</div>`;
}

// Elo lines over every week of every season, with emphasis. series {pid: [{season, week, elo}]}
function eloLines(series, o = {}) {
  const pids = Object.keys(series); if (!pids.length) return "";
  const keys = [...new Set(pids.flatMap(p => series[p].map(e => e.season * 100 + e.week)))].sort((a, b) => a - b), idx = new Map(keys.map((k, i) => [k, i]));
  const all = pids.flatMap(p => series[p].map(e => e.elo)), lo = Math.floor(Math.min(...all, 1450) / 50) * 50, hi = Math.ceil(Math.max(...all, 1550) / 50) * 50;
  const W = o.W || fitW(o.frac || 1, 640, 1100), L = 46, R = 90, T = 14, B = 30, H = o.H || 320;
  const x = i => L + (W - L - R) * i / Math.max(1, keys.length - 1), y = v => T + (H - T - B) * (hi - v) / (hi - lo);
  let s = "";
  for (let t = lo; t <= hi; t += 50) s += `<line x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}" stroke="${C.grid}"/><text x="${L - 6}" y="${y(t) + 4}" text-anchor="end">${t}</text>`;
  const seasons = [...new Set(keys.map(k => Math.floor(k / 100)))];
  seasons.forEach(se => { const i = keys.findIndex(k => Math.floor(k / 100) === se);
    s += `<line x1="${x(i)}" x2="${x(i)}" y1="${T}" y2="${H - B}" stroke="${C.grid}"/><text x="${x(i) + 3}" y="${H - 10}">${seasons.length > 8 ? "'" + String(se).slice(2) : se}</text>`; });
  s += `<line x1="${L}" x2="${W - R}" y1="${y(1500)}" y2="${y(1500)}" stroke="${C.ink2}" stroke-width="1.5" stroke-dasharray="6 4"/><text class="halo" x="${L + 8}" y="${y(1500) - 7}" style="fill:var(--text-2)">1500 = starting rating</text>`;
  const order = [...pids].sort((a, b) => (a === o.sel) - (b === o.sel));
  for (const pid of order) {
    const pts = series[pid].map(e => [x(idx.get(e.season * 100 + e.week)), y(e.elo), e]);
    if (!pts.length) continue;
    let d = "", prev = null;
    pts.forEach(p => { d += (prev && p[2].season === prev.season ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1); prev = p[2]; });
    const last = pts[pts.length - 1], peak = pts.reduce((a, b) => b[2].elo > a[2].elo ? b : a);
    s += `<g class="emph${pid === o.sel ? " sel" : ""}" tabindex="0" role="img" aria-label="${esc2(pname(pid))}, Elo ${f1(last[2].elo)}" ${tipAttr(`${pname(pid)}: Elo now ${f1(last[2].elo)}, peak ${f1(peak[2].elo)} (${peak[2].season} Wk ${peak[2].week})`)}>
      <path class="ln" d="${d}" fill="none" stroke-width="2" stroke-linejoin="round"/><path d="${d}" fill="none" stroke="transparent" stroke-width="12"/>
      <circle class="dot" cx="${last[0]}" cy="${last[1]}" r="4" stroke="${C.surface}" stroke-width="2"/>
      ${pid === o.sel ? `<text class="end" x="${last[0] + 10}" y="${last[1] + 4}">${esc2(pname(pid))} ${fmt(last[2].elo, 0)}</text>` : ""}</g>`;
  }
  return `<svg class="chart emph-chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

// Diverging heat map (manager x season luck): blue (lucky) - gray - red (unlucky), white text on every cell.
function divColor(v, mx) {
  const t = Math.max(-1, Math.min(1, v / (mx || 1)));
  const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)), mid = hex(C.cellMid), end = hex(t >= 0 ? C.cellPos : C.cellNeg), a = Math.abs(t);
  return "#" + mid.map((c, i) => Math.round(c + (end[i] - c) * a).toString(16).padStart(2, "0")).join("");
}
function divHeat(rowIds, cols, val, o = {}) {
  const cw = Math.max(40, Math.min(56, 660 / cols.length)), L = 150, T = 22, ch = 26, W = L + cw * cols.length, H = T + rowIds.length * (ch + 2);
  const vs = []; rowIds.forEach(r => cols.forEach(c => { const v = val(r, c); if (v != null) vs.push(Math.abs(v)); }));
  const mx = o.max || Math.max(1, ...vs);
  let s = cols.map((c, j) => `<text x="${L + cw * j + cw / 2}" y="14" text-anchor="middle">${esc2(o.colLabel ? o.colLabel(c) : c)}</text>`).join("");
  rowIds.forEach((r, i) => {
    const yy = T + i * (ch + 2);
    s += `<text class="lbl" x="${L - 10}" y="${yy + ch / 2 + 4}" text-anchor="end">${esc2(o.rowLabel ? o.rowLabel(r) : r)}</text>`;
    cols.forEach((c, j) => {
      const v = val(r, c); if (v == null) return;
      s += `<rect x="${L + cw * j + 1}" y="${yy}" width="${cw - 2}" height="${ch}" rx="3" fill="${divColor(v, mx)}" ${tipAttr(o.tip ? o.tip(r, c, v) : `${r}, ${c}: ${signed(v)}`)}/>
            <text x="${L + cw * j + cw / 2}" y="${yy + ch / 2 + 4}" text-anchor="middle" style="fill:#fff;font-size:11.5px;font-weight:600;pointer-events:none">${signed(v)}</text>`;
    });
  });
  const lg = `<div class="legend"><span><i style="background:${C.cellNeg}"></i>${esc2(o.negLabel || "Below")}</span><span><i style="background:${C.cellMid}"></i>Even</span><span><i style="background:${C.cellPos}"></i>${esc2(o.posLabel || "Above")}</span></div>`;
  return lg + `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

// Seed distribution: a column per seed (and "out"), height = probability.
function seedBars(dist, spots, o = {}) {
  const d = (dist || []).slice(0, spots), out = Math.max(0, 1 - sum(d)), cols = [...d, out], bw = 15, gap = 4, H = 30, W = cols.length * (bw + gap);
  return `<svg class="seedbars" width="${W}" height="${H + 16}" viewBox="0 0 ${W} ${H + 16}" role="img" aria-label="Seed chances: ${cols.map((p, i) => (i < d.length ? "seed " + (i + 1) : "out") + " " + pctTxt(p)).join(", ")}">${cols.map((p, i) => {
    const h = Math.max(p > 0 ? 2 : 0, H * p), xx = i * (bw + gap), out_ = i === d.length;
    return `<g ${tipAttr(`${o.name ? o.name + ": " : ""}${out_ ? "misses the playoffs" : "seed " + (i + 1)} ${pctTxt(p)}`)}><rect x="${xx}" y="0" width="${bw}" height="${H}" fill="transparent"/>
      <rect x="${xx}" y="${H - h}" width="${bw}" height="${h}" rx="${Math.min(2, h / 2)}" fill="${out_ ? C.mute : i === 0 ? C.gold : "#4FA3FF"}"/>
      <text x="${xx + bw / 2}" y="${H + 14}" text-anchor="middle" style="font-size:12px;fill:var(--text-2)">${out_ ? "–" : i + 1}</text></g>`;
  }).join("")}</svg>`;
}
