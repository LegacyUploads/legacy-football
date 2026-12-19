// history.js - League history: load it, head-to-head, all-time standings, rivalry grid, records.

// ============================================================ League history
let H = null, hView = "h2h";
const NAME = id => (H.peopleById[id] || {}).name || id;
const gameLbl = g => `${g.season} Wk ${g.week}${g.type === "playoffs" ? " (playoffs)" : g.type === "consolation" ? " (consolation)" : ""}`;

async function loadHistory(refresh) {
  showErr($("histErr"), null);
  if (!$("league").value) return showErr($("histErr"), "Pick your league at the top first.");
  $("histLoad").disabled = $("histRefresh").disabled = true;
  $("histInfo").innerHTML = refresh ? '<span class="spin"></span> Asking Yahoo for every season again… (this can take a minute)' : '<span class="spin"></span> Loading every season…';
  try {
    H = await call("/api/history", {league: $("league").value, refresh});
    H.peopleById = Object.fromEntries(H.people.map(p => [p.id, p]));
    onHistoryLoaded();
    const yrs = H.seasons.map(s => s.season);
    $("histInfo").textContent = `${yrs.length} seasons (${yrs[0]}–${yrs[yrs.length-1]}), ${H.people.length} managers, ${H.games.length} games`;
    opts($("hFrom"), yrs.map(y => [y, y])); opts($("hTo"), yrs.map(y => [y, y]));
    $("hFrom").value = yrs[0]; $("hTo").value = yrs[yrs.length - 1];
    const ppl = [...H.people].sort((a, b) => a.name.localeCompare(b.name))
      .map(p => [p.id, `${p.name} (${p.latest_team})`]);
    opts($("hA"), ppl, true); opts($("hB"), ppl, true);
    if ($("hA").value === $("hB").value && ppl.length > 1) $("hB").value = ppl[1][0];
    $("histBody").classList.remove("hidden");
    fillVsYears([...yrs].reverse());
    opts($("mSeason"), [...[...yrs].reverse().map(y => [y, y]), ["all", "All seasons"]], true);
    opts($("sSeason"), [...yrs].reverse().map(y => [y, y]), true);
    $("histLoad").textContent = "Reload (new games only)";
    if (!$("tab-history").classList.contains("hidden")) renderHistory();
  } catch (e) { $("histInfo").textContent = ""; showErr($("histErr"), e); }
  finally { $("histLoad").disabled = $("histRefresh").disabled = false; }
}

function hGames() {
  const f = $("hFilter").value, lo = +$("hFrom").value, hi = +$("hTo").value;
  return H.games.filter(g => g.season >= Math.min(lo, hi) && g.season <= Math.max(lo, hi) &&
    (f === "all" || g.type === f));
}
// orient a game from person `me`'s side
const side = (g, me) => g.a === me ? {me: g.ap, op: g.bp, opp: g.b, myTeam: g.at, oppTeam: g.bt}
                                   : {me: g.bp, op: g.ap, opp: g.a, myTeam: g.bt, oppTeam: g.at};
const res = (x, y) => x > y ? "W" : x < y ? "L" : "T";

function streaks(seq) { // seq of "W"/"L"/"T" oldest->newest
  let best = {W:0, L:0}, run = 0, cur = null;
  for (const r of seq) { if (r === cur) run++; else { cur = r; run = 1; } if (r in best) best[r] = Math.max(best[r], run); }
  let cr = 0, last = seq[seq.length - 1];
  for (let i = seq.length - 1; i >= 0 && seq[i] === last; i--) cr++;
  return {bestW: best.W, bestL: best.L, current: seq.length ? `${last}${cr}` : "—"};
}

