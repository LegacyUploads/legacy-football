// pages-league.js - League details: league facts Yahoo doesn't have, saved by the app on this PC (/api/lore).
// Fields: the punishment's name, the first Plate season, this season's buy-in and payouts (used only to show
// what's at stake), and per manager a nickname, favorite NFL team, running jokes and a never-mention list (the
// Weekly's trash talk plays off them). Loads with /api/lore {}, saves with /api/lore/save {patch}.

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
  const mgrs = L.managers || {};
  const people = ((typeof H !== "undefined" && H && H.people) || []).slice().sort((a, b) => String(a.name).localeCompare(String(b.name)));
  const mstart = Object.fromEntries(people.map(p => { const m = mgrs[p.id] || {};
    return [p.id, {nick: m.nickname || "", team: m.favorite_team || "", bits: (m.bits || []).join("\n"), dont: (m.dont_mention || []).join("\n")}]; }));
  const mrow = p => { const m = mstart[p.id], has = m.nick || m.team || m.bits || m.dont;
    return `<details class="lf-mgr" data-pid="${esc2(p.id)}">
      <summary style="cursor:pointer;display:flex;align-items:center;gap:10px">${mchip(p.id, {size: 28, primary: "name", link: false})}${has ? `<span class="small">${esc2(m.nick || "details saved")}</span>` : ""}</summary>
      <div class="lf-grid" style="margin-top:10px">
        <label>Nickname <input class="lfmNick" type="text" maxlength="30" value="${esc2(m.nick)}" autocomplete="off"></label>
        <label>Favorite NFL team <input class="lfmTeam" type="text" maxlength="30" value="${esc2(m.team)}" placeholder="Dolphins or MIA" autocomplete="off"></label>
        <label>Running jokes <textarea class="lfmBits" rows="4">${esc2(m.bits)}</textarea><span class="lf-help">One per line, up to 8, 140 characters each.</span></label>
        <label>Never mention <textarea class="lfmDont" rows="3">${esc2(m.dont)}</textarea><span class="lf-help">One per line, up to 8. The Weekly never writes these about this manager.</span></label>
      </div></details>`; };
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
    ${people.length ? `<section class="panel"><div class="panel-h"><h2>Managers</h2></div>
      <p class="lf-help" style="margin-top:-4px">Short league-banter lines work best, e.g. 'Still talks about the 2021 title' or 'Starts a kicker on bye at least once a year'. The Weekly's trash talk plays off them now and then.</p>
      ${people.map(mrow).join("")}</section>` : ""}
    <div class="lf-actions"><button type="submit" class="btn primary" id="lfSave" disabled>Save</button><span class="lf-status" id="lfStatus" role="status" aria-live="polite"></span>
      <span class="grow"></span><span class="small">${icon("info", "inl")} Saved on this PC only. Never uploaded.</span></div>
    <div id="lfErr" class="err hidden" role="alert"></div></form>`;
  return {html, after: el => bindLeagueDetails(el, {name, since, cur, teams, buy: val(m.buy_in), pay: [1, 2, 3].map(i => val(pay[i - 1])), mgr: mstart})};
}

function bindLeagueDetails(el, start) {
  const f = el.querySelector("#loreForm"), save = $("lfSave"), status = $("lfStatus");
  const lines = v => v.split("\n").map(x => x.trim()).filter(Boolean);
  const mstate = () => Object.fromEntries([...f.querySelectorAll(".lf-mgr")].map(d => [d.dataset.pid, {
    nick: d.querySelector(".lfmNick").value.trim(), team: d.querySelector(".lfmTeam").value.trim(),
    bits: lines(d.querySelector(".lfmBits").value).join("\n"), dont: lines(d.querySelector(".lfmDont").value).join("\n")}]));
  const state = () => ({name: $("lfName").value.trim(), since: $("lfSince").value, buy: $("lfBuy").value.trim(),
                        pay: [...f.querySelectorAll(".lfPay")].map(i => i.value.trim()), mgr: mstate()});
  const bad = v => v !== "" && (isNaN(+v) || +v < 0);
  function check() {
    const s = state();
    // inline problems: say exactly what to fix
    let problem = "";
    f.querySelectorAll("input[type=number]").forEach(i => { const b = bad(i.value.trim()); i.setAttribute("aria-invalid", String(b)); if (b && !problem) problem = `${i.closest("label").firstChild.textContent.trim()}: enter 0 or more.`; });
    if (!s.name) problem = problem || "Punishment name: enter a name (for example The Plate).";
    for (const [pid, m] of Object.entries(s.mgr)) {
      const who = pname(pid), bits = m.bits ? m.bits.split("\n") : [], dont = m.dont ? m.dont.split("\n") : [];
      if (bits.length > 8) problem = problem || `${who}: at most 8 running jokes.`;
      if (bits.some(b => b.length > 140)) problem = problem || `${who}: each running joke can be at most 140 characters.`;
      if (dont.length > 8) problem = problem || `${who}: at most 8 never-mention lines.`;
      if (dont.some(b => b.length > 60)) problem = problem || `${who}: each never-mention line can be at most 60 characters.`;
    }
    // the pot check line: payouts vs pot (teams x buy-in); a mismatch is flagged but can still be saved
    const buy = +s.buy || 0, pot = start.teams * buy, paid = s.pay.reduce((t, v) => t + (+v || 0), 0), line = $("lfCheck");
    if (!s.buy && !s.pay.some(Boolean)) { line.className = "lf-check"; line.innerHTML = "No buy-in entered for this season yet."; }
    else {
      const ok = Math.abs(paid - pot) < 0.005;
      line.className = "lf-check " + (ok ? "ok" : "warn");
      line.innerHTML = `${icon(ok ? "info" : "alert")}<span>Payouts ${money(paid)} of ${money(pot)} pot (${start.teams} teams × ${money(buy)})${ok ? "" : `: ${paid > pot ? money(paid - pot) + " more than the pot" : money(pot - paid) + " short"}. You can still save.`}</span>`;
    }
    const changed = JSON.stringify(s) !== JSON.stringify({name: start.name, since: start.since == null ? "" : String(start.since), buy: start.buy, pay: start.pay, mgr: start.mgr});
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
    const mp = {};
    for (const [pid, m] of Object.entries(s.mgr)) {
      if (JSON.stringify(m) === JSON.stringify(start.mgr[pid])) continue;
      mp[pid] = {nickname: m.nick, favorite_team: m.team, bits: m.bits ? m.bits.split("\n") : [], dont_mention: m.dont ? m.dont.split("\n") : []};
    }
    if (Object.keys(mp).length) patch.managers = mp;
    save.disabled = true; status.innerHTML = `<span class="spin"></span> Saving…`;
    try {
      const r = await saveLore(patch);
      LORE = r && typeof r === "object" && !Array.isArray(r) && (r.seasons || r.plate) ? r : LORE;
      Object.assign(start, {name: s.name, since: s.since ? +s.since : null, buy: s.buy, pay: s.pay, mgr: s.mgr});
      status.innerHTML = `${icon("info", "inl")} Saved`;
      clearApiCache(); HIST_KEY = null;   // the Plate and this season's stakes come from these details: reload them next time
    } catch (err) {
      status.textContent = "";
      check();   // re-enable Save first; then show what to fix (check() clears old messages)
      showErr($("lfErr"), isMissing(err) ? "Saving needs the new stats engine (1.4). Nothing was saved." : `Couldn't save: ${friendlyLoreError(err.message)}. Fix that and press Save again.`);
    }
  });
  check();
}

// "managers[DEMO3].favorite_team: ..." reads better as "Steve's favorite NFL team: ..."
function friendlyLoreError(msg) {
  const label = {nickname: "nickname", favorite_team: "favorite NFL team", bits: "running jokes", dont_mention: "never-mention list"};
  return String(msg || "").replace(/managers\[([^\]]+)\]\.(\w+)(\[\d+\])?/g, (m, pid, f) => `${pname(pid)}'s ${label[f] || f.replace(/_/g, " ")}`);
}
