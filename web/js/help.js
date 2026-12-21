// help.js - plain-English explanations for every page, panel, chart and button.
// One place for all of it: a line under each page title, an (i) next to each panel heading that doesn't already
// have one, and a hover tip on each button and menu item. Pages render as before; applyHelp() adds these after
// every render (a MutationObserver on the page), so a new panel only needs an entry here.

const PAGE_HELP = {
  home: "Your league at a glance this week: who's hot, who's struggling, and what to keep an eye on.",
  weekly: "The league newsletter for one week: a recap of every game, awards, the playoff race and some trash talk. Use the arrows to change weeks and the buttons to change the voice.",
  scoreboard: "This week's matchups and scores, straight from Yahoo.",
  standings: "Who's winning the regular season: wins, losses, points scored and allowed, and each team's playoff chances.",
  power: "Our ranking of who's actually the best team right now, based on how many points they score and how they've played lately, not just their record.",
  odds: "Each team's chances of making the playoffs, getting a bye, winning it all, or finishing last and getting the Plate. We play out the rest of the season thousands of times to get these numbers.",
  heatmap: "Every team's score every week this season. Colors make it easy to spot the big weeks and the duds.",
  versus: "Pick two teams and compare their scores week by week this season.",
  schedule: "One team's games this season: who they played, the scores, and whether they won.",
  rosters: "Each team's players for the week you pick.",
  players: "Player stats for the season, from Yahoo.",
  transactions: "Every add, drop and trade this season.",
  draft: "This season's draft: who each team picked, in order.",
  managers: "Everyone who has ever played in the league, with their record, titles and more. Click a manager for the full profile.",
  alltime: "Every manager's combined record across all seasons.",
  trophies: "Every champion by year, who has won the most titles, the Belt, and the history of the Plate.",
  records: "The league's all-time bests and worsts: highest scores, biggest blowouts, longest streaks and more. Pick a category with the buttons.",
  h2h: "Pick two managers and see their whole history against each other.",
  grid: "Every manager's record against every other manager in one table. Read across a row to see how that manager does against each opponent.",
  luck: "Who's been lucky or unlucky. Luck compares the games you actually won with the games your scores deserved to win.",
  median: "The standings if everyone also played the league's middle score every week. It shows who wins by scoring a lot, not by getting an easy schedule.",
  swap: "What every team's record would have been with someone else's schedule. It shows how much the schedule helped or hurt.",
  elo: "A rating for every manager that goes up with wins and down with losses, more for beating a strong team. 1500 is average.",
  teams: "Every team this season and who runs it.",
  settings: "How this league scores points, straight from Yahoo.",
  "league-details": "Set up the extras: the Plate, the money, nicknames and notes for the write-ups, merging people who show up twice, and split titles. Only you see this; nothing is sent to Yahoo.",
  keepers: "Who each manager kept every year, what it cost, how it paid off, and who each manager can keep next year.",
  manager: "Everything about one manager: titles, record, best seasons, rivals and the records they hold.",
};