function h2hStats(A, B) {
  const gs = hGames().filter(g => (g.a === A && g.b === B) || (g.a === B && g.b === A))
                     .sort((x, y) => x.season - y.season || x.week - y.week);
  const rows = gs.map(g => { const s = side(g, A); return {...g, ...s, r: res(s.me, s.op), m: s.me - s.op}; });
  const n = rows.length, w = rows.filter(r => r.r === "W").length, l = rows.filter(r => r.r === "L").length;
  const pa = rows.reduce((t, r) => t + r.me, 0), pb = rows.reduce((t, r) => t + r.op, 0);
  const by = (arr, f) => arr.length ? arr.reduce((a, b) => f(b) > f(a) ? b : a) : null;
  const po = rows.filter(r => r.type === "playoffs");
  return {rows, n, w, l, t: n - w - l, pa, pb,
    bigA: by(rows.filter(r => r.m > 0), r => r.m), bigB: by(rows.filter(r => r.m < 0), r => -r.m),
    close: by(rows, r => -Math.abs(r.m)), hiA: by(rows, r => r.me), hiB: by(rows, r => r.op),
    shootout: by(rows, r => r.me + r.op), streak: streaks(rows.map(r => r.r)),
    po: {w: po.filter(r => r.r === "W").length, l: po.filter(r => r.r === "L").length, n: po.length}};
}

// Head-to-head view: the record cards and game log, then the charts under them.
function renderH2H() {
  renderH2HCards();
  renderH2HCharts();
}

