// pages-history.js - Managers, Manager profile, Hall of Champions, Record Book, Luck Lab, Elo ratings.
// Each page uses its 1.4 endpoint when it's there and falls back to what league history can show.

// ============================================================ shared: career numbers from history
function careerFromHistory() {
  const S = {};
  const P = pid => S[pid] || (S[pid] = {pid, w: 0, l: 0, t: 0, pf: 0, n: 0, seasons: new Set(), po: new Set(), titles: 0, best: null, luck: 0});
  H.games.forEach(g => [[g.a, g.ap, g.bp], [g.b, g.bp, g.ap]].forEach(([pid, me, op]) => {
    const p = P(pid); p.n++; p.pf += me; p[me > op ? "w" : me < op ? "l" : "t"]++; p.seasons.add(g.season); if (g.type === "playoffs") p.po.add(g.season);
  }));
  H.finishes.forEach(f => { const p = P(f.pid); p.seasons.add(+f.season); if (f.finished && f.rank) { if (f.rank === 1 || coChampion(f.season) === f.pid) p.titles++; p.best = p.best ? Math.min(p.best, f.rank) : f.rank; } });
  seasonNums().forEach(y => Object.values(allPlayFor(y)).forEach(a => P(a.pid).luck += a.luck));
  return S;
}
function managersFromHistory() {
  return Object.values(careerFromHistory()).map(p => {
    const yrs = [...p.seasons].sort((a, b) => a - b);
    return {pid: p.pid, name: pname(p.pid), color: null, initials: null, logo: person(p.pid).logo || "", since: yrs[0], seasons: yrs.length,
      record: {w: p.w, l: p.l, t: p.t}, win_pct: (p.w + p.t / 2) / Math.max(1, p.n), titles: p.titles, playoffs: p.po.size,
      pf_per_game: p.pf / Math.max(1, p.n), luck: p.luck, best_finish: p.best, last_team: teamOf(p.pid), _derived: true};
  });
}

const platesOf = m => m.plates ?? Object.values(plateLosers()).filter(p => p === m.pid).length;
const lastSeasonOf = pid => Math.max(0, ...(person(pid).teams || []).map(t => +t.season));

// ============================================================ Managers
async function pgManagers() {
  const r = await settle(getManagers());
  const list = r.ok ? r.v : managersFromHistory();
  if (r.ok) registerPeople(list.map(m => ({id: m.pid, name: m.name, color: m.color, initials: m.initials, logo: m.logo, since: m.since, seasons: m.seasons})));
  list.sort((a, b) => b.titles - a.titles || b.win_pct - a.win_pct);
  const yrs = seasonNums(), most = list[0], bestPct = by(list.filter(m => m.seasons >= 3), m => m.win_pct) || most;
  const headline = `${plural(list.length, "manager")} over ${plural(yrs.length, "season")}. <b>${esc2(most.name)}</b> has the most titles (${most.titles})` +
    (bestPct.pid !== most.pid ? `; <b>${esc2(bestPct.name)}</b> has the best win rate (${fmt(100 * bestPct.win_pct, 1)}%).` : ".");
  const cards = list.map(m => `<a class="mcard-l" href="${profileHref(m.pid)}" style="--c:${idColor(m.pid)}">
      <div class="mc-top">${avatar(m.pid, 56)}<div class="mc-n"><b>${esc2(m.name)}</b><span>${esc2(m.last_team || teamOf(m.pid))}</span></div>
        <span class="mc-hw">${m.titles ? `<span class="mc-tr" ${tipAttr(plural(m.titles, "title"))}><b>${m.titles}</b><small>${m.titles === 1 ? "title" : "titles"}</small></span>` : ""}${platesOf(m) ? `<span class="mc-pl" aria-label="${plural(platesOf(m), "plate")}" ${tipAttr(`${plateName()}: ${plural(platesOf(m), "time")}`)}>${icon("plate")}<b>${platesOf(m)}</b></span>` : ""}</span></div>
      <dl class="mc-stats"><div><dt>Record</dt><dd>${recTxt(m.record)}</dd></div><div><dt>Win %</dt><dd>${fmt(100 * m.win_pct, 1)}</dd></div>
        <div><dt>Playoffs</dt><dd>${m.playoffs}</dd></div><div><dt>Pts / game</dt><dd>${f1(m.pf_per_game)}</dd></div>
        <div><dt>Luck</dt><dd>${delta(m.luck, {fmt: v => f1(v), eps: .05, zero: "0.0"})}</dd></div><div><dt>Best finish</dt><dd>${m.best_finish ? ordinal(m.best_finish) : "—"}</dd></div></dl>
      <div class="mc-f">${lastSeasonOf(m.pid) < seasonNums().slice(-1)[0] ? `${esc2(m.since)}–${lastSeasonOf(m.pid)} · ${plural(m.seasons, "season")} · former manager` : `Since ${esc2(m.since ?? "—")} · ${plural(m.seasons, "season")}`}</div></a>`).join("");
  return {html: pageHead({eyebrow: `History · ${yrs[0]}–${yrs[yrs.length - 1]}`, title: "Managers", headline}) +
    `<div class="pg-tabs">${segTabs("mview", [["cards", "Managers"], ["alltime", "All-time standings"]], "cards", "View")}</div>` +
    (r.ok ? "" : `<p class="note">${icon("info")}Career luck is worked out from the scores here; the 1.4 engine adds Elo, badges and more.</p>`) + `<div class="mgrid">${cards}</div>`,
    after: el => { el.querySelector('[data-seg="mview"]').onclick = e => { const b = e.target.closest("button[data-v]"); if (b && b.dataset.v === "alltime") go2("#/alltime"); }; }};
}

