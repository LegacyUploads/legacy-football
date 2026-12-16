# Legacy Football: API contract (target 1.4.0)

The browser talks to the local server only through `POST /api/<name>` with a JSON body and the per-run
`X-Token` header. Errors come back as HTTP 400/500 with `{"error": "plain-English message"}`.

Common inputs:
- `league`: the league key of the selected league, e.g. `"470.l.300"`. The server follows Yahoo's
  `renew` links back from it, so history and insights always cover every season of that league.
- `season`: a year as an integer, e.g. `2026`.
- `week`: an integer week number.

Identity: a manager is a **pid** (person id). It is the Yahoo account guid when Yahoo provides one,
otherwise a stable fallback (`nick:<name>` or `team:<team_key>`). Aliases in the config merge pids.
Every endpoint below identifies managers by pid and never by team name. Team names change every year;
always show the manager's name with the team name.

Data tags used below: **M** = matchup scores and standings (always available), **R** = weekly rosters
with slots and player points (only after a roster download, see `/api/rosters/*`), **T** = transactions,
**P** = projections, **D** = draft. Anything that needs R, T, P or D must degrade gracefully: return
`null` / omit the item and set the relevant `has_*` flag to false, never fail the request.

Numbers: points are floats rounded to 2 decimals; probabilities are floats in [0, 1] (the UI formats them,
including American odds); records are `{ "w": int, "l": int, "t": int }`.

---

## 1. `/api/history` (exists; additions)

Input `{league, refresh?}`. Output as today plus these additions (all optional, `null` when unknown):

```json
{
  "seasons":  [{"season": "2025", "name": "...", "finished": true, "league_key": "461.l.200",
                "playoff_spots": 4, "playoff_start": 15, "reg_weeks": 14, "current_week": 16,
                "has_rosters": false}],
  "people":   [{"id": "pid", "name": "Mike", "teams": [{"season": "2025", "team": "..."}], "latest_team": "...",
                "logo": "url-or-empty", "color": "#hex", "initials": "MI", "since": 2015, "seasons": 12}],
  "games":    [{"season": 2025, "week": 3, "type": "regular|playoffs|consolation",
                "a": "pid", "b": "pid", "ap": 120.4, "bp": 98.1, "at": "team name", "bt": "team name",
                "gotw": false, "ap_proj": 112.0, "bp_proj": 104.5, "a_wp": 0.61, "b_wp": 0.39}],
  "finishes": [{"season": "2025", "pid": "pid", "team": "...", "rank": 1, "finished": true}]
}
```

`color` is the manager's fixed identity color (one of 12, assigned once in order of first appearance, so it
never changes between runs); `initials` is a 1-2 letter monogram.

## 2. `/api/insights`: one season's analytics (M; odds use M + settings)

Input `{league, season}`. Output:

```json
{
  "season": 2026, "finished": false, "weeks_played": 13, "current_week": 14, "reg_weeks": 14,
  "playoff_spots": 4, "byes": 0,
  "teams": [{
    "pid": "pid", "team": "Two-Point Tribe", "logo": "",
    "rank": 1, "record": {"w": 11, "l": 2, "t": 0}, "pf": 1522.9, "pa": 1271.4,
    "allplay": {"w": 98, "l": 32, "t": 0}, "xw": 9.8, "luck": 1.2,
    "lucky_wins": 1, "unlucky_losses": 0,
    "streak": "W3", "last5": ["W", "W", "L", "W", "W"],
    "pf_by_week": [118.2, 97.4, null],
    "power": {"rank": 2, "prev_rank": 4, "score": 0.71, "tier": 1, "blurb": "One sentence, 20 words or fewer."},
    "odds": {"playoff": 0.97, "bye": 0.41, "title": 0.28, "last": 0.0,
             "prev_playoff": 0.91, "clinched": false, "eliminated": false,
             "seed_dist": [0.41, 0.30, 0.18, 0.08, 0.03]},
    "elo": 1588.2, "belt": false
  }],
  "power_history": [{"week": 1, "ranks": {"pid": 3}}],
  "odds_history":  [{"week": 6, "playoff": {"pid": 0.55}}],
  "median_by_week": {"1": 104.2},
  "how": {"power": "plain-English formula", "odds": "plain-English model", "xw": "...", "luck": "..."}
}
```