function renderH2HCards() {
  const A = $("hA").value, B = $("hB").value, a = NAME(A), b = NAME(B);
  if (STATE.route && STATE.route.id === "h2h") setHashQuiet(`#/h2h/${encodeURIComponent(A)}/${encodeURIComponent(B)}`);
  $("hHead").innerHTML = A === B ? "" : `<div class="vshead"><a class="vs-side" href="${profileHref(A)}">${avatar(A, 56)}<span><b>${esc2(a)}</b><small>${esc2(teamOf(A))}</small></span></a>
    <span class="vs-mid">vs</span><a class="vs-side r" href="${profileHref(B)}"><span><b>${esc2(b)}</b><small>${esc2(teamOf(B))}</small></span>${avatar(B, 56)}</a></div>`;
  if (A === B) { $("hCards").innerHTML = card("Pick two different managers", "—"); fillLog([]); return; }
  const s = h2hStats(A, B);
  if (!s.n) { $("hCards").innerHTML = card(`${a} vs ${b}`, "Never played", "with the current filters"); fillLog([]); return; }
  const lead = s.w > s.l ? `${esc2(a)} leads` : s.l > s.w ? `${esc2(b)} leads` : "All square";
  const rec = `<span class="${s.w > s.l ? "win" : s.l > s.w ? "loss" : ""}">${s.w}-${s.l}${s.t ? "-" + s.t : ""}</span>`;
  const g = r => r ? gameLbl(r) : "";
  const st = s.streak.current, stWho = st[0] === "W" ? a : st[0] === "L" ? b : "Tied";
  $("hCards").innerHTML = [
    card(`${a} vs ${b}: all-time record`, rec, `${lead}, ${s.n} game${s.n > 1 ? "s" : ""}, ${fmt(100 * (s.w + s.t / 2) / s.n)}% for ${esc2(a)}`, "hero"),
    card("Total points", `${fmt(s.pa, 0)} – ${fmt(s.pb, 0)}`, `${esc2(a)} – ${esc2(b)}, difference ${s.pa - s.pb >= 0 ? "+" : ""}${fmt(s.pa - s.pb)}`),
    card("Average score", `${fmt(s.pa / s.n)} – ${fmt(s.pb / s.n)}`, `avg margin ${s.pa >= s.pb ? esc2(a) : esc2(b)} by ${fmt(Math.abs(s.pa - s.pb) / s.n)}`),
    card(`${a}'s biggest win`, s.bigA ? `+${pmargin(s.bigA.me, s.bigA.op)}` : "—", s.bigA ? `${ps(s.bigA.me, s.bigA.me, s.bigA.op)}–${ps(s.bigA.op, s.bigA.me, s.bigA.op)}, ${g(s.bigA)}` : "never beat them"),
    card(`${b}'s biggest win`, s.bigB ? `+${pmargin(s.bigB.me, s.bigB.op)}` : "—", s.bigB ? `${ps(s.bigB.op, s.bigB.me, s.bigB.op)}–${ps(s.bigB.me, s.bigB.me, s.bigB.op)}, ${g(s.bigB)}` : "never beat them"),
    card("Closest game", s.close.m === 0 ? "TIE" : pmargin(s.close.me, s.close.op), `${ps(s.close.me, s.close.me, s.close.op)}–${ps(s.close.op, s.close.me, s.close.op)}, ${g(s.close)}`),
    card("Highest-scoring game", fmt(s.shootout.me + s.shootout.op), `combined, ${ps(s.shootout.me, s.shootout.me, s.shootout.op)}–${ps(s.shootout.op, s.shootout.me, s.shootout.op)}, ${g(s.shootout)}`),
    card(`${a}'s best score vs ${b}`, fmt(s.hiA.me), g(s.hiA)),
    card(`${b}'s best score vs ${a}`, fmt(s.hiB.op), g(s.hiB)),
    card("Current streak", st === "—" ? "—" : `${esc2(stWho)} ${st.slice(1)}`, st[0] === "T" ? "last game was a tie" : `${st.slice(1)} straight`),
    card("Longest win streak", `${s.streak.bestW} – ${s.streak.bestL}`, `${esc2(a)} – ${esc2(b)}`),
    card("Playoff meetings", s.po.n ? `${s.po.w}-${s.po.l}` : "0", s.po.n ? `${esc2(a)}'s playoff record vs ${esc2(b)}` : "never met in the playoffs"),
    card("First / last meeting", `${s.rows[0].season} / ${s.rows[s.n - 1].season}`, (L => `last: ${L.r === "W" ? esc2(a) : L.r === "L" ? esc2(b) : "tie"} ${ps(Math.max(L.me, L.op), L.me, L.op)}–${ps(Math.min(L.me, L.op), L.me, L.op)}`)(s.rows[s.n - 1])),
  ].join("");
  fillLog(s.rows);
  $("hCopy").onclick = () => {
    const txt = `${a} vs ${b}, all-time (${s.n} games): ${s.w > s.l ? a + " leads" : s.l > s.w ? b + " leads" : "tied"} ` +
      `${Math.max(s.w, s.l)}-${Math.min(s.w, s.l)}${s.t ? "-" + s.t : ""}. ` +
      `Points ${fmt(s.pa)} to ${fmt(s.pb)} (avg ${fmt(s.pa / s.n)} to ${fmt(s.pb / s.n)}). ` +
      (s.bigA ? `${a}'s biggest win: by ${pmargin(s.bigA.me, s.bigA.op)} (${g(s.bigA)}). ` : "") +
      (s.bigB ? `${b}'s biggest win: by ${pmargin(s.bigB.me, s.bigB.op)} (${g(s.bigB)}). ` : "") +
      (st !== "—" && st[0] !== "T" ? `${stWho} has won ${st.slice(1)} straight.` : "");
    navigator.clipboard.writeText(txt).then(() => { $("hCopy").textContent = "Copied ✓"; setTimeout(() => $("hCopy").textContent = "Copy summary for the group chat", 1500); });
  };
}

