// median.js - Median scoring: replay a season (or every season) with a game against the league median each week.

// ============================================================ median scoring
const medianOf = v => { const s = [...v].sort((a, b) => a - b), n = s.length; return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2; };
function playoffTeams(yr) { const s = new Set(); H.games.filter(g => g.season === yr && g.type === "playoffs").forEach(g => { s.add(g.a); s.add(g.b); }); return s; }
const spotsSetting = yr => +((H.seasons.find(s => +s.season === yr) || {}).playoff_spots || 0);
function playoffSpots(yr) {
  // the league's own setting first: counting teams that have played a playoff game misses teams on a bye
  if (spotsSetting(yr)) return spotsSetting(yr);
  const n = playoffTeams(yr).size; if (n) return n;
  const prev = H.seasons.filter(s => s.finished).map(s => +s.season).sort((a, b) => b - a);
  for (const y of prev) { const m = playoffTeams(y).size; if (m) return m; }
  return 4;
}
function medianSeason(yr) {
  const gs = H.games.filter(g => g.season === yr && g.type === "regular");
  const weeks = [...new Set(gs.map(g => g.week))].sort((a, b) => a - b);
  const T = {}, medByWeek = {};
  const P = (pid, team) => T[pid] || (T[pid] = {pid, team, w: 0, l: 0, t: 0, mw: 0, ml: 0, mt: 0, pf: 0, wk: {}});
  for (const g of gs) for (const [me, op, ms, os, tm] of [[g.a, g.b, g.ap, g.bp, g.at], [g.b, g.a, g.bp, g.ap, g.bt]]) {
    const p = P(me, tm); p.team = tm; p.pf += ms; p[ms > os ? "w" : ms < os ? "l" : "t"]++; p.wk[g.week] = {s: ms};
  }
  for (const w of weeks) {
    const sc = Object.values(T).filter(p => p.wk[w]).map(p => p.wk[w].s), med = medianOf(sc); medByWeek[w] = med;
    Object.values(T).forEach(p => { const c = p.wk[w]; if (!c) return; c.d = c.s > med ? 1 : c.s < med ? -1 : 0; p[c.d > 0 ? "mw" : c.d < 0 ? "ml" : "mt"]++; });
  }
  const pct = (w, l, t) => (w + l + t) ? (w + t / 2) / (w + l + t) : 0;
  const rows = Object.values(T);
  rows.forEach(p => { p.pct = pct(p.w, p.l, p.t); p.cw = p.w + p.mw; p.cl = p.l + p.ml; p.ct = p.t + p.mt; p.cpct = pct(p.cw, p.cl, p.ct); });
  [...rows].sort((a, b) => b.pct - a.pct || b.pf - a.pf).forEach((p, i) => p.seed = i + 1);
  [...rows].sort((a, b) => b.cpct - a.cpct || b.pf - a.pf).forEach((p, i) => p.mseed = i + 1);
  const spots = playoffSpots(yr);
  rows.forEach(p => { p.inA = p.seed <= spots; p.inM = p.mseed <= spots; p.delta = p.seed - p.mseed; });
  return {yr, weeks, rows, spots, medByWeek, finished: !!(H.seasons.find(s => +s.season === yr) || {}).finished};
}
const rec = (w, l, t) => `${w}-${l}${t ? "-" + t : ""}`;
const deltaHtml = d => d > 0 ? `<span class="delta-up">▲ ${d}</span>` : d < 0 ? `<span class="delta-down">▼ ${-d}</span>` : `<span class="small">no change</span>`;

