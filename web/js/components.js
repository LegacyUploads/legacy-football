// components.js - reusable render functions (return HTML strings): manager identity kit, pills, meters,
// tiles, matchup cards, score strip, award cards, popovers, page heads and empty/error states.

// ============================================================ manager identity
// Fallback identity colors when the server doesn't send people[].color: 12 slots, assigned in order of
// first appearance (the same idea as the engine), so a manager keeps one color. Hue ~80 (gold) is left out:
// gold is reserved for champions and #1.
const ID_COLORS = ["#4BA3F7", "#ED756E", "#4CB86A", "#A689F1", "#2CB3B3", "#E274AB",
                   "#89AE37", "#7A97FB", "#E48233", "#25AFD2", "#C77DD8", "#27B892"];
const PEOPLE = {};          // pid -> merged person record (history, managers endpoint, insights)
const ID_ORDER = [];        // pids in order of first appearance
const ROLES = {champ: null, champSeason: null, belt: null, plate: null, plateSeason: null};

function registerPeople(list) {
  (list || []).forEach(p => {
    const id = p.id || p.pid; if (!id) return;
    if (!ID_ORDER.includes(id)) ID_ORDER.push(id);
    const cur = PEOPLE[id] || {id};
    for (const [k, v] of Object.entries(p)) if (v != null && v !== "") cur[k] = v;
    cur.id = id; PEOPLE[id] = cur;
  });
}
function hashStr(s) { let h = 2166136261; for (const ch of String(s)) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }
const person = pid => PEOPLE[pid] || {id: pid, name: String(pid || "?").replace(/^(nick|team):/, "")};
const pname = pid => person(pid).name || pid;
const FALLBACK_COLOR = {};
// Assign fallback colors the way the engine does: in order of first appearance, each person takes the first of the
// 12 colors that nobody they share a season with already has. A replacement can reuse a departed manager's color.
function assignFallbackColors(people) {
  const seasonsOf = p => new Set((p.teams || []).map(t => String(t.season)));
  const done = [];
  (people || []).forEach(p => {
    const mine = seasonsOf(p), taken = new Set(done.filter(q => [...q.s].some(y => mine.has(y))).map(q => q.c));
    let c = ID_COLORS.findIndex((_, i) => !taken.has(i)); if (c < 0) c = done.length % ID_COLORS.length;
    FALLBACK_COLOR[p.id] = ID_COLORS[c]; done.push({s: mine, c});
  });
}
function idColor(pid) {
  const p = PEOPLE[pid];
  if (p && /^#[0-9a-f]{6}$/i.test(p.color || "")) return p.color;
  if (FALLBACK_COLOR[pid]) return FALLBACK_COLOR[pid];
  const i = ID_ORDER.indexOf(pid);
  return ID_COLORS[(i >= 0 ? i : hashStr(pid)) % ID_COLORS.length];
}
function idInitials(pid) {
  const p = person(pid);
  if (p.initials) return String(p.initials).slice(0, 2).toUpperCase();
  const w = String(p.name || "?").replace(/[^\p{L}\p{N}\s]/gu, "").split(/\s+/).filter(Boolean);
  if (!w.length) return "?";
  return (w.length > 1 ? w[0][0] + w[1][0] : w[0].slice(0, 2)).toUpperCase();
}
// the team name a manager used in a season (team names change every year)
function teamOf(pid, season) {
  const p = person(pid);
  if (season != null && p.teams) { const t = p.teams.find(x => String(x.season) === String(season)); if (t) return t.team; }
  return p.latest_team || p.last_team || "";
}
const profileHref = pid => "#/manager/" + encodeURIComponent(pid);

function avatar(pid, size = 28, o = {}) {
  const p = person(pid), c = idColor(pid);
  const champ = o.champ ?? (ROLES.champ && ROLES.champ === pid);
  let belt = o.belt ?? (ROLES.belt && ROLES.belt === pid);
  let plate = o.plate ?? (ROLES.plate && ROLES.plate === pid);
  // small crests carry one badge (champion, then the Plate, then the Belt); 40px and up show them all
  if (size < 40) { if (champ) { belt = false; plate = false; } else if (plate) belt = false; }
  const logo = o.logo ?? p.logo;
  const label = o.label ? ` role="img" aria-label="${esc2(p.name || pid)}${champ ? ", reigning champion" : ""}${belt ? ", Belt holder" : ""}${plate ? ", has " + inSentence(plateName()) : ""}"` : ' aria-hidden="true"';
  const sz = [20, 24, 28, 32, 40, 56, 96].includes(size) ? "" : `;--s:${size}px`;   // other sizes (broadcast) set the size inline
  return `<span class="av s${size}${champ ? " champ" : ""}" style="--c:${c}${sz}"${label}>${esc2(idInitials(pid))}` +
    (logo ? `<img src="${esc2(logo)}" alt="" loading="lazy" onerror="this.remove()">` : "") +
    (champ && size >= 28 ? `<span class="badge champ-b" ${tipAttr(`Reigning champion${ROLES.champSeason ? " (" + ROLES.champSeason + ")" : ""}`)}>1</span>` : "") +
    (belt && size >= 28 ? `<span class="badge belt" ${tipAttr("Holds the Belt")}>${icon("belt")}</span>` : "") +
    (plate && size >= 28 ? `<span class="badge plate" ${tipAttr(plateTip())}>${icon("plate")}</span>` : "") + `</span>`;
}
// manager chip: avatar + (team over manager) or (manager over team)
function mchip(pid, o = {}) {
  const size = o.size || 28, team = o.team ?? teamOf(pid, o.season), name = pname(pid);
  const one = o.primary === "name" ? name : (team || name), two = o.primary === "name" ? team : (team ? name : "");
  const tag = o.link === false ? "span" : "a", href = o.link === false ? "" : ` href="${profileHref(pid)}"`;
  return `<${tag} class="mchip${o.inline ? " inline" : ""}"${href}>${avatar(pid, size)}<span class="mchip-t"><span class="mchip-1">${esc2(one)}</span>` +
    (two && !o.inline ? `<span class="mchip-2">${esc2(two)}</span>` : "") + `</span></${tag}>`;
}
// one-line: avatar + manager name (used in tight spots and old tables)
// pass link=false inside a card that is itself a link (links can't nest)
// ============================================================ the Plate (the league's last-place punishment)
const plateTip = () => `Has ${inSentence(plateName())} on their car${ROLES.plateSeason ? ` (${ROLES.plateSeason} season)` : ""}`;
// small inline mark used in chips and labels
const plateMark = (txt = "") => `<span class="plate-mark" ${tipAttr(plateTip())}>${icon("plate")}${txt ? `<span>${esc2(txt)}</span>` : ""}</span>`;
// An original license plate in a black frame (no real state's design): off-white plate, navy embossed lettering,
// the season small at the top, and the frame's own text along the bottom.
function plateSvg(pid, season, o = {}) {
  const nm = String(o.text || (pid ? pname(pid) : "?")).toUpperCase(), w = o.w || 340, long = nm.length > 8;
  const id = "pl" + Math.random().toString(36).slice(2, 8);
  return `<svg class="plate-svg" viewBox="0 0 340 190" width="${w}" role="img" aria-label="${esc2(plateName())}: a license plate cover reading ${esc2(nm)}, ${esc2(season || "")}, framed with I suck at Fantasy Football">
    <defs><linearGradient id="${id}g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#F6F3EA"/><stop offset="1" stop-color="#E4DFD1"/></linearGradient>
      <filter id="${id}e" x="-5%" y="-5%" width="110%" height="110%"><feOffset dy="1.4" in="SourceAlpha" result="o"/><feFlood flood-color="#ffffff" flood-opacity=".75"/><feComposite in2="o" operator="in" result="hl"/>
        <feOffset dy="-1" in="SourceAlpha" result="o2"/><feFlood flood-color="#0B1630" flood-opacity=".45"/><feComposite in2="o2" operator="in" result="sh"/>
        <feMerge><feMergeNode in="hl"/><feMergeNode in="sh"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
    <rect x="2" y="2" width="336" height="186" rx="16" fill="#0C0E13" stroke="#2A2F3A" stroke-width="2"/>
    <rect x="18" y="16" width="304" height="134" rx="9" fill="url(#${id}g)"/>
    <rect x="25" y="23" width="290" height="120" rx="6" fill="none" stroke="#1B2A4A" stroke-width="2.5"/>
    <circle cx="70" cy="34" r="5" fill="#B9B4A6"/><circle cx="270" cy="34" r="5" fill="#B9B4A6"/>
    <circle cx="70" cy="34" r="2" fill="#6E6A60"/><circle cx="270" cy="34" r="2" fill="#6E6A60"/>
    <text x="170" y="42" text-anchor="middle" fill="#1B2A4A" style="font:700 15px var(--disp);font-stretch:condensed;letter-spacing:.18em">${esc2(season || "")}</text>
    <text x="170" y="${long ? 112 : 118}" text-anchor="middle" fill="#1B2A4A" filter="url(#${id}e)" ${long ? 'textLength="262" lengthAdjust="spacingAndGlyphs"' : ""}
      style="font:700 ${long ? 58 : 70}px var(--disp);font-stretch:condensed;letter-spacing:.06em">${esc2(nm.slice(0, 14))}</text>
    <text x="170" y="174" text-anchor="middle" fill="#E9ECF2" style="font:700 15.5px var(--disp);font-stretch:condensed;letter-spacing:.14em">I SUCK AT FANTASY FOOTBALL</text></svg>`;
}
const mname = (pid, size = 20, link = true) => mchip(pid, {size, primary: "name", inline: true, team: "", link});

// ============================================================ small pieces
function streakPill(s) {
  if (!s || s === "—") return `<span class="streak t">—</span>`;
  const k = s[0].toUpperCase();
  return `<span class="streak ${k === "W" ? "w" : k === "L" ? "l" : "t"}" ${tipAttr(`${k === "W" ? "Won" : k === "L" ? "Lost" : "Tied"} ${s.slice(1)} straight`)}>${esc2(s.toUpperCase())}</span>`;
}
// last 5: filled = W, hollow = L, half = T (shape carries the meaning, not only the color)
function last5(arr) {
  const a = (arr || []).slice(-5);
  const dot = r => r === "W" ? `<svg viewBox="0 0 12 12"><circle cx="6" cy="6" r="5" fill="var(--win)"/></svg>`
    : r === "L" ? `<svg viewBox="0 0 12 12"><circle cx="6" cy="6" r="4.2" fill="none" stroke="var(--loss)" stroke-width="1.6"/></svg>`
    : `<svg viewBox="0 0 12 12"><circle cx="6" cy="6" r="4.2" fill="none" stroke="var(--text-2)" stroke-width="1.6"/><path d="M6 1.8a4.2 4.2 0 0 1 0 8.4z" fill="var(--text-2)"/></svg>`;
  return `<span class="last5" role="img" aria-label="Last ${a.length}: ${a.join(" ")}" ${tipAttr("Last " + a.length + ", oldest first: " + a.join(" "))}>${a.map(dot).join("")}</span>`;
}
// sparkline: 88x24, 2px muted line, current point in gold
function spark(vals, o = {}) {
  const w = o.w || 88, h = o.h || 24, v = (vals || []).map(x => x == null ? null : +x), pts = v.map((x, i) => [i, x]).filter(p => p[1] != null);
  if (pts.length < 2) return `<svg class="spark" width="${w}" height="${h}" aria-hidden="true"></svg>`;
  const lo = o.min ?? Math.min(...pts.map(p => p[1])), hi = o.max ?? Math.max(...pts.map(p => p[1])), n = v.length;
  const X = i => 3 + (w - 6) * (n < 2 ? .5 : i / (n - 1)), Y = x => o.invert ? 3 + (h - 6) * (x - lo) / ((hi - lo) || 1) : h - 3 - (h - 6) * (x - lo) / ((hi - lo) || 1);
  const d = pts.map((p, k) => (k ? "L" : "M") + X(p[0]).toFixed(1) + "," + Y(p[1]).toFixed(1)).join("");
  const last = pts[pts.length - 1];
  return `<svg class="spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc2(o.label || "Trend")}"${o.tip ? " " + tipAttr(o.tip) : ""}>
    <path d="${d}" fill="none" stroke="#6F84AB" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    <circle cx="${X(last[0])}" cy="${Y(last[1])}" r="3.2" fill="var(--gold)" stroke="var(--surface-2)" stroke-width="1.5"/></svg>`;
}
// odds meter: 64px bar + number (percent or American odds)
// odds meter; o.flags = oddsFlags(...) decides when it may read 100% / 0% and be full / empty
function meter(p, o = {}) {
  if (p == null) return `<span class="small">—</span>`;
  const v = oddsView(p, o.flags || {}), f = o.fmt || STATE.oddsFmt, txt = f === "american" ? v.am : v.pct;
  const amTip = v.am === "—" ? "" : v.am === "Clinched" || v.am === "Out" ? ` (${v.am.toLowerCase()})` : ` (American odds ${v.am})`;
  return `<span class="meter${v.sure === 1 && o.tone !== "bad" ? " hi" : ""}${o.tone === "bad" ? " bad" : ""}" ${tipAttr(`${o.label ? o.label + ": " : ""}${v.pct}${amTip}`)}>` +
    `<span class="track"><span class="fill" style="width:${(100 * v.w).toFixed(1)}%"></span></span>` +
    `<span class="val${v.sure != null ? " lock" : ""}">${txt}</span></span>`;
}
function delta(v, o = {}) {
  if (v == null || isNaN(v)) return `<span class="delta flat">—</span>`;
  if (Math.abs(v) < (o.eps ?? 1e-9)) return `<span class="delta flat" aria-label="no change">${o.zero ?? "–"}</span>`;
  const up = v > 0, good = o.goodUp === false ? !up : up, txt = o.fmt ? o.fmt(Math.abs(v)) : Math.abs(v);
  return `<span class="delta ${good ? "up" : "down"}" aria-label="${up ? "up" : "down"} ${txt}">${up ? "▲" : "▼"}${txt}</span>`;
}
const statusChips = od => !od ? "" : od.clinched ? `<span class="status-chip clinched" ${tipAttr("Clinched a playoff spot")}>Clinched</span>`
  : od.eliminated ? `<span class="status-chip elim" ${tipAttr("Eliminated from the playoffs")}>Elim</span>` : "";
const seedBadge = n => `<span class="seed${n === 1 ? " one" : ""}"><span>${n}</span></span>`;
const tierBand = (n, label) => `<div class="tier" role="presentation"><b>Tier ${n}</b>${label ? esc2(label) : ""}</div>`;
const infoBtn = (title, text) => text ? `<button type="button" class="info" aria-label="${esc2(title)}" aria-expanded="false" data-pop-title="${esc2(title)}" data-pop="${esc2(text)}">i</button>` : "";
function howBox(items) {
  const rows = (Array.isArray(items) ? items : Object.entries(items || {})).filter(([, t]) => t);
  if (!rows.length) return "";
  return `<details class="how"><summary>How it's calculated</summary><div class="how-body">${rows.map(([k, t]) => `<p><b>${esc2(k)}:</b> ${esc2(t)}</p>`).join("")}</div></details>`;
}
function segTabs(name, items, active, label) {
  return `<div class="seg" role="group" aria-label="${esc2(label || name)}" data-seg="${esc2(name)}">` +
    items.map(([id, t]) => `<button type="button" data-v="${esc2(id)}" aria-pressed="${String(id) === String(active)}">${esc2(t)}</button>`).join("") + `</div>`;
}

// ============================================================ page structure
function pageHead({eyebrow, title, headline, actions}) {
  return `<header class="phead"><div class="ttl-wrap">${eyebrow ? `<div class="eyebrow">${esc2(eyebrow)}</div>` : ""}<h1>${esc2(title)}</h1>` +
    (headline ? `<p class="headline">${headline}</p>` : "") + `</div>${actions ? `<div class="actions">${actions}</div>` : ""}</header>`;
}
function tile({label, value, sub = "", deltaHtml = "", sparkHtml = "", count, dec = 0, href, info}) {
  const v = count != null ? `<span data-count="${count}" data-dec="${dec}" data-count-key="${esc2(label + count)}">${value}</span>` : value;
  const tag = href ? "a" : "div";
  return `<${tag} class="tile"${href ? ` href="${href}"` : ""}><div class="t-l">${esc2(label)}${info || ""}</div><div class="t-v">${v}${deltaHtml}</div>` +
    (sub ? `<div class="t-s">${sub}</div>` : "") + (sparkHtml ? `<div class="t-foot">${sparkHtml}</div>` : "") + `</${tag}>`;
}
function heroFig(value, label, o = {}) {
  const v = o.count != null ? `<span data-count="${o.count}" data-dec="${o.dec || 0}" data-count-key="${esc2(String(label) + o.count)}">${value}</span>` : value;
  return `<div class="hero-fig"><div class="hf-v">${v}</div><div class="hf-l">${label}</div></div>`;
}
function panel(title, body, o = {}) {
  return `<section class="panel${o.cls ? " " + o.cls : ""}"${o.id ? ` id="${o.id}"` : ""}>` +
    (title ? `<div class="panel-h"><h2>${esc2(title)}</h2>${o.info || ""}${o.sub ? `<span class="sub-t">${o.sub}</span>` : ""}<span class="grow"></span>${o.link ? `<a class="panel-link" href="${o.link[0]}">${esc2(o.link[1])}</a>` : ""}${o.right || ""}</div>` : "") +
    body + `</section>`;
}
function stateBox(title, text, o = {}) {
  return `<div class="state${o.err ? " err-state" : ""}" role="${o.err ? "alert" : "status"}">${icon(o.icon || (o.err ? "alert" : "info"))}<div><b>${esc2(title)}</b><p>${text}</p>${o.action || ""}</div></div>`;
}
// A friendly message when an endpoint is missing (older engine) or fails.
function unavailable(e, what) {
  const verb = /\band\b|s$/i.test(what) ? "aren't" : "isn't";
  if (isMissing(e)) return stateBox(`${what} ${verb} available yet`,
    "This part needs the new stats engine that ships with Legacy Football 1.4. Everything else still works; update the app and reload to turn it on.", {icon: "plug"});
  return stateBox(`Couldn't load ${what.toLowerCase()}`, esc2(e && e.message ? e.message : String(e)) + "", {err: true,
    action: `<button class="btn ghost sm" type="button" data-retry>Try again</button>`});
}
const isMissing = e => e && (e.status === 404 || /^not found$/i.test(String(e.message || "").trim()));
const loadingLine = msg => `<div class="loading"><span class="spin"></span>${esc2(msg || "Loading…")}</div>`;

// ============================================================ matchups
// tags a game from its numbers when the server didn't send any
function gameTags(g) {
  if (g.tags) return g.tags;
  const t = [], m = Math.abs(g.ap - g.bp), aw = g.ap > g.bp;
  if (g.gotw) t.push("GOTW");
  const wp = aw ? g.a_wp : g.b_wp; if (wp != null && wp < 0.35 && g.ap !== g.bp) t.push("UPSET");
  if (m < 3) t.push("NAIL-BITER"); else if (m > 40) t.push("BLOWOUT");
  return t;
}
const TAGCLS = {"GOTW": "gotw", "UPSET": "upset", "NAIL-BITER": "nail", "CLOSE": "nail", "BLOWOUT": "blow", "DOUBLE UP": "blow"};
const TAGTIP = {"GOTW": "Game of the Week", "UPSET": "The winner was the underdog", "NAIL-BITER": "Decided by under 3 points",
                "BLOWOUT": "Decided by over 40 points", "DOUBLE UP": "The winner scored at least twice as much"};
const mtag = t => `<span class="mtag ${TAGCLS[t] || ""}" ${tipAttr(TAGTIP[t] || t)}>${esc2(t === "GOTW" ? "Game of the week" : t.toLowerCase().replace(/^./, c => c.toUpperCase()))}</span>`;

function matchupCard(g, o = {}) {
  const season = g.season ?? o.season, final = g.final !== false, aw = g.ap > g.bp, bw = g.bp > g.ap, d = pairDec(g.ap, g.bp);
  const row = (pid, pts, proj, win, team) => `<div class="mu-row ${final && !win && g.ap !== g.bp ? "lose" : ""}">${avatar(pid, 32)}
      <div class="mu-t"><div class="mu-team">${esc2(team || teamOf(pid, season) || pname(pid))}</div><div class="mu-mgr">${esc2(pname(pid))}</div></div>
      <div class="mu-proj">${proj != null ? "proj " + f1(proj) : ""}</div>
      <div class="mu-sc">${final && win ? '<span class="tri" aria-label="winner"></span>' : ""}<span>${fmt(pts, d)}</span></div></div>`;
  const tags = gameTags(g), margin = Math.abs(g.ap - g.bp);
  const wp = g.a_wp != null && g.b_wp != null ? `<div class="wpbar" ${tipAttr(`Pre-game win chance: ${pname(g.a)} ${pctTxt(g.a_wp)}, ${pname(g.b)} ${pctTxt(g.b_wp)}`)}>
      <i style="flex:${g.a_wp};background:var(--s1)"></i><i style="flex:${g.b_wp};background:var(--s2)"></i></div>
      <div class="wpbar-l"><span>${pctTxt(g.a_wp)} pre-game</span><span>${pctTxt(g.b_wp)}</span></div>` : "";
  const tag = o.href ? "a" : "div";
  return `<${tag} class="mu"${o.href ? ` href="${o.href}"` : ""}>${row(g.a, g.ap, g.ap_proj, aw, g.at)}${row(g.b, g.bp, g.bp_proj, bw, g.bt)}
    <div class="mu-foot"><span class="margin">${final ? (margin ? `Won by ${fmt(margin, d)}` : "Tie") : "In progress"}</span>${g.type && g.type !== "regular" ? `<span class="mtag">${esc2(g.type)}</span>` : ""}<span class="grow"></span>${tags.map(mtag).join("")}</div>${wp}</${tag}>`;
}
// score strip: one mini card per matchup
function scoreStrip(games, o = {}) {
  if (!games || !games.length) return stateBox("No games this week", "Pick another week in the top bar.");
  return `<div class="strip" role="list" aria-label="Scores">${games.map(g => {
    const final = g.final !== false, aw = g.ap > g.bp, bw = g.bp > g.ap, tags = gameTags(g), d = pairDec(g.ap, g.bp);
    const r = (pid, pts, win) => `<div class="sc-r ${final ? (win ? "is-win" : g.ap !== g.bp ? "is-lose" : "") : ""}">${avatar(pid, 20)}<span class="nm">${esc2(pname(pid))}</span><span class="pt">${fmt(pts, d)}</span></div>`;
    return `<a class="scard${final ? "" : " live"}" role="listitem" href="${o.href || "#/scoreboard"}" ${tipAttr(`${pname(g.a)} (${g.at || teamOf(g.a, g.season)}) ${fmt(g.ap, d)}, ${pname(g.b)} (${g.bt || teamOf(g.b, g.season)}) ${fmt(g.bp, d)}`)}>
      ${r(g.a, g.ap, aw)}${r(g.b, g.bp, bw)}<div class="sc-meta">${final ? (g.type === "playoffs" ? "Playoffs" : g.type === "consolation" ? "Consolation" : "Final") : "Live"}<span class="grow"></span>${tags.slice(0, 1).map(mtag).join("")}</div></a>`;
  }).join("")}</div>`;
}

// award values arrive as text; plain numbers follow the points rule (1 decimal; margins under 0.1 keep 2)
function awardVal(v) {
  const s = String(v ?? "").trim(), m = s.match(/^([+\u2212-]?)(\d+(?:\.\d+)?)$/);
  if (!m) return s;
  const n = +m[2];
  return (m[1] === "-" ? MINUS : m[1]) + fmt(n, n !== 0 && n < 0.1 ? 2 : 1);
}

// ============================================================ award card
function awardCard(a) {
  const good = a.kind !== "shame", ic = good ? "star" : /sacko|plate/i.test(a.id || a.name) ? "plate" : "broken";
  return `<article class="award ${good ? "good" : "shame"}"><div class="award-h">${avatar(a.pid, 24)}<span class="an">${esc2(a.name)}</span>${icon(ic)}</div>
    <div class="award-b"><a class="aw-n" href="${profileHref(a.pid)}" style="color:inherit;text-decoration:none">${esc2(pname(a.pid))}</a><span class="aw-v">${esc2(awardVal(a.value))}</span>
    ${a.context ? `<span class="aw-c">${esc2(a.context)}</span>` : ""}</div></article>`;
}

// ============================================================ global UI behaviors: popover, segmented tabs
document.addEventListener("click", e => {
  const b = e.target.closest && e.target.closest("[data-pop]"), pop = $("popover");
  if (b) {
    const open = b.getAttribute("aria-expanded") === "true";
    document.querySelectorAll('[data-pop][aria-expanded="true"]').forEach(x => x.setAttribute("aria-expanded", "false"));
    if (open) { pop.classList.add("hidden"); return; }
    pop.innerHTML = `<h4>${esc2(b.dataset.popTitle || "")}</h4><div>${esc2(b.dataset.pop)}</div>`;
    pop.classList.remove("hidden"); b.setAttribute("aria-expanded", "true");
    const r = b.getBoundingClientRect();
    pop.style.left = Math.max(8, Math.min(r.left - 12, innerWidth - pop.offsetWidth - 8)) + "px";
    pop.style.top = (r.bottom + 8 + pop.offsetHeight > innerHeight ? r.top - pop.offsetHeight - 8 : r.bottom + 8) + "px";
    return;
  }
  if (!e.target.closest || !e.target.closest("#popover")) {
    pop.classList.add("hidden");
    document.querySelectorAll('[data-pop][aria-expanded="true"]').forEach(x => x.setAttribute("aria-expanded", "false"));
  }
});
document.addEventListener("keydown", e => { if (e.key === "Escape" && !$("popover").classList.contains("hidden")) { $("popover").classList.add("hidden"); e.stopPropagation(); } }, true);
