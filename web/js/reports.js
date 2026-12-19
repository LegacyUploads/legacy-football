// reports.js - This season reports: load a report, the sortable/filterable table, CSV, summaries.

// ============================================================ load a report
async function go(fresh) {
  showErr($("err"), null);
  if (!$("league").value) return showErr($("err"), "Pick a league first.");
  const seq = (go._seq = (go._seq || 0) + 1);
  const body = {report: $("report").value, league: await leagueFor($("season").value), fresh: fresh === true};
  for (const k of ["team","week","position","status","sort","txtype","count","search"]) body[k] = $(k).value;
  $("goBtn").disabled = true;
  $("msg").innerHTML = '<span class="spin"></span> Loading…<br><span class="small">The first time you open a report it comes from Yahoo and can take a few seconds. After that it opens from your computer.</span>';
  $("msg").classList.remove("hidden"); $("tbl").classList.add("hidden");
  $("summary").classList.add("hidden");
  try {
    if (body.report === "versus" && $("vsyear").value !== "cur") {
      if ($("team").value === $("team2").value) throw new Error("Pick two different teams.");
      if (!H) { $("msg").innerHTML = '<span class="spin"></span> Loading league history (first time takes about a minute)…'; await ensureHistory(); }
      if (!H) throw new Error("Couldn't load league history.");
      renderVersusHist($("vsyear").value);
    } else if (body.report === "versus") {
      if ($("team").value === $("team2").value) throw new Error("Pick two different teams.");
      $("msg").innerHTML = '<span class="spin"></span> Loading every week of the season…';
      const [wp, st] = await Promise.all([call("/api/report", {...body, report: "weekly-points"}),
                                          call("/api/report", {...body, report: "standings"})]);
      DATA = versusData(wp, st); sortCol = null; render();
      renderVersus(wp, st);
    } else {
      const d = await call("/api/report", body);
      if (seq !== go._seq) return;   // a newer request replaced this one
      DATA = d; sortCol = null; render();
      renderSummary(body.report, DATA.rows);
    }
    call("/api/default", {league: anchorLeague()});
  } catch (e) { $("msg").textContent = "No data."; showErr($("err"), e); }
  finally { $("goBtn").disabled = false; }
}

