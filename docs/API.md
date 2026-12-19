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

Numbers: points are floats rounded to 2 decimals; probabilities are floats in [0, 1] rounded to 3 decimals; records
are `{ "w": int, "l": int, "t": int }`.

Display rules (one rule for every generated text, and the `*_text` fields give the engine's own text so the UI
never has to round differently):
- **Rounding**: half-up from the number's decimal text (`Decimal(str(x))`, so 120.05 shows as 120.1), never Python's
  `round()`. Points show 1 decimal.
- **Close pairs**: when two scores would look the same at 1 decimal, or differ by less than 0.1, both scores and the
  margin show 2 decimals everywhere they appear (scoreboard, paragraphs, Game of the Week, award contexts and values,
  headline, lede).
- **Derived numbers** (margins, gaps to a projection, optimal minus actual, bench gaps, points short/clear, distance
  from the median) are computed from the rounded numbers shown next to them, so the arithmetic always checks out.
- **Signs**: a real minus sign (U+2212, "−28.2"), and "+38.1" where a sign matters.
- **Percentages** (playoff, bye, title and Plate odds, pregame win probability): a whole percent, half-up from the
  3-decimal probability. "<1%" for 0 < p < 0.5%, ">99%" for p ≥ 99.5% unless it is mathematically certain; "100%" (or
  "clinched") only when clinched, "0%" (or "eliminated") only when mathematically out; a finished season's 1/0 are
  certain. American odds appear in parentheses only between 1% and 99%, computed from the whole percent shown
  (half-up; even money is +100).

---

## 1. `/api/history` (exists; additions)

Input `{league, refresh?}`. Output as today plus these additions (all optional, `null` when unknown):

```json
{
  "seasons":  [{"season": "2025", "name": "...", "finished": true, "league_key": "461.l.200",
                "playoff_spots": 4, "playoff_start": 15, "reg_weeks": 14, "current_week": 16,
                "has_rosters": false, "plate": "pid"}],
  "people":   [{"id": "pid", "name": "Mike", "teams": [{"season": "2025", "team": "..."}], "latest_team": "...",
                "logo": "url-or-empty", "color": "#hex", "initials": "MI", "since": 2015, "seasons": 12}],
  "games":    [{"season": 2025, "week": 3, "type": "regular|playoffs|consolation",
                "a": "pid", "b": "pid", "ap": 120.4, "bp": 98.1, "at": "team name", "bt": "team name",
                "gotw": false, "ap_proj": 112.0, "bp_proj": 104.5, "a_wp": 0.61, "b_wp": 0.39}],
  "finishes": [{"season": "2025", "pid": "pid", "team": "...", "rank": 1, "finished": true}],
  "plate": {"name": "The Plate", "active": true, "holder": "pid", "holder_season": 2025, "decided": true, "since": 2015,
            "text": "A license plate cover that says \"I suck at Fantasy Football\". ..."},
  "belt": {"holder": "pid", "co_holder": null, "holder_season": 2025},
  "co_champions": {}
}
```

`seasons[].plate` is that season's Plate loser (section 10), null while its regular season is unfinished or before
the first Plate season. Top-level `plate` is the holder as of now. Top-level `belt` is the reigning champion, who holds
the Belt (section 15); the UI's belt glyph marks only this manager (and `co_holder`, the co-champion, after a split
title). `co_champions` = the split titles in effect, `{"2019": "<pid>"}` (section 16).

`color` is the manager's fixed identity color (one of 12). People are taken in order of first appearance and each
gets the lowest of the 12 slots not held by anyone whose seasons overlap theirs, so no two people in the same season
share a color and a replacement inherits the departed manager's slot; earlier people's colors never change as seasons
are added. Only a season with more than 12 people (or a departed manager who returns) can force a shared slot, and
then the slot whose holders overlap the fewest seasons is used. `initials` is a 1-2 letter monogram (unique where
possible).

## 2. `/api/insights`: one season's analytics (M; odds use M + settings)

Input `{league, season, week?}`. Without `week` everything is as of the season's latest week; with `week` the
records, all-play, luck, streaks, power, odds, Elo, the Belt and the Plate are as of the end of that week. Output:

```json
{
  "season": 2026, "finished": false, "weeks_played": 13, "current_week": 14, "reg_weeks": 14,
  "playoff_spots": 4, "byes": 0,
  "teams": [{
    "pid": "pid", "team": "Two-Point Tribe", "logo": "",
    "rank": 1, "record": {"w": 11, "l": 2, "t": 0}, "pf": 1522.9, "pa": 1271.4,
    "allplay": {"w": 98, "l": 32, "t": 0}, "xw": 9.8, "luck": 1.2,
    "stolen": 2, "gifted": 1.5, "opp_luck": -0.5,
    "lucky_wins": 1, "unlucky_losses": 0,
    "streak": "W3", "last5": ["W", "W", "L", "W", "W"],
    "pf_by_week": [118.2, 97.4, null],
    "power": {"rank": 2, "prev_rank": 4, "score": 0.71, "tier": 1, "blurb": "One sentence, 20 words or fewer."},
    "odds": {"playoff": 0.97, "bye": 0.41, "title": 0.28, "last": 0.0,
             "prev_playoff": 0.91, "clinched": false, "eliminated": false,
             "plate_clinched": false, "plate_safe": true,
             "seed_dist": [0.41, 0.30, 0.18, 0.08, 0.03],
             "text": {"playoff": "97%", "bye": "41%", "title": "28%", "last": "<1%"}},
    "elo": 1588.2, "plate_holder": false
  }],
  "plate": {"name": "The Plate", "active": true, "holder": "pid", "holder_season": 2025, "decided": false, "since": 2015, "text": "..."},
  "belt": {"holder": "pid", "holder_season": 2025, "decided": false},
  "purse": {"season": 2026, "buy_in": 100, "teams": 12, "pot": 1200, "payouts": [700, 400, 100], "results": null},
  "power_history": [{"week": 1, "ranks": {"pid": 3}}],
  "odds_history":  [{"week": 6, "playoff": {"pid": 0.55}}],
  "median_by_week": {"1": 104.2},
  "how": {"power": "plain-English formula", "odds": "plain-English model", "xw": "...", "luck": "...", "opp_luck": "..."}
}
```

