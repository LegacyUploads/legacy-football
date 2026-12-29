# Changelog

Version numbers follow `MAJOR.MINOR.PATCH`:
- **MAJOR** for changes that break how you use it (a new setup step, old saved data no longer works)
- **MINOR** for new features
- **PATCH** for fixes

The version shows next to "Legacy Football" at the top of the app, and `python yff.py --version` prints it.

## 1.29.1 (2026-12-29)

- Fixed: playoff teams that had been knocked out showed a "<1%" title chance. They now show 0%.
- Fixed: once the seeds are set, the bye column shows 100% or 0% instead of ">99%" and "<1%".
- During the playoffs the Playoff Odds page now shows who is still alive, who was knocked out and who missed, with the teams that can still win the title listed first.

## 1.29.0 (2026-12-28)

- Real scores now show 2 decimals, the way Yahoo scores them: matchups, margins, player and bench points, awards, career highs, the group chat message and single-game records. Averages, projections and season totals still show 1.
- Fixed: The Weekly's Playoff picture was empty while a week was still being played. In the playoffs it now shows who's still alive with their title odds, this week's bracket games, who's been knocked out and who missed the playoffs. In the regular season it shows where the race stood going into the week.
- In the title week the Playoff picture names the champion (or co-champions) instead of saying "Still alive".
- Fixed: "Copy for group chat" during an unfinished playoff week listed consolation games. It now lists only the bracket games.

## 1.28.2 (2026-12-27)

- Fixed: the Median scoring page showed 4 playoff teams for the current season during the playoffs. It counted teams that had already played a playoff game, which leaves out the two on a bye. It now uses the league's playoff size from Yahoo.

## 1.28.1 (2026-12-22)

- Fixed: only the Brutal and Roast voices had the playoff-only group chat message. The other voices still listed every game, awards and power rankings. Every voice now covers just the bracket.
- Fixed: during the playoffs, teams on a first-round bye weren't counted as playoff teams until they played, so they were missing from the group chat message and could show as having missed the playoffs.
- The playoff message no longer includes the page's headline (it could be about a team that's already out) or jokes that compare a score with the whole league. It now also lists next week's playoff matchups.

## 1.28.0 (2026-12-22)

- In playoff weeks the group chat message is only about the playoffs. It lists just the bracket games (labeled Quarterfinal, Semifinal or Final), says who was eliminated and who is on a bye, and the Wall of Shame only looks at teams still in the bracket. Third- and fifth-place games, consolation games and teams already out are left out.
- New playoff lines: elimination jokes for the teams that lose (instead of regular-season jokes), the best and worst scores in the bracket, and playoff sign-offs. In the title week the message is the title, the final and a season-over sign-off.

## 1.27.1 (2026-12-21)

- More lines for the title game write-ups: about 200 in all, roughly double. Every part of the write-up (opener, score, road, seed, title count, runner-up history, regular-season meetings, scoring rank, odds) now has 4 to 16 versions, and the champion and runner-up jokes went from 10 and 9 to 20 and 19.

## 1.27.0 (2026-12-21)

- Every season's title game write-up is now its own story instead of one template. The opener depends on the storyline (two first-time finalists, a rematch of an earlier final, or a regular final). The result line depends on the margin (nail-biter, normal win, blowout). Then the season's own facts are mixed in, in a different order and amount each year: how the champion got through the bracket, the seed and record (a No. 1 seed gets different jokes than a No. 5 seed), first title, title count, back-to-back titles or the first title in years, the runner-up's history in finals, how their regular-season games went, where the champion ranked in points, and the all-time series. Lines and closing jokes rotate by season, so back-to-back years never read the same.
- The title write-up no longer repeats itself (no separate "X is the champion" and "X wins the title" lines on top of the opener), and it drops the weekly score rank, the record against every team, and Yahoo's projections, which didn't say anything about a final.
- Removed "who are all still looking for the license plate" from the title write-up; it was about last place, not the teams the champion beat.
- Write-ups no longer say "all-play". They spell it out: "would have gone 9-2 against every team", "a 62% win rate against every team".

## 1.26.0 (2026-12-21)

