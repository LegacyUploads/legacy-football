// pages-keepers.js - Keepers: who kept whom, what it cost, how it paid off, and next year's options.
// Worked out by the engine (yff_keepers.py) from the saved drafts and end-of-season rosters.
const getKeepers = () => apiGet("keepers", {league: anchorLeague()});
let KP_SEASON = null;

function kpOrd(n) { n = +n; const s = (n % 100 >= 11 && n % 100 <= 13) ? "th" : ({1: "st", 2: "nd", 3: "rd"}[n % 10] || "th"); return n + s; }
const kpRound = r => r ? `${kpOrd(r)} round` : "—";
const kpYear = y => ({1: "1st year", 2: "2nd year", 3: "3rd year"}[y] || `${kpOrd(y)} year`);

async function pgKeepers() {
  const r = await settle(getKeepers()), head0 = pageHead({eyebrow: "History · Keepers", title: "Keepers"});
  if (!r.ok) return head0 + unavailable(r.e, "Keepers");
  const K = r.v, seasons = (K.seasons || []).filter(s => s.keepers.length);
  if (!seasons.length && !(K.options && K.options.managers.length)) {
    return head0 + `<section class="panel"><p class="note">No keepers found yet. Keepers are worked out from each season's draft and rosters, which come from the player details download. Open The Weekly and use <b>Get player details</b> (All seasons), then come back.</p></section>`;
  }
  const cur = seasons.find(s => s.season === KP_SEASON) || seasons[seasons.length - 1];
  const all = seasons.flatMap(s => s.keepers.map(k => ({...k, season: s.season})));
  const top = (K.by_manager || [])[0], kept = (K.most_kept || [])[0];
  const headline = [top ? `<b>${esc2(pname(top.manager))}</b> gets the most out of keepers (${f1(top.avg)} points a keeper)` : "",
                    kept && kept.times > 1 ? `<b>${esc2(kept.player)}</b> has been kept the most (${kept.times} times)` : ""].filter(Boolean).join(", and ") + (top || kept ? "." : "");
  // the season table has room for notes; the half-width tables keep to the numbers
  const row = (k, withSeason) => `<tr>${withSeason ? `<td class="num">${k.season}</td>` : ""}<td>${mname(k.manager, 18)}</td><td><b>${esc2(k.player)}</b> <span class="small">${esc2(k.pos)}</span></td>` +
    `<td class="num">${k.round ? kpOrd(k.round) : "—"}</td><td class="num">${kpYear(k.year)}</td><td class="num">${f1(k.pts)}</td>` +
    (withSeason ? "" : `<td class="small">${k.note ? esc2(k.note) : ""}</td>`) + `</tr>`;
  const thead = withSeason => `<thead><tr>${withSeason ? `<th class="num">Season</th>` : ""}<th>Manager</th><th>Player</th><th class="num" ${tipAttr("The draft round the keeper took up")}>Round</th><th class="num" ${tipAttr("How many years in a row this manager has kept the player")}>Kept</th><th class="num" ${tipAttr("Points while on the manager's roster, regular season")}>Points</th>${withSeason ? "" : "<th></th>"}</tr></thead>`;
  const picker = seasons.length > 1 ? segTabs("kpseason", seasons.slice().reverse().map(s => [s.season, String(s.season)]), cur.season, "Season") : "";
  const bySeason = cur ? panel(`Keepers, ${cur.season}`, picker + `<div class="tablewrap" style="max-height:none"><table>${thead(false)}<tbody>${cur.keepers.map(k => row(k, false)).join("")}</tbody></table></div>`,
    {cls: "flush-tbl", sub: "Who each manager kept and the round it cost"}) : "";
  // next year's options, one card per manager
  const O = K.options;
  const opts = O && O.managers.length ? panel(`Keeper options for ${O.for_season}`, `<div class="kp-opts">${O.managers.map(m => {
    const el = m.players.filter(p => p.eligible).slice(0, 6), no = m.players.filter(p => !p.eligible).slice(0, 2);
    return `<div class="kp-card"><div class="kp-h">${mchip(m.manager, {size: 26, primary: "name"})}</div><table class="kp-t"><tbody>${
      el.map(p => `<tr><td><b>${esc2(p.player)}</b> <span class="small">${esc2(p.pos)}</span></td><td class="num">${kpOrd(p.cost)}</td><td class="num small">${p.years_kept ? `kept ${p.years_kept}×` : p.drafted ? "" : "undrafted"}</td><td class="num">${f1(p.pts)}</td></tr>`).join("")}${
      no.map(p => `<tr class="kp-no"><td>${esc2(p.player)} <span class="small">${esc2(p.pos)}</span></td><td colspan="3" class="small">Can't keep: ${esc2(p.why)}</td></tr>`).join("")}${
      el.length || no.length ? "" : `<tr><td class="small">Nobody on the roster</td></tr>`}</tbody></table></div>`; }).join("")}</div>`,
    {sub: `From each team's last ${O.from_season} roster: the round each player would cost and their ${O.from_season} points. Traded picks aren't in Yahoo's data, so check those yourself.`}) : "";
  const best = panel("Best keepers ever", `<div class="tablewrap" style="max-height:none"><table>${thead(true)}<tbody>${(K.best || []).slice(0, 10).map(k => row(k, true)).join("")}</tbody></table></div>`, {cls: "flush-tbl", sub: "Most points in the year kept"});
  const bargains = panel("Best bargains", `<div class="tablewrap" style="max-height:none"><table>${thead(true)}<tbody>${(K.bargains || []).slice(0, 8).map(k => row(k, true)).join("")}</tbody></table></div>`, {cls: "flush-tbl", sub: "Kept in the 6th round or later"});
  const busts = panel("Biggest busts", `<div class="tablewrap" style="max-height:none"><table>${thead(true)}<tbody>${(K.busts || []).slice(0, 8).map(k => row(k, true)).join("")}</tbody></table></div>`, {cls: "flush-tbl", sub: "Kept in the first four rounds, fewest points"});
  const most = panel("Most-kept players", `<div class="lrows">${(K.most_kept || []).slice(0, 8).map((p, i) => `<div class="lrow"><div class="rowl"><span class="rankno sm">${i + 1}</span><div><b>${esc2(p.player)}</b> <span class="small">${esc2(p.pos)}</span><div class="small">${p.managers.map(pname).map(esc2).join(", ")} · ${p.seasons.join(", ")}</div></div></div><span class="end"><b class="tnum">${p.times}×</b></span></div>`).join("")}</div>`);
  const mgrs = panel("Keepers by manager", `<div class="tablewrap" style="max-height:none"><table><thead><tr><th>Manager</th><th class="num">Keepers</th><th class="num" ${tipAttr("Average points per keeper, regular season")}>Avg points</th><th>Best keeper</th></tr></thead><tbody>${
    (K.by_manager || []).map(m => `<tr><td>${mname(m.manager, 22)}</td><td class="num">${m.keepers}</td><td class="num"><b>${f1(m.avg)}</b></td><td>${esc2(m.best.player)} <span class="small">${m.best.season}, ${f1(m.best.pts)}</span></td></tr>`).join("")}</tbody></table></div>`, {cls: "flush-tbl"});
  const missing = (K.missing || []).length ? `<p class="note">No draft or rosters saved for ${K.missing.join(", ")}, so keepers for those seasons (and the season after) can't be worked out. The player details download fills them in.</p>` : "";
  // seasons worked out without Yahoo's marks: offer the one-time check
  const est = (K.estimated || []);
  const guess = est.length ? `<section class="panel kp-guess"><p><b>${est.length === seasons.length ? "These keepers are a best guess." : `Keepers for ${est.join(", ")} are a best guess.`}</b> They're players a manager drafted who were already on that manager's roster, which can't tell a keeper from a player the manager simply drafted again. Yahoo marks the real keepers on its rosters, and the app can fetch those marks once: one request for each team's first-week roster and each season's draft, about ${Math.max(1, Math.round(est.length * 13 / 60))} minute${est.length * 13 >= 90 ? "s" : ""}.</p>
    <div class="row-actions"><button type="button" class="btn primary" id="kpFetch">Get keeper marks from Yahoo</button> <span class="small" id="kpProg"></span></div></section>` : "";
  const how = howBox([
    ["How keepers are found", "Yahoo puts keepers into the draft at the round they cost, so a keeper is a player a manager drafted who was already on that manager's roster at the end of the season before."],
    ["What a keeper costs", `The first year, the round he was drafted the year before; then one round earlier each year he's kept, up to ${K.rules ? K.rules.years : 3} years. A 1st-rounder can be kept once. An undrafted pickup costs a ${kpOrd(K.rules ? K.rules.undrafted_round : 10)}.`],
    ["An earlier round than the cost", "Two keepers costing the same round, or a keeper whose round was traded away, use the next earlier pick. Those show a note."]]);
  return {html: pageHead({eyebrow: "History · Keepers", title: "Keepers", headline}) + guess + opts + bySeason + `<div class="two">${best}${mgrs}</div><div class="two">${bargains}${busts}</div>` + most + missing + how,
    after: el => {
      const s = el.querySelector('[data-seg="kpseason"]'); if (s) s.onclick = e => { const b = e.target.closest("button[data-v]"); if (b) { KP_SEASON = +b.dataset.v; rerender(); } };
      const f = el.querySelector("#kpFetch");
      if (f) f.onclick = async () => {
        f.disabled = true; const prog = el.querySelector("#kpProg");
        try {
          let st = await rosterDownload("keepers");
          while (st.running) {
            prog.textContent = `Fetching… ${st.done} of ${st.total}`;
            await new Promise(r => setTimeout(r, 3000));
            st = await rosterStatus();
          }
          prog.textContent = st.last_error ? `Stopped: ${st.last_error}` : "Done.";
          clearApiCache(); rerender();
        } catch (e) { prog.textContent = e.message || String(e); f.disabled = false; }
      };
    }};
}
