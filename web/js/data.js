// data.js - the data layer: league history (people, games, finishes), the 1.4 analytics endpoints
// (docs/API.md) with a small cache, and helpers derived from history that several pages share.

// ============================================================ endpoint cache
const API_CACHE = new Map();
function apiGet(name, body = {}, o = {}) {
  const k = name + JSON.stringify(body);
  if (!o.force && API_CACHE.has(k)) return API_CACHE.get(k);
  const p = call("/api/" + name, body).catch(e => { API_CACHE.delete(k); throw e; });
  API_CACHE.set(k, p);
  return p;
}
function clearApiCache() { API_CACHE.clear(); }
// Pages open from answers saved on this computer; the app re-checks anything that can still change with Yahoo in
// the background. When that finds something new, redraw the page once with it.
let FRESH_WAIT = null;
function watchFresh() {
  if (FRESH_WAIT || STATUS.demo || !STATUS.signed_in) return;
  const since = STATUS.data_rev ?? 0;
  FRESH_WAIT = call("/api/fresh", {since, wait: 20}).then(r => {
    FRESH_WAIT = null;
    STATUS.data_rev = r.rev;
    if (r.changed) { clearApiCache(); H = null; HIST_KEY = null; toast("Updated with the latest from Yahoo."); route(); }
  }, () => { FRESH_WAIT = null; });
}
// The league key picked in the sidebar. The server follows Yahoo's "renew" links back from it, so history
// and insights cover every season of that league; `season` picks which one.
const anchorLeague = () => $("league").value;
const getInsights = season => apiGet("insights", {league: anchorLeague(), season: +season});
const getWeekly = (season, week, tone) => apiGet("weekly", {league: anchorLeague(), season: +season, week: +week, tone: tone || "broadcast"});
const getManagers = () => apiGet("managers", {league: anchorLeague()});
const getManager = pid => apiGet("manager", {league: anchorLeague(), pid});
const getTrophies = () => apiGet("trophies", {league: anchorLeague()});
const getElo = () => apiGet("elo", {league: anchorLeague()});
const rosterStatus = () => call("/api/rosters/status", {league: anchorLeague()});
const rosterDownload = scope => call("/api/rosters/download", {league: anchorLeague(), scope});
const getLore = () => call("/api/lore", {});
const saveLore = patch => call("/api/lore/save", {patch});
const exportWeek = (season, week) => call("/api/export/week", {league: anchorLeague(), season: +season, week: +week});
// settle(): {ok, v} or {ok:false, e} so a page can render whatever arrived
const settle = p => p.then(v => ({ok: true, v}), e => ({ok: false, e}));

// ============================================================ history
let LEAGUES = [];     // rows from /api/leagues for the anchor season
let HIST_KEY = null;  // which league key H belongs to
async function ensureHistory() {
  if (H && HIST_KEY === anchorLeague()) return H;
  if (!anchorLeague()) throw new Error("Pick your league in the menu first.");
  if (!ensureHistory._p) ensureHistory._p = loadHistory(false).finally(() => { ensureHistory._p = null; });
  await ensureHistory._p;
  if (!H) throw new Error($("histErr").textContent || "Couldn't load league history.");
  return H;
}
// called by history.js every time H is (re)loaded
function onHistoryLoaded() {
  HIST_KEY = anchorLeague();
  registerPeople(H.people);
  assignFallbackColors(H.people);
  const champs = champions();
  const last = champs[champs.length - 1];
  // the reigning champion holds the Belt until the next title is decided (/api/history belt; older engines: the latest title)
  const b = H.belt && H.belt.holder ? H.belt : null;
  ROLES.champ = b ? b.holder : last ? last.pid : null; ROLES.champSeason = b ? b.holder_season : last ? last.season : null;
  ROLES.champ2 = b ? b.co_holder || null : last ? coChampion(last.season) : null;   // a split title: both hold the Belt
  const pl = plateInfo();
  ROLES.plate = pl.holder || null; ROLES.plateSeason = pl.holder_season || null;
  fillSeasonPicker();
}

