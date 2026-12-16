// versus.js - Team vs Team: this season (live from Yahoo), any past season or all-time (league history).

// ============================================================ Team vs Team (this season)
function versusData(wp, st) {
  const A = teamName("team"), B = teamName("team2");
  const weeks = [...new Set(wp.rows.map(r => +r.week))].sort((a, b) => a - b);
  const get = (t, w) => wp.rows.find(r => r.team === t && +r.week === w);
  const rows = weeks.map(w => { const a = get(A, w), b = get(B, w);
    return {week: w, [A]: a ? N(a.points) : "", [`${A} vs`]: a ? a.opponent : "", [`${A} result`]: a?.result || "",
            [B]: b ? N(b.points) : "", [`${B} vs`]: b ? b.opponent : "", [`${B} result`]: b?.result || "",
            "head-to-head": a && a.opponent === B ? "⚔️ played each other" : ""}; });
  return {columns: rows.length ? Object.keys(rows[0]) : [], rows};
}
function renderVersus(wp, st) {
  const A = teamName("team"), B = teamName("team2"), {season} = ctxLabel();
  const sA = st.rows.find(r => r.team === A) || {}, sB = st.rows.find(r => r.team === B) || {};
  const done = r => r.result !== "";
  const ga = wp.rows.filter(r => r.team === A && done(r)), gb = wp.rows.filter(r => r.team === B && done(r));
  const pts = g => g.map(r => N(r.points)), avg = v => v.length ? v.reduce((a, b) => a + b, 0) / v.length : 0;
  const va = pts(ga), vb = pts(gb);
  const meets = ga.filter(r => r.opponent === B);
  const wk = [...new Set(wp.rows.map(r => +r.week))].sort((a, b) => a - b);
  const series = [{name: A, color: C.s1, values: wk.map(w => { const r = ga.find(x => +x.week === w); return r ? N(r.points) : null; })},
                  {name: B, color: C.s2, values: wk.map(w => { const r = gb.find(x => +x.week === w); return r ? N(r.points) : null; })}];
  const markIdx = meets.map(r => wk.indexOf(+r.week));
  const line = (label, a, b, better = "high", f = v => v) => {
    const na = N(a), nb = N(b), ab = better === "high" ? na > nb : better === "low" ? na < nb : false, bb = better === "high" ? nb > na : better === "low" ? nb < na : false;
    return `<div class="l ${ab ? "best" : ""}">${f(a)}</div><div class="m">${label}</div><div class="${bb ? "best" : ""}">${f(b)}</div>`;
  };
  const rec = s => `${s.W ?? "—"}-${s.L ?? "—"}${N(s.T) ? "-" + s.T : ""}`;
  const tape = `<div class="tape">
    <div class="l hd">${esc2(A)}<span class="chip" style="background:${C.s1}"></span></div><div class="m">${season}</div><div class="hd"><span class="chip" style="background:${C.s2}"></span>${esc2(B)}</div>
    ${line("Manager", esc2(sA.manager || ""), esc2(sB.manager || ""), "none")}
    ${line("Rank", sA.rank, sB.rank, "low")}
    <div class="l">${rec(sA)}</div><div class="m">Record</div><div>${rec(sB)}</div>
    ${line("Points for", sA.PF, sB.PF, "high", v => f1(N(v)))}
    ${line("Points against", sA.PA, sB.PA, "none", v => f1(N(v)))}
    ${line("Avg per week", avg(va), avg(vb), "high", f1)}
    ${line("Best week", va.length ? Math.max(...va) : 0, vb.length ? Math.max(...vb) : 0, "high", f1)}
    ${line("Worst week", va.length ? Math.min(...va) : 0, vb.length ? Math.min(...vb) : 0, "high", f1)}
    ${line("Weeks over 120", va.filter(v => v >= 120).length, vb.filter(v => v >= 120).length, "high")}
  </div>`;
  const outscored = wk.filter((w, i) => series[0].values[i] != null && series[1].values[i] != null && series[0].values[i] > series[1].values[i]).length;
  const both = wk.filter((w, i) => series[0].values[i] != null && series[1].values[i] != null).length;
  const meetTxt = meets.length ? meets.map(r => `Wk ${r.week}: ${r.result === "W" ? esc2(A) : r.result === "L" ? esc2(B) : "Tie"} ${ps(Math.max(N(r.points), N(r.opp_points)), N(r.points), N(r.opp_points))}–${ps(Math.min(N(r.points), N(r.opp_points)), N(r.points), N(r.opp_points))}`).join(", ") : "Haven't played each other yet this season";
  showSummary(`${A} vs ${B}, ${season}`, "Side by side for this season. Bold marks who's better on each line. The chart shows their scores every week, and shaded weeks are when they played each other.",
    [card("Head-to-head this season", meets.length ? `${meets.filter(r => r.result === "W").length}-${meets.filter(r => r.result === "L").length}` : "—", meetTxt, "hero"),
     card("Outscored the other", `${outscored} of ${both}`, `weeks ${esc2(A)} scored more than ${esc2(B)}`),
     card("Avg difference", `${avg(va) >= avg(vb) ? "+" : ""}${f1(avg(va) - avg(vb))}`, `${esc2(A)} per week vs ${esc2(B)}`)],
    tape + box("Weekly score race", legendHtml([[C.s1, A], [C.s2, B]]) + lines(series, wk.map(w => "Wk " + w), {mark: markIdx})) +
    `<div class="row" style="justify-content:flex-start"><button class="ghost" id="vsAllTime">See their all-time head-to-head</button></div>`);
  $("vsAllTime").onclick = async () => {
    if (!H) { try { await ensureHistory(); } catch (e) { return; } }
    const pick = name => (H.people.find(p => p.latest_team === name) || {}).id;
    const a = pick(A), b = pick(B);
    go2(a && b ? `#/h2h/${encodeURIComponent(a)}/${encodeURIComponent(b)}` : "#/h2h");
  };
}

