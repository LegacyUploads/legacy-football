// nav.js - app shell: start-up, sign-in and demo mode, league/season pickers, sidebar, stream mode.
// Loaded last: it wires the page together and calls init().

// ============================================================ start-up
async function init() {
  STATUS = await call("/api/status");
  $("appVer").textContent = "v" + STATUS.version;
  const y = STATUS.this_year, seasons = [];
  // NFL season year = the year it kicks off (Jan/Feb games belong to last year's season)
  const cur = new Date().getMonth() < 2 ? y - 1 : y;
  for (let s = cur; s >= cur - 10; s--) seasons.push([s, s]);
  opts($("season"), seasons);
  opts($("report"), Object.entries(STATUS.reports).map(([k, v]) => [k, v.label]));
  fillVsYears(seasons.map(s => s[0]));
  opts($("week"), [["", "Current"], ...Array.from({length:18}, (_, i) => [i+1, "Week " + (i+1)])]);
  $("ruri").value = STATUS.redirect_uri && STATUS.redirect_uri !== "oob" ? STATUS.redirect_uri : "https://localhost:8080";
  $("demoBtn").textContent = STATUS.demo ? "Demo mode: ON" : "Demo mode: OFF";
  $("demoPill").classList.toggle("hidden", !STATUS.demo);
  $("signinBtn").classList.toggle("hidden", STATUS.demo);
  setAuth(STATUS.signed_in);
  toggleFields();
  if (STATUS.signed_in) loadLeagues().then(() => { if ($("league").value) navTo("r:standings"); });
}
function setAuth(ok) {
  $("authPill").textContent = ok ? "Signed in" : "Not signed in";
  $("authPill").classList.toggle("ok", ok);
  $("signinBtn").textContent = ok ? "Re-connect Yahoo" : "Sign in to Yahoo";
  if (!ok) $("authDlg").showModal();
}
function toggleFields() {
  const f = (STATUS.reports[$("report").value] || {}).fields || [];
  document.querySelectorAll("[data-f]").forEach(el => el.classList.toggle("hidden", !f.includes(el.dataset.f)));
  $("repBar").classList.toggle("hidden", !f.length);
}

async function loadLeagues() {
  $("league").innerHTML = "<option>Loading…</option>";
  try {
    const d = await call("/api/leagues", {season: $("season").value});
    if (!d.rows.length) { opts($("league"), [["", "No leagues that season"]]); return; }
    opts($("league"), d.rows.map(r => [r.league_key, `${r.name} (${r.teams} teams)`]));
    const def = STATUS.default_league;
    const match = d.rows.find(r => r.league_key === def || String(r.league_id) === String(def));
    if (match) $("league").value = match.league_key;
    setLgName();
    loadTeams();
  } catch (e) { opts($("league"), [["", "Couldn't load leagues"]]); showErr($("err"), e); }
}
async function loadTeams() {
  if (!$("league").value) return;
  try {
    const d = await call("/api/teams", {league: $("league").value});
    const tm = d.rows.map(r => [r.team_id, `${r.team} — ${r.manager}`]);
    opts($("team"), tm, true); opts($("team2"), tm, true);
    if ($("team2").value === $("team").value && tm.length > 1) $("team2").value = tm[1][0];
  } catch (e) { showErr($("err"), e); }
}

// ============================================================ pickers
$("report").onchange = toggleFields;
$("season").onchange = () => { fillVsYears([...$("season").options].map(o => o.value)); STATUS.signed_in && loadLeagues(); };
// Changing the league: load its teams, forget the old league's history, then reopen the report on screen.
$("league").onchange = () => {
  loadTeams(); setLgName();
  forgetHistory();
  setTimeout(() => {
    const cur = document.querySelector(".nav.on"); if (cur && cur.dataset.go.startsWith("r:")) navTo(cur.dataset.go);
  }, 400);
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
        $("authDlg").close(); STATUS.signed_in = true; setAuth(true); loadLeagues(); }
  catch (e) { showErr($("authErr"), e); }
};

// ============================================================ stream mode
function setStream(on) {
  document.body.classList.toggle("stream", on);
  $("streamExit").classList.toggle("hidden", !on);
}
$("streamBtn").onclick = () => setStream(true);
$("streamExit").onclick = () => setStream(false);
document.addEventListener("keydown", e => { if (e.key === "Escape") setStream(false); });

// ============================================================ sidebar navigation
function showSection(n) {
  $("goBtn").classList.toggle("hidden", n !== "reports");
  $("tab-reports").classList.toggle("hidden", n !== "reports");
  $("tab-history").classList.toggle("hidden", n !== "history");
}
function navMark(key) {
  let label = "";
  document.querySelectorAll(".nav").forEach(b => { const on = b.dataset.go === key; b.classList.toggle("on", on); if (on) label = b.textContent; });
  if (label) $("pageTitle").textContent = label;
}
async function navTo(key) {
  const [kind, v] = key.split(":");
  navMark(key);
  if (kind === "r") {
    showSection("reports");
    $("report").value = v; toggleFields(); go();
  } else {
    showSection("history");
    if (!H) await loadHistory(false);
    if (H) setView(v);
  }
}
document.querySelectorAll(".nav").forEach(b => b.onclick = () => navTo(b.dataset.go));
// filters reload the open report as soon as they change
["team", "team2", "vsyear", "week", "position", "status", "sort", "txtype", "count", "search"].forEach(id =>
  $(id).addEventListener("change", () => { if (!$("tab-reports").classList.contains("hidden")) go(); }));

// ============================================================ go
init().catch(e => showErr($("err"), e));