// ============================================================ Manager profile
let PROFILE_TAB = "overview";
async function pgManager(ctx) {
  const pid = ctx.args[0], tab = ["overview", "seasons", "h2h", "records"].includes(ctx.args[1]) ? ctx.args[1] : "overview";
  if (!pid || !(H.peopleById[pid] || PEOPLE[pid])) return pageHead({eyebrow: "History", title: "Manager not found"}) + stateBox("We couldn't find that manager", `Open <a href="#/managers">Managers</a> to pick one.`);
  const r = await settle(getManager(pid));
  const M = r.ok ? r.v : managerFromHistory(pid);
  if (r.ok) registerPeople([{id: pid, name: M.name, color: M.color, initials: M.initials, logo: M.logo, since: M.since, seasons: M.seasons}]);
  // only trophies named exactly "Champion" or "Co-champion" (a split title) are titles (regular-season and consolation honors stay in Honors); no duplicates
  const k = M.kpis || {}, c = idColor(pid), titles = [...new Set((M.trophies || []).filter(t => t.name === "Champion" || t.name === "Co-champion").map(t => +t.season))].sort((a, b) => a - b);
  const L = plateLosers(), plates = M.plates || Object.keys(L).filter(y => L[y] === pid).map(Number);
  M.plates = plates; M.plate_close_calls = M.plate_close_calls || plateFromHistory().close_calls.filter(x => x.pid === pid).map(x => x.season);
  // finishes[].last means "got the Plate that season" (the engine sends it; history fills it in otherwise)
  (M.finishes || []).forEach(f => { if (f.last == null || M._derived) f.last = plates.includes(+f.season); });
  const names = (M.team_names || []).slice().sort((a, b) => b.season - a.season);
  const hero = `<header class="mhero" style="--c:${c}"><span class="wm" aria-hidden="true">${esc2(idInitials(pid))}</span>
    ${avatar(pid, 96, {label: true})}
    <div class="mh-t"><div class="eyebrow">Manager profile</div><h1>${esc2(M.name || pname(pid))}</h1>
      <p class="mh-sub">Manager since ${esc2(M.since ?? "—")} · ${plural(M.seasons || names.length, "season")}${k.record ? ` · ${recTxt(k.record)} career` : ""}</p>
      <div class="mh-chips">${names.slice(0, 5).map(n => `<span class="metachip" ${tipAttr(String(n.season))}>${esc2(n.team)} <small>${n.season}</small></span>`).join("")}${names.length > 5 ? `<span class="metachip">+${names.length - 5} more</span>` : ""}</div>
      ${titles.length ? `<div class="pennants" aria-label="Titles: ${titles.join(", ")}">${titles.map(y => `<span class="pennant">${y} ${coChampion(y) === pid ? "co-champion" : "champion"}</span>`).join("")}</div>` : ""}</div>
    <div class="mh-act"><a class="btn ghost sm" href="#/h2h/${encodeURIComponent(pid)}/${encodeURIComponent(topRival(M, pid) || "")}">${icon("h2h")}Head-to-head</a></div></header>`;
  const kpis = `<div class="tiles six">
    ${tile({label: "Titles", value: String(k.titles ?? titles.length), count: k.titles ?? titles.length})}
    ${tile({label: "Playoff trips", value: String(k.playoffs ?? "—")})}
    ${plateActiveFor(seasonNums().slice(-1)[0]) || plates.length ? tile({label: "Plates", value: String(k.plates ?? plates.length), sub: plates.length ? plates.join(", ") : "Never had it"}) : ""}
    ${tile({label: "Career record", value: recTxt(k.record), sub: k.win_pct != null ? `${fmt(100 * k.win_pct, 1)}% wins` : ""})}
    ${tile({label: "Points per game", value: k.pf_per_game != null ? f1(k.pf_per_game) : "—", sub: k.allplay_pct != null ? `${pctTxt(k.allplay_pct)} all-play` : ""})}
    ${tile({label: "Career luck", value: k.luck != null ? signed(k.luck) : "—", sub: k.opp_luck != null ? `wins vs expected<span>opponents' big nights ${signed(k.opp_luck, Number.isInteger(k.opp_luck) ? 0 : 1)}</span>` : "wins vs expected"})}
    ${tile({label: "Elo peak", value: k.elo_peak != null ? fmt(k.elo_peak, 0) : "—", sub: k.elo_now != null ? `now ${fmt(k.elo_now, 0)}` : r.ok ? "" : "with the 1.4 engine"})}</div>`;
  const tabs = `<div class="pg-tabs">${segTabs("ptab", [["overview", "Overview"], ["seasons", "Seasons"], ["h2h", "Head-to-head"], ["records", "Records"]], tab, "Profile sections")}</div>`;
  let body = "";
  if (tab === "overview") body = profileOverview(M, pid);
  else if (tab === "seasons") body = profileSeasons(M);
  else if (tab === "h2h") body = profileH2H(M, pid);
  else body = profileRecords(M, pid);
  return {html: hero + kpis + tabs + (r.ok ? "" : `<p class="note">${icon("info")}Built from league history. Elo, badges and award counts arrive with the 1.4 stats engine.</p>`) + body,
    after: el => { el.querySelector('[data-seg="ptab"]').onclick = e => { const b = e.target.closest("button[data-v]"); if (b) go2(`${profileHref(pid)}${b.dataset.v === "overview" ? "" : "/" + b.dataset.v}`); }; }};
}
const topRival = (M, pid) => M.rivals && M.rivals.rival ? M.rivals.rival.pid : (M.h2h || []).slice().sort((a, b) => (b.record.w + b.record.l) - (a.record.w + a.record.l))[0]?.pid;
function profileOverview(M, pid) {
  const spots = playoffSpotsFor(seasonNums().slice(-1)[0]);
  const chart = (M.finishes || []).length ? panel("Career finishes", careerFinish(M.finishes, {spots, frac: .5}) + legendHtml([[C.gold, "Title"], [C.neg, `Got ${inSentence(plateName())}`], [C.ink2, "Other finish"]]), {sub: "Final standings, 1st at the top"}) : "";
  // Honors: titles and Plates (no trophy art: there's no physical trophy)
  const seen = new Set(), uniq = (M.trophies || []).filter(t => { const key = t.season + "|" + t.name; if (seen.has(key) || t.id === "plate") return false; seen.add(key); return true; });   // Plates come from M.plates below
  // Belt years: the Belt goes with each title and stays until the next champion is decided
  const beltYrs = (M.belt_years || []).map(b => ({season: b.through ? `${b.title}–${String(b.through).slice(2)}` : `${b.title}–now`, sortKey: b.title + .5,
                                                 name: "Belt", kind: "gold belt", tip: b.through ? `Held the Belt from the ${b.title} title until the ${b.through} title` : `Holds the Belt (${b.title} title)`}));
  const items = [...uniq.map(t => ({...t, kind: t.name === "Champion" || t.name === "Co-champion" ? "gold" : ""})), ...beltYrs,
                 ...(M.plates || []).map(y => ({season: y, name: plateName(), kind: "plate"}))].sort((a, b) => (a.sortKey ?? a.season) - (b.sortKey ?? b.season));
  const cab = items.length ? panel("Honors", `<div class="cabinet">${items.map(t => `<div class="cab ${t.kind}"${t.tip ? " " + tipAttr(t.tip) : ""}>${t.kind === "plate" ? icon("plate") : t.name === "Belt" ? icon("belt") : ""}<span class="cab-y">${esc2(t.season)}</span><b>${esc2(t.name)}</b></div>`).join("")}</div>`,
                                   {sub: (M.belt_years || []).length ? `Belt years: ${(M.belt_years || []).map(b => b.title).join(", ")} titles` : ""})
    : panel("Honors", `<p class="note">No titles yet.</p>`);
  const cc = M.plate_close_calls || [];
  const plateNote = !plateActiveFor(seasonNums().slice(-1)[0]) && !(M.plates || []).length ? "" : `<p class="note">${icon("plate")}${(M.plates || []).length ? `Had ${esc2(inSentence(plateName()))} ${plural(M.plates.length, "time")} (${M.plates.join(", ")}). ` : `Has never had ${esc2(inSentence(plateName()))}. `}${cc.length ? `Close calls: ${cc.join(", ")}, one spot above it.` : "No close calls."}</p>`;
  const rv = M.rivals || {};
  const rcard = (key, label, ttl) => { const x = rv[key]; if (!x) return "";
    return `<a class="fact rivalc ${key}" href="#/h2h/${encodeURIComponent(pid)}/${encodeURIComponent(x.pid)}"><div class="f-k">${esc2(label)}</div>
      <div class="rv-row">${avatar(x.pid, 40)}<div><b>${esc2(pname(x.pid))}</b><span class="small">${esc2(ttl)}</span></div><span class="rv-rec">${recTxt(x.record)}</span></div>
      ${x.text ? `<p class="f-t small">${esc2(x.text)}</p>` : ""}</a>`; };
  const rivals = rv.nemesis || rv.victim || rv.rival ? `<div class="facts3">${rcard("nemesis", "Nemesis", "beats you most")}${rcard("victim", "Favorite victim", "you beat most")}${rcard("rival", "Rival", "most meetings, closest series")}</div>` : "";
  const sig = (M.signature_games || []).length ? panel("Signature games", `<div class="lrows">${M.signature_games.map(g => { const me = g.a === pid, my = me ? g.ap : g.bp, op = me ? g.bp : g.ap, opp = me ? g.b : g.a;
      return `<div class="lrow"><div><b>${esc2(g.season)} week ${esc2(g.week)}</b> <span class="small">${esc2(g.text || "")}</span></div><span class="end">${mname(opp, 20)}<span class="result ${my > op ? "w" : my < op ? "l" : "t"}">${my > op ? "W" : my < op ? "L" : "T"} ${ps(my, my, op)}–${ps(op, my, op)}</span></span></div>`; }).join("")}</div>`) : "";
  const badges = (M.badges || []).length ? panel("Badges", `<div class="badges">${M.badges.map(b => `<div class="badge-c ${esc2(b.tier || "bronze")}" ${tipAttr(b.text || "")}><span class="bd-ic">${icon("star")}</span><b>${esc2(b.name)}</b><span>${esc2(b.text || "")}</span></div>`).join("")}</div>`) : "";
  const at = M.award_tally ? `<p class="note">Weekly awards: <b>${M.award_tally.good}</b> good, <b>${M.award_tally.shame}</b> shame.</p>` : "";
  return `<div class="two">${chart}${cab}</div>${plateNote}${rivals ? `<h2 class="sec-h">Rivals</h2>${rivals}` : ""}<div class="two">${sig}${badges}</div>${at}`;
}
function profileSeasons(M) {
  const rows = (M.seasons_table || []).slice().sort((a, b) => b.season - a.season);
  if (!rows.length) return stateBox("No seasons yet", "");
  return `<div class="tablewrap"><table><thead><tr><th>Season</th><th>Team</th><th class="num">Record</th><th class="num">PF</th><th class="num">PA</th><th class="num">All-play</th><th class="num">Luck</th><th class="num">Finish</th><th>Playoffs</th></tr></thead><tbody>${
    rows.map(s => `<tr><td class="num" style="text-align:left">${s.season}</td><td>${esc2(s.team)}</td><td class="num">${recTxt(s.record)}</td><td class="num">${f1(s.pf)}</td><td class="num">${f1(s.pa)}</td>
      <td class="num">${s.allplay_pct != null ? pctTxt(s.allplay_pct) : "—"}</td><td class="num">${s.luck != null ? delta(s.luck, {fmt: v => f1(v), eps: .05, zero: "0.0"}) : "—"}</td>
      <td class="num">${s.finish ? (s.finish === 1 ? `<span class="gold-n">1st · Champion</span>` : ordinal(s.finish)) : "—"}</td><td>${esc2(s.playoffs || "")}</td></tr>`).join("")}</tbody></table></div>`;
}
function profileH2H(M, pid) {
  const rows = (M.h2h || []).slice().sort((a, b) => (b.record.w + b.record.l + b.record.t) - (a.record.w + a.record.l + a.record.t));
  if (!rows.length) return stateBox("No games yet", "");
  return `<div class="tablewrap"><table class="clickrows"><thead><tr><th>Opponent</th><th class="num">Record</th><th class="num">Win %</th><th class="num">PF</th><th class="num">PA</th><th>Streak</th><th class="num">Last meeting</th><th></th></tr></thead><tbody>${
    rows.map(h => { const n = h.record.w + h.record.l + h.record.t;
      return `<tr><td>${mchip(h.pid, {size: 28})}</td><td class="num">${recTxt(h.record)}</td><td class="num">${n ? fmt(100 * (h.record.w + h.record.t / 2) / n, 1) : "—"}</td><td class="num">${f1(h.pf)}</td><td class="num">${f1(h.pa)}</td>
        <td>${streakPill(h.streak)}</td><td class="num">${h.last ? `${h.last.season} wk ${h.last.week}` : "—"}</td><td><a class="panel-link" href="#/h2h/${encodeURIComponent(pid)}/${encodeURIComponent(h.pid)}">Open</a></td></tr>`; }).join("")}</tbody></table></div>`;
}
function profileRecords(M, pid) {
  const rec = (M.records_held || []).length ? panel("League records held", `<div class="lrows">${M.records_held.map(x => `<div class="lrow"><div><b>${esc2(x.name)}</b> <span class="small">${esc2(x.season ?? "")}${x.week ? " week " + x.week : ""}</span></div><span class="end"><b class="big-v">${esc2(x.value)}</b></span></div>`).join("")}</div>`)
    : panel("League records held", `<p class="note">None yet. See the <a href="#/records">Record Book</a> for what it takes.</p>`);
  const aw = M.award_tally && M.award_tally.by_award ? panel("Weekly awards", `<div class="lrows">${Object.entries(M.award_tally.by_award).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<div class="lrow"><span>${esc2((M.award_tally.names || {})[k] || k.replace(/_/g, " ").replace(/^./, c => c.toUpperCase()))}</span><span class="end"><b class="tnum">${v}</b></span></div>`).join("")}</div>`) : "";
  const elo = (M.elo_series || []).length ? panel("Elo over time", eloLines({[pid]: M.elo_series}, {sel: pid})) : "";
  return `<div class="two">${rec}${aw}</div>${elo}`;
}
function managerFromHistory(pid) {
  const p = H.peopleById[pid] || person(pid), car = careerFromHistory()[pid] || {w: 0, l: 0, t: 0, n: 0, pf: 0, po: new Set(), seasons: new Set(), titles: 0, luck: 0};
  const yrs = [...car.seasons].sort((a, b) => a - b);
  const games = H.games.filter(g => g.a === pid || g.b === pid).map(g => { const s = side(g, pid); return {...g, ...s, r: res(s.me, s.op)}; }).sort((a, b) => a.season - b.season || a.week - b.week);
  const seasons_table = yrs.map(y => {
    const reg = games.filter(g => g.season === y && g.type === "regular"), ap = allPlayFor(y)[pid], fin = H.finishes.find(f => +f.season === y && f.pid === pid) || {};
    const po = games.filter(g => g.season === y && g.type === "playoffs");
    return {season: y, team: teamOf(pid, y) || fin.team, record: {w: reg.filter(g => g.r === "W").length, l: reg.filter(g => g.r === "L").length, t: reg.filter(g => g.r === "T").length},
      pf: sum(reg.map(g => g.me)), pa: sum(reg.map(g => g.op)), allplay_pct: ap ? ap.appct : null, luck: ap ? ap.luck : null, finish: fin.finished ? fin.rank : null,
      playoffs: po.length ? (fin.rank === 1 && fin.finished ? "Champion" : fin.finished && coChampion(y) === pid ? "Co-champion" : `${po.filter(g => g.r === "W").length}-${po.filter(g => g.r === "L").length}`) : fin.finished ? "Missed" : ""};
  });
  const nTeams = y => new Set(H.finishes.filter(f => +f.season === y).map(f => f.pid)).size;
  const finishes = H.finishes.filter(f => f.pid === pid && f.finished && f.rank).map(f => ({season: +f.season, rank: f.rank, teams: nTeams(+f.season), champion: f.rank === 1 || coChampion(f.season) === pid, co_champion: coChampion(f.season) === pid, last: f.rank === nTeams(+f.season)}));
  const opp = {};
  games.forEach(g => { const o = opp[g.opp] || (opp[g.opp] = {pid: g.opp, record: {w: 0, l: 0, t: 0}, pf: 0, pa: 0, seq: [], last: null});
    o.record[g.r.toLowerCase()]++; o.pf += g.me; o.pa += g.op; o.seq.push(g.r); o.last = {season: g.season, week: g.week}; });
  const h2h = Object.values(opp).map(o => ({...o, streak: streaks(o.seq).current}));
  const pctOf = o => (o.record.w + o.record.t / 2) / Math.max(1, o.record.w + o.record.l + o.record.t), five = h2h.filter(o => o.record.w + o.record.l + o.record.t >= 5);
  const pick = (o, text) => o ? {pid: o.pid, record: o.record, text} : null;
  const nem = five.length ? five.reduce((a, b) => pctOf(b) < pctOf(a) ? b : a) : null, vic = five.length ? five.reduce((a, b) => pctOf(b) > pctOf(a) ? b : a) : null;
  const riv = h2h.length ? h2h.reduce((a, b) => { const na = a.record.w + a.record.l + a.record.t, nb = b.record.w + b.record.l + b.record.t; return nb > na || (nb === na && Math.abs(b.record.w - b.record.l) < Math.abs(a.record.w - a.record.l)) ? b : a; }) : null;
  const top = games.slice().sort((a, b) => b.me - a.me).slice(0, 3);
  return {_derived: true, pid, name: p.name, since: yrs[0], seasons: yrs.length, team_names: (p.teams || []).map(t => ({season: +t.season, team: t.team})),
    kpis: {titles: car.titles, playoffs: car.po.size, record: {w: car.w, l: car.l, t: car.t}, win_pct: (car.w + car.t / 2) / Math.max(1, car.n), pf_per_game: car.pf / Math.max(1, car.n), luck: car.luck},
    seasons_table, finishes, trophies: finishes.filter(f => f.champion).map(f => ({season: f.season, name: f.co_champion ? "Co-champion" : "Champion"})),
    rivals: {nemesis: pick(nem, ""), victim: pick(vic, ""), rival: pick(riv, "")}, h2h,
    signature_games: top.map(g => ({season: g.season, week: g.week, text: `scored ${f2(g.me)}`, a: pid, b: g.opp, ap: g.me, bp: g.op})), records_held: []};
}