// ============================================================ Team vs Team: any season or all-time (uses league history)
function fillVsYears(years) {
  const cur = $("season").value, keep = $("vsyear").value;
  const items = [["cur", `This season (${cur})`], ...years.filter(y => String(y) !== String(cur)).map(y => [String(y), String(y)]), ["all", "All-time (every season)"]];
  opts($("vsyear"), items); if ([...$("vsyear").options].some(o => o.value === keep)) $("vsyear").value = keep;
}
function personForSelect(sel) {
  const txt = $(sel).selectedOptions[0]?.textContent || "", [team, mgr] = txt.split(" — ");
  const p = H.people.find(p => p.latest_team === team) || H.people.find(p => p.name === mgr);
  if (!p) throw new Error(`Couldn't match "${team}" to a manager in league history.`);
  return p;
}
function tapeHtml(A, B, mid, rows) {
  const cell = (v, f) => v == null || v === "" ? "—" : f ? f(v) : esc2(v);
  return `<div class="tape">
    <div class="l hd">${esc2(A)}<span class="chip" style="background:${C.s1}"></span></div><div class="m">${esc2(mid)}</div><div class="hd"><span class="chip" style="background:${C.s2}"></span>${esc2(B)}</div>
    ${rows.map(([label, x, y, better, f]) => {
      const nx = typeof x === "number" ? x : NaN, ny = typeof y === "number" ? y : NaN, ok = !isNaN(nx) && !isNaN(ny);
      const ax = ok && (better === "high" ? nx > ny : better === "low" ? nx < ny : false), by_ = ok && (better === "high" ? ny > nx : better === "low" ? ny < nx : false);
      return `<div class="l ${ax ? "best" : ""}">${cell(x, f)}</div><div class="m">${esc2(label)}</div><div class="${by_ ? "best" : ""}">${cell(y, f)}</div>`;
    }).join("")}</div>`;
}
function oriented(pid, games) {
  return games.filter(g => g.a === pid || g.b === pid).map(g => { const s = side(g, pid);
    return {season: g.season, week: g.week, type: g.type, me: s.me, op: s.op, opp: s.opp, team: s.myTeam, r: res(s.me, s.op)}; });
}
const recStr = gs => { const w = gs.filter(g => g.r === "W").length, l = gs.filter(g => g.r === "L").length, t = gs.length - w - l; return `${w}-${l}${t ? "-" + t : ""}`; };
const avgOf = v => v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;