// panel / section headings -> what it shows (headings that already have an (i) keep theirs)
const PANEL_HELP = {
  "Back-to-back": "Managers who got the Plate two years in a row.",
  "Badges": "Achievements this manager has earned. Hover over one to see what it's for.",
  "Belt lineage": "The Belt goes to each year's champion and is passed to the next one. This is the chain of who held it.",
  "Biggest blowout": "The game with the biggest winning margin ever.",
  "Biggest upsets": "Wins by the team that was least likely to win going in.",
  "Career finishes": "Where this manager finished each season. 1 means champion; higher numbers are worse.",
  "Career luck": "Each manager's luck over every season: games they won minus the games their scores deserved. Below zero means unlucky.",
  "Close calls": "Managers who finished one spot above last place and just missed the Plate.",
  "Closest game": "The smallest winning margin ever.",
  "Current ratings": "Each manager's Elo rating right now. 1500 is average; higher is better.",
  "Elo over time": "How each manager's rating has gone up and down over the years. Hover a line to follow one manager.",
  "Highest score": "The most points scored by one team in a game.",
  "Highest score in a loss": "The most points a team scored and still lost.",
  "Honors": "This manager's titles and Plates.",
  "League records held": "League records this manager owns right now.",
  "Lowest score": "The fewest points scored by one team in a game.",
  "Lowest score in a win": "The fewest points a team scored and still won.",
  "Luck by manager and season": "Luck for every manager in every season. The stronger the color, the luckier or unluckier they were that year.",
  "Managers": "Each manager's card: record, titles, luck and more. Click one for the full profile.",
  "Most Plates": "Who has had the Plate the most times.",
  "Most combined points": "The highest-scoring game ever, with both teams' points added together.",
  "Never had it": "Managers who have never finished last.",
  "On this day": "Something memorable from this same week in an earlier season.",
  "Playoff appearances": "Every manager's result each season: champion, made the playoffs, or missed them.",
  "Playoff odds by week": "How each team's playoff chances have changed week by week this season.",
  "Power movers": "The teams that moved up or down the most in this week's power rankings.",
  "Rank by week": "Each team's power ranking every week this season. Click a name to follow that team's line.",
  "Records watch": "League records that someone could break soon.",
  "Signature games": "This manager's most memorable games: the biggest wins, best scores and worst losses.",
  "League's first season": "Yahoo may have seasons from before the league counts its history. Pick the season the league started, and anything earlier is left out of every page.",
  "Problems to fix": "Seasons without Yahoo's keeper marks, keepers that break the league's rules, and traded picks that don't match the draft. Nothing on this page is guessed.",
  "Every traded pick": "Every draft pick traded in Yahoo since keepers began: whose pick it was, who sent it, who got it, and the player taken with it.",
  "Best keepers ever": "The keepers who scored the most points in the year they were kept.",
  "Best bargains": "Keepers kept in the 6th round or later who still scored big.",
  "Biggest busts": "Keepers who cost a 1st-to-4th-round pick and scored the least.",
  "Most-kept players": "The players kept the most times, by anyone.",
  "Keepers by manager": "How many keepers each manager has used and how many points they averaged.",
  "Split championship": "Use this if two managers shared the title one year. Both will be counted as champion everywhere.",
  "Standings": "The regular-season standings.",
  "The Plate": "The license plate cover that last place gets after week 14. They keep it until next year's last-place team takes it.",
  "This season's buy-in and payouts": "What everyone pays in this year and what the top three take home.",
  "Titles by manager": "How many championships each manager has won.",
  "Unluckiest seasons ever": "Seasons where a team won the fewest games compared with what its scores deserved.",
  "Weekly awards": "How many times this manager has won each award from The Weekly, the good ones and the bad ones.",
  "Award count this season": "How many weekly awards each team has picked up this season.",
  "Awards": "This week's awards, good and bad.",
  "Did you know?": "A fun fact from the league's history.",
  "Every score": "Every team's score this week, highest to lowest.",
  "Hall of Fame": "The best performances of the week.",
  "Hall of Shame": "The worst performances of the week.",
  "Manager by manager": "A short note on how each team did this week.",
  "Matchups": "A write-up of every other game this week: how it went, who carried it, the history between the two managers and what it means.",
  "Next week": "A look ahead at next week's games.",
  "Playoff picture": "Where the playoff race stands and each team's chances.",
  "Power rankings": "This week's power rankings with a line on each team.",
  "Rivals": "The managers this one has played the most, and the record against each.",
  "The Plate watch": "Who's in danger of finishing last and getting the Plate.",
  "Who's had it": "Every year's Plate holder, oldest to newest.",
  "Opponents' big nights": "Did opponents save their best games for you? A stolen win is a loss where you outscored what that opponent usually scores. A gifted win is the opposite.",
};