// all-time H2H visuals: win split, margin in every game, running series lead
function renderH2HCharts() {
  const A = $("hA").value, B = $("hB").value;
  if (!H || A === B) { $("hViz").innerHTML = ""; return; }
  const s = h2hStats(A, B), a = NAME(A), b = NAME(B);
  if (!s.n) { $("hViz").innerHTML = ""; return; }
  const pw = v => 100 * v / s.n;
  const split = `<div class="split">
    ${s.w ? `<div style="flex:${s.w};background:${C.s1}" ${tipAttr(`${a}: ${s.w} wins`)}>${s.w} W</div>` : ""}
    ${s.t ? `<div style="flex:${s.t};background:${C.mute}" ${tipAttr(`${s.t} ties`)}>${s.t}</div>` : ""}
    ${s.l ? `<div style="flex:${s.l};background:${C.s2}" ${tipAttr(`${b}: ${s.l} wins`)}>${s.l} W</div>` : ""}</div>`;
  const bars = vbars(s.rows.map(r => ({x: `'${String(r.season).slice(2)} W${r.week}`, value: r.m, color: r.m >= 0 ? C.s1 : C.s2,
    tip: `${gameLbl(r)}: ${a} ${ps(r.me, r.me, r.op)} – ${b} ${ps(r.op, r.me, r.op)} (${r.m > 0 ? a : r.m < 0 ? b : "tie"}${r.m ? " by " + pmargin(r.me, r.op) : ""})`})), {H: 180});
  // running series lead
  let run = 0; const lead = s.rows.map(r => run += r.r === "W" ? 1 : r.r === "L" ? -1 : 0);
  const leadBars = vbars(s.rows.map((r, i) => ({x: `'${String(r.season).slice(2)}`, value: lead[i], color: lead[i] >= 0 ? C.s1 : C.s2,
    tip: `After ${gameLbl(r)}: ${lead[i] > 0 ? a + " up " + lead[i] : lead[i] < 0 ? b + " up " + -lead[i] : "series tied"}`})), {H: 130});
  $("hViz").innerHTML = `<div class="summary">
    <div class="ttl">${esc2(a)} vs ${esc2(b)}</div>
    <div class="desc">Every meeting${$("hFilter").value !== "all" ? " (" + $("hFilter").selectedOptions[0].textContent.toLowerCase() + ")" : ""}, ${$("hFrom").value}–${$("hTo").value}. Blue is ${esc2(a)} and orange is ${esc2(b)}.</div>
    ${legendHtml([[C.s1, a + " wins"], [C.mute, "ties"], [C.s2, b + " wins"]])}${split}
    ${box("Margin in every game (up = " + a + " won, down = " + b + " won)", bars)}
    ${box("Who's ahead in the series over time", leadBars)}</div>`;
}

// generic sortable table: cols = [{k, label, num}]
function sortTable(tbl, cols, rows, rowHtml) {
  const st = tbl._sort || (tbl._sort = {});
  const draw = () => {
    let rs = rows;
    if (st.k) rs = [...rows].sort((x, y) => { const a = x[st.k], b = y[st.k];
      return (typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b))) * st.d; });
    tbl.tHead.innerHTML = "<tr>" + cols.map(c => `<th data-k="${c.k}" class="${st.k === c.k ? "sorted" : ""}${typeof rows[0]?.[c.k] === "number" ? " num" : ""}" aria-sort="${st.k === c.k ? (st.d > 0 ? "ascending" : "descending") : "none"}">${c.label}${st.k === c.k ? (st.d > 0 ? " ▲" : " ▼") : ""}</th>`).join("") + "</tr>";
    tbl.tBodies[0].innerHTML = rs.map(rowHtml).join("") || `<tr><td colspan="${cols.length}" class="msg">No games with these filters.</td></tr>`;
  };
  tbl.tHead.onclick = e => { const th = e.target.closest("th[data-k]"); const k = th && th.dataset.k; if (!k) return;
    st.d = st.k === k ? -st.d : (typeof rows[0]?.[k] === "number" ? -1 : 1); st.k = k; draw(); };
  draw();
}
const td = (v, num) => `<td class="${num ? "num" : ""}">${v}</td>`;

