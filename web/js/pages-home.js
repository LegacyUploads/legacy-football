// pages-home.js - Home ("League HQ"): masthead, score strip, The Weekly teaser, playoff picture, stat tiles,
// mini standings, power movers, "Did you know?", on this day, records watch, champions.
// Works with whatever data exists: history always; /api/insights, /api/weekly and /api/trophies when the engine has them.

async function pgHome() {
  const season = STATE.season, week = resolveWeek(season), si = seasonInfo(season) || {};
  const [ins, wk, tro] = await Promise.all([settle(getInsights(season)), settle(getWeekly(season, week, STATE.tone)), settle(getTrophies())]);
  const I = ins.ok ? absorbInsights(ins.v) : null, W = wk.ok ? wk.v : null, T = tro.ok ? tro.v : null;
  const games = await weekScoreboard(season, week, W);
  const final = W ? W.final !== false : games.length ? games.every(g => g.final !== false) : true;
  const lg = LEAGUES.find(r => r.league_key === anchorLeague()) || {};
  const nTeams = new Set(gamesOf(season).flatMap(g => [g.a, g.b])).size || lg.teams || "";
  const spots = I ? I.playoff_spots : playoffSpotsFor(season), finished = I ? I.finished : !!si.finished;
  const years = seasonNums(), yearNo = years.indexOf(+season) + 1;

  // ---- masthead
  const chips = [`${nTeams} teams`, `Year ${yearNo || years.length}`, `${spots}-team playoff`, finished ? "Season complete" : `Through week ${lastFinalWeek(season) || "—"}`];
  const head = `<header class="masthead">
    <div class="ttl-wrap"><div class="eyebrow">${esc2(`${season} season · Week ${week} · ${final ? "Final" : "In progress"}`)}</div>
      <h1>${esc2(lg.name || (H.seasons[H.seasons.length - 1] || {}).name || "Your league")}</h1>
      <div class="meta">${chips.map(c => `<span class="metachip">${esc2(c)}</span>`).join("")}</div></div>
    <div class="actions"><a class="btn ghost" href="#/weekly/${season}/${week}">${icon("news")}Read The Weekly</a>
      <button class="btn primary" type="button" data-bcast>${icon("cast")}Broadcast week ${week}</button></div></header>`;

  const banner = rosterBannerSlot(W) + stakesLine((W && W.purse) || (I && I.purse), season, week);
  const strip = `<section class="hq-strip" aria-label="Week ${week} scores">${scoreStrip(games, {href: `#/scoreboard`})}</section>`;

  // ---- row A: The Weekly teaser | playoff picture (off-season: champion spotlight)
  const champ = champions().slice(-1)[0];
  const rowA = finished && champ && +champ.season === +season
    ? `<div class="c8">${championSpotlight(champ, T)}</div><div class="c4">${finalStandingsPanel(season)}</div>`
    : `<div class="c8">${weeklyTeaser(W, games, season, week)}</div><div class="c4">${playoffPicturePanel(I, season, spots)}</div>`;

  // ---- row B: stat tiles
  const rowB = `<div class="c12 tiles">${weekTiles(games, W, season)}</div>`;

  // ---- row C: mini standings | power movers
  const rowC = `<div class="c7">${miniStandings(I, season, spots)}</div><div class="c5">${powerMovers(I)}</div>`;

  // ---- row D: did you know
  const facts = didYouKnow(I, season);
  const rowD = facts.length ? `<div class="c12"><h2 class="sec-h">Did you know?</h2><div class="facts3">${facts.map(f => `<a class="fact" href="${f.href}"><div class="f-k">${avatar(f.pid, 24)}${esc2(f.k)}</div><p class="f-t">${f.t}</p></a>`).join("")}</div></div>` : "";

  // ---- row E: on this day | records watch
  const pc = plateCard(W, I, season);
  const rowE = pc ? `<div class="c4">${onThisDay(W, season, week)}</div><div class="c4">${recordsWatch(W, season)}</div><div class="c4">${pc}</div>`
                  : `<div class="c6">${onThisDay(W, season, week)}</div><div class="c6">${recordsWatch(W, season)}</div>`;

  // ---- row F: champion banner, most titles, a game we still talk about
  const rowF = `<div class="c4">${champBanner(champ)}</div><div class="c4">${mostTitles()}</div><div class="c4">${talkAboutGame(T)}</div>`;

  return {html: head + banner + strip + `<div class="hq">${rowA}${rowB}${rowC}${rowD}${rowE}${rowF}</div>`,
          after: el => { bindBroadcastButtons(el, season, week); bindRosterBanner(el, W); }};
}
function bindBroadcastButtons(el, season, week) { el.querySelectorAll("[data-bcast]").forEach(b => b.onclick = () => openBroadcast(season, week)); }