// buttons: segmented choices by "<group>:<value>", others by their label
const BUTTON_HELP = {
  "tone:brutal": "Write-ups with no mercy: the meanest voice, four jokes a manager and no silver linings for losers.",
  "tone:roast": "Write-ups in a harsh, roasting voice.",
  "tone:friendly": "Write-ups with lighter, friendly ribbing.",
  "tone:broadcast": "Write-ups that read like a TV sports desk.",
  "tone:hype": "Write-ups that are big, loud and excited.",
  "tone:analyst": "Write-ups that lead with the numbers, calm and straight.",
  "oddsfmt:pct": "Show chances as percentages, like 75%.",
  "oddsfmt:american": "Show chances as betting odds, like -300 or +150.",
  "rbmode:raw": "Show the actual points.",
  "rbmode:era": "Adjust for how high scoring was that week, so games from different years compare fairly. 100 is an average week.",
  "rbtab:glance": "The headline records on one page.",
  "rbtab:single-game": "Records for one game: highest score, biggest blowout and more.",
  "rbtab:season": "Records for a whole season: most wins, most points and more.",
  "rbtab:career": "Records over a whole career.",
  "rbtab:playoffs": "Records from playoff games.",
  "rbtab:streaks": "The longest winning and losing streaks.",
  "ptab:overview": "The highlights for this manager.",
  "ptab:seasons": "This manager's results season by season.",
  "ptab:h2h": "This manager's record against every opponent.",
  "ptab:records": "League records and weekly awards this manager has.",
  "mview:cards": "A card for each manager.",
  "mview:alltime": "Every manager's combined record across all seasons.",
  "stview:table": "Our standings with playoff chances.",
  "stview:yahoo": "Yahoo's standings report, which you can download as a spreadsheet.",
  "broadcast": "Show this week full screen as a slideshow, good for a TV or a screen share.",
  "read the weekly": "Open this week's newsletter.",
  "copy for group chat": "Copy a short summary of the week that you can paste into the group chat.",
  "copy summary for the group chat": "Copy a short summary that you can paste into the group chat.",
  "export this week": "Save this week's newsletter as files on your computer.",
  "download csv": "Save this table as a spreadsheet file you can open in Excel.",
  "current season": "Download player details for this season only. This happens once and is saved on your computer.",
  "all seasons": "Download player details for every season. This happens once and is saved on your computer.",
  "head-to-head": "See a manager's record against one opponent.",
  "see their all-time head-to-head": "See these two managers' whole history against each other.",
  "save": "Save your changes.",
  "check now": "Ask Yahoo right now whether the app can read your league.",
  "open yahoo sign-in": "Opens Yahoo so you can let the app read your league.",
  "re-connect yahoo": "Sign in to Yahoo again if the app lost access.",
  "sign in to yahoo": "Sign in to Yahoo so the app can read your league.",
  "load league history": "Download every season of the league from Yahoo. This happens once and is saved on your computer.",
  "reload (new games only)": "Download only the games that finished since the last load.",
  "just try the demo instead": "Look around with a made-up league. No Yahoo sign-in needed.",
  "collapse menu to icons": "Shrink the menu to icons to make more room.",
  "ctrl k": "Search for any page or manager. Shortcut: Ctrl+K.",
  "exit broadcast (esc)": "Leave the slideshow.",
  "exit presenting (esc)": "Leave full-screen mode.",
  "get keeper data from yahoo": "Ask Yahoo once which players were kept each season and which draft picks were traded. The Keepers page only uses Yahoo's own data.",
  "next slide": "Go to the next slide.",
  "previous slide": "Go back one slide.",
  "pause": "Pause the slideshow.",
  "next": "Go to the next one.",
  "previous": "Go back one.",
  "cancel": "Close without saving.",
  "close": "Close this.",
  "continue": "Go to the next step.",
  "finish": "Finish setting up.",
  "all-time standings": PAGE_HELP.alltime,
  "league records": PAGE_HELP.records,
  "median scoring": PAGE_HELP.median,
  "rivalry grid": PAGE_HELP.grid,
};

// dropdowns and boxes, by id
const FIELD_HELP = {
  league: "Which Yahoo league to look at.",
  season: "Pick the season to look at.",
  week: "Pick the week to look at. Latest is the most recent week.",
  team: "Pick a team.",
  team2: "Pick the team to compare against.",
  vsyear: "Pick the season to compare.",
  position: "Only show players at this position.",
  status: "Only show free agents, players on waivers, or players already on a team.",
  sort: "How to order the list.",
  txtype: "Only show this kind of move: adds, drops or trades.",
  count: "How many to show.",
  search: "Type part of a player's name to find them.",
  hFilter: "Only count these games: regular season, playoffs or both.",
  hFrom: "Start from this season.",
  hTo: "Go up to this season.",
  hA: "Pick the first manager.",
  hB: "Pick the second manager.",
  sSeason: "Pick the season to replay with swapped schedules.",
  mSeason: "Pick the season to replay with the median game added, or all seasons.",
  lfSince: "The first season the Plate was handed out.",
  kpSince: "The season the league started keeping players. Earlier seasons are left off the Keepers page.",
  lfFirst: "The season the league counts as its first. Earlier seasons are left out everywhere.",
  lfCoYear: "The season that had a split title.",
  lfCoPid: "The manager who shared that title with the champion.",
};

