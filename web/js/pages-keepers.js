// pages-keepers.js - Keepers: who kept whom, what it cost, how it paid off, and next year's options.
// Worked out by the engine (yff_keepers.py) from the saved drafts and end-of-season rosters.
const getKeepers = () => apiGet("keepers", {league: anchorLeague()});
let KP_SEASON = null;

function kpOrd(n) { n = +n; const s = (n % 100 >= 11 && n % 100 <= 13) ? "th" : ({1: "st", 2: "nd", 3: "rd"}[n % 10] || "th"); return n + s; }
const kpRound = r => r ? `${kpOrd(r)} round` : "—";
// the round a keeper would take up next year; when his own pick in that round was traded, the earlier one he'd use
const kpCost = p => p.uses_why
  ? `<td class="num kp-up" data-tip="${esc2(p.uses_why.charAt(0).toUpperCase() + p.uses_why.slice(1) + ".")}">${p.uses ? kpOrd(p.uses) : "—"} <span class="small">(${kpOrd(p.cost)})</span></td>`
  : `<td class="num">${kpOrd(p.cost)}</td>`;
const kpYear = y => ({1: "1st year", 2: "2nd year", 3: "3rd year"}[y] || `${kpOrd(y)} year`);

async function pgKeepers() {
  const r = await settle(getKeepers()), head0 = pageHead({eyebrow: "History · Keepers", title: "Keepers"});
  if (!r.ok) return head0 + unavailable(r.e, "Keepers");
  const K = r.v;
  // the league's first keeper season: asked once, changeable from the page
  const yrs = (K.seasons_all || []).slice().reverse();
  const sincePick = `<label class="kp-since">Keepers started in <select id="kpSince">${yrs.map(y => `<option value="${y}"${(K.since ? +K.since : (yrs.includes(2023) ? 2023 : yrs[0])) === y ? " selected" : ""}>${y}</option>`).join("")}</select></label> <button type="button" class="btn" id="kpSinceSave"${K.since ? " disabled" : ""}>Save</button>`;
  const bindSince = el => {
    const sel = el.querySelector("#kpSince"), btn = el.querySelector("#kpSinceSave");
    if (!sel || !btn) return;
    sel.onchange = () => { btn.disabled = K.since && +sel.value === +K.since; };
    btn.onclick = async () => { btn.disabled = true; try { await call("/api/keepers/since", {season: +sel.value}); clearApiCache(); KP_SEASON = null; rerender(); } catch (e) { btn.disabled = false; toast(e.message || String(e)); } };
  };
  if (!K.since) {
    return {html: head0 + `<section class="panel"><p>Which season did the league start keeping players? Seasons before it are left off this page.</p><div class="row-actions">${sincePick}</div></section>`, after: bindSince};
  }
  const seasons = (K.seasons || []).filter(s => s.ok);
  const cur = (K.seasons || []).find(s => s.season === KP_SEASON) || seasons[seasons.length - 1] || (K.seasons || [])[0];
  const all = seasons.flatMap(s => s.keepers.map(k => ({...k, season: s.season})));
  const top = (K.by_manager || [])[0], kept = (K.most_kept || [])[0];
  const headline = [top ? `<b>${esc2(pname(top.manager))}</b> gets the most out of keepers (${f1(top.avg)} points a keeper)` : "",
                    kept && kept.times > 1 ? `<b>${esc2(kept.player)}</b> has been kept the most (${kept.times} times)` : ""].filter(Boolean).join(", and ") + (top || kept ? "." : "");
  // the season table has room for notes; the half-width tables keep to the numbers
  const row = (k, withSeason) => `<tr>${withSeason ? `<td class="num">${k.season}</td>` : ""}<td>${mname(k.manager, withSeason ? 14 : 18)}</td><td><b>${esc2(k.player)}</b> <span class="small">${esc2(k.pos)}</span></td>` +
    `<td class="num">${k.round ? kpOrd(k.round) : "—"}</td>${withSeason ? "" : `<td class="num">${kpYear(k.year)}</td>`}<td class="num">${f1(k.pts)}</td>` +
    (withSeason ? "" : `<td class="small">${k.problem ? `<span class="kp-bad">${icon("alert")} ${esc2(k.problem)}</span>` : k.note ? esc2(k.note) : ""}</td>`) + `</tr>`;
  const thead = withSeason => `<thead><tr>${withSeason ? `<th class="num">Season</th>` : ""}<th>Manager</th><th>Player</th><th class="num" ${tipAttr("The draft round the keeper took up")}>Round</th>${withSeason ? "" : `<th class="num" ${tipAttr("How many years in a row this manager has kept the player")}>Kept</th>`}<th class="num" ${tipAttr("Points while on the manager's roster, regular season")}>Points</th>${withSeason ? "" : "<th></th>"}</tr></thead>`;
  const picker = (K.seasons || []).length > 1 ? segTabs("kpseason", K.seasons.slice().reverse().map(s => [s.season, String(s.season)]), cur && cur.season, "Season") : "";
  const bySeason = cur ? panel(`Keepers, ${cur.season}`, picker + (cur.ok
      ? `<div class="tablewrap" style="max-height:none"><table>${thead(false)}<tbody>${cur.keepers.map(k => row(k, false)).join("")}</tbody></table></div>` +
        ([...(cur.kept_none || []).length ? [`Kept nobody: ${cur.kept_none.map(pname).map(esc2).join(", ")}`] : [],
          ...(cur.kept_one || []).length ? [`Kept one: ${cur.kept_one.map(pname).map(esc2).join(", ")}`] : []].map(t => `<p class="note kp-season-note">${t}.</p>`).join(""))
      : `<p class="note">Yahoo's keeper marks for ${cur.season} aren't saved yet. Use <b>Get keeper data from Yahoo</b> above.</p>`),
    {cls: "flush-tbl", sub: "Who each manager kept, from Yahoo's keeper marks"}) : "";
  // next year's options, one card per manager
  const O = K.options;
  const opts = O && O.managers.length ? panel(`Keeper options for ${O.for_season}`, `<div class="kp-opts">${O.managers.map(m => {
    // everyone on the roster: the top six up front, the rest one click away
    const el = m.players.filter(p => p.eligible), no = m.players.filter(p => !p.eligible);
    const pt = p => p.pts_season != null ? p.pts_season : p.pts;
    const tr = p => `<tr${p.pts_season != null && p.pts_season - p.pts > 0.05 ? ` data-tip="${esc2(`${f1(p.pts_season)} this season in all, ${f1(p.pts)} of them on this team`)}"` : ""}><td class="kp-nm" title="${esc2(`${p.player} ${p.pos}`)}"><b>${esc2(p.player)}</b> <span class="small">${esc2(p.pos)}</span></td>${kpCost(p)}<td class="num small">${p.years_kept ? `kept ${p.years_kept}×` : p.drafted ? "" : "undrafted"}</td><td class="num">${f1(pt(p))}</td></tr>`;
    const nr = p => `<tr class="kp-no"><td class="kp-nm" title="${esc2(`${p.player} ${p.pos}`)}">${esc2(p.player)} <span class="small">${esc2(p.pos)}</span></td><td colspan="3" class="small kp-why">Can't keep: ${esc2(p.why)}</td></tr>`;
    const more = el.slice(6);
    // one table so the extra rows line up with the top six; the columns have set widths so nothing spills out of the card
    return `<div class="kp-card"><div class="kp-h">${mchip(m.manager, {size: 26, primary: "name"})}</div><table class="kp-t"><colgroup><col><col class="kp-c-cost"><col class="kp-c-kept"><col class="kp-c-pts"></colgroup><tbody>${el.slice(0, 6).map(tr).join("")}</tbody>${
      more.length ? `<tbody class="kp-more-rows" hidden>${more.map(tr).join("")}</tbody>` : ""}<tbody>${no.map(nr).join("")}${
      el.length || no.length ? "" : `<tr><td colspan="4" class="small">Nobody on the roster</td></tr>`}</tbody></table>${
      more.length ? `<button type="button" class="kp-more-btn" data-n="${more.length}" aria-expanded="false">Show ${more.length} more</button>` : ""}</div>`; }).join("")}</div>`,
    {sub: `Everyone on each team's latest ${O.from_season} roster, by ${O.from_season} points (on any team, so a mid-season trade counts in full) and the round he'd cost. ${O.picks_known
      ? "Where that round's pick was traded away, it shows the earlier pick the team would use (hover for why)."
      : "Traded picks aren't saved yet, so these costs don't account for them."}`}) : "";
  // traded draft picks: who holds whose for the coming draft, and every pick traded since keepers began
  const PK = K.picks || {}, NX = PK.next;
  const pkName = m => esc2(pname(m));
  const pkList = (xs, f) => xs.length ? xs.map(f).join(", ") : `<span class="small">—</span>`;
  const changed = NX ? NX.managers.filter(m => m.extra.length || m.away.length) : [];
  const nextPanel = NX ? panel(`Draft picks for ${NX.season}`, changed.length
      ? `<div class="tablewrap" style="max-height:none"><table><thead><tr><th>Manager</th><th ${tipAttr("Other teams' picks this manager now owns")}>Extra picks</th><th ${tipAttr("This manager's own picks that another team now owns")}>Traded away</th><th class="num" ${tipAttr(`Picks in the ${NX.season} draft, out of ${NX.rounds} rounds`)}>Picks</th></tr></thead><tbody>${
          changed.map(m => `<tr><td>${mname(m.manager, 18)}</td><td>${pkList(m.extra, x => `${pkName(x.orig)}'s ${kpOrd(x.round)}`)}</td><td>${pkList(m.away, x => `${kpOrd(x.round)} to ${pkName(x.to)}`)}</td><td class="num">${m.picks}</td></tr>`).join("")}</tbody></table></div>` +
        `<p class="note kp-season-note">Everyone else has their own pick in all ${NX.rounds} rounds.</p>`
      : `<p class="note">No picks for the ${NX.season} draft have been traded yet.</p>`,
    {cls: "flush-tbl", sub: `From Yahoo's ${NX.season - 1} trades`}) : "";
  const moves = PK.moves || [];
  const pkDate = ts => ts ? new Date(ts * 1000).toLocaleDateString(undefined, {month: "short", day: "numeric", year: "numeric"}) : "—";
  const movesPanel = moves.length ? panel("Every traded pick", `<div class="tablewrap" style="max-height:none"><table><thead><tr><th class="num">Draft</th><th>Traded</th><th>Pick</th><th>From</th><th>To</th><th ${tipAttr("Who made the pick at the draft, and the player taken with it")}>Used on</th></tr></thead><tbody>${
      moves.map(m => `<tr><td class="num">${m.draft}</td><td class="small">${pkDate(m.ts)}</td><td><b>${pkName(m.orig)}'s ${kpOrd(m.round)}</b></td><td>${mname(m.from, 14)}</td><td>${mname(m.to, 14)}</td><td>${m.used_on ? `${esc2(m.used_on)}${m.used_by && m.used_by !== m.to ? ` <span class="small">by ${pkName(m.used_by)}</span>` : ""}` : `<span class="small">${m.draft > Math.max(...(K.seasons_all || [0])) ? "Not drafted yet" : "—"}</span>`}</td></tr>`).join("")}</tbody></table></div>`,
    {cls: "flush-tbl", sub: "Next season's picks traded in Yahoo, newest draft first"}) : "";
  const best = panel("Best keepers ever", `<div class="tablewrap" style="max-height:none"><table>${thead(true)}<tbody>${(K.best || []).slice(0, 10).map(k => row(k, true)).join("")}</tbody></table></div>`, {cls: "flush-tbl", sub: "Most points in the year kept"});
  const bargains = panel("Best bargains", `<div class="tablewrap" style="max-height:none"><table>${thead(true)}<tbody>${(K.bargains || []).slice(0, 8).map(k => row(k, true)).join("")}</tbody></table></div>`, {cls: "flush-tbl", sub: "Kept in the 6th round or later"});
  const busts = panel("Biggest busts", `<div class="tablewrap" style="max-height:none"><table>${thead(true)}<tbody>${(K.busts || []).slice(0, 8).map(k => row(k, true)).join("")}</tbody></table></div>`, {cls: "flush-tbl", sub: "Kept in the first four rounds, fewest points"});
  const most = panel("Most-kept players", `<div class="lrows">${(K.most_kept || []).slice(0, 8).map((p, i) => `<div class="lrow"><div class="rowl"><span class="rankno sm">${i + 1}</span><div><b>${esc2(p.player)}</b> <span class="small">${esc2(p.pos)}</span><div class="small">${p.managers.map(pname).map(esc2).join(", ")} · ${p.seasons.join(", ")}</div></div></div><span class="end"><b class="tnum">${p.times}×</b></span></div>`).join("")}</div>`);
  const mgrs = panel("Keepers by manager", `<div class="tablewrap" style="max-height:none"><table><thead><tr><th>Manager</th><th class="num">Keepers</th><th class="num" ${tipAttr("Average points per keeper, regular season")}>Avg points</th><th>Best keeper</th></tr></thead><tbody>${
    (K.by_manager || []).map(m => `<tr><td>${mname(m.manager, 22)}</td><td class="num">${m.keepers}</td><td class="num"><b>${f1(m.avg)}</b></td><td>${esc2(m.best.player)} <span class="small">${m.best.season}, ${f1(m.best.pts)}</span></td></tr>`).join("")}</tbody></table></div>`, {cls: "flush-tbl"});
  // problems: missing marks or keepers that break a rule; nothing is guessed
  const probs = K.problems || [], need = K.needs_marks || [], needT = PK.needs_trades || [];
  const secs = need.length * 13 + needT.length;
  const fetchBtn = need.length || needT.length ? `<div class="row-actions"><button type="button" class="btn primary" id="kpFetch">Get keeper data from Yahoo</button> <span class="small" id="kpProg">One-time: ${[need.length ? "each team's first-week roster and each season's draft" : "", needT.length ? "each season's trades, for the traded picks" : ""].filter(Boolean).join(", and ")}, about ${Math.max(1, Math.round(secs / 60))} minute${secs >= 90 ? "s" : ""}.</span></div>` : "";
  const problems = probs.length ? `<section class="panel kp-probs"><div class="panel-h"><h2>Problems to fix</h2></div><ul>${probs.map(x => `<li><span class="kp-bad">${icon("alert")}</span> ${esc2(x.text)}</li>`).join("")}</ul>${fetchBtn}</section>` : "";
  const how = howBox([
    ["How keepers are found", "From Yahoo's own keeper marks on each team's first-week roster, with the round from that season's draft. Nothing is guessed: a missing mark or a keeper that breaks a rule is listed under Problems to fix."],
    ["What a keeper costs", `The first year, the round he was drafted the year before; then one round earlier each year he's kept, up to ${K.rules ? K.rules.years : 3} years. A 1st-rounder can be kept once. An undrafted pickup costs a ${kpOrd(K.rules ? K.rules.undrafted_round : 10)}${K.rules && K.rules.undrafted_by_season && Object.keys(K.rules.undrafted_by_season).length ? ` (${Object.entries(K.rules.undrafted_by_season).map(([y, r]) => `${kpOrd(r)} in ${y}`).join(", ")})` : ""}.`],
    ["An earlier round than the cost", "Two keepers costing the same round, or a keeper whose round was traded away, use the next earlier pick. Those show a note saying which, and the next year he counts down from the round he moved to. A later round than the cost is a problem."],
    ["Traded picks", "From Yahoo's trades: a pick traded during a season is a pick in the next season's draft. Each draft is checked against the trades (who picked in whose spot), and anything that doesn't match is listed under Problems to fix."]]);
  return {html: pageHead({eyebrow: "History · Keepers", title: "Keepers", headline, actions: sincePick}) + problems + opts + nextPanel + bySeason + movesPanel + `<div class="two">${best}${mgrs}</div><div class="two">${bargains}${busts}</div>` + most + how,
    after: el => {
      bindSince(el);
      el.querySelectorAll(".kp-more-btn").forEach(b => b.onclick = () => {
        const rows = b.closest(".kp-card").querySelector(".kp-more-rows"), open = rows.hidden;
        rows.hidden = !open; b.setAttribute("aria-expanded", String(open));
        b.textContent = open ? "Show fewer" : `Show ${b.dataset.n} more`;
      });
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
