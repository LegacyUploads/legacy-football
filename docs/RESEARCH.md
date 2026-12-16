# Legacy Football: features, layout and weekly write-ups (research report)

**Summary**
- **The four biggest gaps** compared with what leagues rave about:
  1. A weekly recap with awards.
  2. Manager profile pages.
  3. A Home page that tells this week's story.
  4. Luck, power and playoff-odds layers on the standings.
  
  The evidence for all four is strong, and most of them need only matchup scores.
- **Download weekly rosters early.** Pull them for every season with slot (starter or bench), eligible positions and player weekly points. That data unlocks the funniest awards (bench blunders, players of the week) plus draft and trade grading.
- **Yahoo's API returns several extras for free:** a matchup-of-the-week flag, matchup grades, a recap URL, win probability, draft grade, logos, avatars and `team_paid`. Details are in 1.0.

---

## 1) Top 12 features

### 1.0 Data notes (read first)

**Data tags used throughout:**
- **M** = matchup scores, standings and final ranks
- **R** = weekly rosters with slot, eligible positions and player weekly points
- **D** = draft results
- **T** = transactions
- **P** = projections
- **S** = league settings

**Yahoo fields worth using.** The names below are attribute names from the yfpy models. Check which old seasons actually return them, and hide a UI element when a season doesn't.
- Matchup: `is_matchup_of_the_week`, `matchup_grades`, `matchup_recap_url`, `matchup_recap_title`, `is_playoffs`, `is_consolation`, `is_tied`, `winner_team_key`
- Team: `win_probability`, `team_projected_points`, `draft_grade`, `draft_recap_url`, `team_logos`, `user_profile_image`, `clinched_playoffs`, `playoff_seed`, `streak_type`, `streak_length`, `number_of_moves`, `number_of_trades`, `faab_balance`, `previous_season_team_rank`, `team_paid`

**Call budget for R.** The worst case is seasons × teams × weeks, about 10 × 12 × 17 ≈ 2,000 roster requests. Do it once, throttled and cached; after that it's about 12 calls a week. Per-league-week batching may be possible, but verify it first.

**Identity edge cases.** Keep a manual alias map for a manager who switched Yahoo accounts, and for co-managers. Keep a display-name map too, since Yahoo can return hidden or odd nicknames.

**Effort scale:** S is about 1 day or less, M is 2–5 days, L is 1–2+ weeks.

### 1.1 Ranked table

| # | Feature | Why it ranks here | Data | Effort |
|---|---|---|---|---|
| 1 | **The Weekly**: auto recap, awards and a paragraph per manager | Every platform and bot ships a weekly awards post, and it's the most-praised feature in user quotes | M (+R, T, P for some awards) | M |
| 2 | **Manager profile pages** (career hub) | "History by account" is the app's core promise, and every history product centers on franchise pages | M, D, T (+R) | M |
| 3 | **Power rankings** with movement, tiers and a bump chart | Cheap weekly debate fuel | M | S |
| 4 | **Luck Lab**: expected wins and a luck index | The top "stats site" metric; all-play is already computed | M | S |
| 5 | **Playoff and title odds** (Monte Carlo), playoff picture, "what-if" picks | Keeps the middle of the league invested | M + S | M |
| 6 | **Lineup IQ**: optimal lineup, bench points, self-inflicted losses | Powers the funniest awards | R + S | M |
| 7 | **Trophy Room**, Hall of Fame/Shame, era-adjusted Record Book 2.0 | Lore for a 10+ year league | M (+R, manual) | S–M |
| 8 | **Season "Wrapped"** per manager (cards plus a stream slideshow) | High delight at season's end | All (M minimum) | M |
| 9 | **Draft report cards**: retro grades, steals and busts, tendencies | Settles the yearly arguments | D + R | M |
| 10 | **Playoff history hub**, including the toilet bowl | Droughts, brackets, the Sacko | M | M |
| 11 | **Transactions ledger**: trade winners and losers, waiver MVP | Settles trade arguments | T + R | M–L |
| 12 | **League Elo** and **"The Belt"** (a lineal title) | Matchup-only, cheap, great on stream | M | S |

### 1.2 Feature details

**#1 The Weekly: auto recap and awards hub (M)**
- **What it is.** A page per week, archived by season and week, generated once the week is final. It contains:
  - a headline and lede
  - Game of the Week
  - matchup reports
  - 8 fixed awards plus situational ones
  - power-ranking movement
  - the playoff picture
  - records watch
  - rivalry notes
  - "on this day"
  - one paragraph per manager
  
  It also renders as a stream slide deck. The full structure is in section 3.
