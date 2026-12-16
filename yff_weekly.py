"""
yff_weekly.py - The Weekly: a recap of one week, written from facts.

How it works (docs/RESEARCH.md 3.2-3.9):
1. Compute facts per week and per manager (each fact has a type, an interest weight and the numbers it
   rests on). Matchup scores (M) always; rosters (R), transactions (T), projections (P) and the draft (D)
   add facts only when that data exists for the week.
2. Render with templates: several phrasings per fact type and tone, the margin verb ladder, and a
   generator seeded by (season, week, tone, manager), so a re-run gives the same words.
3. Check: every number in every generated sentence must trace back to the facts (facts_check).

Tone rules: roast results and decisions, never people; every jab carries a number; winners get a "but",
losers a silver lining; the week's main roast target rotates (never the same manager two weeks running);
a manager's dont_mention list in the lore file keeps those words out of anything written about him.

Standard library only.
"""

import math
import random
import re
from collections import defaultdict

import yff_stats as S

TONES = ("broadcast", "hype", "analyst", "roast")
FACT_CAP = 4                # no optional fact type in more than this many paragraphs a week
MIN_WORDS, MAX_WORDS = 60, 110

WEIGHTS = {"record": 100, "playoff": 95, "optimal": 80, "allplay": 70, "odds": 60, "belt": 55, "upset": 52,
           "streak": 50, "h2h": 45, "dud": 40, "waiver": 35, "power": 33, "projection": 30, "luck": 28, "standing": 26,
           "plate_clinched": 90, "plate_escape": 85, "plate_odds": 60, "plate_holder": 20, "purse": 55,
           "draft": 25, "outlook": 24, "margin": 22, "trend": 18, "median": 16, "opp": 15, "elo": 15, "projected": 14, "career": 13,
           "season_rank": 12, "league": 11,
           "pregame": 12}


# --------------------------------------------------------------------------- number formatting

def pts(x, d=1):
    return f"{x:,.{d}f}"


def margin_str(m):
    return f"{m:.2f}" if m < 1 else f"{m:.1f}"


def pct_str(p):
    v = int(round(100 * p))
    if 0 < p < 1:
        v = min(99, max(1, v))
    return f"{v}%", v


def odds_str(p):
    """American odds for prose; left out (empty) when the probability rounds to 0% or 100%-ish."""
    a = S.american(p)
    if a is None:
        return None
    if p < 0.015 or p > 0.985:
        return ""
    return f"+{a}" if a > 0 else "\u2212" + str(abs(a))


_AN = re.compile(r"\b([Aa]) (?=8|1[18](?:[.\-%]|\b))")


def an_fix(text):
    """'a 8-game skid' -> 'an 8-game skid' (8, 11, 18, 80-89 ... are read with a vowel sound)."""
    return _AN.sub(lambda m: m.group(1) + "n ", text) if isinstance(text, str) else text


TEXT_KEYS = {"headline", "lede", "text", "paragraph", "context", "blurb"}


def polish(o):
    """Grammar touch-ups on every generated text field."""
    if isinstance(o, dict):
        return {k: (an_fix(v) if k in TEXT_KEYS else polish(v)) for k, v in o.items()}
    if isinstance(o, list):
        return [polish(x) for x in o]
    return o


def rec_str(r):
    return S.rec_str(r)


def rec_nums(r):
    return [r["w"], r["l"], r["t"]]


def ordinal(n):
    return S.ordinal(n)


def verb_win(m):
    if m < 3:
        return ["survived", "squeaked past"]
    if m < 10:
        return ["edged"]
    if m < 25:
        return ["handled"]
    if m < 50:
        return ["rolled", "rolled past"]
    return ["demolished"]


def verb_loss(m):
    if m < 3:
        return ["lost a squeaker to", "was nipped by"]
    if m < 10:
        return ["was edged by"]
    if m < 25:
        return ["was handled by"]
    if m < 50:
        return ["got rolled by"]
    return ["was demolished by"]


def money(x):
    """$700, $1,200 or $12.50."""
    return f"${x:,.0f}" if float(x).is_integer() else f"${x:,.2f}"


def posf(pos):
    """'RB,WR' -> 'RB/WR' for prose."""
    return "/".join(x.strip() for x in str(pos or "").split(",") if x.strip())


def wc(text):
    return len(text.split())


# --------------------------------------------------------------------------- phrasing

class Voice:
    """Picks template variants: seeded by (season, week, tone, family, pid) and rotated within the week so
    neighbouring paragraphs don't share phrasing. Deterministic given the same inputs and order."""

    def __init__(self, season, week, tone):
        self.base = f"{season}-{week}-{tone}"
        self.tone = tone
        self.recent = defaultdict(list)

    def pick(self, family, options, key=""):
        if isinstance(options, dict):
            options = options.get(self.tone) or options.get("broadcast") or []
        if not options:
            return ""
        rng = random.Random(f"{self.base}-{family}-{key}")
        used = self.recent[family]
        keep = max(0, len(options) - 1)
        fresh = [i for i in range(len(options)) if i not in used[-keep:]] if keep else [0]
        i = rng.choice(fresh or list(range(len(options))))
        used.append(i)
        return options[i]


LEAD_W = {
    "broadcast": ["{n} ({t}) {v} {o} {s}-{os}.",
                  "{n}'s {t} {v} {o} by {m}, {s} to {os}.",
                  "It finished {s}-{os}, and {n} ({t}) {v} {o}.",
                  "{n} ({t}) {v} {o}'s {ot} {s}-{os}.",
                  "Final: {t} {s}, {ot} {os}. {n} {v} {o} by {m}."],
    "hype": ["{n} ({t}) {v} {o} {s}-{os}!",
             "Big week for {t}: {n} {v} {o} by {m}, {s}-{os}!",
             "{n} came to play! {t} {v} {o} {s}-{os}.",
             "Put it on the board: {n} ({t}) {v} {o}, {s}-{os}!",
             "{s} points and a W: {n} ({t}) {v} {o}!"],
    "analyst": ["{n} ({t}) beat {o} {s}-{os}, a margin of {m}.",
                "{t} {s}, {ot} {os}: {n} {v} {o} by {m} points.",
                "Result: {n} ({t}) over {o}, {s}-{os} (+{m}).",
                "{n} ({t}) won by {m} against {o}, {s} to {os}."],
    "roast": ["{n} ({t}) {v} {o} {s}-{os}.",
              "{n}'s {t} {v} {o} {s}-{os}.",
              "{o} ran into {n} ({t}) and lost by {m}, {os}-{s}.",
              "{n} ({t}) {v} {o} by {m}, {s}-{os}.",
              "Scoreboard: {n} ({t}) {s}, {o} {os}."],
}
LEAD_L = {
    "broadcast": ["{n} ({t}) {v} {o}, {s}-{os}.",
                  "A {m}-point loss for {n} ({t}), who {v} {o} {s}-{os}.",
                  "{n}'s {t} {v} {o}'s {ot}, {s}-{os}.",
                  "{o} beat {n} ({t}) {os}-{s}.",
                  "{n} ({t}) came up {m} short against {o}, {s}-{os}."],
    "hype": ["Tough one for {n}: {t} {v} {o}, {s}-{os}.",
             "{n} ({t}) {v} {o} {s}-{os}. It happens to the best of them.",
             "Not {n}'s week: {t} {v} {o}, {s}-{os}.",
             "{n} ({t}) fought, but {o} took it {os}-{s}."],
    "analyst": ["{n} ({t}) lost to {o} {s}-{os}, a {m}-point margin.",
                "{t} {s}, {ot} {os}: a {m}-point loss for {n}.",
                "Result: {o} over {n} ({t}), {os}-{s} (\u2212{m}).",
                "{n} ({t}) finished {m} behind {o}, {s} to {os}."],
    "roast": ["{n} ({t}) {v} {o}, {s}-{os}, and the box score is not kind.",
              "{s} points. That's what {n} ({t}) brought to a {os}-point fight with {o}.",
              "{n} ({t}) {v} {o} by {m}.",
              "{n}'s {t} {v} {o} {s}-{os}.",
              "{o} {os}, {n} ({t}) {s}. Do the math."],
}
LEAD_PO_W = {"broadcast": ["{n} ({t}) {v} {o} {s}-{os} in the {label}.", "In the {label}, {n} ({t}) {v} {o} {s}-{os}."],
             "hype": ["{n} ({t}) {v} {o} {s}-{os} in the {label}!", "{label_cap} glory: {n} ({t}) {v} {o}, {s}-{os}!"],
             "analyst": ["{label_cap}: {n} ({t}) beat {o} {s}-{os}, a margin of {m}."],
             "roast": ["{n} ({t}) {v} {o} {s}-{os} in the {label}.", "In the {label}, {n} ({t}) {v} {o} by {m}."]}
LEAD_PO_L = {"broadcast": ["{n} ({t}) {v} {o} {s}-{os} in the {label}.", "In the {label}, {o} beat {n} ({t}) {os}-{s}."],
             "hype": ["{n} ({t}) {v} {o} {s}-{os} in the {label}. What a run, though."],
             "analyst": ["{label_cap}: {n} ({t}) lost to {o} {s}-{os}, a {m}-point margin."],
             "roast": ["{n} ({t}) {v} {o} {s}-{os} in the {label}.", "In the {label}, {n} ({t}) {v} {o} by {m}."]}
LEAD_T = {"broadcast": ["{n} ({t}) and {o} tied at {s}. Nobody blinked.", "A tie: {n} ({t}) {s}, {o} {os}."],
          "hype": ["Dead even! {n} ({t}) and {o} both finished at {s}."],
          "analyst": ["{n} ({t}) and {o} tied, {s}-{os}."],
          "roast": ["{n} ({t}) and {o} tied at {s}, so neither of them gets to brag."]}
# hype and roast add a short kicker after the result, matched to the margin
KICK_W = {
    "hype": {"close": ["What a finish!", "Clutch!", "Heart rates: elevated."], "tight": ["Gutsy win!", "Big-time finish.", "Got it done!"],
             "solid": ["Business handled!", "Clean and professional.", "Never in doubt!"],
             "big": ["Statement made!", "That's a message to the league.", "Dominant!", "Total control!"],
             "huge": ["Total domination!", "Call off the dogs!"]},
    "roast": {"close": ["Somebody had to win it.", "Both teams will want the tape burned.", "A win is a win, apparently."],
              "tight": ["Nothing to write home about, but here we are.", "Not pretty. Counts anyway."],
              "solid": ["Never really in doubt.", "Clean enough.", "Routine, if not exactly pretty.", "No drama required."],
              "big": ["It was over before the late games kicked off.", "Mercy rule territory.", "Not a fair fight.",
                      "The other side checked out early."],
              "huge": ["Someone call the authorities.", "That one should come with a warning label."]},
}
KICK_L = {
    "hype": {"close": ["So close!", "Agonizing!"], "tight": ["Right there, just short."], "solid": ["They'll be back."],
             "big": ["Chin up!"], "huge": ["Shake it off!"]},
    "roast": {"close": ["So close, and still an L.", "Agonizing, and fully deserved."], "tight": ["Close-ish. Still an L."],
              "solid": ["Not a great look.", "Outplayed, plain and simple.", "That one stings a little."],
              "big": ["The film session will be short and painful.", "Rough watch.", "Never had a chance.", "Ouch."],
              "huge": ["Thoughts and prayers.", "That box score needs a parental advisory."]},
}


def margin_band(m):
    return "close" if m < 3 else "tight" if m < 10 else "solid" if m < 25 else "big" if m < 50 else "huge"


WHY_TOP_R = {
    "broadcast": ["{p} ({pos}) led the way with {pp}.", "{p} carried the load at {pos} with {pp}.",
                  "The headliner was {p}, who put up {pp} at {pos}.", "{pos} {p} set the tone with {pp}.",
                  "{p} ({pos}) was the difference-maker with {pp}.", "Most of the damage came from {p} ({pos}), who scored {pp}."],
    "hype": ["{p} ({pos}) went off for {pp}!", "{pp} from {p} at {pos}. Sheesh.", "{p} ({pos}) brought the fireworks: {pp}.",
             "{p} ({pos}) was unstoppable: {pp}!", "MVP of the week: {p} ({pos}) with {pp}!"],
    "analyst": ["Top contributor: {p} ({pos}), {pp}.", "{p} ({pos}) supplied {pp} of the {s}.",
                "The biggest share came from {p} ({pos}) with {pp}.", "{p} ({pos}) led all starters on the team with {pp}.",
                "Leading scorer: {p} ({pos}), {pp}."],
    "roast": ["{p} ({pos}) scored {pp}, which did most of the work.", "{p} ({pos}) delivered {pp} and deserves a cut of the credit.",
              "{p} ({pos}) put up {pp}, so the lineup can thank him later.", "The real story is {p} ({pos}) and his {pp}.",
              "{pp} from {p} ({pos}) covered for a lot of sins.", "{p} ({pos}) dragged this one over the line with {pp}."],
}
WHY_LOSER_R = {
    "broadcast": ["{p}'s {pp} at {pos} wasn't enough.", "{p} ({pos}) did his part with {pp}.", "Even {pp} from {p} ({pos}) couldn't save it.",
                  "{p} ({pos}) scored {pp} in a losing effort.", "The bright spot was {p} ({pos}) with {pp}."],
    "hype": ["{p} ({pos}) dropped {pp}, but the help never came.", "{pp} from {p} at {pos} deserved a better ending.",
             "{p} ({pos}) went for {pp} and still came up short!", "Big game from {p} ({pos}): {pp}. Not enough, though."],
    "analyst": ["Top contributor in the loss: {p} ({pos}), {pp}.", "{p} ({pos}) led the team with {pp}.",
                "The leading scorer was {p} ({pos}) with {pp}.", "{p} ({pos}) accounted for {pp} of the {s}."],
    "roast": ["{p} ({pos}) scored {pp}; the rest of the lineup did not get the memo.", "{p} put up {pp} at {pos} and got no backup.",
              "{p} ({pos}) scored {pp} and spent the rest of the game waiting for help.",
              "Credit {p} ({pos}) with {pp}. Credit nobody else.", "{p} ({pos}) brought {pp}; the other starters brought excuses."],
}
WHY_RANK = {
    "top": {"broadcast": ["Nobody scored more this week.", "It was the top score in the league this week.", "That was the highest score of the week."],
            "hype": ["Nobody in the league touched that number!", "Top score of the week. Take a bow."],
            "analyst": ["It was the week's highest score, 1st of {N}.", "That ranked 1st of {N} this week."],
            "roast": ["It was the top score of the week, and the rest of the league noticed.", "Nobody scored more, so the trash talk is earned this time."]},
    "high": {"broadcast": ["{s} was the {rk}-best score in the league this week.", "Only {k} team{ks} scored more.", "That {s} ranked {rk} of {N}.",
                           "{s} ranked {rk} in the league this week."],
             "hype": ["{s} was the {rk}-best score in the league. Big number!", "Only {k} team{ks} topped that {s}.", "{s} points, {rk} in the league!"],
             "analyst": ["{s} ranked {rk} of {N}.", "Week rank: {rk} of {N}.", "Only {k} team{ks} scored more than {s}."],
             "roast": ["{s} ranked {rk}, which is good enough for bragging rights in the group chat.", "Only {k} team{ks} scored more than {s}.",
                       "{s} was {rk} in the league, and the group chat will hear about it."]},
    "mid": {"broadcast": ["{s} ranked {rk} of {N} this week.", "The {s} was the {rk}-best score of the week.", "That {s} landed {rk} in the league.",
                          "{s} sat right in the middle, {rk} of {N}."],
            "hype": ["{s} sat {rk} in the league this week.", "A {rk}-place score of {s}.", "{s} points, good for {rk}."],
            "analyst": ["{s} ranked {rk} of {N}.", "Week rank: {rk} of {N} ({s}).", "{s} placed {rk} of {N} this week."],
            "roast": ["{s} ranked {rk} of {N}, the definition of fine.", "A {rk}-of-{N} score: {s}. Thrilling.", "{s} was {rk} of {N}. Riveting stuff."]},
    "low": {"broadcast": ["{s} ranked {rk} of {N} this week.", "Only {k} team{ks} scored less.", "{s} was the {rk}-best score of the week.",
                          "That {s} sat {rk} of {N}."],
            "hype": ["{s} ranked {rk} of {N}. Shake it off.", "A {rk}-of-{N} score. Next week has to be better!"],
            "analyst": ["{s} ranked {rk} of {N}.", "Week rank: {rk} of {N}.", "{s} placed {rk} of {N}."],
            "roast": ["{s} ranked {rk} of {N}, ahead of only {k} team{ks}.", "{s} was the {rk}-best score of {N}, which is not the compliment it sounds like.",
                      "{s}, {rk} of {N}. Nobody is framing that one."]},
    "bottom": {"broadcast": ["{s} was the lowest score of the week.", "Nobody scored less than {s} this week."],
               "hype": ["{s} was the week's low. Shake it off!"],
               "analyst": ["{s} ranked {N} of {N}, the week's low."],
               "roast": ["{s} was the lowest score in the league. Every one of the other {k} teams scored more.",
                         "Nobody scored less than {s}. Not one team."]},
}