// ---------------------------------------------------------------- row A pieces
function weeklyTeaser(W, games, season, week) {
  const href = `#/weekly/${season}/${week}`;
  const all = games.filter(g => g.final !== false).flatMap(g => [{pid: g.a, pts: g.ap}, {pid: g.b, pts: g.bp}]);
  const plot = all.length ? `<div class="teaser-plot" aria-label="Every score this week">${stripPlot(all, median(all.map(s => s.pts)), {frac: .62, H: 104})}</div>` : "";
  if (W && W.headline) {
    const facts = (W.awards || []).slice(0, 6).map(a => `<li><span class="lf-k">${esc2(a.name)}</span><span class="lf-v">${mname(a.pid, 20, false)} <b>${esc2(awardVal(a.value))}</b></span><span class="lf-c">${esc2(a.context || "")}</span></li>`).join("");
    return `<a class="panel teaser" href="${href}"><div class="teaser-k">${icon("news")}The Weekly · Week ${week}</div>
      <h2 class="teaser-h">${esc2(W.headline)}</h2><p class="teaser-l">${esc2(W.lede || "")}</p>${plot}<ul class="labeled">${facts}</ul>
      <span class="teaser-go">Read the full recap</span></a>`;
  }
  // no recap yet: the same idea from the scores alone
  const done = games.filter(g => g.final !== false);
  if (!done.length) return panel("The Weekly", stateBox("No final scores yet", `Week ${week} is still being played. Pick an earlier week in the top bar.`));
  const sc = done.flatMap(g => [{pid: g.a, p: g.ap, o: g.b, op: g.bp}, {pid: g.b, p: g.bp, o: g.a, op: g.ap}]);
  const hi = by(sc, s => s.p), lo = by(sc, s => -s.p), close = by(done, g => -Math.abs(g.ap - g.bp)), blow = by(done, g => Math.abs(g.ap - g.bp));
  const w = g => g.ap >= g.bp ? [g.a, g.b] : [g.b, g.a];
  return `<a class="panel teaser" href="${href}"><div class="teaser-k">${icon("news")}The Weekly · Week ${week}</div>
    <h2 class="teaser-h">${esc2(`${pname(hi.pid)} leads the week with ${f1(hi.p)}`)}</h2>${plot}
    <ul class="labeled">
      <li><span class="lf-k">Top score</span><span class="lf-v">${mname(hi.pid, 20, false)} <b>${f1(hi.p)}</b></span><span class="lf-c">vs ${esc2(pname(hi.o))} (${f1(hi.op)})</span></li>
      <li><span class="lf-k">Closest game</span><span class="lf-v">${mname(w(close)[0], 20, false)} <b>by ${pmargin(close.ap, close.bp)}</b></span><span class="lf-c">over ${esc2(pname(w(close)[1]))}</span></li>
      <li><span class="lf-k">Lowest score</span><span class="lf-v">${mname(lo.pid, 20, false)} <b>${f1(lo.p)}</b></span><span class="lf-c">${lo.p < lo.op ? "lost" : "won anyway"} vs ${esc2(pname(lo.o))}</span></li>
    </ul><span class="teaser-go">Open The Weekly</span></a>`;
}
function playoffPicturePanel(I, season, spots) {
  if (!I) {
    const rows = tableFromGames(season).slice(0, spots + 2);
    if (!rows.length) return panel("Playoff picture", stateBox("No games yet", "Standings appear after week 1."));
    return panel("Playoff picture", `<div class="lrows">${rows.map((r, i) => `${i === spots ? `<div class="pline"><span>Playoff line</span></div>` : ""}<div class="lrow">${mchip(r.pid, {season, size: 28})}<span class="end"><b class="tnum">${r.w}-${r.l}${r.t ? "-" + r.t : ""}</b></span></div>`).join("")}</div>
      <p class="note">Playoff odds arrive with the 1.4 stats engine.</p>`, {link: ["#/standings", "Standings"]});
  }
  const t = [...I.teams].sort((a, b) => a.rank - b.rank), od = x => x.odds || {};
  const cl = t.filter(x => od(x).clinched), inPos = t.filter(x => !od(x).clinched && !od(x).eliminated && x.rank <= spots);
  const bub = t.filter(x => !od(x).clinched && !od(x).eliminated && x.rank > spots).slice(0, 3), el = t.filter(x => od(x).eliminated);
  const row = x => `<div class="lrow">${mchip(x.pid, {season, team: x.team, size: 28})}<span class="end">${meter(od(x).playoff, {label: "Playoff odds", flags: oddsFlags(od(x), "playoff", I.finished)})}</span></div>`;
  const grp = (name, list) => list.length ? `<div class="lgroup">${esc2(name)}</div>${list.map(row).join("")}` : "";
  return panel("Playoff picture", `<div class="lrows">${grp("Clinched", cl)}${grp("In position", inPos)}${grp("On the bubble", bub)}</div>` +
    (el.length ? `<p class="note">${plural(el.length, "team")} eliminated: ${el.map(x => esc2(pname(x.pid))).join(", ")}.</p>` : ""),
    {link: ["#/odds", "Playoff odds"], info: infoBtn("Playoff odds", (I.how || {}).odds)});
}
function championSpotlight(champ, T) {
  const c = T && T.champions ? T.champions.find(x => +x.season === +champ.season) : null;
  const fin = H.finishes.filter(f => +f.season === +champ.season && f.pid === champ.pid)[0];
  const co = coChampion(champ.season);
  const ru = co ? `Split the title with ${esc2(pname(co))}.` : c && c.runner_up ? `Beat ${esc2(pname(c.runner_up))} in the final.` : "";
  return `<a class="panel spotlight" href="${profileHref(champ.pid)}" style="--c:${idColor(champ.pid)}">${avatar(champ.pid, 96, {champ: true})}
    <div><div class="teaser-k">${champ.season} ${co ? "co-champion" : "champion"}</div><h2 class="teaser-h">${esc2(pname(champ.pid))}</h2>
    <p class="teaser-l">${esc2(champ.team || (fin || {}).team || "")}. ${ru} ${titlesOf(champ.pid) > 1 ? `Title number ${titlesOf(champ.pid)}.` : "First title."}</p></div></a>`;
}
function finalStandingsPanel(season) {
  const fs = H.finishes.filter(f => +f.season === +season && f.rank).sort((a, b) => a.rank - b.rank).slice(0, 6);
  return panel(`${season} final standings`, `<div class="lrows">${fs.map(f => `<div class="lrow">${mchip(f.pid, {season, team: f.team})}<span class="end"><b class="tnum">${ordinal(f.rank)}</b></span></div>`).join("")}</div>`, {link: ["#/trophies", "Hall of Champions"]});
}
const titlesOf = pid => champions().filter(c => c.pid === pid).length;

