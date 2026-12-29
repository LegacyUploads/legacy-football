// pages-weekly.js - The Weekly: the league's weekly recap ("The Legacy Ledger").
// Route: #/weekly/<season>/<week>. Data: /api/weekly (tone switch), scores from history as a fallback.

const TONES = [["brutal", "Brutal"], ["roast", "Trash talk"], ["friendly", "Light trash talk"], ["broadcast", "Broadcast"], ["hype", "Hype"], ["analyst", "Analyst"]];

async function pgWeekly(ctx) {
  const [as, aw] = ctx.args || [];
  if (as && syncPickers(+as, aw != null ? +aw : null)) { /* pickers now match the URL */ }
  const season = STATE.season, week = resolveWeek(season);
  setHashQuiet(`#/weekly/${season}/${week}`);
  const [wk, ins] = await Promise.all([settle(getWeekly(season, week, STATE.tone)), settle(getInsights(season))]);
  const W = wk.ok ? wk.v : null, I = ins.ok ? absorbInsights(ins.v) : null;
  const games = await weekScoreboard(season, week, W);
  const weeks = weeksFor(season), wi = weeks.indexOf(week);
  const prevW = wi > 0 ? weeks[wi - 1] : null, nextW = wi >= 0 && wi < weeks.length - 1 ? weeks[wi + 1] : null;
  const nav = `<div class="wk-nav"><a class="btn quiet sm" ${prevW ? `href="#/weekly/${season}/${prevW}"` : 'aria-disabled="true"'}>${icon("prev")}${prevW ? "Week " + prevW : "Previous"}</a>` +
    `<a class="btn quiet sm" ${nextW ? `href="#/weekly/${season}/${nextW}"` : 'aria-disabled="true"'}>${nextW ? "Week " + nextW : "Next"}${icon("next")}</a></div>`;
  const tools = `<div class="wk-tools">${segTabs("tone", TONES, STATE.tone, "Tone")}<span class="grow"></span>${nav}
    <button class="btn ghost sm" type="button" id="wkCopy">${icon("copy")}Copy for group chat</button>
    <button class="btn ghost sm" type="button" id="wkExport">${icon("download")}Export this week</button>
    <button class="btn primary sm" type="button" data-bcast>${icon("cast")}Broadcast</button></div>`;

  if (!W) {
    // No recap from the engine: show the scores we have and explain what's missing.
    const head = `<header class="ledger"><div class="eyebrow">The Legacy Ledger · Week ${week} · ${season}</div><h1>Week ${week} in review</h1></header>`;
    const body = games.length ? `<div class="panel">${stripPlot(games.filter(g => g.final !== false).flatMap(g => [{pid: g.a, pts: g.ap}, {pid: g.b, pts: g.bp}]), median(games.flatMap(g => [g.ap, g.bp])))}</div>
      <div class="mu-grid">${games.map(g => matchupCard(g, {season})).join("")}</div>` : stateBox("No games this week", "Pick another week in the top bar.");
    return {html: head + tools + `<div class="wk-missing">${unavailable(wk.e, "The written recap")}</div>` + body,
            after: el => bindWeekly(el, season, week, null, games, I)};
  }
  const head = `<header class="ledger"><div class="eyebrow">The Legacy Ledger · Week ${week} · ${season}${W.final === false ? " · In progress" : ""}</div>
    <h1>${esc2(W.headline)}</h1><p class="lede">${esc2(W.lede || "")}</p></header>`;
  const banner = rosterBannerSlot(W, {always: true}) + stakesLine(W.purse, season, week);
  const scores = games.filter(g => g.final !== false).flatMap(g => [{pid: g.a, pts: g.ap}, {pid: g.b, pts: g.bp}]);

  // ---- the Plate: the handoff ceremony (final regular-season week) and the watch (late season); nothing when both are null
  const pc = W.plate_ceremony, pw = W.plate_watch, pn = plateName();
  const ceremony = pc && pc.pid ? `<section class="ceremony" aria-label="${esc2(pn)} ceremony"><div class="cer-plate">${plateSvg(pc.pid, season, {w: 300})}</div>
      <div class="cer-copy"><div class="sec-k">${icon("plate")}${esc2(pn)} ceremony</div>
        <div class="cer-hand">${pc.from ? `<a class="cer-side from" href="${profileHref(pc.from)}">${avatar(pc.from, 32, {plate: false})}<span><small>Takes it off</small><b>${esc2(pname(pc.from))}</b></span></a><span class="ln-arrow">${icon("next")}</span>` : ""}
          <a class="cer-side" href="${profileHref(pc.pid)}">${avatar(pc.pid, 40, {plate: false})}<span><small>Puts it on</small><b>${esc2(pname(pc.pid))}</b></span></a></div>
        <p class="prose">${esc2(pc.text || "")}</p></div></section>` : "";
  // ---- the Belt: the championship week hands it to the new champion
  const bc = W.belt_ceremony;
  const beltCer = bc && bc.pid ? `<section class="ceremony" aria-label="Belt ceremony"><div class="cer-copy"><div class="sec-k">${icon("belt")}The Belt</div>
        <div class="cer-hand">${bc.from && bc.from !== bc.pid ? `<a class="cer-side from" href="${profileHref(bc.from)}">${avatar(bc.from, 32, {champ: false})}<span><small>Hands it over</small><b>${esc2(pname(bc.from))}${bc.from_co ? " &amp; " + esc2(pname(bc.from_co)) : ""}</b></span></a><span class="ln-arrow">${icon("next")}</span>` : ""}
          <a class="cer-side" href="${profileHref(bc.pid)}">${avatar(bc.pid, 40, {champ: false})}<span><small>${bc.co_pid ? "Share it" : bc.from === bc.pid ? "Keeps it" : "Takes it"}</small><b>${esc2(pname(bc.pid))}</b></span></a>${bc.co_pid ? `<a class="cer-side" href="${profileHref(bc.co_pid)}">${avatar(bc.co_pid, 40, {champ: false})}<span><small>Share it</small><b>${esc2(pname(bc.co_pid))}</b></span></a>` : ""}</div>
        <p class="prose">${esc2(bc.text || "")}</p></div></section>` : "";
  const watch = pw && (pw.teams || []).length ? `<section><h2 class="sec-h">${esc2(pn)} watch</h2><div class="panel">${pw.text ? `<p class="prose sm">${esc2(pw.text)}</p>` : ""}
      ${pw.teams.map(t => `<div class="lrow">${mchip(t.pid, {season, size: 28, primary: "name"})}<span class="end"><span class="small tnum">${recTxt(t.record)} · ${clearOfLast(t.games_back, pw.teams)}</span>${meter(t.odds, {label: `${pn} odds`, tone: "bad", flags: plateFlagsFor(I, t.pid)})}</span></div>`).join("")}
      <a class="panel-link" href="#/odds">${esc2(pn)} odds</a></div></section>` : "";

  // ---- main column
  const g = W.gotw;
  const gotw = g ? `<section class="gotw"><div class="sec-k">${icon("star")}Game of the Week</div>
      ${matchupCard({...g, season, week, type: "regular", tags: ["GOTW"], final: W.final !== false}, {season})}
      <p class="prose">${esc2(g.text || "")}</p>
      ${g.series ? `<p class="series">All-time series: ${esc2(pname(g.a))} ${g.series.a_wins}, ${esc2(pname(g.b))} ${g.series.b_wins}${g.series.ties ? `, ${g.series.ties} tied` : ""}</p>` : ""}</section>` : "";
  const strip = scores.length ? `<section><h2 class="sec-h">Every score</h2><div class="panel sunk">${stripPlot(scores, median(scores.map(s => s.pts)))}</div></section>` : "";
  // every other game: its card with its own write-up underneath (older engines send no write-ups: cards only)
  const muText = x => ((W.matchups || []).find(m => (m.a === x.a && m.b === x.b) || (m.a === x.b && m.b === x.a)) || {}).text || "";
  const others = games.filter(x => !g || !(x.a === g.a && x.b === g.b));
  const cards = (W.matchups || []).length
    ? `<section><h2 class="sec-h">Matchups</h2><div class="mu-stories">${others.map(x => `<article class="mu-story">${matchupCard(x, {season})}${muText(x) ? `<p class="prose">${esc2(muText(x))}</p>` : ""}</article>`).join("")}</div></section>`
    : `<section><h2 class="sec-h">Matchups</h2><div class="mu-grid">${others.map(x => matchupCard(x, {season})).join("")}</div></section>`;
  const paras = (W.managers || []).length ? `<section><h2 class="sec-h">Manager by manager</h2><div class="mgr-paras">${W.managers.slice().sort((a, b) => b.score - a.score).map(m => {
    const res = m.result === "W" ? "w" : m.result === "L" ? "l" : "t";
    return `<article class="mpara"><div class="mp-h">${mchip(m.pid, {team: m.team, size: 40})}<span class="grow"></span>
      <span class="result ${res}" aria-label="${m.result === "W" ? "Won" : m.result === "L" ? "Lost" : "Tied"} ${ps(m.score, m.score, m.opp_score)} to ${ps(m.opp_score, m.score, m.opp_score)}">${esc2(m.result)} ${ps(m.score, m.score, m.opp_score)}–${ps(m.opp_score, m.score, m.opp_score)}</span></div>
      <p class="prose">${esc2(m.paragraph || "")}</p><div class="mp-f">vs ${mname(m.opp, 20)}</div></article>`;
  }).join("")}</div></section>` : "";

  // ---- right rail
  const awards = (W.awards || []).length ? `<section><h2 class="sec-h">Awards</h2><div class="awards rail">${W.awards.map(awardCard).join("")}</div>
      ${W.has_rosters === false ? `<p class="note">Lineup awards (bench points, top starter) need player details: see the download above.</p>` : ""}</section>` : "";
  const power = (W.power || []).length ? `<section><h2 class="sec-h">Power rankings</h2><div class="panel"><ol class="prank">${W.power.slice().sort((a, b) => a.rank - b.rank).map(p =>
      `<li><span class="rankno">${p.rank}</span>${delta(p.prev_rank != null ? p.prev_rank - p.rank : null)}<div class="pr-t">${mchip(p.pid, {season, size: 24, inline: true, primary: "name"})}${p.blurb ? `<span class="small">${esc2(p.blurb)}</span>` : ""}</div></li>`).join("")}</ol>
      <a class="panel-link" href="#/power">All power rankings</a></div></section>` : "";
  const pp = W.playoff_picture;
  const ppAny = pp && (pp.text || ["clinched", "bubble", "eliminated", "alive", "out", "missed", "champions"].some(k => (pp[k] || []).length));
  // the playoffs: who's left (with title odds while the season is open), who's out, who never got in
  const ppAlive = () => Object.keys(pp.title_odds || {}).length
    ? `<div class="lgroup">Still alive · title odds${W.final === false ? " before this week" : ""}</div>${pp.alive.map(p => `<div class="lrow">${mchip(p, {season, size: 24, inline: true, primary: "name"})}<span class="end tnum"><b>${oddsTxt(pp.title_odds[p] || 0)}</b></span></div>`).join("")}`
    : ppList("Still alive", pp.alive);
  const picture = !ppAny ? "" : pp.playoffs ? `<section><h2 class="sec-h">Playoff picture</h2><div class="panel">${pp.text ? `<p class="prose sm">${esc2(pp.text)}</p>` : ""}
      ${ppList((pp.champions || []).length > 1 ? "Co-champions" : "Champion", pp.champions)}${ppAlive()}${ppList("Knocked out", pp.out)}${ppList("Missed the playoffs", pp.missed)}
      <a class="panel-link" href="#/odds">Playoff odds</a></div></section>` : pp ? `<section><h2 class="sec-h">Playoff picture</h2><div class="panel">${pp.text ? `<p class="prose sm">${esc2(pp.text)}</p>` : ""}
      ${ppList("Clinched", pp.clinched)}${ppList("On the bubble", pp.bubble)}${ppList("Eliminated", pp.eliminated)}
      ${(pp.swings || []).length ? `<div class="lgroup">Biggest swings</div>${pp.swings.map(s => `<div class="lrow">${mname(s.pid, 24)}<span class="end tnum">${oddsTxt(s.from)} → <b>${oddsTxt(s.to, I ? oddsFlags((I.teams.find(x => x.pid === s.pid) || {}).odds, "playoff", I.finished) : {})}</b>${delta(Math.round(100 * (s.to - s.from)), {fmt: v => v + " pts"})}</span></div>`).join("")}` : ""}
      <a class="panel-link" href="#/odds">Playoff odds</a></div></section>` : "";
  const notes = (W.rivalry_notes || []).length ? `<section><h2 class="sec-h">Next week</h2><div class="panel">${W.rivalry_notes.map(r => `<div class="lrow rw"><span class="duo">${avatar(r.a, 28)}${avatar(r.b, 28)}</span><p>${esc2(r.text)}</p></div>`).join("")}</div></section>` : "";
  const otd = W.on_this_day && W.on_this_day.text ? `<section><h2 class="sec-h">On this day</h2><div class="panel"><div class="otd"><span class="otd-y">${esc2(W.on_this_day.season)}</span><p>${esc2(W.on_this_day.text)}</p></div></div></section>` : "";
  const rw = (W.records_watch || []).length ? `<section><h2 class="sec-h">Records watch</h2><div class="panel">${W.records_watch.map(r => `<div class="lrow rw">${r.pid ? avatar(r.pid, 24) : ""}<p>${esc2(r.text)}</p></div>`).join("")}</div></section>` : "";
  const tx = (W.transactions || []).length ? `<section><h2 class="sec-h">Moves</h2><div class="panel">${W.transactions.map(r => `<div class="lrow rw">${r.pid ? avatar(r.pid, 24) : ""}<p>${esc2(r.text)}</p></div>`).join("")}</div></section>` : "";
  const tally = (W.award_tally || []).length ? `<section><h2 class="sec-h">Award count this season</h2><div class="panel"><table class="plain"><thead><tr><th>Manager</th><th class="num">Good</th><th class="num">Shame</th></tr></thead><tbody>${
      W.award_tally.slice().sort((a, b) => b.good - a.good || a.shame - b.shame).map(t => `<tr><td>${mname(t.pid, 20)}</td><td class="num">${t.good}</td><td class="num">${t.shame}</td></tr>`).join("")}</tbody></table></div></section>` : "";
  const fc = W.facts_check && W.facts_check.ok === false ? `<p class="note warn">${icon("alert")}Fact check flagged ${plural((W.facts_check.problems || []).length, "number")} in this recap: ${esc2((W.facts_check.problems || []).slice(0, 3).join("; "))}</p>` : "";

  return {html: head + tools + banner + fc + `<div class="wk-grid"><div class="wk-main">${beltCer}${ceremony}${gotw}${strip}${cards}${paras}</div><aside class="wk-rail" aria-label="This week at a glance">${awards}${watch}${power}${picture}${notes}${rw}${otd}${tx}${tally}</aside></div>`,
          after: el => bindWeekly(el, season, week, W, games, I)};
}
const ppList = (name, pids) => (pids || []).length ? `<div class="lgroup">${esc2(name)}</div><div class="pp-row">${pids.map(p => `<a href="${profileHref(p)}" class="mchip inline">${avatar(p, 24)}<span class="mchip-1">${esc2(pname(p))}</span></a>`).join("")}</div>` : "";