ALLPLAY = {
    "perfect": {"broadcast": ["It was a perfect {w}-0 week in the all-play.", "Against the whole league, {n} would have gone {w}-0."],
                "hype": ["{w}-0 in the all-play! Nobody was touching {t}.", "A perfect {w}-0 all-play week!"],
                "analyst": ["In the all-play the score went {w}-0, a perfect week.", "That score beats all {w} other teams: a {w}-0 all-play week."],
                "roast": ["{w}-0 in the all-play, which makes everyone else look silly.", "A {w}-0 all-play week. The rest of the league was just there."]},
    "deserved": {"broadcast": ["Against the full league, {n} would have gone {w}-{l}. That loss deserved better.",
                               "{n} would have beaten {w} of the {N1} other teams. Wrong opponent, wrong week."],
                 "hype": ["{w}-{l} in the all-play and still a loss. Unreal.", "That score beats {w} teams in the all-play. Brutal draw."],
                 "analyst": ["All-play: {w}-{l}. The result says more about the schedule than the team.",
                             "A {w}-{l} all-play mark makes this one of the unluckier losses of the week."],
                 "roast": ["{w}-{l} in the all-play and still an L. The schedule makers owe {n} a fruit basket.",
                           "{n} would have beaten {w} teams this week and drew the one that mattered. Classic."]},
    "gotaway": {"broadcast": ["Against the full league, {n} would have gone just {w}-{l}.", "The all-play says {w}-{l}; a win is a win."],
                "hype": ["A {w}-{l} all-play week, but the W counts the same!"],
                "analyst": ["All-play: {w}-{l}. This win came from the matchup, not the score."],
                "roast": ["A {w}-{l} all-play week, so let's call this a win with an asterisk.",
                          "The all-play has it at {w}-{l}. Lucky draw, and everyone knows it."]},
    "winless": {"broadcast": ["Against the field, {n} went 0-{l}.", "There was no right opponent: 0-{l} in the all-play."],
                "hype": ["0-{l} in the all-play. Shake it off and reload."],
                "analyst": ["All-play: 0-{l}."],
                "roast": ["0-{l} in the all-play. There was no right opponent this week.", "The all-play went 0-{l}. Every matchup was a bad matchup."]},
    "normal": {"broadcast": ["That's a {w}-{l}{tt} mark in the all-play.", "In the all-play, {n} went {w}-{l}{tt}."],
               "hype": ["{w}-{l}{tt} in the all-play this week."],
               "analyst": ["Against the full league, that score goes {w}-{l}{tt}.", "The all-play record for the week was {w}-{l}{tt}."],
               "roast": ["The all-play came out {w}-{l}{tt}. Middle of the road.", "{w}-{l}{tt} in the all-play, which is as average as it sounds."]},
}
ODDS = {
    "clinched_l": {"broadcast": ["Results elsewhere still clinched {n} a playoff spot.", "Despite the loss, {t} has clinched a playoff spot."],
                   "hype": ["Loss or not, {n} has CLINCHED a playoff spot!"], "analyst": ["Status change: playoff spot clinched despite the loss."],
                   "roast": ["Somehow, that loss came with a clinched playoff spot. The rest of the league helped."]},
    "clinched": {"broadcast": ["{n} has clinched a playoff spot.", "And with that, {t} is in: playoff spot clinched."],
                 "hype": ["Punch the ticket: {n} has clinched a playoff spot!"],
                 "analyst": ["Status change: playoff spot clinched."],
                 "roast": ["{n} has clinched a playoff spot, so the rest of us have to hear about it."]},
    "eliminated": {"broadcast": ["At {rec}, {n} is mathematically eliminated from playoff contention.", "That officially ends {n}'s playoff hopes at {rec}."],
                   "hype": ["The playoff push ends here, but there's pride to play for."],
                   "analyst": ["Status change: mathematically eliminated from the playoffs."],
                   "roast": ["At {rec}, the playoff dream is officially over; mock draft season starts early.", "Eliminated at {rec}. The offseason has a head start."]},
    "up": {"broadcast": ["{n}'s playoff odds jumped from {p0} to {p1} ({am}).", "The playoff odds climb from {p0} to {p1} ({am})."],
           "hype": ["Playoff odds rocket from {p0} to {p1} ({am})!", "Up, up and away: playoff odds {p0} to {p1} ({am})."],
           "analyst": ["Playoff odds: {p0} to {p1} ({am}).", "The simulation moves {n} from {p0} to {p1} to make the playoffs ({am})."],
           "roast": ["The playoff odds went from {p0} to {p1} ({am}). Don't print the shirts yet."]},
    "down": {"broadcast": ["{n}'s playoff odds fell from {p0} to {p1} ({am}).", "The playoff odds slide from {p0} to {p1} ({am})."],
             "hype": ["Playoff odds dip from {p0} to {p1} ({am}), but it's not over!"],
             "analyst": ["Playoff odds: {p0} to {p1} ({am}).", "The simulation drops {n} from {p0} to {p1} to make the playoffs ({am})."],
             "roast": ["The playoff odds dropped from {p0} to {p1} ({am}). The bubble is getting thin."]},
}
STREAK = {
    "win": {"broadcast": ["That's {k} straight wins.", "The win streak is up to {k}."],
            "hype": ["{k} in a row and counting!", "Make it {k} straight!"],
            "analyst": ["That makes it {k} straight wins."],
            "roast": ["{k} straight wins, and the rest of the league is running out of excuses."]},
    "loss": {"broadcast": ["The losing streak hits {k}.", "That's {k} losses in a row."],
             "hype": ["{k} straight losses, but streaks are made to be broken!"],
             "analyst": ["That makes it {k} straight losses."],
             "roast": ["{k} straight losses. At some point it's a trend.", "Make it {k} in a row on the wrong side of the scoreboard."]},
    "snap_w": {"broadcast": ["It snaps a {k}-game win streak."], "hype": ["The {k}-game heater ends here."],
               "analyst": ["It ends a {k}-game winning streak."], "roast": ["So much for the {k}-game win streak."]},
    "snap_l": {"broadcast": ["It ends a {k}-game skid.", "That snaps a {k}-game losing streak."],
               "hype": ["Skid over! {k} straight losses are in the rearview!"], "analyst": ["It ends a {k}-game losing streak."],
               "roast": ["The {k}-game losing streak is finally over. Took a while."]},
}
H2H = {
    "broadcast": ["{n} {series}.", "The series with {o} stands at {w}-{l}{tt} from {n}'s side{run2}.",
                  "All-time, {n} is {w}-{l}{tt} against {o}{run}."],
    "hype": ["{n} is {w}-{l}{tt} all-time against {o}{run}!", "{n} {series}!"],
    "analyst": ["The all-time series with {o} stands at {w}-{l}{tt}{run}.", "Head to head, {n} is {w}-{l}{tt} against {o} all-time."],
    "roast": ["{n} is {w}-{l}{tt} all-time against {o}{run}{jab}.", "The all-time series with {o}: {w}-{l}{tt}{run}{jab}."],
}
STANDING = {"broadcast": ["At {rec}, {n} sits {pos} in the standings.", "{rec} has {n} {pos} in the standings."],
            "hype": ["{rec} and {pos} in the standings!"], "analyst": ["In the standings, {n} is {pos} at {rec}."],
            "roast": ["{rec} is good for {pos} in the standings, for whatever that's worth."]}
OUTLOOK = {"broadcast": ["The playoff odds stand at {p1} ({am}).", "{n}'s playoff odds sit at {p1} ({am})."],
           "hype": ["Playoff odds: {p1} ({am}). Let's ride!"], "analyst": ["The simulation puts the playoff odds at {p1} ({am})."],
           "roast": ["The model gives {n} a {p1} shot at the playoffs ({am}). The model is being generous."]}
LUCK = {"lucky": {"broadcast": ["{n}'s luck index of +{lk} wins is the league's {lrp}.", "The schedule has been kind: +{lk} wins of luck, the league's {lrp}."],
                  "hype": ["Luck index: +{lk} wins, the league's {lrp}. Fortune favors the bold!"],
                  "analyst": ["The luck index (wins minus expected wins) reads +{lk}, the league's {lrp}."],
                  "roast": ["A luck index of +{lk} wins, the league's {lrp}. Horseshoes confirmed."]},
        "unlucky": {"broadcast": ["{n}'s luck index of \u2212{lk} wins is the league's {lrp}.", "The schedule hasn't helped: \u2212{lk} wins of luck, the league's {lrp}."],
                    "hype": ["A luck index of \u2212{lk} wins, the league's {lrp}. The breaks are coming!"],
                    "analyst": ["The luck index (wins minus expected wins) reads \u2212{lk}, the league's {lrp}."],
                    "roast": ["A luck index of \u2212{lk} wins, the league's {lrp}. Somebody check the schedule for rigging."]}}
MARGIN = {"broadcast": ["The {m}-point margin was the week's {mrp}."], "hype": ["A {m}-point beatdown, the week's {mrp}!"],
          "analyst": ["The {m}-point margin was the {mrp} of the week."], "roast": ["A {m}-point margin, the {mrp} of the week. Not close."]}
MEDIAN = {"above": {"broadcast": ["That was {d} points above the week's median of {med}.", "{s} cleared the weekly median ({med}) by {d}."],
                    "hype": ["{d} points above the weekly median of {med}!"],
                    "analyst": ["Versus the weekly median ({med}): +{d}."],
                    "roast": ["{s} beat the weekly median of {med} by {d}, so the bar was cleared."]},
          "below": {"broadcast": ["That was {d} points below the week's median of {med}.", "{s} fell {d} short of the weekly median ({med})."],
                    "hype": ["{d} under the weekly median of {med}, but plenty of season left!"],
                    "analyst": ["Versus the weekly median ({med}): \u2212{d}."],
                    "roast": ["{s} missed the weekly median of {med} by {d}. The bar was right there."]}}
OPP = {"high": {"broadcast": ["{o}'s {os} was the {orkp} score of the week, a tough draw.", "{o} brought the week's {orkp} score, {os}."],
                "hype": ["{o} dropped {os}, the {orkp} score of the week. Tough draw!"],
                "analyst": ["Opponent's score: {os}, {ork} of {N} this week."],
                "roast": ["{o} picked this week to post the {orkp} score, {os}. Unlucky, or just outclassed."]},
       "low": {"broadcast": ["{o} managed just {os}, {ork} of {N} this week.", "It helped that {o} scored only {os}, {ork} of {N}."],
               "hype": ["{o} was held to {os}, {ork} of {N}!"],
               "analyst": ["Opponent's score: {os}, {ork} of {N} this week."],
               "roast": ["It helped that {o} scored {os}, {ork} of {N}. Took advantage, at least."]}}
CAREER = {"broadcast": ["{n} is now {cw}-{cl}{ct} all-time in this league.", "The career record moves to {cw}-{cl}{ct}."],
          "hype": ["Career record: {cw}-{cl}{ct} and climbing!"],
          "analyst": ["The career record now stands at {cw}-{cl}{ct}."],
          "roast": ["The career record is {cw}-{cl}{ct}, for anyone keeping receipts."]}
PROJECTED = {"broadcast": ["Yahoo had projected {proj}, so that landed {d} {ab} the forecast.", "The projection was {proj}; the result came in {d} {ab} it."],
             "hype": ["Projected {proj}, delivered {s}!"], "analyst": ["Projection {proj}, actual {s}: {sign}{d}."],
             "roast": ["Yahoo projected {proj}, which was {d} {ab} reality. Close enough for government work."]}
SEASON_RANK = {"broadcast": ["It's {n}'s {srk} score of the season.", "That ranks as {n}'s {srk} score this season."],
               "hype": ["{n}'s {srk} score of the year!"], "analyst": ["Season context: {n}'s {srk} score in {g} games."],
               "roast": ["It's {n}'s {srk} score this season, for the scrapbook."]}
LEAGUE = {"broadcast": ["The league averaged {avg} this week, so {s} came in {d} {ab} average."],
          "hype": ["League average this week: {avg}. {s} was {d} {ab} it!"],
          "analyst": ["The league average this week was {avg}; this score was {d} {ab} it."],
          "roast": ["The league averaged {avg}, and {s} was {d} {ab} that, for the record."]}
PREGAME = {"broadcast": ["The pregame win probability was {wp}.", "Going in, {n} had a {wp} chance to win."],
           "hype": ["Pregame odds: {wp}!"], "analyst": ["Pregame win probability: {wp}."],
           "roast": ["The pregame odds said {wp}, for whatever the pregame odds are worth."]}
TREND = {"up": {"broadcast": ["{n} has averaged {l3} over the last 3 weeks, up from {avg} on the season."],
                "hype": ["Heating up: {l3} a week over the last 3!"], "analyst": ["Over the last 3 weeks the average is {l3} per game, against {avg} for the season."],
                "roast": ["{l3} a week over the last 3, so somebody finally read the waiver wire."]},
         "down": {"broadcast": ["{n} has averaged {l3} over the last 3 weeks, down from {avg} on the season."],
                  "hype": ["The last 3 weeks ({l3} a game) have been quieter, but the talent is there."],
                  "analyst": ["Over the last 3 weeks the average is {l3} per game, against {avg} for the season."],
                  "roast": ["{l3} a week over the last 3 weeks. The trend line is pointing at the floor."]}}
ELO = {"broadcast": ["{n}'s Elo rating sits at {elo}, {er} in the league."], "hype": ["Elo rating: {elo}, {er} in the league!"],
       "analyst": ["{n}'s Elo rating is {elo}, which ranks {er} in the league."], "roast": ["An Elo of {elo}, {er} in the league, for those keeping score at home."]}
RECORD = {
    "league_high": {"broadcast": ["The {s} is the highest score in league history.", "{s} sets a new league record for points in a week."],
                    "hype": ["{s} is a NEW LEAGUE RECORD!", "History! {s} is the most points anyone has ever scored here."],
                    "analyst": ["{s} is a league record, topping the old mark of {prev}."],
                    "roast": ["{s} is a new league record, and {n} will be bringing it up for years."]},
    "league_low": {"broadcast": ["The {s} is the lowest score in league history.", "{s} sets a new league low."],
                   "hype": ["{s} is a new league low. It can only go up from here!"],
                   "analyst": ["{s} is a league record low, under the old mark of {prev}."],
                   "roast": ["{s} is the lowest score in league history, a record nobody wanted."]},
    "league_margin": {"broadcast": ["The {m}-point margin is the biggest in league history."],
                      "hype": ["A {m}-point margin, the biggest blowout this league has ever seen!"],
                      "analyst": ["{m} points is the largest margin on record (old mark {prev})."],
                      "roast": ["A {m}-point margin, the biggest beating in league history."]},
    "all_time_top": {"broadcast": ["The {s} ranks {rk} all-time.", "That's the {rk}-highest score in league history."],
                     "hype": ["{s} is the {rk}-highest score ever posted in this league!"],
                     "analyst": ["All-time rank of the score: {rk}."],
                     "roast": ["{s} is the {rk}-best score ever, so frame the box score."]},
    "personal_best": {"broadcast": ["It's a career high for {n}, topping the {prev} from {ps}.", "No {n} team had ever scored more; the old best was {prev} in {ps}."],
                      "hype": ["CAREER HIGH! {n} beats the old best of {prev} from {ps}!"],
                      "analyst": ["Career high (previous: {prev}, {ps})."],
                      "roast": ["A career high for {n}, beating the {prev} from {ps}. Took long enough."]},
    "personal_low": {"broadcast": ["It's the lowest score of {n}'s career, under the {prev} from {ps}."],
                     "hype": ["A career low, under the {prev} from {ps}. Rock bottom has a basement."],
                     "analyst": ["Career low (previous: {prev}, {ps})."],
                     "roast": ["A new career low for {n}, under the {prev} from {ps}."]},
    "season_high": {"broadcast": ["It's the highest score of the {season} season.", "Nobody has scored more this season."],
                    "hype": ["Highest score of the {season} season!"],
                    "analyst": ["{season} season high."],
                    "roast": ["The highest score of {season}, and {n} made sure everyone saw it."]},
    "milestone": {"broadcast": ["That's career win No. {k} for {n}.", "{n} reaches {k} career wins."],
                  "hype": ["Career win No. {k}! Milestone unlocked!"],
                  "analyst": ["Milestone: career win {k}."],
                  "roast": ["Career win No. {k} for {n}. Somebody order a cake."]},
    "first_since": {"broadcast": ["It's {n}'s first win over {o} since {fs}.", "{n} hadn't beaten {o} since {fs}."],
                    "hype": ["First win over {o} since {fs}! Monkey, meet back."],
                    "analyst": ["First win against {o} since {fs}."],
                    "roast": ["{n} finally beat {o}, for the first time since {fs}."]},
    "first_ever": {"broadcast": ["It's {n}'s first-ever win over {o} in {k} tries."],
                   "hype": ["First win EVER over {o}, after {k} tries!"],
                   "analyst": ["First win against {o} in {k} meetings."],
                   "roast": ["{k} tries, and {n} has finally beaten {o}."]},
}
PLAYOFF = {
    "champion": {"broadcast": ["And that makes {n} the {season} champion."], "hype": ["{n} IS YOUR {season} CHAMPION!"],
                 "analyst": ["Outcome: {season} league title."], "roast": ["{n} is the {season} champion, and the speech has been ready since August."]},
    "advance": {"broadcast": ["{n} moves on to the {next}."], "hype": ["On to the {next}!"], "analyst": ["Advances to the {next}."],
                "roast": ["{n} survives and advances to the {next}."]},
    "out": {"broadcast": ["{n}'s season ends in the {round}."], "hype": ["The run ends in the {round}, but what a ride."],
            "analyst": ["Eliminated in the {round}."], "roast": ["The run ends in the {round}. Wait till next year."]},
    "runner_up": {"broadcast": ["{n} finishes as the {season} runner-up."], "hype": ["So close: {season} runner-up!"],
                  "analyst": ["Outcome: {season} runner-up."], "roast": ["Runner-up in {season}, the first loser."]},
    "consolation": {"broadcast": ["It was a consolation game, so bragging rights were the prize."],
                    "hype": ["Consolation game, but a W is a W!"], "analyst": ["Consolation bracket game."],
                    "roast": ["A consolation game, played for pride and very little else."]},
}
BELT = {
    "won": {"broadcast": ["{n} takes the Belt from {o}.", "The Belt changes hands: {n} has it now."],
            "hype": ["AND NEW! {n} takes the Belt from {o}!"], "analyst": ["The Belt moves from {o} to {n} with the result."],
            "roast": ["{n} takes the Belt from {o}, who was getting comfortable."]},
    "defended": {"broadcast": ["{n} keeps the Belt; that's defense No. {k} of this reign.", "Belt defended, for the {kth} time in this reign."],
                 "hype": ["Belt defended! Defense No. {k} of this reign!"], "analyst": ["The Belt stays put: defense {k} of the current reign."],
                 "roast": ["The Belt stays put for defense No. {k}. Somebody take it already."]},
    "lost": {"broadcast": ["The loss also costs {n} the Belt after {k} week{ks}."], "hype": ["The Belt is gone after {k} week{ks}. Go get it back!"],
             "analyst": ["The loss ends a Belt reign of {k} week{ks}."], "roast": ["And the Belt is gone after {k} week{ks}. Easy come, easy go."]},
}
UPSET = {"broadcast": ["Yahoo gave {n} a {wp} chance before kickoff.", "It came as a {wp} underdog, per the pregame odds."],
         "hype": ["Pregame win chance: {wp}. Believe!", "A {wp} chance going in. Underdogs bite!"],
         "analyst": ["Pregame win probability: {wp} ({src})."],
         "roast": ["The pregame odds gave {n} {wp}. The odds were wrong, and so was everyone who believed them."]}