- Fixed: Yahoo marks the third-place game (and the fifth-place game) as a playoff game, so in the title week the app could treat it as a second title game. In 2020 the Game of the Week said Joe won the title off the third-place game. Those games are now labeled as placement games everywhere (bracket, write-ups), and only the real final counts as the title game.
- The title week is about the title: the lede opens with it, the Game of the Week is always the title game, and the group chat message opens with the champion.
- A bigger title-game write-up (up to about 230 words): the champion's road through the bracket, his regular-season record and seed, how many titles he has now, the runner-up's history of losing finals, and a joke about each side.
- The champion's and runner-up's paragraphs use title jokes instead of the generic ones ("next week the roster goes back to being the roster" is gone from the champion's week).
- Placement games get their own lines ("won the third-place game, the trophy nobody asks to see").

## 1.25.1 (2026-12-21)

- Manager write-ups say the manager's name about half as often: after the first mention it becomes he/his/him (they/their/them for a pair like Matt & Tom) wherever that reads clearly, and stays the name where a player or another manager could be the "he". Paragraphs never drop below their minimum length doing it.
- Fixed: Brutal bench jokes put the bench player's name where the points belong ("Jordan Foster points on Sam's bench").

## 1.25.0 (2026-12-21)

- Copy for group chat is all trash talk in the Brutal and Trash talk voices: the headline, every score with a jab at the loser, then a Wall of Shame (top score, lowest score, biggest beatdown, lineup crime of the week, dud of the week, fraud of the week, unluckiest, injury asterisk), the Plate watch and a sign-off. Every number is checked like the rest of the recap. The other voices keep the plain summary.

## 1.24.1 (2026-12-21)

- Injury news fetched before a week's news window closed (two days after its last game) is fetched again on the next Update, so a Monday-night injury reported on Tuesday still makes the recap.

## 1.24.0 (2026-12-21)

- Injuries in the write-ups, from NBC Sports' Rotoworld player news (the injury list at nbcsports.com/fantasy/football/player-news). When a starter got hurt during the game ("left Sunday's game with a knee injury and did not return"):
  - the winner's paragraph puts an asterisk on a win over a short-handed lineup, and a loss to one gets called out;
  - the hurt player's own manager gets it too (an excuse for the loss, or a win in spite of it);
  - the matchup write-up mentions it.
  Only news saying the player got hurt during the game counts (not practice or pregame), matched by name, NFL team and position.
- Update gets the injury news for the latest two weeks once each, a page at a time, going back only as far as those weeks. Weeks that ended more than 10 days ago are too far back in the list and get none.

## 1.23.1 (2026-12-21)

- Running jokes are premises: once running_jokes_remix.json has a manager, his lines are never shown as typed; only the jokes written from them are, and only premises with jokes take turns. Each time a premise comes back it uses a different joke.

## 1.23.0 (2026-12-21)

- Running joke rewrites: an optional running_jokes_remix.json in the app folder holds funny rewrites of each manager's running jokes. When a joke comes up, the write-ups use one of its rewrites (a different one each time it comes around) instead of the joke as typed. Jokes without rewrites still show as typed.
- league_snapshot.json now includes the running jokes and never-mention lines, so the rewrites can be written from them.

## 1.22.0 (2026-12-21)

- Brutal matchup write-ups: they were mostly the plain report (score, top scorers, series, odds) with one joke that usually got cut for length. Now, in the Brutal voice:
  - their own mean lines for the result, top scorers, weekly rank, the lineup left on the bench, odds, clinch/elimination and records;
  - a joke about each side, the loser first, and the opener always stays;
  - up to 150 words, and the odds and records lines go first when it runs long.

## 1.21.1 (2026-12-21)

- League details, managers: a running joke over 140 characters (or a never-mention line over 60) now gets a red message right under its box as you type, saying which line and by how much ("Line 2 is 152 characters, 12 over the 140 limit."), and the same for more than 8 lines. The save message names the line too.

## 1.21.0 (2026-12-21)

- One **Update** button in the top bar (it was Refresh) gets everything new in one click: this season's scores and results straight from Yahoo, then the player details (top performers, bench points, lineup awards), transactions and trades still missing for this season. It shows its progress ("Updating 3/14") and redraws the page when it's done. Only what isn't saved yet is downloaded.

## 1.20.0 (2026-12-20)

- New Weekly voice, **Brutal**, now the default (Trash talk and Light trash talk are still on the Tone switch):
  - meaner jokes in every pool, tried before the Trash talk ones;
  - losers get no silver lining: the "good news" line is just more bad news;
  - winners' "but" lines hit harder;
  - up to four jokes a paragraph (the fourth only when there's room) and up to 150 words;
  - meaner headlines, ledes, awards, power blurbs, running-joke connectors and matchup openers.
- Same limits as before: fantasy only, no profanity, and each manager's never-mention list is respected.

## 1.19.5 (2026-12-20)

- Keeper option cards: set column widths so a long "Can't keep" reason no longer pushes the points into the next card; the extra players open in the same table, so their columns line up with the top six; slightly wider cards so full names fit.

## 1.19.4 (2026-12-20)

- A keeper moved up a round because his team's pick was traded or two keepers cost the same round now counts down from the round he moved to the next year. Brock Bowers: a 10th moved to a 9th in 2025, so an 8th in 2026 and a 7th in 2027.
- A keeper put in an earlier round for no such reason still counts from his real cost (Bucky Irving costs a 12th in 2027).

## 1.19.3 (2026-12-19)

- Each keeper now carries where he was picked in the previous draft (round, pick and team), to check a keeper's cost against.

## 1.19.2 (2026-12-19)

- Fixed: trades with two or more draft picks (or players) in them couldn't be read, because Yahoo sends those as a list. Seasons with an unreadable trade are fetched again: click Get keeper data from Yahoo.

## 1.19.1 (2026-12-19)

- When a season's trades can't be downloaded, Problems to fix now shows what Yahoo answered instead of just asking again.
- If Yahoo turns down the paged request for trades, the app asks once more the plain way.
- One trade the app can't read no longer loses the whole season's trades; it's listed as a problem instead.
- league_snapshot.json notes what was saved of each season's trades (counts and the field names Yahoo sent), to check the traded picks against.

## 1.19.0 (2026-12-19)

- Traded draft picks on the Keepers page, from Yahoo's own trades (a pick traded during a season is a pick in next season's draft):
  - **Draft picks for 2027**: who owns other teams' picks and who traded theirs away.
  - **Every traded pick** since keepers began: whose pick it was, who sent it, who got it, and the player taken with it.
  - Each draft is checked against the trades (who picked in whose spot). A pick made in someone else's spot with no trade behind it, or a trade the draft doesn't show, is listed under Problems to fix.
- Keeper options use the picks: if a team's pick in a keeper's round was traded away, the card shows the earlier pick he'd have to use (hover for why).
- A keeper kept in an earlier round than his cost now says why: his pick in that round was traded (and to whom), or his other keeper took that round.
- The button is now **Get keeper data from Yahoo**. It also fetches each season's trades (about one request a season), and every update re-checks this season's trades.

## 1.18.6 (2026-12-19)

- Keeper options list everyone on each roster (the top six up front, the rest under "Show more"), ranked by the player's full-season points on any team, so a mid-season trade pickup like Christian Watson isn't buried under his few weeks on the new team. Hover a traded player for the split.

## 1.18.5 (2026-12-19)

- Keepers: a kept player's keeper years and cost follow him when he's traded. Drake London (kept by Matt & Tom in 2024, then by Tyler in 2025 and 2026) is in his third year and can't be kept in 2027; Kyren Williams (Frank in 2024 and 2025, Daniel in 2026) likewise.

## 1.18.4 (2026-12-19)

- Keepers: once Yahoo's marks have been fetched, a season with nobody marked says so (and, for the first keeper season, suggests starting a year later) instead of asking to fetch again.

## 1.18.3 (2026-12-19)

- Keepers: an undrafted pickup kept in 2024 cost a 7th (the rule then); a 10th since.
- Keepers: a manager keeping nobody, or just one, is a note under that season's table instead of a problem.

## 1.18.2 (2026-12-19)

- Fixed: "[WinError 5] Access is denied" saving the settings file on Windows when something (a page reading it, another copy of the app, an antivirus scan) had it open for a moment, which showed up as "Can't reach Yahoo". The app now reads the settings file only when it changed and retries a save for up to a couple of seconds.

## 1.18.1 (2026-12-19)

- **Keepers: nothing is guessed.** The Keepers page only uses Yahoo's own keeper marks. A season without them, a team Yahoo shows no keepers for, more than two keepers, a keeper missing from the draft, a keeper in a later round than his cost, a fourth straight year, or a 1st-rounder kept twice is listed under **Problems to fix** instead.
- **Keepers started in:** the page asks once which season the league started keeping players (Legacy: 2023) and leaves earlier seasons off. It can be changed at the top of the page.
- Next year's options only show once the latest season has Yahoo's marks.

## 1.18.0 (2026-12-19)

- **Keepers use Yahoo's own marks.** The first guess (a player a manager drafted who was already on that manager's roster) can't tell a keeper from a player the manager simply drafted again, which got Frank's 2026 keepers wrong. Yahoo marks keepers on its rosters, so the Keepers page now has **Get keeper marks from Yahoo**: a one-time fetch of each team's first-week roster and each season's draft (about 13 requests a season). Seasons with Yahoo's marks use them; any without still show the guess, labeled as one.
- Rosters downloaded from now on keep Yahoo's keeper mark, and draft results keep any extra details Yahoo sends.