function renderVersusHist(mode) {
  const pA = personForSelect("team"), pB = personForSelect("team2"), A = pA.id, B = pB.id, a = pA.name, b = pB.name;
  const finish = (pid, yr) => (H.finishes.find(f => f.pid === pid && +f.season === +yr && f.finished) || {}).rank ?? null;
  if (mode !== "all") {
    const yr = +mode, gs = H.games.filter(g => g.season === yr), ga = oriented(A, gs), gb = oriented(B, gs);
    if (!ga.length || !gb.length) throw new Error(`${!ga.length ? a : b} wasn't in the league in ${yr}.`);
    const weeks = [...new Set([...ga, ...gb].map(g => g.week))].sort((x, y) => x - y);
    const at = w => ga.find(g => g.week === w), bt = w => gb.find(g => g.week === w);
    const meets = ga.filter(g => g.opp === B), reg = g => g.type === "regular";
    const va = ga.map(g => g.me), vb = gb.map(g => g.me);
    const tA = ga[ga.length - 1].team, tB = gb[gb.length - 1].team;
    const pw = gs => { const p = gs.filter(g => g.type === "playoffs"); return p.length ? recStr(p) : "—"; };
    DATA = {columns: ["week", `${a} (${tA})`, `${a} vs`, `${b} (${tB})`, `${b} vs`, "head-to-head"], rows: weeks.map(w => { const x = at(w), y = bt(w);
      return {week: w, [`${a} (${tA})`]: x ? x.me : "", [`${a} vs`]: x ? NAME(x.opp) : "", [`${b} (${tB})`]: y ? y.me : "", [`${b} vs`]: y ? NAME(y.opp) : "",
              "head-to-head": x && x.opp === B ? "⚔️ played each other" : ""}; })};
    sortCol = null; render();
    const outs = weeks.filter(w => at(w) && bt(w) && at(w).me > bt(w).me).length, both = weeks.filter(w => at(w) && bt(w)).length;
    const meetTxt = meets.length ? meets.map(m => `Wk ${m.week}${m.type !== "regular" ? " (" + m.type + ")" : ""}: ${m.r === "W" ? esc2(a) : m.r === "L" ? esc2(b) : "Tie"} ${ps(Math.max(m.me, m.op), m.me, m.op)}–${ps(Math.min(m.me, m.op), m.me, m.op)}`).join(", ") : `Didn't play each other in ${yr}`;
    showSummary(`${a} vs ${b}, ${yr}`, `${a} was "${tA}" and ${b} was "${tB}" that year. Bold marks who did better on each line. Shaded weeks in the chart are when they played each other.`,
      [card(`Head-to-head in ${yr}`, meets.length ? recStr(meets) : "—", meetTxt, "hero"),
       card("Outscored the other", `${outs} of ${both}`, `weeks ${esc2(a)} scored more than ${esc2(b)}`),
       card("Avg difference", `${avgOf(va) >= avgOf(vb) ? "+" : ""}${f1(avgOf(va) - avgOf(vb))}`, `${esc2(a)} per week vs ${esc2(b)}`)],
      tapeHtml(a, b, String(yr), [
        ["Team", tA, tB, "none"], ["Final finish", finish(A, yr), finish(B, yr), "low", v => ordinal(v)],
        ["Regular season", recStr(ga.filter(reg)), recStr(gb.filter(reg)), "none"], ["Playoffs", pw(ga), pw(gb), "none"],
        ["Points for (reg.)", ga.filter(reg).reduce((t, g) => t + g.me, 0), gb.filter(reg).reduce((t, g) => t + g.me, 0), "high", f1],
        ["Avg per week", avgOf(va), avgOf(vb), "high", f1], ["Best week", Math.max(...va), Math.max(...vb), "high", f1],
        ["Worst week", Math.min(...va), Math.min(...vb), "high", f1], ["Weeks over 120", va.filter(v => v >= 120).length, vb.filter(v => v >= 120).length, "high"]]) +
      box(`Weekly score race, ${yr}`, legendHtml([[C.s1, a], [C.s2, b]]) +
        lines([{name: a, color: C.s1, values: weeks.map(w => at(w)?.me ?? null)}, {name: b, color: C.s2, values: weeks.map(w => bt(w)?.me ?? null)}],
              weeks.map(w => "Wk " + w), {mark: meets.map(m => weeks.indexOf(m.week))})));
    return;
  }
  // ---- all-time
  const ga = oriented(A, H.games), gb = oriented(B, H.games), reg = g => g.type === "regular";
  const yrs = H.seasons.map(s => +s.season);
  const seasonAvg = (gs, y) => avgOf(gs.filter(g => g.season === y).map(g => g.me));
  const titles = pid => H.finishes.filter(f => f.pid === pid && f.finished && f.rank === 1).length;
  const best = pid => { const r = H.finishes.filter(f => f.pid === pid && f.finished && f.rank).map(f => f.rank); return r.length ? Math.min(...r) : null; };
  const nSeasons = gs => new Set(gs.map(g => g.season)).size;
  const pct = gs => { const r = gs.filter(reg); return r.length ? (r.filter(g => g.r === "W").length + r.filter(g => g.r === "T").length / 2) / r.length : null; };
  const h2h = ga.filter(g => g.opp === B), hw = h2h.filter(g => g.r === "W").length, hl = h2h.filter(g => g.r === "L").length;
  const po = gs => { const p = gs.filter(g => g.type === "playoffs"); return p.length ? recStr(p) : "—"; };
  DATA = {columns: ["season", `${a} team`, `${a} record`, `${a} avg`, `${a} finish`, `${b} team`, `${b} record`, `${b} avg`, `${b} finish`, "head-to-head that year"],
    rows: [...yrs].reverse().map(y => { const xa = ga.filter(g => g.season === y), xb = gb.filter(g => g.season === y), hh = xa.filter(g => g.opp === B);
      return {season: y, [`${a} team`]: xa[0]?.team ?? "—", [`${a} record`]: xa.length ? recStr(xa.filter(reg)) : "—", [`${a} avg`]: xa.length ? +avgOf(xa.map(g => g.me)).toFixed(1) : "",
              [`${a} finish`]: finish(A, y) ?? "", [`${b} team`]: xb[0]?.team ?? "—", [`${b} record`]: xb.length ? recStr(xb.filter(reg)) : "—",
              [`${b} avg`]: xb.length ? +avgOf(xb.map(g => g.me)).toFixed(1) : "", [`${b} finish`]: finish(B, y) ?? "", "head-to-head that year": hh.length ? recStr(hh) : ""}; })};
  sortCol = null; render();
  const lead = hw > hl ? `${esc2(a)} leads` : hl > hw ? `${esc2(b)} leads` : "Dead even";
  showSummary(`${a} vs ${b}, all-time`, `Every season both managers have played (${yrs[0]}–${yrs[yrs.length - 1]}), whatever their teams were called. Bold marks who's better on each line.`,
    [card("All-time head-to-head", h2h.length ? recStr(h2h) : "—", h2h.length ? `${lead}, ${h2h.length} games` : "never played each other", "hero"),
     card("Championships", `${titles(A)} – ${titles(B)}`, `${esc2(a)} – ${esc2(b)}`),
     card("Career avg difference", `${avgOf(ga.map(g => g.me)) >= avgOf(gb.map(g => g.me)) ? "+" : ""}${f1(avgOf(ga.map(g => g.me)) - avgOf(gb.map(g => g.me)))}`, `${esc2(a)} per week vs ${esc2(b)}`)],
    tapeHtml(a, b, "career", [
      ["Seasons", nSeasons(ga), nSeasons(gb), "none"], ["Regular season", recStr(ga.filter(reg)), recStr(gb.filter(reg)), "none"],
      ["Win %", pct(ga), pct(gb), "high", v => (100 * v).toFixed(1) + "%"], ["Playoff record", po(ga), po(gb), "none"],
      ["Titles", titles(A), titles(B), "high"], ["Best finish", best(A), best(B), "low", v => ordinal(v)],
      ["Avg per week", avgOf(ga.map(g => g.me)), avgOf(gb.map(g => g.me)), "high", f1],
      ["Best week ever", Math.max(...ga.map(g => g.me)), Math.max(...gb.map(g => g.me)), "high", f1],
      ["Worst week ever", Math.min(...ga.map(g => g.me)), Math.min(...gb.map(g => g.me)), "high", f1]]) +
    box("Average score by season", legendHtml([[C.s1, a], [C.s2, b]]) +
      lines([{name: a, color: C.s1, values: yrs.map(y => seasonAvg(ga, y))}, {name: b, color: C.s2, values: yrs.map(y => seasonAvg(gb, y))}], yrs.map(String))) +
    (h2h.length ? box(`Every meeting (up = ${a} won, down = ${b} won)`, vbars(h2h.map(g => ({x: `'${String(g.season).slice(2)} W${g.week}`, value: g.me - g.op,
      color: g.me >= g.op ? C.s1 : C.s2, tip: `${g.season} Wk ${g.week}${g.type !== "regular" ? " (" + g.type + ")" : ""}: ${a} ${ps(g.me, g.me, g.op)} – ${b} ${ps(g.op, g.me, g.op)}`})))) : ""));
}