OPTIMAL = {
    "would_have_won": {"broadcast": ["The optimal lineup scored {opt}, enough to beat {o}'s {os}; {bp} sat on the bench with {bpp}.",
                                     "The best possible lineup had {opt}, which wins this game. {bp} ({bpp}) watched from the bench."],
                       "hype": ["The bench had the answer: {bp} put up {bpp} there, and the optimal {opt} wins it."],
                       "analyst": ["Optimal lineup: {opt} vs {o}'s {os}. Points left on the bench: {left}."],
                       "roast": ["{n} left {left} on the bench, including {bp}'s {bpp}. The optimal lineup wins by {by}. Ouch.",
                                 "Benching {bp} ({bpp}) cost this game: the optimal lineup's {opt} beats {os}."]},
    "left_lots": {"broadcast": ["{n} left {left} points on the bench, led by {bp}'s {bpp}."],
                  "hype": ["Even with {left} left on the bench!"],
                  "analyst": ["Lineup efficiency: {eff} ({left} left on the bench)."],
                  "roast": ["{n} also left {left} on the bench, starting with {bp}'s {bpp}. Lineup decisions remain optional."]},
    "perfect": {"broadcast": ["{n} also set the optimal lineup, every slot right."], "hype": ["And the lineup was PERFECT: 100% efficiency!"],
                "analyst": ["Lineup efficiency: 100%."], "roast": ["Even the lineup was perfect, so there's nothing to roast here."]},
}
DUD = {"broadcast": ["{dp} ({dpos}) managed just {dpp}.", "{dp} gave the lineup only {dpp} at {dpos}."],
       "hype": ["{dp} ({dpos}) had an off day with {dpp}."],
       "analyst": ["The weakest starter was {dp} ({dpos}) with {dpp}."],
       "roast": ["Starting {dp} ({dpp}) was a decision.", "{dp} ({dpos}) scored {dpp}, which is technically a number."]}
WAIVER = {"broadcast": ["Week {fw} {how} {wp} chipped in {wpp}.", "The Week {fw} {how} of {wp} paid off with {wpp}."],
          "hype": ["Week {fw} {how} {wp} went for {wpp}! Front office genius!"],
          "analyst": ["The Week {fw} {how}, {wp}, scored {wpp} as a starter."],
          "roast": ["Even the Week {fw} {how}, {wp}, chipped in {wpp}. Annoyingly good move."]}
PROJ = {"broadcast": ["That's {d} {ab} Yahoo's projection of {proj}.", "Projected for {proj}, {n} {pv} {s}."],
        "hype": ["{d} {ab} projection! Yahoo had {proj}."],
        "analyst": ["Against a projection of {proj}, the result was {sign}{d}."],
        "roast": ["Yahoo projected {proj}; {n} {pv} {s}. Somebody check the model."]}
DRAFT = {"boom": {"broadcast": ["Round {r} pick {dp2} delivered {dpp2}."], "hype": ["Round {r} steal {dp2} went for {dpp2}!"],
                  "analyst": ["Draft value: round {r} pick {dp2}, {dpp2}."], "roast": ["Round {r} pick {dp2} scored {dpp2}, and nobody else saw it coming."]},
         "bust": {"broadcast": ["Round {r} pick {dp2} managed just {dpp2}."], "hype": ["Round {r} pick {dp2} owes the team one after {dpp2}."],
                  "analyst": ["Draft value: round {r} pick {dp2}, {dpp2}."], "roast": ["Round {r} pick {dp2} scored {dpp2}. Draft day feels long ago."]}}
POWER = {"up": {"broadcast": ["{n} climbs from {pr0} to {pr1} in the power rankings."], "hype": ["Power rankings: up from {pr0} to {pr1}!"],
                "analyst": ["Power rank: {pr0} to {pr1}."], "roast": ["Up from {pr0} to {pr1} in the power rankings. Don't get used to it."]},
         "down": {"broadcast": ["{n} slides from {pr0} to {pr1} in the power rankings."], "hype": ["Power rankings: {pr0} to {pr1}, time to bounce back."],
                  "analyst": ["Power rank: {pr0} to {pr1}."], "roast": ["The power rankings drop {n} from {pr0} to {pr1}. Deserved."]}}

BUT = {  # winners: a "but", always with a number
    "rank": ["But {s} ranked only {rk} this week.", "Still, {s} was just the {rk}-best score of the week."],
    "gotaway": ["But the all-play says {w}-{l}.", "But against the full league it was only {w}-{l}."],
    "left": ["But {left} points stayed on the bench.", "But the bench held {left} more points."],
    "record": ["But at {rec}, there's work left.", "Still, {rec} isn't where {n} wants to be."],
    "odds": ["But the playoff odds sit at just {p1}.", "Still, the playoff odds are only {p1}."],
    "close": ["But a {m}-point margin is no cushion.", "But {m} points is a thin margin."],
    "more": ["But {k} team{ks} still scored more this week.", "Still, {k} team{ks} outscored that {s}."],
    "ahead": ["But {k} team{ks} still {kv} ahead in the standings.", "Still, there {be} {k} team{ks} ahead of {n} in the standings."],
    "one": ["But it still counts as just 1 win.", "But the standings only give it 1 win, same as any other."],
    "cons": ["But consolation wins are worth 0 in the standings.", "But a consolation win adds 0 to the record."],
    "po": ["But the title is still {k} win{ks} away.", "But there's still {k} more win{ks} to get."],
}
LINING = {  # losers: a silver lining
    "allplay": ["The silver lining: {s} would have beaten {w} teams.", "On the bright side, the score beat {w} teams in the all-play."],
    "rank": ["The silver lining: {s} ranked {rk} this week.", "On the bright side, {s} was the {rk}-best score of the week."],
    "odds": ["The silver lining: the playoff odds are still {p1}.", "Good news: the playoff odds remain {p1}."],
    "record": ["At {rec}, there's no reason to panic.", "The silver lining: {rec} still looks good."],
    "slate": ["Short memory required.", "Flush it and move on.", "The good news: it's only one week."],
}
FORWARD = {
    "next": {"broadcast": ["Next up is {o2} ({t2}); {n} {sr}.", "Week {nw} brings {o2}, and {n} {sr}.", "{o2} awaits in Week {nw}; {n} {sr}.",
                           "Coming up: {o2} in Week {nw}. {n} {sr}.", "Next is {o2}, and {n} {sr}."],
             "hype": ["Next up: {o2}! {n} {sr}.", "Week {nw} brings {o2}. {n} {sr}. Let's go!", "{o2} is next, and {n} {sr}!",
                      "Circle Week {nw}: {o2}. {n} {sr}."],
             "analyst": ["Next: {o2} in Week {nw} (series: {srec}).", "Week {nw} opponent: {o2}; {n} {sr}.", "Upcoming: {o2}, series {srec}.",
                         "Next matchup: {o2}. Series: {srec}."],
             "roast": ["Next up is {o2}; {n} {sr}. Adjust expectations accordingly.", "Week {nw}: {o2}. {n} {sr}.",
                       "{o2} is next, and {n} {sr}. Plan accordingly.", "Next is {o2}; {n} {sr}, for whatever history is worth.",
                       "Week {nw} brings {o2}, and {n} {sr}. Somebody alert the group chat."]},
    "first": {"broadcast": ["Next up is {o2} ({t2}), a first-ever meeting.", "Week {nw} brings {o2} for the first time."],
              "hype": ["Next up: a first-ever showdown with {o2}!"], "analyst": ["Next: {o2} in Week {nw} (first meeting)."],
              "roast": ["Next up is {o2}, a first meeting, so no excuses."]},
    "playoff_next": {"broadcast": ["Next: the {round} against {o2}; {n} {sr}."], "hype": ["Next stop: the {round} against {o2}!"],
                     "analyst": ["Next: {round} vs {o2} ({srec})."], "roast": ["Next: the {round} against {o2}. {n} {sr}."]},
    "bracket": {"broadcast": ["Next comes the bracket, with {n} as the No. {seed} seed."], "hype": ["Playoffs next as the No. {seed} seed!"],
                "analyst": ["Playoff seed: {seed}."], "roast": ["The No. {seed} seed. The bracket awaits."]},
    "over": {"broadcast": ["That's a wrap on {season}.", "That closes the book on {season}."], "hype": ["What a {season} season!"],
             "analyst": ["Season complete."], "roast": ["That's {season}. See you at the draft."]},
    "offseason": {"broadcast": ["The offseason starts now."], "hype": ["Reload for next year!"], "analyst": ["No games remain."],
                  "roast": ["The offseason starts now, a little earlier than planned."]},
}
PLATE_SLOGAN = "I suck at Fantasy Football"
PLATE_CLINCHED = {"broadcast": ["That locks up {pm} for {n}: last place in the regular season at {rec}.",
                                "It's official: {n} can't climb out of last at {rec}, so {pm} is coming."],
                  "hype": ["{pc} is locked in at {rec}. Next year, redemption!"],
                  "analyst": ["Status change: {pm} clinched at {rec}, with no way out of last place."],
                  "roast": ["At {rec}, {pm} is officially {n}'s. Time to find a screwdriver.", "{rec} seals it: {pm} goes on {n}'s car."]}
PLATE_ESCAPE = {"broadcast": ["{n} started the final week in last place and escaped {pm}, finishing {rec}.",
                              "Last going into Week {w}, {n} slipped out of the {pm} spot at {rec}."],
                "hype": ["ESCAPE! {n} was last going into Week {w} and dodged {pm} at {rec}!"],
                "analyst": ["Escaped last place in the final regular-season week ({rec})."],
                "roast": ["{n} was last going into Week {w} and wriggled free of {pm} at {rec}. Somebody else gets the screwdriver."]}
PLATE_ODDS = {"up": {"broadcast": ["The odds of finishing last, and getting {pm}, jumped from {p0} to {p1} ({am}).",
                                   "{pc} odds climbed from {p0} to {p1} ({am})."],
                     "hype": ["{pc} odds are up to {p1} ({am}), so it's time to fight!"],
                     "analyst": ["Chance of finishing last ({pm}): {p0} to {p1} ({am})."],
                     "roast": ["{pc} odds: {p0} to {p1} ({am}). Start clearing space on the bumper."]},
              "down": {"broadcast": ["{pc} odds fell from {p0} to {p1} ({am}).", "The odds of finishing last dropped from {p0} to {p1} ({am})."],
                       "hype": ["{pc} odds down from {p0} to {p1} ({am})! Keep running!"],
                       "analyst": ["Chance of finishing last ({pm}): {p0} to {p1} ({am})."],
                       "roast": ["{pc} odds fell from {p0} to {p1} ({am}). The bumper breathes a sigh of relief."]},
              "high": {"broadcast": ["{n} now has a {p1} chance of finishing last ({am}), and {pm} with it."],
                       "hype": ["{pc} odds sit at {p1} ({am}), but there's time to dodge it!"],
                       "analyst": ["Chance of finishing last ({pm}): {p1} ({am})."],
                       "roast": ["{n}'s {pm} odds: {p1} ({am}). The screwdriver is getting warm."]}}
PLATE_HOLDER = {"broadcast": ["{n} still has {pm} on the car from {hs}.", "{pc} from {hs} is still on {n}'s bumper."],
                "hype": ["{n} still has {pm} from {hs}, but the comeback starts now!"],
                "analyst": ["{n} has held {pm} since the end of the {hs} regular season."],
                "roast": ["{n} is still driving around with {pm} from {hs}; a {s} won't speed up the handoff.",
                          "{pc} from {hs} is still on {n}'s car, and this {s} did nothing to change that."]}
PURSE = {"alive": {"broadcast": ["{n} is still alive for the {first} first prize.", "The {first} first prize is still in play for {n}."],
                   "hype": ["{first} on the line, and {n} is still standing!"],
                   "analyst": ["Still in contention for the {first} first prize (pot: {pot})."],
                   "roast": ["{first} is still on the table, and {n} can almost smell it."]},
         "final": {"broadcast": ["The title game is worth {first} to the winner and {second} to the runner-up."],
                   "hype": ["Next week is for {first}! Runner-up gets {second}."],
                   "analyst": ["Stakes next week: {first} for 1st, {second} for 2nd."],
                   "roast": ["Next week pays {first} to the winner and {second} for second, so no pressure."]},
         "won": {"broadcast": ["That's worth {amt} for finishing {place}.", "{n} takes home {amt} for {place} place."],
                 "hype": ["{amt} for {place} place! Pay the man!"],
                 "analyst": ["Payout: {amt} for {place} place."],
                 "roast": ["{amt} for {place} place. Somebody Venmo the man."]}}
AWARD_CONTEXT = {
    "top_dog": ["{s} against {o}, a {w}-{l}{tt} all-play week.", "Beat the field with {s} vs {o}."],
    "sacko_week": ["{s} against {o}; nobody scored less.", "{s}, the week's low, in a matchup with {o}."],
    "blowout": ["Beat {o} {ws}-{ls}.", "{ws}-{ls} over {o}."],
    "nail_biter": ["Beat {o} by {m}: {ws}-{ls}.", "{ws}-{ls} over {o}, a {m}-point margin."],
    "deserved_better": ["{s} and a {w}-{l}{tt} all-play mark, still a loss to {o}."],
    "got_away": ["Beat {o} with {s}, a {w}-{l}{tt} all-play week."],
    "self_inflicted": ["Optimal lineup: {opt}. {o} scored {os}. A {by}-point win left on the bench."],
    "benchwarmer": ["{player} ({pos}) scored {pp} on the bench."],
    "upset": ["A {wp} pregame chance ({src}), then beat {o} {ws}-{ls}."],
    "highest_in_loss": ["{s} was the {rk}-best score of the week and still lost to {o}."],
    "lowest_in_win": ["{s} ranked {rk} of {N}, and it still beat {o}."],
    "double_up": ["{ws} to {ls}: more than double {o}'s score."],
    "beast": ["{player} ({pos}) scored {pp}."],
    "one_man_show": ["{player} ({pos}) scored {pp}, {share} of the starters' points."],
    "bench_outscored": ["The bench scored {bench}; the starters scored {st}."],
    "most_efficient": ["{eff} of the optimal lineup: {s} of a possible {opt}."],
    "least_efficient": ["{eff} efficiency: {s} scored, {opt} possible."],
    "overachiever": ["{s} against a {proj} projection: +{d}."],
    "underachiever": ["{s} against a {proj} projection: −{d}."],
    "waiver_wizard": ["Week {fw} {how} {player} ({pos}) scored {pp} as a starter."],
}


# --------------------------------------------------------------------------- facts

class Fact:
    def __init__(self, ftype, kind="", weight=None, numbers=None, polarity="neutral", **data):
        self.type = ftype
        self.kind = kind
        self.weight = WEIGHTS.get(ftype, 0) if weight is None else weight
        self.numbers = list(numbers or [])
        self.polarity = polarity
        self.data = data
        self.text = ""

    def out(self, used=True):
        return {"type": self.type, "kind": self.kind, "weight": self.weight, "text": self.text,
                "numbers": [round(x, 4) if isinstance(x, float) else x for x in self.numbers], "used": used}


class Week:
    """Everything about one week, computed once and shared by the renderer."""

    def __init__(self, lg, season, week, tone="broadcast"):
        self.lg = lg
        self.sv = lg.season(season)
        self.season, self.week = int(season), int(week)
        self.tone = tone if tone in TONES else "broadcast"
        self.voice = Voice(self.season, self.week, self.tone)
        self.lore = lg.lore or {}
        self.games = list(self.sv.by_week.get(self.week, []))
        self.final = bool(self.games) and self.sv.week_final(self.week)
        self.score = self.sv.score.get(self.week, {})
        self.n = len(self.score)
        self.rank = self.sv.week_rank(self.week)
        self.allplay = self.sv.allplay_week(self.week)
        self.median = self.sv.median(self.week)
        self.lu = lg.lineups(self.season, self.week) if self.games else None
        self.prev_weeks = [w for w in self.sv.final_weeks if w < self.week]
        self.league_facts = []
        self.banned = {pid: [str(x).lower() for x in (m or {}).get("dont_mention", []) if str(x).strip()]
                       for pid, m in (self.lore.get("managers") or {}).items()}

    def name(self, pid):
        return self.lg.name(pid)

    def team(self, pid):
        return self.sv.team.get(pid) or self.name(pid)

    def game_of(self, pid):
        return self.sv.opp[self.week].get(pid)

    def dec(self, g):
        return 2 if abs(g["ap"] - g["bp"]) < 0.1 else 1

    def entity_names(self):
        names = set()
        for p in self.lg.people:
            names.add(self.name(p))
            names.add(self.lg.people[p].get("name") or "")
        names.update(t for t in self.sv.team.values() if t)
        if self.lu:
            for a in self.lu.values():
                names.update(p["name"] for p in a["starters"] + a["bench"] if p.get("name"))
        return sorted((x for x in names if x), key=len, reverse=True)

    def banned_hit(self, pids, text):
        low = text.lower()
        return any(term in low for p in pids for term in self.banned.get(p, []))


def _next_game(wk, pid):
    """The pid's next game after this week: (game dict, from_upcoming) or (None, None)."""
    sv = wk.sv
    later = [g for g in sv.games + sv.upcoming if g["week"] > wk.week and pid in (g["a"], g["b"])]
    if not later:
        return None
    return min(later, key=lambda g: g["week"])


def _records_before(wk):
    """League and personal marks from every game before this week."""
    before = [g for g in wk.lg.games if (g["season"], g["week"]) < (wk.season, wk.week)]
    hi = max(((g["ap"], g["a"]) for g in before), default=None)
    hi = max([hi] + [(g["bp"], g["b"]) for g in before], key=lambda x: x[0] if x else -1) if before else None
    lo = min([(g["ap"], g["a"]) for g in before] + [(g["bp"], g["b"]) for g in before], default=None)
    mg = max((abs(g["ap"] - g["bp"]) for g in before), default=None)
    scores = sorted([g["ap"] for g in before] + [g["bp"] for g in before], reverse=True)
    return {"games": before, "hi": hi, "lo": lo, "margin": mg, "scores": scores}