## 1.17.0 (2026-12-19)

- **Keepers** (History → Keepers). Worked out from each season's draft and rosters (the player details download), using the league's rules: two a year, the first year at the round he was drafted the year before, one round earlier each year after, three years at most, a 1st-rounder only once, an undrafted pickup in the 10th. Shows:
  - **Keeper options for next season:** everyone on each team's latest roster, the round he'd cost, how many years he's been kept, and who can't be kept and why.
  - **Keepers by season:** who each manager kept, the round it took up, which year of the three it was, and his points that season; a note when an earlier round was used (a traded pick, or two keepers in one round).
  - Best keepers ever, best bargains (6th round or later), biggest busts (rounds 1–4), the most-kept players, and keepers by manager.
- Traded draft picks aren't in Yahoo's data, so check those yourself when planning.

## 1.16.0 (2026-12-19)

- **League's first season** (League details). Yahoo can have seasons from before the league counts its history. Pick the season the league started and everything earlier is left out of every page: records, titles, head-to-head, the Record Book, Elo and The Weekly's history lines. Pick the earliest season again to bring them back; nothing is deleted.

## 1.15.1 (2026-12-19)

- Fixed: league details (nickname, Name to show, favorite team, running jokes, never-mention) entered for a manager who was then merged into another with "Same person as" were left behind, so the merged manager showed his Yahoo team name. They now follow the merge: blanks get filled in, and jokes and never-mention lists are combined.