// ============================================================ Hall of Champions
// The Belt's lineage: each title is a handoff from the previous champion, newest first
function beltLineage(T) {
  const B = T && T.belt, hist = (B && B.history) || [];
  if (!hist.length) return "";
  const old = hist.slice().reverse();   // oldest first, for runs
  let best = null, run = null;
  old.forEach((h, i) => { if (run && run.pid === h.pid && old[i - 1].season === h.season - 1) { run.n++; run.to = h.season; } else { run = {pid: h.pid, n: 1, from: h.season, to: h.season}; }
                          if (!best || run.n > best.n || (run.n === best.n && run.to > best.to)) best = {...run}; });
  const b2b = old.filter((h, i) => i > 0 && h.pid === old[i - 1].pid && old[i - 1].season === h.season - 1);
  const rec = r => r ? `${r.w}-${r.l}${r.t ? "-" + r.t : ""}` : "";
  const rows = hist.map(h => `<div class="lrow"><div class="rowl"><span class="rankno sm">${esc2(h.season)}</span>${h.from === h.pid ? `<span class="small">kept by</span>` : h.from ? `${avatar(h.from, 28, {champ: false, plate: false})}<span class="small">from <b>${esc2(pname(h.from))}</b>${h.from_co ? ` and <b>${esc2(pname(h.from_co))}</b>` : ""} to</span>` : `<span class="small">first holder:</span>`}${mchip(h.pid, {season: h.season, size: 28, primary: "name"})}${h.co_pid ? `<span class="small">and</span>${mchip(h.co_pid, {season: h.season, size: 28, primary: "name"})}` : ""}</div>
      <span class="end"><span class="small">${h.co_pid ? "split title · " : ""}${h.from === h.pid ? "back-to-back · " : ""}${rec(h.record)}${h.seed ? ` · No. ${h.seed} seed` : ""}</span></span></div>`).join("");
  const holder = B.holder, co = B.co_holder;
  const tiles = `<div class="bh-stats">${holder ? `<div><span class="small">${co ? "Share it now" : "Holds it now"}</span><b>${esc2(pname(holder))}${co ? " &amp; " + esc2(pname(co)) : ""}</b><span class="small">${esc2(B.holder_season)} title</span></div>` : ""}
      ${best ? `<div><span class="small">Longest hold</span><b>${esc2(pname(best.pid))}</b><span class="small">${plural(best.n, "straight title")} (${best.from}${best.to !== best.from ? "–" + best.to : ""})</span></div>` : ""}
      <div><span class="small">Back-to-back</span><b>${b2b.length ? b2b.map(h => esc2(pname(h.pid)) + " " + (h.season - 1) + "–" + h.season).join(", ") : "Never"}</b><span class="small">${plural(b2b.length, "repeat")}</span></div></div>`;
  return `<section class="belt-hero" id="belt-lineage" style="--c:${holder ? idColor(holder) : "var(--gold)"}">${holder ? avatar(holder, 96, {label: true}) : ""}
      <div><div class="eyebrow">The Belt</div><h2>${holder ? esc2(pname(holder)) + (co ? " &amp; " + esc2(pname(co)) : "") : "Unclaimed"}</h2>
      <p class="muted">The reigning champion holds the Belt until the next title is decided, then hands it over.</p></div>${tiles}</section>` +
    panel("Belt lineage", `<div class="lrows">${rows}</div>`, {sub: "Each title hands the Belt to the new champion, newest first"});
}
async function pgTrophies() {
  const r = await settle(getTrophies()), T = r.ok ? r.v : null;
  const champs = T && T.champions ? T.champions.slice().sort((a, b) => a.season - b.season)
    : champions().filter(c => !c.co).map(c => ({season: c.season, pid: c.pid, team: c.team, co_champion: coChampion(c.season), runner_up: (H.finishes.find(f => +f.season === c.season && f.rank === 2) || {}).pid}));
  const yrs = seasonNums(), lore = (T && T.lore) || {};
  if (!champs.length) return pageHead({eyebrow: "History", title: "Hall of Champions"}) + stateBox("No champions yet", "The first banner goes up when a season finishes.");
  const cnt = {}; champs.forEach(c => [c.pid, c.co_champion].filter(Boolean).forEach(p => (cnt[p] ||= []).push(c.season)));
  const lead = Object.entries(cnt).sort((a, b) => b[1].length - a[1].length)[0];
  const last = champs[champs.length - 1];
  const reign = last.co_champion ? `<b>${esc2(pname(last.pid))}</b> and <b>${esc2(pname(last.co_champion))}</b> are the reigning co-champions` : `<b>${esc2(pname(last.pid))}</b> is the reigning champion`;
  const headline = `${plural(champs.length, "banner")} in the rafters. <b>${esc2(pname(lead[0]))}</b> owns ${lead[1].length} of them, and ${reign}.`;
  // a split title gets one banner with both names, halves in each champion's color
  const splitBan = c => `<div class="ban ban-split" role="group" aria-label="${esc2(c.season)} title, split" style="--c:${idColor(c.pid)};--c2:${idColor(c.co_champion)}" ${tipAttr(`${c.season} title, split: ${pname(c.pid)} and ${pname(c.co_champion)}${c.runner_up ? ". Runner-up: " + pname(c.runner_up) : ""}`)}>
      <span class="ban-y">${c.season}</span><span class="ban-pair">${[c.pid, c.co_champion].map(p => `<a href="${profileHref(p)}">${avatar(p, 32, {champ: false, belt: false, plate: false})}<span class="ban-n">${esc2(pname(p))}</span></a>`).join(`<span class="ban-amp" aria-hidden="true">&amp;</span>`)}</span><span class="ban-t">Split title</span></div>`;
  const rafters = `<section class="rafters" aria-label="Champions by season">${champs.map(c => c.co_champion ? splitBan(c) : `<a class="ban" href="${profileHref(c.pid)}" style="--c:${idColor(c.pid)}" ${tipAttr(`${c.season} champion: ${pname(c.pid)}, ${c.team || teamOf(c.pid, c.season)}${c.runner_up ? ". Runner-up: " + pname(c.runner_up) : ""}`)}>
      <span class="ban-y">${c.season}</span>${avatar(c.pid, 40, {champ: false, belt: false, plate: false})}<span class="ban-n">${esc2(pname(c.pid))}</span><span class="ban-t">${esc2(c.team || teamOf(c.pid, c.season) || "")}</span></a>`).join("")}</section>
    ${plateRoom(T)}`;
  const byMgr = Object.entries(cnt).sort((a, b) => b[1].length - a[1].length || a[1][0] - b[1][0]);
  const titles = panel("Titles by manager", `<div class="lrows">${byMgr.map(([pid, ss]) => `<div class="lrow tbm"><a class="rowl" href="${profileHref(pid)}">${avatar(pid, 32)}<span><b>${esc2(pname(pid))}</b><span class="small">${ss.join(", ")}</span></span></a><span class="end" aria-label="${plural(ss.length, "title")}"><b class="tnum gold-big">${ss.length}</b></span></div>`).join("")}</div>`);
  const groupHall = list => { const out = [], byT = {};
    (list || []).forEach(h => { const g = byT[h.title]; if (g) g.also.push({pid: h.pid, season: h.season}); else { byT[h.title] = {...h, also: [...(h.also || [])]}; out.push(byT[h.title]); } });
    return out; };
  const alsoTxt = also => also.map(a => `<a href="${profileHref(a.pid)}">${esc2(pname(a.pid))}</a>${a.season != null ? " " + esc2(a.season) : ""}`).join(", ");
  const plaques = (list, shame) => groupHall(list).map(h => `<article class="plaque${shame ? " shame" : ""}"><div class="pl-h">${icon(shame ? "broken" : "star")}<span>${esc2(h.title)}</span>${h.also.length ? `<span class="pl-n">${h.also.length + 1}×</span>` : ""}</div>
      <div class="pl-b">${avatar(h.pid, 40)}<div><b>${esc2(pname(h.pid))}</b><span class="small">${esc2(h.season ?? "")}</span><p>${esc2(h.text || "")}</p>
      ${h.also.length ? `<p class="pl-also"><span>Also:</span> ${alsoTxt(h.also)}</p>` : ""}</div></div></article>`).join("");
  const halls = T ? `<div class="two"><section><h2 class="sec-h">Hall of Fame</h2><div class="plaques">${plaques(T.hall_of_fame) || `<p class="note">Empty for now.</p>`}</div></section>
      <section><h2 class="sec-h">Hall of Shame</h2><div class="plaques">${plaques(T.hall_of_shame, true) || `<p class="note">Empty for now.</p>`}</div></section></div>` : `<div class="gap">${unavailable(r.e, "The Hall of Fame and Hall of Shame")}</div>`;
  // playoff appearance grid: manager x season
  const app = {};
  if (T && T.playoff_history && T.playoff_history.appearances) T.playoff_history.appearances.forEach(a => app[a.pid] = new Set(a.seasons.map(Number)));
  else H.games.filter(g => g.type === "playoffs").forEach(g => { (app[g.a] ||= new Set()).add(g.season); (app[g.b] ||= new Set()).add(g.season); });
  const champOf = {}; champs.forEach(c => champOf[c.season] = [c.pid, c.co_champion].filter(Boolean));
  const ppl = Object.values(PEOPLE).filter(p => H.peopleById[p.id]).sort((a, b) => (app[b.id]?.size || 0) - (app[a.id]?.size || 0) || a.name.localeCompare(b.name));
  const inSeason = (pid, y) => H.finishes.some(f => f.pid === pid && +f.season === y);
  const openY = yrs.filter(y => !(seasonInfo(y) || {}).finished);
  const grid = `<section class="panel flush"><div class="panel-h"><h2>Playoff appearances</h2><span class="sub-t"><span class="gold-n">◆</span> champion · ● playoffs · ○ missed${openY.length ? ` · – ${openY.join(", ")} in progress` : ""} · blank: not in the league</span></div>
    <div class="tablewrap" style="max-height:none;border:0;border-radius:0"><table class="appgrid"><thead><tr><th>Manager</th>${yrs.map(y => `<th class="num">'${String(y).slice(2)}</th>`).join("")}<th class="num">Total</th></tr></thead><tbody>${
      ppl.map(p => `<tr><th>${mname(p.id, 24)}</th>${yrs.map(y => { const s = app[p.id] && app[p.id].has(y), ch = (champOf[y] || []).includes(p.id), inn = inSeason(p.id, y), open = openY.includes(y);
        if (open && !ch) return `<td class="ag ${s ? "p" : inn ? "m" : "x"}" ${tipAttr(`${p.name}, ${y}: ${s ? "in the playoffs" : inn ? "season in progress" : "not in the league"}`)}>${s ? "●" : inn ? "–" : ""}</td>`;
        return `<td class="ag ${ch ? "t" : s ? "p" : inn ? "m" : "x"}" ${tipAttr(`${p.name}, ${y}: ${ch ? ((champOf[y] || []).length > 1 ? "co-champion (split title)" : "champion") : s ? "made the playoffs" : inn ? "missed the playoffs" : "not in the league"}`)}>${ch ? "◆" : s ? "●" : inn ? "○" : ""}</td>`; }).join("")}<td class="num"><b>${app[p.id]?.size || 0}</b></td></tr>`).join("")}</tbody></table></div></section>`;
  return pageHead({eyebrow: `History · ${yrs[0]}–${yrs[yrs.length - 1]}`, title: "Hall of Champions", headline}) + rafters + beltLineage(T) + `<div class="two tr-two">${titles}${grid}</div>` + halls;
}

// The Plate: the room's centerpiece. A framed plate with the holder's name, the handoffs newest first, then the records.
function plateRoom(T) {
  const P = T && T.plate && T.plate.history ? {text: PLATE_TEXT, ...T.plate} : plateFromHistory();
  const name = P.name || plateName(), hist = P.history || [];
  if (!P.holder && !hist.length) return "";
  const cur = hist.find(h => h.pid === P.holder && +h.season === +P.holder_season) || hist[0] || {};
  const yrs = seasonNums(), latest = yrs[yrs.length - 1];
  const status = P.decided === false || +P.holder_season < latest
    ? `On ${esc2(pname(P.holder))}'s car until the ${latest} regular season ends.`
    : `${esc2(pname(P.holder))} lost the ${esc2(P.holder_season)} regular season and has it now.`;
  const close = h => !h.behind ? "" : h.behind.games > 0 ? `${fmt(h.behind.games, h.behind.games % 1 ? 1 : 0)} game${h.behind.games === 1 ? "" : "s"} behind ${esc2(pname(h.behind.pid))}`
    : `Tied ${esc2(pname(h.behind.pid))}'s record, ${f1(Math.abs(h.behind.points))} points short`;
  const lineage = hist.map(h => `<li class="ln-row">
      <span class="ln-y">${esc2(h.season)}</span>
      <span class="ln-hand">${h.from ? `<a class="ln-from" href="${profileHref(h.from)}" ${tipAttr(`${pname(h.from)} had it before`)}>${avatar(h.from, 24, {plate: false})}<span>${esc2(pname(h.from))}</span></a><span class="ln-arrow" aria-label="handed to">${icon("next")}</span>` : `<span class="ln-first">First Plate</span><span class="ln-arrow" aria-hidden="true">${icon("next")}</span>`}
        <a class="ln-to" href="${profileHref(h.pid)}">${avatar(h.pid, 32, {plate: false})}<span><b>${esc2(pname(h.pid))}</b><small>${esc2(h.team || teamOf(h.pid, h.season))}</small></span></a></span>
      <span class="ln-rec"><b class="tnum">${recTxt(h.record)}</b><small>${h.pf != null ? f1(h.pf) + " PF" : ""}</small></span>
      <span class="ln-close">${close(h)}${h.clinched_week ? `<small>Locked in week ${esc2(h.clinched_week)}</small>` : `<small>Decided in the final week</small>`}</span></li>`).join("");
  const counts = (P.counts || []).slice().sort((a, b) => b.plates - a.plates);
  const top = counts.length ? counts[0].plates : 0;
  const most = counts.length ? `<div class="lrows">${counts.slice(0, 5).map(c => `<div class="lrow"><a class="rowl" href="${profileHref(c.pid)}">${avatar(c.pid, 28, {plate: false})}<span><b>${esc2(pname(c.pid))}</b><span class="small">${(c.seasons || []).join(", ")}</span></span></a><span class="end pl-count${c.plates === top ? " top" : ""}">${icon("plate")}<b class="tnum">${c.plates}</b></span></div>`).join("")}</div>` : `<p class="note">Nobody yet.</p>`;
  const reps = (P.repeats || []).length ? `<div class="lrows">${P.repeats.map(r => `<div class="lrow"><a class="rowl" href="${profileHref(r.pid)}">${avatar(r.pid, 28, {plate: false})}<b>${esc2(pname(r.pid))}</b></a><span class="end tnum">${r.seasons[0]}–${r.seasons[r.seasons.length - 1]}</span></div>`).join("")}</div>` : `<p class="note">Nobody has kept it two years running.</p>`;
  const cc = (P.close_calls || []).length ? `<div class="lrows">${P.close_calls.slice(0, 5).map(c => `<div class="lrow"><a class="rowl" href="${profileHref(c.pid)}">${avatar(c.pid, 28, {plate: false})}<span><b>${esc2(pname(c.pid))}</b><span class="small">${esc2(c.season)}: one spot above it, ${c.games > 0 ? `${fmt(c.games, c.games % 1 ? 1 : 0)} game${c.games === 1 ? "" : "s"} clear` : `${f1(Math.abs(c.points))} points clear`}</span></span></a></div>`).join("")}</div>` : `<p class="note">No near misses yet.</p>`;
  const never = (P.never || []).length ? `<div class="never">${P.never.map(pid => `<a class="mchip inline" href="${profileHref(pid)}">${avatar(pid, 28, {plate: false})}<span class="mchip-1">${esc2(pname(pid))}</span></a>`).join("")}</div>` : `<p class="note">Everyone has had it at least once.</p>`;
  return `<section class="plate-room" aria-labelledby="plateH">
    <div class="plate-hero"><div class="ph-visual">${plateSvg(P.holder, P.holder_season, {w: 440})}</div>
      <div class="ph-copy"><h2 id="plateH">${esc2(name)}</h2><p class="ph-status">${status}</p>
        ${cur.from ? `<div class="ph-hand">${avatar(cur.from, 40, {plate: false})}<span class="ln-arrow">${icon("next")}</span>${avatar(P.holder, 56, {plate: false})}<span><b>${esc2(pname(cur.from))}</b> handed it to <b>${esc2(pname(P.holder))}</b>${cur.record ? `, who went ${recTxt(cur.record)}` : ""}.</span></div>` : ""}
        <p class="ph-text">${esc2(P.text || PLATE_TEXT)}</p>
        <p class="ph-meta">${plural(hist.length, "plate")} handed out${P.since ? ` since ${esc2(P.since)}` : ""}.</p></div></div>
    <div class="ln-wrap"><h3 class="ln-h">Who's had it</h3><ol class="lineage">${lineage}</ol></div>
    <div class="plate-stats">${panel("Most Plates", most)}${panel("Back-to-back", reps)}${panel("Close calls", cc)}${panel("Never had it", never)}</div></section>`;
}