- **Why leagues like it:**
  - Sleeper posts "Weekly Reports with Awards" in league chat every week, for "bragging rights" or "shaming" ([Sleeper](https://support.sleeper.com/en/articles/3204499-league-history-and-weekly-reports)).
  - Yahoo auto-posts Weekly League Recaps every Tuesday. They cover top performers by position, biggest letdowns and "most forgotten" bench players ([Yahoo/AOL](https://www.aol.com/sports/relive-fantasy-action-weekly-league-125545010.html)).
  - The popular ESPN chat bot posts 10 "trophies" every Tuesday ([dtcarls bot](https://raw.githubusercontent.com/dtcarls/fantasy_football_chat_bot/master/README.md)).
  - ffwrapped claims 92,000+ leagues and 300,000+ reports. An r/FFCommish user quoted on its homepage wrote "The week write up is perfection" ([ffwrapped](https://ffwrapped.com)).
  - League Rewind reviewers say leaguemates keep asking when the weekly recap arrives ([App Store](https://apps.apple.com/app/id6499177011)).
  - One commissioner reports that after starting a newsletter, chat activity went up and trades roughly doubled ([Delt Dynasty](https://deltdynastynewsletter.substack.com/p/writing-a-dynasty-fantasy-football)).
- **Data:** M covers scores, awards, standings and head-to-head history. R covers player and bench awards. T covers waiver awards. P covers over/underachiever awards.

**#2 Manager profile pages (M)**
- **What it is.** One page per manager, keyed by Yahoo account (GUID), carrying across team-name changes. It includes:
  - a hero header
  - a KPI row: titles, playoff appearances, career W-L and win %, career PF/G, career luck, all-time rank
  - a trophy cabinet
  - a season-by-season table: team name that year, record, PF, all-play, finish, playoff result
  - a career-finish chart
  - rivalries:
    - **Nemesis**: lowest win % against an opponent, minimum 5 meetings
    - **Favorite victim**: highest win % against an opponent
    - **Rival**: most meetings with the closest series
  - records held, signature games, draft tendencies, trade partners and badges
- **Why leagues like it:**
  - League Legacy rebuilt "Franchises" around full history, "achievements unlocked", "records owned" and custom franchise colors ([League Legacy v5](https://buildingthelegacy.substack.com/p/league-legacy-v5)).
  - ffwrapped's league site has Manager Profiles with a trophy cabinet, rivalry highlights and a season table ([example](https://ffwrapped.com/league-home-example)).
  - The open-source Sleeper league-page template has manager bios: start year, favorite NFL team, rival, philosophy, a 1–10 trading scale ([leagueInfo.js](https://raw.githubusercontent.com/nmelhado/league-page/master/src/lib/utils/leagueInfo.js)).
  - A friends-league site's profiles list career record, best XI, scoring profile, power-ranking history, streaks, belt history, opponent records and signature games ([draft-fpl](https://draft-fpl.pages.dev/data/analysis/manager-profiles/league_report.md)).
- **Data:** M, D, T, with R for an all-time "best lineup". An optional manual bios JSON adds flavor.

**#3 Power rankings, movement, tiers and bump chart (S)**
- **What it is.** A weekly rank that differs from the standings, with ▲/▼ movement, tier bands, a one-line blurb per team, and a bump chart of rank by week.
- **Suggested formula** (transparent, so it can be debated):
  - 40% season all-play win %
  - 25% last-3-weeks all-play win %
  - 20% points-per-game (scaled 0–1)
  - 15% actual win %
  
  Show the formula in an "ⓘ" popover. An alternative is the bot formula: 80% two-step dominance, 15% average points, 5% average margin of victory ([dtcarls](https://raw.githubusercontent.com/dtcarls/fantasy_football_chat_bot/master/README.md)).
- **Tiers:** start a new tier when the gap to the next team is more than 0.5 × the standard deviation of the scores. A fancier option is a kernel density estimate ([rynecarbone](https://rynecarbone.github.io/ff/2017/example/about)).
- **Why leagues like it:**
  - Rankings "tell the story of a season better than final standings" and give managers "another dataset to debate" ([Yahoo commissioner tips](https://sports.yahoo.com/tips-improving-fantasy-league-team-power-rankings-recaps-005105775.html?src%3Drss)).
  - The Slamingo Cup recaps show All-Play and Optimal Coach % with ±movement ([Slamingo Cup](https://hkyplyr.github.io/slamingo-cup/recaps/week-5-recap.html)).
  - The bot posts rankings with playoff odds and movement.
- **Data:** M.

**#4 Luck Lab: expected wins and luck index (S)**
- **What it is:**
  - **Expected wins (xW):** for each week, the share of opponents a team outscored; sum across weeks.
  - **Luck** = actual wins − xW.
  - **Lucky win:** a win while scoring below the weekly median. **Unlucky loss:** a loss while scoring above it.
  - **Schedule luck:** the sum of (opponent score − weekly league average).
  - Season and career tables, an "unluckiest seasons ever" list, and xW and Luck ± columns in the standings.
- **Why leagues like it:**
  - Luck as the gap between actual and all-play results ([Tony ElHabr](https://tonyelhabr.rbind.io/posts/fantasy-football-performance/)).
  - Expected wins, where each week's contribution is capped ([csun.io](https://www.csun.io/2024/02/09/expected-wins-fantasy.html)).
  - Schedule luck plus lucky wins and unlucky losses, colored blue for lucky and red for unlucky ([WTStats](https://dylangamachefl.github.io/WTStats/deep-dives/dd3-luck-factor)).
  - Luckiest and unluckiest schedule tables in a 2005–2022 league history report ([jarickg](https://jarickg.com/misc_charts/ff-report.html)).
  - Lucky and Unlucky trophies (dtcarls).
  - Team Luck and Smart Wins stats ([Leeger](https://raw.githubusercontent.com/joeyagreco/leeger/main/doc/stats.md)).
  - A "Most snakebitten season" card (ffwrapped).
  - The r/FFCommish site wish list names a luck index explicitly ([thread](https://lr.eu.psf.lt/r/FFCommish/comments/1f9xkb4/fun_things_to_add_into_fantasy_football)).
- **Data:** M only. Reuse the existing schedule-swap all-play code.

**#5 Playoff and title odds, playoff picture and what-ifs (M)**
- **What it is.** 10,000 simulations of the rest of the regular season and the playoffs. Outputs:
  - playoff %, bye %, title % and last-place % per team
  - seed distribution
  - week-over-week change
  - clinched and eliminated chips
  - "pick next week's winners" toggles that recompute everything
- **Model:**
  - Weekly score ~ Normal(μᵢ, σ).
  - μᵢ = (n·teamMean + k·leagueMean)/(n + k), with k ≈ 3–4 so early weeks shrink toward the league mean. σ is the league's pooled weekly standard deviation from your own history.
  - Optionally use Yahoo's `team_projected_points` for the current week.
  - Apply the league's actual playoff count and tiebreaker from settings. Don't assume either.
  - Backtest on past seasons, which gives you a fun "the model gave him 9% and he won it all" chart.
- **Display:** show a % with an optional American-odds toggle. For p < 50%, odds = +100(1−p)/p, so 20% is +400. For p ≥ 50%, odds = −100p/(1−p), so 75% is −300.
- **Why leagues like it:**
  - Monte Carlo playoff probabilities in the best-known open-source weekly report ([uberfastman](https://github.com/uberfastman/fantasy-football-metrics-weekly-report)).
  - 10,000-simulation odds in LeaguePulse ([LeaguePulse](https://github.com/ebrown-32/LeaguePulse)).
  - ffwrapped advertises simulating "how a single upset could change the standings".
  - 4for4 recommends a playoff-picture section from about Week 7–8: byes, clinched teams, bubble teams, what each team needs ([4for4](https://www.4for4.com/2026/preseason/9-ways-keep-managers-engaged-your-fantasy-football-league)).
- **Data:** M + S, plus the remaining schedule.

**#6 Lineup IQ: optimal lineup and bench points (M)**
- **What it is.** For each team-week, the hindsight optimal lineup. From it:
  - efficiency % = actual ÷ optimal
  - points left on bench
  - **Self-inflicted loss:** the optimal lineup would have won
  - **Got away with it:** a win at under about 80% efficiency
  - best benched player by position
  - season and career "Manager IQ"
- **Algorithm.** Treat it as an exact assignment of players to slots (max-weight matching, or brute force: about 16 players and 9 slots is tiny). Multi-eligible players and FLEX slots break naive greedy filling. Exclude IR slots.
- **Why leagues like it:**
  - Sleeper's weekly report has Most and Least Efficient Manager, shown against max points, plus "Benchwarmers of the Week".
  - Yahoo's recap has a "most forgotten" section.
  - Best and Worst Manager trophies (dtcarls). Coach % and Best/Worst Coach (Slamingo Cup).
  - The "Big Dummy Award" for a benched player who cost a game (4for4).
  - A "Self Inflicted Losses" metric ([dmethi](https://dmethi.github.io/ff2021)).
  - **Caveat:** across seasons, bench points mostly look like noise and are biased by roster depth (ElHabr). Frame it as fun, not as "skill".
- **Data:** R + S (roster slots).

**#7 Trophy Room, Hall of Fame/Shame, Record Book 2.0 (S–M)**
- **What it is:**
  - Champion banners by year.
  - A per-season awards strip: runner-up, regular-season champ, scoring title, Sacko (last place), toilet bowl winner.
  - Hall of Fame and Hall of Shame plaques (career, season or matchup), inducted by "class" year, with optional league voting.
  - A record book with single-game, season, career, playoff and player categories, each shown both raw and era-adjusted.
- **Era adjustment.** Index = score ÷ that week's league average × 100, or a z-score. This is similar to Leeger's "Scoring Share".
- **Why leagues like it:**
  - Sleeper's league history leads with League Champs, all-time weekly high scores and toilet bowl brackets.
  - League Legacy's Hall of Fame/Shame uses plaques, classes and ballots. Its rationale: otherwise memorable moments survive only in group chats ([Legends Never Die](https://buildingthelegacy.substack.com/p/legends-never-die)).
  - ffwrapped has a Trophy Room of champions and season awards.
  - A long-running league adjusted its pre-2010 points so eras can be compared ([Yahoo tips](https://sports.yahoo.com/tips-improving-fantasy-league-create-memories-history-225532802.html)).
- **Data:** M, plus R for player records and a manual JSON for plaques.

**#8 Season "Wrapped" (M)**
- **What it is.** 8–12 story cards per manager, exportable as PNG and playable as a stream slideshow:
  - record and finish; best and worst week
  - MVP player; best pickup; worst bench blunder
  - luck verdict; nemesis of the year; draft steal and bust
  - an **archetype**, for example:
    - "The Tinkerer": most moves (`number_of_moves`)
    - "Set It & Forget It"
    - "Boom or Bust": highest scoring standard deviation
    - "Mr. Consistent"
    - "Snakebitten": luck of −1.5 or worse
    - "Horseshoe"
- **Why leagues like it:**
  - ffwrapped's Spotify-Wrapped-style yearly presentation; a Reddit user was "laughing out loud at the AI summaries of our season and playoffs" ([ffwrapped](https://ffwrapped.com); [kt474 repo](https://www.github.com/kt474/fantasy-football-wrapped)).
  - Fantasy Genius yearly recaps include a podium, all-league team, "all-time and bush squads", superlatives, draft "bubbles", and trades by who "tried way too hard" ([Fantasy Genius](https://fantasygenius.substack.com/p/fg-yearly-recaps-now-available)).
  - League Rewind season summaries.
- **Data:** everything, but a minimal version works with M only.

**#9 Draft report cards (M)**
- **What it is:**
  - Each pick's season starter points versus the expected value for that pick slot.
  - **Without ADP:** build your league's own pick-value curve from 10+ years, the average season points by overall pick, smoothed.
  - A retro grade (A–F) per manager, steals and busts per year, all-time steals, and positional tendencies by round.
  - Yahoo's post-draft `draft_grade` beside the retro grade ("Yahoo said A−, reality said D").
- **Why leagues like it:**
  - League Legacy grades drafts against ADP and compares with results.
  - ffwrapped has draft grades and historical manager tendencies.
  - Fantasy Genius rates every pick.
  - League Rewind labels picks reach, steal or head-scratcher.
  - Yahoo's "Star Student" achievement rewards an A draft grade ([Yahoo](https://help.yahoo.com/kb/SLN37134.html)).
- **Data:** D + R.

**#10 Playoff history hub, including the toilet bowl (M)**
- **What it is:**
  - Bracket archive for both the winners' and consolation brackets.
  - An appearance grid (manager × season, gold for a title).
  - Appearance streaks and droughts, and all-time playoff record.
  - "Road to the title" for each champion.
  - Predictors: how often the #1 seed, the points leader or the all-play leader won.
  - Biggest seed upsets.
- **Why leagues like it:**
  - League Legacy's Playoffs hub has a participation grid, predictors, road to the championship, and droughts ([When It Matters Most](https://buildingthelegacy.substack.com/p/when-it-matters-most)).
  - Sleeper's history includes playoff and toilet bowl brackets.
  - One league found its #1 seed had won only twice (jarickg).
- **Data:** M (`is_playoffs`, `is_consolation`, `playoff_seed`, final rank).

**#11 Transactions ledger (M–L)**
- **What it is:**
  - For each trade: starter points each side's acquired players scored for their new team afterward, with a winner and a grade.
  - Trade partners; a waiver MVP (starter points from adds) per season and all-time; a weekly "Waiver Wizard".
  - FAAB dollars per starter point, if the league uses FAAB.
  - Full multi-hop trade trees are the L-sized part.
- **Why leagues like it:**
  - Trade rankings and waiver moves (kt474).
  - LeaguePulse's "Trade Tree" follows trades forward.
  - ffwrapped: "who found the best waiver pickups, won their trades".
  - A "Trade of the Week" with commissioner letter grades ([Reel Sports](https://addemsmith.substack.com/p/reel-sports-fantasy-football-commissioner-7ac)).
- **Data:** T + R.

**#12 League Elo and "The Belt" (S)**
- **Elo:**
  - Start at 1500. Expected score E = 1/(1 + 10^((Rb − Ra)/400)), and K ≈ 20.
  - Each preseason, pull ratings 25–33% back toward 1500.
  - Show a career Elo line, peak, weeks at #1 and biggest upsets.
- **Belt:**
  - The holder's game each week is a title fight; if the holder loses, the opponent takes the belt.
  - A tie or a bye means the holder keeps it.
  - Track reigns, defenses, longest reign and the current holder, with a belt icon shown next to the holder everywhere.
- **Why leagues like it.** A friends league's site tracks season ratings starting at 1500 (with weeks at #1 and peak). It also tracks a "Cumulative Lineal Belt" with reigns, belt-fight record and longest defense ([draft-fpl](https://draft-fpl.pages.dev/all-time/)). Yahoo's own rating weights wins by opponent strength and has Bronze→Diamond levels ([Yahoo](https://help.yahoo.com/kb/sln28432.html)).
- **Data:** M only.

### 1.3 Other candidates evaluated

| Candidate | Verdict |
|---|---|
| All-play, H2H matrix, median | Already built. Fold into #4 and the profiles. |
| Bump chart | Inside #3, and on season pages. |
| Bar chart race (all-time wins or PF) | Optional stream intro (section 4). It's spectacle more than insight. |
| What-if tools | Cheap add-ons: optimal-lineup standings (#6), "luck-neutral" standings (#4), pick-the-winners (#5). |
| Keeper/dynasty value | Only if the league uses keepers. |
| Rivalry/nemesis | Inside #2. Add "Rivalry Week" flags in section 4. |
| AI chat assistant, pick'em | Low value for the effort in a local app. |

One caution: an r/FFCommish commenter said their group dropped extras because "nobody cared". Ship the weekly-visible features (#1, #3, #5) first.

---

## 2) Layout & design recommendations

### 2.0 What the best-looking examples do (observed)

- **Sleeper League History** (app screenshot in the [help article](https://support.sleeper.com/en/articles/3204499-league-history-and-weekly-reports)):
  - Very dark navy background.
  - Small ALL-CAPS letter-spaced section labels ("LEAGUE CHAMPS", "ALL TIME STANDINGS").
  - The champion is a large circular avatar with a gold medal badge overlapping it, year above and name below.
  - Standings rows: large rank numeral, about 32px avatar, bold team name with the W-L in small gray beneath, right-aligned numbers under tiny caps headers, hairline separators. A mint accent is used only for actions.
- **Sleeper Weekly Report** (same article):
  - "Best Team" and "Worst Team" cards side by side, one with a gold trophy and one with a sad trophy, each with a big score.
  - "Players of the Week" and "Benchwarmers of the Week" are horizontal tiles, one per position. Each is tinted by position color (QB red-pink, RB teal, WR blue, TE orange, K purple), with a round headshot, owner handle, points and opponent.
  - "League Awards" is a 2-column card grid. Each card has a header strip (avatar, small-caps award name, trophy icon) and a body with the name on the left, the number on the right and a muted context line ("max points 137.08", "vs X 163.96").
- **ffwrapped league website** ([example](https://ffwrapped.com/league-home-example), [report](https://ffwrapped.com/league-home-example/report)):
  - Top tabs (Home, Standings, Matchups, Reports, Transactions, Analysis, History) plus a season dropdown.
  - A meta line: "2026 · Through week 7 · 10 teams · Redraft · Scoring: PPR".
  - Home has:
    - a "Week in review" card with 3 labeled one-line facts (Star performance, Biggest rise, Costly bench call) and a preview card
    - KPI cards (Highest score, Closest game) with avatars
    - a results list beside a mini standings table
    - three "Did you know?" fact cards
    - an activity feed
    - "From the archives": reigning champ, most titles, and "Games we still talk about" story cards. Each card has a sentence headline, a big number with a unit ("0.5 point margin"), one context line, a mini scoreboard and a "Behind the result" expander.
  - History sub-tabs: Highlights, Record Book, Trophy Room, Seasons, Manager Profiles, Draft.
  - The report uses a newspaper style with a serif headline.
- **Dribbble, "Fantasy Football Manager Dashboard"** ([Pixelz](https://dribbble.com/shots/5430234-Fantasy-Football-Manager-Dashboard)):
  - A profile block at the top of the sidebar.
  - A "Gameweek 8" header with an inline KPI strip; your own score sits in an accent badge.
  - A points-history line chart against the league average, with the latest point labeled.
  - One accent-colored "star player" card, and ranked tables with green and red deltas.
- **Dribbble, card UI** ([Morethan Games](https://dribbble.com/shots/26966436-Fantasy-Football-Game-Ui-Dashboard), 44k views):
  - Tall cards with per-card color gradients and an oversized watermark name behind the subject.
  - One glowing central stat pill, and a chip filter row on top.
  - The designer says the cards are "the most important thing".
- **ESPN 2025:** the game score stays pinned while you scroll a matchup's players, and you can swipe between matchups ([ESPN PR](http://espnpressroom.com/press-release/espn-fantasy-football-30th-anniversary-new-design-new-features-all-new-fantasy-app-for-2025/)). The backlash was about fonts too large, "so zoomed in", and "everything just blends together" ([SI](https://www.si.com/nfl/espn-updated-fantasy-football-app-players-livid-reactions)). The lesson: keep density and contrast.
- **Yahoo's redesign** enlarged team logos on the home matchup cards and condensed player rows to show more ([Yahoo](https://help.yahoo.com/kb/SLN36755.html)).
- **Sleeper** retuned its palette to reduce eye strain over long sessions, and optimized for repeat users rather than first-timers ([Sleeper blog](https://sleeper.com/blog/upcoming-redesign/)).
- **"Sports brutalism" trend:** condensed, heavy uppercase headlines, oversized tabular numerals, a bright accent reserved for live, record or win states, low corner radius ([daisyUI](https://trends.daisyui.com/trend/sports-brutalism/)). Related advice: present stats as narratives ([STRV](https://www.strv.com/blog/engaging-fans-vs-elevating-progress-two-sides-of-sports-app-design)), and generate logos from team colors when assets are missing ([Envy Labs](https://envylabs.com/insights/sports-software-development-and-design)).
- **draft-fpl:** every metric sits in a collapsible section with a short definitions block above its table, and the belt-path table tints rows by the holder.
- **League Legacy v5** added a collapsible nav and commissioner-set franchise colors.

### 2.1 Manager identity kit (highest visual impact; do first)

- Every manager, keyed by GUID, gets:
  - a **fixed identity color** from a curated set of 12
  - a **monogram crest**: 2 letters, Barlow Condensed 700, on a color disc
  - `user_profile_image` when available
  - the season's `team_logos` image as a secondary mark
- **Avatar sizes:** 20px inline, 28 in tables, 40 on cards, 96 in the profile hero.
- **Rings:** 2px in the manager's color. The current champion gets a gold ring plus a small trophy badge at bottom-right (Sleeper's medal pattern). The Belt holder gets a belt glyph.
- **Names:** always show the manager's name under the team name, because team names change yearly.
- **Where identity colors go:** avatars, banners and chips only. Don't use them as 12 line colors in charts (see 2.6).

### 2.2 New Home page, "League HQ"

Layout: a 12-column grid, 24px gutters, max content width about 1440px, 32px page padding.

1. **Masthead.**
   - Eyebrow "2026 SEASON · WEEK 14 · FINAL" (Barlow Condensed 600, 13px, +0.1em tracking, secondary text color).
   - League name as H1 (Barlow Condensed 700, 44px).
   - Meta chips: teams · scoring · "Year 11".
   - Right side: season/week picker and a Broadcast button.
2. **Score strip** (full width, about 72px tall, NFL.com/ESPN-style):
   - One mini card per matchup: 20px avatar, short name, score.
   - Winner bold; loser in muted text.
   - Tag chip: GOTW, UPSET, CLOSE or BLOWOUT.
3. **Row A:**
   - 8 columns: "Week in Review" card. Eyebrow "THE WEEKLY", a 28px headline, 3 labeled facts, and "Read the recap →".
   - 4 columns: "Playoff Picture". Clinched, in position, and bubble teams with odds meters, plus a "win-and-in" note.
4. **Row B:** 4 stat tiles: Top score, Closest game (two overlapping avatars), Biggest upset (lowest pre-game `win_probability` that won), Bench blunder.
5. **Row C:**
   - 7 columns: mini standings with the playoff line, streak chips and playoff %.
   - 5 columns: power movers (top riser and faller) with a rank sparkline.
6. **Row D:** three "Did you know?" fact cards, ranked by how surprising they are, for example "3rd in points, 9th in record".
7. **Row E:** "On this day" (same week in past seasons) | "Records watch".
8. **Row F:** reigning champion banner, most titles, and one "Games we still talk about" story card.
9. **Off-season:** Row A becomes Champion Spotlight plus a Wrapped call to action.

### 2.3 Standings 2.0 (column spec)

| Column | Rendering |
|---|---|
| # | Rank (Barlow Condensed 20px) with a seed badge. Clinch chips: CLINCHED, BYE, ELIM. |
| Team | 28px avatar; team name (15/600); manager name (12px, muted) beneath |
| W-L(-T), PF, PA | Tabular numerals, right-aligned, 1 decimal place |
| xW, Luck | Luck is signed with ▲/▼ and a diverging color |
| Streak | Pill "W3" or "L2". Letter plus number always; green or red tint. |
| Last 5 | Five 10px markers: filled = W, hollow = L. The shape carries meaning, not just the color. |
| PF trend | 88×24 sparkline over the last 12 weeks; 2px muted line; current week dot in gold |
| Playoff % | 64px meter plus the number |

- **Rows:** 52px tall, hairline separators, sticky header, click to open the profile.
- **Playoff line:** a dashed 1.5px line labeled "PLAYOFF LINE".
- **Zones:** the bye zone gets a gold tint at about 6% alpha; the last-place zone gets a red tint at about 6% with a "SACKO ZONE" label.

### 2.4 Matchup cards, scoreboard and matchup detail

- **Card:** two rows. Each row has a 32px avatar, team name (16/600), manager name (12px, muted), projection (12px, muted), and score (28/700) right-aligned.
  - The winner gets full opacity and a small gold ▶. The loser's text drops to 60%.
  - Footer: a margin pill (+14.4), tags, and a two-tone `win_probability` bar.
- **Tag rules:**
  - GOTW: `is_matchup_of_the_week`
  - UPSET: the winner's pre-game win probability was under 35%
  - NAIL-BITER: margin under 3
  - BLOWOUT: margin over 40
- **Detail page:**
  - A sticky score header (ESPN pattern).
  - Mirrored lineups by slot, with position chips.
  - A thin gold left border on whichever side won each slot.
  - A collapsed bench with "Left on bench 24.1 · optimal 137.1".
  - A head-to-head strip (series, last 5 meetings).
  - The Yahoo matchup grade and a recap link, if present.

### 2.5 Manager profile page

- **Hero** (about 220px tall):
  - A gradient from the manager's color at 35% down to the surface color.
  - A giant monogram watermark (about 240px, 6% opacity) on the right, in the Morethan card style.
  - 96px avatar.
  - Subtitle: "Manager since 2014 · 12 seasons", plus chips for recent team names.
  - A row of title pennants by year.
- **KPI tiles:** titles, playoff appearances, career record, PF/G, luck, Elo peak.
- **Tabs:** Overview · Seasons · Rivals · Records · Draft & Moves · Wrapped.
- **Overview tab:**
  - Career-finish chart: x = season, y = final rank with 1 at the top, dots joined by a muted 2px line. Gold dot for a title, red dot for last place.
  - Trophy cabinet grid.
  - Nemesis, Victim and Rival cards (series score, streak, last meeting).
  - Signature games.
  - Badges in bronze, silver and gold tiers, following Yahoo's Achievements model.

### 2.6 Summary panel 2.0 (the existing pattern, upgraded) and chart rules

**Panel structure, top to bottom:**
1. Eyebrow (nav group name) and H1.
2. An auto-generated **headline sentence** instead of a generic description, for example "Sal owns the best regular-season win % ever (.641) and just one title".
3. One **hero figure** per view, at least 48px, in proportional figures.
4. Stat tiles, each with:
   - a label (13px, muted, sentence case)
   - a value (28–32px, semibold)
   - a signed delta against a named period
   - optionally, a 12-point sparkline in gray with the current point in gold
5. The chart.
6. A collapsible "How it's calculated" box (the draft-fpl pattern).
7. The table. Use `tabular-nums` only in tables and on axes.

**Chart rules:**
- **12 managers: use emphasis, not rainbow.** The selected or hovered manager is gold and the others are gray at about 30%. The alternative is small multiples.
- Never dual-axis.
- Bars at most 24px thick, with 4px rounded data ends.
- 2px lines; markers at least 8px with a 2px surface-colored ring.
- Hairline solid gridlines.
- Reference lines (league average, playoff line): 1.5px dashed, with a label.
- A legend only when 2 or more series are colored.
- Hover tooltips, plus a table view for every chart.

**Chart per page:**
| Page | Chart |
|---|---|
| Power rankings | Bump chart |
| Luck Lab | Dumbbell (wins vs xW); heat map of manager × season luck (blue–gray–red) |
| Playoff odds | Meter list, plus small multiples of odds over the weeks |
| Records | Ranked bars |
| Weekly page | Strip plot of all 12 scores with a median line (all-play at a glance) |

### 2.7 Award cards and The Weekly page

- **Award card:**
  - Header strip, 40px tall, on a raised surface: 24px avatar, award name (Barlow Condensed 600, 13px, uppercase, +0.08em), and an icon on the right. Gold trophy for good awards; red toilet or broken-trophy icon for shame awards.
  - Body: name (18/600) on the left, number (24/700) on the right, then a context line (13px, muted).
  - Grid: 2 columns, 3 in stream mode.
- **Weekly page:**
  - Newspaper masthead ("THE LEGACY LEDGER · WEEK 14"); a serif is fine for headlines only.
  - A lede.
  - Main column: 2-column matchup-report cards.
  - Right rail: scoreboard, awards, player leaders (top performers, duds, benchwarmers), team leaderboard.
  - This follows ffwrapped's report layout.

### 2.8 Broadcast mode (stream mode, upgraded)

- **Canvas:** 1920×1080 with 64px safe margins.
- **Type:** body at least 24px, tables at least 20px, hero 96–120px.
- **No hover-only information.** Discord compression destroys 1px detail, so never encode meaning in hairlines.
- **Playlist:** auto-advance every 12 seconds with a progress bar; ←/→ to step through.
- **Slide order:**
  1. Title card
  2. Score strip
  3. Game of the Week
  4. Awards (2 slides)
  5. Power movers
  6. Playoff odds
  7. Records watch
  8. On this day
  9. Next week's marquee matchup
- **Optional:** a lower-third ticker.
- **Always hide** dues and payout data.

### 2.9 Typography and density

- Keep Barlow and Barlow Condensed.
- Condensed (600/700, uppercase, +0.06–0.1em tracking) for eyebrows, labels and H1s.
- Barlow for body text and numbers.
- **Type scale:** 12, 14 (table), 16 (body), 20 (card title), 28 (tile value), 40–44 (H1), 56–72 (hero).
- Line height 1.2 for display, 1.5 for body; write-ups at most 72 characters wide.
- Stay dense in tables; it's what ESPN users complained about losing.

### 2.10 Color and dark-mode tokens (starting points; verify contrast)

**Surfaces:**
| Token | Value |
|---|---|
| bg | #0A1120 |
| surface-1 | #0F1A2E |
| surface-2 | #15233C |
| surface-3 (hover/raised) | #1C2D4B |
| hairline | #243552 |

**Text:** text-1 #EAF0FA, text-2 #A6B3CC, text-3 #6F7E9B.

**Accent:** gold #F5B82E. Reserve it for #1, champion, selected and the primary call to action.

**Semantic colors:**
| Role | Value |
|---|---|
| Win | #34C38F |
| Loss | #F0506E |
| Info / luck-good | #4FA3FF |

**Rules:**
- **Pair W and L with letters or arrows; don't rely on color.** I ran the dataviz palette validator on this set against #0F1A2E. Green and red separate by only about 6.6 ΔE for deuteranopes, and the validator says that gap is acceptable only with secondary encoding.
- On dark backgrounds, raised surfaces get lighter instead of getting heavy shadows.
- Radius: 10px for cards, 6px for chips, fully round for pills.
- Position colors appear only on position chips.

### 2.11 Navigation

- **Keep the left sidebar.** It suits 16:9 streaming and 25+ pages. Make it collapsible to 64px icons.
- **Groups:**
  - **Home**
  - **THIS WEEK:** The Weekly, Scoreboard, Matchups
  - **SEASON:** Standings, Power Rankings, Playoff Odds, Heat Map, Schedule, Rosters, Players, Transactions, Draft
  - **HISTORY:** Managers, Trophy Room, Record Book, Head-to-Head, Rivalry Grid, Playoff History, Luck Lab, Schedule Swap, Median, Seasons
  - **LEAGUE:** Rules & Constitution, Scoring Settings, Broadcast
- **Top bar:** a global season/week picker that persists across pages, plus Ctrl-K search for managers and pages (LeaguePulse ships Cmd-K).
- **Sub-views** use in-page segmented tabs. Never nest more than 2 levels.

### 2.12 Motion and polish

- Count-up on hero numbers (400–600ms, ease-out).
- Rank arrows animate; the bump chart draws in.
- Cards lift 2px on hover and move to surface-3.
- No skeleton flash on refetch: keep the previous render at reduced opacity.
- Respect `prefers-reduced-motion`.

### 2.13 Mobile (secondary priority)

- At 390px wide, the sidebar becomes a drawer.
- Tables keep a sticky first column, show priority columns and scroll horizontally.
- Grids stack. Score strip cards stay swipeable.

---

## 3) Weekly write-ups

### 3.1 What good recaps share

- **Slamingo Cup:**
  - Section order: matchup paragraphs → next-week preview → standings with luck % → power rankings with all-play, Coach % and ±movement → results with optimal points → named awards.
  - Awards: Biggest Blowout, Closest Victory, Highest/Lowest Scorer, Over/Underachieving, Best/Worst Coach, Best/Worst starter by position, Best benched by position.
  - Length: about 800–900 words plus tables.
- **RotoWire's staff league:** about 700 words, pun-heavy, with chat highlights and a weekly challenge ([RotoWire](https://www.rotowire.com/article/rotowire-joke-strap-league-week-6-recap-fantasy-football-highlights-surprises-and-laughs-75856)).
- **GPT-style recaps:** dramatic opener → award callouts → a joke per matchup → highest scorer bragged about → lowest scorer roasted → sign-off catchphrase ([recapper](https://github.com/raymer/fantasy-football-recapper)).
- **ffwrapped "Newspaper":**
  - Closest-scoreline callout, headline and lede, matchup reports, Team of the Week, "A week to leave behind", "From the commissioner", scoreboard, awards, player leaders.
  - Its awards: "Self-Inflicted Wound", "Got Away With It", "Deserved Better", "One-Player Carry".
  - Headline verbs change with the margin ("squeeze past" versus "outscore").
- **4for4:** send it Wednesday or Thursday. Cover scores, top scorers and bench mistakes; add a power poll; add a playoff-picture section from about Week 7–8.
- **Sleeper and League Rewind** support tone presets: Hype, Broadcast, Analyst, Roast.

### 3.2 League-wide recap structure

Data tags: [M] matchup-only, [R] roster/player-level, [T] transactions, [P] projections.

1. **Masthead and headline** (70 characters or fewer) **plus a 2–3 sentence lede** [M/R]. The lede names the week's dominant storyline.
2. **Score strip** [M].
3. **Game of the Week** (90–150 words) [M (+R)].
   - Pick by a drama score: 0.4 × closeness (1 − margin/30, clipped) + 0.25 × combined playoff-odds swing + 0.2 × combined-score percentile + 0.15 × rivalry flag.
   - Yahoo's `is_matchup_of_the_week` is a pre-week fallback.
4. **Matchup reports**: 1–2 sentences each, using a verb ladder by margin:
   | Margin | Verbs |
   |---|---|
   | under 3 | survived / squeaked past |
   | 3–10 | edged |
   | 10–25 | handled |
   | 25–50 | rolled |
   | 50+ | demolished |
5. **Awards:** 8 fixed plus situational ones (3.3) [M/R/T/P].
6. **Power rankings** with ▲/▼ and a 15–20 word blurb each [M].
7. **Standings and playoff picture** [M + sim]: clinched, eliminated, bubble, biggest odds swings, "win and in" scenarios. Start in about Week 7.
8. **Records watch** [M/R]: records broken, new top-5 entries, and records within reach (for example "2 wins from 100 career").
9. **Rivalry notes** for next week's matchups [M]: series record, streak, last meeting, biggest margin.
10. **On this day** [M]: the most notable result from the same week in past seasons (use `week_start`/`week_end` dates).
11. **Transactions of the week** [T+R]: best pickup, plus any trade with an early verdict.
12. **Manager paragraphs** (3.4).
13. **Commissioner's note:** a manual text field.

### 3.3 Weekly awards (suggested names and rules)

**Fixed set:**
| Award | Rule | Data |
|---|---|---|
| Top Dog | Highest score | M |
| Sacko of the Week | Lowest score | M |
| Blowout of the Week | Largest margin | M |
| Nail-Biter | Smallest margin | M |
| Deserved Better | A loser with the best all-play record (or above the median) | M |
| Got Away With It | A winner with the worst all-play record (or below the median) | M |
| Self-Inflicted Wound | The loser whose optimal lineup would have won by the most | R |
| Benchwarmer of the Week | Highest-scoring benched player | R |

**Situational** (only when triggered, or rotating):
| Award | Rule | Data |
|---|---|---|
| Upset of the Week | Lowest pre-game win probability that won | M + API |
| Most / Least Efficient Manager | Highest / lowest actual ÷ optimal | R |
| Beast of the Week (and players of the week by position) | Top starter | R |
| One-Man Show | Highest share of starter points from one player | R |
| Overachiever / Underachiever | Actual minus projection | P |
| Waiver Wizard | Starter points from players added in the last 2 weeks | T + R |
| Highest in a Loss / Lowest in a Win | As named | M |
| Double Up (4for4) | Winner scored at least 2× the loser | M |
| Bench Outscored Starters | As named | R |
| No Starter in Double Digits | As named | R |
| Negative Starter | A starter scored below zero | R |

Keep a season tally of awards per manager, like the bot's `trophy_recap`.

### 3.4 Per-manager paragraph: fact menu

**Always include:**
1. Result, score, opponent (manager and team) and margin [M].
2. The "why": top performer and points [R]. Without R, use week rank, e.g. "3rd-highest score" [M].

**Then pick 2–3 facts, highest interest first,** using about 3 sentences per manager:
| Fact | Interest weight | Data |
|---|---|---|
| League or personal record; milestone (100th win, first win vs X since YEAR) | 100 | M |
| Optimal lineup would have flipped the result; points left on bench | 80 | R |
| All-play this week (e.g. 10-1) plus a Deserved Better / Got Away tag | 70 | M |
| Playoff-odds change of 15+ points, or clinched / eliminated | 60 | M + sim |
| Win or loss streak of 3+, or a snapped streak | 50 | M |
| Head-to-head series and streak vs this opponent | 45 | M |
| Worst starter or dud | 40 | R |
| Waiver add or trade acquisition that scored | 35 | T + R |
| Beat or missed projection by X | 30 | P |
| Draft pick boom or bust | 25 | D + R |
| Yahoo matchup grade | 20 | API |

**Finish with a forward look:** next opponent, the series between them, and the stakes [M].

**Variety rule:** no fact type in more than 4 paragraphs per week. Seed the template-variant choice by (season, week, manager) so re-runs are stable.

### 3.5 Tone guide

- Roast decisions and results, not people. Jobs, relationships, money, health, family and appearance are off-limits. Add a per-manager "don't mention" list.
- **Every jab carries a number.** The newsletter writer's advice: "roast within reason", back it with data, and let it get meaner as the stakes rise.
- **Cap rule:** "Would you say it at the draft party?"
- Winners get a "but"; losers get a silver lining ("next week brings a clean slate").
- Rotate targets: nobody is the main roast more than 2 weeks running. The commissioner roasts himself too.
- Puns on team names are welcome.
- Offer tone presets (Broadcast, Hype, Analyst, Roast). The default is a sportswriter voice with light trash talk.

### 3.6 Length guide

| Piece | Length |
|---|---|
| League recap | 600–900 words of prose plus tables (about a 4-minute read) |
| Manager paragraph | 60–110 words (3–5 sentences) |
| Headline | 70 characters or fewer |
| Award blurb | 25 words or fewer |
| Power-ranking blurb | 20 words or fewer |
| Stream slide | 40 words or fewer |

### 3.7 Examples (all names and numbers made up)

**League recap opener**

> **LONG ISLAND EXPRESS: Marcus Hangs 148.6, Sal's Skid Hits Five** *(The Legacy Ledger, Week 12)*
>
> Thanksgiving week served leftovers to most of the league, but Marcus cooked. He put up 148.6 points, an 11-0 all-play week, and a 47-point win that wasn't as close as the score. Tyler posted the week's second-best score and lost anyway. Rico benched the points that would have saved him. And for the first time since October, the Belt changed hands.
>
> **Game of the Week: Jordan 133.0, Tyler 131.4.** It was the closest game of the season, and Jordan's kicker (11.0) outscored the margin nearly seven times over. Jordan now leads the series 9-7, and Tyler's playoff odds fell 17 points.
>
> **Awards:**
> - **Top Dog:** Marcus (148.6)
> - **Sacko of the Week:** Sal (101.2, his 4th of the year, a league high)
> - **Deserved Better:** Tyler (10-1 all-play, still an L)
> - **Self-Inflicted Wound:** Rico (left 24.1 on the bench; the optimal lineup wins by 12.9)
> - **Waiver Wizard:** Tyler's Week 6 add, WR Darius Lowe (29.8)
>
> **On this day (Week 12, 2017):** Sal scored 61.3. It's still the lowest score ever posted by a team that made the playoffs.

**Manager paragraph: the winner**

> **Marcus (Fourth & Long Island), W 148.6–101.2 vs. Sal.** QB Trent Maddox's 34.2 led the way as Marcus beat all 11 teams in the all-play, his first perfect week since 2021. The 47.4-point margin is the season's second-biggest blowout. It extends his streak to W4 and moves him from 4th to 2nd, and his playoff odds jumped from 61% to 84% (−525). Sal has now lost five straight to him, and the all-time series is 14-6. Next up is Tyler, who is 1-7 against Marcus since 2019.

*Facts used: result [M], all-play [M], top performer [R], streak and standings [M], odds [M + sim], head-to-head [M], next opponent [M].*

**Manager paragraph: the unlucky loser**

> **Tyler (Kamara Shy), L 131.4–133.0 vs. Jordan.** Tyler scored the week's second-highest total, went 10-1 in the all-play, and still lost, because Jordan picked this week for his best game since October. It's Tyler's third "Deserved Better" loss this year, a league high, and his luck index of −2.1 wins is the league's worst. The schedule-makers owe him a fruit basket. He slides from 5th to 7th, and his playoff odds fall from 48% to 31% (+223). The silver lining is WR Darius Lowe, the best waiver add of the season with 104 starter points since Week 6.

*Facts used: [M] result, all-play, luck, standings and odds; [T+R] waiver add.*

**Manager paragraph: the bench blunder**

> **Rico (Bench Pressed), L 96.2–103.9 vs. Dee.** RB Elijah Booker scored 24.1 from Rico's bench while the TE he started managed 3.4. The optimal lineup wins this game by 12.9, earning Rico the Self-Inflicted Wound and his second would-have-won loss of the season. His lineup efficiency of 81% ranks 11th of 12. At 5-7 he's two games out with two to play, and his odds are 6% (+1567). Before anyone calls it, remember the 2019 Rico, who went 5-7 and snuck in as the 6 seed.

*Facts used: [R] bench and optimal lineup; [M] record and odds; [M] historical comeback.*

### 3.8 How to generate them

1. Compute a **facts JSON** per week and per manager in Python.
2. Render with templates: 3–5 phrasings per fact type, plus the verb ladder.
3. **Optional LLM polish:** instruct it to "use only these facts, invent no numbers". Then check every number in the output against the JSON before publishing. LeaguePulse checks its AI claims against the transaction record in a similar way.
4. Let the commissioner edit before publishing, and add the commissioner's note.

This needs nothing beyond the Python standard library.

### 3.9 Matchup-only vs roster-required

| Needs only matchup scores (M) | Needs weekly rosters (R) and more |
|---|---|
| Result and margin; week scoring rank; all-play; lucky/unlucky tags | Top and worst performer; players of the week by position |
| Streaks; standings movement; playoff odds; clinched/eliminated | Bench points; optimal lineup; efficiency; self-inflicted loss |
| Head-to-head series; rivalry notes; on this day | One-Man Show; Bench Outscored Starters; Negative Starter |
| Records (team scores); milestones; Elo; Belt | Waiver Wizard, trade verdicts (+T); draft boom/bust (+D) |
| Upset (via `win_probability`); Game of the Week | Over/Underachiever (+P; may be missing for old seasons) |

---

## 4) Optional extras

- **Champions "rafters":** a banner wall with each title year in the champion's color, plus a dimmer row of Sacko banners.
- **Constitution and rules page:**
  - an amendment log and vote history
  - a timeline of rule changes (for example "switched to half-PPR in 2018"), drawn as era markers on long-run charts
  - LeaguePulse and the Sleeper league-page template both ship a constitution page, and a 2014 r/fantasyfootball commissioner kept one on a WordPress site.
- **Sacko and punishment tracker:**
  - who got it, the punishment, whether it was completed, and a link to the photo or video
  - an engraved last-place trophy plate list
  - punishment ideas ([FantasyPros](https://www.fantasypros.com/2026/08/16-punishments-for-finishing-last-2026-fantasy-football/), [4for4](https://www.4for4.com/2026/preseason/ways-spice-and-improve-your-fantasy-football-league))
- **Trophy names and lore:** name the trophy and the Sacko, and show the trophy image with its engraved plates.
- **Dues and payout ledger:**
  - buy-ins, payouts, side pots and lifetime net "League ROI"
  - Yahoo exposes `team_paid`
  - always hidden in Broadcast mode
- **Weekly side pots:** high score, "Beast of the Week", Week 17/18 prize.
- **Hall of Fame voting ballots** and an induction-ceremony slide.
- **Achievement badges** in bronze, silver and gold tiers (Yahoo's model). Examples: "Century Club" for 150+, "Heartbreaker" for losing by under 1, "Comeback Kid".
- **Manager bios**, using the league-page fields: year started, favorite NFL team, philosophy, trading scale, rival.
- **"Games we still talk about" archive** with commissioner "behind the result" notes.
- **Preseason "Media Day"** predictions, graded at season's end.
- **Draft-night stream package:** draft-order lottery history, and an "on the clock" card with each manager's tendencies.
- **Bar chart race** of all-time wins or points, as a stream intro.
- **Season pages:** a timeline with the bump chart plus annotated trades, streaks and records.
- **Shareable PNG export** of award cards and Wrapped cards.
- **Rivalry Week designations.**
- **Keeper or dynasty value**, only if the league changes format.

---

## 5) Sources

**Platforms and products**
- Sleeper League History and Weekly Reports, including the app screenshots viewed: https://support.sleeper.com/en/articles/3204499-league-history-and-weekly-reports
- Sleeper redesign blog: https://sleeper.com/blog/upcoming-redesign/
- Yahoo Weekly League Recaps: https://www.aol.com/sports/relive-fantasy-action-weekly-league-125545010.html
- Yahoo redesigned app: https://help.yahoo.com/kb/SLN36755.html
- Yahoo Achievements: https://help.yahoo.com/kb/SLN37134.html
- Yahoo Matchup of the Week: https://help.yahoo.com/kb/SLN37136.html
- Yahoo Rating and Level: https://help.yahoo.com/kb/sln28432.html
- Yahoo trophies and history: https://help.yahoo.com/kb/SLN22671.html
- ESPN 2025 app: http://espnpressroom.com/press-release/espn-fantasy-football-30th-anniversary-new-design-new-features-all-new-fantasy-app-for-2025/
- ESPN redesign backlash: https://www.si.com/nfl/espn-updated-fantasy-football-app-players-livid-reactions
- ESPN AI insights: https://betanews.com/2025/09/24/espn-fantasy-football-adds-ai-powered-weekly-insights-from-ibm-watsonx/
- League Legacy v5: https://buildingthelegacy.substack.com/p/league-legacy-v5
- League Legacy Hall of Fame: https://buildingthelegacy.substack.com/p/legends-never-die
- League Legacy playoffs hub: https://buildingthelegacy.substack.com/p/when-it-matters-most
- ffwrapped home: https://ffwrapped.com
- ffwrapped league website example: https://ffwrapped.com/league-home-example
- ffwrapped newspaper report example: https://ffwrapped.com/league-home-example/report
- Fantasy Genius yearly recaps: https://fantasygenius.substack.com/p/fg-yearly-recaps-now-available
- League Rewind: https://apps.apple.com/app/id6499177011
- The Sunday Chronicle: https://www.producthunt.com/posts/the-sunday-chronicle
- Stork (AI recaps overview): https://www.stork.ai/en/fantasy-football-ai-weekly-recaps

**Open source and GitHub**
- uberfastman weekly report: https://github.com/uberfastman/fantasy-football-metrics-weekly-report
- kt474 (ffwrapped source): https://www.github.com/kt474/fantasy-football-wrapped
- LeaguePulse: https://github.com/ebrown-32/LeaguePulse
- Leeger stats definitions: https://raw.githubusercontent.com/joeyagreco/leeger/main/doc/stats.md
- Sleeper league-page template, README and manager fields: https://raw.githubusercontent.com/nmelhado/league-page/master/README.md and https://raw.githubusercontent.com/nmelhado/league-page/master/src/lib/utils/leagueInfo.js
- dtcarls ESPN chat bot (trophies): https://raw.githubusercontent.com/dtcarls/fantasy_football_chat_bot/master/README.md
- Sleeper GroupMe/Slack bot: https://raw.githubusercontent.com/SwapnikKatkoori/sleeper-ff-bot/master/README.md
- GPT recapper: https://github.com/raymer/fantasy-football-recapper
- yfpy models (Yahoo field names): https://raw.githubusercontent.com/uberfastman/yfpy/main/yfpy/models.py
- espn-ffb: https://github.com/raphattack/espn-ffb
- Yahoo power-league: https://raw.githubusercontent.com/Forestmb/power-league/master/README.md
- Streamlit League History: https://discuss.streamlit.io/t/streamlit-fantasy-football-history-tool-turn-your-league-into-its-own-pro-football-reference/120889
- Related repos list: https://relatedrepos.com/gh/nmelhado/league-page

**League sites and recaps**
- Slamingo Cup recap: https://hkyplyr.github.io/slamingo-cup/recaps/week-5-recap.html
- draft-fpl all-time page (Belt, ratings): https://draft-fpl.pages.dev/all-time/
- draft-fpl manager profiles (read only the first part of this long page): https://draft-fpl.pages.dev/data/analysis/manager-profiles/league_report.md
- jarickg league history report: https://jarickg.com/misc_charts/ff-report.html
- WTStats luck deep dive: https://dylangamachefl.github.io/WTStats/deep-dives/dd3-luck-factor
- dmethi weekly overview: https://dmethi.github.io/ff2021
- Sleeper Analytics dashboard: https://waaronmorris.github.io/sleeper-dashboard/allplay
- rynecarbone power rankings method: https://rynecarbone.github.io/ff/2017/example/about
- RotoWire staff league recap: https://www.rotowire.com/article/rotowire-joke-strap-league-week-6-recap-fantasy-football-highlights-surprises-and-laughs-75856
- Reel Sports commissioner report: https://addemsmith.substack.com/p/reel-sports-fantasy-football-commissioner-7ac
- Delt Dynasty newsletter how-to: https://deltdynastynewsletter.substack.com/p/writing-a-dynasty-fantasy-football

**Community, how-tos and analysis**
- r/FFCommish thread: https://lr.eu.psf.lt/r/FFCommish/comments/1f9xkb4/fun_things_to_add_into_fantasy_football
- r/fantasyfootball commissioner routines (2014): https://pol1.lr.ggtyler.dev/r/fantasyfootball/comments/2emezh/commissioners_what_are_some_tools_routines_you_do
- Yahoo commissioner tips, power rankings: https://sports.yahoo.com/tips-improving-fantasy-league-team-power-rankings-recaps-005105775.html?src%3Drss
- Yahoo commissioner tips, history: https://sports.yahoo.com/tips-improving-fantasy-league-create-memories-history-225532802.html
- 4for4 engagement: https://www.4for4.com/2026/preseason/9-ways-keep-managers-engaged-your-fantasy-football-league
- 4for4 spice-up ideas: https://www.4for4.com/2026/preseason/ways-spice-and-improve-your-fantasy-football-league
- FantasyPros punishments: https://www.fantasypros.com/2026/08/16-punishments-for-finishing-last-2026-fantasy-football/
- Fandraft newsletters: https://www.fandraft.com/blog/league-newsletters-made-easy-with-mailchimp
- Tony ElHabr, manager performance: https://tonyelhabr.rbind.io/posts/fantasy-football-performance/
- Expected wins: https://www.csun.io/2024/02/09/expected-wins-fantasy.html
- Power BI fantasy report: https://akstl1.github.io/2025/08/19/Fantasy-Football-Report.html

**Design**
- Dribbble search: https://dribbble.com/search/fantasy-football-dashboard
- Pixelz FPL dashboard: https://dribbble.com/shots/5430234-Fantasy-Football-Manager-Dashboard
- Morethan Games card UI: https://dribbble.com/shots/26966436-Fantasy-Football-Game-Ui-Dashboard
- Norde website design: https://dribbble.com/shots/3504264-Fantasy-Football-website-design
- Sports brutalism: https://trends.daisyui.com/trend/sports-brutalism/
- STRV: https://www.strv.com/blog/engaging-fans-vs-elevating-progress-two-sides-of-sports-app-design
- Envy Labs: https://envylabs.com/insights/sports-software-development-and-design

**Coverage gaps**
- The uberfastman README doesn't list its metric definitions; the full list is in its `.env` settings and example PDF, which I didn't read.
- github.com rate-limited some fetches, so I used raw.githubusercontent.com copies instead.
- NFL.com league history pages now redirect, since NFL Fantasy moved to ESPN.