`teams[].rank` is the **regular-season standing** as of that week (or the latest week): wins + ties/2, then points
for, the same order as the playoff seeding and the Plate. Finished seasons too: their `rank` is the final regular-season
standing, and `final_rank` (section 13) is the playoff finish (Yahoo's final rank). `teams` is sorted by `rank`.
`odds.text` is each probability as the UI should print it (the display rules above); The Weekly uses the same odds
for the same season and week, so its numbers always match this endpoint.

Formulas (show `how` in an info popover in the UI):
- **All-play / xW**: each week, xW += share of the other teams this team outscored (ties count half). Luck = wins + ties/2 − xW.
- **Lucky win**: a win while scoring below that week's median. **Unlucky loss**: a loss while scoring above it.
- **Power score**: 0.40 × season all-play % + 0.25 × all-play % over the last 3 weeks + 0.20 × points per game scaled 0–1 across the league + 0.15 × actual win %. Tiers: new tier when the gap to the next team's score is > 0.5 × the standard deviation of scores.
- **Last (`odds.last`)**: the chance of finishing last in the regular-season standings, i.e. of getting the Plate
  (section 10). 1/0 once the regular season is final. `plate_clinched` / `plate_safe` are on records alone (section 10).
- **Playoff odds**: 10,000 simulations of the remaining regular season and playoffs. Each weekly score ~ Normal(μ, σ), with μ = (n·team mean + k·league mean)/(n + k), k = 3, and σ = the league's pooled weekly standard deviation. Use Yahoo projections for the current week when present. Seed by record, then points for. Use the league's own playoff team count; byes when the bracket needs them. Use a fixed random seed per (season, week) so results are repeatable. For finished seasons, odds are 1/0 from what happened.
- **Elo**: start 1500, K = 20, expected E = 1/(1 + 10^((Rb − Ra)/400)); each new season pull ratings 30% back toward 1500. Playoff and consolation games count.
- **Belt**: the reigning champion's (section 15). `belt` is the holder as of that week; there is no per-team belt field and no weekly Belt.

## 3. `/api/weekly`: The Weekly recap (M; R, T, P add detail)

Input `{league, season, week, tone?}` where `tone` is `"roast"` (the default: the app calls it **Trash talk**, semi-mean
and harsh), `"friendly"` (**Light trash talk**), `"broadcast"`, `"hype"` or `"analyst"`. The id stays `"roast"` for
compatibility. `/api/export/week` uses the same default.

```json
{
  "season": 2026, "week": 13, "final": true, "has_rosters": false, "tone": "broadcast",
  "headline": "70 characters or fewer, sentence case", "headline_pattern": "top.3",
  "lede": "2-3 sentences.",
  "scoreboard": [{"a": "pid", "b": "pid", "ap": 127.4, "bp": 118.2, "margin": 9.2, "decimals": 1,
                  "ap_text": "127.4", "bp_text": "118.2", "margin_text": "9.2",
                  "type": "regular", "tags": ["GOTW", "UPSET", "NAIL-BITER", "BLOWOUT", "DOUBLE UP"]}],
  "gotw": {"a": "pid", "b": "pid", "ap": 127.4, "bp": 118.2, "decimals": 1, "text": "90-150 words",
           "series": {"a_wins": 9, "b_wins": 7, "ties": 0}},
  "matchups": [{"a": "pid", "b": "pid", "ap": 112.6, "bp": 98.4, "decimals": 1, "text": "45-130 words", "words": 96}],
  "awards": [{"id": "top_dog", "name": "Top Dog", "kind": "good|shame", "pid": "pid",
              "value": "148.6", "context": "25 words or fewer", "data": "M"}],
  "power": [{"pid": "pid", "rank": 1, "prev_rank": 3, "blurb": "20 words or fewer"}],
  "playoff_picture": {"clinched": ["pid"], "eliminated": ["pid"], "bubble": ["pid"],
                      "swings": [{"pid": "pid", "from": 0.48, "to": 0.31, "from_text": "48%", "to_text": "31%"}],
                      "text": "..."},
  "records_watch": [{"text": "...", "pid": "pid"}],
  "rivalry_notes": [{"a": "pid", "b": "pid", "text": "next week's matchup, series and streak"}],
  "on_this_day": {"season": 2019, "text": "..."},
  "transactions": [{"text": "...", "pid": "pid"}],
  "managers": [{"pid": "pid", "team": "...", "result": "W|L|T", "score": 148.6, "opp": "pid",
                "opp_score": 101.2, "decimals": 1, "paragraph": "60-110 words",
                "facts": [{"type": "allplay", "weight": 70, "text": "...", "numbers": [10, 1]}]}],
  "award_tally": [{"pid": "pid", "good": 4, "shame": 2}],
  "facts_check": {"ok": true, "problems": []},
  "plate_watch": {"teams": [{"pid": "pid", "odds": 0.54, "odds_text": "54%", "record": {"w": 4, "l": 9, "t": 0},
                             "games_back": 0}],
                  "text": "..."},
  "plate_ceremony": {"pid": "pid", "from": "pid", "text": "40-80 words"},
  "plate": {"name": "The Plate", "active": true, "holder": "pid", "holder_season": 2025, "decided": false, "since": 2015, "text": "..."},
  "purse": {"season": 2026, "buy_in": 100, "teams": 12, "pot": 1200, "payouts": [700, 400, 100], "results": null}
}
```

`plate_watch` and `plate_ceremony` are null outside the weeks described in section 10. `purse` is section 11.

Numbers follow the display rules at the top. `scoreboard[]` `decimals` is 2 for a close pair, else 1; `margin` is
computed from the two scores as shown (`margin_text` = `ap_text` − `bp_text` exactly). `awards[].value` is display
text with the same precision as the recap ("148.6", "0.04" in a close pair, "+38.1", "−28.2", "34%"); the context
uses the same numbers. Every score pair in every text puts the winner's score first ("Sam beat Dan 121.4-110.7",
"Dan was edged by Sam 121.4-110.7"). `managers[]` `decimals` is that manager's game's.

