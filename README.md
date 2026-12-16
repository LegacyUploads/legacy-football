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

## Version

The current version shows next to "Legacy Football" at the top of the app. See [CHANGELOG.md](CHANGELOG.md) for what changed in each release. GitHub publishes a release automatically whenever the version in `yff.py` changes (see `.github/workflows/release.yml`).

## Running it (Windows)

1. Install Python from https://www.python.org/downloads/ (tick **Add python.exe to PATH**). No other installs are needed; it uses only the standard library.
2. Double-click **Start Yahoo Stats.bat**. The app opens in your browser at `http://127.0.0.1:8771/`. Keep the black window open while you use it.
3. Sign in once with your Yahoo developer app's Client ID and Secret. Yahoo must approve the app for Fantasy Sports API access before real league data loads; until then, use **Demo mode**.

Command-line version: `python yff.py --help`

## Files

| File | What it is |
|---|---|
| `Start Yahoo Stats.bat` | Double-click launcher |
| `yff_app.py` | The app (local web page with buttons, dropdowns and charts) |
| `yff.py` | Talks to the Yahoo Fantasy Sports API (sign-in, reports, league history) |
| `yff_demo.py` | Fake demo league |
| `CHANGELOG.md` | What changed in each version |

Keys and sign-in tokens are stored in `%USERPROFILE%\.yff` on the computer running it, not in this repository.