## 1.15.0 (2026-12-19)

- **A write-up for every matchup.** Each game of the week (besides the Game of the Week, which already had one) gets its own paragraph under its card: how it went, who carried each side, the history between the two managers (series record and streak, their last meeting, the series' biggest beatdown, playoff meetings, total points), what it means for the standings and playoff odds, a joke, and sometimes one of your running jokes. They're in the exported week too.
- **Trash talk is meaner.** The everyday sentences in the Manager by manager roundups (results, scoring ranks, the all-play, streaks, projections, bench points, playoff odds, what's next) now have harsh versions, and each roundup gets a third joke and a little more room (up to 130 words). Light trash talk is unchanged.
- Series lines no longer say someone "owns" a rival over a one- or two-game edge.

## 1.14.0 (2026-12-19)

- **Opens from your computer instead of waiting on Yahoo.** Yahoo's answers are saved the first time they're asked for, so the app and every tab (including the Yahoo reports: Scoreboard, Rosters, Players, Transactions, Draft and the rest) open from disk. Finished seasons are never asked for again. Anything that can still change is shown right away and re-checked with Yahoo in the background (one request at a time, at most every couple of minutes); if something new turned up, the page redraws once and says so.
- **Pages that take work to build are saved too** (Playoff odds, The Weekly, the Hall of Champions, managers, Elo), so the next start doesn't rebuild them unless the games, your league details or player details changed.
- **Refresh** in the top bar asks Yahoo right away for anything that can still change.
- The very first start after updating still asks Yahoo once while it saves everything.

## 1.13.0 (2026-12-19)

- **Plain-English explanations everywhere.** Every page has a short line under its title saying what it is. Every panel and chart has an (i) you can click for what it shows. Every button, dropdown and menu item explains itself when you hover over it. They all live in one file (web/js/help.js).
- Fixed: the Elo page could show a manager's Yahoo initials on their avatar instead of their nickname's.

## 1.12.0 (2026-12-19)

- **Opponents' big nights**, a second kind of luck. A win is stolen when you lose a game in which you outscored what that opponent usually scores (his average that season, not counting this game). A win is gifted when you win while scoring less than his usual. The Luck Lab has a new table with each manager's career steals, gifts and net (plus this season's), a Career luck column for it, and a line in the headline about who's lost the most. Each profile shows the net under Career luck. The original luck number (wins vs expected) is unchanged.

## 1.11.0 (2026-12-19)

- **Nicknames show everywhere.** A manager's nickname (League details → Managers) now replaces the Yahoo name on every page, including Standings, Weekly scoring, Team vs Team, Team schedule, Rosters and Teams, which used to show Yahoo's names. Name to show, if filled in, wins over the nickname. Avatar initials follow the name shown.
- **league_snapshot.json.** The app keeps a copy of the league's numbers in its folder, with your merges and names applied, so numbers worked out outside the app match what the app shows. It has no keys, sign-in tokens, money or running jokes, and it's safe to delete.
- Fixed: on some laptop-width screens the top bar and the Record Book ran off the right edge.

## 1.10.1 (2026-12-19)

- Fixed: the Record Book showed Best win % as a 0 or 1 instead of the percentage. Best win %, Best record and Worst record now show as percentages (61.2%), here and in a manager's League records held.
- Fixed: Lowest score in a win and Biggest playoff win were rounded to whole numbers; they now show one decimal like other scores.

## 1.10.0 (2026-12-19)

- **Split championships.** On League details, pick the year and the second champion. Both count as champions everywhere: title counts, the Hall of Champions banner (both names on one banner), profiles, records and that season's write-up. The Belt is shared that year and both hand it to the next champion. The Plate isn't affected.
- Fixed: a fresh start could fail to load The Weekly the first time (two requests building the playoff odds at once).
- Fixed: a manager's Honors listed each Plate year twice.

## 1.9.0 (2026-12-18)

- **Managers are matched properly across seasons.** Yahoo hides account IDs, and for some managers their name too. When a name is hidden, the app now follows the team name across seasons (including slightly changed or cut-off names) instead of treating each season as a new person. It never joins two teams from the same season.
- **League details, Managers:** each manager now has **Same person as** (merge two managers you know are the same person, with Undo) and **Name to show** (a real name for managers Yahoo only shows as a team name).

## 1.8.0 (2026-12-18)

- **The Belt now means champion.** Whoever wins the title holds the Belt until next year's champion takes it. A belt icon marks the reigning champion everywhere, the Hall of Champions shows the Belt's full lineage (each title as a handoff from one champion to the next, longest hold, back-to-backs), the title week's write-up gets a Belt ceremony, and manager profiles list their Belt years.
- The weekly pass-it-on Belt is gone: no more "defense No. 6" lines, reigns or Belt records. The page is now **Elo ratings**.

## 1.7.1 (2026-12-18)

- The Game of the Week intro and the head-to-head record lines are now as harsh as the rest of Trash talk.
- Fixed: "Biggest upset" showed 100%. For finished games Yahoo reports the final result (100% or 0%), not the pre-game chance, so those numbers are now ignored everywhere.

## 1.7.0 (2026-12-17)

- **Trash talk got mean.** The default write-up voice is now semi-mean and harsh: no soft landings for losers, winners get called lucky, and everyone takes at least two shots a week. It stays on fantasy only: lineup calls, waiver moves, drafts, records, series history, the Plate. Never anyone's real life, and no profanity so you can add your own. The Plate ceremony is brutal.
- The friendlier voice from 1.6 is still there as **Light trash talk**.
- Bench points in a write-up show 1 decimal unless they sit next to a 2-decimal score.

## 1.6.2 (2026-12-16)

Fixes from a code review:
- The app only answers when it's opened as 127.0.0.1 or localhost, so a malicious web page can't reach it by pointing its own name at your PC.
- Settings are saved safely: a crash mid-save can't wipe the sign-in, and a Yahoo sign-in refresh during a long download no longer undoes a setting you just changed.
- Switching demo mode stops a player-detail download that's running, so demo and real data never mix.
- A dropped connection or timeout is retried (up to 3 times) instead of cancelling a whole history download.
- Odd requests get a clear "bad request" instead of a server error.

## 1.6.1 (2026-12-16)

- The Trophy Room is now the **Hall of Champions**, since the league plays for championships, not a trophy.

## 1.6.0 (2026-12-16)

- **Trash talk is the new default voice of The Weekly**: every number is still checked against the data, but every manager's paragraph now carries a jab or two about bad starts, points left on the bench, streaks, lopsided series, lucky schedules and Plate threats. Winners get needled too. Jokes don't repeat within a week, or for the same manager within about a month. Broadcast, Hype and Analyst are still a click away.
- **Managers section in League details**: a nickname, favorite NFL team, running jokes and a never-mention list for each person. The Weekly calls back to the running jokes now and then (about one week in three, never two weeks running) and never writes anything on the never-mention list. Saved on your PC only.
- Text boxes match the rest of the app, and save errors name the person instead of an internal ID.

## 1.5.0 (2026-12-16)

- **Yahoo status button** in the top bar: green when Yahoo is answering, amber while you wait for Yahoo to turn on access, gray when you're not signed in, red when Yahoo can't be reached. Click it for Yahoo's exact message, when it was last checked, and a Check now button. It works in demo mode too, so you can see the day access turns on without leaving the demo.
- When demo mode is off and Yahoo refuses, a message at the top of every page shows why (1.4.0 hid that error on the new pages).
- The check is light on Yahoo: one small request when the app opens or when you click Check now, and the answer is reused for 10 minutes.
- The top bar fits on smaller screens: some buttons show just their icon below 1500 and 1024 pixels wide.

## 1.4.0 (2026-12-16)

- **New look and navigation**: the menu is grouped into This week, Season, History and League, and collapses to icons. The Season and Week pickers stay put as you move between pages. Ctrl K jumps to any page or manager, and every page has its own address, so refresh and back work. Home is the new start page, and it all works on a phone.
- **Manager badges**: every manager has their own color and initials badge everywhere, with marks for the reigning champion, the Belt and the Plate.
- **The Weekly**: a recap for any week with a headline, Game of the Week, awards, power rankings, the playoff picture, the Plate watch and a paragraph for every manager, in four tones (Broadcast, Hype, Analyst, Roast). Every number is checked against the data. Copy it for the group chat or export the week to a file.
- **The Plate**: last place at the end of the regular season gets it. Plate odds all season, a Plate line in the standings, the hand-off in The Weekly and the full history in the Trophy Room.
- **New pages**: Home; Standings with expected wins, luck, streaks, last 5, trend lines and playoff odds; Power Rankings; Playoff Odds (as a percent or American odds); Managers and a profile for each manager; Trophy Room; Record Book; Luck Lab; Elo & the Belt.
- **Broadcast**: plays the selected week as a full-screen slideshow for the stream.
- **Player details (optional)**: a one-time download of weekly rosters, saved on your PC and never repeated. It adds top performers, bench points and lineup awards to The Weekly.
- **League details**: set the season the Plate started and this season's buy-in and payouts, which only show as what's at stake this season. Saved on your PC only.
- **Demo league** now has 12 teams and player-level data. The old demo data is rebuilt automatically.

## 1.3.0 (2026-12-15)

- **Schedule swap** in League History: every team's record with every other team's schedule for any season, as a color-coded grid (gold = actual, blue = better, red = worse), with all-play win %, each team's best schedule, a chart of possible wins with any schedule, and who was most robbed or luckiest.

## 1.2.0 (2026-12-14)

- **New sidebar layout**: every report and League History view is in a menu on the left, and opens as soon as you click it. The Get stats button is gone.
- Filters (team, week, year and so on) reload the page as soon as you change them; Refresh sits at the top.
- League and Season pickers moved to the bottom of the menu.
- Stream mode hides the menu.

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