// ============================================================ Record Book
let RB_MODE = "raw";
async function pgRecords(ctx) {
  const r = await settle(getTrophies()), book = r.ok ? (r.v.record_book || []) : [];
  const cats = [...new Set(book.map(b => b.category))], slug = s => s.toLowerCase().replace(/[^a-z0-9]+/g, "-");
  const want = ctx.args[0] || (cats[0] ? slug(cats[0]) : "glance"), cat = cats.find(c => slug(c) === want);
  const tabs = segTabs("rbtab", [...cats.map(c => [slug(c), c]), ["glance", "At a glance"]], cat ? slug(cat) : "glance", "Record categories");
  const yrs = seasonNums();
  const head = pageHead({eyebrow: `History · ${yrs[0]}–${yrs[yrs.length - 1]}`, title: "Record Book", headline: book.length ? recordHeadline(book) : "The league's biggest, smallest and strangest numbers."});
  const bind = el => { el.querySelector('[data-seg="rbtab"]').onclick = e => { const b = e.target.closest("button[data-v]"); if (b) go2("#/records/" + b.dataset.v); };
    const m = el.querySelector('[data-seg="rbmode"]'); if (m) m.onclick = e => { const b = e.target.closest("button[data-v]"); if (b) { RB_MODE = b.dataset.v; rerender(); } }; };
  if (!cat) return {html: head + `<div class="pg-tabs">${tabs}</div>` + (r.ok ? "" : `<div class="gap">${unavailable(r.e, "The full Record Book")}</div>`),
    after: el => { bind(el); $("tab-history").classList.remove("hidden"); ensureHistory().then(() => setView("records")); }};
  const recs = book.filter(b => b.category === cat), hasIdx = recs.some(x => x.entries.some(e => e.index != null));
  const mode = hasIdx ? `<span class="rb-mode">${segTabs("rbmode", [["raw", "Raw"], ["era", "Era-adjusted"]], RB_MODE, "Value type")}${infoBtn("Era-adjusted", "The score divided by that week's league average, times 100. 100 = an average week; 150 = half again better than average. Lets a 2015 score stand next to a 2026 one.")}</span>` : "";
  const blocks = recs.map(rec => {
    const es = rec.entries.slice(0, 10), useIdx = RB_MODE === "era" && es.some(e => e.index != null);
    // counts are "Most …"/"Longest …" records; "Lowest score in a win" or "Biggest playoff win" are points, not counts
    const isCount = /^(most|longest)\b.*\b(wins?|titles?|streak|appearances?|games|seasons?|trips?|defenses?)\b/i.test(rec.name) && !useIdx;
    const isPct = /^(best|worst) (record|win %)$/i.test(rec.name) && !useIdx;  // stored as 0-1, shown as 61.2%
    // one game's points keep 2 decimals; season totals and averages show 1
    const isScore = !useIdx && /^(single game|playoffs|players)$/i.test(rec.category || "");
    const show = v => v == null ? "—" : typeof v !== "number" ? esc2(v) : isPct ? fmt(100 * v, 1) + "%"
      : fmt(v, isCount ? 0 : isScore ? 2 : 1);
    const val = e => useIdx ? e.index : e.value, sorted = useIdx ? [...es].sort((a, b) => (b.index ?? 0) - (a.index ?? 0)) : es;
    const mx = Math.max(...sorted.map(e => Math.abs(val(e) ?? 0)), 1);
    return `<section class="panel rb"><div class="panel-h"><h2>${esc2(rec.name)}</h2><span class="sub-t">Top ${sorted.length}${useIdx ? ", era-adjusted (100 = average week)" : ""}</span></div>
      <table class="rbt"><tbody>${sorted.map((e, i) => `<tr class="${i === 0 ? "first" : ""}"><td class="num rk">${i + 1}</td><td>${mname(e.pid, 24)}</td>
        <td class="barcell"><span class="rbar" style="width:${Math.max(2, 100 * Math.abs(val(e) ?? 0) / mx)}%"></span></td>
        <td class="num"><b>${show(val(e))}</b></td>
        <td class="small rb-when">${esc2(e.season ?? "")}${e.week ? " wk " + e.week : ""}</td><td class="small rb-txt">${esc2(e.text || "")}</td></tr>`).join("")}</tbody></table></section>`;
  }).join("");
  return {html: head + `<div class="pg-tabs">${tabs}${mode}</div><div class="rb-grid">${blocks}</div>`, after: bind};
}
function recordHeadline(book) {
  const hs = book.find(b => /highest score/i.test(b.name)) || book[0], e = hs && hs.entries[0];
  return e ? `${esc2(hs.name)} on record: <b>${esc2(pname(e.pid))}</b> with <b>${typeof e.value === "number" ? f2(e.value) : esc2(e.value)}</b> in ${esc2(e.season)}${e.week ? " week " + e.week : ""}.` : "";
}

