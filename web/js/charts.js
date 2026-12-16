// charts.js - hand-built SVG charts and chart boxes shared by every view.

// ============================================================ charts (hand-built SVG, dark palette validated)
const C = {s1: "#338ced", s2: "#e76624", neg: "#eb6263", mute: "#3a4757", grid: "#2a3542"};

// horizontal bars: items [{label, value, color, tip, note}]
function hbar(items, {height = 16, gap = 5, labelW = 190, valFmt = f1, max} = {}) {
  const W = 720, plotW = W - labelW - 80, m = max ?? Math.max(...items.map(i => i.value), 1);
  const H = items.length * (height + gap);
  const rows = items.map((it, i) => {
    const y = i * (height + gap), w = Math.max(2, plotW * Math.max(0, it.value) / m);
    return `<text class="lbl" x="${labelW - 10}" y="${y + height / 2 + 4}" text-anchor="end">${esc2(it.label.length > 30 ? it.label.slice(0, 29) + "…" : it.label)}</text>
      <path d="M${labelW},${y} h${w - 4} a4,4 0 0 1 4,4 v${height - 8} a4,4 0 0 1 -4,4 h-${w - 4} z" fill="${it.color || C.s1}" ${tipAttr(it.tip || `${it.label}: ${valFmt(it.value)}`)}/>
      <text class="val" x="${labelW + w + 8}" y="${y + height / 2 + 4}">${valFmt(it.value)}${it.note ? ` <tspan style="fill:var(--muted);font-weight:400">${esc2(it.note)}</tspan>` : ""}</text>`;
  }).join("");
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${rows}</svg>`;
}

// vertical bars around zero: items [{x, value, color, tip}]
function vbars(items, {H = 170, yLabel = ""} = {}) {
  const W = 820, L = 46, R = 10, T = 14, B = 26, n = items.length;
  const mx = Math.max(...items.map(i => Math.abs(i.value)), 1), mn = Math.min(0, ...items.map(i => i.value));
  const hasNeg = mn < 0, top = mx, bot = hasNeg ? -mx : 0;
  const y = v => T + (H - T - B) * (top - v) / (top - bot);
  const slot = (W - L - R) / n, bw = Math.max(3, Math.min(26, slot - 3));
  const ticks = hasNeg ? [top, top / 2, 0, -top / 2, -top] : [top, top / 2, 0];
  let s = ticks.map(t => `<line x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}" stroke="${t === 0 ? "#556273" : C.grid}" stroke-width="1"/>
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
  mark.forEach(i => s += `<rect x="${x(i) - 9}" y="${T}" width="18" height="${H - T - B}" fill="rgba(255,255,255,.06)" rx="4"/>`);
  const every = Math.ceil(xs.length / 18);
  xs.forEach((l, i) => { if (i % every === 0) s += `<text x="${x(i)}" y="${H - 8}" text-anchor="middle">${esc2(l)}</text>`; });
  series.forEach(se => {
    const pts = se.values.map((v, i) => v == null ? null : [x(i), y(v)]);
    let d = "", pen = false;
    pts.forEach(p => { if (!p) { pen = false; return; } d += (pen ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1); pen = true; });
    s += `<path d="${d}" fill="none" stroke="${se.color}" stroke-width="2" stroke-linejoin="round"/>`;
    pts.forEach((p, i) => { if (p) s += `<circle cx="${p[0]}" cy="${p[1]}" r="4" fill="${se.color}" stroke="var(--panel)" stroke-width="2"/>`; });
    const li = se.values.map((v, i) => v == null ? -1 : i).filter(i => i >= 0).pop();
    if (li != null) s += `<text class="lbl" x="${x(li) + 10}" y="${y(se.values[li]) + 4}">${esc2(se.name.length > 14 ? se.name.slice(0, 13) + "…" : se.name)}</text>`;
  });
  // hover columns
  xs.forEach((l, i) => {
    const tip = `${l}: ` + series.map(se => `${se.name} ${se.values[i] == null ? "—" : f1(se.values[i])}`).join(", ");
    const wcol = (W - L - R) / Math.max(1, xs.length - 1);
    s += `<rect x="${x(i) - wcol / 2}" y="${T}" width="${wcol}" height="${H - T - B}" fill="transparent" ${tipAttr(tip)}/>`;
  });
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