// ---------------------------------------------------------------- row B
function weekTiles(games, W, season) {
  const done = games.filter(g => g.final !== false);
  if (!done.length) return `<div class="c12">${stateBox("No final scores for this week yet", "The tiles fill in when the week's games are final.")}</div>`;
  const sc = done.flatMap(g => [{pid: g.a, p: g.ap, o: g.b, op: g.bp, g}, {pid: g.b, p: g.bp, o: g.a, op: g.ap, g}]);
  const hi = by(sc, s => s.p), close = by(done, g => -Math.abs(g.ap - g.bp));
  const winner = g => g.ap >= g.bp ? {w: g.a, wp: g.ap, l: g.b, lp: g.bp, wwp: g.a_wp} : {w: g.b, wp: g.bp, l: g.a, lp: g.ap, wwp: g.b_wp};
  const cw = winner(close);
  const t1 = tile({label: "Top score", value: f1(hi.p), count: hi.p, dec: 1, sub: `${mname(hi.pid, 20)}<span>vs ${esc2(pname(hi.o))}</span>`});
  const t2 = tile({label: "Closest game", value: close.ap === close.bp ? "Tie" : pmargin(close.ap, close.bp), sub: `<span class="duo">${avatar(cw.w, 24)}${avatar(cw.l, 24)}</span><span>${esc2(pname(cw.w))} ${ps(cw.wp, cw.wp, cw.lp)} – ${esc2(pname(cw.l))} ${ps(cw.lp, cw.wp, cw.lp)}</span>`});
  const withWp = done.filter(g => { const p = winner(g).wwp; return p != null && p > 0 && p < 1; });
  let t3;
  if (withWp.length) {
    const up = by(withWp, g => -winner(g).wwp), u = winner(up);
    t3 = tile({label: "Biggest upset", value: STATE.oddsFmt === "american" ? american(u.wwp) : pctTxt(u.wwp), sub: `${mname(u.w, 20)}<span>beat ${esc2(pname(u.l))}, pre-game chance</span>`});
  } else {
    const bl = by(done, g => Math.abs(g.ap - g.bp)), b = winner(bl);
    t3 = tile({label: "Biggest blowout", value: f1(Math.abs(bl.ap - bl.bp)), sub: `${mname(b.w, 20)}<span>over ${esc2(pname(b.l))}</span>`});
  }
  const award = W && (W.awards || []).find(a => /self|bench/i.test(a.id || ""));
  let t4;
  if (award) t4 = tile({label: award.name, value: esc2(awardVal(award.value)), sub: `${mname(award.pid, 20)}<span>${esc2(award.context || "")}</span>`});
  else {
    const wins = done.map(winner), luck = by(wins, x => -x.wp);
    t4 = tile({label: "Luckiest win", value: f1(luck.wp), sub: `${mname(luck.w, 20)}<span>the week's lowest winning score</span>`});
  }
  return t1 + t2 + t3 + t4;
}

