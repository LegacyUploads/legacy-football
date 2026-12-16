// swap.js - Schedule swap: every team's record with every other team's schedule.

// ============================================================ schedule swap
function swapSeason(yr) {
  const gs = H.games.filter(g => g.season === yr && g.type === "regular");
  const weeks = [...new Set(gs.map(g => g.week))].sort((a, b) => a - b);
  const sc = {}, opp = {}, team = {};
  for (const g of gs) {
    (sc[g.a] ||= {})[g.week] = g.ap; (sc[g.b] ||= {})[g.week] = g.bp;
    (opp[g.a] ||= {})[g.week] = g.b; (opp[g.b] ||= {})[g.week] = g.a;
    team[g.a] = g.at; team[g.b] = g.bt;
  }
  const ids = Object.keys(sc);
  const recFor = (r, c) => {  // r's scores against c's schedule
    let w = 0, l = 0, t = 0;
    for (const wk of weeks) {
      if (sc[r][wk] == null || !opp[c] || opp[c][wk] == null) continue;
      let o = opp[c][wk]; if (o === r) o = c;           // would play itself: plays the schedule's owner
      if (o === r || sc[o]?.[wk] == null) continue;
      const a = sc[r][wk], b = sc[o][wk]; if (a > b) w++; else if (a < b) l++; else t++;
    }
    return {w, l, t, pct: (w + l + t) ? (w + t / 2) / (w + l + t) : 0};
  };
  const M = {}; ids.forEach(r => { M[r] = {}; ids.forEach(c => M[r][c] = recFor(r, c)); });
  // all-play: every team every week
  const allPlay = {}; ids.forEach(r => { let w = 0, l = 0, t = 0;
    for (const wk of weeks) for (const o of ids) { if (o === r || sc[r][wk] == null || sc[o][wk] == null) continue; const a = sc[r][wk], b = sc[o][wk]; if (a > b) w++; else if (a < b) l++; else t++; }
    allPlay[r] = {w, l, t, pct: (w + l + t) ? (w + t / 2) / (w + l + t) : 0}; });
  return {yr, weeks, ids, M, team, allPlay};
}
function renderSwap() {
  const yr = +$("sSeason").value; if (!yr) return;
  const S = swapSeason(yr);
  if (!S.ids.length) { $("sBody").innerHTML = `<div class="msg">No finished regular-season games in ${yr} yet.</div>`; return; }
  const n = S.ids.length;
  const order = [...S.ids].sort((a, b) => S.M[b][b].pct - S.M[a][a].pct || NAME(a).localeCompare(NAME(b)));
  const avgPct = r => S.ids.reduce((t, c) => t + S.M[r][c].pct, 0) / n;
  const schedEase = c => S.ids.filter(r => r !== c).reduce((t, r) => t + S.M[r][c].w - S.M[r][r].w, 0) / (n - 1);  // extra wins others get from c's schedule
  const by = (arr, f) => arr.reduce((a, b) => f(b) > f(a) ? b : a);
  const easiest = by(S.ids, schedEase), hardest = by(S.ids, c => -schedEase(c));
  const avgWins = r => S.ids.reduce((t, c) => t + S.M[r][c].w, 0) / n;
  const robbed = by(S.ids, r => avgWins(r) - S.M[r][r].w), lucky = by(S.ids, r => S.M[r][r].w - avgWins(r));
  const bestFor = r => by(S.ids, c => S.M[r][c].pct), worstFor = r => by(S.ids, c => -S.M[r][c].pct);
  const games = S.weeks.length;
  const cell = (r, c) => {
    const x = S.M[r][c], act = S.M[r][r], d = x.w - act.w;
    const bg = r === c ? "rgba(242,182,64,.16)" : d > 0 ? `rgba(51,140,237,${Math.min(.55, .12 + .1 * d)})` : d < 0 ? `rgba(235,98,99,${Math.min(.5, .1 + .1 * -d)})` : "transparent";
    const tip = r === c ? `${NAME(r)}'s actual record: ${rec(x.w, x.l, x.t)}` : `${NAME(r)} with ${NAME(c)}'s schedule: ${rec(x.w, x.l, x.t)} (${d > 0 ? "+" : ""}${d} wins vs actual)`;
    return `<td class="num" style="background:${bg};text-align:center;${r === c ? "font-weight:700;color:var(--gold)" : ""}" ${tipAttr(tip)}>${rec(x.w, x.l, x.t)}</td>`;
  };
  const head = `<tr><th style="position:sticky;left:0;z-index:2">Team's scores \\ schedule</th>${order.map(c => `<th style="text-align:center" title="${esc2(S.team[c] || "")}">${esc2(NAME(c))}</th>`).join("")}<th style="text-align:center">All-play</th><th>Best schedule</th></tr>`;
  const body = order.map(r => { const b = bestFor(r), ap = S.allPlay[r];
    return `<tr><th style="position:sticky;left:0;background:var(--panel2);text-align:left">${whoHtml(r)}</th>${order.map(c => cell(r, c)).join("")}
      <td class="num" style="text-align:center">${(100 * ap.pct).toFixed(0)}%</td><td class="small">${esc2(NAME(b))}'s (${rec(S.M[r][b].w, S.M[r][b].l, S.M[r][b].t)})</td></tr>`; }).join("");
  const range = r => { const ws = S.ids.map(c => S.M[r][c].w); return [Math.min(...ws), Math.max(...ws)]; };
  const rows = order.map(r => { const [lo, hi] = range(r), act = S.M[r][r].w; return {label: NAME(r), lo, hi, act}; });
  // range chart: each team's possible wins across all schedules, actual marked
  const W = 720, L = 150, plotW = W - L - 40, h = 22, gap = 6, Hh = rows.length * (h + gap) + 26, x = v => L + plotW * v / games;
  let svg = ""; for (let t = 0; t <= games; t += Math.max(1, Math.round(games / 7))) svg += `<line x1="${x(t)}" x2="${x(t)}" y1="0" y2="${Hh - 22}" stroke="var(--grid)"/><text x="${x(t)}" y="${Hh - 6}" text-anchor="middle">${t}</text>`;
  rows.forEach((r, i) => { const y = i * (h + gap);
    svg += `<text class="lbl" x="${L - 10}" y="${y + h / 2 + 4}" text-anchor="end">${esc2(r.label)}</text>
      <rect x="${x(r.lo)}" y="${y + 6}" width="${Math.max(3, x(r.hi) - x(r.lo))}" height="${h - 12}" rx="5" fill="#2b4a78" ${tipAttr(`${r.label}: between ${r.lo} and ${r.hi} wins depending on schedule; actually ${r.act}`)}/>
      <circle cx="${x(r.act)}" cy="${y + h / 2}" r="7" fill="var(--gold)" stroke="var(--panel)" stroke-width="2" ${tipAttr(`${r.label}: actual ${r.act} wins`)}/>`; });
  const rangeSvg = `<svg class="chart" viewBox="0 0 ${W} ${Hh}" style="max-width:${W}px">${svg}</svg>`;
  $("sBody").innerHTML = `<div class="summary">
    <div class="ttl">${yr} schedule swap</div>
    <div class="desc">${games} regular-season weeks. Read across a row to see that team's record with every other team's schedule. Gold is their actual record, blue cells are better than actual, red are worse. Hover any cell for details.</div>
    <div class="cards">
      ${card("Most robbed by the schedule", `+${(avgWins(robbed) - S.M[robbed][robbed].w).toFixed(1)} wins`, `${esc2(NAME(robbed))} averages that many more wins across every schedule. ${rec(S.M[robbed][robbed].w, S.M[robbed][robbed].l, S.M[robbed][robbed].t)} actual, best possible ${rec(S.M[robbed][bestFor(robbed)].w, S.M[robbed][bestFor(robbed)].l, S.M[robbed][bestFor(robbed)].t)}`, "hero")}
      ${card("Luckiest with their schedule", esc2(NAME(lucky)), `${(S.M[lucky][lucky].w - avgWins(lucky)).toFixed(1)} more wins than average. ${rec(S.M[lucky][lucky].w, S.M[lucky][lucky].l, S.M[lucky][lucky].t)} actual, worst case ${rec(S.M[lucky][worstFor(lucky)].w, S.M[lucky][worstFor(lucky)].l, S.M[lucky][worstFor(lucky)].t)}`)}
      ${card("Easiest schedule to have", esc2(NAME(easiest)) + "'s", `other teams gain ${schedEase(easiest).toFixed(1)} wins on average with it`)}
      ${card("Toughest schedule to have", esc2(NAME(hardest)) + "'s", `other teams lose ${(-schedEase(hardest)).toFixed(1)} wins on average with it`)}
    </div>
    ${box("Possible wins with any schedule (bar) and actual wins (gold dot)", rangeSvg)}
    <div class="chartbox"><div class="ctitle">Every team with every schedule</div>
      <div class="tablewrap" style="max-height:none"><table><thead>${head}</thead><tbody>${body}</tbody></table></div></div>
  </div>`;
}
$("sSeason").onchange = () => renderHistory();