// heatmap teams x weeks, single-hue blue ramp (dark mode: dim -> bright)
// heat scale like the ISP packet-loss PDF: green (low) -> yellow -> orange -> red -> deep red (high)
const HEAT = ["#2e7d4f", "#6aa84f", "#c9c13a", "#f2b33a", "#f07d32", "#e0423a", "#a8161c"];
const HEAT_DARK_TEXT = new Set(["#6aa84f", "#c9c13a", "#f2b33a", "#f07d32"]);
function heat(rowsL, colsL, val, {cellH = 20} = {}) {
  const cw = Math.max(34, Math.min(52, 640 / colsL.length)), L = 170, T = 20, W = L + cw * colsL.length, H = T + rowsL.length * (cellH + 2);
  const vs = []; rowsL.forEach(r => colsL.forEach(c => { const v = val(r, c); if (v != null) vs.push(v); }));
  const sorted = [...vs].sort((x, y) => x - y), q = p => sorted[Math.min(sorted.length - 1, Math.floor(p * sorted.length))];
  const lo = q(0.05), hi = q(0.95), step = (hi - lo) / (HEAT.length - 2);
  // band edges: below lo, then equal steps, then above hi (rounded to whole points for the legend)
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
      s += `<text x="${L + cw * j + cw / 2}" y="${yy + cellH / 2 + 4}" text-anchor="middle" style="fill:${HEAT_DARK_TEXT.has(fill) ? "#14181d" : "#ffffff"};font-size:11px;font-weight:600;pointer-events:none">${Math.round(v)}</text>`;
    });
  });
  const labels = HEAT.map((_, k) => k === 0 ? `under ${edges[0]}` : k === HEAT.length - 1 ? `${edges[k - 1]}+` : `${edges[k - 1]}–${edges[k] - 1}`);
  const lg = `<div class="legend" style="gap:2px;align-items:stretch">${HEAT.map((c, k) => `<span style="background:${c};color:${HEAT_DARK_TEXT.has(c) ? "#14181d" : "#fff"};padding:3px 9px;border-radius:3px;font-size:12px;font-weight:600">${labels[k]}</span>`).join("")}</div>`;
  return lg + `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}
const legendHtml = items => `<div class="legend">${items.map(([c, l]) => `<span><i style="background:${c}"></i>${esc2(l)}</span>`).join("")}</div>`;
const box = (title, svg, extra = "") => `<div class="chartbox"><div class="ctitle">${esc2(title)}</div>${extra}${svg}</div>`;

// horizontal bars around zero, names on the left
function hdiverge(items, {valFmt = v => (v > 0 ? "+" : "") + v} = {}) {
  const W = 720, L = 190, mid = L + (W - L - 60) / 2, half = (W - L - 60) / 2, h = 18, gap = 6, H = items.length * (h + gap);
  const mx = Math.max(1, ...items.map(i => Math.abs(i.value)));
  let s = `<line x1="${mid}" x2="${mid}" y1="0" y2="${H}" stroke="#556273"/>`;
  items.forEach((it, i) => {
    const y = i * (h + gap), w = Math.max(2, half * Math.abs(it.value) / mx), x = it.value >= 0 ? mid : mid - w;
    s += `<text class="lbl" x="${L - 10}" y="${y + h / 2 + 4}" text-anchor="end">${esc2(it.label)}</text>
          <rect x="${x}" y="${y}" width="${it.value ? w : 2}" height="${h}" rx="4" fill="${it.value > 0 ? C.s1 : it.value < 0 ? C.neg : "#4a5b78"}" ${tipAttr(it.tip)}/>
          <text class="val" x="${it.value > 0 ? mid + w + 6 : mid + 6}" y="${y + h / 2 + 4}" text-anchor="start">${valFmt(it.value)}</text>`;
  });
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}