// ---------------------------------------------------------------- row C
function miniStandings(I, season, spots) {
  const rows = I ? [...I.teams].sort((a, b) => a.rank - b.rank).map(t => ({pid: t.pid, team: t.team, rank: t.rank, rec: t.record, pf: t.pf, streak: t.streak, p: (t.odds || {}).playoff, f: oddsFlags(t.odds, "playoff", I.finished)}))
                 : tableFromGames(season).map(r => ({pid: r.pid, rank: r.rank, rec: r, pf: r.pf, streak: r.streak, p: null}));
  if (!rows.length) return panel("Standings", stateBox("No games yet", "Standings appear after week 1."));
  const body = rows.map(r => `<tr class="${r.rank === spots ? "pl-after" : ""}"><td class="num rk">${r.rank}</td><td>${mchip(r.pid, {season, team: r.team, size: 24})}</td>
    <td class="num">${recTxt(r.rec)}</td><td class="num">${f1(r.pf)}</td><td>${streakPill(r.streak)}</td>${I ? `<td>${meter(r.p, {label: "Playoff odds", flags: r.f})}</td>` : ""}</tr>`).join("");
  return panel("Standings", `<div class="mini-tbl"><table><thead><tr><th class="num">#</th><th>Team</th><th class="num">W-L</th><th class="num">PF</th><th>Streak</th>${I ? "<th>Playoffs</th>" : ""}</tr></thead><tbody>${body}</tbody></table></div>
    <p class="note pl-note">Dashed line: playoff cut (${spots} teams).</p>`, {link: ["#/standings", "Full standings"], cls: "flush"});
}
function powerMovers(I) {
  if (!I || !I.teams.some(t => t.power)) return panel("Power movers", stateBox("Power rankings aren't available yet", "They arrive with the 1.4 stats engine."));
  const mv = I.teams.filter(t => t.power).map(t => ({t, d: (t.power.prev_rank || t.power.rank) - t.power.rank}));
  const up = by(mv, x => x.d), down = by(mv, x => -x.d);
  const hist = I.power_history || [];
  const one = (x, kind) => {
    if (!x || (kind === "up" ? x.d <= 0 : x.d >= 0)) return `<div class="mover"><p class="note">${kind === "up" ? "Nobody climbed this week." : "Nobody slipped this week."}</p></div>`;
    const ranks = hist.map(h => h.ranks[x.t.pid] ?? null);
    return `<a class="mover" href="${profileHref(x.t.pid)}"><div class="mv-top">${mchip(x.t.pid, {team: x.t.team, size: 40, link: false})}<span class="mv-d ${kind}">${kind === "up" ? "▲" : "▼"}${Math.abs(x.d)}</span></div>
      <div class="mv-b"><span class="small">Now #${x.t.power.rank}, was #${x.t.power.prev_rank}</span>${spark(ranks, {invert: true, min: 1, max: I.teams.length, label: "Power rank by week", tip: `${pname(x.t.pid)} power rank by week: ${ranks.filter(r => r != null).join(", ")}`})}</div>
      ${x.t.power.blurb ? `<p class="mv-blurb">${esc2(x.t.power.blurb)}</p>` : ""}</a>`;
  };
  return panel("Power movers", `<div class="movers">${one(up, "up")}${one(down, "down")}</div>`, {link: ["#/power", "Power Rankings"]});
}

