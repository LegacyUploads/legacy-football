# Legacy Football: design system (target 1.4.0)

Source material: `docs/RESEARCH.md` section 2 (what Sleeper, ffwrapped, ESPN, Yahoo and design galleries do).
This file is the decision record; where it and the research disagree, follow this file.

## Direction

A night-game broadcast for a 10+ year friends league: dense, confident, numbers-first, with gold reserved for
champions, #1 and the primary action. It is streamed to the league over Discord, so it must read at 1080p after
compression. Keep it dense; ESPN's 2025 redesign was hated for going big and blurry.

## Tokens

| Token | Value | Use |
|---|---|---|
| `--bg` | `#0A1120` | page |
| `--surface-1` | `#0F1A2E` | sidebar, sunken areas |
| `--surface-2` | `#15233C` | cards, panels |
| `--surface-3` | `#1C2D4B` | raised / hover |
| `--hairline` | `#243552` | borders, grid lines |
| `--text-1` | `#EAF0FA` | primary text |
| `--text-2` | `#A6B3CC` | secondary text (≥ 4.5:1 on surface-2; verify) |
| `--text-3` | `#6F7E9B` | tertiary labels only at ≥ 13px; never body copy |
| `--gold` | `#F5B82E` | #1, champion, selected, primary action |
| `--win` | `#34C38F` | win state, always with "W" or ▲ |
| `--loss` | `#F0506E` | loss state, always with "L" or ▼ |
| `--info` | `#4FA3FF` | luck-good, links in charts |
| chart series A / B | `#338CED` / `#E76624` | two-way comparisons (validated) |
| diverging | blue `#338CED` → gray `#3A4A66` → red `#EB6263` | above/below, luck, margins |
| heat scale | `#2E7D4F #6AA84F #C9C13A #F2B33A #F07D32 #E0423A #A8161C` | weekly scoring heat map (owner's choice: like his ISP report) |

Radius: 10px cards, 6px chips, 999px pills. Raised surfaces get lighter, not heavier shadows.
Win/loss green vs red only separates ~6.6 ΔE for deuteranopes, so W/L must always carry a letter, arrow or shape.

## Type

Barlow (body, numbers) and Barlow Condensed 600/700 (display, eyebrows, labels, H1s, big numbers) from Google Fonts.
Scale: 12, 14 (tables), 16 (body), 20 (card titles), 28 (tile values), 44 (H1), 56-72 (hero), broadcast 96-120.
Line height 1.2 display, 1.5 body; prose ≤ 72 characters wide. `font-variant-numeric: tabular-nums` in tables and on axes only.
Eyebrows (small condensed caps with +0.08em tracking) are allowed as the broadcast vernacular, but only above H1s,
on award-card header strips and in broadcast mode. Everything else is sentence case.

## Numbers (shared rules with the engine)

- **Points:** 1 decimal, rounded half-up. When two scores in a pair would read the same at 1 decimal, or the margin is
  under 0.1, both scores and the margin get 2 decimals (112.08–112.07, won by 0.01). Applies to every pair: score strip,
  matchup cards, scoreboard, versus, H2H, records, broadcast.
- **Probabilities:** "<1%" for 0 < p < 0.005 and ">99%" for p ≥ 0.995; "100%" only when clinched (or the season is
  over) and "0%" only when eliminated (or over). Meters are full or empty only in those cases. Playoff, bye, title and
  Plate odds all follow this. American odds only for 1% ≤ p ≤ 99%; otherwise "Clinched", "Out" or "—".
- **Standings:** `rank` is the regular-season standing (record, then points for); `final_rank` is the playoff finish.
  Finished seasons name the best record (with the tiebreak when needed) and the champion separately.
- **The Plate's name in running text:** "the Plate" mid-sentence; "The Plate" only in titles and at a sentence start.

## Manager identity kit (do first)

- Every manager (pid) has a fixed identity color (12-color set, from `/api/history` `people[].color`), a monogram
  (`initials`, Barlow Condensed 700 on a disc of their color), and a Yahoo logo/avatar when one exists.
- Avatar sizes: 20 (inline), 28 (tables), 40 (cards), 96 (profile hero). 2px ring in the manager's color.
  The reigning champion gets a gold ring plus the belt glyph (the Belt belongs to the reigning champion; tooltip
  "Reigning champion: holds the Belt (2025 title)"); the Plate holder gets a plate glyph. Crests under 40px carry one
  badge (the Belt first, then the Plate).
- **No trophy imagery.** There is no physical trophy; the champion's reward is money. The label is "Champion" and the
  visuals are the manager, the team and the year (gold pennants, rafters banners). Good weekly awards use a gold star.
- Fallback identity colors follow the engine's rule: no two people in the same season share a color; a replacement
  may reuse a departed manager's color, so names and initials always stay visible.
- Always show the manager's name with (or under) the team name, because team names change every year.
- Identity colors go on avatars, banners and chips only. Charts with many managers use emphasis instead of a
  rainbow: the selected or hovered manager in gold, everyone else gray at ~30%; or small multiples.

## Navigation

Left sidebar (keep), collapsible to a 64px icon rail, groups:
- **Home**
- **This week:** The Weekly, Scoreboard
- **Season:** Standings, Power Rankings, Playoff Odds, Weekly scoring (heat map), Team vs Team, Team schedule, Rosters, Players, Transactions, Draft
- **History:** Managers, Hall of Champions, Record Book, Head-to-head, Rivalry grid, Luck Lab, Median scoring, Schedule swap, Elo ratings
- **League:** Teams and managers, Scoring settings

A global season/week picker in the top bar persists across pages. Ctrl-K opens a quick search over pages and managers.
Sub-views use in-page segmented tabs; never nest deeper than 2 levels. Every page answers its URL hash (`#/standings`,
`#/manager/<pid>`, `#/weekly/2026/13`) so refresh and back/forward work.

## Page anatomy (summary panel 2.0)

Eyebrow + H1 → an auto-generated headline sentence (a fact, not a description) → one hero figure (≥ 48px) →
3-4 stat tiles (label 13px sentence case, value 28-32px, optional signed delta and 12-point sparkline with the current
point in gold) → the chart → a collapsible "How it's calculated" → the table. Show a table view for every chart.

## Components (build as reusable JS render functions in a components file)

- **Avatar / crest**, **manager chip** (avatar + name + team), **streak pill** (`W3` / `L2`, tinted, letter always),
  **last-5 markers** (filled = W, hollow = L, half = T; shape carries meaning), **sparkline** (88×24, 2px, gold last point),
  **odds meter** (64px bar + %; optional American odds e.g. +400 / −300: p < 0.5 → +100(1−p)/p, p ≥ 0.5 → −100p/(1−p)),
  **delta** (▲/▼ + number, diverging color), **tier band**, **info popover** (ⓘ).
- **Matchup card**: two rows (32px avatar, team 16/600, manager 12 muted, projection 12 muted, score 28/700 right);
  winner full opacity with a small gold ▶, loser text at 60%; footer: margin pill, tags (GOTW, UPSET, NAIL-BITER,
  BLOWOUT), two-tone win-probability bar when known.
- **Score strip**: one mini card per matchup (~72px tall), horizontally scrollable.
- **Award card**: 40px header strip on surface-3 (24px avatar, award name in condensed caps 13px, gold trophy icon for
  good awards, a red broken-trophy/toilet icon for shame awards), body: name 18/600 left, value 24/700 right, context line.
  2 columns (3 in broadcast).
- **Charts** (SVG, existing helpers extended): bump chart (rank by week, emphasis on hover), dumbbell (wins vs xW),
  strip plot (all scores in a week with a median line), career-finish chart (season × final rank, 1 at top, gold dot =
  title, red dot = last), odds small multiples, Elo line with emphasis. Rules: never dual-axis; bars ≤ 24px thick with
  4px rounded data ends; 2px lines; markers ≥ 8px with a 2px surface ring; hairline gridlines; reference lines 1.5px
  dashed with a label; legend only when ≥ 2 colored series; hover tooltips everywhere.

## Pages (new in 1.4.0)

- **Home ("League HQ")**: masthead (eyebrow "2026 season · Week 14", league name H1, meta chips, season/week picker,
  Broadcast button) → score strip → row A: The Weekly teaser (headline + 3 labeled facts + link) | playoff picture
  (clinched / in / bubble with odds meters) → row B: 4 stat tiles (top score, closest game, biggest upset, bench blunder
  or luckiest win) → row C: mini standings (playoff line, streak pills, playoff %) | power movers (riser and faller with
  rank sparklines) → row D: three "Did you know?" fact cards → row E: On this day | Records watch → row F: reigning
  champion banner, most titles, one "Games we still talk about" card. Off-season: champion spotlight instead of row A.
- **The Weekly**: masthead "The Legacy Ledger · Week 14", headline, lede; main column: Game of the Week, matchup
  report cards, manager paragraphs (with avatar and result pill); right rail: score strip/scoreboard, award cards, power
  movers, playoff picture; week picker; tone switch (Broadcast / Hype / Analyst / Roast); "Export this week" button
  (calls `/api/export/week` and shows the saved file names); "Copy for group chat" (plain text).
- **Standings 2.0** (columns): # (condensed 20px, seed badge, CLINCHED/BYE/ELIM chips), Team (28px avatar, team 15/600,
  manager 12 muted), W-L(-T), PF, PA, xW, Luck (signed ▲/▼), Streak pill, Last 5, PF trend sparkline, Playoff % meter.
  52px rows, sticky header, click a row to open the manager profile. Dashed "Playoff line"; bye zone tinted gold ~6%;
  last place tinted red ~6% labeled "Sacko zone".