def manager_facts(wk, pid, recs):
    """Candidate facts for one manager this week (unrendered)."""
    lg, sv = wk.lg, wk.sv
    g = wk.game_of(pid)
    me, opp, op, myteam, oppteam = S.side(g, pid)
    m = abs(me - op)
    result = S.res(me, op)
    d = wk.dec(g)
    base = {"n": wk.name(pid), "t": wk.team(pid), "o": wk.name(opp), "ot": wk.team(opp),
            "s": pts(me, d), "os": pts(op, d), "m": margin_str(m)}
    facts = {"base": base, "result": result, "opp": opp, "me": me, "op": op, "margin": m, "game": g, "list": []}
    nums_base = [me, op, m]
    F = facts["list"].append
    # result and the "why"
    facts["lead"] = Fact("result", result, weight=None, numbers=nums_base)
    rk = wk.rank[pid]
    k_more = sum(1 for v in wk.score.values() if v > me)
    k_less = sum(1 for v in wk.score.values() if v < me)
    facts["rank"] = Fact("week_rank", "", weight=None, numbers=[me, rk, wk.n, k_more, k_less], rank=rk, more=k_more, less=k_less)
    a = wk.lu.get(pid) if wk.lu else None
    facts["lineup"] = a
    if a and a["top"]:
        facts["top"] = Fact("top_performer", "", weight=None, numbers=[a["top"]["pts"], me], p=a["top"])
    # all-play
    ap = wk.allplay[pid]
    others = wk.n - 1
    kind = "normal"
    if ap["w"] == others and others > 0:
        kind = "perfect"
    elif ap["w"] == 0 and ap["t"] == 0:
        kind = "winless"
    elif result == "L" and ap["w"] >= others * 0.6:
        kind = "deserved"
    elif result == "W" and ap["w"] <= others * 0.4:
        kind = "gotaway"
    w_ = 70 if kind != "normal" else 38
    F(Fact("allplay", kind, weight=w_, numbers=rec_nums(ap) + [others], ap=ap, polarity="bad" if kind in ("gotaway", "winless") else "good" if kind in ("perfect", "deserved") else "neutral"))
    # odds (regular season)
    if g["type"] == "regular" and wk.week <= sv.reg_weeks:
        now = sv.odds_at(wk.week)
        prev = sv.odds_at(wk.prev_weeks[-1]) if wk.prev_weeks else None
        if now and pid in now:
            o1 = now[pid]
            o0 = prev.get(pid) if prev else None
            if o1["clinched"] and not (o0 and o0["clinched"]):
                F(Fact("odds", "clinched" if result != "L" else "clinched_l", numbers=[], polarity="good"))
            elif o1["eliminated"] and not (o0 and o0["eliminated"]):
                st_ = sv.standings(wk.week)[pid]["record"]
                F(Fact("odds", "eliminated", numbers=rec_nums(st_), rec=rec_str(st_), polarity="bad"))
            elif o0 and abs(o1["playoff"] - o0["playoff"]) >= 0.15:
                p0s, p0v = pct_str(o0["playoff"])
                p1s, p1v = pct_str(o1["playoff"])
                am = odds_str(o1["playoff"])
                if am is not None:
                    F(Fact("odds", "up" if o1["playoff"] > o0["playoff"] else "down",
                           numbers=[o0["playoff"], o1["playoff"], p0v, p1v, abs(S.american(o1["playoff"]))],
                           p0=p0s, p1=p1s, am=am, polarity="good" if o1["playoff"] > o0["playoff"] else "bad"))
            facts["odds_now"] = o1
            if not o1["clinched"] and not o1["eliminated"] and 0.015 <= o1["playoff"] <= 0.985:
                p1s, p1v = pct_str(o1["playoff"])
                F(Fact("outlook", "", numbers=[o1["playoff"], p1v, abs(S.american(o1["playoff"]))], p1=p1s, am=odds_str(o1["playoff"]),
                       polarity="good" if o1["playoff"] >= 0.5 else "bad"))
    # streak
    seq = sv.results_seq(pid, wk.week)
    cur = S.streak_of(seq)
    prev_seq = seq[:-1]
    prev_streak = S.streak_of(prev_seq)
    if cur and cur[0] in "WL" and int(cur[1:]) >= 3:
        k = int(cur[1:])
        F(Fact("streak", "win" if cur[0] == "W" else "loss", numbers=[k], k=k, polarity="good" if cur[0] == "W" else "bad"))
    elif prev_streak and prev_streak[0] in "WL" and int(prev_streak[1:]) >= 3 and prev_streak[0] != cur[0]:
        k = int(prev_streak[1:])
        F(Fact("streak", "snap_w" if prev_streak[0] == "W" else "snap_l", numbers=[k], k=k,
               polarity="bad" if prev_streak[0] == "W" else "good"))
    # head to head (through this week)
    hh = lg.h2h(pid, opp, (wk.season, wk.week))
    r = hh["record"]
    run = ""
    nums = rec_nums(r)
    if hh["streak"] and hh["streak"][0] in "WL" and int(hh["streak"][1:]) >= 2:
        k = int(hh["streak"][1:])
        run = f" and has won {k} straight" if hh["streak"][0] == "W" else f" and has lost {k} straight"
        nums.append(k)
    tt = f"-{r['t']}" if r["t"] else ""
    if r["w"] > r["l"]:
        series = f"leads the all-time series with {wk.name(opp)} {r['w']}-{r['l']}{tt}"
    elif r["w"] < r["l"]:
        series = f"trails the all-time series with {wk.name(opp)} {r['w']}-{r['l']}{tt}"
    else:
        series = f"is level with {wk.name(opp)} at {r['w']}-{r['l']}{tt} all-time"
    run2 = ""
    F(Fact("h2h", "", numbers=nums, r=r, run=run, series=series, run2=run2, weight=45 if sum(r.values()) >= 4 else 20))
    # records and milestones
    if recs["hi"] and me > recs["hi"][0]:
        F(Fact("record", "league_high", numbers=[me, recs["hi"][0]], prev=pts(recs["hi"][0]), polarity="good"))
    elif recs["lo"] and me < recs["lo"][0]:
        F(Fact("record", "league_low", numbers=[me, recs["lo"][0]], prev=pts(recs["lo"][0]), polarity="bad"))
    elif recs["scores"] and len(recs["scores"]) >= 20:
        rank_all = 1 + sum(1 for v in recs["scores"] if v > me)
        if rank_all <= 5:
            F(Fact("record", "all_time_top", numbers=[me, rank_all], rk=S.ordinal(rank_all), polarity="good", weight=90))
    if result == "W" and recs["margin"] is not None and m > recs["margin"]:
        F(Fact("record", "league_margin", numbers=[m, recs["margin"]], prev=margin_str(recs["margin"]), polarity="good"))
    mine = [x for x in recs["games"] if pid in (x["a"], x["b"])]
    if len(mine) >= 20:
        best = max(mine, key=lambda x: S.side(x, pid)[0])
        worst = min(mine, key=lambda x: S.side(x, pid)[0])
        if me > S.side(best, pid)[0]:
            F(Fact("record", "personal_best", numbers=[me, S.side(best, pid)[0], best["season"]],
                   prev=pts(S.side(best, pid)[0]), ps=best["season"], polarity="good", weight=85))
        elif me < S.side(worst, pid)[0]:
            F(Fact("record", "personal_low", numbers=[me, S.side(worst, pid)[0], worst["season"]],
                   prev=pts(S.side(worst, pid)[0]), ps=worst["season"], polarity="bad", weight=75))
    season_before = [v for w in wk.prev_weeks for v in sv.score[w].values()]
    if season_before and len(wk.prev_weeks) >= 3 and me > max(season_before) and wk.rank[pid] == 1:
        F(Fact("record", "season_high", numbers=[me, wk.season], polarity="good", weight=65))
    if result == "W":
        wins = lg.career_record(pid, (wk.season, wk.week))["w"]
        if wins >= 25 and wins % 25 == 0:
            F(Fact("record", "milestone", numbers=[wins], k=wins, polarity="good", weight=90))
        prior = hh["games"][:-1]
        prior_w = [x for x in prior if S.side(x, pid)[0] > S.side(x, pid)[2]]
        if len(prior) >= 3 and not prior_w:
            F(Fact("record", "first_ever", numbers=[len(prior) + 1], k=len(prior) + 1, polarity="good", weight=88))
        elif prior_w and wk.season - prior_w[-1]["season"] >= 2:
            F(Fact("record", "first_since", numbers=[prior_w[-1]["season"]], fs=prior_w[-1]["season"], polarity="good", weight=85))
    # playoffs
    if g["type"] == "playoffs" and result != "T":
        label = sv.round_label(g)
        if label == "Final":
            F(Fact("playoff", "champion" if result == "W" else "runner_up", numbers=[wk.season], weight=100,
                   polarity="good" if result == "W" else "bad"))
        elif result == "W":
            nxt = {"Quarterfinal": "semifinal", "Semifinal": "final"}.get(label, "next round")
            F(Fact("playoff", "advance", numbers=[], next=nxt, weight=95, polarity="good"))
        else:
            F(Fact("playoff", "out", numbers=[], round=label.lower(), weight=95, polarity="bad"))
    elif g["type"] == "consolation":
        F(Fact("playoff", "consolation", numbers=[], weight=40))
    # the Belt
    holder_before = lg.belt_holder(*max([(s_, w_) for s_, w_ in lg.belt()["after"] if (s_, w_) < (wk.season, wk.week)],
                                        default=(0, 0))) if lg.belt()["after"] else None
    holder_after = lg.belt_holder(wk.season, wk.week)
    if holder_before and holder_before != holder_after and holder_after == pid and holder_before == opp:
        F(Fact("belt", "won", numbers=[], polarity="good"))
    elif holder_before == pid and holder_after == pid and g is not None:
        reign = [r_ for r_ in lg.belt()["reigns"] if r_["pid"] == pid and (r_["from"]["season"], r_["from"]["week"]) <= (wk.season, wk.week)]
        if reign:
            k = sum(1 for f in lg.belt()["fights"] if f["holder"] == pid and (f["season"], f["week"]) <= (wk.season, wk.week)
                    and (f["season"], f["week"]) >= (reign[-1]["from"]["season"], reign[-1]["from"]["week"]))
            if k >= 1:
                F(Fact("belt", "defended", numbers=[k], k=k, kth=S.ordinal(k), polarity="good", weight=55 if k % 3 == 0 or k == 1 else 30))
    elif holder_before == pid and holder_after == opp:
        reign = [r_ for r_ in lg.belt()["reigns"] if r_["pid"] == pid and (r_["from"]["season"], r_["from"]["week"]) < (wk.season, wk.week)]
        if reign:
            weeks = [sw for sw in sorted(lg.belt()["after"]) if (reign[-1]["from"]["season"], reign[-1]["from"]["week"]) <= sw < (wk.season, wk.week)]
            k = len(weeks)
            F(Fact("belt", "lost", numbers=[k], k=k, ks="s" if k != 1 else "", polarity="bad"))
    # upset (pregame win probability)
    if result == "W":
        wp, src = S.pregame_wp(lg, g, pid)
        if wp is not None and wp < S.UPSET_WP:
            ws_, wv = pct_str(wp)
            F(Fact("upset", "", numbers=[wp, wv], wp=ws_, src="Yahoo" if src == "yahoo" else "Elo", polarity="good"))
    # power movement
    pw = sv.power().get(wk.week, {}).get(pid)
    if pw and pw.get("prev_rank") and abs(pw["prev_rank"] - pw["rank"]) >= 3:
        F(Fact("power", "up" if pw["rank"] < pw["prev_rank"] else "down", numbers=[pw["prev_rank"], pw["rank"]],
               pr0=S.ordinal(pw["prev_rank"]), pr1=S.ordinal(pw["rank"]), polarity="good" if pw["rank"] < pw["prev_rank"] else "bad"))
    # rosters
    if a:
        best_b = a["best_bench"]
        if result == "L" and a["optimal"] > op and best_b:
            F(Fact("optimal", "would_have_won", numbers=[a["optimal"], op, a["left_on_bench"], best_b["pts"], a["optimal"] - op],
                   opt=pts(a["optimal"]), left=pts(a["left_on_bench"]), bp=best_b["name"], bpp=pts(best_b["pts"]),
                   by=pts(a["optimal"] - op), polarity="bad"))
        elif a["left_on_bench"] >= 20 and best_b:
            e_s, e_v = pct_str(a["efficiency"] or 0)
            F(Fact("optimal", "left_lots", numbers=[a["left_on_bench"], best_b["pts"], a["efficiency"] or 0, e_v],
                   left=pts(a["left_on_bench"]), bp=best_b["name"], bpp=pts(best_b["pts"]), eff=e_s, polarity="bad", weight=60))
        elif a["efficiency"] and a["efficiency"] >= 0.9999 and result == "W":
            F(Fact("optimal", "perfect", numbers=[100], polarity="good", weight=45))
        dud = a["dud"]
        if dud and dud["pts"] < 5 and dud is not a["top"]:
            F(Fact("dud", "", numbers=[dud["pts"]], dp=dud["name"], dpos=posf(dud["pos"]), dpp=pts(dud["pts"]), polarity="bad"))
        acq = S.acquisitions(lg, wk.season, wk.week, pid)
        adds = [(p["pts"], p, acq[p["key"]]) for p in a["starters"] if p["key"] in acq and p["pts"] >= 8]
        if adds:
            pp, p, (fw, how) = max(adds, key=lambda x: x[0])
            F(Fact("waiver", "", numbers=[pp, fw], wp=p["name"], wpp=pts(pp), fw=fw,
                   how={"add": "pickup", "trade": "trade pickup"}.get(how, "pickup"), polarity="good"))
        draft = lg.roster_extra(wk.season, "draft")
        if draft:
            rounds = {x["player_key"]: x["round"] for x in draft if x.get("team_key") == sv.team_key.get(pid) and x.get("round")}
            booms = [(p["pts"], p, rounds[p["key"]]) for p in a["starters"] if p["key"] in rounds and rounds[p["key"]] >= 8 and p["pts"] >= 18]
            busts = [(p["pts"], p, rounds[p["key"]]) for p in a["starters"] if p["key"] in rounds and rounds[p["key"]] <= 2 and p["pts"] < 6]
            if booms:
                pp, p, r_ = max(booms, key=lambda x: x[0])
                F(Fact("draft", "boom", numbers=[pp, r_], r=r_, dp2=p["name"], dpp2=pts(pp), polarity="good"))
            elif busts:
                pp, p, r_ = min(busts, key=lambda x: x[0])
                F(Fact("draft", "bust", numbers=[pp, r_], r=r_, dp2=p["name"], dpp2=pts(pp), polarity="bad"))
    # the Plate
    pname = lg.plate_name()
    pk = {"pm": S.plate_mid(pname), "pc": pname}
    since = lg.plate_rules()[0]
    if g["type"] == "regular" and wk.week <= sv.reg_weeks and wk.season >= since:
        st_ = sv.standings(wk.week)[pid]["record"]
        flags = sv.plate_flags(wk.week)
        prev_flags = sv.plate_flags(wk.prev_weeks[-1]) if wk.prev_weeks else {}
        if flags.get(pid, (False, False))[0] and not prev_flags.get(pid, (False, False))[0]:
            F(Fact("plate_clinched", "", numbers=rec_nums(st_), rec=rec_str(st_), polarity="bad", **pk))
        elif wk.week == sv.reg_weeks and sv.reg_final(wk.week) and wk.prev_weeks:
            before = sv.seed_order(wk.prev_weeks[-1])
            if before and before[-1] == pid and sv.plate_loser() != pid:
                F(Fact("plate_escape", "", numbers=rec_nums(st_) + [wk.week], rec=rec_str(st_), w=wk.week, polarity="good", **pk))
        now = sv.odds_at(wk.week)
        prev = sv.odds_at(wk.prev_weeks[-1]) if wk.prev_weeks else None
        if now and pid in now and not flags.get(pid, (False, False))[0] and not sv.reg_final(wk.week):
            l1 = now[pid]["last"]
            l0 = prev[pid]["last"] if prev and pid in prev else None
            am = odds_str(l1)
            if am is not None and (l0 is not None and abs(l1 - l0) >= 0.15 or l1 >= 0.5):
                kind = "high" if l0 is None or abs(l1 - l0) < 0.15 else ("up" if l1 > l0 else "down")
                p1s, p1v = pct_str(l1)
                nums = [l1, p1v, abs(S.american(l1))]
                extra = {}
                if l0 is not None:
                    p0s, p0v = pct_str(l0)
                    nums += [l0, p0v]
                    extra["p0"] = p0s
                F(Fact("plate_odds", kind, numbers=nums, p1=p1s, am=am, polarity="bad" if kind != "down" else "good", **extra, **pk))
        held = lg.plate_as_of(wk.season, wk.week)
        if held["holder"] == pid and not held["decided"] and held["holder_season"]:
            losses = [w for w in sv.reg_final_weeks if w <= wk.week and pid in sv.score.get(w, {})
                      and S.side(sv.opp[w][pid], pid)[0] < S.side(sv.opp[w][pid], pid)[2]]
            if result == "L" and wk.week in losses[:2]:
                F(Fact("plate_holder", "", numbers=[held["holder_season"], me], hs=held["holder_season"], polarity="bad", **pk))
    # this season's purse (current season only)
    pu = lg.purse(wk.season)
    if pu and pu["payouts"]:
        first = pu["payouts"][0]
        pk2 = {"first": money(first), "pot": money(pu["pot"]) if pu["pot"] else ""}
        last_week = max(sv.final_weeks) if sv.final_weeks else 0
        if pu["results"] and wk.week == last_week:
            for r in pu["results"]:
                if r["pid"] == pid and r["amount"]:
                    F(Fact("purse", "won", numbers=[r["amount"], r["place"]], amt=money(r["amount"]),
                           place=S.ordinal(r["place"]), polarity="good", **pk2))
        elif g["type"] == "playoffs" and result == "W":
            alive = sv.playoff_teams_actual() - {(x["a"] if x["ap"] < x["bp"] else x["b"]) for x in sv.games
                                                 if x["type"] == "playoffs" and x["week"] <= wk.week}
            if pid in alive:
                nxt = _next_game(wk, pid)
                if nxt and sv.round_label(nxt) == "Final" and len(pu["payouts"]) > 1:
                    F(Fact("purse", "final", numbers=[first, pu["payouts"][1]], second=money(pu["payouts"][1]), polarity="good", **pk2))
                else:
                    F(Fact("purse", "alive", numbers=[first] + ([pu["pot"]] if pu["pot"] else []), polarity="good", **pk2))
    # standing, luck, margin, trend, Elo (M): lower-weight color that keeps paragraphs varied
    if g["type"] == "regular":
        order = sv.seed_order(wk.week)
        st = sv.standings(wk.week)[pid]["record"]
        pos = order.index(pid) + 1
        F(Fact("standing", "", numbers=rec_nums(st) + [pos], rec=rec_str(st), pos=S.ordinal(pos)))
        lt = sv.luck_table(wk.week)
        lk = lt[pid]["luck"]
        if abs(lk) >= 1.0 and wk.week >= 4:
            ranked = sorted(lt, key=lambda p: -lt[p]["luck"] if lk > 0 else lt[p]["luck"])
            lr = ranked.index(pid) + 1
            F(Fact("luck", "lucky" if lk > 0 else "unlucky", numbers=[abs(lk), lr], lk=f"{abs(lk):.1f}", lrp=(("highest" if lk > 0 else "lowest") if lr == 1 else S.ordinal(lr) + ("-highest" if lk > 0 else "-lowest")),
                   polarity="good" if lk < 0 else "neutral"))
    if result == "W" and len(wk.games) >= 3:
        margins = sorted((abs(x["ap"] - x["bp"]) for x in wk.games), reverse=True)
        mr = 1 + sum(1 for x in margins if x > m)
        if mr <= 2 and m >= 15:
            F(Fact("margin", "", numbers=[m, mr], mrp="biggest" if mr == 1 else S.ordinal(mr) + "-biggest", polarity="good"))
    mine_season = [sv.score[w][pid] for w in sv.final_weeks if w <= wk.week and pid in sv.score[w]]
    if len(mine_season) >= 6:
        l3 = sum(mine_season[-3:]) / 3
        avg = sum(mine_season) / len(mine_season)
        if abs(l3 - avg) >= 8:
            F(Fact("trend", "up" if l3 > avg else "down", numbers=[l3, avg, 3], l3=pts(l3), avg=pts(avg),
                   polarity="good" if l3 > avg else "bad"))
    if wk.median is not None and abs(me - wk.median) >= 1:
        dm = me - wk.median
        F(Fact("median", "above" if dm > 0 else "below", numbers=[wk.median, abs(dm), me], med=pts(wk.median), d=pts(abs(dm)),
               polarity="good" if dm > 0 else "bad"))
    ork = wk.rank[opp]
    if ork <= 3 and result == "L":
        F(Fact("opp", "high", numbers=[op, ork, wk.n], ork=S.ordinal(ork), orkp="best" if ork == 1 else S.ordinal(ork) + "-best", N=wk.n))
    elif ork >= wk.n - 2 and result == "W":
        F(Fact("opp", "low", numbers=[op, ork, wk.n], ork=S.ordinal(ork), N=wk.n))
    cr = lg.career_record(pid, (wk.season, wk.week))
    if sum(cr.values()) >= 10:
        F(Fact("career", "", numbers=rec_nums(cr), cw=cr["w"], cl=cr["l"], ct=f"-{cr['t']}" if cr["t"] else ""))
    wp0, src0 = S.pregame_wp(lg, g, pid)
    if wp0 is not None and src0 == "yahoo" and not (result == "W" and wp0 < S.UPSET_WP):
        s_, v_ = pct_str(wp0)
        F(Fact("pregame", "", numbers=[wp0, v_], wp=s_))
    proj0 = g.get("ap_proj") if g["a"] == pid else g.get("bp_proj")
    if proj0 and abs(me - proj0) >= 0.5:
        d0 = me - proj0
        F(Fact("projected", "", numbers=[proj0, abs(d0), me], proj=pts(proj0), d=pts(abs(d0)), ab="above" if d0 > 0 else "below",
               sign="+" if d0 > 0 else "\u2212"))
    mine_all = [sv.score[w][pid] for w in sv.final_weeks if w <= wk.week and pid in sv.score.get(w, {})]
    if len(mine_all) >= 3:
        srk = 1 + sum(1 for v in mine_all if v > me)
        F(Fact("season_rank", "", numbers=[me, srk, len(mine_all)], srk="best" if srk == 1 else ("worst" if srk == len(mine_all) else S.ordinal(srk) + "-best"),
               g=len(mine_all)))
    avg = lg.week_avg(wk.season, wk.week)
    if avg and abs(me - avg) >= 1:
        F(Fact("league", "", numbers=[avg, abs(me - avg), me], avg=pts(avg), d=pts(abs(me - avg)), ab="above" if me > avg else "below"))
    elo = lg.elo_as_of(wk.season, wk.week)
    if pid in elo:
        active = [p for p in sv.pids if p in elo]
        er = 1 + sum(1 for p in active if elo[p] > elo[pid])
        F(Fact("elo", "", numbers=[round(elo[pid]), er], elo=f"{elo[pid]:.0f}", er=S.ordinal(er)))
    # projection
    proj = g.get("ap_proj") if g["a"] == pid else g.get("bp_proj")
    if proj:
        dlt = me - proj
        if abs(dlt) >= 15:
            F(Fact("projection", "", numbers=[proj, abs(dlt), me], proj=pts(proj), d=pts(abs(dlt)),
                   ab="above" if dlt > 0 else "below", sign="+" if dlt > 0 else "−",
                   pv="delivered" if dlt > 0 else "managed", polarity="good" if dlt > 0 else "bad"))
    return facts