const _norm = s => String(s || "").replace(/\s+/g, " ").trim().toLowerCase();
// headings that carry a season: matched by how they start
const PANEL_PREFIX = [
  ["Keepers, ", "Who each manager kept that season, the round it took up, and how many points the keeper scored."],
  ["Keeper options for ", "Everyone on each team's latest roster who can be kept next year, what round they'd cost, and why some can't be kept."],
  ["Draft picks for ", "Which teams own other teams' picks in the coming draft, and which teams traded theirs away."],
];
const _titleHelp = t => { const x = String(t || "").trim(); return PANEL_HELP[x] || (PANEL_PREFIX.find(([p]) => x.startsWith(p)) || [])[1] || ""; };

function _buttonHelp(b) {
  const seg = b.closest("[data-seg]");
  if (seg && seg.dataset.seg === "kpseason") return `Show the keepers from ${b.dataset.v}.`;
  if (seg && b.dataset.v != null) return BUTTON_HELP[`${seg.dataset.seg}:${b.dataset.v}`] || "";
  if (b.dataset.hl) return "Show this team's line on the chart.";
  if (b.dataset.elo) return "Show this manager's line on the chart.";
  if (b.hasAttribute("data-bcast")) return BUTTON_HELP.broadcast;
  const lbl = _norm(b.innerText || b.getAttribute("aria-label"));
  if (/^broadcast week \d+$/.test(lbl)) return BUTTON_HELP.broadcast;
  const wk = lbl.match(/^week (\d+)$/);
  if (wk) return `Show week ${wk[1]}.`;
  return BUTTON_HELP[lbl] || "";
}

function applyHelp() {
  const pg = $("page");
  if (!pg) return;
  const id = (typeof parseHash === "function" ? parseHash().id : "") || "";
  // a line under the page title
  const h1 = pg.querySelector("h1");
  if (h1 && PAGE_HELP[id] && !pg.querySelector(".page-about")) {
    h1.insertAdjacentHTML("afterend", `<p class="page-about">${esc2(PAGE_HELP[id])}</p>`);
  }
  // an (i) on each panel or section heading without one
  pg.querySelectorAll(".panel-h h2, h2.sec-h, h3.ln-h, .plate-room h2").forEach(h => {
    if (h.dataset.helped) return;
    h.dataset.helped = "1";
    const box = h.closest(".panel-h") || h;
    if (box.querySelector(".info") || (h.nextElementSibling && h.nextElementSibling.classList.contains("info"))) return;
    const title = h.id === "plateH" ? "The Plate" : h.innerText;
    const t = _titleHelp(title);
    if (t) h.insertAdjacentHTML("afterend", infoBtn(String(title).trim(), t));
  });
  // dropdowns and boxes
  for (const [id, t] of Object.entries(FIELD_HELP)) {
    const el = document.getElementById(id);
    if (el && !el.hasAttribute("data-tip")) el.setAttribute("data-tip", t);
  }
  // a hover tip on each button that doesn't have one
  document.querySelectorAll("button, a.btn").forEach(b => {
    if (b.classList.contains("info") || b.hasAttribute("data-tip") || b.title) return;
    const t = _buttonHelp(b);   // looked up again on later changes: some buttons get their label after the page draws
    if (t) b.setAttribute("data-tip", t);
  });
}

// menu items: the page's explanation on hover (in the icon rail, its name first)
function navTip(a) {
  const id = a.dataset.page, about = PAGE_HELP[id] || "";
  const rail = document.body.classList.contains("rail");
  return rail ? (about ? `${a.dataset.railTip}: ${about}` : a.dataset.railTip) : about;
}

let _helpQueued = false;
const _helpObs = new MutationObserver(() => {
  if (_helpQueued) return;
  _helpQueued = true;
  requestAnimationFrame(() => { _helpQueued = false; try { applyHelp(); } catch (e) { /* explanations are extras; never break a page */ } });
});
function _helpStart() { _helpObs.observe(document.body, {childList: true, subtree: true}); try { applyHelp(); } catch (e) { /* extras only */ } }
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", _helpStart); else _helpStart();
