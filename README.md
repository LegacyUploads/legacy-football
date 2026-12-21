# Legacy Football

A personal, read-only stats tool for one private Yahoo fantasy football league that I've been in for over 10 years. It runs on my own computer and builds all-time head-to-head records, career standings, weekly scoring and league history to share with the other managers in my league. Not public, not commercial, and it never makes changes to the league.

## What it does

- **Reports:** standings, weekly scoreboards, every team's weekly points (heat map), rosters with player points, one team's matchups, players and free agents, transactions, draft results, teams and scoring settings. Each report opens with a short summary and a chart.
- **Team vs Team:** pick two teams and compare them for this season, any past season, or all-time.
- **League History:** follows the league back season by season and matches people by Yahoo account, so team-name changes don't matter. Head-to-head records with charts, all-time standings, a rivalry grid, and league records.
- **Schedule swap:** every team's record if they had played any other team's schedule.
- **Median Scoring:** replays any season, or every season, as if each team also played the league median every week, and shows how records, seeds and playoff spots would change.
- **Stream mode** for screen-sharing, and **Demo mode** with a made-up 12-team league (rosters, projections, drafts,
  trades, playoffs with byes) for trying everything without Yahoo access.
- **Analytics engine (1.4.0):** luck (expected wins), power rankings, playoff/title/last-place odds (Monte Carlo), Elo
  ratings, the champion's Belt, manager careers, trophies and a record book, playoff history, and **the Plate** (the league's
  last-place punishment: last in the regular season gets the "I suck at Fantasy Football" plate cover for a year).
- **The Weekly:** an automatic recap for any week, with awards, power rankings, a playoff picture, a paragraph per
  manager in one of four tones (broadcast, hype, analyst, roast), and a check that every number in the text comes from
  the league's own data. "Export this week" saves it as JSON and Markdown.

Finished seasons are saved locally after the first download, so weekly updates only pull the current season.

## Pages

The menu on the left groups every page (it collapses to icons; on a phone it opens from the top-left button). Press **Ctrl K** to jump to any page or manager, and use the **Season** and **Week** pickers at the top; they stay put as you move around. Every page has its own address (for example `#/weekly/2026/13` or `#/manager/<id>`), so refresh and back/forward work.