// ============================================================ derived from history
const seasonNums = () => H ? H.seasons.map(s => +s.season).sort((a, b) => a - b) : [];
const seasonInfo = season => H ? H.seasons.find(s => +s.season === +season) || null : null;
const gamesOf = season => H ? H.games.filter(g => g.season === +season) : [];
const weekGames = (season, week) => gamesOf(season).filter(g => g.week === +week);
function lastFinalWeek(season) {
  const ws = gamesOf(season).map(g => g.week);
  return ws.length ? Math.max(...ws) : null;
}
function regWeeks(season) {
  const si = seasonInfo(season);
  if (si && si.reg_weeks) return +si.reg_weeks;
  if (si && !si.finished) {   // a season in progress: assume last season's length
    const prev = seasonNums().filter(y => y < +season && (seasonInfo(y) || {}).finished).pop();
    if (prev) return regWeeks(prev);
  }
  const ws = gamesOf(season).filter(g => g.type === "regular").map(g => g.week);
  return ws.length ? Math.max(...ws) : 14;
}
function playoffSpotsFor(season) {
  const si = seasonInfo(season);
  if (si && si.playoff_spots) return +si.playoff_spots;
  return typeof playoffSpots === "function" && H ? playoffSpots(+season) : 4;
}
// weeks the picker offers for a season: finished seasons = every played week; current = through Yahoo's current week
function weeksFor(season) {
  const si = seasonInfo(season), lw = lastFinalWeek(season) || 0;
  let cur = si && si.current_week ? +si.current_week : 0;
  const lg = LEAGUES.find(r => +r.season === +season);
  if (!cur && lg && lg.current_week) cur = +lg.current_week;
  const fin = si ? si.finished : false;
  const n = fin ? lw : Math.max(lw, cur);
  return Array.from({length: n || 17}, (_, i) => i + 1);
}
// the week a page should show: the picker's week, or the latest week with final scores
function resolveWeek(season) {
  const w = +STATE.week;
  if (w) return w;
  return lastFinalWeek(season) || 1;
}
// every title: Yahoo's rank-1 team plus, for a split title, the co-champion (lore co_champions, /api/history).
// Sorted by season with the co-champion first, so the last entry is always the season's Yahoo champion.
const coChampion = season => (H && H.co_champions && H.co_champions[String(season)]) || null;
const isChampion = (pid, season) => !!H && (H.finishes.some(f => f.pid === pid && +f.season === +season && f.finished && f.rank === 1) || coChampion(season) === pid);
function champions() {
  if (!H) return [];
  const out = H.finishes.filter(f => f.finished && f.rank === 1).map(f => ({season: +f.season, pid: f.pid, team: f.team}));
  out.slice().forEach(c => { const co = coChampion(c.season); if (co) out.push({season: c.season, pid: co, team: teamOf(co, c.season), co: true, partner: c.pid}); });
  return out.sort((a, b) => a.season - b.season || (b.co ? 1 : 0) - (a.co ? 1 : 0));
}
function lastPlace(season) {
  const fs = H.finishes.filter(f => +f.season === +season && f.finished && f.rank);
  return fs.length ? fs.reduce((a, b) => b.rank > a.rank ? b : a).pid : null;
}
// regular-season table from scores (fallback when /api/insights isn't there)
function tableFromGames(season, upto) {
  const T = {};
  const P = pid => T[pid] || (T[pid] = {pid, w: 0, l: 0, t: 0, pf: 0, pa: 0, seq: [], pfw: []});
  gamesOf(season).filter(g => g.type === "regular" && (!upto || g.week <= upto)).sort((a, b) => a.week - b.week).forEach(g => {
    for (const [me, op, ms, os] of [[g.a, g.b, g.ap, g.bp], [g.b, g.a, g.bp, g.ap]]) {
      const p = P(me), r = ms > os ? "W" : ms < os ? "L" : "T";
      p[r.toLowerCase()]++; p.pf += ms; p.pa += os; p.seq.push(r); p.pfw.push(ms);
    }
  });
  const rows = Object.values(T);
  rows.forEach(p => {
    let n = 0; const last = p.seq[p.seq.length - 1];
    for (let i = p.seq.length - 1; i >= 0 && p.seq[i] === last; i--) n++;
    p.streak = last ? last + n : "—"; p.last5 = p.seq.slice(-5);
    p.pct = (p.w + p.t / 2) / Math.max(1, p.w + p.l + p.t);
  });
  rows.sort((a, b) => b.pct - a.pct || b.pf - a.pf).forEach((p, i) => p.rank = i + 1);
  return rows;
}
const median = v => { const s = [...v].sort((a, b) => a - b), n = s.length; return !n ? null : n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2; };
// The engine's people[]/insights teams carry identity; merge whatever arrives so avatars pick it up.
// teams[].rank = regular-season standing (record, then points for); final_rank = playoff finish.
// Older engines sent the playoff finish as rank for finished seasons; rebuild the regular-season order then.
const recPct = r => r ? (r.w + r.t / 2) / Math.max(1, r.w + r.l + r.t) : 0;
function normalizeRanks(ins) {
  if (ins._ranksOk) return;
  ins._ranksOk = true;
  const T = ins.teams;
  const looksFinal = ins.finished && T.some(t => t.final_rank != null) && T.every(t => t.final_rank == null || t.rank === t.final_rank);
  const order = [...T].sort((a, b) => recPct(b.record) - recPct(a.record) || b.pf - a.pf);
  const outOfOrder = ins.finished && order.some((t, i) => t.rank !== i + 1 && recPct(t.record) !== recPct((T.find(x => x.rank === i + 1) || {}).record));
  if (looksFinal || outOfOrder) order.forEach((t, i) => { if (t.final_rank == null && ins.finished) t.final_rank = t.rank; t.rank = i + 1; });
}
function absorbInsights(ins) {
  if (!ins || !ins.teams) return ins;
  normalizeRanks(ins);
  registerPeople(ins.teams.map(t => ({id: t.pid, logo: t.logo || undefined})));
  if (+ins.season === seasonNums().slice(-1)[0]) {   // badges show who holds things now, not in a past season
    const ph = ins.plate && ins.plate.active === false ? null : ins.plate && ins.plate.holder ? ins.plate.holder : (ins.teams.find(t => t.plate_holder) || {}).pid;
    if (ph) { ROLES.plate = ph; ROLES.plateSeason = (ins.plate && ins.plate.holder_season) || ROLES.plateSeason; }
    if (ins.plate && ins.plate.active === false) ROLES.plate = null;
  }
  return ins;
}

