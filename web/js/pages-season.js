// pages-season.js - Standings 2.0, Power Rankings and Playoff Odds (all from /api/insights for the selected season).

// ============================================================ Standings 2.0
let STAND_SORT = {k: "rank", d: 1};
async function pgStandings(ctx) {
  const season = STATE.season, view = ctx.args[0] === "yahoo" ? "yahoo" : "table";
  const tabs = `<div class="pg-tabs">${segTabs("stview", [["table", "Standings"], ["yahoo", "Yahoo report and CSV"]], view, "View")}</div>`;
  const bindTabs = el => { const s = el.querySelector('[data-seg="stview"]'); if (s) s.onclick = e => { const b = e.target.closest("button[data-v]"); if (b) go2(b.dataset.v === "yahoo" ? "#/standings/yahoo" : "#/standings"); }; };
  if (view === "yahoo") return {html: pageHead({eyebrow: `Season · ${season}`, title: "Standings"}) + tabs, after: el => { bindTabs(el); showYahooReport("standings"); }};

  const r = await settle(getInsights(season));
  if (!r.ok) {   // no engine: a plain table from the scores, plus the classic report one click away
    const rows = tableFromGames(season), spots = playoffSpotsFor(season);
    const head = pageHead({eyebrow: `Season · ${season}`, title: "Standings", headline: rows.length ? `<b>${esc2(pname(rows[0].pid))}</b> leads at <b>${rows[0].w}-${rows[0].l}${rows[0].t ? "-" + rows[0].t : ""}</b>.` : ""});
    return {html: head + tabs + `<div class="gap">${unavailable(r.e, "Expected wins, luck and playoff odds")}</div>` + standingsTable(rows.map(x => ({pid: x.pid, rank: x.rank, record: x, pf: x.pf, pa: x.pa, streak: x.streak, last5: x.last5, pf_by_week: x.pfw})), {spots, season, lite: true}),
            after: el => { bindTabs(el); bindStandings(el, null); }};
  }
  const I = absorbInsights(r.v), t = [...I.teams].sort((a, b) => a.rank - b.rank), spots = I.playoff_spots;
  const lead = t[0], second = t[1], gb = second ? ((lead.record.w - second.record.w) + (second.record.l - lead.record.l)) / 2 : 0;
  const pf = by(t, x => x.pf), lucky = by(t, x => x.luck), unl = by(t, x => -x.luck), ap = by(t, x => apPct(x.allplay));
  const tied = t.filter(x => x !== lead && recPct(x.record) === recPct(lead.record)), champ = t.find(x => x.final_rank === 1);
  const tieTxt = tied.length ? `, ${tied.length > 1 ? "on points over " : "ahead of "}${tied.map(x => `<b>${esc2(pname(x.pid))}</b>`).join(" and ")}${tied.length > 1 ? "" : ` on points (${f1(lead.pf)} to ${f1(tied[0].pf)})`}` : gb > 0 ? `, ${fmt(gb, gb % 1 ? 1 : 0)} game${gb === 1 ? "" : "s"} clear` : "";
  const headline = I.finished
    ? `<b>${esc2(pname(lead.pid))}</b> (${esc2(lead.team)}) had the best record at <b>${recTxt(lead.record)}</b>${tieTxt}. ` +
      (champ ? (champ.pid === lead.pid ? `and won the title too.` : `<b>${esc2(pname(champ.pid))}</b> won the title from the ${ordinal(champ.rank)} spot.`) : "")
    : `<b>${esc2(lead.team)}</b> (${esc2(pname(lead.pid))}) leads at <b>${recTxt(lead.record)}</b>${tieTxt}. ` +
      (pf.pid !== lead.pid ? `<b>${esc2(pname(pf.pid))}</b> has scored the most points (${fmt(pf.pf, 1)}). ` : "") +
      (unl.luck < -1 ? `<b>${esc2(pname(unl.pid))}</b> is the unluckiest, ${f1(-unl.luck)} wins below expected.` : "");
  const hero = heroFig(recTxt(lead.record), `<b>${esc2(pname(lead.pid))}</b>, ${esc2(lead.team)}: best regular-season record ${I.finished ? "in " + season : "through week " + I.weeks_played}`) ;
  const tiles = `<div class="tiles">
    ${tile({label: "Most points", value: fmt(pf.pf, 1), count: pf.pf, dec: 1, sub: mname(pf.pid, 20), sparkHtml: spark(pf.pf_by_week, {label: "Points by week", tip: "Points by week"})})}
    ${tile({label: "Best all-play record", value: recTxt(ap.allplay), sub: `${mname(ap.pid, 20)}<span>${pctTxt(apPct(ap.allplay))} vs everyone</span>`, info: infoBtn("All-play", (I.how || {}).xw)})}
    ${tile({label: "Luckiest", value: signed(lucky.luck), sub: `${mname(lucky.pid, 20)}<span>wins vs expected</span>`, info: infoBtn("Luck", (I.how || {}).luck)})}
    ${tile({label: "Unluckiest", value: signed(unl.luck), sub: `${mname(unl.pid, 20)}<span>wins vs expected</span>`})}</div>`;
  return {html: pageHead({eyebrow: `Season · ${season}`, title: "Standings", headline}) + tabs + hero + tiles +
      `<div class="tbl-tools"><span class="small">${I.finished ? "Final regular-season standings" : `Through week ${I.weeks_played}`} · click a row to open the manager</span><span class="grow"></span><button class="btn ghost sm" type="button" id="stCsv">${icon("download")}Download CSV</button></div>` +
      standingsTable(t, {spots, byes: I.byes, season, seasonOver: I.finished, finished: (I.plate && I.plate.decided && +I.plate.holder_season === +season) || I.finished || undefined}) + howBox([["Expected wins (xW)", (I.how || {}).xw], ["Luck", (I.how || {}).luck], ["Playoff odds", (I.how || {}).odds]]),
    after: el => bindStandings(el, t)};
}
const apPct = r => r ? (r.w + r.t / 2) / Math.max(1, r.w + r.l + r.t) : null;
function showYahooReport(key) {
  $("tab-reports").classList.remove("hidden"); $("report").value = key; toggleFields(); go();
}
function standingsTable(rows, o) {
  const {spots, byes = 0, season, lite} = o, n = rows.length, sorted = STAND_SORT.k === "rank", over = !!o.seasonOver;
  const regDone = o.finished ?? regularSeasonFinal(season), loser = plateLosers()[season];
  const val = {rank: t => t.rank, team: t => pname(t.pid), wl: t => apPct(t.record), pf: t => t.pf, pa: t => t.pa, xw: t => t.xw, luck: t => t.luck,
               streak: t => (t.streak || "")[0] === "W" ? +t.streak.slice(1) : -(+String(t.streak || "").slice(1) || 0), po: t => (t.odds || {}).playoff,
               fin: t => -(t.final_rank ?? 99)};
  const rs = [...rows].sort((a, b) => { const x = val[STAND_SORT.k](a), y = val[STAND_SORT.k](b); return (typeof x === "string" ? x.localeCompare(y) : (x ?? -1e9) - (y ?? -1e9)) * STAND_SORT.d; });
  const cols = [["rank", "#", "num"], ["team", "Team", ""], ["wl", "W-L", "num"], ["pf", "PF", "num"], ["pa", "PA", "num"], ...(lite ? [] : [["xw", "xW", "num"], ["luck", "Luck", "num"]]),
                ["streak", "Streak", ""], ["l5", "Last 5", ""], ["trend", "PF trend", ""], ...(lite ? [] : over ? [["fin", "Playoff finish", ""]] : [["po", "Playoffs", ""]])];
  const th = cols.map(([k, l, c]) => val[k] ? `<th class="${c}${STAND_SORT.k === k ? " sorted" : ""}" data-sk="${k}" aria-sort="${STAND_SORT.k === k ? (STAND_SORT.d > 0 ? "ascending" : "descending") : "none"}" tabindex="0">${l}${STAND_SORT.k === k ? (STAND_SORT.d > 0 ? " ▲" : " ▼") : ""}</th>` : `<th class="${c}" style="cursor:default">${l}</th>`).join("");
  const body = rs.map(t => {
    const od = t.odds || {}, zone = sorted && t.rank <= byes ? "z-bye" : sorted && t.rank === n ? "z-plate" : "";
    const line = sorted && t.rank === spots && spots < n ? " pl-after" : sorted && !regDone && t.rank === n - 1 ? " pl-after plate-after" : "";
    const chips = t.final_rank === 1 ? `<span class="status-chip champ" ${tipAttr(`${season} champion`)}>Champion</span>` : over ? "" : od.clinched ? `<span class="status-chip clinched">Clinched</span>` : od.eliminated ? `<span class="status-chip elim">Elim</span>` : "";
    const bye = od.bye >= 0.999 ? `<span class="status-chip bye">Bye</span>` : "";
    const plateChip = regDone && loser === t.pid ? plateMark(plateName()) : !regDone && od.plate_clinched ? `<span class="status-chip elim" ${tipAttr(`Clinched ${inSentence(plateName())}`)}>${icon("plate", "inl")} Clinched</span>` : "";
    return `<tr class="${zone}${line}" data-pid="${esc2(t.pid)}">
      <td class="num rkcell">${sorted && t.rank === 1 ? `<span class="rank-one" aria-label="1st">1</span>` : `<span class="rankno">${t.rank}</span>`}</td>
      <td class="teamcell">${mchip(t.pid, {season, team: t.team, size: 28})}<span class="chips">${chips}${bye}${plateChip}</span></td>
      <td class="num">${recTxt(t.record)}</td><td class="num">${f1(t.pf)}</td><td class="num">${f1(t.pa)}</td>
      ${lite ? "" : `<td class="num">${f1(t.xw)}</td><td class="num">${delta(t.luck, {fmt: v => f1(v), zero: "0.0", eps: .05})}</td>`}
      <td>${streakPill(t.streak)}</td><td>${last5(t.last5)}</td><td>${spark((t.pf_by_week || []).slice(-12), {label: "Points by week", tip: `${pname(t.pid)} by week: ${(t.pf_by_week || []).filter(x => x != null).map(x => f1(x)).join(", ")}`})}</td>
      ${lite ? "" : over ? `<td class="fincell">${t.final_rank ? `<b class="tnum">${ordinal(t.final_rank)}</b> ` : ""}<span class="small">${esc2(t.playoff_result || "")}</span></td>` : `<td>${meter(od.playoff, {label: "Playoff odds", flags: oddsFlags(od, "playoff", false)})}</td>`}</tr>` +
      (line ? `<tr class="pl-row" aria-hidden="true"><td colspan="${cols.length}"><span>${line.includes("plate-after") ? (plateActiveFor(season) ? `${esc2(plateName())} line` : "Last place") : "Playoff line"}</span></td></tr>` : "") +
      (sorted && t.rank === n - 1 ? "" : "");
  }).join("");
  const key = sorted ? `<div class="zone-key">${byes ? `<span class="zk bye">Bye zone (top ${byes})</span>` : ""}<span class="zk line">Playoff line (top ${spots})</span>` +
    `<span class="zk plate">${!plateActiveFor(season) ? "Last place" : regDone ? `${esc2(plateName())}: last place in the regular season` : `${esc2(plateName())} line: last place when the regular season ends gets it`}</span></div>` : "";
  return `<div class="tablewrap st-wrap"><table class="st2"><thead><tr>${th}</tr></thead><tbody>${body}</tbody></table></div>${key}`;
}
function bindStandings(el, rows) {
  const tbl = el.querySelector("table.st2"); if (!tbl) return;
  tbl.tBodies[0].addEventListener("click", e => { if (e.target.closest("a")) return; const tr = e.target.closest("tr[data-pid]"); if (tr) go2(profileHref(tr.dataset.pid)); });
  const sortBy = k => { STAND_SORT = {k, d: STAND_SORT.k === k ? -STAND_SORT.d : (k === "rank" || k === "team" || k === "pa" ? 1 : -1)}; rerender(); };
  tbl.tHead.addEventListener("click", e => { const th = e.target.closest("th[data-sk]"); if (th) sortBy(th.dataset.sk); });
  tbl.tHead.addEventListener("keydown", e => { const th = e.target.closest("th[data-sk]"); if (th && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); sortBy(th.dataset.sk); } });
  const csv = el.querySelector("#stCsv");
  if (csv && rows) csv.onclick = () => downloadRows(`standings-${STATE.season}.csv`,
    ["rank", "manager", "team", "W", "L", "T", "PF", "PA", "xW", "luck", "streak", "last5", "playoff_odds", "bye_odds", "title_odds", "playoff_finish", "playoff_result"],
    rows.map(t => [t.rank, pname(t.pid), t.team, t.record.w, t.record.l, t.record.t, t.pf, t.pa, t.xw, t.luck, t.streak, (t.last5 || []).join(""), (t.odds || {}).playoff, (t.odds || {}).bye, (t.odds || {}).title, t.final_rank ?? "", t.playoff_result || ""]));
}
function downloadRows(name, cols, rows) {
  const q = v => { const s = String(v ?? ""); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([[cols.map(q).join(","), ...rows.map(r => r.map(q).join(","))].join("\r\n")], {type: "text/csv"}));
  a.download = name; a.click();
}