// ============================================================ Luck Lab
async function pgLuck() {
  const season = STATE.season, r = await settle(getInsights(season)), yrs = seasonNums();
  const I = r.ok ? absorbInsights(r.v) : null, ap = allPlayFor(season);
  const rows = I ? I.teams.map(t => ({pid: t.pid, wins: t.record.w + t.record.t / 2, xw: t.xw, luck: t.luck, lucky: t.lucky_wins, unlucky: t.unlucky_losses, rec: t.record,
                                      stolen: t.stolen ?? (ap[t.pid] || {}).stolen ?? 0, gifted: t.gifted ?? (ap[t.pid] || {}).gifted ?? 0}))
                 : Object.values(ap).map(a => ({pid: a.pid, wins: a.w + a.t / 2, xw: a.xw, luck: a.luck, lucky: a.lucky, unlucky: a.unlucky, rec: {w: a.w, l: a.l, t: a.t}, stolen: a.stolen, gifted: a.gifted}));
  rows.forEach(x => { x.opp = x.gifted - x.stolen; });
  const head0 = pageHead({eyebrow: `History · Luck`, title: "Luck Lab"});
  if (!rows.length) return head0 + stateBox(`No games in ${season} yet`, "Pick another season in the top bar.");
  rows.sort((a, b) => b.luck - a.luck);
  // every season from the scores (same formula as the engine)
  const all = []; yrs.forEach(y => Object.values(allPlayFor(y)).forEach(a => all.push({season: y, ...a})));
  const car = {}; all.forEach(a => { const c = car[a.pid] || (car[a.pid] = {pid: a.pid, n: 0, w: 0, t: 0, xw: 0, luck: 0, lucky: 0, unlucky: 0, stolen: 0, gifted: 0}); c.n++; c.w += a.w; c.t += a.t; c.xw += a.xw; c.luck += a.luck; c.lucky += a.lucky; c.unlucky += a.unlucky; c.stolen += a.stolen; c.gifted += a.gifted; });
  Object.values(car).forEach(c => { c.opp = c.gifted - c.stolen; });
  const careers = Object.values(car).sort((a, b) => a.luck - b.luck), worst = careers[0], best = careers[careers.length - 1];
  const lo = rows[rows.length - 1], hi = rows[0];
  const half = v => Number.isInteger(v) ? String(v) : f1(v);
  const robbed = careers.slice().sort((a, b) => a.opp - b.opp || b.stolen - a.stolen)[0];
  const headline = `This season <b>${esc2(pname(lo.pid))}</b> has been the unluckiest (${signed(lo.luck)} wins) and <b>${esc2(pname(hi.pid))}</b> the luckiest (${signed(hi.luck)}). ` +
    `Over ${plural(yrs.length, "season")}, <b>${esc2(pname(worst.pid))}</b> has lost ${f1(-worst.luck)} wins to bad luck` +
    (robbed && robbed.opp < 0 ? `, and <b>${esc2(pname(robbed.pid))}</b> has lost the most to opponents' big nights (${half(robbed.stolen)} wins stolen, ${half(robbed.gifted)} gifted back).` : ".");
  const hero = heroFig(signed(lo.luck), `<b>${esc2(pname(lo.pid))}</b>: wins below what the scores deserve in ${season}`);
  const tiles = `<div class="tiles">
    ${tile({label: "Luckiest this season", value: signed(hi.luck), sub: `${mname(hi.pid, 20)}<span>${hi.lucky ?? 0} lucky wins</span>`})}
    ${tile({label: "Unluckiest this season", value: signed(lo.luck), sub: `${mname(lo.pid, 20)}<span>${lo.unlucky ?? 0} unlucky losses</span>`})}
    ${tile({label: "Luckiest career", value: signed(best.luck), sub: mname(best.pid, 20)})}
    ${tile({label: "Unluckiest career", value: signed(worst.luck), sub: mname(worst.pid, 20)})}</div>`;
  const dumb = panel(`Actual wins vs expected wins, ${season}`, dumbbell(rows.map(x => ({pid: x.pid, wins: x.wins, xw: x.xw}))), {sub: I ? "From the stats engine" : "Worked out from the scores", info: infoBtn("Expected wins", (I && I.how && I.how.xw) || "Each week a team earns the share of the other teams it outscored (ties count half). Add those up for expected wins.")});
  const wins = v => Number.isInteger(v) ? String(v) : f1(v);
  const OPP_TIP = "Opponents' big nights: wins they gifted you minus wins they stole. A steal is a loss where you outscored what that opponent usually scores (his average that season, not counting this game). A gift is a win where you scored less than his usual. Ties count half.";
  const careerTbl = panel("Career luck", `<div class="tablewrap" style="max-height:none"><table><thead><tr><th>Manager</th><th class="num">Wins</th><th class="num">Expected</th><th class="num">Luck</th><th class="num" ${tipAttr("Lucky wins / unlucky losses: a win while scoring below the week's median, a loss while scoring above it")}>Lucky / unlucky</th><th class="num" ${tipAttr(OPP_TIP)}>Opponents</th></tr></thead><tbody>${
    careers.slice().reverse().map(c => `<tr><td>${mname(c.pid, 24)}</td><td class="num">${wins(c.w + c.t / 2)}</td><td class="num">${f1(c.xw)}</td><td class="num">${delta(c.luck, {fmt: v => f1(v), eps: .05, zero: "0.0"})}</td><td class="num">${c.lucky} / ${c.unlucky}</td><td class="num">${delta(c.opp, {fmt: v => half(v), eps: .05, zero: "0"})}</td></tr>`).join("")}</tbody></table></div>`, {cls: "flush-tbl", sub: `${yrs.length} seasons`});
  // opponents' big nights: career steals and gifts, worst first
  const oppRows = careers.slice().sort((a, b) => a.opp - b.opp || b.stolen - a.stolen);
  const oppTbl = panel("Opponents' big nights", `<div class="tablewrap" style="max-height:none"><table><thead><tr><th>Manager</th><th class="num" ${tipAttr("Losses where you outscored what that opponent usually scores")}>Wins stolen</th><th class="num" ${tipAttr("Wins where you scored less than that opponent usually scores")}>Wins gifted</th><th class="num">Net</th><th class="num">${esc2(season)}</th></tr></thead><tbody>${
    oppRows.map(c => { const s = rows.find(x => x.pid === c.pid);
      return `<tr><td>${mname(c.pid, 24)}</td><td class="num">${half(c.stolen)}</td><td class="num">${half(c.gifted)}</td><td class="num">${delta(c.opp, {fmt: v => half(v), eps: .05, zero: "0"})}</td><td class="num">${s ? delta(s.opp, {fmt: v => half(v), eps: .05, zero: "0"}) : "—"}</td></tr>`; }).join("")}</tbody></table></div>`,
    {cls: "flush-tbl", sub: "Did opponents save their best games for you? Career, regular season", info: infoBtn("Opponents' big nights", (I && I.how && I.how.opp_luck) || OPP_TIP)});
  const unl = all.slice().sort((a, b) => a.luck - b.luck).slice(0, 10);
  const unlTbl = panel("Unluckiest seasons ever", `<div class="lrows">${unl.map((a, i) => `<div class="lrow"><div class="rowl"><span class="rankno sm">${i + 1}</span>${mchip(a.pid, {season: a.season, size: 28, team: `${a.season} · ${a.w}-${a.l}${a.t ? "-" + a.t : ""}, ${f1(a.xw)} expected`, primary: "name"})}</div><span class="end">${delta(a.luck, {fmt: v => f1(v)})}</span></div>`).join("")}</div>`);
  const pids = careers.map(c => c.pid).sort((a, b) => pname(a).localeCompare(pname(b)));
  const heatmap = panel("Luck by manager and season", `<div class="chart-scroll">` + divHeat(pids, yrs, (pid, y) => { const a = all.find(x => x.pid === pid && x.season === y); return a ? a.luck : null; },
    {rowLabel: pname, colLabel: y => "'" + String(y).slice(2), posLabel: "Luckier than the scores", negLabel: "Unluckier", tip: (pid, y, v) => `${pname(pid)}, ${y}: ${signed(v)} wins vs expected`}) + `</div>`, {sub: "Wins minus expected wins, regular season"});
  return pageHead({eyebrow: `History · Luck · ${season}`, title: "Luck Lab", headline}) + hero + tiles + dumb + `<div class="two">${unlTbl}${careerTbl}</div>` + oppTbl + heatmap +
    howBox([["Expected wins (xW)", (I && I.how && I.how.xw) || "Each week a team earns the share of the other teams it outscored (ties count half)."], ["Luck", (I && I.how && I.how.luck) || "Wins + ties/2 − expected wins."],
            ["Opponents' big nights", (I && I.how && I.how.opp_luck) || OPP_TIP],
            ["Lucky win / unlucky loss", "A win while scoring below that week's median, or a loss while scoring above it."], ["Other seasons", "The career table, the worst seasons and the heat map are worked out in the page from every final score, with the same formula."]]);
}

