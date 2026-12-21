// router.js - app shell: page registry, sidebar navigation, hash routing (#/standings, #/manager/<pid>,
// #/weekly/2026/13 ...), the global season/week pickers, Ctrl-K quick search, the icon rail / mobile drawer
// and "present page" mode (the classic stream mode).

// ============================================================ pages
// report: a classic Yahoo report (reports.js); hist: a classic league-history view (history.js); render: a 1.4 page.
const PAGES = [
  {id: "home", label: "Home", group: "Home", icon: "home", render: pgHome, week: true},
  {id: "weekly", label: "The Weekly", group: "This week", icon: "news", render: pgWeekly, week: true},
  {id: "scoreboard", label: "Scoreboard", group: "This week", icon: "scoreboard", report: "scoreboard", week: true},
  {id: "standings", label: "Standings", group: "Season", icon: "standings", render: pgStandings},
  {id: "power", label: "Power Rankings", group: "Season", icon: "power", render: pgPower},
  {id: "odds", label: "Playoff Odds", group: "Season", icon: "odds", render: pgOdds},
  {id: "heatmap", label: "Weekly scoring", group: "Season", icon: "heat", report: "weekly-points"},
  {id: "versus", label: "Team vs Team", group: "Season", icon: "versus", report: "versus"},
  {id: "schedule", label: "Team schedule", group: "Season", icon: "calendar", report: "matchups"},
  {id: "rosters", label: "Rosters", group: "Season", icon: "roster", report: "roster", week: true},
  {id: "players", label: "Players", group: "Season", icon: "players", report: "players", week: true},
  {id: "transactions", label: "Transactions", group: "Season", icon: "swapx", report: "transactions"},
  {id: "draft", label: "Draft", group: "Season", icon: "draft", report: "draft"},
  {id: "managers", label: "Managers", group: "History", icon: "managers", render: pgManagers},
  {id: "trophies", label: "Hall of Champions", group: "History", icon: "pennant", render: pgTrophies},
  {id: "records", label: "Record Book", group: "History", icon: "book", render: pgRecords},
  {id: "h2h", label: "Head-to-head", group: "History", icon: "h2h", hist: "h2h"},
  {id: "grid", label: "Rivalry grid", group: "History", icon: "grid", hist: "grid"},
  {id: "luck", label: "Luck Lab", group: "History", icon: "dice", render: pgLuck},
  {id: "keepers", label: "Keepers", group: "History", icon: "draft", render: pgKeepers},
  {id: "median", label: "Median scoring", group: "History", icon: "median", hist: "median"},
  {id: "swap", label: "Schedule swap", group: "History", icon: "swap", hist: "swap"},
  {id: "elo", label: "Elo ratings", group: "History", icon: "power", render: pgElo},
  {id: "teams", label: "Teams and managers", group: "League", icon: "teams", report: "teams"},
  {id: "settings", label: "Scoring settings", group: "League", icon: "settings", report: "settings"},
  {id: "league-details", label: "League details", group: "League", icon: "edit", render: pgLeagueDetails},
  // reachable by link and quick search, not listed in the menu
  {id: "manager", label: "Manager profile", group: "History", icon: "players", render: pgManager, hidden: true, navAs: "managers"},
  {id: "alltime", label: "All-time standings", group: "History", icon: "standings", hist: "standings", hidden: true, navAs: "managers", search: true},
];
const PAGE = Object.fromEntries(PAGES.map(p => [p.id, p]));