function bindWeekly(el, season, week, W, games, I) {
  bindBroadcastButtons(el, season, week);
  bindRosterBanner(el, W);
  const seg = el.querySelector('[data-seg="tone"]');
  if (seg) seg.onclick = e => { const b = e.target.closest("button[data-v]"); if (!b) return; STATE.tone = b.dataset.v; store.set("tone2", STATE.tone); rerender(); };
  el.querySelectorAll('.wk-nav a[aria-disabled="true"]').forEach(a => a.addEventListener("click", e => e.preventDefault()));
  $("wkCopy").onclick = async () => { const ok = await copyText(groupChatText(season, week, W, games, I)); toast(ok ? "Copied. Paste it in the group chat." : "Couldn't reach the clipboard. Try again."); };
  $("wkExport").onclick = async () => {
    const b = $("wkExport"); b.disabled = true;
    try { const r = await exportWeek(season, week); toast(`Saved ${shortPath(r.md_path)} and ${shortPath(r.json_path)}`, 6000); }
    catch (e) { toast(isMissing(e) ? "Export arrives with the 1.4 stats engine." : "Couldn't export: " + e.message, 4500); }
    finally { b.disabled = false; }
  };
}
const shortPath = p => String(p || "").split(/[\\/]/).slice(-2).join("/");