// ============================================================ Power Rankings
let POWER_SEL = null;
async function pgPower() {
  const season = STATE.season, r = await settle(getInsights(season));
  const head0 = pageHead({eyebrow: `Season · ${season}`, title: "Power Rankings"});
  if (!r.ok) return head0 + unavailable(r.e, "Power rankings");
  const I = absorbInsights(r.v), t = I.teams.filter(x => x.power).sort((a, b) => a.power.rank - b.power.rank);
  if (!t.length) return head0 + stateBox("No power rankings yet", "They start after week 1.");
  if (!POWER_SEL || !t.some(x => x.pid === POWER_SEL)) POWER_SEL = t[0].pid;   // the chart opens on the #1 team
  const mv = t.map(x => ({x, d: (x.power.prev_rank ?? x.power.rank) - x.power.rank})), up = by(mv, m => m.d), dn = by(mv, m => -m.d);
  const headline = `<b>${esc2(pname(t[0].pid))}</b> is #1${t[0].power.prev_rank === 1 ? " again" : t[0].power.prev_rank ? `, up from #${t[0].power.prev_rank}` : ""}. ` +
    (up && up.d > 0 ? `<b>${esc2(pname(up.x.pid))}</b> climbs ${up.d} to #${up.x.power.rank}` : "") + (dn && dn.d < 0 ? `${up && up.d > 0 ? "; " : ""}<b>${esc2(pname(dn.x.pid))}</b> drops ${-dn.d} to #${dn.x.power.rank}.` : up && up.d > 0 ? "." : "");
  let tier = null, list = "";
  for (const x of t) {
    if (x.power.tier !== tier) { tier = x.power.tier; list += tierBand(tier, tier === 1 ? "Contenders" : ""); }
    const d = (x.power.prev_rank ?? x.power.rank) - x.power.rank;
    list += `<div class="pr-row${x.pid === POWER_SEL ? " sel" : ""}" data-pid="${esc2(x.pid)}">
      <span class="rankno big">${x.power.rank}</span><span class="pr-mv">${delta(x.power.prev_rank != null ? d : null)}</span>
      <div class="pr-who">${mchip(x.pid, {season, team: x.team, size: 40})}</div>
      <div class="pr-mid"><p class="pr-blurb">${esc2(x.power.blurb || "")}</p><div class="pr-meta"><span class="tnum">${recTxt(x.record)}</span><span>${f1(x.pf)} PF</span>${last5(x.last5)}</div></div>
      <div class="pr-score" ${tipAttr("Power score: 0 to 100")}><span class="tnum">${Math.round(100 * x.power.score)}</span><small>score</small></div>
      <button class="icon-btn pr-hl" type="button" data-hl="${esc2(x.pid)}" aria-pressed="${x.pid === POWER_SEL}" aria-label="Highlight ${esc2(pname(x.pid))} in the chart" ${tipAttr(x.pid === POWER_SEL ? "Highlighted in the chart" : "Highlight in the chart")}>${icon("power")}</button></div>`;
  }
  const hist = I.power_history || [], weeks = hist.map(h => h.week), ranks = {};
  I.teams.forEach(x => ranks[x.pid] = hist.map(h => h.ranks[x.pid] ?? null));
  const bump = hist.length > 1 ? `<section class="panel chart-panel"><div class="panel-h"><h2>Rank by week</h2><span class="sub-t">Gold: ${esc2(pname(POWER_SEL))}. Hover a line, or use the chart button on a row.</span></div><div class="chart-scroll">${bumpChart(weeks, ranks, {sel: POWER_SEL, key: season})}</div>
     <details class="how tableview"><summary>Show as a table</summary><div class="how-body"><div class="tablewrap" style="max-height:none"><table><thead><tr><th>Manager</th>${weeks.map(w => `<th class="num">Wk ${w}</th>`).join("")}</tr></thead><tbody>${
       t.map(x => `<tr><td>${mname(x.pid, 20)}</td>${ranks[x.pid].map(rk => `<td class="num">${rk ?? "—"}</td>`).join("")}</tr>`).join("")}</tbody></table></div></div></details></section>` : "";
  return {html: pageHead({eyebrow: `Season · ${season} · Week ${I.weeks_played}`, title: "Power Rankings", headline}) + `<div class="pr-list">${list}</div>` + bump + howBox([["Power score", (I.how || {}).power]]),
    after: el => el.querySelectorAll("[data-hl]").forEach(b => b.onclick = () => { POWER_SEL = b.dataset.hl; rerender(); })};
}