function fillLog(rows) {
  const A = NAME($("hA").value), B = NAME($("hB").value);
  const data = [...rows].reverse().map(r => ({season: r.season, week: r.week, type: r.type, myTeam: r.myTeam, me: r.me, op: r.op, oppTeam: r.oppTeam, r: r.r, m: r.m}));
  sortTable($("hLog"), [
    {k:"season", label:"season"}, {k:"week", label:"week"}, {k:"type", label:"type"},
    {k:"myTeam", label:`${esc2(A)}'s team`}, {k:"me", label:esc2(A)}, {k:"op", label:esc2(B)},
    {k:"oppTeam", label:`${esc2(B)}'s team`}, {k:"r", label:"result"}, {k:"m", label:"margin"}],
    data, r => "<tr>" + td(r.season, 1) + td(r.week, 1) + td(r.type) + td(esc2(r.myTeam)) + td(ps(r.me, r.me, r.op), 1) + td(ps(r.op, r.me, r.op), 1) +
      td(esc2(r.oppTeam)) + `<td class="${r.r === "W" ? "win" : r.r === "L" ? "loss" : ""}">${r.r === "W" ? A + " won" : r.r === "L" ? B + " won" : "Tie"}</td>` +
      td((r.m > 0 ? "+" : r.m < 0 ? MINUS : "") + pmargin(r.me, r.op), 1) + "</tr>");
}

function renderStandings() {
  const gs = hGames(), lo = Math.min(+$("hFrom").value, +$("hTo").value), hi = Math.max(+$("hFrom").value, +$("hTo").value);
  const S = {};
  const P = id => S[id] || (S[id] = {id, name: NAME(id), seasons: new Set(), w:0, l:0, t:0, pf:0, pa:0, n:0, pw:0, pl:0, titles:0, best:99});
  for (const g of gs) for (const me of [g.a, g.b]) {
    const s = side(g, me), p = P(me), r = res(s.me, s.op);
    p.n++; p.pf += s.me; p.pa += s.op; p.seasons.add(g.season);
    if (r === "W") p.w++; else if (r === "L") p.l++; else p.t++;
    if (g.type === "playoffs") { if (r === "W") p.pw++; else if (r === "L") p.pl++; }
  }
  for (const f of H.finishes) if (+f.season >= lo && +f.season <= hi && f.finished && f.rank) {
    const p = P(f.pid); p.seasons.add(+f.season); if (f.rank === 1 || coChampion(f.season) === f.pid) p.titles++; p.best = Math.min(p.best, f.rank);
  }
  const rows = Object.values(S).map(p => ({id: p.id, name: p.name, seasons: p.seasons.size, w: p.w, l: p.l, t: p.t,
    pct: p.n ? (p.w + p.t / 2) / p.n : 0, pf: p.pf, pa: p.pa, avg: p.n ? p.pf / p.n : 0, diff: p.pf - p.pa,
    po: p.pw + p.pl ? `${p.pw}-${p.pl}` : "—", titles: p.titles, best: p.best === 99 ? "—" : p.best}));
  rows.sort((a, b) => b.pct - a.pct);
  sortTable($("hStand"), [
    {k:"name", label:"manager"}, {k:"seasons", label:"seasons"}, {k:"w", label:"W"}, {k:"l", label:"L"}, {k:"t", label:"T"},
    {k:"pct", label:"win %"}, {k:"pf", label:"points for"}, {k:"pa", label:"points against"}, {k:"avg", label:"avg score"},
    {k:"diff", label:"point diff"}, {k:"po", label:"playoff W-L"}, {k:"titles", label:"titles"}, {k:"best", label:"best finish"}],
    rows, r => "<tr>" + td(whoHtml(r.id)) + td(r.seasons, 1) + td(r.w, 1) + td(r.l, 1) + td(r.t, 1) + td((100 * r.pct).toFixed(1) + "%", 1) +
      td(fmt(r.pf), 1) + td(fmt(r.pa), 1) + td(fmt(r.avg), 1) + td((r.diff >= 0 ? "+" : "") + fmt(r.diff), 1) + td(r.po, 1) +
      td(r.titles ? `<span class="gold-n">${r.titles}</span>` : "0", 1) + td(r.best, 1) + "</tr>");
}