// ============================================================ Elo ratings
let ELO_SEL = null;
async function pgElo() {
  const r = await settle(getElo()), head0 = pageHead({eyebrow: "History · Elo ratings", title: "Elo ratings"});
  if (!r.ok) return head0 + unavailable(r.e, "Elo ratings");
  const E = r.v, cur = (E.current || []).slice().sort((a, b) => a.rank - b.rank);
  const sel = ELO_SEL && E.series[ELO_SEL] ? ELO_SEL : cur[0] && cur[0].pid;
  const headline = cur.length ? `<b>${esc2(pname(cur[0].pid))}</b> is the top-rated manager (${fmt(cur[0].elo, 0)}).` : "";
  const picker = `<div class="chips-pick" role="group" aria-label="Highlight a manager">${cur.map(c => `<button type="button" class="pick${c.pid === sel ? " on" : ""}" data-elo="${esc2(c.pid)}" aria-pressed="${c.pid === sel}">${avatar(c.pid, 20)}${esc2(pname(c.pid))}</button>`).join("")}</div>`;
  const chart = panel("Elo ratings over time", picker + `<div class="chart-scroll">${eloLines(E.series, {sel})}</div>`, {sub: "Hover a line or pick a manager", info: infoBtn("Elo", "Everyone starts at 1500. Each game moves ratings by up to 20 points, more for an upset. Each new season pulls everyone 30% of the way back toward 1500. Playoff and consolation games count.")});
  const rank = panel("Current ratings", `<div class="tablewrap" style="max-height:none;border:0"><table><thead><tr><th class="num">#</th><th>Manager</th><th class="num">Elo</th><th class="num">Peak</th></tr></thead><tbody>${
    cur.map(c => { const pk = (E.peaks || []).find(p => p.pid === c.pid); return `<tr><td class="num">${c.rank}</td><td>${mchip(c.pid, {size: 28, primary: "name"})}</td><td class="num"><b>${fmt(c.elo, 0)}</b></td><td class="num">${pk ? `${fmt(pk.elo, 0)} <span class="small">${pk.season}</span>` : "—"}</td></tr>`; }).join("")}</tbody></table></div>`, {cls: "flush-tbl"});
  const ups = panel("Biggest upsets", (E.upsets || []).length ? `<div class="lrows">${E.upsets.slice(0, 8).map(u => `<div class="lrow"><div class="rowl"><span class="duo">${avatar(u.winner, 28)}${avatar(u.loser, 28)}</span><div><b>${esc2(pname(u.winner))}</b> over ${esc2(pname(u.loser))}<div class="small">${esc2(u.text || "")}</div></div></div><span class="end"><span class="small">${u.season} wk ${u.week}</span><b class="tnum">${fmt(u.elo_gap, 0)}</b></span></div>`).join("")}</div>` : `<p class="note">No upsets recorded.</p>`, {sub: "by Elo gap"});
  return {html: pageHead({eyebrow: "History · Elo ratings", title: "Elo ratings", headline}) + chart + `<div class="two">${rank}${ups}</div>` +
      howBox([["Elo", "Start 1500, K = 20, expected result E = 1/(1 + 10^((Rb − Ra)/400)). Each new season pulls ratings 30% back toward 1500. Playoff and consolation games count."]]),
    after: el => el.querySelectorAll("[data-elo]").forEach(b => b.onclick = () => { ELO_SEL = b.dataset.elo; rerender(); })};
}
