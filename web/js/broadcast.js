// broadcast.js - Broadcast mode: a 1920x1080 slideshow of the selected week for the Discord stream.
// Slides come from /api/weekly + /api/insights (scores from history when the recap isn't there).
// Auto-advances every 12 s; Left/Right step, Space pauses, Esc exits. No hover-only information; never shows money.

const BC = {slides: [], i: 0, playing: true, start: 0, elapsed: 0, raf: 0, dur: 12000, idle: 0};

async function openBroadcast(season = STATE.season, week = resolveWeek(STATE.season)) {
  if (!anchorLeague()) return toast("Pick a league first.");
  document.body.classList.add("bcast"); $("bcast").classList.remove("hidden");
  $("bcPrev").innerHTML = icon("prev"); $("bcNext").innerHTML = icon("next"); $("bcExit").innerHTML = icon("close");
  $("bcStage").innerHTML = `<div class="slide on"><div class="bc-loading"><span class="spin"></span>Building week ${week}…</div></div>`;
  fitStage(); wakeControls();
  try {
    if (!H) await ensureHistory();
    const [wk, ins] = await Promise.all([settle(getWeekly(season, week, STATE.tone)), settle(getInsights(season))]);
    const W = wk.ok ? wk.v : null, I = ins.ok ? absorbInsights(ins.v) : null;
    const games = await weekScoreboard(season, week, W);
    BC.slides = buildSlides(season, week, W, I, games);
  } catch (e) {
    BC.slides = [`<div class="bs-title"><div class="bs-eye">Legacy Football</div><h1>Couldn't build the broadcast</h1><p class="bs-lede">${esc2(e.message || e)}</p></div>`];
  }
  if (!document.body.classList.contains("bcast")) return;
  $("bcStage").innerHTML = BC.slides.map((s, i) => `<section class="slide" aria-roledescription="slide" aria-label="Slide ${i + 1} of ${BC.slides.length}">${bug(season, week)}${s}</section>`).join("");
  BC.i = 0; BC.playing = true; show(0);
  $("bcPlay").focus();
}
function closeBroadcast() {
  cancelAnimationFrame(BC.raf);
  document.body.classList.remove("bcast"); $("bcast").classList.add("hidden"); $("bcStage").innerHTML = "";
  $("bcastBtn").focus();
}
const bug = (season, week) => `<div class="bs-bug"><span class="mark"></span><span>Legacy Football</span><span class="bs-bug-w">Week ${week} · ${season}</span></div>`;
function show(i) {
  const n = BC.slides.length; if (!n) return;
  BC.i = (i + n) % n;
  $("bcStage").querySelectorAll(".slide").forEach((s, k) => s.classList.toggle("on", k === BC.i));
  $("bcCount").textContent = `${BC.i + 1} / ${n}`;
  BC.elapsed = 0; BC.start = performance.now();
  setPlaying(BC.playing);
}
function setPlaying(on) {
  BC.playing = on;
  $("bcPlay").innerHTML = icon(on ? "pause" : "play"); $("bcPlay").setAttribute("aria-label", on ? "Pause (Space)" : "Play (Space)");
  cancelAnimationFrame(BC.raf);
  if (on) { BC.start = performance.now() - BC.elapsed; BC.raf = requestAnimationFrame(tick); }
  $("bcast").classList.toggle("paused", !on);
}
function tick(now) {
  BC.elapsed = now - BC.start;
  const k = Math.min(1, BC.elapsed / BC.dur);
  $("bcBar").style.width = (100 * k) + "%";
  if (k >= 1) { show(BC.i + 1); return; }
  BC.raf = requestAnimationFrame(tick);
}
// scale the 1920x1080 stage to the window (letterboxed)
function fitStage() {
  const s = Math.min(innerWidth / 1920, innerHeight / 1080);
  $("bcStage").style.transform = `translate(-50%, -50%) scale(${s})`;
}
window.addEventListener("resize", () => { if (document.body.classList.contains("bcast")) fitStage(); });
// the on-screen controls fade out when the mouse is still, so the stream shows clean slides
function wakeControls() {
  $("bcast").classList.add("awake"); clearTimeout(BC.idle);
  BC.idle = setTimeout(() => $("bcast").classList.remove("awake"), 2500);
}
$("bcast").addEventListener("mousemove", wakeControls);
$("bcPrev").onclick = () => show(BC.i - 1);
$("bcNext").onclick = () => show(BC.i + 1);
$("bcPlay").onclick = () => setPlaying(!BC.playing);
$("bcExit").onclick = closeBroadcast;
document.addEventListener("keydown", e => {
  if (!document.body.classList.contains("bcast")) return;
  if (e.key === "Escape") { e.preventDefault(); closeBroadcast(); }
  else if (e.key === "ArrowRight" || e.key === "PageDown") { e.preventDefault(); show(BC.i + 1); }
  else if (e.key === "ArrowLeft" || e.key === "PageUp") { e.preventDefault(); show(BC.i - 1); }
  else if (e.key === " " || e.code === "Space") { e.preventDefault(); setPlaying(!BC.playing); }
  else return;
  wakeControls();
});
// keep keyboard focus inside the broadcast while it's open
$("bcast").addEventListener("keydown", e => {
  if (e.key !== "Tab") return;
  const f = [...$("bcCtl").querySelectorAll("button")]; if (!f.length) return;
  const i = f.indexOf(document.activeElement);
  if (e.shiftKey && i <= 0) { f[f.length - 1].focus(); e.preventDefault(); } else if (!e.shiftKey && i === f.length - 1) { f[0].focus(); e.preventDefault(); }
});