// slope chart: actual seed (left) -> median seed (right)
function slope(rows, spots) {
  const n = rows.length, rowH = 30, T = 34, W = 760, xL = 250, xR = 510, H = T + n * rowH + 10;
  const y = seed => T + (seed - 0.5) * rowH;
  const col = d => d > 0 ? C.s1 : d < 0 ? C.neg : "#4a5b78";
  let s = `<text x="${xL}" y="16" text-anchor="end" class="lbl" style="font-weight:600">Actual seed</text>
           <text x="${xR}" y="16" class="lbl" style="font-weight:600">With median games</text>`;
  const cut = T + spots * rowH;
  s += `<line x1="20" x2="${W - 20}" y1="${cut}" y2="${cut}" stroke="${getComputedStyle(document.body).getPropertyValue("--gold")}" stroke-dasharray="5 5" stroke-width="1.5" opacity=".8"/>
        <text x="${W - 20}" y="${cut - 6}" text-anchor="end" style="fill:var(--gold);font-weight:600">Playoff line</text>`;
  const byDelta = [...rows].sort((a, b) => Math.abs(a.delta) - Math.abs(b.delta));  // draw movers on top
  for (const p of byDelta) {
    const c = col(p.delta), y1 = y(p.seed), y2 = y(p.mseed), nm = NAME(p.pid);
    const tip = `${nm}: seed ${p.seed} → ${p.mseed} (${rec(p.w, p.l, p.t)} actual, ${rec(p.cw, p.cl, p.ct)} with median games)`;
    s += `<path d="M${xL + 12},${y1} C${(xL + xR) / 2},${y1} ${(xL + xR) / 2},${y2} ${xR - 12},${y2}" fill="none" stroke="${c}" stroke-width="${p.delta ? 3 : 2}" opacity="${p.delta ? 1 : .55}"/>
          <circle cx="${xL + 12}" cy="${y1}" r="5" fill="${c}" stroke="var(--panel)" stroke-width="2"/><circle cx="${xR - 12}" cy="${y2}" r="5" fill="${c}" stroke="var(--panel)" stroke-width="2"/>
          <text x="${xL - 4}" y="${y1 + 4}" text-anchor="end" class="lbl">${p.seed}. ${esc2(nm)}</text>
          <text x="${xR + 4}" y="${y2 + 4}" class="lbl">${p.mseed}. ${esc2(nm)} ${p.delta ? `<tspan style="fill:${c};font-weight:700">${p.delta > 0 ? "▲" : "▼"}${Math.abs(p.delta)}</tspan>` : ""}</text>
          <rect x="${xL - 200}" y="${Math.min(y1, y2) - rowH / 2}" width="${xR + 200 - xL + 200}" height="${Math.abs(y2 - y1) + rowH}" fill="transparent" ${tipAttr(tip)}/>`;
  }
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

// above/below the median, week by week
function medianGrid(m) {
  const rows = [...m.rows].sort((a, b) => a.mseed - b.mseed), cw = Math.max(34, Math.min(50, 620 / m.weeks.length)), L = 170, T = 20, ch = 22;
  const W = L + cw * m.weeks.length, H = T + (rows.length + 1) * (ch + 2) + 6;
  let s = m.weeks.map((w, j) => `<text x="${L + cw * j + cw / 2}" y="13" text-anchor="middle">Wk ${w}</text>`).join("");
  rows.forEach((p, i) => {
    const yy = T + i * (ch + 2);
    s += `<text class="lbl" x="${L - 8}" y="${yy + ch / 2 + 4}" text-anchor="end">${esc2(NAME(p.pid))}</text>`;
    m.weeks.forEach((w, j) => { const c = p.wk[w]; if (!c) return;
      const fill = c.d > 0 ? "#2f6fbf" : c.d < 0 ? "#a9474b" : "#3a4a66";
      s += `<rect x="${L + cw * j + 1}" y="${yy}" width="${cw - 2}" height="${ch}" rx="3" fill="${fill}" ${tipAttr(`${NAME(p.pid)}, week ${w}: ${f1(c.s)} (median ${f1(m.medByWeek[w])}) ${c.d > 0 ? "above" : c.d < 0 ? "below" : "equal"}`)}/>
            <text x="${L + cw * j + cw / 2}" y="${yy + ch / 2 + 4}" text-anchor="middle" style="fill:#fff;font-size:11px;pointer-events:none">${Math.round(c.s)}</text>`; });
  });
  const yy = T + rows.length * (ch + 2) + 4;
  s += `<text x="${L - 8}" y="${yy + ch / 2 + 4}" text-anchor="end" style="fill:var(--gold);font-weight:600">League median</text>`;
  m.weeks.forEach((w, j) => s += `<text x="${L + cw * j + cw / 2}" y="${yy + ch / 2 + 4}" text-anchor="middle" style="fill:var(--gold);font-size:11px;font-weight:600">${Math.round(m.medByWeek[w])}</text>`);
  return legendHtml([["#2f6fbf", "Above the median (extra win)"], ["#a9474b", "Below the median (extra loss)"]]) + `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

function renderMedian() {
  const sel = $("mSeason").value;
  if (sel === "all") return renderMedianAll();
  const m = medianSeason(+sel);
  if (!m.rows.length) { $("mBody").innerHTML = `<div class="msg">No finished regular-season games in ${sel} yet.</div>`; return; }
  const by = (arr, f) => arr.reduce((a, b) => f(b) > f(a) ? b : a);
  const up = by(m.rows, p => p.delta), down = by(m.rows, p => -p.delta);
  const ins = m.rows.filter(p => p.inM && !p.inA), outs = m.rows.filter(p => p.inA && !p.inM);
  const steady = by(m.rows, p => p.mw - p.ml);
  const field = ins.length ? `${ins.map(p => NAME(p.pid)).join(" and ")} in, ${outs.map(p => NAME(p.pid)).join(" and ")} out` : "Same playoff teams";
  const tbl = [...m.rows].sort((a, b) => a.mseed - b.mseed).map(p => `<tr>
      <td class="num">${p.mseed}</td><td>${deltaHtml(p.delta)}</td><td>${whoHtml(p.pid)}</td><td class="small">${esc2(p.team || "")}</td>
      <td class="num">${rec(p.w, p.l, p.t)}</td><td class="num">${rec(p.mw, p.ml, p.mt)}</td><td class="num"><b>${rec(p.cw, p.cl, p.ct)}</b></td>
      <td class="num">${f1(p.pf)}</td>
      <td>${p.inM && !p.inA ? '<span class="tag in">makes playoffs</span>' : p.inA && !p.inM ? '<span class="tag out">misses playoffs</span>' : p.inM ? '<span class="small">in</span>' : ""}</td></tr>`).join("");
  $("mBody").innerHTML = `<div class="summary">
    <div class="ttl">${m.yr} with median scoring</div>
    <div class="desc">${m.finished ? "Regular season" : "Season so far"}, ${m.weeks.length} weeks. ${m.spots} teams make the playoffs${spotsSetting(m.yr) || playoffTeams(m.yr).size ? "" : " (based on last season)"}. Seeds go by record, then points scored, so your league's tiebreakers may differ slightly.</div>
    <div class="cards">
      ${card("Playoff picture", ins.length ? `${ins.length} change${ins.length > 1 ? "s" : ""}` : "No change", esc2(field), "hero")}
      ${card("Biggest climber", up.delta > 0 ? `▲ ${up.delta}` : "—", up.delta > 0 ? `${esc2(NAME(up.pid))}, seed ${up.seed} to ${up.mseed}` : "nobody moves up")}
      ${card("Biggest drop", down.delta < 0 ? `▼ ${-down.delta}` : "—", down.delta < 0 ? `${esc2(NAME(down.pid))}, seed ${down.seed} to ${down.mseed}` : "nobody moves down")}
      ${card("Most weeks above the median", `${steady.mw} of ${m.weeks.length}`, esc2(NAME(steady.pid)))}
    </div>
    ${box("How the seeds move", slope(m.rows, m.spots))}
    ${box("Every week against the median", medianGrid(m))}
    <div class="chartbox"><div class="ctitle">Standings with median games</div>
      <div class="tablewrap" style="max-height:none"><table><thead><tr><th>seed</th><th>change</th><th>manager</th><th>team</th><th>actual</th><th>vs median</th><th>combined</th><th>points</th><th></th></tr></thead><tbody>${tbl}</tbody></table></div></div>
  </div>`;
}

function renderMedianAll() {
  const yrs = H.seasons.filter(s => s.finished).map(s => +s.season);
  const agg = {};
  for (const y of yrs) for (const p of medianSeason(y).rows) {
    const a = agg[p.pid] || (agg[p.pid] = {pid: p.pid, n: 0, w: 0, l: 0, t: 0, cw: 0, cl: 0, ct: 0, pa: 0, pm: 0, seedDelta: 0});
    a.n++; a.w += p.w; a.l += p.l; a.t += p.t; a.cw += p.cw; a.cl += p.cl; a.ct += p.ct; a.pa += p.inA; a.pm += p.inM; a.seedDelta += p.delta;
  }
  const rows = Object.values(agg).map(a => ({...a, pct: (a.w + a.t / 2) / Math.max(1, a.w + a.l + a.t), cpct: (a.cw + a.ct / 2) / Math.max(1, a.cw + a.cl + a.ct), trips: a.pm - a.pa}));
  if (!rows.length) { $("mBody").innerHTML = `<div class="msg">No finished seasons yet.</div>`; return; }
  const by = (arr, f) => arr.reduce((a, b) => f(b) > f(a) ? b : a);
  const gain = by(rows, r => r.trips), loss = by(rows, r => -r.trips), robbed = by(rows, r => r.cpct - r.pct);
  const items = [...rows].sort((a, b) => b.trips - a.trips || b.seedDelta - a.seedDelta).map(r => ({label: NAME(r.pid), value: r.trips,
    tip: `${NAME(r.pid)}: ${r.pa} playoff trips actually, ${r.pm} with median scoring (${r.n} seasons)`}));
  const tbl = [...rows].sort((a, b) => b.cpct - a.cpct).map(r => `<tr><td>${whoHtml(r.pid)}</td><td class="num">${r.n}</td>
      <td class="num">${rec(r.w, r.l, r.t)}</td><td class="num">${(100 * r.pct).toFixed(1)}%</td><td class="num"><b>${rec(r.cw, r.cl, r.ct)}</b></td><td class="num">${(100 * r.cpct).toFixed(1)}%</td>
      <td class="num">${r.pa}</td><td class="num">${r.pm}</td><td>${r.trips ? deltaHtml(r.trips) : '<span class="small">same</span>'}</td></tr>`).join("");
  $("mBody").innerHTML = `<div class="summary">
    <div class="ttl">Every season with median scoring</div>
    <div class="desc">${yrs.length} finished seasons (${Math.min(...yrs)} to ${Math.max(...yrs)}), regular season only. Playoff trips use each season's playoff size, seeded by record, then points.</div>
    <div class="cards">
      ${card("Would gain the most playoff trips", gain.trips > 0 ? `+${gain.trips}` : "—", gain.trips > 0 ? esc2(NAME(gain.pid)) : "nobody gains", "hero")}
      ${card("Would lose the most", loss.trips < 0 ? `${loss.trips}` : "—", loss.trips < 0 ? esc2(NAME(loss.pid)) : "nobody loses a trip")}
      ${card("Most underrated by the schedule", `+${(100 * (robbed.cpct - robbed.pct)).toFixed(1)}%`, `${esc2(NAME(robbed.pid))}'s win % with median games`)}
    </div>
    ${box("Playoff trips gained or lost with median scoring", hdiverge(items))}
    <div class="chartbox"><div class="ctitle">Career records, actual and with median games</div>
      <div class="tablewrap" style="max-height:none"><table><thead><tr><th>manager</th><th>seasons</th><th>actual</th><th>win %</th><th>with median</th><th>win %</th><th>playoff trips</th><th>with median</th><th>change</th></tr></thead><tbody>${tbl}</tbody></table></div></div>
  </div>`;
}
$("mSeason").onchange = () => renderHistory();