function renderNav() {
  let html = "", grp = null;
  for (const p of PAGES.filter(p => !p.hidden)) {
    if (p.group !== grp && p.group !== "Home") html += `<div class="navgrp">${esc2(p.group)}</div>`;
    grp = p.group;
    html += `<a class="nav" href="#/${p.id}" data-page="${p.id}" ${tipAttrRail(p.label)}>${icon(p.icon)}<span>${esc2(p.label)}</span></a>`;
  }
  $("navList").innerHTML = html;
}
// in the icon rail the labels are hidden, so the link gets an aria-label and a tooltip
const tipAttrRail = label => `aria-label="${esc2(label)}" data-rail-tip="${esc2(label)}"`;
function markNav(id) {
  const p = PAGE[id], target = p && p.navAs ? p.navAs : id;
  document.querySelectorAll(".nav").forEach(a => a.dataset.page === target ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
}

// ============================================================ hash routing
let ROUTE_SEQ = 0;
function parseHash() {
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  const id = PAGE[parts[0]] ? parts[0] : "home";
  return {id, args: PAGE[parts[0]] ? parts.slice(1) : []};
}
function go2(hash) { if (location.hash === hash) route(); else location.hash = hash; }
function setHashQuiet(hash) { if (location.hash !== hash) history.replaceState(null, "", hash); }
window.addEventListener("hashchange", () => route());

async function route() {
  const {id, args} = parseHash(), p = PAGE[id], seq = ++ROUTE_SEQ;
  STATE.route = {id, args};
  markNav(id);
  document.body.classList.remove("drawer");
  $("week").disabled = !p.week;
  $("week").title = p.week ? "" : "This page covers the whole season";
  document.title = `${p.label} · Legacy Football`;
  $("tip").style.display = "none"; $("popover").classList.add("hidden");
  const classic = !!(p.report || p.hist);
  if (!anchorLeague()) {   // not signed in / no league yet
    $("tab-reports").classList.add("hidden"); $("tab-history").classList.add("hidden");
    $("page").innerHTML = pageHead({eyebrow: p.group, title: p.label}) + stateBox("Pick a league to get started",
      STATUS.signed_in ? "Choose your league in the menu. If the list is empty, try another season." : "Sign in to Yahoo (bottom of the menu) or turn on Demo mode to try the app with a made-up league.");
    return;
  }
  if (classic) return routeClassic(p, args, seq);
  $("tab-reports").classList.add("hidden"); $("tab-history").classList.add("hidden");
  const el = $("page"), hadContent = el.dataset.page && el.innerHTML.trim();
  $("main").classList.add("busy");
  let slow = null;
  if (!hadContent || el.dataset.page !== id) slow = setTimeout(() => { if (seq === ROUTE_SEQ) { el.innerHTML = pageHead({eyebrow: eyebrowFor(p), title: p.label}) + loadingLine(H ? "Loading…" : "Loading your league… the very first time it comes from Yahoo and can take a minute."); $("main").classList.remove("busy"); } }, 260);
  try {
    if (!H) await ensureHistory();
    const out = await p.render({args, seq, season: STATE.season});
    if (seq !== ROUTE_SEQ) return;
    clearTimeout(slow);
    const res = typeof out === "string" ? {html: out} : (out || {html: ""});
    el.innerHTML = res.html; el.dataset.page = id;
    if (res.after) res.after(el);
    countUp(el);
    if (!hadContent || STATE.lastRendered !== id) window.scrollTo(0, 0);
    STATE.lastRendered = id;
  } catch (e) {
    if (seq !== ROUTE_SEQ) return;
    clearTimeout(slow);
    el.innerHTML = pageHead({eyebrow: eyebrowFor(p), title: p.label}) + unavailable(e, p.label);
    el.dataset.page = id;
    console.warn(e);
  } finally { if (seq === ROUTE_SEQ) { $("main").classList.remove("busy"); watchFresh(); } }
}
const eyebrowFor = p => p.group === "History" ? `History · ${seasonNums().length ? seasonNums()[0] + "–" + seasonNums().slice(-1)[0] : "every season"}`
  : p.group === "League" ? `League · ${STATE.season || ""} season`
  : p.week ? `${STATE.season} season · ${STATE.week ? "Week " + STATE.week : p.report ? "Current week" : "Week " + resolveWeek(STATE.season)}`
  : `${p.group} · ${STATE.season} season`;

async function routeClassic(p, args, seq) {
  $("page").innerHTML = pageHead({eyebrow: eyebrowFor(p), title: p.label}) +
    (p.id === "alltime" ? `<div class="pg-tabs">${segTabs("mview", [["cards", "Managers"], ["alltime", "All-time standings"]], "alltime", "View")}</div>` : "");
  $("page").dataset.page = p.id;
  const mv = $("page").querySelector('[data-seg="mview"]');
  if (mv) mv.onclick = e => { const b = e.target.closest("button[data-v]"); if (b && b.dataset.v === "cards") go2("#/managers"); };
  if (p.report) {
    $("tab-history").classList.add("hidden"); $("tab-reports").classList.remove("hidden");
    $("report").value = p.report; toggleFields();
    window.scrollTo(0, 0);
    await go();
    watchFresh();
  } else {
    $("tab-reports").classList.add("hidden"); $("tab-history").classList.remove("hidden");
    window.scrollTo(0, 0);
    try { await ensureHistory(); } catch (e) { return; }
    if (seq !== ROUTE_SEQ) return;
    if (p.hist === "h2h" && args.length >= 2 && H.peopleById[args[0]] && H.peopleById[args[1]]) { $("hA").value = args[0]; $("hB").value = args[1]; }
    if (p.hist === "median") $("mSeason").value = [...$("mSeason").options].some(o => o.value === String(STATE.season)) && $("mSeason").value !== "all" ? String(STATE.season) : $("mSeason").value;
    if (p.hist === "swap" && [...$("sSeason").options].some(o => o.value === String(STATE.season))) $("sSeason").value = String(STATE.season);
    setView(p.hist);
  }
}
// re-render the page on screen (after the season/week changes, Refresh, or "Try again")
function rerender() { route(); }
document.addEventListener("click", e => { if (e.target.closest && e.target.closest("[data-retry]")) { clearApiCache(); rerender(); } });

// ============================================================ global season / week pickers
function fillSeasonPicker() {
  const sel = $("season");
  const yrs = H ? seasonNums().slice().reverse() : (() => { const y = STATUS.this_year || new Date().getFullYear(), cur = new Date().getMonth() < 2 ? y - 1 : y;
    return Array.from({length: 11}, (_, i) => cur - i); })();
  const want = STATE.season ?? store.get("season", null);
  opts(sel, yrs.map(y => [y, String(y)]));
  sel.value = yrs.includes(+want) ? String(want) : String(yrs[0]);
  STATE.season = +sel.value;
  fillWeekPicker();
  if (typeof fillVsYears === "function") fillVsYears([...sel.options].map(o => o.value));
}
function fillWeekPicker() {
  const ws = H ? weeksFor(STATE.season) : Array.from({length: 18}, (_, i) => i + 1);
  opts($("week"), [["", "Latest"], ...ws.map(w => [w, "Week " + w])]);
  $("week").value = ws.includes(+STATE.week) ? String(STATE.week) : "";
  STATE.week = $("week").value;
}
$("season").addEventListener("change", () => {
  STATE.season = +$("season").value; store.set("season", STATE.season);
  STATE.week = ""; store.set("week", "");
  fillWeekPicker();
  if (typeof fillVsYears === "function") fillVsYears([...$("season").options].map(o => o.value));
  loadTeams();
  if (STATE.route && STATE.route.id === "weekly") setHashQuiet("#/weekly");
  rerender();
});
$("week").addEventListener("change", () => {
  STATE.week = $("week").value; store.set("week", STATE.week);
  if (STATE.route && STATE.route.id === "weekly") setHashQuiet(STATE.week ? `#/weekly/${STATE.season}/${STATE.week}` : "#/weekly");
  rerender();
});
// pages that carry season/week in their URL (the Weekly) push them into the pickers
function syncPickers(season, week) {
  let changed = false;
  if (season && +season !== STATE.season && [...$("season").options].some(o => +o.value === +season)) {
    $("season").value = String(season); STATE.season = +season; store.set("season", STATE.season); fillWeekPicker(); loadTeams(); changed = true;
  }
  if (week != null && String(week) !== String(STATE.week) && [...$("week").options].some(o => o.value === String(week))) {
    $("week").value = String(week); STATE.week = String(week); store.set("week", STATE.week); changed = true;
  }
  return changed;
}

// ============================================================ sidebar: icon rail (desktop) and drawer (mobile)
const isMobile = () => matchMedia("(max-width: 820px)").matches;
function setRail(on) {
  document.body.classList.toggle("rail", on); store.set("rail", on);
  $("railBtn").setAttribute("aria-label", on ? "Expand menu" : "Collapse menu to icons");
  $("railBtn").setAttribute("aria-expanded", String(!on));
}
$("railBtn").onclick = () => {
  if (isMobile()) { const open = !document.body.classList.contains("drawer"); document.body.classList.toggle("drawer", open); $("railBtn").setAttribute("aria-expanded", String(open)); if (open) $("side").querySelector(".nav")?.focus(); }
  else setRail(!document.body.classList.contains("rail"));
};
$("scrim").onclick = () => document.body.classList.remove("drawer");
// rail tooltips (labels are hidden there)
document.addEventListener("mouseover", e => {
  const a = e.target.closest && e.target.closest("[data-rail-tip]");
  if (!a || !document.body.classList.contains("rail") || isMobile()) return;
  a.setAttribute("data-tip", a.dataset.railTip);
});
// menu items explain their page on hover (help.js); in the icon rail the name comes first
document.addEventListener("mouseover", e => {
  const a = e.target.closest && e.target.closest("a.nav[data-page]");
  if (!a || isMobile() || typeof navTip !== "function") return;
  const t = navTip(a);
  if (t) a.setAttribute("data-tip", t);
});
document.addEventListener("mouseout", e => { const a = e.target.closest && e.target.closest("[data-rail-tip]"); if (a) a.removeAttribute("data-tip"); });

// ============================================================ Ctrl-K quick search
function paletteItems() {
  const pages = PAGES.filter(p => !p.hidden || p.search).map(p => ({kind: "page", label: p.label, sub: p.group, href: "#/" + p.id, icon: p.icon}));
  const mgrs = Object.values(PEOPLE).filter(p => p.name).sort((a, b) => a.name.localeCompare(b.name))
    .map(p => ({kind: "manager", label: p.name, sub: teamOf(p.id) || "Manager", href: profileHref(p.id), pid: p.id}));
  const acts = [{kind: "action", label: "Broadcast this week", sub: "Slideshow for the stream", icon: "cast", run: () => openBroadcast()},
                {kind: "action", label: "Present this page", sub: "Hide the menu and enlarge", icon: "expand", run: () => setPresent(true)}];
  return [...pages, ...mgrs, ...acts];
}
let PAL = {items: [], sel: 0};
function openPalette() {
  const d = $("palette"); if (d.open) return;
  d.showModal(); $("palQ").value = ""; filterPalette(); $("palQ").focus();
}
function filterPalette() {
  const q = $("palQ").value.trim().toLowerCase(), all = paletteItems();
  const score = it => { const l = it.label.toLowerCase(); return !q ? 1 : l.startsWith(q) ? 3 : l.includes(q) ? 2 : (it.sub || "").toLowerCase().includes(q) ? 1 : 0; };
  PAL.items = all.map(it => [score(it), it]).filter(x => x[0] > 0).sort((a, b) => b[0] - a[0]).map(x => x[1]).slice(0, 40);
  PAL.sel = 0; drawPalette();
}
function drawPalette() {
  $("palList").innerHTML = PAL.items.length ? PAL.items.map((it, i) => `<li role="option" id="pal-${i}" aria-selected="${i === PAL.sel}" data-i="${i}">` +
    (it.pid ? avatar(it.pid, 28) : icon(it.icon || "info", "pi")) + `<span>${esc2(it.label)}</span><span class="pk">${esc2(it.sub || "")}</span></li>`).join("")
    : `<li class="pal-empty" aria-disabled="true">No pages or managers match “${esc2($("palQ").value)}”.</li>`;
  $("palQ").setAttribute("aria-activedescendant", PAL.items.length ? "pal-" + PAL.sel : "");
  const cur = $("pal-" + PAL.sel); if (cur) cur.scrollIntoView({block: "nearest"});
}
function choosePalette(i) {
  const it = PAL.items[i]; if (!it) return;
  $("palette").close();
  if (it.run) it.run(); else go2(it.href);
}
$("palQ").addEventListener("input", filterPalette);
$("palQ").addEventListener("keydown", e => {
  if (e.key === "ArrowDown") { PAL.sel = Math.min(PAL.items.length - 1, PAL.sel + 1); drawPalette(); e.preventDefault(); }
  else if (e.key === "ArrowUp") { PAL.sel = Math.max(0, PAL.sel - 1); drawPalette(); e.preventDefault(); }
  else if (e.key === "Enter") { choosePalette(PAL.sel); e.preventDefault(); }
});
$("palList").addEventListener("click", e => { const li = e.target.closest("li[data-i]"); if (li) choosePalette(+li.dataset.i); });
$("palette").addEventListener("click", e => { if (e.target === $("palette")) $("palette").close(); });
$("searchBtn").onclick = openPalette;
document.addEventListener("keydown", e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); if ($("palette").open) $("palette").close(); else if (!document.body.classList.contains("bcast")) openPalette(); }
});