// plain text for the group chat: no markdown, short lines
function groupChatText(season, week, W, games, I) {
  // the trash-talk voices write their own: every score with a jab, the wall of shame and a sign-off
  if (W && (W.chat || []).length && W.final !== false) {
    // playoff weeks: the message stands alone (the page's headline can be about a team that's already out)
    if (W.playoff_week) return W.chat.join("\n").replace(/\n{3,}/g, "\n\n").trim();
    const L = [...W.chat.slice(0, 1), W.headline, "", ...W.chat.slice(1)];
    if (W.plate_watch && (W.plate_watch.teams || []).length && !(W.plate_ceremony && W.plate_ceremony.pid))
      L.splice(L.length - 2, 0, "", `${plateName()} watch: ` + W.plate_watch.teams.map(t => `${pname(t.pid)} ${oddsView(t.odds, plateFlagsFor(I, t.pid)).pct}`).join(", "));
    if (W.plate_ceremony && W.plate_ceremony.pid) L.splice(L.length - 2, 0, "", `${plateName()}: ${pname(W.plate_ceremony.pid)} gets it. Enjoy the bumper.`);
    return L.join("\n").replace(/\n{3,}/g, "\n\n").trim();
  }
  // a playoff week that isn't final yet: just the bracket scores
  const po = W ? W.playoff_week : games.some(g => g.type === "playoffs");
  if (po) {
    const live = W && (W.bracket || []).length ? games.filter(g => W.bracket.some(b => b.includes(g.a) && b.includes(g.b))) : games.filter(g => g.type === "playoffs");
    return [`THE LEGACY LEDGER, WEEK ${week} (${season}): PLAYOFFS`, ...live.map(g => { const [w, l, wp, lp] = g.ap >= g.bp ? [g.a, g.b, g.ap, g.bp] : [g.b, g.a, g.bp, g.ap];
      return `${pname(w)} ${ps(wp, wp, lp)} - ${pname(l)} ${ps(lp, wp, lp)}${g.final === false ? " (in progress)" : ""}`; })].join("\n");
  }
  const L = [];
  if (W) { L.push(`THE LEGACY LEDGER, WEEK ${week} (${season})`, W.headline, "", W.lede, ""); }
  else L.push(`Week ${week} scores (${season})`, "");
  games.forEach(g => { const [w, l, wp, lp] = g.ap >= g.bp ? [g.a, g.b, g.ap, g.bp] : [g.b, g.a, g.bp, g.ap];
    L.push(`${pname(w)} ${ps(wp, wp, lp)} - ${pname(l)} ${ps(lp, wp, lp)}${g.final === false ? " (in progress)" : ""}`); });
  if (W && W.gotw) L.push("", `Game of the Week: ${pname(W.gotw.a)} ${ps(W.gotw.ap, W.gotw.ap, W.gotw.bp)}, ${pname(W.gotw.b)} ${ps(W.gotw.bp, W.gotw.ap, W.gotw.bp)}`);
  if (W && (W.awards || []).length) { L.push("", "Awards:"); W.awards.forEach(a => L.push(`- ${a.name}: ${pname(a.pid)} (${awardVal(a.value)})${a.context ? ", " + a.context : ""}`)); }
  if (W && W.belt_ceremony && W.belt_ceremony.pid) L.push("", W.belt_ceremony.co_pid ? `The Belt: ${pname(W.belt_ceremony.pid)} and ${pname(W.belt_ceremony.co_pid)} share it after a split title.` : `The Belt: ${pname(W.belt_ceremony.pid)} ${W.belt_ceremony.from === W.belt_ceremony.pid ? "keeps it" : "takes it" + (W.belt_ceremony.from ? " from " + pname(W.belt_ceremony.from) : "")}.`);
  if (W && W.plate_ceremony && W.plate_ceremony.pid) L.push("", `${plateName()}: ${pname(W.plate_ceremony.pid)} gets it${W.plate_ceremony.from ? " from " + pname(W.plate_ceremony.from) : ""}.`);
  else if (W && W.plate_watch && (W.plate_watch.teams || []).length) L.push("", `${plateName()} watch: ` + W.plate_watch.teams.map(t => `${pname(t.pid)} ${oddsView(t.odds, plateFlagsFor(I, t.pid)).pct} (${clearOfLast(t.games_back, W.plate_watch.teams)})`).join(", "));
  if (W && (W.power || []).length) { L.push("", "Power top 3: " + W.power.slice().sort((a, b) => a.rank - b.rank).slice(0, 3).map(p => `${p.rank}. ${pname(p.pid)}`).join("  ")); }
  return L.join("\n").replace(/\n{3,}/g, "\n\n").trim();
}