Formulas (show `how` in an info popover in the UI):
- **All-play / xW**: each week, xW += share of the other teams this team outscored (ties count half). Luck = wins + ties/2 − xW.
- **Lucky win**: a win while scoring below that week's median. **Unlucky loss**: a loss while scoring above it.
- **Power score**: 0.40 × season all-play % + 0.25 × all-play % over the last 3 weeks + 0.20 × points per game scaled 0–1 across the league + 0.15 × actual win %. Tiers: new tier when the gap to the next team's score is > 0.5 × the standard deviation of scores.
- **Playoff odds**: 10,000 simulations of the remaining regular season and playoffs. Each weekly score ~ Normal(μ, σ), with μ = (n·team mean + k·league mean)/(n + k), k = 3, and σ = the league's pooled weekly standard deviation. Use Yahoo projections for the current week when present. Seed by record, then points for. Use the league's own playoff team count; byes when the bracket needs them. Use a fixed random seed per (season, week) so results are repeatable. For finished seasons, odds are 1/0 from what happened.
- **Elo**: start 1500, K = 20, expected E = 1/(1 + 10^((Rb − Ra)/400)); each new season pull ratings 30% back toward 1500. Playoff and consolation games count.
- **Belt**: the first week of the first season goes to that week's top scorer; after that, the holder's game is the title fight; a loss passes the belt; a tie or a bye keeps it.

## 3. `/api/weekly`: The Weekly recap (M; R, T, P add detail)

Input `{league, season, week, tone?}` where `tone` is `"broadcast"` (default), `"hype"`, `"analyst"` or `"roast"`.

```json
{
  "season": 2026, "week": 13, "final": true, "has_rosters": false, "tone": "broadcast",
  "headline": "70 characters or fewer",
  "lede": "2-3 sentences.",
  "scoreboard": [{"a": "pid", "b": "pid", "ap": 127.4, "bp": 118.2, "margin": 9.2,
                  "type": "regular", "tags": ["GOTW", "UPSET", "NAIL-BITER", "BLOWOUT", "DOUBLE UP"]}],
  "gotw": {"a": "pid", "b": "pid", "ap": 127.4, "bp": 118.2, "text": "90-150 words",
           "series": {"a_wins": 9, "b_wins": 7, "ties": 0}},
  "awards": [{"id": "top_dog", "name": "Top Dog", "kind": "good|shame", "pid": "pid",
              "value": "148.6", "context": "25 words or fewer", "data": "M"}],
  "power": [{"pid": "pid", "rank": 1, "prev_rank": 3, "blurb": "20 words or fewer"}],
  "playoff_picture": {"clinched": ["pid"], "eliminated": ["pid"], "bubble": ["pid"],
                      "swings": [{"pid": "pid", "from": 0.48, "to": 0.31}], "text": "..."},
  "records_watch": [{"text": "...", "pid": "pid"}],
  "rivalry_notes": [{"a": "pid", "b": "pid", "text": "next week's matchup, series and streak"}],
  "on_this_day": {"season": 2019, "text": "..."},
  "transactions": [{"text": "...", "pid": "pid"}],
  "managers": [{"pid": "pid", "team": "...", "result": "W|L|T", "score": 148.6, "opp": "pid",
                "opp_score": 101.2, "paragraph": "60-110 words",
                "facts": [{"type": "allplay", "weight": 70, "text": "...", "numbers": [10, 1]}]}],
  "award_tally": [{"pid": "pid", "good": 4, "shame": 2}],
  "facts_check": {"ok": true, "problems": []}
}
```