// ---------------------------------------------------------------- row D
function didYouKnow(I, season) {
  const ap = allPlayFor(season), rows = Object.values(ap);
  if (rows.length < 4) return [];
  const teams = I ? I.teams.map(t => ({pid: t.pid, rank: t.rank, pf: t.pf, luck: t.luck, xw: t.xw, ap: t.allplay})) :
    tableFromGames(season).map(r => ({pid: r.pid, rank: r.rank, pf: r.pf, luck: ap[r.pid]?.luck, xw: ap[r.pid]?.xw, ap: ap[r.pid] && {w: ap[r.pid].apw, l: ap[r.pid].apl, t: ap[r.pid].apt}}));
  const pfRank = {}; [...teams].sort((a, b) => b.pf - a.pf).forEach((t, i) => pfRank[t.pid] = i + 1);
  const out = [];
  const gap = by(teams, t => t.rank - pfRank[t.pid]);
  if (gap && gap.rank - pfRank[gap.pid] >= 2) out.push({pid: gap.pid, k: "Points vs standings", href: "#/luck",
    t: `<b>${esc2(pname(gap.pid))}</b> is ${ordinal(pfRank[gap.pid])} in points scored but ${ordinal(gap.rank)} in the standings.`});
  const lucky = by(teams.filter(t => t.luck != null), t => t.luck);
  if (lucky && lucky.luck > 0.5) out.push({pid: lucky.pid, k: "Luckiest record", href: "#/luck",
    t: `<b>${esc2(pname(lucky.pid))}</b> has ${f1(lucky.luck)} more wins than the scores deserve (${f1(lucky.xw)} expected).`});
  const unl = by(teams.filter(t => t.luck != null), t => -t.luck);
  if (out.length < 2 && unl && unl.luck < -0.5) out.push({pid: unl.pid, k: "Unluckiest record", href: "#/luck",
    t: `<b>${esc2(pname(unl.pid))}</b> is ${f1(-unl.luck)} wins short of what the scores deserve.`});
  const best = by(teams.filter(t => t.ap), t => (t.ap.w + t.ap.t / 2) / Math.max(1, t.ap.w + t.ap.l + t.ap.t));
  if (best) out.push({pid: best.pid, k: "All-play leader", href: "#/luck",
    t: `Playing everyone every week, <b>${esc2(pname(best.pid))}</b> would be <b>${recTxt(best.ap)}</b>.`});
  return out.slice(0, 3);
}