// ============================================================ the Plate
// Last place in the REGULAR-SEASON standings, once the regular season is final, gets the Plate (a license plate cover
// that says "I suck at Fantasy Football") for a year. The engine sends history.plate / seasons[].plate; until it does,
// the same rule is applied to the scores here.
const PLATE_TEXT = "A license plate cover that says \"I suck at Fantasy Football\". Last place at the end of the regular season puts it on their car for a year, then sends it to the next season's loser.";
const plateName = () => (H && H.plate && H.plate.name) || (LORE && (LORE.sacko_name || (LORE.plate || {}).name)) || "The Plate";
// The Plate is tracked from plate.since on (a lore setting; null = not tracked). Unknown since = every season counts.
let LORE = null;   // the League details (lore) once loaded; optional
function plateSince() {
  if (H && H.plate && "since" in H.plate) return H.plate.since;
  if (LORE && LORE.plate && "since" in LORE.plate) return LORE.plate.since;
  return seasonNums()[0] || null;
}
const plateActiveFor = season => { const s = plateSince(); return s != null && +season >= +s; };
// what to call the last-place outcome for a season: the Plate's name, or plain "Last place" before it existed
const lastLabel = (season, plateObj) => (plateObj ? plateObj.active !== false : plateActiveFor(season)) ? plateName() : "Last place";
function regularSeasonFinal(season) {
  const si = seasonInfo(season); if (!si) return false;
  if (si.finished) return true;
  const ws = gamesOf(season).filter(g => g.type === "regular").map(g => g.week);
  return ws.length > 0 && Math.max(...ws) >= regWeeks(season) && !weeksFor(season).some(w => w <= regWeeks(season) && !weekGames(season, w).length);
}
// {season: pid} for every season whose regular season is final
function plateLosers() {
  const out = {};
  seasonNums().forEach(y => {
    const si = seasonInfo(y);
    if (si && si.plate !== undefined) { if (si.plate) out[y] = si.plate; return; }   // the engine's answer wins (null = undecided)
    if (!plateActiveFor(y)) return;
    if (!regularSeasonFinal(y)) return;
    const t = tableFromGames(y, regWeeks(y));
    if (t.length) out[y] = t[t.length - 1].pid;
  });
  return out;
}
function plateInfo() {
  if (H && H.plate && H.plate.active === false) return {text: PLATE_TEXT, ...H.plate, name: plateName(), holder: null, active: false};
  if (H && H.plate && H.plate.holder) return {text: PLATE_TEXT, active: true, ...H.plate, name: H.plate.name || "The Plate"};
  const L = plateLosers(), ys = Object.keys(L).map(Number).sort((a, b) => a - b), hs = ys[ys.length - 1];
  return {name: plateName(), text: PLATE_TEXT, holder: hs ? L[hs] : null, holder_season: hs || null, active: plateSince() != null,
          decided: hs === seasonNums().slice(-1)[0], since: plateSince(), _derived: true};
}
// Hall of Champions data for the Plate when /api/trophies doesn't have it: lineage, counts, repeats, close calls, never.
function plateFromHistory() {
  const L = plateLosers(), ys = Object.keys(L).map(Number).sort((a, b) => a - b), base = plateInfo();
  if (!ys.length) return {...base, history: [], counts: [], repeats: [], close_calls: [], never: [], _derived: true};
  const history = ys.map((y, i) => {
    const t = tableFromGames(y, regWeeks(y)), me = t[t.length - 1], nx = t[t.length - 2];
    const gb = nx ? ((nx.w - me.w) + (me.l - nx.l)) / 2 : null;
    return {season: y, pid: L[y], team: teamOf(L[y], y), record: me ? {w: me.w, l: me.l, t: me.t} : null, pf: me ? me.pf : null,
            from: i ? L[ys[i - 1]] : null, behind: nx ? {pid: nx.pid, games: gb, points: nx.pf - me.pf} : null, clinched_week: null};
  }).reverse();
  const cnt = {}; ys.forEach(y => (cnt[L[y]] ||= []).push(y));
  const repeats = []; ys.forEach((y, i) => { if (i && L[ys[i - 1]] === L[y]) { const r = repeats.find(x => x.pid === L[y] && x.seasons.includes(ys[i - 1])); if (r) r.seasons.push(y); else repeats.push({pid: L[y], seasons: [ys[i - 1], y]}); } });
  const close = history.filter(h => h.behind && h.behind.games <= 1).map(h => ({pid: h.behind.pid, season: h.season, games: h.behind.games, points: h.behind.points,
    text: `${h.behind.games ? `${fmt(h.behind.games, h.behind.games % 1 ? 1 : 0)} game` : "Same record,"} ${h.behind.games === 1 ? "" : ""}clear of ${pname(h.pid)}${h.behind.games ? "" : ` ${f1(h.behind.points)} more points`}`}));
  const played = new Set(H.finishes.filter(f => ys.includes(+f.season)).map(f => f.pid));
  return {...base, history, counts: Object.entries(cnt).map(([pid, s]) => ({pid, plates: s.length, seasons: s})).sort((a, b) => b.plates - a.plates),
          repeats, close_calls: close, never: [...played].filter(p => !cnt[p]), _derived: true};
}
// All-play and expected wins (xW) from scores, the formula in docs/API.md: each week a team earns the share of
// the other teams it outscored (ties count half). Luck = wins + ties/2 - xW. Regular season only.
function allPlayFor(season, upto) {
  const T = {}, weeks = {}, tot = {}, cnt = {};
  const reg = gamesOf(season).filter(g => g.type === "regular" && (!upto || g.week <= upto));
  reg.forEach(g => {
    (weeks[g.week] ||= []).push([g.a, g.ap, g.bp], [g.b, g.bp, g.ap]);
    for (const [p, v] of [[g.a, g.ap], [g.b, g.bp]]) { tot[p] = (tot[p] || 0) + v; cnt[p] = (cnt[p] || 0) + 1; }
  });
  for (const list of Object.values(weeks)) {
    const n = list.length, med = median(list.map(x => x[1]));
    for (const [pid, pts, opp] of list) {
      const t = T[pid] || (T[pid] = {pid, w: 0, l: 0, t: 0, apw: 0, apl: 0, apt: 0, xw: 0, lucky: 0, unlucky: 0, pf: 0, games: 0, stolen: 0, gifted: 0});
      const beat = list.filter(x => x[0] !== pid && x[1] < pts).length, tie = list.filter(x => x[0] !== pid && x[1] === pts).length;
      t.apw += beat; t.apt += tie; t.apl += n - 1 - beat - tie; t.xw += (beat + tie / 2) / Math.max(1, n - 1);
      const r = pts > opp ? "w" : pts < opp ? "l" : "t"; t[r]++; t.pf += pts; t.games++;
      if (r === "w" && pts < med) t.lucky++; if (r === "l" && pts > med) t.unlucky++;
    }
  }
  // the opponents' side (same as the engine): a loss where you beat what he usually scores = a win stolen by his big
  // night; a win where you didn't = a gift. "Usually" = his regular-season average without this game; ties count half.
  reg.forEach(g => { for (const [me, mp, o, op] of [[g.a, g.ap, g.b, g.bp], [g.b, g.bp, g.a, g.ap]]) {
    if ((cnt[o] || 0) < 2 || !T[me]) continue;
    const usual = (tot[o] - op) / (cnt[o] - 1);
    if (mp <= op && mp > usual) T[me].stolen += mp < op ? 1 : .5;
    else if (mp >= op && mp < usual) T[me].gifted += mp > op ? 1 : .5;
  } });
  Object.values(T).forEach(t => { t.luck = t.w + t.t / 2 - t.xw; t.opp_luck = t.gifted - t.stolen; t.appct = (t.apw + t.apt / 2) / Math.max(1, t.apw + t.apl + t.apt); });
  return T;
}
// which manager ran a team (by name) in a season; null when history doesn't know it
function pidForTeam(season, team) {
  if (!H) return null;
  const p = H.people.find(p => (p.teams || []).some(t => String(t.season) === String(season) && t.team === team));
  return p ? p.id : null;
}
// The week's games, best source first: the Weekly's scoreboard (has tags), history (final scores), Yahoo's live scoreboard.
async function weekScoreboard(season, week, weekly) {
  if (weekly && weekly.scoreboard && weekly.scoreboard.length)
    return weekly.scoreboard.map(g => ({...g, season: +season, week: +week, final: weekly.final !== false}));
  const hg = weekGames(season, week);
  if (hg.length) return hg.map(g => ({...g, final: true}));
  try {
    const d = await call("/api/report", {report: "scoreboard", league: await leagueFor(season), week});
    const pidOf = team => pidForTeam(season, team) || team;
    return d.rows.map(r => ({season: +season, week: +week, a: pidOf(r.team1), b: pidOf(r.team2), ap: N(r.pts1), bp: N(r.pts2), at: r.team1, bt: r.team2,
      ap_proj: r.proj1 !== "" ? N(r.proj1) : null, bp_proj: r.proj2 !== "" ? N(r.proj2) : null,
      type: r.consolation === "1" ? "consolation" : r.playoffs === "1" ? "playoffs" : "regular", final: r.status === "postevent"}));
  } catch (e) { return []; }
}