Awards (fixed set; only include an award when its data exists): Top Dog (highest score, M), Sacko of the Week
(lowest, M), Blowout of the Week (largest margin, M), Nail-Biter (smallest margin, M), Deserved Better (a loser
with the best all-play, M), Got Away With It (a winner with the worst all-play, M), Self-Inflicted Wound (the loser
whose optimal lineup would have won by the most, R), Benchwarmer of the Week (highest-scoring benched player, R).
Situational, only when triggered: Upset of the Week (lowest pre-game win probability that won, M + `a_wp`/`b_wp`),
Highest in a Loss, Lowest in a Win, Double Up (winner ≥ 2× loser), Beast of the Week (top starter, R), One-Man Show
(largest share of starter points from one player, R), Bench Outscored Starters (R), Most/Least Efficient Manager (R),
Overachiever/Underachiever (vs projection, P), Waiver Wizard (T + R).

Manager paragraphs: always the result, score, opponent and margin, plus the "why" (top performer with R; otherwise
the week's score rank). Then the 2-3 highest-weight facts (records/milestones 100, would-have-won optimal lineup 80,
all-play 70, playoff-odds swing ≥ 15 points or clinched/eliminated 60, streak ≥ 3 or snapped 50, head-to-head series
45, dud starter 40, waiver add 35, vs projection 30, draft boom/bust 25). End with a forward look: next opponent and
the series. 60-110 words. Variety: no fact type in more than 4 paragraphs a week; choose phrasing variants with a
random generator seeded by (season, week, pid) so re-runs are identical. Margin verb ladder: < 3 survived/squeaked
past; 3-10 edged; 10-25 handled; 25-50 rolled; 50+ demolished.
Tone rules: roast decisions and results, never people (no jobs, money, family, health, appearance); every jab carries
a number; winners get a "but", losers get a silver lining; nobody is the main roast target more than 2 weeks running;
respect a per-manager `dont_mention` list from the lore file.
`facts_check`: every number that appears in any generated text must be traceable to the facts; report problems.

## 4. `/api/managers` and `/api/manager`

`/api/managers {league}` → `[{"pid","name","color","initials","logo","since","seasons","record":{w,l,t},
"win_pct","titles","playoffs","pf_per_game","luck","best_finish","last_team"}]`

`/api/manager {league, pid}` →
```json
{
  "pid": "pid", "name": "Dan", "color": "#hex", "initials": "DA", "logo": "", "since": 2015, "seasons": 12,
  "team_names": [{"season": 2025, "team": "..."}],
  "kpis": {"titles": 2, "playoffs": 7, "record": {"w": 98, "l": 60, "t": 1}, "win_pct": 0.62,
           "pf_per_game": 116.3, "luck": -3.4, "elo_peak": 1650.1, "elo_now": 1588.0, "allplay_pct": 0.58},
  "seasons_table": [{"season": 2025, "team": "...", "record": {...}, "pf": 1500.2, "pa": 1400.0,
                     "allplay_pct": 0.61, "luck": 0.8, "finish": 2, "playoffs": "Lost final"}],
  "finishes": [{"season": 2025, "rank": 2, "teams": 10, "champion": false, "last": false}],
  "trophies": [{"season": 2023, "name": "Champion"}],
  "rivals": {
    "nemesis": {"pid": "pid", "record": {...}, "text": "..."},
    "victim":  {"pid": "pid", "record": {...}, "text": "..."},
    "rival":   {"pid": "pid", "record": {...}, "text": "..."}
  },
  "h2h": [{"pid": "pid", "record": {...}, "pf": 1000.0, "pa": 980.0, "streak": "W2", "last": {"season": 2025, "week": 9}}],
  "records_held": [{"name": "Highest score ever", "value": "182.6", "season": 2023, "week": 7}],
  "signature_games": [{"season": 2023, "week": 7, "text": "...", "a": "pid", "b": "pid", "ap": 182.6, "bp": 90.1}],
  "elo_series": [{"season": 2015, "week": 1, "elo": 1508.3}],
  "badges": [{"id": "century_club", "name": "Century Club", "tier": "gold|silver|bronze", "text": "..."}],
  "award_tally": {"good": 30, "shame": 12, "by_award": {"top_dog": 9}},
  "bio": {"favorite_team": "", "philosophy": ""}
}
```
Nemesis = lowest win % vs an opponent with at least 5 meetings; victim = highest; rival = most meetings with the
closest series. Badges (examples): Century Club (a 150+ week), Heartbreaker (lost by < 1), Comeback Kid, Perfect Week
(won the all-play 100%), Iron Man (every season), Dynasty (back-to-back titles).