# --------------------------------------------------------------------------- rendering

def _fmt(template, **kw):
    try:
        return template.format(**kw).replace(" ()", "")
    except (KeyError, IndexError, ValueError):
        return ""


def render_fact(wk, pid, f, base):
    v, key, kw = wk.voice, pid, dict(base)
    kw.update({k: x for k, x in f.data.items() if isinstance(x, (str, int, float))})
    if f.type == "allplay":
        ap = f.data["ap"]
        kw.update(w=ap["w"], l=ap["l"], tt=f"-{ap['t']}" if ap["t"] else "", N1=wk.n - 1)
        return _fmt(v.pick("allplay-" + f.kind, ALLPLAY[f.kind], key), **kw)
    if f.type == "odds":
        return _fmt(v.pick("odds-" + f.kind, ODDS[f.kind], key), **kw)
    if f.type == "streak":
        return _fmt(v.pick("streak-" + f.kind, STREAK[f.kind], key), **kw)
    if f.type == "h2h":
        r = f.data["r"]
        jab = (f", and {kw['o']} has heard about it" if r["w"] > r["l"] else
               f", so {kw['o']} still has the bragging rights" if r["w"] < r["l"] else ", which settles nothing")
        kw.update(w=r["w"], l=r["l"], tt=f"-{r['t']}" if r["t"] else "", run=f.data["run"], series=f.data["series"], run2="", jab=jab)
        return _fmt(v.pick("h2h", H2H, key), **kw)
    if f.type == "record":
        kw.setdefault("season", wk.season)
        return _fmt(v.pick("record-" + f.kind, RECORD[f.kind], key), **kw)
    if f.type == "playoff":
        kw.setdefault("season", wk.season)
        return _fmt(v.pick("playoff-" + f.kind, PLAYOFF[f.kind], key), **kw)
    if f.type == "belt":
        return _fmt(v.pick("belt-" + f.kind, BELT[f.kind], key), **kw)
    if f.type == "upset":
        return _fmt(v.pick("upset", UPSET, key), **kw)
    if f.type == "power":
        return _fmt(v.pick("power-" + f.kind, POWER[f.kind], key), **kw)
    if f.type == "optimal":
        return _fmt(v.pick("optimal-" + f.kind, OPTIMAL[f.kind], key), **kw)
    if f.type == "dud":
        return _fmt(v.pick("dud", DUD, key), **kw)
    if f.type == "waiver":
        return _fmt(v.pick("waiver", WAIVER, key), **kw)
    if f.type == "projection":
        return _fmt(v.pick("proj", PROJ, key), **kw)
    if f.type == "draft":
        return _fmt(v.pick("draft-" + f.kind, DRAFT[f.kind], key), **kw)
    if f.type == "standing":
        return _fmt(v.pick("standing", STANDING, key), **kw)
    if f.type == "outlook":
        return _fmt(v.pick("outlook", OUTLOOK, key), **kw)
    if f.type == "luck":
        return _fmt(v.pick("luck-" + f.kind, LUCK[f.kind], key), **kw)
    if f.type == "margin":
        return _fmt(v.pick("margin", MARGIN, key), **kw)
    if f.type == "trend":
        return _fmt(v.pick("trend-" + f.kind, TREND[f.kind], key), **kw)
    if f.type == "elo":
        return _fmt(v.pick("elo", ELO, key), **kw)
    if f.type == "median":
        return _fmt(v.pick("median-" + f.kind, MEDIAN[f.kind], key), **kw)
    if f.type == "opp":
        return _fmt(v.pick("opp-" + f.kind, OPP[f.kind], key), **kw)
    if f.type == "career":
        return _fmt(v.pick("career", CAREER, key), **kw)
    if f.type == "pregame":
        return _fmt(v.pick("pregame", PREGAME, key), **kw)
    if f.type == "plate_clinched":
        return _fmt(v.pick("plate-cl", PLATE_CLINCHED, key), **kw)
    if f.type == "plate_escape":
        return _fmt(v.pick("plate-esc", PLATE_ESCAPE, key), **kw)
    if f.type == "plate_odds":
        return _fmt(v.pick("plate-odds-" + f.kind, PLATE_ODDS[f.kind], key), **kw)
    if f.type == "plate_holder":
        return _fmt(v.pick("plate-holder", PLATE_HOLDER, key), **kw)
    if f.type == "projected":
        return _fmt(v.pick("projected", PROJECTED, key), **kw)
    if f.type == "season_rank":
        return _fmt(v.pick("season-rank", SEASON_RANK, key), **kw)
    if f.type == "league":
        return _fmt(v.pick("league", LEAGUE, key), **kw)
    if f.type == "purse":
        return _fmt(v.pick("purse-" + f.kind, PURSE[f.kind], key), **kw)
    return ""


def _lead(wk, pid, facts):
    b = dict(facts["base"])
    m = facts["margin"]
    g = facts["game"]
    po = g["type"] != "regular"
    if po:
        label = wk.sv.round_label(g)
        label = "title game" if label == "Final" else "consolation bracket" if label == "Consolation" else label.lower()
        b.update(label=label, label_cap=label[0].upper() + label[1:])
    if facts["result"] == "W":
        b["v"] = wk.voice.pick("verb-w", verb_win(m), pid)
        t = wk.voice.pick("lead-po-w" if po else "lead-w", LEAD_PO_W if po else LEAD_W, pid)
    elif facts["result"] == "L":
        b["v"] = wk.voice.pick("verb-l", verb_loss(m), pid)
        t = wk.voice.pick("lead-po-l" if po else "lead-l", LEAD_PO_L if po else LEAD_L, pid)
    else:
        t = wk.voice.pick("lead-t", LEAD_T, pid)
    text = _fmt(t, **b)
    kick = (KICK_W if facts["result"] == "W" else KICK_L if facts["result"] == "L" else {}).get(wk.tone)
    if kick and "box score" not in text and "Do the math" not in text:
        text += " " + wk.voice.pick("kick-" + facts["result"] + margin_band(m), kick[margin_band(m)], pid)
    if po and facts["result"] == "T":
        text = text[:-1] + f" in the {b['label']}."
    return text


