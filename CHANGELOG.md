# Changelog

Version numbers follow `MAJOR.MINOR.PATCH`:
- **MAJOR** for changes that break how you use it (a new setup step, old saved data no longer works)
- **MINOR** for new features
- **PATCH** for fixes

The version shows next to "Legacy Football" at the top of the app, and `python yff.py --version` prints it.

## 1.1.0 (2026-12-14)

- **Median Scoring** in League History: replays any season, or all seasons, as if every team also played the league median each week. Shows how seeds move, who crosses the playoff line, a week-by-week above/below-median grid, and career records.
- **New design**: night-game navy, varsity gold accents, Barlow and Barlow Condensed type with scoreboard-style numbers.
- Team logos from Yahoo where available, initials otherwise.
- Sign-in box updated for Yahoo's approval process; the Redirect URI defaults to `https://localhost:8080`.
- Version number shown in the app header.

## 1.0.0 (2026-12-07)

- First release: local app with reports (standings, scoreboard, weekly points heat map, rosters, matchups, players, transactions, draft, teams, scoring settings), each with a summary and chart.
- Team vs Team for this season, any past season, or all-time.
- League History: seasons followed back year by year and matched by Yahoo account, with head-to-head, all-time standings, rivalry grid and league records.
- Stream mode and Demo mode.