function renderGrid() {
  const gs = hGames(), ppl = [...H.people].sort((a, b) => a.name.localeCompare(b.name));
  const rec = {};
  for (const g of gs) for (const me of [g.a, g.b]) {
    const s = side(g, me), key = me + "|" + s.opp, r = res(s.me, s.op);
    const o = rec[key] || (rec[key] = {W:0, L:0, T:0}); o[r]++;
  }
  $("hGrid").tHead.innerHTML = "<tr><th></th>" + ppl.map(p => `<th ${tipAttr(p.name + " (" + p.latest_team + ")")}><span class="gh">${avatar(p.id, 28)}<span>${esc2(p.name)}</span></span></th>`).join("") + "</tr>";
  $("hGrid").tBodies[0].innerHTML = ppl.map(r => `<tr><th>${mname(r.id, 24)}</th>` + ppl.map(c => {
    if (r.id === c.id) return '<td class="diag"></td>';
    const o = rec[r.id + "|" + c.id];
    if (!o) return '<td class="small" style="text-align:center">—</td>';
    const cls = o.W > o.L ? "cell-good" : o.W < o.L ? "cell-bad" : "cell-even";
    return `<td class="${cls}" style="text-align:center;cursor:pointer" data-a="${r.id}" data-b="${c.id}" tabindex="0" ${tipAttr(`${r.name} vs ${c.name}: ${o.W}-${o.L}${o.T ? "-" + o.T : ""}. Open the head-to-head.`)}>${o.W}-${o.L}${o.T ? "-" + o.T : ""}</td>`;
  }).join("") + "</tr>").join("");
  const open = c => { go2(`#/h2h/${encodeURIComponent(c.dataset.a)}/${encodeURIComponent(c.dataset.b)}`); };
  $("hGrid").tBodies[0].onclick = e => { const c = e.target.closest("td[data-a]"); if (c) open(c); };
  $("hGrid").tBodies[0].onkeydown = e => { const c = e.target.closest("td[data-a]"); if (c && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); open(c); } };
}

