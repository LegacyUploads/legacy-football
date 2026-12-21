// nav.js - start-up: status, sign-in dialog and demo mode, league list and team pickers, then the first route.
// Loaded last: it wires the page together and calls init().

// ============================================================ chrome that needs icons
function decorate() {
  $("railBtn").innerHTML = icon("rail");
  $("searchBtn").innerHTML = `${icon("search")}<span class="lbl">Search pages and managers</span><kbd>Ctrl K</kbd>`;
  $("goBtn").innerHTML = `${icon("refresh")}<span class="tb-hide-m tb-hide-xl">Update</span>`;
  $("goBtn").setAttribute("aria-label", "Update from Yahoo");
  $("presentBtn").innerHTML = icon("expand");
  $("bcastBtn").innerHTML = `${icon("cast")}<span class="tb-hide-m">Broadcast</span>`;
  $("bcastBtn").setAttribute("aria-label", "Broadcast the selected week");
  $("palIcon").innerHTML = icon("search");
  renderNav();
  setRail(!!store.get("rail", false));
}

// ============================================================ start-up
async function init() {
  decorate();
  STATUS = await call("/api/status");
  $("appVer").textContent = "v" + STATUS.version;
  opts($("report"), Object.entries(STATUS.reports).map(([k, v]) => [k, v.label]));
  fillSeasonPicker();
  $("ruri").value = STATUS.redirect_uri && STATUS.redirect_uri !== "oob" ? STATUS.redirect_uri : "https://localhost:8080";
  $("demoBtn").textContent = STATUS.demo ? "Demo mode: ON" : "Demo mode: OFF";
  $("demoBtn").setAttribute("aria-pressed", String(!!STATUS.demo));
  $("demoPill").classList.toggle("hidden", !STATUS.demo);
  $("signinBtn").classList.toggle("hidden", STATUS.demo);
  setAuth(STATUS.signed_in);
  toggleFields();
  if (STATUS.signed_in) { await loadLeagues(); await loadLore(); }
  checkConnection();   // the top bar's Yahoo status; uses what the league list just learned when it can
  route();
}
function setAuth(ok) {
  $("authPill").textContent = ok ? (STATUS.demo ? "Demo league" : "Signed in") : "Not signed in";
  $("authPill").classList.toggle("ok", ok);
  $("signinBtn").textContent = ok ? "Re-connect Yahoo" : "Sign in to Yahoo";
  if (!ok) $("authDlg").showModal();
}
function toggleFields() {
  const f = (STATUS.reports[$("report").value] || {}).fields || [];
  document.querySelectorAll("[data-f]").forEach(el => el.classList.toggle("hidden", !f.includes(el.dataset.f)));
  $("repBar").classList.toggle("hidden", !f.some(x => x !== "week"));
}

// The league list comes from the newest season Yahoo has for you (last season if this one isn't set up yet).
async function loadLeagues() {
  $("league").innerHTML = "<option>Loading…</option>";
  try {
    const y = STATUS.this_year || new Date().getFullYear(), cur = new Date().getMonth() < 2 ? y - 1 : y;
    let d = null;
    for (const s of [cur, cur - 1]) { d = await call("/api/leagues", {season: s}); if (d.rows.length) break; }
    LEAGUES = d.rows;
    if (!d.rows.length) { opts($("league"), [["", "No leagues found"]]); return; }
    opts($("league"), d.rows.map(r => [r.league_key, `${r.name} (${r.teams} teams)`]));
    const def = STATUS.default_league;
    const match = d.rows.find(r => r.league_key === def || String(r.league_id) === String(def));
    if (match) $("league").value = match.league_key;
    setLgName();
    loadTeams();
  } catch (e) { opts($("league"), [["", "Couldn't load leagues"]]); showErr($("err"), e); checkConnection(); }
}
const anchorSeason = () => +((LEAGUES.find(r => r.league_key === anchorLeague()) || {}).season) || null;
// Yahoo gives every season its own league key; reports for a past season use that season's key (from history).
async function leagueFor(season) {
  if (!season || +season === anchorSeason()) return anchorLeague();
  try { await ensureHistory(); } catch (e) { return anchorLeague(); }
  const si = seasonInfo(season);
  return si && si.league_key ? si.league_key : anchorLeague();
}
async function loadTeams() {
  if (!anchorLeague()) return;
  try {
    const d = await call("/api/teams", {league: await leagueFor(STATE.season)});
    const tm = d.rows.map(r => [r.team_id, `${r.team} — ${r.manager}`]);
    opts($("team"), tm, true); opts($("team2"), tm, true);
    if ($("team2").value === $("team").value && tm.length > 1) $("team2").value = tm[1][0];
  } catch (e) { showErr($("err"), e); }
}

// ============================================================ pickers
$("report").onchange = toggleFields;
// Changing the league: forget the old league's history and data, then reopen the page on screen.
$("league").onchange = () => {
  setLgName(); forgetHistory(); clearApiCache();
  loadTeams(); route();
};
function setLgName() { const t = $("league").selectedOptions[0]?.textContent || ""; $("lgName").textContent = $("league").value ? t.replace(/ \(\d+ teams\)$/, "") : ""; }

// ============================================================ sign-in dialog and demo mode
$("signinBtn").onclick = () => $("authDlg").showModal();
$("demoBtn").onclick = async () => { await call("/api/demo", {on: !STATUS.demo}); location.reload(); };
$("cancelAuth").onclick = () => $("authDlg").close();
$("tryDemo").onclick = async () => { await call("/api/demo", {on: true}); location.reload(); };
$("openYahoo").onclick = async () => {
  showErr($("authErr"), null);
  try { const d = await call("/api/auth/start", {client_id: $("cid").value, client_secret: $("csec").value, redirect_uri: $("ruri").value});
        window.open(d.url, "_blank"); $("code").focus(); }
  catch (e) { showErr($("authErr"), e); }
};
$("finishAuth").onclick = async () => {
  showErr($("authErr"), null);
  try { await call("/api/auth/finish", {code: $("code").value});
        $("authDlg").close(); STATUS.signed_in = true; setAuth(true); await loadLeagues(); checkConnection(); route(); }
  catch (e) { showErr($("authErr"), e); }
};

// a small promise-based confirm, styled like the rest of the app
function confirmBox(title, text, yes = "Continue") {
  return new Promise(res => {
    const d = $("confirmDlg"); $("confirmTitle").textContent = title; $("confirmText").textContent = text; $("confirmYes").textContent = yes;
    const done = v => { d.close(); res(v); };
    $("confirmYes").onclick = () => done(true); $("confirmNo").onclick = () => done(false);
    d.oncancel = () => res(false);
    d.showModal(); $("confirmNo").focus();
  });
}

// filters reload the open report as soon as they change
["team", "team2", "vsyear", "position", "status", "sort", "txtype", "count", "search"].forEach(id =>
  $(id).addEventListener("change", () => { if (!$("tab-reports").classList.contains("hidden")) go(); }));

// ============================================================ go
init().catch(e => { showErr($("err"), e); $("page").innerHTML = stateBox("The app didn't start", esc2(e.message || e), {err: true}); });