// ---------------------------------------------------------------- row E
function onThisDay(W, season, week) {
  if (W && W.on_this_day && W.on_this_day.text) return panel("On this day", `<div class="otd"><span class="otd-y">${esc2(W.on_this_day.season)}</span><p>${esc2(W.on_this_day.text)}</p></div>`, {sub: `Week ${week} in past seasons`});
  const past = H.games.filter(g => g.week === +week && g.season < +season);
  if (!past.length) return panel("On this day", stateBox("Nothing to look back on yet", "This is the first season on record for this week."), {sub: `Week ${week}`});
  const hi = by(past.flatMap(g => [{g, pid: g.a, p: g.ap, o: g.b, op: g.bp}, {g, pid: g.b, p: g.bp, o: g.a, op: g.ap}]), s => s.p);
  return panel("On this day", `<div class="otd"><span class="otd-y">${hi.g.season}</span><p><b>${esc2(pname(hi.pid))}</b> put up <b>${f1(hi.p)}</b> against ${esc2(pname(hi.o))} (${f1(hi.op)}), the best week ${week} score on record.</p></div>`, {sub: `Week ${week} in past seasons`});
}
function recordsWatch(W, season) {
  if (W && W.records_watch && W.records_watch.length)
    return panel("Records watch", `<div class="lrows">${W.records_watch.slice(0, 4).map(r => `<div class="lrow rw">${r.pid ? avatar(r.pid, 28) : ""}<p>${esc2(r.text)}</p></div>`).join("")}</div>`, {link: ["#/records", "Record Book"]});
  const all = H.games.flatMap(g => [{g, pid: g.a, p: g.ap}, {g, pid: g.b, p: g.bp}]), rec = by(all, s => s.p);
  const cur = all.filter(s => s.g.season === +season), hi = by(cur, s => s.p);
  if (!rec || !hi) return panel("Records watch", stateBox("No records yet", "Records appear once games are played."));
  return panel("Records watch", `<div class="lrows">
    <div class="lrow rw">${avatar(hi.pid, 28)}<p>Season high: <b>${esc2(pname(hi.pid))} ${f1(hi.p)}</b> in week ${hi.g.week}. ${hi === rec ? "That's the all-time record." : `The all-time record is ${f1(rec.p)} (${esc2(pname(rec.pid))}, ${rec.g.season}), ${f1(rec.p - hi.p)} away.`}</p></div></div>`, {link: ["#/records", "Record Book"]});
}

// The Plate: who has it now, and late in the regular season, who's closest to getting it next
function plateWatchRows(W, I, season) {
  if (W && W.plate_watch && (W.plate_watch.teams || []).length) return {rows: W.plate_watch.teams, text: W.plate_watch.text};
  if (W && W.plate_watch === null) return null;   // the engine says there's no watch this week
  if (+season !== seasonNums().slice(-1)[0] || regularSeasonFinal(season) || !plateActiveFor(season)) return null;
  const left = regWeeks(season) - (lastFinalWeek(season) || 0);
  if (left > 3) return null;
  if (I) {
    const t = [...I.teams].sort((a, b) => ((b.odds || {}).last ?? 0) - ((a.odds || {}).last ?? 0) || b.rank - a.rank).slice(0, 3), worst = [...I.teams].sort((a, b) => b.rank - a.rank)[0];
    return {rows: t.map(x => ({pid: x.pid, odds: (x.odds || {}).last, record: x.record, games_back: ((x.record.w - worst.record.w) + (worst.record.l - x.record.l)) / 2}))};
  }
  const tb = tableFromGames(season), last = tb[tb.length - 1];
  return {rows: tb.slice(-3).reverse().map(x => ({pid: x.pid, odds: null, record: x, games_back: ((x.w - last.w) + (last.l - x.l)) / 2}))};
}
function plateCard(W, I, season) {
  const P = plateInfo();
  if (P.active === false || plateSince() == null) return "";   // the league doesn't track the Plate (yet)
  const watch = plateWatchRows(W, I, season);
  if (!P.holder && !watch) return panel(plateName(), stateBox("Nobody has it yet", "Last place at the end of the regular season gets it."));
  const rows = watch ? `<div class="lgroup">${esc2(plateName())} watch: ${plural(regWeeks(season) - (lastFinalWeek(season) || 0), "week")} left</div>${watch.rows.map(r => `<div class="lrow">${mchip(r.pid, {season, size: 28, primary: "name"})}<span class="end"><span class="small tnum">${recTxt(r.record)} · ${clearOfLast(r.games_back, watch.rows)}</span>${r.odds != null ? meter(r.odds, {label: `${plateName()} odds`, tone: "bad", flags: plateFlagsFor(I, r.pid)}) : ""}</span></div>`).join("")}${watch.text ? `<p class="note">${esc2(watch.text)}</p>` : ""}` : "";
  return panel(plateName(), `${P.holder ? `<a class="plate-mini" href="#/trophies" aria-label="${esc2(plateName())} in the Hall of Champions">${plateSvg(P.holder, P.holder_season, {w: 300})}</a>
      <p class="plate-cap">${mname(P.holder, 24)}<span>${P.decided ? `lost the ${esc2(P.holder_season)} regular season` : `has it until this regular season ends`}</span></p>` : ""}${rows}`, {link: ["#/trophies", "Hall of Champions"]});
}