// Plate watch distance in plain words: "last", "tied for last", "1 game clear", "2.5 games clear"
function clearOfLast(gb, rows) {
  if (gb == null) return "";
  if (gb <= 0) return (rows || []).filter(r => (r.games_back ?? 1) <= 0).length > 1 ? "tied for last" : "last";
  return `${fmt(gb, gb % 1 ? 1 : 0)} game${gb === 1 ? "" : "s"} clear`;
}
// a team's Plate flags from insights (plate_clinched / plate_safe), when insights are at hand
const plateFlagsFor = (I, pid) => { const t = I && I.teams.find(x => x.pid === pid); return t ? oddsFlags(t.odds, "last", I.finished) : {}; };

// ============================================================ this season's money (purse only: what's at stake)
// purse = {season, buy_in, teams, pot, payouts: [700, 400, 100], results: [{place, pid, amount}] | null}; null unless
// it's the current season and the money has been entered.
function stakesText(purse) {
  const ps = (purse && purse.payouts || []).map(p => typeof p === "number" ? p : p && p.amount).filter(v => v != null && +v > 0);
  if (!ps.length) return "";
  return ps.map((v, i) => i === 0 ? `${money(v)} to the champion` : `${money(v)} for ${ordinal(i + 1)}`).join(", ");
}
const inPlayoffs = (season, week) => +week > regWeeks(season) && !((seasonInfo(season) || {}).finished);
// first load of the League details for the Plate's start season (quietly skipped when the engine doesn't have it)
async function loadLore() { try { LORE = await getLore(); } catch (e) { LORE = null; } return LORE; }
