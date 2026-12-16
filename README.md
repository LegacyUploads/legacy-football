# Legacy Football

A personal, read-only stats tool for one private Yahoo fantasy football league that I've been in for over 10 years. It runs on my own computer and builds all-time head-to-head records, career standings, weekly scoring and league history to share with the other managers in my league. Not public, not commercial, and it never makes changes to the league.

## What it does

- **Reports:** standings, weekly scoreboards, every team's weekly points (heat map), rosters with player points, one team's matchups, players and free agents, transactions, draft results, teams and scoring settings. Each report opens with a short summary and a chart.
- **Team vs Team:** pick two teams and compare them for this season, any past season, or all-time.
- **League History:** follows the league back season by season and matches people by Yahoo account, so team-name changes don't matter. Head-to-head records with charts, all-time standings, a rivalry grid, and league records.
- **Schedule swap:** every team's record if they had played any other team's schedule.
- **Median Scoring:** replays any season, or every season, as if each team also played the league median every week, and shows how records, seeds and playoff spots would change.
- **Stream mode** for screen-sharing, and **Demo mode** with a made-up league for trying everything without Yahoo access.

Finished seasons are saved locally after the first download, so weekly updates only pull the current season.

## Pages

The menu on the left groups every page (it collapses to icons; on a phone it opens from the top-left button). Press **Ctrl K** to jump to any page or manager, and use the **Season** and **Week** pickers at the top; they stay put as you move around. Every page has its own address (for example `#/weekly/2026/13` or `#/manager/<id>`), so refresh and back/forward work.

- **Home:** this week's scores, The Weekly teaser, playoff picture, standings, power movers, the Plate, and league history highlights.
- **This week:** The Weekly (the recap, with tone, export and "copy for group chat") and the Scoreboard.
- **Season:** Standings, Power Rankings, Playoff Odds, Weekly scoring (heat map), Team vs Team, Team schedule, Rosters, Players, Transactions, Draft.
- **History:** Managers (and each manager's profile; All-time standings is a tab there), Trophy Room (champions and the Plate), Record Book, Head-to-head, Rivalry grid, Luck Lab, Median scoring, Schedule swap, Elo & the Belt.
- **League:** Teams and managers, Scoring settings, League details (the Plate's name and first season, and this season's buy-in and payouts; saved on this PC only).
- **Broadcast** (top right) plays the selected week as a full-screen slideshow for the stream: arrow keys step, Space pauses, Esc exits. The expand icon next to it enlarges the current page instead.

The page code lives in `web/`: `js/router.js` (menu and addresses), `js/components.js` and `js/charts.js` (shared pieces), `js/pages-*.js` (the 1.4 pages), `js/broadcast.js`, and the styles in `css/`.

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
| `yff_demo.py` | Fake demo league that answers the same requests as Yahoo |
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