// ---------------------------------------------------------------- row F
function champBanner(champ) {
  if (!champ) return panel("Reigning champion", stateBox("No champion yet", "The first title is still up for grabs."));
  return `<a class="panel banner-champ" href="${profileHref(champ.pid)}" style="--c:${idColor(champ.pid)}"><div class="bc-k">Reigning ${coChampion(champ.season) ? "co-champions" : "champion"} · ${champ.season}</div>
    <div class="bc-row">${avatar(champ.pid, 56, {champ: true})}<div><div class="bc-n">${esc2(pname(champ.pid))}${coChampion(champ.season) ? " &amp; " + esc2(pname(coChampion(champ.season))) : ""}</div><div class="small">${coChampion(champ.season) ? "Split title" : esc2(champ.team || "")}</div></div></div></a>`;
}
function mostTitles() {
  const c = {}; champions().forEach(x => (c[x.pid] ||= []).push(x.season));
  const top = Object.entries(c).sort((a, b) => b[1].length - a[1].length || a[1][0] - b[1][0]);
  if (!top.length) return panel("Most titles", stateBox("No titles yet", ""));
  const n = top[0][1].length, lead = top.filter(t => t[1].length === n);
  return `<a class="panel" href="#/trophies"><div class="bc-k">Most titles</div><div class="bc-row"><span class="duo">${lead.slice(0, 3).map(t => avatar(t[0], 40)).join("")}</span>
    <div><div class="bc-n">${lead.map(t => esc2(pname(t[0]))).join(" & ")}</div><div class="small">${plural(n, "title")}${lead.length === 1 ? ": " + top[0][1].join(", ") : " each"}</div></div></div>
</a>`;
}
function talkAboutGame(T) {
  const hof = T && (T.hall_of_fame || []).find(h => h.kind === "game");
  if (hof) return `<a class="panel story" href="${profileHref(hof.pid)}"><div class="bc-k">Games we still talk about</div><h3 class="story-h">${esc2(hof.title)}</h3><p class="small">${esc2(hof.text)}</p><div class="story-f">${mname(hof.pid, 20, false)}<span class="small">${esc2(hof.season)}</span></div></a>`;
  // closest playoff game ever
  const po = H.games.filter(g => g.type === "playoffs" && g.ap !== g.bp);
  if (!po.length) return panel("Games we still talk about", stateBox("No playoff games yet", ""));
  const g = by(po, x => -Math.abs(x.ap - x.bp)), [w, l, wp, lp] = g.ap > g.bp ? [g.a, g.b, g.ap, g.bp] : [g.b, g.a, g.bp, g.ap];
  return `<a class="panel story" href="#/h2h/${encodeURIComponent(w)}/${encodeURIComponent(l)}"><div class="bc-k">Games we still talk about</div>
    <div class="story-n">${pmargin(wp, lp)}<small>point margin</small></div>
    <p class="small">${esc2(g.season)} playoffs, week ${g.week}: ${esc2(pname(w))} survived ${esc2(pname(l))} ${ps(wp, wp, lp)}–${ps(lp, wp, lp)}, the closest playoff game on record.</p>
    <div class="story-f"><span class="duo">${avatar(w, 24)}${avatar(l, 24)}</span></div></a>`;
}

