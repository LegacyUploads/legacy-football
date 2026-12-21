// pages-league.js - League details: league facts Yahoo doesn't have, saved by the app on this PC (/api/lore).
// Fields: the punishment's name, the first Plate season, a split championship (co_champions), this season's buy-in and payouts (used only to show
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
  let MG = {merges: []}, FS = null;
  try { MG = await call("/api/merges", {}); } catch (e) { /* older engine: no merging */ }
  try { FS = await call("/api/first_season", {}); } catch (e) { /* older engine: every season counts */ }
  const yearsOf = p => [...new Set((p.teams || []).map(t => +t.season))].sort((a, b) => a - b);
  const span = ys => ys.length ? (ys[0] === ys[ys.length - 1] ? `${ys[0]}` : `${ys[0]}–${ys[ys.length - 1]}`) : "";
  const people = ((typeof H !== "undefined" && H && H.people) || []).slice().sort((a, b) => String(a.name).localeCompare(String(b.name)));
  const mstart = Object.fromEntries(people.map(p => { const m = mgrs[p.id] || {};
    return [p.id, {show: m.display_name || "", same: "", nick: m.nickname || "", team: m.favorite_team || "", bits: (m.bits || []).join("\n"), dont: (m.dont_mention || []).join("\n")}]; }));
  const mrow = p => { const m = mstart[p.id], has = m.nick || m.team || m.bits || m.dont || m.show;
    const mine = yearsOf(p), others = people.filter(o => o.id !== p.id && !yearsOf(o).some(y => mine.includes(y)));
    const inc = (MG.merges || []).filter(x => x.into === p.id);
    return `<details class="lf-mgr" data-pid="${esc2(p.id)}">
      <summary style="cursor:pointer;display:flex;align-items:center;gap:10px">${mchip(p.id, {size: 28, primary: "name", link: false})}<span class="small">${esc2(span(mine))}${has ? ` · ${esc2(m.nick || "details saved")}` : ""}</span></summary>
      <div class="lf-grid" style="margin-top:10px">
        <label>Name to show <input class="lfmShow" type="text" maxlength="30" value="${esc2(m.show)}" placeholder="${esc2(p.yahoo_name || p.name)}" autocomplete="off"><span class="lf-help">Shown everywhere in the app instead of the Yahoo name. Leave it blank to use the nickname.</span></label>
        <label>Same person as <select class="lfmSame"><option value="">No one else</option>${others.map(o => `<option value="${esc2(o.id)}">${esc2(o.name)} (${esc2(span(yearsOf(o)))})</option>`).join("")}</select><span class="lf-help">Merges this manager's seasons into the one you pick. Only managers who never played in the same season are listed.</span></label>
        ${inc.length ? `<div class="lf-merged" style="grid-column:1/-1">Includes seasons merged in from: ${inc.map(x => `<span class="chip">${esc2(x.name)} ${esc2(span(x.years))} <button type="button" class="btn ghost sm lfUndo" data-pid="${esc2(x.from)}">Undo</button></span>`).join(" ")}</div>` : ""}
        <label>Nickname <input class="lfmNick" type="text" maxlength="30" value="${esc2(m.nick)}" autocomplete="off"><span class="lf-help">Shown everywhere in the app and in The Weekly, unless Name to show is filled in.</span></label>
        <label>Favorite NFL team <input class="lfmTeam" type="text" maxlength="30" value="${esc2(m.team)}" placeholder="Dolphins or MIA" autocomplete="off"></label>
        <label>Running jokes <textarea class="lfmBits" rows="4" data-max-lines="8" data-max-len="140" data-noun="running joke">${esc2(m.bits)}</textarea><span class="lf-help">One per line, up to 8, 140 characters each.</span><span class="lf-over" role="alert"></span></label>
        <label>Never mention <textarea class="lfmDont" rows="3" data-max-lines="8" data-max-len="60" data-noun="never-mention line">${esc2(m.dont)}</textarea><span class="lf-help">One per line, up to 8, 60 characters each. The Weekly never writes these about this manager.</span><span class="lf-over" role="alert"></span></label>
      </div></details>`; };
  // split championship: one season and its second champion (lore co_champions; Yahoo's rank-1 team stays champion too)
  const coMap = L.co_champions || {}, coYear = Object.keys(coMap).filter(y => coMap[y]).sort()[0] || "";
  const finishedYrs = seasons.filter(y => (seasonInfo(y) || {}).finished);
  const champOfY = y => (H.finishes.find(f => +f.season === +y && f.rank === 1) || {}).pid;
  const coChoices = y => !y ? [] : H.finishes.filter(f => +f.season === +y && f.pid !== champOfY(y)).sort((a, b) => a.rank - b.rank);
  const coOpts = (y, sel) => !y ? `<option value="">Pick a season first</option>`
    : `<option value="">Pick the second champion</option>` + coChoices(y).map(f => `<option value="${esc2(f.pid)}"${f.pid === sel ? " selected" : ""}>${esc2(pname(f.pid))} (${ordinal(f.rank)})</option>`).join("");
  const coStart = {year: coYear, pid: coYear ? coMap[coYear] : ""};
  const html = head + `<form class="lore-form" id="loreForm" novalidate>
    ${STATUS.demo ? `<p class="note">${icon("info")}<span>Demo mode: these are the demo league's own details, kept separate from your real league's.</span></p>` : ""}
    ${FS && FS.seasons.length > 1 ? `<section class="panel"><div class="panel-h"><h2>League's first season</h2></div>
      <p class="lf-help" style="margin-top:-4px">Yahoo has this league going back to ${FS.seasons[0]}. If the league counts from a later season, pick it and everything before it is left out: records, titles, head-to-head, the Record Book and Elo.</p>
      <div class="lf-grid">
        <label>Count seasons starting in <select id="lfFirst">${FS.seasons.map(y => `<option value="${y}"${(FS.first ? +FS.first : FS.seasons[0]) === y ? " selected" : ""}>${y}${y === FS.seasons[0] ? " (every season Yahoo has)" : ""}</option>`).join("")}</select></label>
        <div style="align-self:end"><button type="button" class="btn" id="lfFirstSave" disabled>Save first season</button></div>
      </div></section>` : ""}
    <section class="panel"><div class="panel-h"><h2>The Plate</h2></div>
      <div class="lf-grid">
        <label>Punishment name <input id="lfName" type="text" maxlength="40" value="${esc2(name)}" autocomplete="off"><span class="lf-help">What the league calls it. Shown everywhere the Plate appears.</span></label>
        <label>First Plate season <select id="lfSince"><option value="">Not tracked</option>${seasons.slice().map(y => `<option value="${y}"${+since === y ? " selected" : ""}>${y}</option>`).join("")}</select>
          <span class="lf-help">That season's last-place finisher was the first to get it.</span></label>
      </div></section>
    <section class="panel"><div class="panel-h"><h2>Split championship</h2></div>
      <p class="lf-help" style="margin-top:-4px">If the league split a title, pick the year and the second champion. Both count as champions everywhere.</p>
      <div class="lf-grid">
        <label>Season <select id="lfCoYear"><option value="">None</option>${finishedYrs.map(y => `<option value="${y}"${String(y) === coYear ? " selected" : ""}>${y}${champOfY(y) ? " (Yahoo champion: " + esc2(pname(champOfY(y))) + ")" : ""}</option>`).join("")}</select></label>
        <label>Second champion <select id="lfCoPid"${coYear ? "" : " disabled"}>${coOpts(coYear, coStart.pid)}</select></label>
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
  return {html, after: el => bindLeagueDetails(el, {name, since, cur, teams, buy: val(m.buy_in), pay: [1, 2, 3].map(i => val(pay[i - 1])), mgr: mstart, co: coStart, coOpts})};
}

function bindLeagueDetails(el, start) {
  const f = el.querySelector("#loreForm"), save = $("lfSave"), status = $("lfStatus");
  const lines = v => v.split("\n").map(x => x.trim()).filter(Boolean);
  const mstate = () => Object.fromEntries([...f.querySelectorAll(".lf-mgr")].map(d => [d.dataset.pid, {
    show: d.querySelector(".lfmShow").value.trim(), same: d.querySelector(".lfmSame").value,
    nick: d.querySelector(".lfmNick").value.trim(), team: d.querySelector(".lfmTeam").value.trim(),
    bits: lines(d.querySelector(".lfmBits").value).join("\n"), dont: lines(d.querySelector(".lfmDont").value).join("\n")}]));
  const state = () => ({name: $("lfName").value.trim(), since: $("lfSince").value, buy: $("lfBuy").value.trim(),
                        pay: [...f.querySelectorAll(".lfPay")].map(i => i.value.trim()), mgr: mstate(), co: {year: $("lfCoYear").value, pid: $("lfCoYear").value ? $("lfCoPid").value : ""}});
  // a new season refills the second-champion list with that season's other managers
  $("lfCoYear").addEventListener("change", () => { const y = $("lfCoYear").value, sel = $("lfCoPid");
    sel.innerHTML = start.coOpts(y, y === start.co.year ? start.co.pid : ""); sel.disabled = !y; });
  const bad = v => v !== "" && (isNaN(+v) || +v < 0);
  // right under each running-jokes / never-mention box: which line is too long, by how much, and too many lines
  function lineLimits() {
    f.querySelectorAll("textarea[data-max-len]").forEach(ta => {
      const max = +ta.dataset.maxLen, most = +ta.dataset.maxLines, noun = ta.dataset.noun;
      const all = ta.value.split("\n"), msgs = [];
      let n = 0;
      all.forEach(raw => { const t = raw.trim(); if (!t) return; n++;
        if (t.length > max) msgs.push(`Line ${n} is ${t.length} characters, ${t.length - max} over the ${max} limit.`); });
      if (n > most) msgs.push(`${n} lines: only ${most} ${noun}s are allowed, so remove ${n - most}.`);
      const out = ta.parentElement.querySelector(".lf-over");
      out.innerHTML = msgs.length ? `${icon("alert")}<span>${msgs.map(esc2).join("<br>")}</span>` : "";
      ta.setAttribute("aria-invalid", String(!!msgs.length));
    });
  }
  function check() {
    lineLimits();
    const s = state();
    // inline problems: say exactly what to fix
    let problem = "";
    f.querySelectorAll("input[type=number]").forEach(i => { const b = bad(i.value.trim()); i.setAttribute("aria-invalid", String(b)); if (b && !problem) problem = `${i.closest("label").firstChild.textContent.trim()}: enter 0 or more.`; });
    if (!s.name) problem = problem || "Punishment name: enter a name (for example The Plate).";
    if (s.co.year && !s.co.pid) problem = problem || `Split championship: pick ${s.co.year}'s second champion, or set the season to None.`;
    for (const [pid, m] of Object.entries(s.mgr)) {
      const who = pname(pid), bits = m.bits ? m.bits.split("\n") : [], dont = m.dont ? m.dont.split("\n") : [];
      if (bits.length > 8) problem = problem || `${who}: at most 8 running jokes.`;
      const long = bits.findIndex(b => b.length > 140);
      if (long >= 0) problem = problem || `${who}: running joke ${long + 1} is ${bits[long].length - 140} characters too long (140 at most).`;
      if (dont.length > 8) problem = problem || `${who}: at most 8 never-mention lines.`;
      const longD = dont.findIndex(b => b.length > 60);
      if (longD >= 0) problem = problem || `${who}: never-mention line ${longD + 1} is ${dont[longD].length - 60} characters too long (60 at most).`;
    }
    // the pot check line: payouts vs pot (teams x buy-in); a mismatch is flagged but can still be saved
    const buy = +s.buy || 0, pot = start.teams * buy, paid = s.pay.reduce((t, v) => t + (+v || 0), 0), line = $("lfCheck");
    if (!s.buy && !s.pay.some(Boolean)) { line.className = "lf-check"; line.innerHTML = "No buy-in entered for this season yet."; }
    else {
      const ok = Math.abs(paid - pot) < 0.005;
      line.className = "lf-check " + (ok ? "ok" : "warn");
      line.innerHTML = `${icon(ok ? "info" : "alert")}<span>Payouts ${money(paid)} of ${money(pot)} pot (${start.teams} teams × ${money(buy)})${ok ? "" : `: ${paid > pot ? money(paid - pot) + " more than the pot" : money(pot - paid) + " short"}. You can still save.`}</span>`;
    }
    const changed = JSON.stringify(s) !== JSON.stringify({name: start.name, since: start.since == null ? "" : String(start.since), buy: start.buy, pay: start.pay, mgr: start.mgr, co: start.co});
    save.disabled = !changed || !!problem;
    showErr($("lfErr"), problem || null);
    if (changed) status.textContent = "";
    return s;
  }
  f.addEventListener("input", check); f.addEventListener("change", check);
  const fsSel = $("lfFirst"), fsBtn = $("lfFirstSave");
  if (fsSel && fsBtn) {
    const fs0 = fsSel.value;
    fsSel.addEventListener("change", () => { fsBtn.disabled = fsSel.value === fs0; });
    fsBtn.addEventListener("click", async () => {
      fsBtn.disabled = true;
      const y = +fsSel.value;
      try {
        await call("/api/first_season", {season: y === +fsSel.options[0].value ? null : y});   // the earliest = every season
        clearApiCache(); HIST_KEY = null; H = null;
        toast(`Counting from ${y}. Reloading the league…`); setTimeout(() => location.reload(), 600);
      } catch (err) { fsBtn.disabled = false; showErr($("lfErr"), `Couldn't save the first season: ${err.message}`); }
    });
  }
  f.querySelectorAll(".lfUndo").forEach(b => b.addEventListener("click", async () => {
    b.disabled = true;
    try { await call("/api/merges/save", {undo: b.dataset.pid}); clearApiCache(); HIST_KEY = null; location.reload(); }
    catch (err) { b.disabled = false; showErr($("lfErr"), `Couldn't undo: ${err.message}`); }
  }));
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
    if (s.co.year !== start.co.year || s.co.pid !== start.co.pid) {
      const cc = {};
      if (start.co.year && start.co.year !== s.co.year) cc[start.co.year] = null;   // moved or cleared: drop the old season
      if (s.co.year) cc[s.co.year] = s.co.pid;
      patch.co_champions = cc;
    }
    const mp = {}, merges = [];
    for (const [pid, m] of Object.entries(s.mgr)) {
      if (m.same) merges.push({from: pid, into: m.same});
      const {same, ...rest} = m, {same: _s, ...was} = start.mgr[pid] || {};
      if (JSON.stringify(rest) === JSON.stringify(was)) continue;
      mp[pid] = {display_name: m.show, nickname: m.nick, favorite_team: m.team, bits: m.bits ? m.bits.split("\n") : [], dont_mention: m.dont ? m.dont.split("\n") : []};
    }
    if (Object.keys(mp).length) patch.managers = mp;
    save.disabled = true; status.innerHTML = `<span class="spin"></span> Saving…`;
    try {
      const r = Object.keys(patch).length ? await saveLore(patch) : null;
      for (const mg of merges) await call("/api/merges/save", {merge: mg});
      if (merges.length) { clearApiCache(); HIST_KEY = null; toast("Merged. Reloading the league…"); setTimeout(() => location.reload(), 600); return; }
      LORE = r && typeof r === "object" && !Array.isArray(r) && (r.seasons || r.plate) ? r : LORE;
      Object.assign(start, {name: s.name, since: s.since ? +s.since : null, buy: s.buy, pay: s.pay, mgr: s.mgr, co: {...s.co}});
      if (Object.values(mp).some(x => x.display_name !== undefined || x.nickname !== undefined)) { clearApiCache(); HIST_KEY = null; }
      status.innerHTML = `${icon("info", "inl")} Saved`;
      clearApiCache(); HIST_KEY = null;   // the Plate and this season's stakes come from these details: reload them next time
    } catch (err) {
      status.textContent = "";
      check();   // re-enable Save first; then show what to fix (check() clears old messages)
      showErr($("lfErr"), isMissing(err) ? "Saving needs the new stats engine (1.4). Nothing was saved." : `Couldn't save: ${friendlyLoreError(err.message)}. Fix that and press Save again.`);
      clearApiCache(); HIST_KEY = null;
    }
  });
  check();
}

// "managers[DEMO3].favorite_team: ..." reads better as "Steve's favorite NFL team: ..."
function friendlyLoreError(msg) {
  const label = {display_name: "name to show", nickname: "nickname", favorite_team: "favorite NFL team", bits: "running jokes", dont_mention: "never-mention list"};
  return String(msg || "").replace(/managers\[([^\]]+)\]\.(\w+)(\[\d+\])?/g, (m, pid, f) => `${pname(pid)}'s ${label[f] || f.replace(/_/g, " ")}`);
}