// ============================================================ present page (the classic stream mode) and refresh
function setPresent(on) {
  document.body.classList.toggle("present", on);
  $("presentExit").classList.toggle("hidden", !on);
}
$("presentBtn").onclick = () => setPresent(true);
$("presentExit").onclick = () => setPresent(false);
document.addEventListener("keydown", e => { if (e.key === "Escape" && document.body.classList.contains("present")) setPresent(false); });
// Update: one button for everything new. This season's scores and results straight from Yahoo, then the player
// details, transactions and trades still missing for it, then the page drawn again.
$("goBtn").onclick = async () => {
  const b = $("goBtn"), label = b.innerHTML, show = t => { b.innerHTML = `<span class="spin"></span><span class="tb-hide-m">${t}</span>`; };
  b.disabled = true; show("Updating…");
  let err = null;
  try {
    let s = await call("/api/update", {league: anchorLeague()});
    while (s.running) {
      show(s.total ? `Updating ${s.done}/${s.total}` : "Updating…");
      await new Promise(r => setTimeout(r, 1500));
      s = await rosterStatus();
    }
    err = s.last_error && s.stopped ? s.last_error : null;
    clearApiCache();
    if (H) await loadHistory(false);
  } catch (e) { err = e.message || String(e); }
  finally { b.innerHTML = label; b.disabled = false; }
  toast(err ? `Update stopped: ${err}` : "Up to date with Yahoo.");
  const p = PAGE[(STATE.route || {}).id || "home"];
  if (p && p.report) return go(true);   // a report asks Yahoo for its own table
  rerender();
};
$("bcastBtn").onclick = () => openBroadcast();