function renderRecords() {
  const gs = hGames();
  if (!gs.length) { $("hRecords").innerHTML = card("No games", "—"); return; }
  const scores = gs.flatMap(g => [{...g, who: g.a, pts: g.ap, opp: g.b, op: g.bp}, {...g, who: g.b, pts: g.bp, opp: g.a, op: g.ap}]);
  const max = (arr, f) => arr.reduce((a, b) => f(b) > f(a) ? b : a);
  const hi = max(scores, s => s.pts), lo = max(scores, s => -s.pts);
  const blow = max(gs, g => Math.abs(g.ap - g.bp)), close = max(gs.filter(g => g.ap !== g.bp), g => -Math.abs(g.ap - g.bp));
  const big = max(gs, g => g.ap + g.bp), small = max(gs, g => -(g.ap + g.bp));
  const winner = g => g.ap >= g.bp ? [g.a, g.ap, g.b, g.bp] : [g.b, g.bp, g.a, g.ap];
  const desc = g => { const [w, wp, l, lp] = winner(g); return `${esc2(NAME(w))} ${ps(wp, wp, lp)} – ${esc2(NAME(l))} ${ps(lp, wp, lp)}, ${gameLbl(g)}`; };
  // season totals (regular season) and streaks
  const seas = {}, seqs = {}, done = new Set(H.seasons.filter(x => x.finished).map(x => +x.season));
  for (const g of [...gs].sort((x, y) => x.season - y.season || x.week - y.week)) for (const me of [g.a, g.b]) {
    const s = side(g, me);
    if (g.type === "regular" && done.has(g.season)) { const k = me + "|" + g.season; seas[k] = (seas[k] || 0) + s.me; }
    (seqs[me] || (seqs[me] = [])).push(res(s.me, s.op));
  }
  const bestSeason = Object.entries(seas).reduce((a, b) => b[1] > a[1] ? b : a, ["|", 0]);
  const worstSeason = Object.entries(seas).reduce((a, b) => b[1] < a[1] ? b : a, ["|", Infinity]);
  const stk = Object.entries(seqs).map(([id, q]) => ({id, ...streaks(q)}));
  const wst = stk.reduce((a, b) => b.bestW > a.bestW ? b : a), lst = stk.reduce((a, b) => b.bestL > a.bestL ? b : a);
  const most = {}; for (const g of gs) { const k = [g.a, g.b].sort().join("|"); most[k] = (most[k] || 0) + 1; }
  const rival = Object.entries(most).reduce((a, b) => b[1] > a[1] ? b : a);
  $("hRecords").innerHTML = [
    card("Highest score ever", fmt(hi.pts), `${esc2(NAME(hi.who))} vs ${esc2(NAME(hi.opp))}, ${gameLbl(hi)}`),
    card("Lowest score ever", fmt(lo.pts), `${esc2(NAME(lo.who))} vs ${esc2(NAME(lo.opp))}, ${gameLbl(lo)}`),
    card("Biggest blowout", fmt(Math.abs(blow.ap - blow.bp)), desc(blow)),
    card("Closest game (not a tie)", close ? pmargin(close.ap, close.bp) : "—", close ? desc(close) : ""),
    card("Highest combined score", fmt(big.ap + big.bp), desc(big)),
    card("Lowest combined score", fmt(small.ap + small.bp), desc(small)),
    card("Most regular-season points (season)", bestSeason[1] ? fmt(bestSeason[1]) : "—", bestSeason[1] ? `${esc2(NAME(bestSeason[0].split("|")[0]))}, ${bestSeason[0].split("|")[1]}` : ""),
    card("Fewest regular-season points (season)", isFinite(worstSeason[1]) ? fmt(worstSeason[1]) : "—", isFinite(worstSeason[1]) ? `${esc2(NAME(worstSeason[0].split("|")[0]))}, ${worstSeason[0].split("|")[1]}` : "finished seasons only"),
    card("Longest win streak", wst.bestW, esc2(NAME(wst.id))),
    card("Longest losing streak", lst.bestL, esc2(NAME(lst.id))),
    card("Most-played matchup", rival[1] + " games", rival[0].split("|").map(id => esc2(NAME(id))).join(" vs ")),
    card("Total games in range", gs.length, `${new Set(gs.map(g => g.season)).size} seasons`),
  ].join("");
}

function setView(v) {
  hView = v;
  document.querySelectorAll("#histSub button").forEach(b => b.classList.toggle("on", b.dataset.v === v));
  document.querySelectorAll("[data-view]").forEach(d => d.classList.toggle("hidden", d.dataset.view !== v));
  renderHistory();
}
function renderHistory() {
  if (!H) return;
  $("hFiltWrap").classList.toggle("hidden", hView === "median" || hView === "swap");
  $("hRangeWrap").classList.toggle("hidden", hView === "median" || hView === "swap");
  ({h2h: renderH2H, standings: renderStandings, grid: renderGrid, records: renderRecords, median: renderMedian, swap: renderSwap})[hView]();
}
document.querySelectorAll("#histSub button").forEach(b => b.onclick = () => setView(b.dataset.v));
["hA", "hB", "hFilter", "hFrom", "hTo"].forEach(id => $(id).onchange = renderHistory);
$("hSwap").onclick = () => { const a = $("hA").value; $("hA").value = $("hB").value; $("hB").value = a; renderHistory(); };
$("histLoad").onclick = () => loadHistory(false);
$("histRefresh").onclick = () => loadHistory(true);
// a different league has a different history (called when the league picker changes, see nav.js)
function forgetHistory() { H = null; $("histBody").classList.add("hidden"); $("histLoad").textContent = "Load league history"; }

// ============================================================ avatars (identity kit in components.js)
const whoHtml = pid => mchip(pid, {size: 28, primary: "name"});