Awards (fixed set; only include an award when its data exists): Top Dog (highest score, M), Plate Material
(lowest, M; id `sacko_week`), Blowout of the Week (largest margin, M), Nail-Biter (smallest margin, M), Deserved Better (a loser
with the best all-play, M), Got Away With It (a winner with the worst all-play, M), Self-Inflicted Wound (the loser
whose optimal lineup would have won by the most, R), Benchwarmer of the Week (highest-scoring benched player, R).
Situational, only when triggered: Upset of the Week (lowest pre-game win probability that won, M + `a_wp`/`b_wp`),
Highest in a Loss, Lowest in a Win, Double Up (winner ≥ 2× loser), Beast of the Week (top starter, R), One-Man Show
(largest share of starter points from one player, R), Bench Outscored Starters (R), Most/Least Efficient Manager (R),
Overachiever/Underachiever (vs projection, P), Waiver Wizard (T + R).

Manager paragraphs: always the result, score, opponent and margin, plus the "why" (top performer with R; otherwise
the week's score rank). Then the 2-3 highest-weight facts (records/milestones 100, would-have-won optimal lineup 80,
all-play 70, playoff-odds swing ≥ 15 points or clinched/eliminated 60, streak ≥ 3 or snapped 50, head-to-head series
45, dud starter 40, waiver add 35, vs projection 30, draft boom/bust 25; the Plate: plate_clinched 90, plate_escape 85,
plate_odds 60, plate_holder 20, see section 10; purse 55, see section 11). End with a forward look: next opponent and
the series. 60-110 words. Variety: no fact type in more than 4 paragraphs a week; choose phrasing variants with a
random generator seeded by (season, week, pid) so re-runs are identical. Margin verb ladder: < 3 survived/squeaked
past; 3-10 edged; 10-25 handled; 25-50 rolled; 50+ demolished.
Tone rules: roast decisions and results, never people (no jobs, money, family, health, appearance); every number is
factual; winners get a "but", losers get a silver lining; nobody is the main roast target more than 2 weeks running;
respect a per-manager `dont_mention` list from the lore file (it covers jokes and running jokes too).

**Trash talk** (`tone: "roast"`, the default) and **Light trash talk** (`tone: "friendly"`): the same facts in a
group-chat voice, plus jokes from tracked pools. Both voices share the fact phrasings and the machinery; their joke
lines differ: `yff_harsh.py` for Trash talk (semi-mean and harsh: no cushioning, backhanded silver linings, winners
roasted for luck, weak opponents and bench points; it may question fantasy judgment, lineups, waiver moves, the draft,
the record and league history, and mock the roster as a fantasy team) and `yff_trash.py` for Light trash talk. Every
Trash talk paragraph has two jokes and every Light trash talk paragraph at least one: one about the result right after
it, one tied to a fact in the paragraph (bench points, a dud starter, a streak, the series, the Belt, the Plate, the
playoff odds, a missed projection, a playoff result) or the situation. Jokes appear in `managers[].facts` as
`{"type": "jab", "kind": "<pool>.<n>"}`. No joke repeats within a week, and the same joke never comes back for the same
manager within 4 weeks (each manager's candidates rotate through 5 disjoint blocks of each pool, seeded by pool and
manager). The voice also covers the headline (`headline_pattern` starts with `r-` for Trash talk, `f-` for Light trash
talk), the lede, the Game of the Week, award contexts, power blurbs (each voice has its own set; the other tones show
the plain blurbs `/api/insights` shows), the Plate watch and the Plate ceremony. Never anything about anyone's real
life, looks, job, family, health, money or intelligence outside fantasy, or protected traits; no slurs and no profanity
(the test suite checks a banned-word list against both voices). Neither voice falls back to another tone's wording.

Manager details from the lore file (section 12) feed it:
- **nickname**: used in place of the name in the result sentence on about 1 week in 3 (1 in 6 in the other tones),
  never two weeks running, at most once per paragraph.