- **Power Rankings**: ranked list with ▲/▼ movement, tier bands, one-line blurbs, bump chart below.
- **Playoff Odds**: meter list (playoff / bye / title / last), seed distribution bars, odds history small multiples,
  clinched/eliminated chips, American odds toggle.
- **Managers** (grid of manager cards) and **Manager profile**: hero (~220px, gradient from the manager's color at
  35% to the surface, giant monogram watermark at ~6% opacity, 96px avatar, "Manager since 2015 · 12 seasons", team-name
  chips, title pennants) → KPI tiles → tabs: Overview (career-finish chart, trophy cabinet, nemesis/victim/rival cards,
  signature games, badges) · Seasons · Head-to-head · Records.
- **Hall of Champions**: champion "rafters" (banner per year in the champion's color, a dimmer row for the Sacko), the
  Belt lineage right under them (the current holder, each title as a handoff "from X to Y", newest first, back-to-back
  holders and the longest hold), titles by manager, Hall of Fame / Hall of Shame plaques, playoff appearance grid (manager × season, gold = title).
- **Record Book**: categories as segmented tabs; top 10 each; raw / era-adjusted toggle.
- **Luck Lab**: dumbbell chart (actual wins vs xW) for a season, career luck table, unluckiest seasons ever, manager ×
  season luck heat map (diverging blue-gray-red).
- **Elo ratings**: Elo lines (emphasis), current ranking, peaks, biggest upsets. (The weekly lineal Belt is gone: the
  Belt belongs to the reigning champion and lives in the Hall of Champions.)

## The Plate (league punishment)

Last place in the regular-season standings, once the regular season is final, gets **the Plate**: a license plate
cover reading "I SUCK AT FANTASY FOOTBALL" that stays on their car for a year, then goes to the next season's loser.
The display name comes from the API (`plate.name`, default "The Plate"); the word "Sacko" never appears in the UI.

- **Glyph:** a small inline-SVG plate (rounded rectangle, two bolt dots, a line of lettering). On avatars it is a
  badge at the top right (off-white plate, navy mark, black rim), alongside the reigning champion's belt glyph,
  with the tooltip "Has the Plate on their car (2025 season)". Shown for the current holder only.
- **Plate visual:** an original plate in a black frame. Off-white plate, navy embossed lettering with the holder's name,
  the season small at the top, two bolts, and the frame's own text "I SUCK AT FANTASY FOOTBALL" along the bottom
  (caps are fine: it's the object's real text). Never imitate a real state's design. Tilted about 2° with a soft drop
  shadow where it's the hero (Hall of Champions, the Weekly ceremony, broadcast).
- **Color:** the plate's off-white (#F1EEE4) and navy (#1B2A4A) are reserved for the Plate; Plate odds meters and the
  Plate line use the loss color, never gold.
- **Where it shows:** Hall of Champions centerpiece (framed plate hero, handoff lineage newest first with record, PF and how
  close it was, then Most Plates / Back-to-back / Close calls / Never had it); Home Plate card (holder + small plate,
  and the bottom 3 with odds in the last 3 weeks of the regular season); a red dashed "Plate line" above last place in
  Standings 2.0 during the regular season; the "<plate name> odds" column in Playoff Odds (with Clinched and Safe
  marks, American odds apply); the Plates KPI, Plate seasons (red dots) and close calls on the manager profile; the
  Weekly's Plate watch and featured ceremony card (nothing at all when both are null); "Plate watch" and "Plate
  ceremony" broadcast slides. The lowest-score weekly award is "Plate Material".

## Money

Only this season's purse is shown (`purse` from /api/insights and /api/weekly): during the current season's playoffs,
"$700 to the champion, $400 for 2nd, $100 for 3rd", then this year's winners once the final is decided. No all-time or
past-season money anywhere. Format "$1,200" (cents only when present). The buy-in and payouts are entered on the
League details page (League group), which also holds the Plate's name and first season.

## Broadcast mode (stream mode upgraded)

Hides the sidebar and controls; 1920×1080 safe area with 64px margins; body ≥ 24px, tables ≥ 20px, hero 96-120px.
A slideshow playlist for the selected week: title card → score strip → Game of the Week → awards (2 slides) → power
movers → playoff odds → records watch → on this day → next week's marquee matchup. Auto-advance every 12 s with a thin
progress bar; ←/→ to step; Space to pause; Esc exits. No hover-only information in broadcast. Never show money.

## Motion

Count-up on hero numbers (400-600ms ease-out) once per page load; bump chart lines draw in once. Cards lift 2px and move
to surface-3 on hover. Keep the previous render at reduced opacity while refetching (no skeleton flash).
Respect `prefers-reduced-motion`. No other ambient animation.

## Mobile (secondary)

≤ 820px: the sidebar becomes a drawer; grids stack; tables keep a sticky first column and scroll horizontally;
the score strip stays swipeable.

## Constraints

Plain HTML/CSS/vanilla JS served by the stdlib server; Google Fonts is the only network asset; no frameworks, no build
step. Keep `prefers-reduced-motion`, visible keyboard focus (gold outline), real `<button>`/`<a>` elements, `aria-label`
on icon-only buttons, and ≥ 4.5:1 text contrast.