// ============================================================ report table: filter, sort, CSV
const isNum = v => v !== "" && v !== null && !isNaN(v);
function rowsView() {
  const q = $("filter").value.trim().toLowerCase();
  let rows = DATA.rows.filter(r => !q || DATA.columns.some(c => String(r[c]).toLowerCase().includes(q)));
  if (sortCol) rows = [...rows].sort((a, b) => {
    const x = a[sortCol], y = b[sortCol];
    return (isNum(x) && isNum(y) ? x - y : String(x).localeCompare(String(y))) * sortDir;
  });
  return rows;
}
function render() {
  const rows = rowsView();
  $("csvBtn").disabled = !DATA.rows.length;
  $("countLbl").textContent = DATA.rows.length ? `${rows.length} of ${DATA.rows.length} rows, click a column to sort` : "";
  if (!DATA.rows.length) { $("msg").textContent = "Yahoo returned no rows for that."; $("msg").classList.remove("hidden"); $("tbl").classList.add("hidden"); return; }
  $("msg").classList.add("hidden"); $("tbl").classList.remove("hidden");
  const hide = new Set(["player_key", "team_key", "url", "league_key", "logo"]);
  const cols = DATA.columns.filter(c => !hide.has(c));
  $("tbl").tHead.innerHTML = "<tr>" + cols.map(c =>
    `<th data-c="${esc2(c)}" class="${sortCol === c ? "sorted" : ""}${isNum(DATA.rows[0]?.[c]) ? " num" : ""}" aria-sort="${sortCol === c ? (sortDir > 0 ? "ascending" : "descending") : "none"}">${esc2(c.replace(/_/g, " "))}${sortCol === c ? (sortDir > 0 ? " ▲" : " ▼") : ""}</th>`).join("") + "</tr>";
  const esc = s => String(s).replace(/[&<>"]/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[ch]));
  $("tbl").tBodies[0].innerHTML = rows.map(r => "<tr>" + cols.map(c =>
    `<td class="${isNum(r[c]) ? "num" : ""}">${esc(r[c])}</td>`).join("") + "</tr>").join("");
}
function downloadCsv() {
  const q = v => { const s = String(v ?? ""); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
  const lines = [DATA.columns.map(q).join(","), ...rowsView().map(r => DATA.columns.map(c => q(r[c])).join(","))];
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([lines.join("\r\n")], {type:"text/csv"}));
  a.download = `${$("report").value}-${$("season").value}.csv`; a.click();
}

$("goBtn").onclick = go;
$("filter").oninput = render;
$("csvBtn").onclick = downloadCsv;
$("tbl").tHead.onclick = e => { const c = e.target.dataset.c; if (!c) return;
  sortDir = sortCol === c ? -sortDir : (isNum(DATA.rows[0]?.[c]) ? -1 : 1); sortCol = c; render(); };

// ============================================================ report summaries
const ctxLabel = () => {
  const wk = $("week").value, lg = $("league").selectedOptions[0]?.textContent?.replace(/ \(\d+ teams\)$/, "") || "";
  return {lg, season: $("season").value, wk};
};
const teamName = sel => ($(sel).selectedOptions[0]?.textContent || "").split(" — ")[0];

function showSummary(title, desc, cards, charts) {
  $("summary").innerHTML = `<div class="ttl">${esc2(title)}</div><div class="desc">${esc2(desc)}</div>` +
    (cards.length ? `<div class="cards">${cards.join("")}</div>` : "") + (charts || "");
  $("summary").classList.remove("hidden");
}

function renderSummary(rep, rows) {
  if (!rows.length) return;
  const {lg, season, wk} = ctxLabel();
  const by = (arr, f) => arr.reduce((a, b) => f(b) > f(a) ? b : a);
  if (rep === "standings") {
    const lead = rows.find(r => +r.rank === 1) || rows[0], pf = by(rows, r => N(r.PF)), pa = by(rows, r => N(r.PA));
    const hot = by(rows, r => r.streak?.[0] === "W" ? N(r.streak.slice(1)) : 0);
    const items = [...rows].sort((a, b) => N(b.PF) - N(a.PF)).map(r => ({label: r.team, value: N(r.PF), note: `${r.W}-${r.L}${N(r.T) ? "-" + r.T : ""}`,
      color: C.s1, tip: `${r.team} (${r.manager}): ${f1(N(r.PF))} PF, ${f1(N(r.PA))} PA, ${r.W}-${r.L}`}));
    showSummary(`${season} standings`, "Where every team stands right now: record, points scored (PF) and points allowed (PA).",
      [card("In first place", esc2(lead.team), `${lead.W}-${lead.L}${N(lead.T) ? "-" + lead.T : ""}, ${esc2(lead.manager)}`),
       card("Most points scored", f1(N(pf.PF)), `${esc2(pf.team)} (${pf.W}-${pf.L})`),
       card("Toughest schedule", f1(N(pa.PA)), `points against, ${esc2(pa.team)}`),
       card("Hottest streak", hot.streak?.[0] === "W" ? `W${hot.streak.slice(1)}` : "—", esc2(hot.team))],
      box("Points scored this season (record shown at the end of each bar)", hbar(items)));
  } else if (rep === "scoreboard") {
    const done = rows.filter(r => r.pts1 !== "" && r.pts2 !== "");
    const scores = done.flatMap(r => [{t: r.team1, p: N(r.pts1), o: r.team2}, {t: r.team2, p: N(r.pts2), o: r.team1}]);
    const hi = by(scores, s => s.p), lo = by(scores, s => -s.p);
    const close = by(done, r => -Math.abs(N(r.pts1) - N(r.pts2))), blow = by(done, r => Math.abs(N(r.pts1) - N(r.pts2)));
    const mx = Math.max(...scores.map(s => s.p), 1);
    // with league history loaded, the scoreboard uses the same matchup cards as the rest of the app
    const pids = rows.map(r => [pidForTeam(season, r.team1), pidForTeam(season, r.team2)]);
    const cards = H && pids.every(([a, b]) => a && b) ? `<div class="chartbox"><div class="mu-grid three">${rows.map((r, i) => matchupCard({season: +season, a: pids[i][0], b: pids[i][1], at: r.team1, bt: r.team2,
        ap: N(r.pts1), bp: N(r.pts2), ap_proj: r.proj1 !== "" ? N(r.proj1) : null, bp_proj: r.proj2 !== "" ? N(r.proj2) : null,
        type: r.consolation === "1" ? "consolation" : r.playoffs === "1" ? "playoffs" : "regular", final: r.status === "postevent"})).join("")}</div></div>` : null;
    const mc = done.map(r => {
      const a = N(r.pts1), b = N(r.pts2), wa = a >= b;
      const row = (n, p, win) => `<div class="mrow"><span class="nm" style="${win ? "font-weight:700" : "color:var(--muted)"}">${esc2(n)}</span><span class="sc">${ps(p, a, b)}</span>
        <div class="mbar" style="width:${100 * p / mx}%;background:${win ? C.s1 : C.mute}" ${tipAttr(`${n}: ${f1(p)}`)}></div></div>`;
      return `<div class="mcard">${row(r.team1, a, wa)}${row(r.team2, b, !wa)}<div class="small" style="margin-top:4px">${r.status === "postevent" ? "Final" : "In progress"}, margin ${pmargin(a, b)}${r.playoffs === "1" ? ", playoffs" : ""}</div></div>`;
    }).join("");
    const live = rows.some(r => r.status !== "postevent");
    showSummary(`Week ${rows[0].week} scoreboard, ${season}`, cards ? `Every matchup for the week${live ? ", live: scores update when you hit Refresh" : ""}. The gold arrow marks the winner.` : "Every matchup for the week. The winner's bar is blue.",
      [card("Top score", f1(hi.p), `${esc2(hi.t)} vs ${esc2(hi.o)}`), card("Lowest score", f1(lo.p), `${esc2(lo.t)} vs ${esc2(lo.o)}`),
       card("Closest game", pmargin(N(close.pts1), N(close.pts2)), `${esc2(close.team1)} ${ps(N(close.pts1), N(close.pts1), N(close.pts2))}, ${esc2(close.team2)} ${ps(N(close.pts2), N(close.pts1), N(close.pts2))}`),
       card("Biggest blowout", f1(Math.abs(N(blow.pts1) - N(blow.pts2))), `${esc2(N(blow.pts1) > N(blow.pts2) ? blow.team1 : blow.team2)} won`)],
      cards || `<div class="chartbox"><div class="mcards">${mc}</div></div>`);
  } else if (rep === "weekly-points") {
    const done = rows.filter(r => r.result !== "" || N(r.points) > 0);
    const teams = [...new Set(done.map(r => r.team))], weeks = [...new Set(done.map(r => +r.week))].sort((a, b) => a - b);
    const m = {}; done.forEach(r => m[r.team + "|" + r.week] = N(r.points));
    const stats = teams.map(t => { const v = weeks.map(w => m[t + "|" + w]).filter(x => x != null);
      const avg = v.reduce((a, b) => a + b, 0) / v.length, sd = Math.sqrt(v.reduce((a, b) => a + (b - avg) ** 2, 0) / v.length);
      return {t, avg, sd, hi: Math.max(...v)}; });
    const topWeek = {}; weeks.forEach(w => { const best = by(teams.filter(t => m[t + "|" + w] != null), t => m[t + "|" + w]); topWeek[best] = (topWeek[best] || 0) + 1; });
    const hiRow = by(done, r => N(r.points)), avgT = by(stats, s => s.avg), steady = by(stats, s => -s.sd), tw = by(Object.entries(topWeek), e => e[1]);
    const order = [...stats].sort((a, b) => b.avg - a.avg).map(s => s.t);
    showSummary(`${season} weekly scoring`, "Every team's score, every week, as a heat map: the redder the square, the bigger the week, and green means a low score. Teams are sorted by average.",
      [card("Best single week", f1(N(hiRow.points)), `${esc2(hiRow.team)}, week ${hiRow.week}`),
       card("Highest average", f1(avgT.avg), esc2(avgT.t)),
       card("Most consistent", `±${f1(steady.sd)}`, `${esc2(steady.t)} (smallest week-to-week swing)`),
       card("Most weeks as top scorer", tw[1], esc2(tw[0]))],
      box("Points by week", heat(order, weeks.map(w => "Wk " + w), (r, c) => m[r + "|" + c.slice(3)] ?? null)));
  } else if (rep === "roster") {
    const tn = teamName("team"), st = rows.filter(r => r.slot !== "BN" && r.slot !== "IR"), bn = rows.filter(r => r.slot === "BN");
    const sum = a => a.reduce((t, r) => t + N(r.fpts), 0), top = by(rows, r => N(r.fpts)), btop = bn.length ? by(bn, r => N(r.fpts)) : null;
    const items = [...rows].sort((a, b) => N(b.fpts) - N(a.fpts)).map(r => ({label: `${r.player} (${r.slot || r.pos})`, value: N(r.fpts),
      color: r.slot === "BN" ? C.mute : C.s1, tip: `${r.player}, ${r.pos} ${r.nfl_team}, ${r.slot === "BN" ? "bench" : "starting " + r.slot}: ${f1(N(r.fpts))} pts`}));
    showSummary(`${tn}: ${wk ? "week " + wk + " roster" : season + " roster"}`, `Each player's fantasy points ${wk ? "for the week" : "for the season so far"}. Blue = starters, gray = bench.`,
      [card("Starters total", f1(sum(st)), `${st.length} starters`), card("Points left on bench", f1(sum(bn)), btop ? `best: ${esc2(btop.player)} ${f1(N(btop.fpts))}` : ""),
       card("Top scorer", f1(N(top.fpts)), `${esc2(top.player)}, ${top.pos}`)],
      box("Fantasy points by player", legendHtml([[C.s1, "Starter"], [C.mute, "Bench"]]) + hbar(items, {height: 15, gap: 4})));
  } else if (rep === "matchups") {
    const tn = teamName("team");
    const g = rows.filter(r => r.status === "postevent").map(r => { const me = r.team1 === tn; const a = N(me ? r.pts1 : r.pts2), b = N(me ? r.pts2 : r.pts1);
      return {w: r.week, me: a, op: b, opp: me ? r.team2 : r.team1, m: a - b}; });
    if (!g.length) return;
    const w = g.filter(x => x.m > 0).length, l = g.filter(x => x.m < 0).length, avg = g.reduce((t, x) => t + x.me, 0) / g.length;
    const bw = by(g, x => x.m), wl = by(g, x => -x.m);
    showSummary(`${tn}, ${season} week by week`, "Every game this season. Bars above the line are wins (blue) and below are losses (red). Height is the margin.",
      [card("Record", `${w}-${l}`, `${g.length} games played`), card("Average score", f1(avg), "per week"),
       card("Biggest win", bw.m > 0 ? `+${f1(bw.m)}` : "—", bw.m > 0 ? `vs ${esc2(bw.opp)}, week ${bw.w}` : ""),
       card("Worst loss", wl.m < 0 ? f1(wl.m) : "—", wl.m < 0 ? `vs ${esc2(wl.opp)}, week ${wl.w}` : "")],
      box("Margin of victory or defeat by week", vbars(g.map(x => ({x: "Wk " + x.w, value: x.m, color: x.m >= 0 ? C.s1 : C.neg,
        tip: `Week ${x.w} vs ${x.opp}: ${ps(x.me, x.me, x.op)}–${ps(x.op, x.me, x.op)} (${x.m >= 0 ? "W" : "L"} by ${pmargin(x.me, x.op)})`})))));
  } else if (rep === "players") {
    const top = rows.slice().sort((a, b) => N(b.fpts) - N(a.fpts)), t1 = top[0];
    const pos = $("position").selectedOptions[0]?.textContent, stt = $("status").selectedOptions[0]?.textContent;
    showSummary(`${$("position").value ? pos : "Players"}: ${stt.toLowerCase()}`, `Fantasy points ${wk ? "in week " + wk : "for the season"}. The top 15 are shown in the chart and everyone is in the table below.`,
      [card("Top player", t1 ? f1(N(t1.fpts)) : "—", t1 ? `${esc2(t1.player)}, ${t1.pos} ${t1.nfl_team}` : ""), card("Players listed", rows.length, "")],
      box("Top 15 by fantasy points", hbar(top.slice(0, 15).map(r => ({label: `${r.player} (${r.pos})`, value: N(r.fpts), color: C.s1,
        tip: `${r.player}, ${r.pos} ${r.nfl_team}${r.owner ? ", " + r.owner : ""}: ${f1(N(r.fpts))}`})), {height: 15, gap: 4})));
  } else if (rep === "transactions") {
    const cnt = {}; rows.forEach(r => { const t = r.action === "drop" ? r.from : r.to; if (t && !/^(freeagents|waivers|team)$/.test(t)) cnt[t] = (cnt[t] || 0) + 1; });
    const items = Object.entries(cnt).sort((a, b) => b[1] - a[1]).map(([t, n]) => ({label: t, value: n, color: C.s1, tip: `${t}: ${n} moves`}));
    const adds = rows.filter(r => r.action === "add").length, drops = rows.filter(r => r.action === "drop").length, trades = rows.filter(r => r.tx_type === "trade").length;
    showSummary("Transactions", "Recent adds, drops and trades, newest first.",
      [card("Adds", adds, ""), card("Drops", drops, ""), card("Trade pieces", trades, ""), card("Most active", items[0] ? esc2(items[0].label) : "—", items[0] ? `${items[0].value} moves in this list` : "")],
      items.length ? box("Moves per team (in this list)", hbar(items, {valFmt: v => v})) : "");
  } else if (rep === "draft") {
    const rounds = Math.max(...rows.map(r => N(r.round))), first = rows.find(r => N(r.pick) === 1);
    const posCount = {}; rows.filter(r => N(r.round) <= 3).forEach(r => posCount[r.pos] = (posCount[r.pos] || 0) + 1);
    showSummary(`${season} draft`, "Every pick in order. The chart shows which positions went in the first 3 rounds.",
      [card("First overall pick", first ? esc2(first.player) : "—", first ? `${first.pos}, by ${esc2(first.team)}` : ""), card("Rounds", rounds, `${rows.length} picks`)],
      box("Positions taken in rounds 1–3", hbar(Object.entries(posCount).sort((a, b) => b[1] - a[1]).map(([p, n]) => ({label: p, value: n, color: C.s1})), {valFmt: v => v, labelW: 80})));
  } else if (rep === "teams") {
    const most = by(rows, r => N(r.moves));
    showSummary(`${season} teams and managers`, "Every team, who runs it, and how active they've been.",
      [card("Teams", rows.length, ""), card("Most roster moves", most.moves, `${esc2(most.team)}, ${esc2(most.manager)}`)],
      box("Roster moves this season", hbar([...rows].sort((a, b) => N(b.moves) - N(a.moves)).map(r => ({label: r.team, value: N(r.moves), color: C.s1, note: r.manager})), {valFmt: v => v})));
  } else if (rep === "settings") {
    showSummary("Scoring settings", "How many fantasy points each stat is worth in this league.", [card("Scored stats", rows.length, "")], "");
  }
}