def _why(wk, pid, facts):
    b = dict(facts["base"])
    f = facts["rank"]
    if facts.get("top") and facts["result"] != "T":
        p = facts["top"].data["p"]
        b.update(p=p["name"], pos=posf(p["pos"]), pp=pts(p["pts"]))
        tpl = WHY_TOP_R if facts["result"] == "W" else WHY_LOSER_R
        return _fmt(wk.voice.pick("why-r-" + facts["result"], tpl, pid), **b), facts["top"]
    rk, n = f.data["rank"], wk.n
    band = "top" if rk == 1 else "bottom" if rk == n else "high" if rk <= max(2, n // 3) else "low" if rk > n - max(2, n // 3) else "mid"
    k = f.data["more"] if band in ("high",) else f.data["less"]
    b.update(rk=S.ordinal(rk), N=n, k=k, ks="s" if k != 1 else "")
    facts["why_band"] = band
    return _fmt(wk.voice.pick("why-" + band, WHY_RANK[band], pid), **b), f


def _contrast(wk, pid, facts, used_types, nxt):
    """Winners get a 'but' (with a number); losers get a silver lining."""
    b = dict(facts["base"])
    v = wk.voice
    sv = wk.sv
    rec = sv.standings(wk.week)[pid]["record"] if facts["game"]["type"] == "regular" else None
    o1 = facts.get("odds_now")
    a = facts.get("lineup")
    ap = wk.allplay[pid]
    rk = wk.rank[pid]
    nums = []
    if facts["result"] == "W":
        opts = []
        if ap["w"] <= (wk.n - 1) * 0.4 and "allplay" not in used_types:
            opts.append(("gotaway", dict(w=ap["w"], l=ap["l"]), rec_nums(ap)))
        if a and a["left_on_bench"] >= 15 and "optimal" not in used_types:
            opts.append(("left", dict(left=pts(a["left_on_bench"])), [a["left_on_bench"]]))
        if rk > wk.n // 2 and facts.get("why_band") not in ("low", "mid", "bottom"):
            opts.append(("rank", dict(rk=S.ordinal(rk)), [facts["me"], rk]))
        if rec and S.win_pct(rec) < 0.5 and "standing" not in used_types and "season" not in used_types:
            opts.append(("record", dict(rec=rec_str(rec)), rec_nums(rec)))
        if o1 and 0 < o1["playoff"] < 0.5 and "outlook" not in used_types and "odds" not in used_types:
            s_, v_ = pct_str(o1["playoff"])
            opts.append(("odds", dict(p1=s_), [o1["playoff"], v_]))
        if facts["margin"] < 5:
            opts.append(("close", {}, [facts["margin"]]))
        if facts["game"]["type"] == "regular" and "standing" not in used_types:
            ahead = wk.sv.seed_order(wk.week).index(pid)
            if ahead:
                opts.append(("ahead", dict(k=ahead, ks="s" if ahead != 1 else "", kv="sit" if ahead != 1 else "sits",
                                             be="are" if ahead != 1 else "is"), [ahead]))
        if rk > 1 and facts.get("why_band") not in ("high", "mid", "low"):
            opts.append(("more", dict(k=rk - 1, ks="s" if rk - 1 != 1 else ""), [rk - 1, facts["me"]]))
        g = facts["game"]
        if g["type"] == "consolation":
            opts = [o for o in opts if o[0] in ("gotaway", "left", "close")] + [("cons", {}, [0])]
        elif g["type"] == "playoffs":
            left = 0
            if wk.sv.bracket_size > 1:
                left = int(round(math.log2(wk.sv.bracket_size))) - (g["week"] - wk.sv.playoff_start) - 1
            opts = [o for o in opts if o[0] in ("gotaway", "left", "close")]
            if left > 0:
                opts.append(("po", dict(k=left, ks="s" if left != 1 else ""), [left]))
        opts.append(("one", {}, [1]))
        kind, extra, nums = opts[0]
        b.update(extra)
        return _fmt(v.pick("but-" + kind, BUT[kind], pid), **b), Fact("contrast", "but-" + kind, weight=None, numbers=nums)
    if facts["result"] == "L":
        opts = []
        if ap["w"] >= (wk.n - 1) / 2 and "allplay" not in used_types:
            opts.append(("allplay", dict(w=ap["w"]), [ap["w"]]))
        if rk <= wk.n // 2 and facts.get("why_band") not in ("top", "high", "mid"):
            opts.append(("rank", dict(rk=S.ordinal(rk)), [facts["me"], rk]))
        if o1 and o1["playoff"] >= 0.5 and not o1["clinched"] and "odds" not in used_types and "outlook" not in used_types:
            s_, v_ = pct_str(o1["playoff"])
            opts.append(("odds", dict(p1=s_), [o1["playoff"], v_]))
        if rec and S.win_pct(rec) >= 0.6 and "standing" not in used_types and "season" not in used_types:
            opts.append(("record", dict(rec=rec_str(rec)), rec_nums(rec)))
        opts.append(("slate", {}, []))
        kind, extra, nums = opts[0]
        b.update(extra)
        return _fmt(v.pick("lining-" + kind, LINING[kind], pid), **b), Fact("contrast", "lining-" + kind, weight=None, numbers=nums)
    return None, None


def _forward(wk, pid, facts):
    b = dict(facts["base"])
    v = wk.voice
    sv = wk.sv
    g2 = _next_game(wk, pid)
    if g2:
        _, opp2, _, _, t2 = S.side(g2, pid)
        hh = wk.lg.h2h(pid, opp2, (wk.season, wk.week))
        r = hh["record"]
        n_meet = sum(r.values())
        st2 = sv.standings(wk.week)[opp2]["record"]
        b.update(o2=wk.name(opp2), t2=wk.team(opp2), nw=g2["week"], srec=rec_str(r))
        nums = [g2["week"]] + rec_nums(r)
        nxt = {"o2": wk.name(opp2), "rec2": rec_str(st2), "rec_nums": rec_nums(st2)}
        if n_meet == 0:
            return _fmt(v.pick("fwd-first", FORWARD["first"], pid), **b), Fact("forward", "first", weight=None, numbers=nums), nxt
        if r["w"] > r["l"]:
            sr = f"leads that series {rec_str(r)}"
        elif r["w"] < r["l"]:
            sr = f"trails that series {rec_str(r)}"
        else:
            sr = f"is even in that series at {rec_str(r)}"
        b["sr"] = sr
        if g2["type"] == "playoffs" or sv.round_label(g2) in ("Third-place game", "Fifth-place game"):
            lbl = sv.round_label(g2)
            b["round"] = "title game" if lbl == "Final" else lbl.lower()
            return _fmt(v.pick("fwd-po", FORWARD["playoff_next"], pid), **b), Fact("forward", "playoff", weight=None, numbers=nums), nxt
        return _fmt(v.pick("fwd-next", FORWARD["next"], pid), **b), Fact("forward", "next", weight=None, numbers=nums), nxt
    if wk.week == sv.reg_weeks and not sv.finished:
        seed = sv.seeds_final().get(pid) if wk.week >= sv.reg_weeks else None
        if seed and seed <= sv.spots:
            b["seed"] = seed
            return _fmt(v.pick("fwd-br", FORWARD["bracket"], pid), **b), Fact("forward", "bracket", weight=None, numbers=[seed]), None
    end = sv.info.get("end_week") or max(sv.final_weeks or [0])
    if sv.finished and wk.week >= max(sv.final_weeks or [0]):
        b["season"] = wk.season
        return _fmt(v.pick("fwd-over", FORWARD["over"], pid), **b), Fact("forward", "over", weight=None, numbers=[wk.season]), None
    if wk.week >= sv.reg_weeks or wk.week >= end:
        return _fmt(v.pick("fwd-off", FORWARD["offseason"], pid), **b), Fact("forward", "offseason", weight=None, numbers=[]), None
    return _fmt(v.pick("fwd-off", FORWARD["offseason"], pid), **b), Fact("forward", "offseason", weight=None, numbers=[]), None


def compose_paragraph(wk, pid, facts, type_counts, roast_target):
    """Lead + why + 2-3 facts by weight (capped per type per week) + but/lining + forward look, 60-110 words."""
    base = facts["base"]
    lead = _lead(wk, pid, facts)
    facts["lead"].text = lead
    why, why_fact = _why(wk, pid, facts)
    why_fact.text = why
    fwd, fwd_fact, nxt = _forward(wk, pid, facts)
    fwd_fact.text = fwd
    cands = sorted(facts["list"], key=lambda f: -f.weight)
    chosen = []
    pids = [pid, facts["opp"]]
    for f in cands:
        if len(chosen) >= 3:
            break
        if type_counts[f.type] >= FACT_CAP or f.type in [c.type for c in chosen]:
            continue
        t = render_fact(wk, pid, f, base)
        if not t or wk.banned_hit(pids, t):
            continue
        f.text = t
        chosen.append(f)
    contrast, cfact = _contrast(wk, pid, facts, [c.type for c in chosen], nxt)
    if contrast and wk.banned_hit(pids, contrast):
        contrast = None
    # dont_mention also covers the required sentences: fall back to plainer wording
    if wk.banned_hit(pids, lead):
        b = facts["base"]
        word = {"W": "won", "L": "lost", "T": "tied"}[facts["result"]]
        lead = f"{b['n']} ({b['t']}) {word} {b['s']}-{b['os']}."
        facts["lead"].text = lead
    if wk.banned_hit(pids, why):
        why = ""
        why_fact.text = ""
    if wk.banned_hit(pids, fwd):
        nw = [x for x in fwd_fact.numbers[:1]]
        fwd = f"On to Week {nw[0]}." if nw else ""
        fwd_fact.text = fwd

    def assemble(ch):
        skip_why = facts.get("top") is None and any(c.type == "allplay" and c.kind == "perfect" for c in ch)
        body = [lead] + ([] if skip_why else [why]) + [c.text for c in ch]
        if contrast:
            body.append(contrast)
        body.append(fwd)
        return " ".join(x for x in body if x)
    text = assemble(chosen)
    extra = [f for f in cands if f not in chosen and type_counts[f.type] < FACT_CAP]
    while wc(text) < MIN_WORDS and extra and len(chosen) < 7:
        f = extra.pop(0)
        if f.type in [c.type for c in chosen]:
            continue
        t = render_fact(wk, pid, f, base)
        if t and not wk.banned_hit(pids, t):
            f.text = t
            chosen.append(f)
            text = assemble(chosen)
    if wc(text) < MIN_WORDS:
        st = wk.sv.standings(wk.week)[pid]
        r = st["record"]
        filler = Fact("season", "", weight=None, numbers=rec_nums(r) + [st["pf"]])
        has_rec = any(c.type == "standing" for c in chosen) or (contrast and "record" in (cfact.kind if cfact else ""))
        filler.text = wk.voice.pick("season-pf", {
            "broadcast": [f"{base['n']} has scored {pts(st['pf'])} points this season.", f"That's {pts(st['pf'])} points for on the season."],
            "hype": [f"{pts(st['pf'])} points on the season and counting!"],
            "analyst": [f"Season points for: {pts(st['pf'])}."],
            "roast": [f"{pts(st['pf'])} points this season, for the record."]}, pid) if has_rec else wk.voice.pick("season-line", {
            "broadcast": [f"{base['n']} is {rec_str(r)} with {pts(st['pf'])} points for this season.",
                          f"The season line reads {rec_str(r)} and {pts(st['pf'])} points for."],
            "hype": [f"{rec_str(r)} on the season with {pts(st['pf'])} points scored!"],
            "analyst": [f"Season to date: {rec_str(r)}, {pts(st['pf'])} points for."],
            "roast": [f"The season so far: {rec_str(r)}, {pts(st['pf'])} points for. Make of that what you will."]}, pid)
        chosen.append(filler)
        text = assemble(chosen)
    closers = {"broadcast": ["Plenty to talk about at the next tailgate.", "The story of this season is still being written.",
                             "Another chapter in the league's long history."],
               "hype": ["Buckle up, because this league never gets boring!", "Stay tuned, this one's got legs!", "What a week to be watching!"],
               "analyst": ["The numbers above tell most of the story.", "Context matters, and the full league picture is below.",
                           "The rest of the week's data is in the tables."],
               "roast": ["File this one under 'developing story'.", "The group chat will have opinions.", "Somebody screenshot this."]}
    for i in range(2):
        if wc(text) >= MIN_WORDS:
            break
        closer = Fact("closer", str(i), weight=None, numbers=[])
        opts = closers.get(wk.tone) or closers["broadcast"]
        closer.text = opts[(i + len(pid)) % len(opts)] if i else wk.voice.pick("closer", opts, pid)
        if i and closer.text in [c.text for c in chosen]:
            closer.text = opts[(i + len(pid) + 1) % len(opts)]
        chosen.append(closer)
        text = assemble(chosen)
    while wc(text) > MAX_WORDS and chosen:
        drop = min(chosen, key=lambda f: f.weight or 0)
        chosen.remove(drop)
        text = assemble(chosen)
    if wc(text) > MAX_WORDS and contrast:
        contrast = None
        text = assemble(chosen)
    for f in chosen:
        if f.type in WEIGHTS:
            type_counts[f.type] += 1
    used = [facts["lead"], why_fact] + chosen + ([cfact] if contrast and cfact else []) + [fwd_fact]
    if contrast and cfact:
        cfact.text = contrast
    unused = [f for f in facts["list"] if f not in chosen]
    return text, used, unused


# --------------------------------------------------------------------------- league-level pieces

def roast_targets(lg, season, through):
    """The week's main roast target for each final week up to `through`: the lowest scorer, unless he was
    last week's target, then the next-lowest loser (never the same manager two weeks running)."""
    sv = lg.season(season)
    out, prev = {}, None
    for w in sv.final_weeks:
        if w > through:
            break
        sc = sv.score[w]
        losers = [p for p in sc if S.side(sv.opp[w][p], p)[0] < S.side(sv.opp[w][p], p)[2]]
        order = sorted(losers or list(sc), key=lambda p: (sc[p], p))
        pick = next((p for p in order if p != prev), order[0] if order else None)
        out[w] = pick
        prev = pick
    return out


def pick_gotw(wk):
    """Drama score: 0.4 closeness + 0.25 odds swing + 0.2 combined-score percentile + 0.15 rivalry."""
    sv, lg = wk.sv, wk.lg
    if not wk.final:
        flagged = [g for g in sv.upcoming if g["week"] == wk.week and g.get("gotw")]
        return flagged[0] if flagged else (wk.games[0] if wk.games else None)
    now = sv.odds_at(wk.week) if wk.week <= sv.reg_weeks else None
    prev = sv.odds_at(wk.prev_weeks[-1]) if wk.prev_weeks and wk.week <= sv.reg_weeks else None
    pool = [g for g in wk.games if g["type"] == "playoffs"] or [g for g in wk.games if g["type"] == "regular"] or wk.games
    combos = sorted(g["ap"] + g["bp"] for g in wk.games)
    best, best_s = None, -1
    for g in pool:
        close = max(0.0, min(1.0, 1 - abs(g["ap"] - g["bp"]) / 30))
        swing = 0.0
        if now and prev:
            swing = min(1.0, sum(abs(now[p]["playoff"] - prev[p]["playoff"]) for p in (g["a"], g["b"]) if p in now and p in prev))
        comb = combos.index(g["ap"] + g["bp"]) / max(1, len(combos) - 1)
        hh = lg.h2h(g["a"], g["b"], (wk.season, wk.week))
        n = sum(hh["record"].values())
        rivalry = 1.0 if n >= 8 and abs(hh["record"]["w"] - hh["record"]["l"]) <= 2 else 0.0
        if g["type"] == "playoffs":
            rivalry = 1.0
        s = 0.4 * close + 0.25 * swing + 0.2 * comb + 0.15 * rivalry
        if s > best_s + 1e-9:
            best, best_s = g, s
    return best


def gotw_text(wk, g, mfacts):
    """90-150 words on the Game of the Week: result, who carried it, all-play, series, stakes, what's next."""
    a, b = (g["a"], g["b"]) if g["ap"] >= g["bp"] else (g["b"], g["a"])
    fa, fb = mfacts[a], mfacts[b]
    A, B = wk.name(a), wk.name(b)
    d = wk.dec(g)
    sa, sb = max(g["ap"], g["bp"]), min(g["ap"], g["bp"])
    m = sa - sb
    nums = [sa, sb, m, wk.n]
    v = wk.voice
    core, extra = [], []
    core.append(v.pick("gotw-open", {
        "broadcast": [f"{A} vs. {B} was the week's marquee game, and it delivered.",
                      f"The Game of the Week put {A} and {B} in the same ring."],
        "hype": [f"{A} vs. {B} had everything, and it lived up to the billing!"],
        "analyst": [f"Game of the Week: {A} ({wk.team(a)}) vs. {B} ({wk.team(b)})."],
        "roast": [f"{A} vs. {B} was billed as the Game of the Week, and somebody had to win it."]}, "gotw"))
    if sa == sb:
        core.append(f"It ended level at {pts(sa, d)}.")
    else:
        verb = v.pick("gotw-verb", verb_win(m), "gotw")
        core.append(f"{A} ({wk.team(a)}) {verb} {B} ({wk.team(b)}) {pts(sa, d)}-{pts(sb, d)}, a {margin_str(m)}-point margin.")
    if fa.get("top") and fb.get("top"):
        pa_, pb_ = fa["top"].data["p"], fb["top"].data["p"]
        core.append(f"{pa_['name']} ({posf(pa_['pos'])}) led {A} with {pts(pa_['pts'])}, while {pb_['name']} ({posf(pb_['pos'])}) "
                    f"paced {B} with {pts(pb_['pts'])}.")
        nums += [pa_["pts"], pb_["pts"]]
    else:
        ra, rb = wk.rank[a], wk.rank[b]
        core.append(f"{A}'s {pts(sa, d)} ranked {S.ordinal(ra)} of {wk.n} this week; {B}'s {pts(sb, d)} ranked {S.ordinal(rb)}.")
        nums += [ra, rb]
    ap_a, ap_b = wk.allplay[a], wk.allplay[b]
    extra.append(f"In the all-play, {A} went {ap_a['w']}-{ap_a['l']} and {B} went {ap_b['w']}-{ap_b['l']}.")
    nums += rec_nums(ap_a) + rec_nums(ap_b)
    hh = wk.lg.h2h(a, b, (wk.season, wk.week))
    r = hh["record"]
    nums += rec_nums(r)
    if r["w"] > r["l"]:
        core.append(f"{A} now leads the all-time series {rec_str(r)}.")
    elif r["w"] < r["l"]:
        core.append(f"{B} still leads the all-time series {r['l']}-{r['w']}" + (f"-{r['t']}" if r["t"] else "") + ".")
    else:
        core.append(f"The all-time series is level at {rec_str(r)}.")
    for pid, f in ((a, fa), (b, fb)):
        for x in f["list"]:
            if x.type == "odds" and x.kind in ("up", "down"):
                extra.append(f"{wk.name(pid)}'s playoff odds moved from {x.data['p0']} to {x.data['p1']}.")
                nums += x.numbers
            elif x.type == "odds" and x.kind in ("clinched", "clinched_l"):
                extra.append(f"{wk.name(pid)} has clinched a playoff spot.")
            elif x.type == "odds" and x.kind == "eliminated":
                extra.append(f"{wk.name(pid)} is now mathematically eliminated.")
            elif x.type == "upset":
                extra.append(f"Before kickoff, {wk.name(pid)} had a {x.data['wp']} chance to win.")
                nums += x.numbers
            elif x.type == "optimal" and x.kind == "would_have_won":
                extra.append(f"{wk.name(pid)} will wince at the bench: the optimal lineup scored {x.data['opt']}.")
                nums += x.numbers
            elif x.type == "playoff" and x.kind in ("champion", "advance", "out", "runner_up"):
                extra.insert(0, render_fact(wk, pid, x, mfacts[pid]["base"]))
                nums += x.numbers
    proj_a = g.get("ap_proj") if g["a"] == a else g.get("bp_proj")
    proj_b = g.get("bp_proj") if g["a"] == a else g.get("ap_proj")
    if proj_a and proj_b:
        extra.append(f"Yahoo had projected {pts(proj_a)} for {A} and {pts(proj_b)} for {B}.")
        nums += [proj_a, proj_b]
    if g["type"] == "regular":
        st = wk.sv.standings(wk.week)
        extra.append(f"That leaves {A} at {rec_str(st[a]['record'])} and {B} at {rec_str(st[b]['record'])}.")
        nums += rec_nums(st[a]["record"]) + rec_nums(st[b]["record"])
    nxt = []
    for pid in (a, b):
        g2 = _next_game(wk, pid)
        if g2:
            nxt.append(f"{wk.name(pid)} meets {wk.name(S.side(g2, pid)[1])}")
    closer = ("Next week, " + " and ".join(nxt) + ".") if nxt else ""
    pad = []
    for pid in (a, b):
        seq = wk.sv.results_seq(pid, wk.week)
        st_ = S.streak_of(seq)
        if st_ and st_[0] in "WL" and int(st_[1:]) >= 2:
            k = int(st_[1:])
            pad.append(f"{wk.name(pid)} has now {'won' if st_[0] == 'W' else 'lost'} {k} straight.")
            nums.append(k)
    pw = wk.sv.power().get(wk.week, {})
    if a in pw and b in pw:
        pad.append(f"The power rankings have {A} at No. {pw[a]['rank']} and {B} at No. {pw[b]['rank']}.")
        nums += [pw[a]["rank"], pw[b]["rank"]]
    elo = wk.lg.elo_as_of(wk.season, wk.week)
    if a in elo and b in elo:
        pad.append(f"Their Elo ratings now read {elo[a]:.0f} and {elo[b]:.0f}.")
        nums += [round(elo[a]), round(elo[b])]
    parts = core + extra
    while pad and wc(" ".join(parts + [closer])) < 90:
        parts.append(pad.pop(0))
    while extra and wc(" ".join(parts + [closer])) > 150:
        extra.pop()
        parts = core + extra
    return " ".join(x for x in parts + [closer] if x), nums


def award_context(wk, a):
    """25 words or fewer of context for one award, with the numbers used."""
    i = a["info"]
    pid = a["pid"]
    sc = wk.score.get(pid)
    kw = {"s": pts(sc) if sc is not None else "", "o": wk.name(i["opp"]) if i.get("opp") else ""}
    nums = [sc] if sc is not None else []
    if "allplay" in i:
        ap = i["allplay"]
        kw.update(w=ap["w"], l=ap["l"], tt=f"-{ap['t']}" if ap["t"] else "")
        nums += rec_nums(ap)
    if "ws" in i:
        dec = 2 if abs(i["ws"] - i["ls"]) < 0.1 else 1
        kw.update(ws=pts(i["ws"], dec), ls=pts(i["ls"], dec), m=margin_str(abs(i["ws"] - i["ls"])))
        nums += [i["ws"], i["ls"], abs(i["ws"] - i["ls"])]
    if "rank" in i:
        kw.update(rk=S.ordinal(i["rank"]), N=wk.n)
        nums += [i["rank"], wk.n]
    if "optimal" in i:
        kw.update(opt=pts(i["optimal"]))
        nums.append(i["optimal"])
    if "opp_score" in i:
        kw.update(os=pts(i["opp_score"]), by=pts(i["optimal"] - i["opp_score"]))
        nums += [i["opp_score"], i["optimal"] - i["opp_score"]]
    if "player" in i:
        kw.update(player=i["player"], pos=posf(i.get("pos", "")), pp=pts(i.get("pts", float(a["value"]) if a["value"].replace(".", "").isdigit() else 0)))
        nums.append(i.get("pts", float(a["value"]) if a["value"].replace(".", "").isdigit() else 0))
    if "wp" in i:
        s_, v_ = pct_str(i["wp"])
        kw.update(wp=s_, src="Yahoo" if i.get("source") == "yahoo" else "Elo")
        nums += [i["wp"], v_]
    if "share" in i:
        s_, v_ = pct_str(i["share"])
        kw["share"] = s_
        nums += [i["share"], v_]
    if "eff" in i:
        s_, v_ = pct_str(i["eff"])
        kw["eff"] = s_
        nums += [i["eff"], v_]
    if "proj" in i:
        kw.update(proj=pts(i["proj"]), d=pts(abs(i["score"] - i["proj"])))
        nums += [i["proj"], abs(i["score"] - i["proj"])]
    if "starters" in i:
        kw.update(bench=pts(float(a["value"])), st=pts(i["starters"]))
        nums += [float(a["value"]), i["starters"]]
    if "since" in i:
        kw.update(fw=i["since"], how={"add": "pickup", "trade": "trade pickup"}.get(i.get("how"), "pickup"))
        nums.append(i["since"])
    text = _fmt(wk.voice.pick("award-" + a["id"], AWARD_CONTEXT.get(a["id"], [""]), pid), **kw)
    if wc(text) > 25:
        text = " ".join(text.split()[:25]).rstrip(",;:") + "."
    if wk.banned_hit([pid, i.get("opp")], text):
        text = f"Scored {kw['s']}." if kw["s"] else ""
    return text, nums


def headline_and_lede(wk, awards, gotw, mf, target, belt_change, ceremony=None):
    """Headline (70 characters or fewer) and a 2-3 sentence lede, with the numbers used."""
    by = {a["id"]: a for a in awards}
    nums = []
    top = by.get("top_dog")
    heads = []
    records = [(p, f) for p, x in mf.items() for f in x["list"] if f.type == "record" and f.kind in ("league_high", "league_margin")]
    champ = [(p, f) for p, x in mf.items() for f in x["list"] if f.type == "playoff" and f.kind == "champion"]
    if champ:
        p, f = champ[0]
        heads.append((f"{wk.name(p)} Wins The {wk.season} Title", [wk.season]))
    if records:
        p, f = records[0]
        heads.append((f"Record Book: {wk.name(p)} Hangs {pts(mf[p]['me'])}" if f.kind == "league_high"
                      else f"{wk.name(p)} Wins By {margin_str(mf[p]['margin'])}, A League Record", f.numbers))
    if by.get("upset"):
        u = by["upset"]
        s_, v_ = pct_str(u["info"]["wp"])
        heads.append((f"{wk.name(u['pid'])} Stuns {wk.name(u['info']['opp'])} As A {s_} Underdog", [u["info"]["wp"], v_]))
    if belt_change:
        w_, l_ = belt_change
        heads.append((f"New Belt Holder: {wk.name(w_)} Takes It From {wk.name(l_)}", []))
    if top:
        o = top["info"]["opp"]
        heads.append((f"{wk.name(top['pid'])} Drops {pts(wk.score[top['pid']])} On {wk.name(o)}", [wk.score[top["pid"]]]))
    nb = by.get("nail_biter")
    if nb and float(nb["value"]) < 2:
        heads.append((f"{wk.name(nb['pid'])} Survives {wk.name(nb['info']['opp'])} By {margin_str(float(nb['value']))}", [float(nb["value"])]))
    second = None
    if target and target in wk.score and (not top or target != top["pid"]):
        low = min(wk.score.values())
        verb = "Bottoms Out At" if wk.score[target] == low else "Stumbles At"
        second = (f"{wk.name(target)} {verb} {pts(wk.score[target])}", [wk.score[target]])
    if ceremony:
        pname = wk.lg.plate_name()
        second = (f"{wk.name(ceremony['pid'])} Gets {pname}" if not ceremony["repeat"] else f"{pname} Stays With {wk.name(ceremony['pid'])}", [])
    head, hn = heads[0] if heads else (f"Week {wk.week} In The Books", [wk.week])
    if second and len(head) + 2 + len(second[0]) <= 70:
        head, hn = head + "; " + second[0], hn + second[1]
    if len(head) > 70:
        head = head[:67].rstrip() + "..."
    nums += hn + [wk.week]
    # lede
    v = wk.voice
    lede = []
    if top:
        p = top["pid"]
        ap = wk.allplay[p]
        o = top["info"]["opp"]
        s1 = v.pick("lede-top", {
            "broadcast": [f"{wk.name(p)} owned Week {wk.week}, posting {pts(wk.score[p])} points and a {ap['w']}-{ap['l']} all-play mark against {wk.name(o)}.",
                          f"Week {wk.week} belonged to {wk.name(p)}, whose {pts(wk.score[p])} topped the league and beat {wk.name(o)}."],
            "hype": [f"WEEK {wk.week} WAS ALL {wk.name(p).upper()}: {pts(wk.score[p])} points and a {ap['w']}-{ap['l']} all-play week!"],
            "analyst": [f"Week {wk.week}'s top score was {wk.name(p)}'s {pts(wk.score[p])} ({ap['w']}-{ap['l']} all-play) against {wk.name(o)}."],
            "roast": [f"{wk.name(p)} put up {pts(wk.score[p])} in Week {wk.week}, a {ap['w']}-{ap['l']} all-play week, so brace for the victory lap."]}, "lede")
        lede.append(s1)
        nums += [wk.score[p]] + rec_nums(ap) + [wk.week]
    if target and target in wk.score:
        g = wk.game_of(target)
        me, o, op, _, _ = S.side(g, target)
        rk = wk.rank[target]
        s2 = v.pick("lede-target", {
            "broadcast": [f"At the other end, {wk.name(target)} managed {pts(me)} in a loss to {wk.name(o)}, {S.ordinal(rk)} of {wk.n}.",
                          f"{wk.name(target)} had the rough afternoon: {pts(me)} points and a loss to {wk.name(o)}."],
            "hype": [f"{wk.name(target)} hit a wall at {pts(me)}, but there's always next week."],
            "analyst": [f"The low end: {wk.name(target)}, {pts(me)} ({S.ordinal(rk)} of {wk.n}), a loss to {wk.name(o)}."],
            "roast": [f"Meanwhile {wk.name(target)} scored {pts(me)}, {S.ordinal(rk)} of {wk.n}, and {wk.name(o)} said thank you.",
                      f"{wk.name(target)} brought {pts(me)} points to a game against {wk.name(o)}, {S.ordinal(rk)} of {wk.n}."]}, "lede")
        if not wk.banned_hit([target], s2):
            lede.append(s2)
            nums += [me, rk, wk.n]
    pu = wk.lg.purse(wk.season)
    payday = pu and pu["results"] and wk.week == max(wk.sv.final_weeks or [0])
    if payday:
        bits = [f"{wk.name(r['pid'])} {money(r['amount'])}" for r in pu["results"] if r["pid"] and r["amount"]]
        if bits:
            lede.append("The money: " + ", ".join(bits) + ".")
            nums += [r["amount"] for r in pu["results"]]
    elif ceremony:
        st = wk.sv.standings(wk.sv.reg_weeks)[ceremony["pid"]]["record"]
        pm = S.plate_mid(wk.lg.plate_name())
        lede.append(f"And the regular season is in the books: {wk.name(ceremony['pid'])} finishes last at {rec_str(st)} and gets {pm}.")
        nums += rec_nums(st)
    elif gotw is not None and gotw.get("ap") is not None:
        a, b = (gotw["a"], gotw["b"]) if gotw["ap"] >= gotw["bp"] else (gotw["b"], gotw["a"])
        d = wk.dec(gotw)
        sa, sb = max(gotw["ap"], gotw["bp"]), min(gotw["ap"], gotw["bp"])
        lede.append(f"The Game of the Week went to {wk.name(a)}, {pts(sa, d)}-{pts(sb, d)} over {wk.name(b)}.")
        nums += [sa, sb]
    elif belt_change:
        lede.append(f"And the Belt changed hands: {wk.name(belt_change[0])} has it now.")
    return head, " ".join(lede[:3]), nums


# --------------------------------------------------------------------------- the facts check

_NUM = re.compile(r"(?<![A-Za-z])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(%?)")


def numbers_in(text, names=()):
    for n in names:
        if n and any(c.isdigit() for c in n):
            text = text.replace(n, " ")
    out = []
    for m in _NUM.finditer(text):
        whole, frac, pc = m.group(1), m.group(2), m.group(3)
        v = float(whole.replace(",", "") + ("." + frac if frac else ""))
        out.append((m.group(0), v, len(frac) if frac else 0, bool(pc)))
    return out


def traceable(v, d, is_pct, pool):
    for n in pool:
        if n is None or isinstance(n, bool):
            continue
        x = abs(float(n))
        if abs(round(x, d) - v) < 1e-6:
            return True
        if is_pct and abs(round(x * 100, d) - v) < 1e-6:
            return True
        if is_pct and abs(min(99, max(1, round(x * 100))) - v) < 1e-6 and 0 < x < 1:
            return True
    return False


def facts_check(texts, names):
    """texts: [(where, text, allowed numbers)]. Every number in the text must come from its numbers."""
    problems = []
    for where, text, pool in texts:
        if not text:
            continue
        for raw, v, d, is_pct in numbers_in(text, names):
            if not traceable(v, d, is_pct, pool):
                problems.append({"where": where, "number": raw, "text": text})
    return {"ok": not problems, "problems": problems}


# --------------------------------------------------------------------------- the whole week

def build_weekly(lg, season, week=None, tone="broadcast"):
    sv = lg.season(season)
    if week is None:
        week = max(sv.final_weeks) if sv.final_weeks else (sv.current_week or 1)
    week = int(week)
    wk = Week(lg, season, week, tone)
    if not wk.games:
        return _preview(lg, wk)
    recs = _records_before(wk)
    mf = {pid: manager_facts(wk, pid, recs) for pid in wk.score}
    targets = roast_targets(lg, wk.season, wk.week)
    target = targets.get(wk.week)
    awards = S._week_awards_cached(lg, wk.season, wk.week)
    belt_before = None
    prior = [sw for sw in lg.belt()["after"] if sw < (wk.season, wk.week)]
    if prior:
        belt_before = lg.belt()["after"][max(prior)]
    belt_after = lg.belt_holder(wk.season, wk.week)
    belt_change = (belt_after, belt_before) if belt_before and belt_after != belt_before else None
    gotw = pick_gotw(wk)
    names = wk.entity_names()
    checks = []
    # manager paragraphs, the biggest stories first (so the per-type cap leaves room for them)
    type_counts = defaultdict(int)
    order = sorted(mf, key=lambda p: (-max([f.weight for f in mf[p]["list"]] or [0]), p))
    managers = {}
    for pid in order:
        text, used, unused = compose_paragraph(wk, pid, mf[pid], type_counts, target)
        pool = [x for f in used for x in f.numbers]
        checks.append((f"managers[{pid}].paragraph", text, pool))
        f = mf[pid]
        managers[pid] = {"pid": pid, "team": wk.team(pid), "name": wk.name(pid), "result": f["result"],
                         "score": S.r2(f["me"]), "opp": f["opp"], "opp_score": S.r2(f["op"]), "paragraph": text,
                         "words": wc(text), "facts": [x.out(True) for x in used] + [x.out(False) for x in unused]}
    man_list = sorted(managers.values(), key=lambda m: (-m["score"], m["pid"]))
    # awards
    award_out = []
    for a in awards:
        ctx, nums = award_context(wk, a)
        checks.append((f"awards[{a['id']}].context", ctx, nums + [float(a["value"].rstrip("%")) if a["value"].rstrip("%").replace(".", "").isdigit() else 0]))
        award_out.append({"id": a["id"], "name": a["name"], "kind": a["kind"], "pid": a["pid"], "value": a["value"],
                          "context": ctx, "data": a["data"], "player": a["info"].get("player")})
        wk.league_facts.append({"type": "award", "id": a["id"], "pid": a["pid"], "numbers": nums})
    # scoreboard
    scoreboard = []
    for g in sorted(wk.games, key=lambda g: -(g["ap"] + g["bp"])):
        m = abs(g["ap"] - g["bp"])
        win, lose = (g["a"], g["b"]) if g["ap"] > g["bp"] else (g["b"], g["a"])
        tags = []
        if gotw is g:
            tags.append("GOTW")
        if g["ap"] != g["bp"]:
            wp, src = S.pregame_wp(lg, g, win)
            if wp is not None and wp < S.UPSET_WP:
                tags.append("UPSET")
            if m < 3:
                tags.append("NAIL-BITER")
            if m > 40:
                tags.append("BLOWOUT")
            if wk.score[lose] > 0 and wk.score[win] >= 2 * wk.score[lose]:
                tags.append("DOUBLE UP")
        d = wk.dec(g)
        if g["ap"] == g["bp"]:
            text = f"{wk.name(g['a'])} and {wk.name(g['b'])} tied at {pts(g['ap'], d)}."
        else:
            verb = wk.voice.pick("sb-verb", verb_win(m), f"{g['a']}{g['b']}")
            text = f"{wk.name(win)} ({wk.team(win)}) {verb} {wk.name(lose)} ({wk.team(lose)}) {pts(wk.score[win], d)}-{pts(wk.score[lose], d)}."
        checks.append((f"scoreboard[{g['a']}-{g['b']}].text", text, [g["ap"], g["bp"], m]))
        scoreboard.append({"a": g["a"], "b": g["b"], "ap": S.r2(g["ap"]), "bp": S.r2(g["bp"]), "margin": S.r2(m),
                           "type": g["type"], "tags": tags, "at": g.get("at"), "bt": g.get("bt"),
                           "ap_proj": g.get("ap_proj"), "bp_proj": g.get("bp_proj"), "a_wp": g.get("a_wp"), "b_wp": g.get("b_wp"),
                           "winner": win if g["ap"] != g["bp"] else None, "text": text})
    # game of the week
    gotw_out = None
    if gotw is not None:
        gt, gn = gotw_text(wk, gotw, mf)
        checks.append(("gotw.text", gt, gn))
        hh = lg.h2h(gotw["a"], gotw["b"], (wk.season, wk.week))
        gotw_out = {"a": gotw["a"], "b": gotw["b"], "ap": S.r2(gotw["ap"]), "bp": S.r2(gotw["bp"]), "text": gt,
                    "words": wc(gt), "series": {"a_wins": hh["record"]["w"], "b_wins": hh["record"]["l"], "ties": hh["record"]["t"]},
                    "yahoo_flag": bool(gotw.get("gotw"))}
    head, lede, ln = headline_and_lede(wk, awards, gotw, mf, target, belt_change, plate_ceremony(wk)[0])
    checks.append(("headline", head, ln))
    checks.append(("lede", lede, ln))
    # power
    pw = sv.power().get(wk.week, {})
    power_out = []
    for pid, row in sorted(pw.items(), key=lambda kv: kv[1]["rank"]):
        blurb, bn = S.power_blurb(lg, wk.season, wk.week, pid, row, S.streak_of(sv.results_seq(pid, wk.week)))
        if wk.banned_hit([pid], blurb):
            blurb = f"No. {row['rank']} this week."
        checks.append((f"power[{pid}].blurb", blurb, bn))
        power_out.append({"pid": pid, "rank": row["rank"], "prev_rank": row["prev_rank"], "tier": row["tier"],
                          "score": S.r3(row["score"]), "blurb": blurb})
    pp, pp_nums = playoff_picture(wk)
    checks.append(("playoff_picture.text", pp["text"], pp_nums))
    rw = records_watch(wk, recs)
    for i, r in enumerate(rw):
        checks.append((f"records_watch[{i}]", r["text"], r.pop("_nums")))
    rv = rivalry_notes(wk)
    for i, r in enumerate(rv):
        checks.append((f"rivalry_notes[{i}]", r["text"], r.pop("_nums")))
    otd = on_this_day(wk)
    if otd:
        checks.append(("on_this_day.text", otd["text"], otd.pop("_nums")))
    tx = transactions_note(wk, mf)
    for i, r in enumerate(tx):
        checks.append((f"transactions[{i}]", r["text"], r.pop("_nums")))
    pwatch, pw_nums = plate_watch(wk)
    if pwatch:
        checks.append(("plate_watch.text", pwatch["text"], pw_nums))
    cer, cer_nums = plate_ceremony(wk)
    if cer:
        checks.append(("plate_ceremony.text", cer["text"], cer_nums))
    tally = S.award_tally(lg, wk.season, wk.week)
    note = (wk.lore.get("commissioner_notes") or {}).get(f"{wk.season}-{wk.week}")
    out = {
        "season": wk.season, "week": wk.week, "final": wk.final, "has_rosters": wk.lu is not None, "tone": wk.tone,
        "headline": head, "lede": lede, "scoreboard": scoreboard, "gotw": gotw_out, "awards": award_out,
        "power": power_out, "playoff_picture": pp, "records_watch": rw, "rivalry_notes": rv, "on_this_day": otd,
        "transactions": tx, "managers": man_list, "plate_watch": pwatch, "plate_ceremony": cer,
        "plate": lg.plate_as_of(wk.season, wk.week), "purse": lg.purse(wk.season),
        "award_tally": sorted(({"pid": p, "good": t["good"], "shame": t["shame"]} for p, t in tally.items()),
                              key=lambda r: (-r["good"], r["shame"], r["pid"])),
        "roast_target": target, "commissioner_note": note or "",
        "data": {"M": True, "R": wk.lu is not None, "P": any(g.get("ap_proj") for g in wk.games),
                 "T": bool(lg.roster_extra(wk.season, "transactions")), "D": bool(lg.roster_extra(wk.season, "draft"))},
    }
    out = polish(out)
    checks = [(w_, an_fix(t_), p_) for w_, t_, p_ in checks]
    out["facts_check"] = facts_check(checks, names)
    out["_league_facts"] = wk.league_facts + [{"type": "check", "where": w, "numbers": [x for x in p if x is not None]} for w, _, p in checks]
    return out


def plate_watch(wk, odds_week=None):
    """The bottom 3-4 teams by the odds of finishing last (the Plate), from 4 weeks before the end of the
    regular season (or earlier once someone's odds reach 50%) until it is decided. None otherwise."""
    sv, lg = wk.sv, wk.lg
    w = wk.week if odds_week is None else odds_week
    if wk.season < lg.plate_rules()[0] or w > sv.reg_weeks or sv.reg_final(w):
        return None, []
    now = sv.odds_at(w)
    if not now:
        return None, []
    flags = sv.plate_flags(w)
    if any(c for c, _ in flags.values()):
        return None, []  # decided on records
    if not (w >= sv.reg_weeks - 4 or max(o["last"] for o in now.values()) >= 0.5):
        return None, []
    st = sv.standings(w)
    wp = {p: st[p]["record"]["w"] + st[p]["record"]["t"] / 2 for p in sv.pids}
    order = sorted(now, key=lambda p: (-now[p]["last"], wp[p], st[p]["pf"]))
    bottom = [p for p in order if now[p]["last"] > 0][:4] or order[:3]
    if len(bottom) < 3:
        bottom = order[:3]
    lowest = min(wp.values())
    teams, nums, bits = [], [], []
    for p in bottom:
        gb = wp[p] - lowest
        teams.append({"pid": p, "odds": S.r3(now[p]["last"]), "record": dict(st[p]["record"]), "games_back": gb,
                      "pf": S.r2(st[p]["pf"])})
        ps, pv = pct_str(now[p]["last"]) if 0 < now[p]["last"] < 1 else (f"{int(round(now[p]['last'] * 100))}%", int(round(now[p]["last"] * 100)))
        bits.append(f"{wk.name(p)} {rec_str(st[p]['record'])} ({ps})")
        nums += rec_nums(st[p]["record"]) + [now[p]["last"], pv, gb]
    left = sv.reg_weeks - w
    pname = lg.plate_name()
    text = f"{pname} watch: " + ", ".join(bits) + f". {left} week{'s' if left != 1 else ''} left in the regular season."
    nums += [left]
    holder = lg.plate_as_of(wk.season, w)
    if holder["holder"] and not holder["decided"]:
        text += f" {wk.name(holder['holder'])} has had it since the end of {holder['holder_season']}."
        nums.append(holder["holder_season"])
    return {"teams": teams, "text": text, "as_of_week": w}, nums


def plate_ceremony(wk):
    """40-80 words in the final regular-season week, once it is final: the Plate changes hands."""
    sv, lg = wk.sv, wk.lg
    if wk.week != sv.reg_weeks or not sv.reg_final(wk.week):
        return None, []
    loser = sv.plate_loser()
    if not loser:
        return None, []
    prev = lg.season(wk.season - 1).plate_loser() if (wk.season - 1) in lg.season_info else None
    st = sv.standings(sv.reg_weeks)
    order = sv.seed_order(sv.reg_weeks)
    above = [p for p in order if p != loser][-1]
    wp = lambda p: st[p]["record"]["w"] + st[p]["record"]["t"] / 2
    gap, pgap = wp(above) - wp(loser), st[above]["pf"] - st[loser]["pf"]
    L, A, rec = wk.name(loser), wk.name(above), rec_str(st[loser]["record"])
    pname = lg.plate_name()
    pm = S.plate_mid(pname)
    nums = rec_nums(st[loser]["record"]) + [abs(gap), abs(pgap), wk.season]
    if gap == 0:
        margin = f"{A} finished level at {rec_str(st[above]['record'])} and escaped on points for, {pts(abs(pgap))} of them."
        nums += rec_nums(st[above]["record"])
    else:
        margin = f"{A} finished {gap:g} game{'s' if gap != 1 else ''} clear in next-to-last."
    slogan = f'the cover that reads "{PLATE_SLOGAN}"'
    v = wk.voice
    if prev is None:
        text = v.pick("ceremony-first", [
            f"{L} finishes the {wk.season} regular season {rec}, last in the league, and becomes the first manager ever to get {pm}: "
            f"{slogan} goes on {L}'s car for a year. {margin} History has a way of remembering firsts.",
            f"The first {pm} in league history belongs to {L}, who finishes the regular season {rec}. {slogan[0].upper() + slogan[1:]} "
            f"stays on {L}'s car until next year's loser takes it. {margin}"], "ceremony")
    elif prev == loser:
        n = 1
        y = wk.season - 1
        while (y - 1) in lg.season_info and lg.season(y - 1).plate_loser() == loser:
            n += 1
            y -= 1
        nums.append(n + 1)
        text = v.pick("ceremony-repeat", [
            f"{L} finishes last again, {rec} this time, so {pm} doesn't move: {slogan} stays on the same bumper for a "
            f"year {n + 1} in a row. Nobody has to ship it anywhere. {margin} The screwdriver can stay in the drawer.",
            f"Same car, same cover. {L} finishes the regular season {rec} and keeps {pm} for year {n + 1} in a row. {margin} "
            f"At this point {slogan} is part of the paint job."], "ceremony")
    else:
        P = wk.name(prev)
        text = v.pick("ceremony", [
            f"It's official: {L} finishes the regular season {rec}, last in the league, and {pm} changes hands. {P} can finally "
            f"unscrew {slogan} and ship it over; it stays on {L}'s car until next year's regular season ends. {margin}",
            f"Hand-off time. {P} is free, and {L}, last at {rec}, gets {pm}: {slogan} goes on the car for a year. {margin} "
            f"The league will be checking bumpers."], "ceremony")
    while wc(text) > 80 and ". " in text:
        text = text.rsplit(". ", 1)[0] + "."
    return {"pid": loser, "from": prev, "text": text, "season": wk.season, "repeat": prev == loser,
            "first": prev is None, "name": pname}, nums


def playoff_picture(wk):
    sv = wk.sv
    nums = []
    if wk.week > sv.reg_weeks or (sv.finished and wk.week >= sv.reg_weeks):
        teams = sv.playoff_teams_actual() or {p for p, s in sv.seeds_final().items() if s <= sv.spots}
        alive = teams - {(g["a"] if g["ap"] < g["bp"] else g["b"]) for g in sv.games if g["type"] == "playoffs" and g["week"] <= wk.week}
        text = (f"Still alive: {', '.join(wk.name(p) for p in sorted(alive, key=wk.name))}." if alive and wk.week > sv.reg_weeks
                else f"The field is set: {', '.join(wk.name(p) for p in sorted(teams, key=wk.name))}.")
        return {"clinched": sorted(teams), "eliminated": sorted(set(sv.pids) - teams), "bubble": [], "swings": [], "text": text,
                "alive": sorted(alive)}, nums
    now = sv.odds_at(wk.week) or {}
    prev = sv.odds_at(wk.prev_weeks[-1]) if wk.prev_weeks else None
    clinched = sorted(p for p, o in now.items() if o["clinched"])
    elim = sorted(p for p, o in now.items() if o["eliminated"])
    bubble = sorted((p for p, o in now.items() if not o["clinched"] and not o["eliminated"] and 0.15 <= o["playoff"] <= 0.85),
                    key=lambda p: -now[p]["playoff"])
    swings = []
    if prev:
        for p, o in now.items():
            if p in prev and abs(o["playoff"] - prev[p]["playoff"]) >= 0.15:
                swings.append({"pid": p, "from": S.r3(prev[p]["playoff"]), "to": S.r3(o["playoff"])})
        swings.sort(key=lambda s: -abs(s["to"] - s["from"]))
    parts = []
    if clinched:
        parts.append("Clinched: " + ", ".join(wk.name(p) for p in clinched) + ".")
    if elim:
        parts.append("Eliminated: " + ", ".join(wk.name(p) for p in elim) + ".")
    if bubble:
        bits = []
        for p in bubble[:4]:
            s_, v_ = pct_str(now[p]["playoff"])
            bits.append(f"{wk.name(p)} ({s_})")
            nums += [now[p]["playoff"], v_]
        parts.append("On the bubble: " + ", ".join(bits) + ".")
    if swings:
        s = swings[0]
        a_, av = pct_str(s["from"])
        b_, bv = pct_str(s["to"])
        parts.append(f"Biggest swing: {wk.name(s['pid'])}, {a_} to {b_}.")
        nums += [s["from"], s["to"], av, bv]
    if not parts:
        parts.append("Too early for clinches; everyone is still alive.")
    spots = sv.spots
    parts.append(f"{spots} teams make the playoffs" + (f", and the top {sv.byes} get byes." if sv.byes else "."))
    nums += [spots, sv.byes]
    return {"clinched": clinched, "eliminated": elim, "bubble": bubble, "swings": swings[:5], "text": " ".join(parts)}, nums


def records_watch(wk, recs):
    lg = wk.lg
    out = []
    scores = recs["scores"]
    for pid, s in wk.score.items():
        if scores and len(scores) >= 20:
            r = 1 + sum(1 for v in scores if v > s)
            if r <= 5:
                out.append({"pid": pid, "text": f"{wk.name(pid)}'s {pts(s)} is the {S.ordinal(r)}-highest score in league history.",
                            "_nums": [s, r]})
            lo = 1 + sum(1 for v in scores if v < s)
            if lo <= 3:
                out.append({"pid": pid, "text": f"{wk.name(pid)}'s {pts(s)} is the {S.ordinal(lo)}-lowest score in league history.",
                            "_nums": [s, lo]})
    active = wk.sv.pids
    for pid in active:
        w = lg.career_record(pid, (wk.season, wk.week))["w"]
        nxt = (w // 25 + 1) * 25
        if w >= 40 and 0 < nxt - w <= 3:
            out.append({"pid": pid, "text": f"{wk.name(pid)} is {nxt - w} win{'s' if nxt - w != 1 else ''} from {nxt} career wins.",
                        "_nums": [nxt - w, nxt, w]})
        pf = sum(S.side(g, pid)[0] for g in lg.career_games(pid, (wk.season, wk.week)))
        mark = (int(pf) // 5000 + 1) * 5000
        if pf >= 5000 and mark - pf <= 300:
            out.append({"pid": pid, "text": f"{wk.name(pid)} needs {pts(mark - pf)} points to reach {mark:,} career points.",
                        "_nums": [mark - pf, mark, pf]})
    out = [r for r in out if not wk.banned_hit([r["pid"]], r["text"])]
    return out[:6]


def rivalry_notes(wk):
    sv = wk.sv
    nxt = sorted({(g["a"], g["b"], g["week"]) for g in sv.games + sv.upcoming if g["week"] == wk.week + 1})
    out = []
    for a, b, w in nxt:
        hh = wk.lg.h2h(a, b, (wk.season, wk.week))
        r = hh["record"]
        n = sum(r.values())
        A, B = wk.name(a), wk.name(b)
        nums = rec_nums(r) + [w]
        if n == 0:
            text = f"{A} and {B} meet for the first time in Week {w}."
        else:
            lead = (f"{A} leads {B} {rec_str(r)}" if r["w"] > r["l"] else
                    f"{B} leads {A} {r['l']}-{r['w']}" + (f"-{r['t']}" if r["t"] else "") if r["l"] > r["w"] else
                    f"{A} and {B} are even at {rec_str(r)}")
            text = lead + " all-time"
            st = hh["streak"]
            if st and st[0] in "WL" and int(st[1:]) >= 2:
                k = int(st[1:])
                text += f", and {A if st[0] == 'W' else B} has won {k} straight"
                nums.append(k)
            last = hh["games"][-1]
            me, _, op, _, _ = S.side(last, a)
            win = A if me > op else B if op > me else None
            text += f". Last meeting: {last['season']} week {last['week']}" + (f", {win} by {margin_str(abs(me - op))}." if win else ", a tie.")
            nums += [last["season"], last["week"], abs(me - op)]
        if not wk.banned_hit([a, b], text):
            out.append({"a": a, "b": b, "week": w, "text": text, "_nums": nums})
    return out


def on_this_day(wk):
    lg = wk.lg
    past = [g for g in lg.games if g["week"] == wk.week and g["season"] < wk.season]
    if not past:
        return None
    best = None
    for g in past:
        avg = lg.week_avg(g["season"], g["week"]) or 1
        for pid in (g["a"], g["b"]):
            me, opp, op, _, _ = S.side(g, pid)
            score = max(me / avg, 1 + (me - op) / avg if me > op else 0)
            if best is None or score > best[0]:
                best = (score, g, pid, me, opp, op)
    _, g, pid, me, opp, op = best
    allsc = sorted([x["ap"] for x in lg.games] + [x["bp"] for x in lg.games], reverse=True)
    rank = 1 + sum(1 for v in allsc if v > me)
    text = f"Week {wk.week}, {g['season']}: {wk.name(pid)} put up {pts(me)} against {wk.name(opp)}"
    nums = [wk.week, g["season"], me, op, abs(me - op), rank]
    if me > op:
        text += f" and won by {margin_str(me - op)}"
    text += "."
    if rank <= 10:
        text += f" It still ranks {S.ordinal(rank)} on the all-time scoring list."
    if wk.banned_hit([pid, opp], text):
        return None
    return {"season": g["season"], "week": wk.week, "pid": pid, "text": text, "_nums": nums}


def transactions_note(wk, mf):
    if not wk.lu:
        return []
    out = []
    for pid in wk.score:
        for f in mf[pid]["list"]:
            if f.type == "waiver":
                d = f.data
                out.append({"pid": pid, "text": f"{wk.name(pid)}'s Week {d['fw']} {d['how']}, {d['wp']}, scored {d['wpp']} as a starter.",
                            "_nums": f.numbers, "_pts": f.numbers[0]})
    out.sort(key=lambda r: -r.pop("_pts"))
    return out[:4]


def _preview(lg, wk):
    """A week with no final games yet (the current week in progress, or one still to come)."""
    sv = wk.sv
    games = [g for g in sv.upcoming if g["week"] == wk.week]
    sb, mans, checks = [], [], []
    names = wk.entity_names()
    for g in games:
        tags = ["GOTW"] if g.get("gotw") else []
        sb.append({"a": g["a"], "b": g["b"], "ap": S.r2(g["ap"]), "bp": S.r2(g["bp"]), "margin": S.r2(abs(g["ap"] - g["bp"])),
                   "type": g["type"], "tags": tags, "at": g.get("at"), "bt": g.get("bt"), "ap_proj": g.get("ap_proj"),
                   "bp_proj": g.get("bp_proj"), "a_wp": g.get("a_wp"), "b_wp": g.get("b_wp"), "live": True})
        for pid in (g["a"], g["b"]):
            me, opp, op, _, _ = S.side(g, pid)
            proj = g.get("ap_proj") if g["a"] == pid else g.get("bp_proj")
            oproj = g.get("bp_proj") if g["a"] == pid else g.get("ap_proj")
            wp = g.get("a_wp") if g["a"] == pid else g.get("b_wp")
            hh = lg.h2h(pid, opp, (wk.season, wk.week))
            rec = sv.standings(wk.week)[pid]["record"]
            nums = rec_nums(hh["record"]) + rec_nums(rec) + [wk.week]
            parts = [f"Week {wk.week}: {wk.name(pid)} ({wk.team(pid)}) faces {wk.name(opp)} ({wk.team(opp)})."]
            if proj and oproj:
                parts.append(f"Yahoo projects {pts(proj)} to {pts(oproj)}.")
                nums += [proj, oproj]
            if wp is not None and 0 < wp < 1:
                s_, v_ = pct_str(wp)
                parts.append(f"The pregame win probability is {s_}.")
                nums += [wp, v_]
            parts.append(f"{wk.name(pid)} is {rec_str(rec)} on the season and {rec_str(hh['record'])} all-time in this matchup.")
            o = sv.odds_at(max(sv.reg_final_weeks)) if sv.reg_final_weeks else None
            if o and pid in o and not o[pid]["clinched"] and not o[pid]["eliminated"]:
                s_, v_ = pct_str(o[pid]["playoff"])
                parts.append(f"Playoff odds going in: {s_}.")
                nums += [o[pid]["playoff"], v_]
            if me or op:
                parts.append(f"Live score so far: {pts(me)} to {pts(op)}.")
                nums += [me, op]
            parts.append("The final word comes when the week is done.")
            text = " ".join(parts)
            checks.append((f"managers[{pid}].paragraph", text, nums))
            mans.append({"pid": pid, "team": wk.team(pid), "name": wk.name(pid), "result": None, "score": S.r2(me), "opp": opp,
                         "opp_score": S.r2(op), "paragraph": text, "words": wc(text), "facts": []})
    pwatch, pw_nums = (None, [])
    if sv.reg_final_weeks:
        pwatch, pw_nums = plate_watch(wk, max(sv.reg_final_weeks))
        if pwatch:
            checks.append(("plate_watch.text", pwatch["text"], pw_nums))
    head = f"Week {wk.week} Preview: The Games Are Still Being Played"
    flagged = [g for g in games if g.get("gotw")]
    series = {}
    if flagged:
        r = lg.h2h(flagged[0]["a"], flagged[0]["b"], (wk.season, wk.week))["record"]
        series = {"a_wins": r["w"], "b_wins": r["l"], "ties": r["t"]}
    out = {"season": wk.season, "week": wk.week, "final": False, "has_rosters": False, "tone": wk.tone,
           "headline": head, "lede": f"Week {wk.week} isn't final yet. Here's where every matchup stands.",
           "scoreboard": sb, "gotw": ({"a": flagged[0]["a"], "b": flagged[0]["b"], "ap": S.r2(flagged[0]["ap"]),
                                       "bp": S.r2(flagged[0]["bp"]), "text": "", "series": series} if flagged else None),
           "awards": [], "power": [], "playoff_picture": {"clinched": [], "eliminated": [], "bubble": [], "swings": [], "text": ""},
           "records_watch": [], "rivalry_notes": [], "on_this_day": None, "transactions": [], "managers": mans,
           "award_tally": [], "roast_target": None, "commissioner_note": "", "data": {"M": True},
           "plate_watch": pwatch, "plate_ceremony": None, "plate": lg.plate_as_of(wk.season, wk.week),
           "purse": lg.purse(wk.season)}
    checks.append(("headline", head, [wk.week]))
    checks.append(("lede", out["lede"], [wk.week]))
    out = polish(out)
    out["facts_check"] = facts_check(checks, names)
    out["_league_facts"] = []
    return out


def public(weekly):
    """The /api/weekly answer: everything except the internal facts list."""
    return {k: v for k, v in weekly.items() if not k.startswith("_")}


# --------------------------------------------------------------------------- Markdown export

def to_markdown(w, lg):
    name = lg.name
    lines = [f"# {w['headline']}", "", f"*The Legacy Ledger, {w['season']} Week {w['week']}*", "", w["lede"], ""]
    if w.get("commissioner_note"):
        lines += ["> **From the commissioner:** " + w["commissioner_note"], ""]
    if w.get("gotw") and w["gotw"].get("text"):
        g = w["gotw"]
        lines += [f"## Game of the Week: {name(g['a'])} {g['ap']:.2f}, {name(g['b'])} {g['bp']:.2f}", "", g["text"], ""]
    if w["awards"]:
        lines += ["## Awards", ""]
        for a in w["awards"]:
            lines.append(f"- **{a['name']}:** {name(a['pid'])} ({a['value']}). {a['context']}")
        lines.append("")
    lines += ["## Scoreboard", "", "| Winner | Score | Loser | Score | Tags |", "|---|---|---|---|---|"]
    for g in w["scoreboard"]:
        a, b, ap, bp = (g["a"], g["b"], g["ap"], g["bp"]) if (g["ap"] or 0) >= (g["bp"] or 0) else (g["b"], g["a"], g["bp"], g["ap"])
        lines.append(f"| {name(a)} | {ap:.2f} | {name(b)} | {bp:.2f} | {' '.join(g['tags'])} |")
    lines.append("")
    if w["managers"]:
        lines += ["## Around the league", ""]
        for m in w["managers"]:
            lines += [f"**{m['name']} ({m['team']})**, {m['result'] or 'in progress'} {m['score']:.2f}-{m['opp_score']:.2f} vs. {name(m['opp'])}. "
                      + m["paragraph"], ""]
    if w["power"]:
        lines += ["## Power rankings", ""]
        for p in w["power"]:
            mv = "" if not p["prev_rank"] else (f" (up {p['prev_rank'] - p['rank']})" if p["prev_rank"] > p["rank"] else
                                                f" (down {p['rank'] - p['prev_rank']})" if p["prev_rank"] < p["rank"] else " (=)")
            lines.append(f"{p['rank']}. **{name(p['pid'])}**{mv}: {p['blurb']}")
        lines.append("")
    if w["playoff_picture"].get("text"):
        lines += ["## Playoff picture", "", w["playoff_picture"]["text"], ""]
    for title, key in (("Records watch", "records_watch"), ("Rivalry notes", "rivalry_notes"), ("Transactions", "transactions")):
        if w.get(key):
            lines += [f"## {title}", ""] + [f"- {r['text']}" for r in w[key]] + [""]
    if w.get("plate_ceremony"):
        lines += [f"## {w['plate_ceremony'].get('name', 'The Plate')}", "", w["plate_ceremony"]["text"], ""]
    if w.get("plate_watch"):
        lines += [f"## {(w.get('plate') or {}).get('name', 'The Plate')} watch", "", w["plate_watch"]["text"], ""]
    if w.get("on_this_day"):
        lines += ["## On this day", "", w["on_this_day"]["text"], ""]
    return "\n".join(lines).rstrip() + "\n"