// what's at stake while the playoffs are on: "$700 to the champion, $400 for 2nd, $100 for 3rd"
function stakesLine(purse, season, week) {
  if (!purse || +purse.season !== +seasonNums().slice(-1)[0]) return "";
  const res = (purse.results || []).filter(r => r.pid).sort((a, b) => a.place - b.place);
  if (res.length) return `<div class="stakes" role="note">${icon("cash")}<span><b>${esc2(purse.season)} payouts:</b></span>${res.map(r =>
    `<span class="stk">${avatar(r.pid, 24)}<b>${esc2(pname(r.pid))}</b> ${ordinal(r.place)}, ${money(r.amount)}</span>`).join("")}</div>`;
  const t = stakesText(purse);
  if (!t || !inPlayoffs(season, week)) return "";
  return `<div class="stakes" role="note">${icon("cash")}<span><b>What's at stake: ${esc2(t)}.</b>${purse.pot ? ` ${money(purse.pot)} pot (${purse.teams} teams × ${money(purse.buy_in)}).` : ""}</span></div>`;
}

// ---------------------------------------------------------------- rosters download banner (Home and The Weekly)
function rosterBannerSlot(W, o = {}) {
  if (!W || W.has_rosters !== false) return "";
  if (!o.always && store.get("rosterBannerHidden", false)) return "";
  return `<div class="banner" id="rosterBanner" role="region" aria-label="Player details download">
    <span class="b-ic">${icon("download")}</span>
    <div class="b-t"><b>Get player details for richer recaps</b><span>One-time download, saved on your PC, never repeated. Adds top performers, bench points and lineup awards. <b>Update</b> at the top gets this season's for you.</span>
      <div id="rosterProg" class="hidden"><div class="progress"><i style="width:0%"></i></div><span class="small" id="rosterProgTxt"></span></div></div>
    <div class="b-a"><button class="btn ghost sm" type="button" data-rost="current">Current season</button><button class="btn ghost sm" type="button" data-rost="all">All seasons</button>
      ${o.always ? "" : `<button class="icon-btn" type="button" data-rost="hide" aria-label="Hide this message on Home" title="Hide on Home (it stays on The Weekly)">${icon("close")}</button>`}</div></div>`;
}
function bindRosterBanner(el) {
  const b = el.querySelector("#rosterBanner"); if (!b) return;
  b.querySelectorAll("[data-rost]").forEach(btn => btn.onclick = async () => {
    const scope = btn.dataset.rost;
    if (scope === "hide") { store.set("rosterBannerHidden", true); b.remove(); return; }
    if (scope === "all" && !await confirmBox("Download every season's rosters?",
      "This is a large one-time download (about one request a second, so it can take a while for 10+ seasons). It's saved on this PC and never repeated, and you can keep using the app while it runs.", "Start download")) return;
    try { showRosterProgress(b, await rosterDownload(scope)); pollRosters(b); }
    catch (e) { toast(isMissing(e) ? "Player downloads arrive with the 1.4 stats engine." : "Couldn't start the download: " + e.message, 4000); }
  });
  rosterStatus().then(s => { if (s.running) { showRosterProgress(b, s); pollRosters(b); } }).catch(() => {});
}
function showRosterProgress(b, s) {
  const pr = b.querySelector("#rosterProg"); pr.classList.remove("hidden");
  const pct = s.total ? Math.round(100 * s.done / s.total) : 0;
  pr.querySelector("i").style.width = pct + "%";
  const eta = s.eta_seconds ? ` · about ${s.eta_seconds > 90 ? Math.round(s.eta_seconds / 60) + " min" : s.eta_seconds + " s"} left` : "";
  $("rosterProgTxt").textContent = s.last_error ? `Paused: ${s.last_error}. Start it again to resume.` : s.running ? `Downloading ${s.done} of ${s.total} weeks${eta}` : `Done: ${s.done} of ${s.total} weeks saved.`;
  b.querySelectorAll("[data-rost=current],[data-rost=all]").forEach(x => x.disabled = !!s.running);
}
function pollRosters(b) {
  clearTimeout(pollRosters._t);
  pollRosters._t = setTimeout(async () => {
    if (!document.body.contains(b)) return;
    try { const s = await rosterStatus(); showRosterProgress(b, s); if (s.running) pollRosters(b); else { toast("Player details saved. The recaps now include them."); clearApiCache(); } }
    catch (e) { pollRosters(b); }
  }, 2000);
}