// ============================================================ slides
const firstWords = (t, n = 40) => { const w = String(t || "").split(/\s+/); if (w.length <= n) return t || "";
  const cut = w.slice(0, n).join(" "), dot = cut.lastIndexOf(". "); return dot > 60 ? cut.slice(0, dot + 1) : cut + "…"; };
function buildSlides(season, week, W, I, games) {
  const S = [], done = games.filter(g => g.final !== false), lgName = (LEAGUES.find(r => r.league_key === anchorLeague()) || {}).name || "";
  // 1. title card
  const hiS = done.length ? by(done.flatMap(g => [{pid: g.a, p: g.ap}, {pid: g.b, p: g.bp}]), s => s.p) : null;
  S.push(`<div class="bs-title"><div class="bs-eye">The Legacy Ledger · Week ${week} · ${season}</div>
    <h1>${esc2(W && W.headline ? W.headline : hiS ? `${pname(hiS.pid)} leads week ${week} with ${f1(hiS.p)}` : `Week ${week}`)}</h1>
    ${W && W.lede ? `<p class="bs-lede">${esc2(firstWords(W.lede, 40))}</p>` : ""}<div class="bs-league">${esc2(lgName)}</div></div>`);
  // 2. score strip
  if (games.length) S.push(`<div class="bs-h"><h2>Week ${week} scores</h2></div><div class="bs-scores n${Math.min(games.length, 8)}">${games.map(g => {
    const fin = g.final !== false, aw = g.ap > g.bp, bw = g.bp > g.ap, tags = gameTags(g), d = pairDec(g.ap, g.bp);
    const row = (pid, pts, win) => `<div class="bsr ${fin && !win && g.ap !== g.bp ? "lose" : ""}">${avatar(pid, 56)}<div class="bsr-t"><b>${esc2(pname(pid))}</b><span>${esc2(teamOf(pid, season))}</span></div><span class="bsr-s">${fin && win ? '<i class="tri"></i>' : ""}${fmt(pts, d)}</span></div>`;
    return `<div class="bsm">${row(g.a, g.ap, aw)}${row(g.b, g.bp, bw)}<div class="bsm-f">${fin ? (g.ap === g.bp ? "Tie" : `Won by ${pmargin(g.ap, g.bp)}`) : "In progress"}${tags.slice(0, 2).map(mtag).join("")}</div></div>`;
  }).join("")}</div>`);
  // 3. game of the week
  const G = W && W.gotw;
  if (G) {
    const side = (pid, pts, win) => `<div class="gw-side ${win ? "" : "lose"}">${avatar(pid, 160)}<div class="gw-n">${esc2(pname(pid))}</div><div class="gw-t">${esc2(teamOf(pid, season))}</div><div class="gw-s">${ps(pts, G.ap, G.bp)}</div></div>`;
    S.push(`<div class="bs-h"><div class="bs-eye">Game of the Week</div></div><div class="bs-gotw">${side(G.a, G.ap, G.ap >= G.bp)}<div class="gw-vs">vs</div>${side(G.b, G.bp, G.bp >= G.ap)}</div>
      <p class="bs-text">${esc2(firstWords(G.text, 40))}</p>${G.series ? `<p class="bs-sub">All-time series: ${esc2(pname(G.a))} ${G.series.a_wins}, ${esc2(pname(G.b))} ${G.series.b_wins}${G.series.ties ? `, ${G.series.ties} tied` : ""}</p>` : ""}`);
  } else if (hiS) {
    S.push(`<div class="bs-h"><div class="bs-eye">Top score</div></div><div class="bs-solo">${avatar(hiS.pid, 160)}<div><div class="gw-n">${esc2(pname(hiS.pid))}</div><div class="gw-t">${esc2(teamOf(hiS.pid, season))}</div><div class="gw-s">${f1(hiS.p)}</div></div></div>`);
  }
  // 4-5. awards, two slides
  const aw = (W && W.awards) || [];
  if (aw.length) {
    const half = Math.ceil(aw.length / 2), parts = aw.length > 6 ? [aw.slice(0, half), aw.slice(half)] : aw.length > 3 ? [aw.slice(0, 3), aw.slice(3)] : [aw];
    parts.forEach((p, k) => S.push(`<div class="bs-h"><h2>This week's awards${parts.length > 1 ? ` <small>${k + 1} of ${parts.length}</small>` : ""}</h2></div><div class="awards bs-awards">${p.map(awardCard).join("")}</div>`));
  }
  // 6. power movers
  const pw = (W && W.power && W.power.length ? W.power : I ? I.teams.filter(t => t.power).map(t => ({pid: t.pid, rank: t.power.rank, prev_rank: t.power.prev_rank, blurb: t.power.blurb})) : []).slice().sort((a, b) => a.rank - b.rank);
  if (pw.length) {
    const mv = pw.map(p => ({p, d: (p.prev_rank ?? p.rank) - p.rank})), up = by(mv, m => m.d), dn = by(mv, m => -m.d);
    const big = (m, kind) => m && (kind === "up" ? m.d > 0 : m.d < 0) ? `<div class="pm ${kind}">${avatar(m.p.pid, 96)}<div><div class="pm-d">${kind === "up" ? "▲" : "▼"} ${Math.abs(m.d)}</div><b>${esc2(pname(m.p.pid))}</b><span>Now #${m.p.rank}</span><p>${esc2(m.p.blurb || "")}</p></div></div>` : "";
    S.push(`<div class="bs-h"><h2>Power rankings</h2></div><div class="bs-power"><ol class="bs-top">${pw.slice(0, 6).map(p => `<li><span class="rk">${p.rank}</span>${avatar(p.pid, 56)}<b>${esc2(pname(p.pid))}</b>${delta(p.prev_rank != null ? p.prev_rank - p.rank : null)}</li>`).join("")}</ol>
      <div class="bs-movers">${big(up, "up")}${big(dn, "down")}</div></div>`);
  }
  // 7. playoff odds
  if (I && I.teams.some(t => t.odds)) {
    const t = I.teams.filter(x => x.odds).sort((a, b) => b.odds.playoff - a.odds.playoff || a.rank - b.rank).slice(0, 8);
    S.push(`<div class="bs-h"><h2>Playoff odds</h2><span class="bs-note">${STATE.oddsFmt === "american" ? "American odds" : "Chance to make the playoffs"}</span></div><div class="bs-odds">${t.map(x => { const f = oddsFlags(x.odds, "playoff", I.finished), v = oddsView(x.odds.playoff, f);
      return `<div class="bo">${avatar(x.pid, 56)}<b>${esc2(pname(x.pid))}</b><span class="bo-r">${recTxt(x.record)}</span>
      <span class="bo-bar"><i style="width:${(100 * v.w).toFixed(1)}%"></i></span><span class="bo-v">${oddsTxt(x.odds.playoff, f)}</span>${x.odds.clinched ? `<span class="status-chip clinched">Clinched</span>` : x.odds.eliminated ? `<span class="status-chip elim">Out</span>` : "<span></span>"}</div>`; }).join("")}</div>`);
  }
  // the Plate: watch late in the regular season, the ceremony when it's decided
  const pn = plateName(), pwt = W && W.plate_watch && (W.plate_watch.teams || []);
  if (pwt && pwt.length) S.push(`<div class="bs-h"><h2>${esc2(pn)} watch</h2><span class="bs-note">Last place when the regular season ends puts it on their car</span></div>
    <div class="bs-odds plate">${pwt.map(t => { const f = plateFlagsFor(I, t.pid), v = oddsView(t.odds, f);
      return `<div class="bo">${avatar(t.pid, 56)}<b>${esc2(pname(t.pid))}</b><span class="bo-r">${recTxt(t.record)}</span>
      <span class="bo-bar"><i style="width:${(100 * v.w).toFixed(1)}%"></i></span><span class="bo-v">${oddsTxt(t.odds, f)}</span><span class="bo-r">${clearOfLast(t.games_back, pwt)}</span></div>`; }).join("")}</div>
    ${W.plate_watch.text ? `<p class="bs-sub">${esc2(firstWords(W.plate_watch.text, 30))}</p>` : ""}`);
  const bc = W && W.belt_ceremony;
  if (bc && bc.pid) S.push(`<div class="bs-cer"><div class="bs-cer-copy"><div class="bs-eye">The Belt</div>
    <div class="bs-cer-hand">${bc.from && bc.from !== bc.pid ? `${avatar(bc.from, 96, {champ: false})}<span class="bs-arrow">${icon("next")}</span>` : ""}${avatar(bc.pid, 128, {champ: false})}${bc.co_pid ? avatar(bc.co_pid, 128, {champ: false}) : ""}</div>
    <h2>${bc.co_pid ? `${esc2(pname(bc.pid))} and ${esc2(pname(bc.co_pid))} share the Belt` : `${esc2(pname(bc.pid))} ${bc.from === bc.pid ? "keeps" : "takes"} the Belt`}</h2><p class="bs-text">${esc2(firstWords(bc.text, 40))}</p></div></div>`);
  const pc = W && W.plate_ceremony;
  if (pc && pc.pid) S.push(`<div class="bs-cer"><div class="bs-cer-plate">${plateSvg(pc.pid, season, {w: 760})}</div><div class="bs-cer-copy"><div class="bs-eye">${esc2(pn)} ceremony</div>
    <div class="bs-cer-hand">${pc.from ? `${avatar(pc.from, 96, {plate: false})}<span class="bs-arrow">${icon("next")}</span>` : ""}${avatar(pc.pid, 128, {plate: false})}</div>
    <h2>${esc2(pname(pc.pid))} gets ${esc2(inSentence(pn))}</h2><p class="bs-text">${esc2(firstWords(pc.text, 40))}</p></div></div>`);
  // 8. records watch
  const rw = (W && W.records_watch) || [];
  if (rw.length) S.push(`<div class="bs-h"><h2>Records watch</h2></div><div class="bs-list">${rw.slice(0, 4).map(r => `<div class="bl">${r.pid ? avatar(r.pid, 64) : ""}<p>${esc2(r.text)}</p></div>`).join("")}</div>`);
  // 9. on this day
  if (W && W.on_this_day && W.on_this_day.text) S.push(`<div class="bs-otd"><div class="bs-eye">On this day</div><div class="otd-big">${esc2(W.on_this_day.season)}</div><p class="bs-text">${esc2(W.on_this_day.text)}</p></div>`);
  // 10. next week's marquee matchup
  const nx = W && (W.rivalry_notes || [])[0];
  if (nx) S.push(`<div class="bs-h"><div class="bs-eye">Next week</div></div><div class="bs-gotw next"><div class="gw-side">${avatar(nx.a, 160)}<div class="gw-n">${esc2(pname(nx.a))}</div></div><div class="gw-vs">vs</div><div class="gw-side">${avatar(nx.b, 160)}<div class="gw-n">${esc2(pname(nx.b))}</div></div></div><p class="bs-text">${esc2(firstWords(nx.text, 40))}</p>`);
  return S;
}