// ============================================================ Playoff Odds
async function pgOdds() {
  const season = STATE.season, r = await settle(getInsights(season));
  const head0 = pageHead({eyebrow: `Season · ${season}`, title: "Playoff Odds"});
  if (!r.ok) return head0 + unavailable(r.e, "Playoff odds");
  const I = absorbInsights(r.v), spots = I.playoff_spots, od = x => x.odds || {}, pn = (I.plate && I.plate.name) || plateName();
  const plateOn = I.plate ? I.plate.active !== false : plateActiveFor(season), lastCol = plateOn ? `${pn} odds` : "Last place";
  // once a playoff team has been knocked out, the page is about who can still win the title
  const inPO = !I.finished && I.teams.some(x => od(x).clinched && od(x).title_out);
  const t = [...I.teams].sort((a, b) => (od(b).playoff ?? 0) - (od(a).playoff ?? 0) || (inPO ? (od(b).title ?? 0) - (od(a).title ?? 0) : 0) || a.rank - b.rank);
  const left = t.filter(x => od(x).clinched && !od(x).title_out), ko = t.filter(x => od(x).clinched && od(x).title_out);
  const cl = t.filter(x => od(x).clinched), el = t.filter(x => od(x).eliminated), open = t.filter(x => !od(x).clinched && !od(x).eliminated);
  const fav = by(t, x => od(x).title ?? 0), swing = by(t.filter(x => od(x).prev_playoff != null), x => Math.abs(od(x).playoff - od(x).prev_playoff));
  const champ = I.finished ? I.teams.find(x => x.final_rank === 1) || I.teams.find(x => od(x).title >= .999) : null;
  const headline = I.finished ? `${champ ? `<b>${esc2(pname(champ.pid))}</b> won the ${season} title. ` : ""}The playoff field was ${t.filter(x => od(x).playoff >= .999).map(x => `<b>${esc2(pname(x.pid))}</b>`).join(", ")}.`
    : inPO ? `${left.map(x => `<b>${esc2(pname(x.pid))}</b>`).join(", ").replace(/, (?=[^,]*$)/, " and ")} can still win the title.${left.length > 1 && fav ? ` Favorite: <b>${esc2(pname(fav.pid))}</b> (${oddsTxt(od(fav).title, oddsFlags(od(fav), "title", false))}).` : ""}`
    : `${cl.length ? `${cl.map(x => `<b>${esc2(pname(x.pid))}</b>`).join(", ")} ${cl.length > 1 ? "have" : "has"} clinched. ` : ""}${open.length ? `${plural(open.length, "team")} still alive for ${Math.max(0, spots - cl.length)} spot${spots - cl.length === 1 ? "" : "s"}` : ""}${el.length ? `; ${plural(el.length, "team")} out` : ""}.` +
      (fav ? ` Title favorite: <b>${esc2(pname(fav.pid))}</b> (${oddsTxt(od(fav).title, oddsFlags(od(fav), "title", false))}).` : "");
  const fmtSeg = segTabs("oddsfmt", [["pct", "Percent"], ["american", "American odds"]], STATE.oddsFmt, "Odds format");
  const hero = champ ? `<div class="outcome">${avatar(champ.pid, 56, {champ: true})}<div><div class="oc-k">${season} champion</div><div class="oc-n">${esc2(pname(champ.pid))} won the ${season} title</div>${mchip(champ.pid, {season, team: champ.team, size: 24})}</div></div>`
    : fav ? heroFig(oddsTxt(od(fav).title, oddsFlags(od(fav), "title", false)), `<b>${esc2(pname(fav.pid))}</b> to win the title`) : "";
  const made = t.filter(x => od(x).playoff >= .999), missed = t.filter(x => od(x).playoff < .999), ru = I.teams.find(x => x.final_rank === 2);
  const tiles = I.finished ? `<div class="tiles">
    ${tile({label: "Made the playoffs", value: String(made.length), sub: `<span class="avrow">${made.map(x => avatar(x.pid, 24, {label: true})).join("")}</span>`})}
    ${tile({label: "Missed the playoffs", value: String(missed.length), sub: `<span class="avrow">${missed.map(x => avatar(x.pid, 24, {label: true})).join("")}</span>`})}
    ${ru ? tile({label: "Runner-up", value: esc2(pname(ru.pid)), sub: `${esc2(ru.team)}<span>${esc2(ru.playoff_result || "Lost final")}</span>`}) : ""}</div>` : inPO ? `<div class="tiles">
    ${[["Still alive", left], ["Knocked out", ko], ["Missed the playoffs", el]].map(([label, g]) => tile({label, value: String(g.length), sub: `<span class="avrow">${g.map(x => avatar(x.pid, 24, {label: true})).join("")}</span>`})).join("")}</div>` : `<div class="tiles">
    ${tile({label: "Clinched", value: String(cl.length), sub: cl.length ? `<span class="avrow">${cl.map(x => avatar(x.pid, 24, {label: true})).join("")}</span>` : "Nobody yet"})}
    ${tile({label: "Still alive", value: String(open.length), sub: `<span class="avrow">${open.map(x => avatar(x.pid, 24, {label: true})).join("")}</span><span>for ${Math.max(0, spots - cl.length)} spot${spots - cl.length === 1 ? "" : "s"}</span>`})}
    ${tile({label: "Eliminated", value: String(el.length), sub: el.length ? `<span class="avrow">${el.map(x => avatar(x.pid, 24, {label: true})).join("")}</span>` : "Everyone's alive"})}
    ${swing ? tile({label: "Biggest swing this week", value: `${od(swing).playoff >= od(swing).prev_playoff ? "+" : MINUS}${Math.round(100 * Math.abs(od(swing).playoff - od(swing).prev_playoff))} pts`, sub: `${mname(swing.pid, 20)}<span>${oddsView(od(swing).prev_playoff).pct} to ${oddsView(od(swing).playoff, oddsFlags(od(swing), "playoff", I.finished)).pct}</span>`}) : ""}</div>`;
  const rows = t.map(x => { const o = od(x), ch = o.prev_playoff != null ? Math.round(100 * (o.playoff - o.prev_playoff)) : null;
    return `<tr><td>${mchip(x.pid, {season, team: x.team, size: 28})}</td><td class="num">${recTxt(x.record)}</td><td>${inPO && o.clinched ? (o.title_out ? `<span class="status-chip elim" ${tipAttr("Knocked out of the playoffs")}>Out</span>` : `<span class="status-chip clinched" ${tipAttr("Can still win the title")}>Alive</span>`) : statusChips(o)}</td>
      <td>${meter(o.playoff, {label: "Make the playoffs", flags: oddsFlags(o, "playoff", I.finished)})}</td>${I.finished ? "" : `<td class="num">${delta(ch, {fmt: v => v, zero: "0"})}</td>`}
      ${I.byes ? `<td>${meter(o.bye, {label: "Earn a bye", flags: oddsFlags(o, "bye", I.finished)})}</td>` : ""}<td>${meter(o.title, {label: "Win the title", flags: oddsFlags(o, "title", I.finished)})}</td>
      <td class="platecell">${o.plate_clinched ? `<span class="status-chip elim" ${tipAttr(plateOn ? `Clinched ${inSentence(pn)}: will finish last` : "Will finish last")}>${plateOn ? icon("plate", "inl") + " " : ""}Clinched</span>` : o.plate_safe ? `<span class="status-chip clinched" ${tipAttr(plateOn ? `Can't finish last: safe from ${inSentence(pn)}` : "Can't finish last")}>Safe</span>` : meter(o.last, {label: lastCol, tone: "bad", flags: oddsFlags(o, "last", I.finished)})}</td>
      <td>${o.seed_dist ? seedBars(o.seed_dist, spots, {name: pname(x.pid)}) : ""}</td></tr>`; }).join("");
  const table = `<div class="tablewrap odds-wrap"><table class="odds"><thead><tr><th>Team</th><th class="num">W-L</th><th></th><th>Playoffs</th>${I.finished ? "" : `<th class="num">Change</th>`}${I.byes ? "<th>Bye</th>" : ""}<th>Title</th><th>${esc2(lastCol)} ${plateOn ? infoBtn(pn, (I.plate && I.plate.text) || PLATE_TEXT) : ""}</th><th>Seed chances (1–${spots}, out)</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  const hist = I.odds_history || [];
  const mult = hist.length > 1 ? `<section class="panel chart-panel"><div class="panel-h"><h2>Playoff odds by week</h2><span class="sub-t">Gold line = clinched</span></div>${oddsMultiples(hist, t.map(x => x.pid), {flags: Object.fromEntries(t.map(x => [x.pid, oddsFlags(od(x), "playoff", I.finished)]))})}</section>` : "";
  return {html: pageHead({eyebrow: `Season · ${season} · ${I.finished ? "Final" : "After week " + I.weeks_played}`, title: "Playoff Odds", headline, actions: fmtSeg}) + hero + tiles + table + mult + howBox([["Playoff odds", (I.how || {}).odds]]),
    after: el => { const s = el.querySelector('[data-seg="oddsfmt"]'); if (s) s.onclick = e => { const b = e.target.closest("button[data-v]"); if (b) { STATE.oddsFmt = b.dataset.v; store.set("oddsFmt", STATE.oddsFmt); rerender(); } }; }};
}