## 5. `/api/trophies`: Trophy Room and Record Book (M; R adds player records)

```json
{
  "champions": [{"season": 2025, "pid": "pid", "team": "...", "runner_up": "pid", "reg_season_champ": "pid",
                 "scoring_title": "pid", "sacko": "pid", "toilet_bowl": "pid"}],
  "titles_by_manager": [{"pid": "pid", "titles": 3, "seasons": [2016, 2019, 2025]}],
  "hall_of_fame":  [{"title": "...", "pid": "pid", "season": 2019, "text": "...", "kind": "season|game|career"}],
  "hall_of_shame": [{"title": "...", "pid": "pid", "season": 2018, "text": "...", "kind": "season|game|career"}],
  "record_book": [{"category": "Single game|Season|Career|Playoffs|Streaks|Players", "name": "Highest score",
                   "entries": [{"pid": "pid", "value": 182.6, "index": 151.2, "season": 2023, "week": 7, "text": "..."}]}],
  "playoff_history": {"appearances": [{"pid": "pid", "seasons": [2016, 2017]}], "droughts": [{"pid": "pid", "since": 2019}],
                      "seed_wins": [{"seed": 1, "titles": 3}], "brackets": [{"season": 2025, "games": []}]},
  "lore": {"trophy_name": "", "sacko_name": ""}
}
```
`index` is the era-adjusted value: the score ÷ that week's league average × 100. Top 10 per record, raw by default.

## 6. `/api/elo`

`{"series": {"pid": [{"season": 2015, "week": 1, "elo": 1508.3}]}, "current": [{"pid","elo","rank"}],
"peaks": [{"pid","elo","season","week"}], "upsets": [{"season","week","winner","loser","elo_gap","text"}],
"belt": {"holder": "pid", "reigns": [{"pid","from":{"season","week"},"to":{"season","week"},"defenses":int}],
"longest": {...}, "most_defenses": {...}}}`

## 7. Rosters (R): `/api/rosters/status` and `/api/rosters/download`

Rosters are optional and are downloaded once, then cached in `~/.yff/rosters_cache.json` (keyed by league key,
week and team key). Finished weeks are never requested again.
- `/api/rosters/status {league}` → `{"seasons": [{"season": 2025, "weeks_cached": 14, "weeks_total": 16}], "running": false,
  "done": 120, "total": 2000, "eta_seconds": 0, "last_error": null}`
- `/api/rosters/download {league, scope}` with `scope` = `"current"` (this season only) or `"all"` (every season;
  ask the user first in the UI because it is a large one-time download). It starts a background job that requests at most
  **1 request per second**, skips cached weeks, stops on repeated errors, and can be resumed. Returns the status object.
  The UI must say plainly that this is a one-time download that is saved and never repeated.

## 8. `/api/export/week`

Input `{league, season, week}`. Writes `exports/<season>-week-<NN>.json` (the full `/api/weekly` output plus
the underlying facts) and `exports/<season>-week-<NN>.md` (the recap as Markdown) next to the app. Returns
`{"json_path": "...", "md_path": "..."}`. These files are for the owner to share or to hand to Claude to write a
richer recap. Never include keys or tokens.

## 9. Lore file (optional, never in the repo)

`~/.yff/league_lore.json`:
```json
{"trophy_name": "The Legacy Cup", "sacko_name": "The Sacko",
 "managers": {"<pid>": {"display_name": "", "favorite_team": "", "philosophy": "", "dont_mention": ["..."]}},
 "hall_of_fame_manual": [], "hall_of_shame_manual": [], "commissioner_notes": {"2026-13": "..."}}
```
Endpoints read it when present; it is optional.
