// pages-league.js - League details: league facts Yahoo doesn't have, saved by the app on this PC (/api/lore).
// Fields: the punishment's name, the first Plate season, and this season's buy-in and payouts (used only to show
// what's at stake). Loads with /api/lore {}, saves with /api/lore/save {patch}.

async function pgLeagueDetails() {
  const head = pageHead({eyebrow: "League", title: "League details", headline: "League facts Yahoo doesn't have. They feed the Plate and this season's stakes."});
  let L;
  try { L = await getLore(); LORE = L; }
  catch (e) {
    return head + (isMissing(e) ? stateBox("League details aren't available yet",
      "Editing league details needs the new stats engine that ships with Legacy Football 1.4. Everything else still works; update the app and reload to turn it on.", {icon: "plug"})
      : unavailable(e, "League details"));
  }
  const seasons = (L.seasons || seasonNums()).map(Number).sort((a, b) => b - a);
  const cur = +(L.current_season || seasons[0]);
  const teamsCount = v => Array.isArray(v) ? v.length : typeof v === "object" && v ? (v.teams || Object.keys(v).length) : +v || 0;
  const tbs = L.teams_by_season || {}, teams = teamsCount(tbs[cur] ?? tbs[String(cur)]) || new Set(gamesOf(cur).flatMap(g => [g.a, g.b])).size;
  const m = ((L.money || {}).seasons || {})[cur] || ((L.money || {}).seasons || {})[String(cur)] || {};
  const pay = (m.payouts || []).map(p => typeof p === "number" ? p : p && p.amount);
  const name = L.sacko_name || (L.plate || {}).name || "The Plate", since = (L.plate || {}).since ?? null;
  const val = v => v == null || v === "" ? "" : String(v);
  const html = head + `<form class="lore-form" id="loreForm" novalidate>
    ${STATUS.demo ? `<p class="note">${icon("info")}<span>Demo mode: these are the demo league's own details, kept separate from your real league's.</span></p>` : ""}
    <section class="panel"><div class="panel-h"><h2>The Plate</h2></div>
      <div class="lf-grid">
        <label>Punishment name <input id="lfName" type="text" maxlength="40" value="${esc2(name)}" autocomplete="off"><span class="lf-help">What the league calls it. Shown everywhere the Plate appears.</span></label>
        <label>First Plate season <select id="lfSince"><option value="">Not tracked</option>${seasons.slice().map(y => `<option value="${y}"${+since === y ? " selected" : ""}>${y}</option>`).join("")}</select>
          <span class="lf-help">That season's last-place finisher was the first to get it.</span></label>
      </div></section>
    <section class="panel"><div class="panel-h"><h2>This season's buy-in and payouts</h2><span class="sub-t">${cur} season</span></div>
      <p class="lf-help" style="margin-top:-4px">Used only to show what's at stake this season.</p>
      <div class="lf-money">
        <label>Buy-in per team ($) <input id="lfBuy" type="number" min="0" step="any" inputmode="decimal" value="${esc2(val(m.buy_in))}"></label>
        ${[1, 2, 3].map(i => `<label>${ordinal(i)} place payout ($) <input class="lfPay" data-place="${i}" type="number" min="0" step="any" inputmode="decimal" value="${esc2(val(pay[i - 1]))}"></label>`).join("")}
      </div>
      <p class="lf-check" id="lfCheck" aria-live="polite"></p></section>
    <div class="lf-actions"><button type="submit" class="btn primary" id="lfSave" disabled>Save</button><span class="lf-status" id="lfStatus" role="status" aria-live="polite"></span>
      <span class="grow"></span><span class="small">${icon("info", "inl")} Saved on this PC only. Never uploaded.</span></div>
    <div id="lfErr" class="err hidden" role="alert"></div></form>`;
  return {html, after: el => bindLeagueDetails(el, {name, since, cur, teams, buy: val(m.buy_in), pay: [1, 2, 3].map(i => val(pay[i - 1]))})};
}

function bindLeagueDetails(el, start) {
  const f = el.querySelector("#loreForm"), save = $("lfSave"), status = $("lfStatus");
  const state = () => ({name: $("lfName").value.trim(), since: $("lfSince").value, buy: $("lfBuy").value.trim(),
                        pay: [...f.querySelectorAll(".lfPay")].map(i => i.value.trim())});
  const bad = v => v !== "" && (isNaN(+v) || +v < 0);
  function check() {
    const s = state();
    // inline problems: say exactly what to fix
    let problem = "";
    f.querySelectorAll("input[type=number]").forEach(i => { const b = bad(i.value.trim()); i.setAttribute("aria-invalid", String(b)); if (b && !problem) problem = `${i.closest("label").firstChild.textContent.trim()}: enter 0 or more.`; });
    if (!s.name) problem = problem || "Punishment name: enter a name (for example The Plate).";
    // the pot check line: payouts vs pot (teams x buy-in); a mismatch is flagged but can still be saved
    const buy = +s.buy || 0, pot = start.teams * buy, paid = s.pay.reduce((t, v) => t + (+v || 0), 0), line = $("lfCheck");
    if (!s.buy && !s.pay.some(Boolean)) { line.className = "lf-check"; line.innerHTML = "No buy-in entered for this season yet."; }
    else {
      const ok = Math.abs(paid - pot) < 0.005;
      line.className = "lf-check " + (ok ? "ok" : "warn");
      line.innerHTML = `${icon(ok ? "info" : "alert")}<span>Payouts ${money(paid)} of ${money(pot)} pot (${start.teams} teams × ${money(buy)})${ok ? "" : `: ${paid > pot ? money(paid - pot) + " more than the pot" : money(pot - paid) + " short"}. You can still save.`}</span>`;
    }
    const changed = JSON.stringify(s) !== JSON.stringify({name: start.name, since: start.since == null ? "" : String(start.since), buy: start.buy, pay: start.pay});
    save.disabled = !changed || !!problem;
    showErr($("lfErr"), problem || null);
    if (changed) status.textContent = "";
    return s;
  }
  f.addEventListener("input", check); f.addEventListener("change", check);
  f.addEventListener("submit", async e => {
    e.preventDefault();
    const s = check(); if (save.disabled) return;
    const patch = {};
    if (s.name !== start.name) patch.sacko_name = s.name;
    if (s.since !== (start.since == null ? "" : String(start.since))) patch.plate = {since: s.since ? +s.since : null};
    if (s.buy !== start.buy || JSON.stringify(s.pay) !== JSON.stringify(start.pay)) {
      const payouts = s.pay.map(v => v === "" ? null : +v); while (payouts.length && payouts[payouts.length - 1] == null) payouts.pop();
      patch.money = {seasons: {[String(start.cur)]: {buy_in: s.buy === "" ? null : +s.buy, payouts}}};
    }
    save.disabled = true; status.innerHTML = `<span class="spin"></span> Saving…`;
    try {
      const r = await saveLore(patch);
      LORE = r && typeof r === "object" && !Array.isArray(r) && (r.seasons || r.plate) ? r : LORE;
      Object.assign(start, {name: s.name, since: s.since ? +s.since : null, buy: s.buy, pay: s.pay});
      status.innerHTML = `${icon("info", "inl")} Saved`;
      clearApiCache(); HIST_KEY = null;   // the Plate and this season's stakes come from these details: reload them next time
    } catch (err) {
      status.textContent = "";
      check();   // re-enable Save first; then show what to fix (check() clears old messages)
      showErr($("lfErr"), isMissing(err) ? "Saving needs the new stats engine (1.4). Nothing was saved." : `Couldn't save: ${err.message}. Fix that and press Save again.`);
    }
  });
  check();
}