- **favorite_team**: with rosters only, a fact (`type: "fav"`, weight 34) when a starter from that NFL team scored 15+
  ("loyalty paid off") or under 5 ("loyalty hurts"). Never anything that isn't in the week's data.
- **bits** (the owner's running jokes): both trash-talk tones only, at most one per paragraph (`type: "bit"`), on about 1 week in
  3 per manager and never in two of that manager's games in a row; consecutive uses rotate through the list. Woven in
  with a connector ("Classic Tony: starts a kicker on bye at least once a year."); the text is the owner's, verbatim
  (only a leading verb may lose its capital), and numbers in it never count toward the facts check.
- **dont_mention**: nothing written about that manager (fact, joke or bit) may contain these words.
`facts_check`: every number that appears in any generated text must be traceable to the facts; report problems.

Writing rules (the test suite checks them):
- **Narrative order**: the weights pick the facts; fixed slots place them: result → why (top performer, dud, bench,
  pickup, draft) → what it means (streak right after the result, then records, playoff results, the Belt, upsets,
  all-play and score context, series, standings, odds, the Plate, the purse, power, luck, career, Elo) → the "but" or
  silver lining → the forward look. Every sentence stands on its own (no "That's…"/"It…" pointing back), so a
  dropped fact never strands another.
- **No phrasing twice in one recap**: across paragraphs, the Game of the Week, the lede, the power blurbs and award
  contexts, no sentence repeats once names and numbers are masked. `managers[].facts[].slot` is each sentence's place
  in the narrative order (jokes sit right after the result or right after the fact they play off).
- **Forward look**: only next week's actual opponent ("Next up is Rob, and Dan is 9-6 against Rob all-time"), a
  first-round bye ("a first-round bye, then the semifinals"), a rematch, or the end of the season; never a game after
  the week that follows the recap. Series are phrased in full ("Tony has won 4 straight against Alex", "Tony is 3-8
  against Dan all-time"), never as a bare "(3-8)".
- **Superlatives are earned**: "the week's low", "had the rough afternoon", "bottoms out" only for the week's lowest
  score; the roast target rotates but never changes who holds a superlative.
- **Headline**: sentence case (first word capitalized, then only names, team names and the Plate's name),
  70 characters or fewer. Priority: the Plate decided (ceremony, or clinched earlier), the title decided,
  clinches/eliminations, league records, a big upset (the winner's pregame chance 25% or less), then the top score.
  An optional second clause after ";" adds the low score, a blowout (40+) or a nail-biter (< 2), about a different
  manager. Each story has several patterns rotated by week (`headline_pattern` =
  `<story>.<n>`), so no pattern is used in more than about 30% of a season's weeks.
- **Plate ceremony**: when the next-to-last team has the same record: "Mike also went 5-9 but escaped on points, by
  34.2" (the gap from the points for as shown). A Plate name that starts with "The" becomes "the Plate" mid-sentence
  and "Plate" after another article, never "the the Plate".

## 4. `/api/managers` and `/api/manager`

`/api/managers {league}` → `[{"pid","name","color","initials","logo","since","seasons","record":{w,l,t},
"win_pct","titles","playoffs","pf_per_game","luck","best_finish","last_team","plates","opp_luck","stolen","gifted"}]`

`/api/manager {league, pid}` →
```json
{
  "pid": "pid", "name": "Dan", "color": "#hex", "initials": "DA", "logo": "", "since": 2015, "seasons": 12,
  "team_names": [{"season": 2025, "team": "..."}],
  "kpis": {"titles": 2, "playoffs": 7, "record": {"w": 98, "l": 60, "t": 1}, "win_pct": 0.62,
           "pf_per_game": 116.3, "luck": -3.4, "opp_luck": -2.5, "stolen": 11, "gifted": 8.5, "elo_peak": 1650.1, "elo_now": 1588.0, "allplay_pct": 0.58,
           "plates": 1},
  "plates": [2019], "plate_close_calls": [2022],
  "belt_years": [{"title": 2025, "through": null}], "belt_holder": true,
  "seasons_table": [{"season": 2025, "team": "...", "record": {...}, "pf": 1500.2, "pa": 1400.0,
                     "allplay_pct": 0.61, "luck": 0.8, "stolen": 1, "gifted": 1, "opp_luck": 0, "finish": 2, "playoffs": "Lost final"}],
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
Nemesis = lowest win % vs an opponent with at least 5 meetings; victim = highest; rival = among the other opponents
(not the nemesis or the victim) with at least max(5, 0.6 × the most meetings with anyone), the closest series
(smallest |wins − losses| per meeting); if nobody qualifies, the closest series among the rest. Badges (examples): Century Club (a 150+ week), Heartbreaker (lost by < 1), Comeback Kid, Perfect Week
(won the all-play 100%), Iron Man (every season), Dynasty (back-to-back titles), Plate-free (5+ seasons, never got the
Plate), Escape Artist (last going into the final regular-season week, then escaped). `finishes[].last` = got the
Plate that season.

## 5. `/api/trophies`: Hall of Champions and Record Book (M; R adds player records)

```json
{
  "champions": [{"season": 2025, "pid": "pid", "co_champion": null, "team": "...", "runner_up": "pid", "reg_season_champ": "pid",
                 "scoring_title": "pid", "sacko": "pid", "toilet_bowl": "pid"}],
  "titles_by_manager": [{"pid": "pid", "titles": 3, "seasons": [2016, 2019, 2025]}],
  "hall_of_fame":  [{"title": "...", "pid": "pid", "season": 2019, "text": "...", "kind": "season|game|career",
                     "also": [{"pid": "pid", "season": 2021}]}],
  "hall_of_shame": [{"title": "...", "pid": "pid", "season": 2018, "text": "...", "kind": "season|game|career",
                     "also": []}],
  "record_book": [{"category": "Single game|Season|Career|Playoffs|Streaks|Players", "name": "Highest score",
                   "entries": [{"pid": "pid", "value": 182.6, "index": 151.2, "season": 2023, "week": 7, "text": "..."}]}],
  "playoff_history": {"appearances": [{"pid": "pid", "seasons": [2016, 2017]}], "droughts": [{"pid": "pid", "since": 2019}],
                      "seed_wins": [{"seed": 1, "titles": 3}], "brackets": [{"season": 2025, "games": []}]},
  "plate": {"name": "The Plate", "active": true, "text": "...", "since": 2015, "holder": "pid", "holder_season": 2025, "decided": true,
            "history": [{"season": 2025, "pid": "pid", "team": "...", "record": {"w": 4, "l": 10, "t": 0}, "pf": 1163.6,
                         "from": "pid", "behind": {"pid": "pid", "games": 2, "points": 151.7}, "clinched_week": 13}],
            "counts": [{"pid": "pid", "plates": 3, "seasons": [2016, 2018, 2019]}],
            "repeats": [{"pid": "pid", "seasons": [2018, 2019]}],
            "close_calls": [{"pid": "pid", "season": 2024, "games": 1, "points": -116.0, "text": "..."}],
            "never": ["pid"]},
  "belt": {"holder": "pid", "holder_season": 2025, "decided": true, "how": "...",
           "history": [{"season": 2025, "pid": "pid", "team": "...", "from": "pid", "record": {"w": 9, "l": 5, "t": 0}, "seed": 1}]},
  "lore": {"trophy_name": "", "sacko_name": "The Plate"}
}
```
`index` is the era-adjusted value: the score ÷ that week's league average × 100. Top 10 per record, raw by default.
`champions[].co_champion` is the second champion of a split title (section 16), else null; `titles_by_manager` counts
it as a title for both. `champions[].sacko` is that season's Plate loser (section 10; null before the Plate started); `toilet_bowl` keeps
its key, and its display name everywhere a name is generated (trophy names, manager honors, text) is
"Consolation bracket winner". Hall of Fame / Shame: at most one plaque per title, the most notable instance (e.g. the
longest or most recent back-to-back run, the highest-seeded Cinderella); the others are listed in `also`
(`[]` when there are none, and on manual plaques), and the text ends "One of N in league history." `lore.trophy_name` is "" unless the owner sets one (there is no physical trophy; the UI says "Champion").
There is no money anywhere in this endpoint (section 11).

## 6. `/api/elo`

`{"series": {"pid": [{"season": 2015, "week": 1, "elo": 1508.3}]}, "current": [{"pid","elo","rank"}],
"peaks": [{"pid","elo","season","week"}], "upsets": [{"season","week","winner","loser","elo_gap","text"}]}` (Elo only; the page is "Elo ratings". The weekly lineal Belt is gone; see section 15.)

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

`~/.yff/league_lore.json` (demo mode uses its own `~/.yff/demo_league_lore.json`; the two never mix). The owner edits
the Plate and purse parts from the app (section 12), never by hand:
```json
{"trophy_name": "The Legacy Cup", "sacko_name": "The Plate",
 "managers": {"<pid>": {"display_name": "", "favorite_team": "", "philosophy": "", "dont_mention": ["..."]}},
 "hall_of_fame_manual": [], "hall_of_shame_manual": [], "commissioner_notes": {"2026-13": "..."},
 "plate": {"since": 2019, "text": "...", "overrides": {"2019": "<pid>"}},
 "money": {"seasons": {"2026": {"buy_in": 100, "payouts": [700, 400, 100]}}},
 "co_champions": {"2019": "<pid>"}}
```
Endpoints read it when present; it is optional.

## 10. The Plate

The league's losing punishment: last place at the end of the regular season gets "the Plate", a license plate
cover that says "I suck at Fantasy Football". It stays on their car for a year, then goes to the next season's loser.

- **Loser** of a season = last place in the **regular-season** standings once the regular season is final (every game
  through `reg_weeks` = `playoff_start - 1`). Order: wins + ties/2, then points for (lower PF ranks lower). Playoff,
  consolation and toilet-bowl games never matter, and it is not Yahoo's final rank.
- **Holder**: during season S, until S's regular season is final, the holder is S-1's loser (`decided: false`). Once
  S's regular season is final, it is S's loser (`decided: true`).
- **Name** = lore `sacko_name`, default "The Plate". The word "Sacko" never appears in user-facing text.
- **Lore** (optional): `"plate": {"since": 2019, "text": "...", "overrides": {"2019": "<pid>"}}`. `since` = first
  Plate season (default: first season in the history). It is league data and is never hard-coded. Before `since`
  there is no Plate: every `plate` object has `"active": false`, `holder` is null, `plate_watch`/`plate_ceremony` are
  null and `seasons[].plate`/`champions[].sacko` are null. The first Plate season's history entry has `from: null`.
  `overrides` = a manual loser for a season when the league ruled differently.
- `plate_clinched` (records alone): every other team's current wins + ties/2 is greater than this team's maximum
  possible. `plate_safe`: at least one other team's maximum possible is lower than this team's current total. Once the
  regular season is final it is decided: the loser is clinched and everyone else is safe.
- `/api/weekly` `plate_watch`: the bottom 3-4 teams by Plate odds (`odds` = chance of finishing last), from 4 weeks
  before the end of the regular season (or earlier once anyone's odds reach 50%) until it is decided (clinched by
  someone, or the regular season is final). `games_back` = wins + ties/2 above the team currently in last place
  (0 = in last place). The percentages follow the display rules: ">99%" unless it is mathematically certain.
- `/api/weekly` `plate_ceremony`: only in the recap of the final regular-season week once it is final; it has its own
  phrasing for a repeat (same manager two years running, `repeat: true`) and for the first Plate year (`first: true`).
- Fact types in manager paragraphs: `plate_clinched` 90 (clinched or decided that week), `plate_escape` 85 (last going
  into the final regular-season week and escaped), `plate_odds` 60 (a swing of 15+ points, or odds of 50%+),
  `plate_holder` 20 (the current holder's paragraph, at most twice a season: the first two losses).
- `/api/trophies` `plate.history[]`: `from` = the previous holder who hands it over; `behind` = the gap to the
  next-to-last team (`games` in wins + ties/2, `points` = their PF minus the loser's); `clinched_week` = the first week
  it was certain on records alone (null when decided on the final week or on points). `close_calls` = next-to-last
  finishes within 1 game or 25 points of the loser. `never` = managers with 3+ Plate seasons who never got it.

Shapes added for the Plate, by endpoint (the test suite checks these):
```json
{"/api/history": {"seasons": [{"plate": "pid"}],
                  "plate": {"name": "The Plate", "active": true, "holder": "pid", "holder_season": 2025, "decided": true, "since": 2015, "text": ""}},
 "/api/insights": {"teams": [{"plate_holder": false, "odds": {"last": 0.1, "plate_clinched": false, "plate_safe": true}}],
                   "plate": {"name": "", "active": true, "holder": "pid", "holder_season": 2025, "decided": false, "since": 2015, "text": ""},
                   "purse": {"season": 2026, "buy_in": 100, "teams": 12, "pot": 1200, "payouts": [700], "results": null}},
 "/api/weekly": {"plate_watch": {"teams": [{"pid": "pid", "odds": 0.5, "odds_text": "50%", "record": {"w": 0, "l": 0, "t": 0}, "games_back": 0}], "text": ""},
                 "plate_ceremony": {"pid": "pid", "from": "pid", "text": ""},
                 "purse": {"season": 2026, "buy_in": 100, "teams": 12, "pot": 1200, "payouts": [700], "results": null}},
 "/api/trophies": {"plate": {"name": "", "active": true, "text": "", "since": 2015, "holder": "pid", "holder_season": 2025, "decided": true,
                             "history": [{"season": 2025, "pid": "pid", "team": "", "record": {"w": 0, "l": 0, "t": 0}, "pf": 0.0,
                                          "from": "pid", "behind": {"pid": "pid", "games": 0, "points": 0.0}, "clinched_week": 13}],
                             "counts": [{"pid": "pid", "plates": 1, "seasons": [2019]}], "repeats": [{"pid": "pid", "seasons": [2018, 2019]}],
                             "close_calls": [{"pid": "pid", "season": 2019, "games": 0, "points": 0.0, "text": ""}], "never": ["pid"]}},
 "/api/manager": {"plates": [2019], "plate_close_calls": [2022], "kpis": {"plates": 1}},
 "/api/managers": [{"plates": 1}]}
```

## 11. This season's purse (money, current season only)

Yahoo has no money data; it comes from the lore file. The league isn't about winning money, so money only ever
appears for the **current season** (the latest season in the history): there are no career, all-time or past-season
money numbers anywhere (no money in `/api/trophies`, `/api/manager`, `/api/managers`, records, badges or any recap of
a past season).

- Lore: `"money": {"seasons": {"2026": {"buy_in": 100, "payouts": [700, 400, 100]}}}`; `payouts` by final place (1st,
  2nd, 3rd, ...), at most 12. Final place = Yahoo's final standings rank (the playoff result), not the regular-season
  order and not the Plate rule.
- `/api/insights` and `/api/weekly` `purse`: `{"season", "buy_in", "teams", "pot" (= buy_in x teams), "payouts",
  "results": [{"place", "pid", "amount"}] | null}`. Null unless the requested season is the current season and its
  money is entered. `results` fills in once the current season is finished.
- The Weekly: fact `purse` (weight 55) only in the current season's playoff weeks, for teams still alive ("still alive
  for the $700 first prize"; before the title game, what first and second pay). The current season's championship-week
  recap says who won what (a lede sentence plus a `purse` fact for each paid place). Amounts pass the facts check.

## 12. `/api/lore` and `/api/lore/save`

So the owner never edits JSON by hand.
- `/api/lore {league}` → the effective lore with defaults filled in: `sacko_name` ("The Plate"), `trophy_name` (""),
  `plate` {`since` (default: first season), `text`, `overrides`}, `money` {`seasons`}, `co_champions` ({}), plus any other keys in the file,
  and `seasons` (the league's seasons), `teams_by_season` ({"2026": 12}) and `current_season` (the form only edits that
  season's money).
- `/api/lore/save {league, patch}` → merges only `sacko_name`, `trophy_name`, `plate` (`since`, `text`, `overrides`),
  `money` (`seasons`), `co_champions` and `managers`, then returns the same answer as `/api/lore`. `null` removes a value (back to its default);
  `overrides`, `money.seasons` and `co_champions` merge per season (`{"2026": null}` removes that season). Every other key in the file
  is kept unchanged. Strict checks, each rejected with a plain-English 400: unknown keys; `since` must be one of the
  league's seasons (an integer) or null; season keys are 4-digit years; override managers must exist; amounts are
  numbers 0-100,000 with at most 2 decimals; at most 12 payouts; names at most 60 characters, texts at most 300.
- `managers` (per manager id, merged per manager; any other key stored for a manager, like `display_name`, is kept):
  `{"<pid>": {"nickname": "", "favorite_team": "", "bits": ["running jokes, one short line each"], "dont_mention": []}}`.
  Checks: the manager must exist; `nickname` at most 30 characters; `favorite_team` an NFL team name, nickname, city or
  abbreviation ("Dolphins", "Miami Dolphins", "MIA"), at most 30 characters; `bits` at most 8 lines of at most 140
  characters; `dont_mention` at most 8 lines of at most 60. Control characters are stripped and blank lines dropped.
  `""` or `[]` clears a field; `"<pid>": null` clears all four fields for that manager. The front end escapes the text
  on display. Saved in the lore file on this PC only, never in the repo.
  The write is atomic (temp file, then replace); a lore file that can't be read is never overwritten. Cached
  analytics that depend on the lore are rebuilt on the next request. X-Token is required as for every POST.

Lore shape (the test suite checks it):
```json
{"/api/lore": {"sacko_name": "The Plate", "trophy_name": "", "plate": {"since": 2019, "text": "", "overrides": {}},
               "money": {"seasons": {}}, "seasons": [2015], "teams_by_season": {"1": 12}, "current_season": 2026}}
```

## 13. Extra fields the engine returns (additive)

Nothing above is renamed or removed; these extra fields are also returned and may be used:
- `/api/history`: `seasons[]` `start_week`, `end_week`, `num_teams`, `roster_positions` ([{position, count}]),
  `schema` (cache schema: 1 = cached before 1.4.0, 2 = full), `roster_weeks`; `people[].teams[].team_key`;
  `finishes[]` `team_key`, `seed` (Yahoo's playoff seed when given); top-level `upcoming` (this season's games not final
  yet, same shape as `games` plus `status`; `ap`/`bp` are live points).
- `/api/insights`: `teams[].odds.text`; `playoff_start`, `as_of_week`; `teams[]` `name`, `color`, `initials`, `seed`, `final_rank`,
  `playoff_result` ("Champion", "Lost final", "Missed playoffs", ...); `odds_history[].title`; `how.elo`, `how.belt`,
  `how.plate`.
- `/api/weekly`: `headline_pattern`; `scoreboard[]` `decimals`, `ap_text`, `bp_text`, `margin_text`; `gotw.decimals`;
  `managers[].decimals`; `playoff_picture.swings[]` `from_text`, `to_text`; `plate_watch.teams[].odds_text`;
  `scoreboard[]` `text` (one-sentence matchup report), `winner`, `at`, `bt`, `ap_proj`, `bp_proj`,
  `a_wp`, `b_wp`; `gotw` `words`, `yahoo_flag`; `awards[].player`; `power[]` `tier`, `score`; `managers[]` `name`,
  `words`, `facts[]` `kind`, `used`; `playoff_picture.alive` (playoff weeks); `roast_target`, `commissioner_note`,
  `data` ({M, R, T, P, D} availability). A week that isn't final returns a preview (`final: false`, no awards).
- `/api/manager`: `h2h[]` `meetings`, `win_pct`, `playoff_record`; `kpis` `reg_record`, `playoff_record`;
  `seasons_table[]` `seed`, `xw`, `finished`; `trophies[]` `id`, `label`, `kind`; `finishes[].plate`.
- `/api/managers`: `active`, `elo`.
- `/api/trophies`: `record_book[].entries_adjusted` (top 10 by era-adjusted index, where it applies);
  `playoff_history` `records` (playoff W-L per manager), `droughts[]` `seasons`, `never`; `brackets[]`
  `playoff_spots`, `byes`, `seeds`, `games[]` (`week`, `round`, `type`, `a`, `b`, `ap`, `bp`, `a_seed`, `b_seed`,
  `winner`, `label`); `hall_of_*[].manual` for plaques from the lore file.
- `/api/elo`: `how`.
- `/api/rosters/status`: `seasons[].missing_requests`, `stopped`, `scope`, `requests_needed` ({current, all}),
  `seconds_per_request`, `note`. Rosters also save each season's draft results and transactions once (one request each).
- `/api/export/week`: the JSON file adds `facts` ({league, managers, names}) and `exported_by`.
- Every `plate` object also has `active`; `/api/trophies` `plate.history[].override`; `/api/weekly` `plate_ceremony`
  `season`, `repeat`, `first`, `name`; `plate_watch.teams[].pf`, `plate_watch.as_of_week`; `/api/lore` `path_note`.

## 14. `/api/connection`: is Yahoo answering? (1.5.0)

Input `{refresh?: bool}`. Says whether Yahoo answers with the saved keys, for the status button in the top bar.
It works in demo mode too (it always uses the real keys, never the demo league).

```json
{"state": "waiting", "http_status": 403, "yahoo_message": "This application is not authorized to perform this action",
 "leagues": null, "checked_at": 1797450000, "app_key": "…Q7xZ", "demo": true, "cached": false}
```

| `state` | Meaning |
|---|---|
| `connected` | Yahoo answered. `leagues` = how many leagues Yahoo lists for you (when known). |
| `waiting` | Yahoo said 403 "not authorized": signed in, but Yahoo hasn't turned on Fantasy Sports access yet. |
| `signed_out` | No Client ID or no sign-in saved. Yahoo isn't asked. |
| `expired` | Yahoo rejected the saved sign-in (401, or the token refresh failed): re-connect. |
| `busy` | Yahoo is rate-limiting (999 or 429). |
| `down` | Yahoo answered with a 5xx error. |
| `offline` | Yahoo couldn't be reached (no network, DNS, timeout). `yahoo_message` holds the error. |
| `error` | Anything else. |

Yahoo traffic: the server learns the state from every real Yahoo request the app makes (any 401, 403, 429, 999,
5xx or network failure, and any success; a 400 or 404 for one page doesn't count). `/api/connection` asks Yahoo
itself (one request: the league list) only when nothing was learned in the last 10 minutes, or when `refresh` is
true and the last answer is more than 10 seconds old. `app_key` is only the last 4 characters of the Client ID;
the status never contains keys or tokens.

## 15. The Belt: the reigning champion's

"The Belt" belongs to the reigning champion. It works like the Plate in reverse: the champion of season S (final rank
1, or the winner of the final before Yahoo marks the season finished) holds it from the week the title is decided until
next season's champion is decided, then hands it over. During season S+1, before its final, the holder is S's champion.
The lineage starts at the league's first season (no `since` setting). There is no weekly lineal Belt anywhere (it was
removed): no weekly belt facts, jokes, awards, "defense No. N" lines, insights team fields, Elo-page section, badges or
records.

- `/api/history` `belt` {holder, holder_season}; `/api/insights` `belt` {holder, holder_season, decided} as of the week;
  `/api/trophies` `belt` {holder, holder_season, decided, how, history newest first: season, pid, team, from (the previous
  champion, null for the first), record (regular season), seed, co_pid and from_co (split titles, section 16)}; `/api/manager` `belt_years` [{title, through}] (the
  Belt from that title until the next champion: `through` = the season it was handed over in, null while held) and
  `belt_holder`.
- `/api/weekly` `belt_ceremony` {pid, from, text, season}: only in the recap of the week the title is decided, 40-80
  words, written in each tone (Trash talk needles both the new holder and the old one). Null in every other week.
- Belt facts in manager paragraphs (`type: "belt"`): the holder only. `holder` (the reigning champion's one-liner) once
  a season, in the season's first week; in the playoffs, once per playoff run, at the holder's first postseason game:
  `defend` (won a playoff game), `fall` (lost one) or `missed` (consolation bracket). The title game itself is the
  ceremony. No other Belt mentions.
- UI: the belt glyph marks only the reigning champion (tooltip "Reigning champion: holds the Belt (2025 title)"),
  replacing the old champion "1" badge; the Hall of Champions shows the Belt lineage as handoffs, newest first, with
  back-to-back holders and the longest hold; the manager profile's Honors grid shows Belt years.

## 16. Split championships (`co_champions`, 1.9.x)

A league can split a title. The lore key `"co_champions": {"2019": "<pid>"}` adds a second champion for that season,
alongside Yahoo's final-rank-1 team, which stays the champion too. Runner-up stays as Yahoo has it.
- Set and cleared from League details ("Split championship": a season select with finished seasons only plus "None",
  and that season's other managers) through `/api/lore/save {patch: {"co_champions": {"2019": "<pid>"}}}`; `null`
  removes a season; it merges per season like `money.seasons`. Checks, each a plain-English 400: the key is a 4-digit
  year of a finished season; the manager had a team that season; the manager isn't already that season's champion.
  An entry that stops being valid (say, the season's champion changes) is ignored, never shown.
- Both are champions everywhere: `/api/trophies` `champions[].co_champion` and `titles_by_manager`; `/api/managers`
  and `/api/manager` `kpis.titles`; `/api/manager` `finishes[].champion` (true for both) plus `finishes[].co_champion`
  (true for the second champion), `trophies[]` gets `{"name": "Co-champion", "id": "champion", "label": "Co-champion",
  "kind": "good", "split": true}`; badges and records that count titles ("Most titles", Dynasty); playoff history.
- The Belt is shared: the season's `belt.history` entry has `co_pid` (the co-champion, else absent or null) and the next
  entry has `from_co`; `belt` as of a week has `co_holder`; both managers get the champion glyph while they hold it, both
  get `belt_years` and `belt_holder`, and both hand it to the next champion. `/api/weekly` `belt_ceremony` adds `co_pid`
  and `from_co`, and its text names both.
- The Weekly: in the championship week the recap's headline says the title was split ("Chris and Jeff split the 2023
  title"), the champion's paragraph gets a `champion_split` fact and the co-champion's a `co_champion` fact (instead of
  champion and runner-up), and the Belt one-liner the next season goes to both holders.
- The Plate is unaffected.