- **Home:** this week's scores, The Weekly teaser, playoff picture, standings, power movers, the Plate, and league history highlights.
- **This week:** The Weekly (the recap, with tone, export and "copy for group chat") and the Scoreboard.
- **Season:** Standings, Power Rankings, Playoff Odds, Weekly scoring (heat map), Team vs Team, Team schedule, Rosters, Players, Transactions, Draft.
- **History:** Managers (and each manager's profile; All-time standings is a tab there), Hall of Champions (champions and the Plate), Record Book, Head-to-head, Rivalry grid, Luck Lab, Median scoring, Schedule swap, Elo ratings.
- **League:** Teams and managers, Scoring settings, League details (the Plate's name and first season, and this season's buy-in and payouts; saved on this PC only).
- **Broadcast** (top right) plays the selected week as a full-screen slideshow for the stream: arrow keys step, Space pauses, Esc exits. The expand icon next to it enlarges the current page instead.

The page code lives in `web/`: `js/router.js` (menu and addresses), `js/components.js` and `js/charts.js` (shared pieces), `js/pages-*.js` (the 1.4 pages), `js/broadcast.js`, and the styles in `css/`.

## Weekly rosters (optional, one-time download)

Rosters (who started, who sat, every player's points) unlock the lineup awards: optimal lineups, bench points,
"Self-Inflicted Wound", players of the week, waiver and draft notes. They are **not** downloaded automatically. From
the app you can download them for this season or for every season. The download asks Yahoo for one team-week at a
time, at most one request per second, saves every answer in `%USERPROFILE%\.yff\rosters_cache.json` and never asks
for a saved week again. It can be stopped and started again (it carries on where it left off), and it stops by itself
after 5 errors in a row. Each season's draft results and transactions are saved too (one request each). After that,
keeping up is about a dozen requests a week, and only when you ask.

## Exports

"Export this week" writes `exports/<season>-week-<NN>.json` (the whole recap plus the facts behind it) and
`exports/<season>-week-<NN>.md` (the recap as Markdown) in this folder. They never contain keys or tokens; the
`exports` folder is ignored by git.

## Saved answers

So pages open instantly, the app saves Yahoo's answers in `yahoo_cache` and the pages it builds in `page_cache`, both in
the same settings folder as your sign-in (never the app folder). Finished seasons are never asked for again; anything
else is re-checked in the background. **Update** in the top bar asks Yahoo right away for this season's scores and results, then downloads any player details, transactions and trades still missing for it. Both folders are safe to delete.

## league_snapshot.json

Whenever the league data, merges or names change, the app writes `league_snapshot.json` into its own folder: the league's
history with merges applied and the names the app shows, plus split titles and Plate corrections. It's for working out
numbers outside the app that match what the app shows. It holds no keys, sign-in tokens, money or running jokes, isn't
written in demo mode, and is safe to delete (it comes back on the next load).

## League lore (optional)

`%USERPROFILE%\.yff\league_lore.json` holds things Yahoo doesn't know. The Plate's name and rules and this season's purse are
edited from the app (`/api/lore/save`), so nobody has to touch JSON; the rest can be added by hand. Everything is
optional:

```json
{"trophy_name": "", "sacko_name": "The Plate",
 "managers": {"<pid>": {"display_name": "", "favorite_team": "", "philosophy": "", "dont_mention": ["..."]}},
 "hall_of_fame_manual": [{"title": "", "pid": "", "season": 2019, "text": "", "kind": "season"}],
 "hall_of_shame_manual": [], "commissioner_notes": {"2026-13": "Dues are due."},
 "plate": {"since": 2019, "text": "", "overrides": {"2019": "<pid>"}},
 "money": {"seasons": {"2026": {"buy_in": 100, "payouts": [700, 400, 100]}}}}
```

`dont_mention` keeps those words out of anything written about that manager. `plate.since` is the first season the
Plate was handed out (default: the first season in the history); `plate.overrides` sets the loser for a season when
the league ruled differently. Money is only ever shown for the current season (what's at stake, and who won what once
it's over), never as career or all-time totals. The file is read whenever it changes; it never goes in the
repository. Demo mode uses its own `demo_league_lore.json`, so trying the demo never touches the real file.

## Version

The current version shows next to "Legacy Football" at the top of the app. See [CHANGELOG.md](CHANGELOG.md) for what changed in each release. GitHub publishes a release automatically whenever the version in `yff.py` changes (see `.github/workflows/release.yml`).

## Running it (Windows)

1. Install Python from https://www.python.org/downloads/ (tick **Add python.exe to PATH**). No other installs are needed; it uses only the standard library.
2. Double-click **Start Yahoo Stats.bat**. The app opens in your browser at `http://127.0.0.1:8771/` (or the next free port if something else is using 8771). Keep the black window open while you use it.
3. Sign in once with your Yahoo developer app's Client ID and Secret. Yahoo must approve the app for Fantasy Sports API access before real league data loads; until then, use **Demo mode**.

Command-line version: `python yff.py --help`

## Project layout

| Path | What it is |
|---|---|
| `Start Yahoo Stats.bat` | Double-click launcher (runs `yff_app.py` from this folder) |
| `yff_app.py` | The app: a small local web server that answers the page's requests and serves the `web` folder |
| `yff.py` | Talks to the Yahoo Fantasy Sports API (sign-in, reports, league history), the command-line version, and the version number |
| `yff_demo.py` | Fake demo league that answers the same requests as Yahoo (rosters, projections, drafts, trades and all) |
| `yff_stats.py` | The analytics: all-play and luck, power rankings, playoff odds, Elo, the champion's Belt, the Plate, careers, trophies, records |
| `yff_weekly.py` | The Weekly: facts per week and per manager, the templates that write the recap, and the facts check |
| `yff_rosters.py` | Weekly rosters: the opt-in download, its cache, and the optimal-lineup math |
| `yff_keepers.py` | Keepers: Yahoo's keeper marks checked against the league's rules, and next year's options |
| `yff_news.py` | Injury news from NBC Sports' Rotoworld, for starters hurt during a game |
| `yff_picks.py` | Traded draft picks from Yahoo's trades, checked against each draft |
| `tests/` | Tests (standard library `unittest`, run against the demo league) |
| `docs/API.md` | The requests the page can make and what each one returns |
| `web/index.html` | The page: sidebar, filters, tables and the sign-in dialog |
| `web/css/app.css` | All the styles, including stream mode |
| `web/js/core.js` | Shared helpers: talking to `yff_app.py`, number formatting, tooltips (loads first) |
| `web/js/charts.js` | Hand-built SVG charts: bars, lines, heat map |
| `web/js/reports.js` | This-season reports: the table (sorting, filtering, CSV download) and the summary above it |
| `web/js/versus.js` | Team vs Team for this season, any past season or all-time |
| `web/js/history.js` | League History: loading it, head-to-head, all-time standings, rivalry grid, records |
| `web/js/median.js` | Median Scoring |
| `web/js/swap.js` | Schedule swap |
| `web/js/nav.js` | Start-up, sign-in, demo mode, league and season pickers, sidebar, stream mode (loads last) |
| `CHANGELOG.md` | What changed in each version |
| `.github/workflows/release.yml` | Publishes a GitHub release when the version changes |

The page is plain HTML, CSS and JavaScript with no build step. Keep the `web` folder next to `yff_app.py`; the app only serves files from inside it, and changes there show up the next time you reload the page. The scripts load in the order listed at the bottom of `web/index.html`.

Keys and sign-in tokens are stored in `%USERPROFILE%\.yff` on the computer running it, not in this repository.

## API

The page talks to the local server with `POST /api/<name>` (JSON in, JSON out, with the per-run token). The full
contract is in [docs/API.md](docs/API.md). Added in 1.4.0: `/api/insights` (one season's analytics), `/api/weekly`
(The Weekly), `/api/managers` and `/api/manager` (careers), `/api/trophies` (Hall of Champions, Record Book, playoff
history, the Plate), `/api/elo` (Elo ratings), `/api/rosters/status` and `/api/rosters/download`,
`/api/export/week`, and `/api/lore` / `/api/lore/save` (the Plate settings and this season's purse). Added in 1.5.0: `/api/connection` (the Yahoo status button). `/api/history` gained season settings, identity colors and initials, projections, win
probabilities and the Plate.

## Tests

From this folder: `python -m unittest discover -s tests -v`. The tests build the demo league in memory with a
temporary settings folder, so they never touch your real keys or caches.
