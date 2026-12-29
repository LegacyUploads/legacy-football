"""
yff_weekly.py - The Weekly: a recap of one week, written from facts.

How it works (docs/RESEARCH.md 3.2-3.9):
1. Compute facts per week and per manager (each fact has a type, an interest weight and the numbers it
   rests on). Matchup scores (M) always; rosters (R), transactions (T), projections (P) and the draft (D)
   add facts only when that data exists for the week.
2. Pick the facts by weight, then place them in narrative order: the result, why it happened, what it
   means, a "but" or a silver lining, and the next game. Every fact is a self-contained sentence, so
   dropping or moving one never strands another.
3. Write them with templates: several phrasings per fact type and tone, the margin verb ladder, and a
   generator seeded by (season, week, tone, manager), so a re-run gives the same words. A phrasebook makes
   sure no phrasing appears twice in one recap (paragraphs, Game of the Week, lede, power blurbs, awards).
4. Check: every number in every generated sentence must trace back to the facts (facts_check). Numbers are
   shown by one rule (half-up rounding, 2 decimals for real scores, 1 for averages and projections) and anything derived
   (a margin, a gap) is computed from the rounded numbers shown next to it.

Tone rules: roast results and decisions, never people; every jab carries a number; winners get a "but",
losers a silver lining; the week's main roast target rotates (never the same manager two weeks running) but
superlatives always go to whoever earned them; a manager's dont_mention list in the lore file keeps those
words out of anything written about him.

Standard library only.
"""

import datetime
import json
import os
import random
import re
from collections import defaultdict
from decimal import Decimal

import yff_stats as S
import types

import yff_brutal as B
import yff_news
import yff_harsh as H
import yff_trash as T
from yff_lore import nfl_team as yff_lore_nfl
from yff_stats import dgap, num, odds_pct, pair_dec, q, signed

TONES = ("broadcast", "hype", "analyst", "brutal", "roast", "friendly")
DEFAULT_TONE = "brutal"  # "Brutal" in the app; "roast" is "Trash talk" (semi-mean and harsh), "friendly" "Light trash talk"
HARSH = ("brutal", "roast")  # the two mean voices: a third joke each, more words (brutal gets a fourth)
_KIT_NAMES = ("JABS", "ROAST_BUT", "ROAST_LINING", "AWARD_ROAST", "HEAD_ROAST", "HEAD_SECOND_ROAST", "CEREMONY_ROAST",
              "BIT_CONNECTORS", "FAV_GOOD", "FAV_BAD", "BELT_CEREMONY")
# The trash-talk voices: "friendly" is yff_trash; "roast" is yff_trash with yff_harsh's lines on top; "brutal" is
# "roast" with yff_brutal's lines on top.
KITS = {"friendly": types.SimpleNamespace(**{k: getattr(T, k) for k in _KIT_NAMES}),
        "roast": types.SimpleNamespace(**{k: getattr(H, k, getattr(T, k)) for k in _KIT_NAMES})}
KITS["brutal"] = types.SimpleNamespace(**B.kit(KITS["roast"]))
FACT_CAP = 4                # no optional fact type in more than this many paragraphs a week
MIN_WORDS, MAX_WORDS = 60, 110
MAX_WORDS_ROAST = 130       # the harsh voice gets room for a third joke
MAX_WORDS_BRUTAL = 150      # and the brutal one for a fourth

WEIGHTS = {"record": 100, "playoff": 95, "plate_clinched": 90, "plate_escape": 85, "optimal": 80, "allplay": 70,
           "odds": 60, "plate_odds": 60, "belt": 55, "purse": 55, "upset": 52, "streak": 50, "h2h": 45, "dud": 40,
           "waiver": 35, "power": 33, "projection": 30, "luck": 28, "standing": 26, "draft": 25, "outlook": 24,
           "margin": 22, "plate_holder": 20, "trend": 18, "median": 16, "opp": 15, "elo": 15, "projected": 14,
           "career": 13, "season_rank": 12, "pregame": 12, "league": 11, "fav": 34, "injury": 58}

# Narrative order: result, why (players, lineup), what it means for the result itself, how the score stacks up,
# what it means for the season, then the "but" / silver lining and the next game.
SLOT = {"result": 0, "why": 10, "injury": 11, "dud": 12, "optimal": 13, "waiver": 14, "draft": 15, "fav": 16,
        "streak": 20, "record": 21, "playoff": 22, "belt": 23, "upset": 24, "pregame": 25,
        "allplay": 30, "opp": 31, "margin": 32, "median": 33, "league": 34, "projection": 35, "projected": 36,
        "season_rank": 37, "trend": 38, "h2h": 39,
        "standing": 40, "odds": 41, "outlook": 42, "plate_clinched": 43, "plate_escape": 44, "plate_odds": 45,
        "plate_holder": 46, "purse": 47, "power": 48, "luck": 49, "career": 50, "elo": 51,
        "season": 60, "closer": 70, "contrast": 80, "forward": 90}

NUMWORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}


# --------------------------------------------------------------------------- small helpers

def pts(x, d=1):
    return num(x, d)


def fl(x):
    """A display Decimal as a float for the facts list."""
    return float(x)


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


def margin_band(m):
    return "close" if m < 3 else "tight" if m < 10 else "solid" if m < 25 else "big" if m < 50 else "huge"


def money(x):
    """$700, $1,200 or $12.50."""
    v = q(x, 2)
    return f"${v:,.0f}" if v == v.to_integral_value() else f"${v:,.2f}"


def and_join(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else " and ".join(xs) if len(xs) == 2 else ", ".join(xs[:-1]) + ", and " + xs[-1]


def posf(pos):
    """'RB,WR' -> 'RB/WR' for prose."""
    return "/".join(x.strip() for x in str(pos or "").split(",") if x.strip())


def wc(text):
    return len(text.split())


def cap1(text):
    return text[:1].upper() + text[1:] if text else text


def odds_bits(p, yes=False, no=False):
    """('54%', 54, '−117' or '') with the UI's rules; American odds derived from the shown percent."""
    t, v, show = odds_pct(p, yes, no)
    return t, v, (S.american_pct(v) if show else "")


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


def _fmt(template, **kw):
    try:
        return template.format(**kw).replace(" ()", "")
    except (KeyError, IndexError, ValueError):
        return ""


# --------------------------------------------------------------------------- phrasing

class Voice:
    """Picks template variants: seeded by (season, week, tone, family, key), and only phrasings that the
    recap hasn't used yet (the phrasebook compares sentences with names and numbers blanked out)."""

    def __init__(self, season, week, tone, book):
        self.base = f"{season}-{week}-{tone}"
        self.tone = tone
        self.book = book

    def options(self, options):
        if isinstance(options, dict):
            if self.tone == "friendly":  # light trash talk: its own lines where a table has them, else the trash-talk ones
                return options.get("friendly") or options.get("roast") or options.get("broadcast") or []
            if self.tone == "brutal":    # brutal: its own lines where a table has them, else the harsh ones
                return options.get("brutal") or options.get("roast") or options.get("broadcast") or []
            return options.get(self.tone) or options.get("broadcast") or []
        return list(options or [])

    def fallback(self, options):
        """Other tones' phrasings, for when this tone's are used up: the plain ones first."""
        if not isinstance(options, dict) or self.tone in KITS:
            return []
        own = self.options(options)
        out = []
        for t in ("broadcast", "analyst"):
            if t != self.tone or not options.get(self.tone):
                out += [x for x in options.get(t, []) if x not in own and x not in out]
        return out

    def pick(self, family, options, key="", render=None):
        """The first unused rendering, in a seeded order (this tone's phrasings first); None when every
        variant is used up."""
        rng = random.Random(f"{self.base}-{family}-{key}")
        for opts in (self.options(options), self.fallback(options)):
            order = list(range(len(opts)))
            rng.shuffle(order)
            for i in order:
                text = render(opts[i]) if render else opts[i]
                if text and self.book.claim(an_fix(text)):
                    return text
        return None

    def release(self, text):
        """Give a phrasing back (its fact was dropped)."""
        for x in S.split_sentences(an_fix(text or "")):
            self.book.used.discard(S.mask(x, self.book.names))


# Every template below is a self-contained sentence (or a unit composed together), so the composer can
# drop or reorder facts freely. Score pairs always put the winner's score first.

LEAD_W = {
    "broadcast": ["{n} ({t}) {v} {o} {s}-{os}.",
                  "{n}'s {t} {v} {o} by {m}, {s} to {os}.",
                  "The final read {s}-{os} as {n} ({t}) {v} {o}.",
                  "{n} ({t}) {v} {o}'s {ot} {s}-{os}.",
                  "Final: {t} {s}, {ot} {os}. {n} {v} {o} by {m}.",
                  "{n} ({t}) came away with a {s}-{os} win over {o}.",
                  "{n} ({t}) {v} {o}, and the {m}-point margin tells the story: {s}-{os}.",
                  "On the scoreboard, {n} ({t}) {v} {o} {s}-{os}."],
    "hype": ["{n} ({t}) {v} {o} {s}-{os}!",
             "Big week for {t}: {n} {v} {o} by {m}, {s}-{os}!",
             "{n} came to play! {t} {v} {o} {s}-{os}.",
             "Put it on the board: {n} ({t}) {v} {o}, {s}-{os}!",
             "W for {n} ({t}), who {v} {o} with {s} points!",
             "What a showing from {t}! {n} {v} {o}, {s}-{os}.",
             "{n} ({t}) brought the heat and {v} {o} {s}-{os}!",
             "Victory for {t}: {n} {v} {o} {s}-{os}!"],
    "analyst": ["{n} ({t}) beat {o} {s}-{os}, a margin of {m}.",
                "{t} {s}, {ot} {os}: {n} {v} {o} by {m} points.",
                "Result: {n} ({t}) over {o}, {s}-{os} (+{m}).",
                "{n} ({t}) won by {m} against {o}, {s} to {os}.",
                "{n} ({t}) {v} {o}; the final was {s}-{os}.",
                "The matchup went to {n} ({t}), {s}-{os} over {o}.",
                "{n} ({t}) finished {m} ahead of {o}, {s} to {os}.",
                "Outcome: {n} ({t}) {s}, {o} {os}."],
    "roast": ["{n} ({t}) {v} {o} {s}-{os}.",
              "{n}'s {t} {v} {o} {s}-{os}.",
              "{n} ({t}) got past {o} by {m}, {s}-{os}.",
              "{n} ({t}) {v} {o} by {m}, {s}-{os}.",
              "Scoreboard: {n} ({t}) {s}, {o} {os}.",
              "{n} ({t}) {v} {o} {s}-{os}, and nobody was surprised.",
              "{n} ({t}) {v} {o}, {s}-{os}, and would like everyone to know it.",
              "Credit where due: {n} ({t}) {v} {o} {s}-{os}."],
}
LEAD_L = {
    "broadcast": ["{n} ({t}) {v} {o}, {os}-{s}.",
                  "A {m}-point loss for {n} ({t}), who {v} {o} {os}-{s}.",
                  "{n}'s {t} {v} {o}'s {ot}, {os}-{s}.",
                  "{o} beat {n} ({t}) {os}-{s}.",
                  "{n} ({t}) came up {m} short against {o}, {os}-{s}.",
                  "The final read {os}-{s} as {n} ({t}) {v} {o}.",
                  "{o} ({ot}) took this one from {n} ({t}), {os}-{s}.",
                  "{n} ({t}) {v} {o} by {m}, {os}-{s}."],
    "hype": ["Tough one for {n}: {t} {v} {o}, {os}-{s}.",
             "{n} ({t}) {v} {o} {os}-{s}. Happens to the best of them.",
             "Not {n}'s week: {t} {v} {o}, {os}-{s}.",
             "{n} ({t}) fought, but {o} took it {os}-{s}.",
             "{o} got the better of {n} ({t}) this time, {os}-{s}.",
             "Close but no cigar for {t}: {n} {v} {o} {os}-{s}.",
             "{n} ({t}) {v} {o}, {os}-{s}, but the fight's not over.",
             "A {m}-point setback for {n} ({t}) against {o}, {os}-{s}."],
    "analyst": ["{n} ({t}) lost to {o} {os}-{s}, a {m}-point margin.",
                "{ot} {os}, {t} {s}: a {m}-point loss for {n}.",
                "Result: {o} over {n} ({t}), {os}-{s} (−{m}).",
                "{n} ({t}) finished {m} behind {o}, {os} to {s}.",
                "{n} ({t}) {v} {o}; the final was {os}-{s}.",
                "The matchup went to {o}, {os}-{s} over {n} ({t}).",
                "Outcome: {o} {os}, {n} ({t}) {s}.",
                "{n} ({t}) dropped the game to {o} by {m}, {os}-{s}."],
    "roast": ["{n} ({t}) {v} {o}, {os}-{s}, and the box score is not kind.",
              "{n} ({t}) brought {s} points to a {os}-point fight with {o}.",
              "{n} ({t}) {v} {o} by {m}, {os}-{s}.",
              "{n}'s {t} {v} {o} {os}-{s}.",
              "{o} {os}, {n} ({t}) {s}. Do the math.",
              "{n} ({t}) {v} {o}, {os}-{s}, and the replay won't help.",
              "Scoreboard: {o} {os}, {n} ({t}) {s}.",
              "{o} ({ot}) sent {n} ({t}) home with a {m}-point loss, {os}-{s}."],
}
LEAD_PO_W = {"broadcast": ["{n} ({t}) {v} {o} {s}-{os} in the {label}.", "In the {label}, {n} ({t}) {v} {o} {s}-{os}.",
                           "{n} ({t}) won the {label}, {s}-{os} over {o}.", "The {label} went to {n} ({t}), {s}-{os} over {o}.",
                           "{n} ({t}) {v} {o} by {m} in the {label}, {s}-{os}.", "{n} ({t}) took the {label} from {o}, {s}-{os}."],
             "hype": ["{n} ({t}) {v} {o} {s}-{os} in the {label}!", "{label_cap} glory: {n} ({t}) {v} {o}, {s}-{os}!",
                      "{n} ({t}) took the {label}, {s}-{os}!", "Huge {label} win for {n} ({t}): {s}-{os} over {o}!",
                      "{n} ({t}) owned the {label}, {s}-{os}!", "The {label} belongs to {n} ({t}): {s}-{os} over {o}!"],
             "analyst": ["{label_cap}: {n} ({t}) beat {o} {s}-{os}, a margin of {m}.", "{n} ({t}) won the {label} by {m}, {s}-{os}.",
                         "{label_cap} result: {n} ({t}) {s}, {o} {os}.", "{n} ({t}) took the {label} from {o}, {s}-{os}.",
                         "In the {label}, {n} ({t}) finished {m} ahead of {o}, {s}-{os}.", "{label_cap} outcome: {n} ({t}) over {o}, {s}-{os}."],
             "roast": ["{n} ({t}) {v} {o} {s}-{os} in the {label}.", "In the {label}, {n} ({t}) {v} {o} by {m}.",
                       "{o} ran into {n} ({t}) in the {label} and lost {s}-{os}.", "{n} ({t}) won the {label}, {s}-{os}, and won't let it go.",
                       "The {label} went to {n} ({t}), {s}-{os}.", "{label_cap} scoreboard: {n} ({t}) {s}, {o} {os}."]}
LEAD_PO_L = {"broadcast": ["{n} ({t}) {v} {o} {os}-{s} in the {label}.", "In the {label}, {o} beat {n} ({t}) {os}-{s}.",
                           "{n} ({t}) lost the {label} to {o}, {os}-{s}.", "The {label} went to {o}, {os}-{s} over {n} ({t}).",
                           "{n} ({t}) came up {m} short in the {label}, {os}-{s}.", "{o} took the {label} from {n} ({t}), {os}-{s}."],
             "hype": ["{n} ({t}) {v} {o} {os}-{s} in the {label}. What a run, though.", "{n} ({t}) fell in the {label}, {os}-{s}.",
                      "Heartbreak in the {label}: {o} {os}, {n} ({t}) {s}.", "{n} ({t}) gave the {label} everything and lost {os}-{s}.",
                      "The {label} slipped away from {n} ({t}), {os}-{s}.", "{o} edged out {n} ({t}) in the {label}, {os}-{s}."],
             "analyst": ["{label_cap}: {n} ({t}) lost to {o} {os}-{s}, a {m}-point margin.", "{n} ({t}) lost the {label} by {m}, {os}-{s}.",
                         "{label_cap} result: {o} {os}, {n} ({t}) {s}.", "{n} ({t}) finished {m} behind {o} in the {label}, {os}-{s}.",
                         "In the {label}, {o} beat {n} ({t}) {os}-{s}.", "{label_cap} outcome: {o} over {n} ({t}), {os}-{s}."],
             "roast": ["{n} ({t}) {v} {o} {os}-{s} in the {label}.", "In the {label}, {n} ({t}) {v} {o} by {m}.",
                       "{n} ({t}) lost the {label}, {os}-{s}, and the season with it.", "The {label} went to {o}, {os}-{s}. {n} ({t}) watched.",
                       "{label_cap} scoreboard: {o} {os}, {n} ({t}) {s}.", "{o} sent {n} ({t}) packing in the {label}, {os}-{s}."]}
LEAD_T = {"broadcast": ["{n} ({t}) and {o} tied at {s}. Nobody blinked.", "A tie: {n} ({t}) {s}, {o} {os}."],
          "hype": ["Dead even! {n} ({t}) and {o} both finished at {s}.", "Neither side blinked: {n} ({t}) and {o} tied at {s}."],
          "analyst": ["{n} ({t}) and {o} tied, {s}-{os}.", "The matchup between {n} ({t}) and {o} ended level at {s}."],
          "roast": ["{n} ({t}) and {o} tied at {s}, so neither of them gets to brag.", "A tie at {s}: {n} ({t}) and {o} split the difference."]}
# hype and roast add a short kicker after the result, matched to the margin (optional, never repeated)
KICK_W = {
    "hype": {"close": ["What a finish!", "Clutch!", "Heart rates: elevated.", "Down to the wire!"],
             "tight": ["Gutsy win!", "Big-time finish.", "Got it done!", "Gritty."],
             "solid": ["Business handled!", "Clean and professional.", "Never in doubt!", "Textbook."],
             "big": ["Statement made!", "A message to the league.", "Dominant!", "Total control!"],
             "huge": ["Total domination!", "Call off the dogs!", "Unreal!", "Absolute clinic!"]},
    "roast": {"close": ["Somebody had to win it.", "Both teams will want the tape burned.", "A win is a win, apparently.",
                        "Barely counts, but it counts."],
              "tight": ["Nothing to write home about, but here we are.", "Not pretty. Counts anyway.", "Ugly, but in the books."],
              "solid": ["Never really in doubt.", "Clean enough.", "Routine, if not exactly pretty.", "No drama required."],
              "big": ["Over before the late games kicked off.", "Mercy rule territory.", "Not a fair fight.",
                      "The other side checked out early."],
              "huge": ["Someone call the authorities.", "Box scores like this need a warning label.", "A crime scene, frankly."]},
}
KICK_L = {
    "hype": {"close": ["So close!", "Agonizing!", "Gut punch!", "Heartbreaker!"],
             "tight": ["Right there, just short.", "Next time!", "Almost had it!", "Nearly!"],
             "solid": ["The comeback starts now.", "Regroup and reload.", "On to the next!", "New week, new chance!", "Short memory!"],
             "big": ["Chin up!", "Brush it off!", "Bounce-back week incoming!", "Onward!", "Keep swinging!"],
             "huge": ["Shake it off!", "Forget this one!", "Delete the tape!", "Tomorrow's a new day!"]},
    "roast": {"close": ["So close, and still an L.", "Agonizing, and fully deserved."], "tight": ["Close-ish. Still an L.", "Almost, which counts for nothing."],
              "solid": ["Not a great look.", "Outplayed, plain and simple.", "Stings a little."],
              "big": ["The film session will be short and painful.", "Rough watch.", "Never had a chance.", "Ouch."],
              "huge": ["Thoughts and prayers.", "The box score needs a parental advisory.", "Burn the tape."]},
}

WHY_TOP_R = {
    "broadcast": ["{p} ({pos}) led the way with {pp}.", "{p} carried the load at {pos} with {pp}.",
                  "The headliner was {p}, who put up {pp} at {pos}.", "{pos} {p} set the tone with {pp}.",
                  "{p} ({pos}) was the difference-maker with {pp}.", "Most of the damage came from {p} ({pos}), who scored {pp}.",
                  "{p} ({pos}) delivered the big game, {pp} points."],
    "hype": ["{p} ({pos}) went off for {pp}!", "{pp} from {p} at {pos}. Sheesh.", "{p} ({pos}) brought the fireworks: {pp}.",
             "{p} ({pos}) was unstoppable: {pp}!", "MVP of the week: {p} ({pos}) with {pp}!", "{p} ({pos}) caught fire for {pp}!"],
    "analyst": ["Top contributor: {p} ({pos}), {pp}.", "{p} ({pos}) supplied {pp} of the {s}.",
                "The biggest share came from {p} ({pos}) with {pp}.", "{p} ({pos}) led all starters on the team with {pp}.",
                "Leading scorer: {p} ({pos}), {pp}.", "{p} ({pos}) accounted for {pp} of the total."],
    "roast": ["{p} ({pos}) scored {pp}, which did most of the work.", "{p} ({pos}) delivered {pp} and deserves a cut of the credit.",
              "{p} ({pos}) put up {pp}, so the lineup can thank him later.", "The real story is {p} ({pos}) and his {pp}.",
              "{pp} from {p} ({pos}) covered for a lot of sins.", "{p} ({pos}) dragged this one over the line with {pp}."],
}
WHY_LOSER_R = {
    "broadcast": ["{p}'s {pp} at {pos} wasn't enough.", "{p} ({pos}) did his part with {pp}.", "Even {pp} from {p} ({pos}) couldn't save it.",
                  "{p} ({pos}) scored {pp} in a losing effort.", "The bright spot was {p} ({pos}) with {pp}.",
                  "{p} ({pos}) kept it respectable with {pp}."],
    "hype": ["{p} ({pos}) dropped {pp}, but the help never came.", "{pp} from {p} at {pos} deserved a better ending.",
             "{p} ({pos}) went for {pp} and still came up short!", "Big game from {p} ({pos}): {pp}. Not enough, though.",
             "{p} ({pos}) left it all out there with {pp}."],
    "analyst": ["Top contributor in the loss: {p} ({pos}), {pp}.", "{p} ({pos}) led the team with {pp}.",
                "The leading scorer was {p} ({pos}) with {pp}.", "{p} ({pos}) accounted for {pp} of the {s}.",
                "{p} ({pos}) topped the lineup at {pp}."],
    "roast": ["{p} ({pos}) scored {pp}; the rest of the lineup did not get the memo.", "{p} put up {pp} at {pos} and got no backup.",
              "{p} ({pos}) scored {pp} and spent the rest of the game waiting for help.",
              "Credit {p} ({pos}) with {pp}. Credit nobody else.", "{p} ({pos}) brought {pp}; the other starters brought excuses."],
}
WHY_RANK = {
    "top": {"broadcast": ["Nobody scored more than {n} this week.", "{n}'s {s} was the top score in the league this week.",
                          "No team topped {n}'s {s} this week."],
            "hype": ["Nobody in the league touched {n}'s {s}!", "{n} posted the top score of the week. Take a bow."],
            "analyst": ["{n}'s {s} was the week's highest score, 1st of {N}.", "{n}'s {s} ranked 1st of {N} this week."],
            "roast": ["{n} had the top score of the week, and the rest of the league noticed.",
                      "Nobody scored more than {n}, so the trash talk is earned this time."]},
    "high": {"broadcast": ["{n}'s {s} was the {rk}-best score in the league this week.", "Only {kw} team{ks} outscored {n} this week.",
                           "{n}'s {s} ranked {rk} of {N}.", "With {s}, {n} finished {rk} in the league this week.",
                           "{n} posted the week's {rk}-highest total."],
             "hype": ["{n}'s {s} was the {rk}-best score in the league. Big number!", "Only {kw} team{ks} topped {n}'s {s}.",
                      "{n} put up {s} points, {rk} in the league!", "{n} put up the week's {rk}-best number!"],
             "analyst": ["{n}'s {s} ranked {rk} of {N}.", "Week rank for {n}: {rk} of {N}.", "Only {kw} team{ks} scored more than {n}'s {s}.",
                         "{n}'s total placed {rk} of {N} this week."],
             "roast": ["{n}'s {s} ranked {rk}, which is good enough for bragging rights in the group chat.", "Only {kw} team{ks} scored more than {n}.",
                       "{n}'s {s} was {rk} in the league, and the group chat will hear about it.",
                       "{n} had the {rk}-best score, a fact {n} will mention unprompted."]},
    "mid": {"broadcast": ["{n}'s {s} ranked {rk} of {N} this week.", "{n}'s {s} was the {rk}-best score of the week.",
                          "{n}'s {s} landed {rk} in the league.", "{n}'s {s} sat right in the middle, {rk} of {N}.",
                          "In the weekly scoring table, {n} came in {rk}."],
            "hype": ["{n}'s {s} sat {rk} in the league this week.", "{n} posted a {rk}-place score of {s}.",
                     "{n} scored {s}, good for {rk}.", "{n} landed {rk} in the scoring race with {s}."],
            "analyst": ["{n}'s {s} ranked {rk} of {N}.", "Week rank for {n}: {rk} of {N} ({s}).", "{n}'s {s} placed {rk} of {N} this week.",
                        "{n} finished {rk} of {N} in weekly scoring.", "By weekly scoring, {n} was {rk} of {N}."],
            "roast": ["{n}'s {s} ranked {rk} of {N}, the definition of fine.", "{n} posted a {rk}-of-{N} score: {s}. Thrilling.",
                      "{n}'s {s} was {rk} of {N}. Riveting stuff.", "{n} scored {s}, {rk} of {N}, which is to say: fine.",
                      "{n}'s {s} ranked {rk}, aggressively average."]},
    "low": {"broadcast": ["{n}'s {s} ranked {rk} of {N} this week.", "Only {kw} team{ks} scored less than {n}.",
                          "{n}'s {s} was only the {rk}-best score of the week.", "{n}'s {s} sat {rk} of {N}.",
                          "In the weekly scoring table, {n} came in {rk}."],
            "hype": ["{n}'s {s} ranked {rk} of {N}. Shake it off.", "{n} posted a {rk}-of-{N} score. Next week has to be better!",
                     "{n} landed {rk} with {s}, but there's more in the tank."],
            "analyst": ["{n}'s {s} ranked {rk} of {N}.", "Week rank for {n}: {rk} of {N}.", "{n}'s {s} placed {rk} of {N}.",
                        "{n} finished {rk} of {N} in weekly scoring."],
            "roast": ["{n}'s {s} ranked {rk} of {N}, ahead of only {kw} team{ks}.", "{n}'s {s} was the {rk}-best score of {N}, which is not the compliment it sounds like.",
                      "{n} scored {s}, {rk} of {N}. Nobody is framing that one.", "{n}'s {s} ranked {rk}; the bar was low and it was barely cleared."]},
    "bottom": {"broadcast": ["{n}'s {s} was the lowest score of the week.", "Nobody scored less than {n}'s {s} this week."],
               "hype": ["{n}'s {s} was the week's low. Shake it off!", "{n} had the week's low score, {s}, but bounce-backs are coming."],
               "analyst": ["{n}'s {s} ranked {N} of {N}, the week's low.", "{n} posted the week's lowest score, {s}."],
               "roast": ["{n}'s {s} was the lowest score in the league. Every one of the other {kw} teams scored more.",
                         "Nobody scored less than {n}'s {s}. Not one team."]},
}
WHY_ANY = ["{n} scored {s}, {rk} of {N} this week.", "{n}'s week ended at {s}, {rk} in the league.",
           "{n}'s total of {s} points ranked {rk} of {N}.", "With {s}, {n} ranked {rk} of {N}.",
           "{n} put up {s} points, good for {rk} of {N}.", "{n}'s {s} placed {rk} among {N} teams."]

ALLPLAY = {
    "perfect": {"broadcast": ["{n} would have gone a perfect {w}-0 against every team.", "Against the whole league, {n} would have gone {w}-0."],
                "hype": ["A perfect {w}-0 against every team! Nobody was touching {t}.", "{n} would have beaten every team in the league!"],
                "analyst": ["{n}'s score beat all {w} other teams: a week worth {w}-0 against every team.", "Against every team, {n} went a perfect {w}-0."],
                "roast": ["{n} would have gone {w}-0 against every team, which makes everyone else look silly.", "{n} would have gone {w}-0 against every team: the rest of the league was just there."]},
    "deserved": {"broadcast": ["Against the full league, {n} would have gone {w}-{l}; that loss deserved better.",
                               "{n} would have beaten {w} of the {N1} other teams. Wrong opponent, wrong week.",
                               "{n}'s score would have beaten {w} teams and still lost."],
                 "hype": ["{n} would have gone {w}-{l} against every team and still took a loss. Unreal.", "{n}'s score would have beaten {w} teams. Brutal draw."],
                 "analyst": ["{n} would have gone {w}-{l} against every team; the result says more about the schedule than the team.",
                             "A {w}-{l} mark against every team makes {n}'s loss one of the unluckier ones of the week."],
                 "roast": ["{n} would have gone {w}-{l} against every team and still took an L. The schedule makers owe {n} a fruit basket.",
                           "{n} would have beaten {w} teams this week and drew the one that mattered. Classic."]},
    "gotaway": {"broadcast": ["Against the full league, {n} would have gone just {w}-{l}.", "{n} would have gone only {w}-{l} against every team; a win is a win."],
                "hype": ["{n} would have gone {w}-{l} against every team, but the W counts the same!"],
                "analyst": ["{n} would have gone {w}-{l} against every team, so this win came from the matchup, not the score."],
                "roast": ["{n} would have gone {w}-{l} against every team, so call this a win with an asterisk.",
                          "Against every team, {n} would have gone {w}-{l}. Lucky draw, and everyone knows it."]},
    "winless": {"broadcast": ["Against the field, {n} went 0-{l}.", "There was no right opponent for {n}: 0-{l} against every team."],
                "hype": ["{n} would have gone 0-{l} against every team. Shake it off and reload."],
                "analyst": ["{n}'s record against every team this week: 0-{l}."],
                "roast": ["{n} would have gone 0-{l} against every team. There was no right opponent this week.",
                          "{n} would have lost to every team, 0-{l}. Every matchup was a bad matchup."]},
    "normal": {"broadcast": ["{n} would have gone {w}-{l}{tt} against every team.", "Against every team, {n} went {w}-{l}{tt}.",
                             "Against all {N1} other teams, {n} would have gone {w}-{l}{tt}."],
               "hype": ["{n} would have gone {w}-{l}{tt} against every team this week.", "Against every team, {n} would have gone {w}-{l}{tt}!"],
               "analyst": ["Against the full league, {n}'s score goes {w}-{l}{tt}.", "{n}'s record against every team this week was {w}-{l}{tt}.",
                           "Against every team, {n} would have gone {w}-{l}{tt}."],
               "roast": ["Against every team, {n} would have gone {w}-{l}{tt}. Middle of the road.", "{n} would have gone {w}-{l}{tt} against every team, which is as average as it sounds."]},
}
ODDS = {
    "clinched_l": {"broadcast": ["Results elsewhere still clinched {n} a playoff spot.", "Despite the loss, {t} has clinched a playoff spot.",
                                 "{n} lost but still clinched a playoff spot.", "Other results clinched a playoff spot for {n} anyway."],
                   "hype": ["Loss or not, {n} has CLINCHED a playoff spot!"], "analyst": ["Despite the loss, {n} has mathematically clinched a playoff spot."],
                   "roast": ["Somehow {n}'s loss came with a clinched playoff spot. The rest of the league helped."]},
    "clinched": {"broadcast": ["{n} has clinched a playoff spot.", "{t} is in: {n} has clinched a playoff spot.",
                               "{n} has locked up a playoff berth.", "A playoff spot is now guaranteed for {n}.",
                               "{n} is mathematically in the playoffs."],
                 "hype": ["Punch the ticket: {n} has clinched a playoff spot!", "{n} is IN! Playoff spot clinched!"],
                 "analyst": ["{n} has mathematically clinched a playoff spot."],
                 "roast": ["{n} has clinched a playoff spot, so the rest of us have to hear about it."]},
    "eliminated": {"broadcast": ["At {rec}, {n} is mathematically eliminated from playoff contention.", "{n}'s playoff hopes are officially over at {rec}.",
                                 "{n} is out of the playoff race at {rec}.", "The playoffs are off the table for {n} at {rec}.",
                                 "A {rec} record ends {n}'s playoff chances, mathematically."],
                   "hype": ["{n}'s playoff push ends at {rec}, but there's pride to play for."],
                   "analyst": ["At {rec}, {n} can no longer reach the playoffs."],
                   "roast": ["At {rec}, {n}'s playoff dream is officially over; mock draft season starts early.", "{n} is eliminated at {rec}. The offseason has a head start."]},
    "up": {"broadcast": ["{n}'s playoff odds jumped from {p0} to {p1} ({am}).", "{n}'s playoff odds climbed from {p0} to {p1} ({am})."],
           "hype": ["{n}'s playoff odds rocket from {p0} to {p1} ({am})!", "Up, up and away: {n}'s playoff odds went from {p0} to {p1} ({am})."],
           "analyst": ["{n}'s playoff odds moved from {p0} to {p1} ({am}).", "The simulation moves {n} from {p0} to {p1} to make the playoffs ({am})."],
           "roast": ["{n}'s playoff odds went from {p0} to {p1} ({am}). Don't print the shirts yet."]},
    "down": {"broadcast": ["{n}'s playoff odds fell from {p0} to {p1} ({am}).", "{n}'s playoff odds slid from {p0} to {p1} ({am})."],
             "hype": ["{n}'s playoff odds dipped from {p0} to {p1} ({am}), but it's not over!"],
             "analyst": ["{n}'s playoff odds moved from {p0} to {p1} ({am}).", "The simulation drops {n} from {p0} to {p1} to make the playoffs ({am})."],
             "roast": ["{n}'s playoff odds dropped from {p0} to {p1} ({am}). The bubble is getting thin."]},
}
OUTLOOK = {"broadcast": ["{n}'s playoff odds stand at {p1} ({am}).", "{n}'s playoff odds sit at {p1} ({am}).", "The simulation gives {n} a {p1} shot at the playoffs ({am})."],
           "hype": ["{n}'s playoff odds: {p1} ({am}). Let's ride!", "{n} has a {p1} shot at the playoffs ({am})!"],
           "analyst": ["The simulation puts {n}'s playoff odds at {p1} ({am}).", "{n}'s playoff probability is {p1} ({am})."],
           "roast": ["The model gives {n} a {p1} shot at the playoffs ({am}). The model is being generous.",
                     "{n}'s playoff odds: {p1} ({am}). Make of that what you will."]}
STREAK = {
    "win": {"broadcast": ["{n} has now won {k} straight.", "{n}'s win streak is up to {k}."],
            "hype": ["{n} has won {k} in a row and counting!", "Make it {k} straight for {n}!"],
            "analyst": ["{n} has won {k} straight.", "{n}'s current streak: {k} wins."],
            "roast": ["{n} has won {k} straight, and the rest of the league is running out of excuses."]},
    "loss": {"broadcast": ["{n}'s losing streak hits {k}.", "{n} has now lost {k} in a row."],
             "hype": ["{n} has dropped {k} straight, but streaks are made to be broken!"],
             "analyst": ["{n} has lost {k} straight.", "{n}'s current streak: {k} losses."],
             "roast": ["{n} has lost {k} straight. At some point it's a trend.", "Make it {k} in a row on the wrong side of the scoreboard for {n}."]},
    "snap_w": {"broadcast": ["The loss snaps {n}'s {k}-game win streak.", "{n}'s {k}-game win streak ends here."],
               "hype": ["{n}'s {k}-game heater ends here."], "analyst": ["{n}'s {k}-game winning streak is over."],
               "roast": ["So much for {n}'s {k}-game win streak."]},
    "snap_l": {"broadcast": ["The win snaps {n}'s {k}-game losing streak.", "{n} ended a {k}-game skid."],
               "hype": ["Skid over! {n} put {k} straight losses in the rearview!"], "analyst": ["{n}'s {k}-game losing streak is over."],
               "roast": ["{n}'s {k}-game losing streak is finally over. Took a while."]},
}
STANDING = {"broadcast": ["At {rec}, {n} sits {pos} in the standings.", "{n}'s {rec} record is good for {pos} in the standings.",
                          "{n} is {pos} in the standings at {rec}."],
            "hype": ["{n} is {rec} and {pos} in the standings!", "{pos} in the standings for {n} at {rec}!"],
            "analyst": ["In the standings, {n} is {pos} at {rec}.", "{n}'s record of {rec} ranks {pos} in the standings."],
            "roast": ["{n}'s {rec} is good for {pos} in the standings, for whatever that's worth.", "{n} sits {pos} at {rec}. The standings don't lie."]}
LUCK = {"lucky": {"broadcast": ["{n}'s luck index of +{lk} wins is the league's {lrp}.", "The schedule has been kind to {n}: +{lk} wins of luck, the league's {lrp}."],
                  "hype": ["{n}'s luck index: +{lk} wins, the league's {lrp}. Fortune favors the bold!"],
                  "analyst": ["{n}'s luck index (wins minus expected wins) reads +{lk}, the league's {lrp}."],
                  "roast": ["{n}'s luck index is +{lk} wins, the league's {lrp}. Horseshoes confirmed."]},
        "unlucky": {"broadcast": ["{n}'s luck index of −{lk} wins is the league's {lrp}.", "The schedule hasn't helped {n}: −{lk} wins of luck, the league's {lrp}."],
                    "hype": ["{n}'s luck index is −{lk} wins, the league's {lrp}. The breaks are coming!"],
                    "analyst": ["{n}'s luck index (wins minus expected wins) reads −{lk}, the league's {lrp}."],
                    "roast": ["{n}'s luck index is −{lk} wins, the league's {lrp}. Somebody check the schedule for rigging."]}}
MARGIN = {"broadcast": ["{n}'s {m}-point margin was the week's {mrp}.", "No game this week was more lopsided than {n}'s {m}-point win." ],
          "hype": ["{n}'s {m}-point beatdown was the week's {mrp}!"],
          "analyst": ["{n}'s {m}-point margin was the {mrp} of the week."],
          "roast": ["{n}'s {m}-point margin was the {mrp} of the week. Not close."]}
MEDIAN = {"above": {"broadcast": ["{n}'s {s} was {d} points above the week's median of {med}.", "{n} cleared the weekly median ({med}) by {d}."],
                    "hype": ["{n} beat the weekly median of {med} by {d}!"],
                    "analyst": ["Versus the weekly median of {med}, {n} finished {d} ahead.", "{n}'s score sat {d} above the weekly median ({med})."],
                    "roast": ["{n} beat the weekly median of {med} by {d}, so the bar was cleared."]},
          "below": {"broadcast": ["{n}'s {s} was {d} points below the week's median of {med}.", "{n} fell {d} short of the weekly median ({med})."],
                    "hype": ["{n} finished {d} under the weekly median of {med}, with plenty of season left!"],
                    "analyst": ["Versus the weekly median of {med}, {n} finished {d} behind.", "{n}'s score sat {d} below the weekly median ({med})."],
                    "roast": ["{n} missed the weekly median of {med} by {d}. The bar was right there."]}}
OPP = {"high": {"broadcast": ["{o}'s {os} was the {orkp} score of the week, a tough draw for {n}.", "{n} ran into the week's {orkp} score, {o}'s {os}."],
                "hype": ["{o} dropped {os} on {n}, the {orkp} score of the week. Tough draw!"],
                "analyst": ["{n}'s opponent, {o}, scored {os}, {ork} of {N} this week."],
                "roast": ["{o} picked this week to post the {orkp} score, {os}. Unlucky for {n}, or just outclassed."]},
       "low": {"broadcast": ["{n} faced {o}'s {os}, only {ork} of {N} this week.", "{n} caught a break: {o} scored only {os}, {ork} of {N}."],
               "hype": ["{n} held {o} to {os}, {ork} of {N}!"],
               "analyst": ["{n}'s opponent, {o}, scored {os}, {ork} of {N} this week."],
               "roast": ["{n} drew {o} on an off week ({os}, {ork} of {N}) and took advantage, at least."]}}
CAREER = {"broadcast": ["{n} is now {cw}-{cl}{ct} all-time in this league.", "{n}'s career record moves to {cw}-{cl}{ct}."],
          "hype": ["{n}'s career record: {cw}-{cl}{ct} and climbing!"],
          "analyst": ["{n}'s career record now stands at {cw}-{cl}{ct}."],
          "roast": ["{n}'s career record is {cw}-{cl}{ct}, for anyone keeping receipts."]}
PROJECTED = {"broadcast": ["Yahoo had projected {proj} for {n}, who landed {d} {ab} the forecast.", "{n}'s projection was {proj}; the result came in {d} {ab} it."],
             "hype": ["{n} was projected for {proj} and delivered {s}!"], "analyst": ["{n}: projection {proj}, actual {s}, a difference of {sd}."],
             "roast": ["Yahoo projected {proj} for {n}, and reality came in {d} {ab} it. Close enough for government work."]}
SEASON_RANK = {"broadcast": ["Among {n}'s scores this season, {s} is the {srk}.", "{n}'s {s} ranks as the {srk} score of {n}'s season."],
               "hype": ["{n}'s {s} is the {srk} score of the year!"], "analyst": ["{n}'s {s} is the {srk} of {g} scores this season."],
               "roast": ["{n}'s {s} is the {srk} score of the season, for the scrapbook."]}
LEAGUE = {"broadcast": ["The league averaged {avg} this week, so {n}'s {s} came in {d} {ab} average."],
          "hype": ["League average this week: {avg}. {n} was {d} {ab} it!"],
          "analyst": ["The league average this week was {avg}; {n} finished {d} {ab} it."],
          "roast": ["The league averaged {avg}, and {n} was {d} {ab} that, for the record."]}
PREGAME = {"broadcast": ["{n}'s pregame win probability was {wp}.", "Going in, {n} had a {wp} chance to win.",
                         "Before the games, {n}'s win probability stood at {wp}.", "Yahoo's pregame number for {n} was {wp}.",
                         "{n} started the week with a {wp} win probability."],
           "hype": ["{n}'s pregame odds: {wp}!"], "analyst": ["{n}'s pregame win probability: {wp}."],
           "roast": ["The pregame odds gave {n} {wp}, for whatever the pregame odds are worth."]}
TREND = {"up": {"broadcast": ["{n} has averaged {l3} over the last 3 weeks, up from {avg} on the season.",
                              "Over the last 3 weeks {n} is scoring {l3} a game, well above the season's {avg}.",
                              "{n}'s last 3 games average {l3}, against {avg} for the season.", "{n} is trending up: {l3} a game lately, {avg} overall."],
                "hype": ["{n} is heating up: {l3} a week over the last 3!"], "analyst": ["Over the last 3 weeks {n} has averaged {l3} per game, against {avg} for the season."],
                "roast": ["{n} has averaged {l3} a week over the last 3, so somebody finally read the waiver wire."]},
         "down": {"broadcast": ["{n} has averaged {l3} over the last 3 weeks, down from {avg} on the season.",
                                "Over the last 3 weeks {n} is scoring {l3} a game, below the season's {avg}.",
                                "{n}'s last 3 games average {l3}, under the {avg} {n} has posted all season.",
                                "{n} is trending down: {l3} a game lately, {avg} overall."],
                  "hype": ["{n}'s last 3 weeks ({l3} a game) have been quieter, but the talent is there."],
                  "analyst": ["Over the last 3 weeks {n} has averaged {l3} per game, against {avg} for the season."],
                  "roast": ["{n} has averaged {l3} a week over the last 3 weeks. The trend line is pointing at the floor."]}}
ELO = {"broadcast": ["{n}'s Elo rating sits at {elo}, {er} in the league.", "{n}'s Elo rating of {elo} ranks {er} in the league.",
                     "{n} carries a {elo} Elo rating, {er} in the league.", "By Elo, {n} rates {er} in the league at {elo}.",
                     "Elo has {n} at {elo}, {er} among the active teams.", "{n} sits {er} in Elo with a rating of {elo}."], "hype": ["{n}'s Elo rating: {elo}, {er} in the league!"],
       "analyst": ["{n}'s Elo rating is {elo}, which ranks {er} in the league."], "roast": ["{n}'s Elo is {elo}, {er} in the league, for those keeping score at home."]}
RECORD = {
    "league_high": {"broadcast": ["{n}'s {s} is the highest score in league history.", "{n}'s {s} sets a new league record for points in a week."],
                    "hype": ["{n}'s {s} is a NEW LEAGUE RECORD!", "History! Nobody has ever scored more than {n}'s {s} here."],
                    "analyst": ["{n}'s {s} is a league record, topping the old mark of {prev}."],
                    "roast": ["{n}'s {s} is a new league record, and {n} will be bringing it up for years."]},
    "league_low": {"broadcast": ["{n}'s {s} is the lowest score in league history.", "{n}'s {s} sets a new league low."],
                   "hype": ["{n}'s {s} is a new league low. Only up from here!"],
                   "analyst": ["{n}'s {s} is a league record low, under the old mark of {prev}."],
                   "roast": ["{n}'s {s} is the lowest score in league history, a record nobody wanted."]},
    "league_margin": {"broadcast": ["{n}'s {m}-point margin is the biggest in league history."],
                      "hype": ["{n} won by {m}, the biggest blowout this league has ever seen!"],
                      "analyst": ["{n}'s {m}-point margin is the largest on record (old mark {prev})."],
                      "roast": ["{n}'s {m}-point margin is the biggest beating in league history."]},
    "all_time_top": {"broadcast": ["{n}'s {s} ranks {rk} all-time.", "{n}'s {s} is the {rk}-highest score in league history."],
                     "hype": ["{n}'s {s} is the {rk}-highest score ever posted in this league!"],
                     "analyst": ["{n}'s {s} ranks {rk} on the all-time scoring list."],
                     "roast": ["{n}'s {s} is the {rk}-best score ever, so frame the box score."]},
    "personal_best": {"broadcast": ["{n}'s {s} is a career high, topping the {prev} from {ps}.", "No {n} team had ever scored more; the old best was {prev} in {ps}."],
                      "hype": ["CAREER HIGH! {n} beats the old best of {prev} from {ps}!"],
                      "analyst": ["{n}'s {s} is a career high (previous: {prev}, {ps})."],
                      "roast": ["{n}'s {s} is a career high, beating the {prev} from {ps}. Took long enough."]},
    "personal_low": {"broadcast": ["{n}'s {s} is the lowest score of {n}'s career, under the {prev} from {ps}."],
                     "hype": ["{n}'s {s} is a career low, under the {prev} from {ps}. Rock bottom has a basement."],
                     "analyst": ["{n}'s {s} is a career low (previous: {prev}, {ps})."],
                     "roast": ["{n}'s {s} is a new career low, under the {prev} from {ps}."]},
    "season_high": {"broadcast": ["{n}'s {s} is the highest score of the {season} season.", "Nobody has scored more than {n}'s {s} this season."],
                    "hype": ["{n}'s {s} is the highest score of the {season} season!"],
                    "analyst": ["{n}'s {s} is the {season} season high."],
                    "roast": ["{n}'s {s} is the highest score of {season}, and {n} made sure everyone saw it."]},
    "milestone": {"broadcast": ["{n} picked up career win No. {k}.", "{n} reached {k} career wins."],
                  "hype": ["Career win No. {k} for {n}! Milestone unlocked!"],
                  "analyst": ["{n} reached a milestone: career win {k}."],
                  "roast": ["{n} picked up career win No. {k}. Somebody order a cake."]},
    "first_since": {"broadcast": ["{n} hadn't beaten {o} since {fs}.", "{n} beat {o} for the first time since {fs}.",
                                  "{n} snapped a drought against {o} dating to {fs}.", "{n}'s last win over {o} before this one came in {fs}."],
                    "hype": ["{n} beat {o} for the first time since {fs}! Monkey, meet back."],
                    "analyst": ["{n}'s first win against {o} since {fs}."],
                    "roast": ["{n} finally beat {o}, for the first time since {fs}."]},
    "first_ever": {"broadcast": ["{n} beat {o} for the first time in {k} tries."],
                   "hype": ["First win EVER for {n} over {o}, after {k} tries!"],
                   "analyst": ["{n}'s first win against {o} in {k} meetings."],
                   "roast": ["After {k} tries, {n} has finally beaten {o}."]},
}
PLAYOFF = {
    "co_champion": {"broadcast": ["{n} is the {season} co-champion: the league split the title.", "{n} shares the {season} championship."],
                    "hype": ["{n} IS A {season} CO-CHAMPION! Split title, full celebration!"],
                    "analyst": ["{n} is the {season} co-champion; the title was split."]},
    "champion_split": {"broadcast": ["{n} wins the {season} title, shared this year with a co-champion.", "{n} is a {season} co-champion."],
                       "hype": ["{n} IS A {season} CHAMPION! Split title, but a title!"],
                       "analyst": ["{n} is a {season} co-champion; the league split the title."]},
    "champion": {"broadcast": ["{n} is the {season} champion."], "hype": ["{n} IS YOUR {season} CHAMPION!"],
                 "analyst": ["{n} wins the {season} league title."], "roast": ["{n} is the {season} champion, and the speech has been ready since August."]},
    "advance": {"broadcast": ["{n} moves on to the {next}.", "{n} is headed to the {next}.", "Next stop for {n}: the {next}.",
                              "{n} punches a ticket to the {next}.", "{n} books a spot in the {next}."], "hype": ["{n} is on to the {next}!"], "analyst": ["{n} advances to the {next}."],
                "roast": ["{n} survives and advances to the {next}."]},
    "out": {"broadcast": ["{n}'s season ends in the {round}.", "The {round} is where {n}'s run stops.", "{n} bows out in the {round}.",
                          "{n} is knocked out in the {round}.", "{n}'s playoff run is over after the {round}."], "hype": ["{n}'s run ends in the {round}, but what a ride."],
            "analyst": ["{n} is eliminated in the {round}."], "roast": ["{n}'s run ends in the {round}. Wait till next year."]},
    "runner_up": {"broadcast": ["{n} finishes as the {season} runner-up."], "hype": ["So close: {n} is the {season} runner-up!"],
                  "analyst": ["{n} finishes the {season} season as runner-up."], "roast": ["{n} is the {season} runner-up, the first loser."]},
    "place_w": {"broadcast": ["{n} won the {place}.", "{n} took the {place}."], "hype": ["{n} wins the {place}!"],
                "analyst": ["{n} won the {place}."], "roast": ["{n} won the {place}, the trophy nobody asks to see."],
                "brutal": ["{n} won the {place}, which is the playoffs' way of saying nice try.",
                           "{n} won the {place}. Somebody had to, and nobody will remember it."]},
    "place_l": {"broadcast": ["{n} lost the {place}.", "{n} dropped the {place}."], "analyst": ["{n} lost the {place}."],
                "roast": ["{n} lost the {place}, which is losing twice in one postseason."],
                "brutal": ["{n} lost the {place}: two playoff losses in a row to close the season.",
                           "{n} even lost the {place}. The postseason went exactly as the regular season suggested."]},
    "consolation": {"broadcast": ["{n}'s game was a consolation game, played for bragging rights."],
                    "hype": ["{n} played in the consolation bracket, but a W is a W!"], "analyst": ["{n} played a consolation bracket game."],
                    "roast": ["{n} played a consolation game, for pride and very little else."]},
}
BELT = {  # the champion's Belt: held by the reigning champion (last season's title) until the next title is decided
    "holder": {"broadcast": ["{n} starts the season with the Belt as the reigning {hs} champion.",
                             "{n} carries the Belt into this season as the {hs} champion."],
               "hype": ["{n} rolls in with the Belt, the reigning {hs} champ!"],
               "analyst": ["{n} holds the Belt as the {hs} champion."]},
    "defend": {"broadcast": ["{n} starts the title defense with a playoff win, the Belt still in hand.",
                             "The reigning {hs} champion, {n}, keeps the Belt alive for another round."],
               "hype": ["The champ is still standing! {n} keeps the Belt alive!"],
               "analyst": ["{n}, the {hs} champion, advances with the Belt."]},
    "fall": {"broadcast": ["{n}'s title defense is over; the Belt will go to a new champion.",
                           "The reigning {hs} champion, {n}, is out, and the Belt changes hands this year."],
             "hype": ["The champ is down! {n}'s Belt is up for grabs!"],
             "analyst": ["{n}, the {hs} champion, is eliminated; the Belt will have a new holder."]},
    "missed": {"broadcast": ["{n}, the {hs} champion, missed the playoffs; the Belt goes to a new champion this year.",
                             "The Belt leaves {n}'s hands this year: the {hs} champion missed the playoffs."],
               "hype": ["{n} missed the playoffs, so the Belt is up for grabs!"],
               "analyst": ["{n}, the {hs} champion, missed the playoffs; the Belt will change hands."]},
}
UPSET = {"broadcast": ["Yahoo gave {n} a {wp} chance before kickoff.", "{n} won as a {wp} underdog, per the pregame odds."],
         "hype": ["{n} had a {wp} chance going in. Underdogs bite!", "{n} won with a {wp} pregame chance. Believe!"],
         "analyst": ["{n}'s pregame win probability was {wp} ({src})."],
         "roast": ["The pregame odds gave {n} {wp}. The odds were wrong, and so was everyone who believed them."]}
OPTIMAL = {
    "would_have_won": {"broadcast": ["{n}'s optimal lineup scored {opt}, enough to beat {o}'s {os}; {bp} sat on the bench with {bpp}.",
                                     "The best lineup {n} could have set had {opt}, which wins this game. {bp} ({bpp}) watched from the bench."],
                       "hype": ["The answer was on {n}'s bench: {bp} put up {bpp} there, and the optimal {opt} wins it."],
                       "analyst": ["{n}'s optimal lineup: {opt} against {o}'s {os}, with {left} left on the bench."],
                       "roast": ["{n} left {left} on the bench, including {bp}'s {bpp}; the optimal lineup wins by {by}. Ouch.",
                                 "Benching {bp} ({bpp}) cost {n} this game: the optimal lineup's {opt} beats {os}."]},
    "left_lots": {"broadcast": ["{n} left {left} points on the bench, led by {bp}'s {bpp}."],
                  "hype": ["{n} won with {left} still left on the bench!"],
                  "analyst": ["{n}'s lineup efficiency was {eff}, with {left} left on the bench."],
                  "roast": ["{n} also left {left} on the bench, starting with {bp}'s {bpp}. Lineup decisions remain optional."]},
    "perfect": {"broadcast": ["{n} also set the optimal lineup, every slot right."], "hype": ["{n}'s lineup was PERFECT: 100% efficiency!"],
                "analyst": ["{n}'s lineup efficiency was 100%."], "roast": ["Even {n}'s lineup was perfect, so there's nothing to roast here."]},
}
DUD = {"low": {"broadcast": ["{dp} ({dpos}) managed just {dpp} for {n}.", "{dp} gave {n} only {dpp} at {dpos}."],
               "hype": ["{dp} ({dpos}) had an off day for {n} with {dpp}."],
               "analyst": ["{n}'s weakest starter was {dp} ({dpos}) with {dpp}."],
               "roast": ["Starting {dp} ({dpp}) was a decision {n} made.", "{dp} ({dpos}) scored {dpp} for {n}, which is technically a number."]},
       "zero": {"broadcast": ["{dp} ({dpos}) didn't score a point for {n}.", "{n} got nothing from {dp} ({dpos}): a zero."],
                "hype": ["{dp} ({dpos}) put up a goose egg for {n}."], "analyst": ["{n}'s {dp} ({dpos}) scored zero points."],
                "roast": ["{dp} ({dpos}) scored zero points for {n}. A bold strategy."]},
       "neg": {"broadcast": ["{dp} ({dpos}) actually cost {n} points, finishing at {dpp}."],
               "hype": ["{dp} ({dpos}) went negative for {n}, {dpp}!"], "analyst": ["{n}'s {dp} ({dpos}) finished at {dpp}, a negative week."],
               "roast": ["{dp} ({dpos}) finished at {dpp} for {n}. Negative points: a choice."]}}
WAIVER = {"broadcast": ["{n}'s Week {fw} {how}, {wp}, chipped in {wpp}.", "The Week {fw} {how} of {wp} paid off for {n} with {wpp}."],
          "hype": ["{n}'s Week {fw} {how} {wp} went for {wpp}! Front office genius!"],
          "analyst": ["{n}'s Week {fw} {how}, {wp}, scored {wpp} as a starter."],
          "roast": ["Even {n}'s Week {fw} {how}, {wp}, chipped in {wpp}. Annoyingly good move."]}
PROJ = {"broadcast": ["{n}'s {s} came in {d} {ab} Yahoo's projection of {proj}.", "Projected for {proj}, {n} {pv} {s}.",
                 "{n} finished {d} points {ab} a {proj} projection.", "The projection said {proj} for {n}; the scoreboard said {s}.",
                 "Yahoo's forecast for {n} was {proj}, and the result landed {d} {ab} it."],
        "hype": ["{n} finished {d} {ab} projection! Yahoo had {proj}."],
        "analyst": ["Against a projection of {proj}, {n} finished {sd}."],
        "roast": ["Yahoo projected {proj} for {n}, who {pv} {s}. Somebody check the model."]}
DRAFT = {"boom": {"broadcast": ["{n}'s round {r} pick {dp2} delivered {dpp2}."], "hype": ["{n}'s round {r} steal {dp2} went for {dpp2}!"],
                  "analyst": ["Draft value for {n}: round {r} pick {dp2}, {dpp2}."], "roast": ["{n}'s round {r} pick {dp2} scored {dpp2}, and nobody else saw it coming."]},
         "bust": {"broadcast": ["{n}'s round {r} pick {dp2} managed just {dpp2}."], "hype": ["{n}'s round {r} pick {dp2} owes the team one after {dpp2}."],
                  "analyst": ["Draft value for {n}: round {r} pick {dp2}, {dpp2}."], "roast": ["{n}'s round {r} pick {dp2} scored {dpp2}. Draft day feels long ago."]}}
POWER = {"up": {"broadcast": ["{n} climbs from {pr0} to {pr1} in the power rankings.", "{n} moves up from {pr0} to {pr1} in the power rankings.",
                              "The power rankings lift {n} from {pr0} to {pr1}.", "{n} jumps to {pr1} in the power rankings, from {pr0}."], "hype": ["{n} rises from {pr0} to {pr1} in the power rankings!"],
                "analyst": ["{n}'s power rank moves from {pr0} to {pr1}."], "roast": ["{n} is up from {pr0} to {pr1} in the power rankings. Don't get used to it."]},
         "down": {"broadcast": ["{n} slides from {pr0} to {pr1} in the power rankings.", "{n} drops from {pr0} to {pr1} in the power rankings.",
                                "The power rankings move {n} down from {pr0} to {pr1}.", "{n} falls to {pr1} in the power rankings, from {pr0}."], "hype": ["{n} slips from {pr0} to {pr1} in the power rankings, time to bounce back."],
                  "analyst": ["{n}'s power rank moves from {pr0} to {pr1}."], "roast": ["The power rankings drop {n} from {pr0} to {pr1}. Deserved."]}}

BUT = {  # winners: a "but", always with a number (or a count spelled out)
    "gotaway": ["But against every team, {n} would have gone {w}-{l}.", "But against the full league, {n} was only {w}-{l}."],
    "left": ["But {left} points stayed on {n}'s bench.", "But {n}'s bench held {left} more points."],
    "rank": ["But {n}'s {s} ranked only {rk} this week.", "Still, {s} was just the {rk}-best score of the week."],
    "record": ["But at {rec}, there's work left for {n}.", "Still, {rec} isn't where {n} wants to be.", "But {n} is still only {rec}."],
    "odds": ["But {n}'s playoff odds sit at just {p1}.", "Still, {n}'s playoff odds are only {p1}."],
    "close": ["But a {m}-point margin is no cushion.", "But {m} points is a thin margin for {n}.", "But {n} won by just {m}."],
    "ahead": ["But only one team sits ahead of {n} in the standings.", "Still, one team remains ahead of {n} in the standings.",
              "But {kw} teams still sit ahead of {n} in the standings.", "Still, {kw} teams remain ahead of {n} in the standings."],
    "more": ["But {kw} team{ks} still scored more than {n} this week.", "Still, {kw} team{ks} outscored {n}'s {s}."],
    "cons": ["But consolation wins are worth 0 in the standings.", "But a consolation win adds 0 to {n}'s record.",
             "But the consolation bracket hands out 0 titles.", "But consolation wins add 0 to {n}'s title count.",
             "But {n} plays for pride now, and pride counts for 0 in the standings."],
    "po": ["But the title is still {kw} win{ks} away for {n}.", "But {n} still needs {kw} more win{ks} for the title."],
    "one": ["But a win by {m} counts the same as a win by 1.", "But the standings award no style points: every win counts as 1.",
            "Still, a win is 1 win in the standings, whatever the margin.", "But {n} gets 1 win in the standings, same as any winner.",
            "Still, a blowout and a squeaker count the same in the standings.", "But no win counts for more than 1 in the standings."],
}
LINING = {  # losers: a silver lining
    "allplay": ["The silver lining: {n}'s {s} would have beaten {w} teams.", "On the bright side, {n}'s score would have beaten {w} teams."],
    "rank": ["The silver lining: {n}'s {s} ranked {rk} this week.", "On the bright side, {n}'s {s} was the {rk}-best score of the week."],
    "odds": ["The silver lining: {n}'s playoff odds are still {p1}.", "Good news for {n}: the playoff odds remain {p1}."],
    "record": ["At {rec}, there's no reason for {n} to panic.", "The silver lining: {n} is still {rec}."],
    "slate": ["Short memory required.", "Flush it and move on.", "The good news: it's only one week.", "On to the next one.",
              "One bad week doesn't make a season.", "Tomorrow brings a fresh waiver run.", "There's always next week.",
              "The scoreboard resets on Thursday.", "Plenty of football left.", "Regroup, reset, reload."],
}
FWD_INTRO = {  # next game: an intro joined with a series phrase into one sentence
    "broadcast": ["Next up is {o2} ({t2}), and {series}.", "Week {nw} brings {o2}, and {series}.", "{o2} awaits in Week {nw}; {series}.",
                  "Coming up: {o2} in Week {nw}, and {series}.", "Next is {o2}: {series}.", "The Week {nw} matchup is {o2}, and {series}."],
    "hype": ["Next up: {o2}, and {series}!", "Week {nw} brings {o2}, and {series}. Let's go!", "{o2} is next, and {series}!",
             "Circle Week {nw}: {o2}, and {series}.", "Bring on {o2} in Week {nw}; {series}!"],
    "analyst": ["Next: {o2} in Week {nw}; {series}.", "Week {nw} opponent: {o2}; {series}.", "Upcoming: {o2}, and {series}.",
                "Next matchup: {o2}, where {series}.", "The schedule turns to {o2} in Week {nw}; {series}."],
    "roast": ["Next up is {o2}, and {series}. Adjust expectations accordingly.", "Week {nw}: {o2}, and {series}.",
              "{o2} is next, and {series}. Plan accordingly.", "Next is {o2}, and {series}, for whatever history is worth.",
              "Week {nw} brings {o2}, and {series}. Somebody alert the group chat."],
}
FWD_PLAYOFF = {"broadcast": ["Next: the {round} against {o2}, and {series}.", "The {round} against {o2} is next, and {series}."],
               "hype": ["Next stop: the {round} against {o2}, and {series}!", "Bring on {o2} in the {round}; {series}!"],
               "analyst": ["Next: the {round} against {o2}; {series}.", "{round_cap} opponent: {o2}; {series}."],
               "roast": ["Next: the {round} against {o2}, and {series}.", "The {round} brings {o2}, and {series}. No pressure."]}
FWD_FIRST = {"broadcast": ["Next up is {o2} ({t2}), a first-ever meeting.", "Week {nw} brings {o2} for the first time."],
             "hype": ["Next up: a first-ever showdown with {o2}!"], "analyst": ["Next: {o2} in Week {nw}, a first meeting."],
             "roast": ["Next up is {o2}, a first meeting, so no excuses."]}
FWD_FIRST_A = ["Next up for {n} is {o2} ({t2})", "Week {nw} brings {o2} ({t2}) for {n}", "{n} draws {o2} ({t2}) in Week {nw}",
               "{n} faces {o2} ({t2}) next", "{o2} ({t2}) is next on {n}'s schedule"]
FWD_FIRST_B = ["a first-ever meeting", "the first meeting between the two", "a matchup with no history yet",
               "a series that starts from scratch"]
FWD_BYE = ["A first-round bye comes next for {n}, then the {after}.", "{n} gets a first-round bye, then the {after}.",
           "Next comes a bye week for {n}, then the {after}."]
FWD_BRACKET = ["The bracket comes next, with {n} as the No. {seed} seed.", "{n} heads into the playoffs as the No. {seed} seed.",
               "Playoffs next: {n} is the No. {seed} seed."]
FWD_OVER_A = ["{n} closes the {season} books", "{n}'s {season} season is complete", "The {season} season is over for {n}",
              "{n} is done for {season}", "{season} is in the books for {n}", "{n} wraps up {season}"]
FWD_OVER_B = ["and the offseason starts now", "and draft day can't come soon enough", "so see you at the draft",
              "and the countdown to next season begins", "and it's time to reload", "and the scouting starts tomorrow"]

PLATE_SLOGAN = "I suck at Fantasy Football"
PLATE_CLINCHED = {"broadcast": ["{n} has locked up {pm}: last place in the regular season at {rec}.",
                                "{n} can't climb out of last place at {rec}, so {pm} is coming."],
                  "hype": ["{pc} is locked in for {n} at {rec}. Next year, redemption!"],
                  "analyst": ["At {rec}, {n} has clinched {pm}, with no way out of last place."],
                  "roast": ["At {rec}, {pm} is officially {n}'s. Time to find a screwdriver.", "{rec} seals it: {pm} goes on {n}'s car."]}
PLATE_ESCAPE = {"broadcast": ["{n} started the final week in last place and escaped {pm}, finishing {rec}.",
                              "Last going into Week {w}, {n} slipped out of last place and away from {pm} at {rec}."],
                "hype": ["ESCAPE! {n} was last going into Week {w} and dodged {pm} at {rec}!"],
                "analyst": ["{n} escaped last place in the final regular-season week, finishing {rec}."],
                "roast": ["{n} was last going into Week {w} and wriggled free of {pm} at {rec}. Somebody else gets the screwdriver."]}
PLATE_ODDS = {"up": {"broadcast": ["{n}'s odds of finishing last, and getting {pm}, jumped from {p0} to {p1} ({am}).",
                                   "{n}'s {pb} odds climbed from {p0} to {p1} ({am})."],
                     "hype": ["{n}'s {pb} odds are up to {p1} ({am}), so it's time to fight!"],
                     "analyst": ["{n}'s chance of finishing last ({pm}): {p0} to {p1} ({am})."],
                     "roast": ["{n}'s {pb} odds: {p0} to {p1} ({am}). Start clearing space on the bumper."]},
              "down": {"broadcast": ["{n}'s {pb} odds fell from {p0} to {p1} ({am}).", "{n}'s odds of finishing last dropped from {p0} to {p1} ({am})."],
                       "hype": ["{n}'s {pb} odds are down from {p0} to {p1} ({am})! Keep running!"],
                       "analyst": ["{n}'s chance of finishing last ({pm}): {p0} to {p1} ({am})."],
                       "roast": ["{n}'s {pb} odds fell from {p0} to {p1} ({am}). The bumper breathes a sigh of relief."]},
              "high": {"broadcast": ["{n} now has a {p1} chance of finishing last ({am}), and {pm} with it."],
                       "hype": ["{n}'s {pb} odds sit at {p1} ({am}), but there's time to dodge it!"],
                       "analyst": ["{n}'s chance of finishing last ({pm}): {p1} ({am})."],
                       "roast": ["{n}'s {pb} odds: {p1} ({am}). The screwdriver is getting warm."]}}
PLATE_HOLDER = {"broadcast": ["{n} still has {pm} on the car from {hs}.", "{pc} from {hs} is still on {n}'s bumper."],
                "hype": ["{n} still has {pm} from {hs}, but the comeback starts now!"],
                "analyst": ["{n} has held {pm} since the end of the {hs} regular season."],
                "roast": ["{n} is still driving around with {pm} from {hs}; a {s} won't speed up the handoff.",
                          "{pc} from {hs} is still on {n}'s car, and this {s} did nothing to change that."]}
PURSE = {"alive": {"broadcast": ["{n} is still alive for the {first} first prize.", "The {first} first prize is still in play for {n}."],
                   "hype": ["{first} on the line, and {n} is still standing!"],
                   "analyst": ["{n} is still in contention for the {first} first prize (pot: {pot})."],
                   "roast": ["{first} is still on the table, and {n} can almost smell it."]},
         "final": {"broadcast": ["{n}'s title game is worth {first} to the winner and {second} to the runner-up."],
                   "hype": ["Next week is for {first}, {n}! Runner-up gets {second}."],
                   "analyst": ["The stakes for {n} next week: {first} for 1st, {second} for 2nd."],
                   "roast": ["Next week pays {first} to the winner and {second} for second, so no pressure on {n}."]},
         "won": {"broadcast": ["{n} takes home {amt} for finishing {place}.", "{place_cap} place is worth {amt} to {n}."],
                 "hype": ["{amt} for {n} in {place} place! Pay the man!"],
                 "analyst": ["{n}'s payout: {amt} for {place} place."],
                 "roast": ["{n} collects {amt} for {place} place. Somebody Venmo the man."]}}
AWARD_CONTEXT = {  # 25 words or fewer; two or more phrasings each, so no award repeats another's wording
    "top_dog": ["{s} against {o}, a week worth {w}-{l}{tt} against every team.", "Beat the whole field with {s} against {o}.",
                "{s} topped all {N} teams, and {o} took the loss."],
    "sacko_week": ["{s} against {o}; nobody scored less.", "{s}, the week's low, in a matchup with {o}.",
                   "The week's lowest score: {s} against {o}."],
    "blowout": ["Beat {o} {ws}-{ls}.", "{ws}-{ls} over {o}.", "A {m}-point win over {o}, {ws}-{ls}."],
    "nail_biter": ["Beat {o} by {m}: {ws}-{ls}.", "{ws}-{ls} over {o}, a {m}-point margin.", "Held off {o} {ws}-{ls}."],
    "deserved_better": ["{s} and a {w}-{l}{tt} mark against every team, still a loss to {o}.",
                        "A week worth {w}-{l}{tt} against every team with {s}, and a loss to {o} anyway."],
    "got_away": ["Beat {o} with {s}, a week worth {w}-{l}{tt} against every team.", "Only a {w}-{l}{tt} mark against every team with {s}, but {o} scored less."],
    "self_inflicted": ["Optimal lineup: {opt}. {o} scored {os}. A {by}-point win left on the bench.",
                       "The best lineup on the roster scored {opt}, {by} more than {o}'s {os}."],
    "benchwarmer": ["{player} ({pos}) scored {pp} on the bench.", "{pp} from {player} ({pos}), who never left the bench."],
    "upset": ["A {wp} pregame chance ({src}), then beat {o} {ws}-{ls}.", "Beat {o} {ws}-{ls} with a {wp} pregame win probability ({src})."],
    "highest_in_loss": ["{s} was the {rkb} score of the week and still lost to {o}.", "{s}, {rk} of {N}, and a loss to {o} anyway."],
    "lowest_in_win": ["{s} ranked {rk} of {N}, and it still beat {o}.", "Beat {o} with just {s}, {rk} of {N}."],
    "double_up": ["{ws} to {ls}: more than double {o}'s score.", "Doubled up {o}, {ws}-{ls}."],
    "beast": ["{player} ({pos}) scored {pp}.", "{player} ({pos}) put up {pp}, the most by any starter."],
    "one_man_show": ["{player} ({pos}) scored {pp}, {share} of the starters' points.",
                     "{share} of the lineup's points came from {player} ({pos}): {pp}."],
    "bench_outscored": ["The bench scored {bench}; the starters scored {st}.", "Starters: {st}. Bench: {bench}."],
    "most_efficient": ["{eff} of the optimal lineup: {s} of a possible {opt}.", "Scored {s} of a possible {opt}, {eff} efficiency."],
    "least_efficient": ["{eff} efficiency: {s} scored, {opt} possible.", "Only {s} of a possible {opt}, {eff} of the optimal lineup."],
    "overachiever": ["{s} against a {proj} projection: {sd}.", "Projected for {proj}, scored {s} ({sd})."],
    "underachiever": ["{s} against a projection of {proj}, {sd}.", "Projected for {proj}, managed only {s} ({sd})."],
    "waiver_wizard": ["Week {fw} {how} {player} ({pos}) scored {pp} as a starter.",
                      "{player} ({pos}), a Week {fw} {how}, started and scored {pp}."],
}


# A starter who got hurt during the game, from Rotoworld's injury news (yff_news). {hurt}: "went down with a knee
# injury" or "got hurt". The kind says whose starter it was and how the game went for this manager.
INJURY = {
    "opp_hurt_w": {"broadcast": ["{o}'s {p} ({pos}) {hurt} mid-game and finished with {pp}, which made {n}'s day easier.",
                                 "{n} caught a break: {o} lost {p} ({pos}) mid-game, and {p} finished with {pp}."],
                   "roast": ["{n} should send a thank-you note to {o}'s injury report: {p} {hurt} mid-game and finished with {pp}.",
                             "{n} beat a short-handed {o}; {p} {hurt} mid-game with {pp} on the board."],
                   "brutal": ["Put an asterisk on it: {o}'s {p} {hurt} mid-game and stopped at {pp}, and {n} needed every bit of that help.",
                              "{n}'s best teammate this week was {o}'s injury report: {p} {hurt} mid-game and finished with {pp}.",
                              "{n} beat a lineup that lost {p} mid-game ({pp} points). Not exactly a statement win."]},
    "opp_hurt_l": {"broadcast": ["{n} lost even though {o}'s {p} ({pos}) {hurt} mid-game and finished with {pp}."],
                   "roast": ["{o} lost {p} mid-game ({pp} points) and still beat {n}."],
                   "brutal": ["{o} played part of the game without {p}, who {hurt} with {pp} on the board, and {n} still lost.",
                              "{p} {hurt} mid-game for {o} and stopped at {pp}. {n} lost to that anyway."]},
    "own_hurt_l": {"broadcast": ["{p} ({pos}) {hurt} mid-game and finished with {pp}, a blow {n} couldn't recover from.",
                                 "{n} lost {p} ({pos}) to an in-game injury; {p} finished with {pp}."],
                   "roast": ["{p} {hurt} mid-game with {pp}, and {n} will lean on that excuse all week."],
                   "brutal": ["{p} {hurt} mid-game with {pp}, which gives {n} an excuse; the rest of the lineup has none.",
                              "{n} will blame {p}, who {hurt} mid-game with {pp}. The other starters had no such excuse."]},
    "own_hurt_w": {"broadcast": ["{n} won despite losing {p} ({pos}) mid-game; {p} {hurt} and finished with {pp}."],
                   "roast": ["{n} won with {p} hurt mid-game ({pp}), so {o} lost to a short-handed team."],
                   "brutal": ["{n} lost {p} mid-game ({pp} points) and won anyway, which says everything about {o}.",
                              "{o} lost to a lineup missing {p}, who {hurt} mid-game with {pp}."]},
}


def hurt_starters(wk, pid):
    """[(starter, news item)] for pid's starters who got hurt during this week's game, lowest scorer first, from the
    saved injury news; [] when there's no news for the week or no saved lineup."""
    key = ("hurt", wk.season, wk.week, pid)
    if key not in wk.cache:
        out = []
        nw = (wk.lg.roster_extra(wk.season, "injury_news") or {}).get(str(wk.week)) or {}
        lu = wk.lu.get(pid) if wk.lu else None
        if nw.get("items") and lu:
            start = datetime.datetime.fromisoformat(nw["start"])
            end = datetime.datetime.fromisoformat(nw["end"])
            for pl in lu["starters"]:
                it = yff_news.hurt_mid_game(nw["items"], pl, start, end)
                if it:
                    out.append((pl, it))
        wk.cache[key] = sorted(out, key=lambda x: x[0]["pts"])
    return wk.cache[key]


def _hurt_phrase(item):
    b = yff_news.body_part(item)
    return f"went down with {'an' if b[:1] in 'aeiou' else 'a'} {b} injury" if b else "got hurt"


FAV = {"good": {"roast": H.FAV_GOOD, "friendly": T.FAV_GOOD, "broadcast": T.FAV_PLAIN},
       "bad": {"roast": H.FAV_BAD, "friendly": T.FAV_BAD, "broadcast": T.FAV_PLAIN}}

def _h(pid):
    """A small stable number per manager (spreads nickname and running-joke weeks across managers)."""
    return sum(ord(c) for c in str(pid))


def week_index(lg, season, week):
    """The week's position among every final week in the league's history (continuous across seasons)."""
    key = ("week_index",)
    if key not in lg._cache:
        idx, i = {}, 0
        for y in lg.years:
            for w in lg.season(y).final_weeks:
                idx[(y, w)] = i
                i += 1
        lg._cache[key] = idx
    idx = lg._cache[key]
    return idx.get((int(season), int(week)), len(idx) + int(week))


# --------------------------------------------------------------------------- facts

class Fact:
    def __init__(self, ftype, kind="", weight=None, numbers=None, polarity="neutral", **data):
        self.type = ftype
        self.kind = kind
        self.weight = WEIGHTS.get(ftype, 0) if weight is None else weight
        self.numbers = [float(x) if isinstance(x, Decimal) else x for x in (numbers or [])]
        self.polarity = polarity
        self.data = data
        self.text = ""
        self.slot = SLOT.get(ftype, 55)

    def out(self, used=True):
        return {"type": self.type, "kind": self.kind, "weight": self.weight, "text": self.text, "slot": self.slot,
                "numbers": [round(x, 4) if isinstance(x, float) else x for x in self.numbers], "used": used}


class Week:
    """Everything about one week, computed once and shared by the renderer."""

    def __init__(self, lg, season, week, tone=DEFAULT_TONE):
        self.lg = lg
        self.sv = lg.season(season)
        self.season, self.week = int(season), int(week)
        self.tone = tone if tone in TONES else "broadcast"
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
        self.book = S.Phrasebook(self.entity_names())
        self.voice = Voice(self.season, self.week, self.tone, self.book)
        self.kit = KITS.get(self.tone)  # the trash-talk lines for this tone, or None
        self.g = week_index(lg, self.season, self.week)
        self.jokes = set()      # joke ids used this week (no joke twice in a recap)
        self.owner_text = []    # owner-written bits used (left out of the facts check)
        self._bit_turn = {}
        self.cache = {}         # per-week lookups (hurt starters)

    def mlore(self, pid):
        m = (self.lore.get("managers") or {}).get(pid)
        return m if isinstance(m, dict) else {}

    def prev_played(self, pid):
        """The week index of pid's previous final game (any season), or None."""
        order = sorted(self.lg._cache[("week_index",)].items(), key=lambda kv: kv[1])
        for (y, w), g in reversed(order):
            if g < self.g and pid in self.lg.season(y).score.get(w, {}):
                return g
        return None

    def nickname(self, pid):
        """The manager's nickname on about 1 week in 3 in the trash-talk tone (1 in 6 elsewhere), never two
        weeks running; None otherwise. With no Name to show, the nickname already is the manager's name everywhere,
        so there's nothing to swap in."""
        nick = str(self.mlore(pid).get("nickname") or "").strip()
        if not nick or not self.final or not str(self.mlore(pid).get("display_name") or "").strip():
            return None
        h = _h(pid)
        if self.kit:
            return nick if self.g % 3 == (h + 1) % 3 else None
        return nick if self.g % 6 == h % 6 else None

    def bit(self, pid):
        """(index, text) of the owner's running joke for this manager, on about 1 week in 3 (trash talk only)."""
        bits = [(i, str(b).strip()) for i, b in enumerate(self.mlore(pid).get("bits") or []) if str(b).strip()]
        rx = remixes().get(pid)
        if rx is not None:   # the owner's lines are premises: only the ones with rewrites take turns, never shown as typed
            bits = [(i, b) for i, b in bits if rx.get(b)]
        if not bits or not self.kit or self.g % 3 != _h(pid) % 3:
            return None
        prev = self.prev_played(pid)
        if prev is not None and prev % 3 == _h(pid) % 3:
            return None
        k = self.g // 3
        i, b = bits[k % len(bits)]
        self._bit_turn[pid] = k // len(bits)   # how many times this premise has come around before
        return i, b

    def name(self, pid):
        return self.lg.name(pid)

    def team(self, pid):
        return self.sv.team.get(pid) or self.name(pid)

    def game_of(self, pid):
        return self.sv.opp[self.week].get(pid)

    def dec(self, g):
        return pair_dec(g["ap"], g["bp"])

    def entity_names(self):
        names = set()
        for p in self.lg.people:
            names.add(self.name(p))
            names.add(self.lg.people[p].get("name") or "")
            m = (self.lore.get("managers") or {}).get(p)
            if isinstance(m, dict) and m.get("nickname"):
                names.add(str(m["nickname"]).strip())
        names.update(t for t in self.sv.team.values() if t)
        if self.lu:
            for a in self.lu.values():
                names.update(p["name"] for p in a["starters"] + a["bench"] if p.get("name"))
        return sorted((x for x in names if x), key=len, reverse=True)

    def banned_hit(self, pids, text):
        low = (text or "").lower()
        return any(term in low for p in pids for term in self.banned.get(p, []))

    def odds(self, week=None):
        """The season's odds as of the end of a week: the same numbers /api/insights gives for that week."""
        return self.sv.odds_at(self.week if week is None else week)


def _next_game(wk, pid):
    """pid's game in the week right after the recap's week, if one is on the schedule. Nothing later: a recap
    only knows what was known when the week ended."""
    nxt = [g for g in wk.sv.games + wk.sv.upcoming if g["week"] == wk.week + 1 and pid in (g["a"], g["b"])]
    return nxt[0] if nxt else None


def _bye_next(wk, pid):
    """The round after a first-round bye ('semifinals'), when pid has one coming; else None."""
    sv = wk.sv
    if sv.byes <= 0 or wk.week + 1 != sv.playoff_start or not sv.reg_final(wk.week):
        return None
    seed = sv.seeds_final().get(pid)
    if not seed or seed > sv.byes:
        return None
    rounds = len(bin(sv.bracket_size)) - 3
    return {1: "final", 2: "semifinals", 3: "quarterfinals"}.get(rounds - 1, "second round")


def _records_before(wk):
    """League and personal marks from every game before this week."""
    before = [g for g in wk.lg.games if (g["season"], g["week"]) < (wk.season, wk.week)]
    sides = [(g["ap"], g["a"]) for g in before] + [(g["bp"], g["b"]) for g in before]
    hi = max(sides) if sides else None
    lo = min(sides) if sides else None
    mg = max((abs(g["ap"] - g["bp"]) for g in before), default=None)
    scores = sorted((x for x, _ in sides), reverse=True)
    return {"games": before, "hi": hi, "lo": lo, "margin": mg, "scores": scores}


def manager_facts(wk, pid, recs):
    """Candidate facts for one manager this week (unrendered). Numbers are registered the way they are shown."""
    lg, sv = wk.lg, wk.sv
    g = wk.game_of(pid)
    me, opp, op, myteam, oppteam = S.side(g, pid)
    result = S.res(me, op)
    d = wk.dec(g)
    win_s, lose_s = max(me, op), min(me, op)
    m_dec = dgap(win_s, lose_s, d)
    m = float(m_dec)
    base = {"n": wk.name(pid), "t": wk.team(pid), "o": wk.name(opp), "ot": wk.team(opp),
            "s": num(me, d), "os": num(op, d), "m": num(m_dec, d)}
    facts = {"base": base, "result": result, "opp": opp, "me": me, "op": op, "margin": m, "game": g, "d": d, "list": []}
    F = facts["list"].append
    facts["lead"] = Fact("result", result, weight=None, numbers=[me, op, m_dec, q(me, d), q(op, d)])
    rk = wk.rank[pid]
    k_more = sum(1 for v in wk.score.values() if v > me)
    k_less = sum(1 for v in wk.score.values() if v < me)
    facts["rank"] = Fact("why", "rank", weight=None, numbers=[me, q(me, d), rk, wk.n, k_more, k_less], rank=rk, more=k_more, less=k_less)
    a = wk.lu.get(pid) if wk.lu else None
    facts["lineup"] = a
    if a and a["top"]:
        facts["top"] = Fact("why", "top", weight=None, numbers=[a["top"]["pts"], me, q(me, d)], p=a["top"])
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
    F(Fact("allplay", kind, weight=70 if kind != "normal" else 38, numbers=rec_nums(ap) + [others], ap=ap,
           polarity="bad" if kind in ("gotaway", "winless") else "good" if kind in ("perfect", "deserved") else "neutral"))
    # playoff odds (regular season), the same numbers /api/insights gives for this week
    if g["type"] == "regular" and wk.week <= sv.reg_weeks:
        now = wk.odds()
        prev = wk.odds(wk.prev_weeks[-1]) if wk.prev_weeks else None
        if now and pid in now:
            o1 = now[pid]
            o0 = prev.get(pid) if prev else None
            if o1["clinched"] and not (o0 and o0["clinched"]):
                F(Fact("odds", "clinched" if result != "L" else "clinched_l", numbers=[], polarity="good"))
            elif o1["eliminated"] and not (o0 and o0["eliminated"]):
                st_ = sv.standings(wk.week)[pid]["record"]
                F(Fact("odds", "eliminated", numbers=rec_nums(st_), rec=rec_str(st_), polarity="bad"))
            elif o0 and abs(o1["playoff"] - o0["playoff"]) >= 0.15:
                p0s, p0v, _ = odds_bits(o0["playoff"], o0["clinched"], o0["eliminated"])
                p1s, p1v, am = odds_bits(o1["playoff"], o1["clinched"], o1["eliminated"])
                F(Fact("odds", "up" if o1["playoff"] > o0["playoff"] else "down", numbers=[p0v, p1v, _amnum(am)],
                       p0=p0s, p1=p1s, am=am, polarity="good" if o1["playoff"] > o0["playoff"] else "bad"))
            facts["odds_now"] = o1
            if not o1["clinched"] and not o1["eliminated"]:
                p1s, p1v, am = odds_bits(o1["playoff"])
                if am:
                    F(Fact("outlook", "", numbers=[p1v, _amnum(am)], p1=p1s, am=am, polarity="good" if o1["playoff"] >= 0.5 else "bad"))
    # streak
    seq = sv.results_seq(pid, wk.week)
    cur = S.streak_of(seq)
    prev_streak = S.streak_of(seq[:-1])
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
    run_k, run_dir = 0, None
    if hh["streak"] and hh["streak"][0] in "WL" and int(hh["streak"][1:]) >= 2:
        run_k, run_dir = int(hh["streak"][1:]), hh["streak"][0]
    F(Fact("h2h", "", numbers=rec_nums(r) + ([run_k] if run_k else []), r=r, run_k=run_k, run_dir=run_dir,
           weight=45 if sum(r.values()) >= 4 else 20))
    # records and milestones
    if recs["hi"] and me > recs["hi"][0]:
        F(Fact("record", "league_high", numbers=[me, recs["hi"][0]], prev=num(recs["hi"][0], 2), polarity="good"))
    elif recs["lo"] and me < recs["lo"][0]:
        F(Fact("record", "league_low", numbers=[me, recs["lo"][0]], prev=num(recs["lo"][0], 2), polarity="bad"))
    elif recs["scores"] and len(recs["scores"]) >= 20:
        rank_all = 1 + sum(1 for v in recs["scores"] if v > me)
        if rank_all <= 5:
            F(Fact("record", "all_time_top", numbers=[me, rank_all], rk=ordinal(rank_all), polarity="good", weight=90))
    if result == "W" and recs["margin"] is not None and m > recs["margin"]:
        F(Fact("record", "league_margin", numbers=[m_dec, recs["margin"]], prev=num(recs["margin"], 2), polarity="good"))
    mine = [x for x in recs["games"] if pid in (x["a"], x["b"])]
    if len(mine) >= 20:
        best = max(mine, key=lambda x: S.side(x, pid)[0])
        worst = min(mine, key=lambda x: S.side(x, pid)[0])
        if me > S.side(best, pid)[0]:
            F(Fact("record", "personal_best", numbers=[me, S.side(best, pid)[0], best["season"]],
                   prev=num(S.side(best, pid)[0], 2), ps=best["season"], polarity="good", weight=85))
        elif me < S.side(worst, pid)[0]:
            F(Fact("record", "personal_low", numbers=[me, S.side(worst, pid)[0], worst["season"]],
                   prev=num(S.side(worst, pid)[0], 2), ps=worst["season"], polarity="bad", weight=75))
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
        if label.endswith("place game"):
            F(Fact("playoff", "place_w" if result == "W" else "place_l", numbers=[], place=label.lower(), weight=60,
                   polarity="good" if result == "W" else "bad"))
        elif label == "Final":
            F(Fact("playoff", "champion" if result == "W" else "runner_up", numbers=[wk.season], weight=100,
                   polarity="good" if result == "W" else "bad"))
        elif result == "W":
            nxt = {"Quarterfinal": "semifinals", "Semifinal": "title game"}.get(label, "next round")
            F(Fact("playoff", "advance", numbers=[], next=nxt, weight=95, polarity="good"))
        else:
            F(Fact("playoff", "out", numbers=[], round=label.lower(), weight=95, polarity="bad"))
    elif g["type"] == "consolation":
        F(Fact("playoff", "consolation", numbers=[], weight=40))
    # a split title (lore co_champions): both champions say so in the title week; runner-up stays as Yahoo has it
    co = lg.co_champion(wk.season)
    if co and wk.week == sv.title_week() and pid in (co, sv.champion()):
        facts["list"][:] = [f for f in facts["list"] if not (f.type == "playoff" and f.kind in ("champion", "runner_up"))]
        F(Fact("playoff", "co_champion" if pid == co else "champion_split", numbers=[wk.season], weight=100, polarity="good"))
    # the champion's Belt: a one-liner for the holder once a season, and once per playoff run
    hb = lg.belt_as_of(wk.season, wk.week - 1)
    if pid in (hb["holder"], hb.get("co_holder")) and hb["holder_season"] and hb["holder_season"] < wk.season:
        kw_b = dict(hs=hb["holder_season"])
        if g["type"] == "regular":
            if wk.week == min(sv.final_weeks or [wk.week]):
                F(Fact("belt", "holder", numbers=[hb["holder_season"]], weight=30, **kw_b))
        else:
            post = [x["week"] for x in sv.games if x["type"] != "regular" and pid in (x["a"], x["b"])]
            if post and wk.week == min(post) and sv.round_label(g) != "Final":
                kind = "missed" if g["type"] == "consolation" else ("defend" if result == "W" else "fall")
                F(Fact("belt", kind, numbers=[hb["holder_season"]], weight=85,
                       polarity="good" if kind == "defend" else "bad", **kw_b))
    # upset (pregame win probability)
    if result == "W":
        wp, src = S.pregame_wp(lg, g, pid)
        if wp is not None and wp < S.UPSET_WP:
            ws_, wv, _ = odds_bits(wp)
            F(Fact("upset", "", numbers=[wv], wp=ws_, wpv=wp, src="Yahoo" if src == "yahoo" else "Elo", polarity="good"))
    # power movement
    pw = sv.power().get(wk.week, {}).get(pid)
    if pw and pw.get("prev_rank") and abs(pw["prev_rank"] - pw["rank"]) >= 3:
        F(Fact("power", "up" if pw["rank"] < pw["prev_rank"] else "down", numbers=[pw["prev_rank"], pw["rank"]],
               pr0=ordinal(pw["prev_rank"]), pr1=ordinal(pw["rank"]), polarity="good" if pw["rank"] < pw["prev_rank"] else "bad"))
    # rosters
    if a:
        best_b = a["best_bench"]
        opt_s = num(a["optimal"], d)
        left = dgap(a["optimal"], me, d)
        if result == "L" and a["optimal"] > op and best_b:
            by = dgap(a["optimal"], op, d)
            F(Fact("optimal", "would_have_won", numbers=[a["optimal"], op, left, best_b["pts"], by, q(op, d)],
                   opt=opt_s, left=num(left, d), bp=best_b["name"], bpp=num(best_b["pts"], 2), by=num(by, d), polarity="bad"))
        elif left >= 20 and best_b:
            ev = S.half_pct(a["efficiency"] or 0)
            evs = S.share_pct(a["efficiency"] or 0)
            F(Fact("optimal", "left_lots", numbers=[left, best_b["pts"], ev, _amnum(evs)], left=num(left, d), bp=best_b["name"],
                   bpp=num(best_b["pts"], 2), eff=evs, polarity="bad", weight=60))
        elif a["efficiency"] and a["efficiency"] >= 0.9999 and result == "W":
            F(Fact("optimal", "perfect", numbers=[100], polarity="good", weight=45))
        dud = a["dud"]
        if dud and dud["pts"] < 5 and dud is not a["top"]:
            dk = "zero" if dud["pts"] == 0 else "neg" if dud["pts"] < 0 else "low"
            F(Fact("dud", dk, numbers=[dud["pts"]], dp=dud["name"], dpos=posf(dud["pos"]), dpp=num(dud["pts"], 2), polarity="bad"))
        # a starter hurt during the game (Rotoworld's injury news): one per paragraph, the other side's first
        mine, theirs = hurt_starters(wk, pid), hurt_starters(wk, opp)
        for kind, hit, w_ in (("opp_hurt_" + ("w" if result == "W" else "l"), theirs, 62),
                              ("own_hurt_" + ("w" if result == "W" else "l"), mine, 50 if result == "W" else 58)):
            if hit and result in ("W", "L"):
                pl, it = hit[0]
                F(Fact("injury", kind, weight=w_, numbers=[pl["pts"]], p=pl["name"], pos=posf(pl["pos"]), pp=num(pl["pts"], 2),
                       hurt=_hurt_phrase(it), polarity="bad" if kind in ("opp_hurt_w", "own_hurt_l") else "good"))
        fav = yff_lore_nfl(wk.mlore(pid).get("favorite_team"))
        if fav:
            mine = [pl for pl in a["starters"] if str(pl.get("nfl") or "").upper() in fav[2]]
            if mine:
                pl = max(mine, key=lambda x: x["pts"])
                kind = "good" if pl["pts"] >= 15 else "bad" if pl["pts"] < 5 else None
                if kind:
                    F(Fact("fav", kind, numbers=[pl["pts"]], p=pl["name"], pp=num(pl["pts"], 2), team=fav[1],
                           polarity="good" if kind == "good" else "bad"))
        acq = S.acquisitions(lg, wk.season, wk.week, pid)
        adds = [(pl["pts"], pl, acq[pl["key"]]) for pl in a["starters"] if pl["key"] in acq and pl["pts"] >= 8]
        if adds:
            pp, pl, (fw, how) = max(adds, key=lambda x: x[0])
            F(Fact("waiver", "", numbers=[pp, fw], wp=pl["name"], wpp=num(pp, 2), fw=fw,
                   how={"add": "pickup", "trade": "trade pickup"}.get(how, "pickup"), polarity="good"))
        draft = lg.roster_extra(wk.season, "draft")
        if draft:
            rounds = {x["player_key"]: x["round"] for x in draft if x.get("team_key") == sv.team_key.get(pid) and x.get("round")}
            booms = [(pl["pts"], pl, rounds[pl["key"]]) for pl in a["starters"] if pl["key"] in rounds and rounds[pl["key"]] >= 8 and pl["pts"] >= 18]
            busts = [(pl["pts"], pl, rounds[pl["key"]]) for pl in a["starters"] if pl["key"] in rounds and rounds[pl["key"]] <= 2 and pl["pts"] < 6]
            if booms:
                pp, pl, r_ = max(booms, key=lambda x: x[0])
                F(Fact("draft", "boom", numbers=[pp, r_], r=r_, dp2=pl["name"], dpp2=num(pp, 2), polarity="good"))
            elif busts:
                pp, pl, r_ = min(busts, key=lambda x: x[0])
                F(Fact("draft", "bust", numbers=[pp, r_], r=r_, dp2=pl["name"], dpp2=num(pp, 2), polarity="bad"))
    # the Plate
    pname = lg.plate_name()
    pk = {"pm": S.plate_mid(pname), "pc": pname, "pb": plate_bare(pname)}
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
        now = wk.odds()
        prev = wk.odds(wk.prev_weeks[-1]) if wk.prev_weeks else None
        if now and pid in now and not flags.get(pid, (False, False))[0] and not sv.reg_final(wk.week):
            o1 = now[pid]
            l1 = o1["last"]
            o0 = prev.get(pid) if prev else None
            l0 = o0["last"] if o0 else None
            if (l0 is not None and abs(l1 - l0) >= 0.15) or l1 >= 0.5:
                kind = "high" if l0 is None or abs(l1 - l0) < 0.15 else ("up" if l1 > l0 else "down")
                p1s, p1v, am = odds_bits(l1, o1.get("plate_clinched"), o1.get("plate_safe"))
                nums = [p1v, _amnum(am)]
                extra = {}
                if l0 is not None:
                    p0s, p0v, _ = odds_bits(l0, o0.get("plate_clinched"), o0.get("plate_safe"))
                    nums.append(p0v)
                    extra["p0"] = p0s
                F(Fact("plate_odds", kind, numbers=nums, p1=p1s, am=am, polarity="bad" if kind != "down" else "good", **extra, **pk))
        held = lg.plate_as_of(wk.season, wk.week)
        if held["holder"] == pid and not held["decided"] and held["holder_season"]:
            losses = [w for w in sv.reg_final_weeks if w <= wk.week and pid in sv.score.get(w, {})
                      and S.side(sv.opp[w][pid], pid)[0] < S.side(sv.opp[w][pid], pid)[2]]
            if result == "L" and wk.week in losses[:2]:
                F(Fact("plate_holder", "", numbers=[held["holder_season"], me, q(me, d)], hs=held["holder_season"], polarity="bad", **pk))
    # this season's purse (current season only)
    pu = lg.purse(wk.season)
    if pu and pu["payouts"]:
        first = pu["payouts"][0]
        pk2 = {"first": money(first), "pot": money(pu["pot"]) if pu["pot"] else ""}
        last_week = max(sv.final_weeks) if sv.final_weeks else 0
        if pu["results"] and wk.week == last_week:
            for r_ in pu["results"]:
                if r_["pid"] == pid and r_["amount"]:
                    F(Fact("purse", "won", numbers=[r_["amount"], r_["place"]], amt=money(r_["amount"]),
                           place=ordinal(r_["place"]), place_cap=ordinal(r_["place"]), polarity="good", **pk2))
        elif g["type"] == "playoffs" and result == "W":
            alive = sv.playoff_teams_actual() - {(x["a"] if x["ap"] < x["bp"] else x["b"]) for x in sv.games
                                                 if x["type"] == "playoffs" and x["week"] <= wk.week}
            if pid in alive:
                nxt = _next_game(wk, pid)
                if nxt and sv.round_label(nxt) == "Final" and len(pu["payouts"]) > 1:
                    F(Fact("purse", "final", numbers=[first, pu["payouts"][1]], second=money(pu["payouts"][1]), polarity="good", **pk2))
                else:
                    F(Fact("purse", "alive", numbers=[first] + ([pu["pot"]] if pu["pot"] else []), polarity="good", **pk2))
    # standing, luck, margin, trend, Elo and other color (M)
    if g["type"] == "regular":
        order = sv.seed_order(wk.week)
        st = sv.standings(wk.week)[pid]["record"]
        pos = order.index(pid) + 1
        F(Fact("standing", "", numbers=rec_nums(st) + [pos], rec=rec_str(st), pos=ordinal(pos)))
        lt = sv.luck_table(wk.week)
        lk = lt[pid]["luck"]
        if abs(lk) >= 1.0 and wk.week >= 4:
            ranked = sorted(lt, key=lambda p_: -lt[p_]["luck"] if lk > 0 else lt[p_]["luck"])
            lr = ranked.index(pid) + 1
            F(Fact("luck", "lucky" if lk > 0 else "unlucky", numbers=[abs(lk), lr], lk=num(abs(lk)),
                   lrp=(("highest" if lk > 0 else "lowest") if lr == 1 else ordinal(lr) + ("-highest" if lk > 0 else "-lowest")),
                   polarity="good" if lk < 0 else "neutral"))
    if result == "W" and len(wk.games) >= 3:
        margins = sorted((abs(x["ap"] - x["bp"]) for x in wk.games), reverse=True)
        mr = 1 + sum(1 for x in margins if x > m)
        if mr <= 2 and m >= 15:
            F(Fact("margin", "", numbers=[m_dec, mr], mrp="biggest" if mr == 1 else ordinal(mr) + "-biggest", polarity="good"))
    mine_season = [sv.score[w][pid] for w in sv.final_weeks if w <= wk.week and pid in sv.score[w]]
    if len(mine_season) >= 6:
        l3 = sum(mine_season[-3:]) / 3
        avg = sum(mine_season) / len(mine_season)
        if abs(l3 - avg) >= 8:
            F(Fact("trend", "up" if l3 > avg else "down", numbers=[l3, avg, 3], l3=num(l3), avg=num(avg),
                   polarity="good" if l3 > avg else "bad"))
    if wk.median is not None:
        dm = dgap(me, wk.median, d)
        if abs(dm) >= 1:
            F(Fact("median", "above" if dm > 0 else "below", numbers=[wk.median, abs(dm), me], med=num(wk.median, d), d=num(abs(dm), d),
                   polarity="good" if dm > 0 else "bad"))
    ork = wk.rank[opp]
    if ork <= 3 and result == "L":
        F(Fact("opp", "high", numbers=[op, q(op, d), ork, wk.n], ork=ordinal(ork), orkp="best" if ork == 1 else ordinal(ork) + "-best", N=wk.n))
    elif ork >= wk.n - 2 and result == "W":
        F(Fact("opp", "low", numbers=[op, q(op, d), ork, wk.n], ork=ordinal(ork), N=wk.n))
    cr = lg.career_record(pid, (wk.season, wk.week))
    if sum(cr.values()) >= 10:
        F(Fact("career", "", numbers=rec_nums(cr), cw=cr["w"], cl=cr["l"], ct=f"-{cr['t']}" if cr["t"] else ""))
    wp0, src0 = S.pregame_wp(lg, g, pid)
    if wp0 is not None and src0 == "yahoo" and not (result == "W" and wp0 < S.UPSET_WP):
        s_, v_, _ = odds_bits(wp0)
        F(Fact("pregame", "", numbers=[v_], wp=s_))
    proj0 = g.get("ap_proj") if g["a"] == pid else g.get("bp_proj")
    if proj0:
        d0 = dgap(me, proj0, d)
        kw0 = dict(proj=num(proj0, d), d=num(abs(d0), d), sd=signed(d0, d), ab="above" if d0 > 0 else "below")
        if abs(d0) >= 15:
            F(Fact("projection", "", numbers=[proj0, abs(d0), me], pv="delivered" if d0 > 0 else "managed",
                   polarity="good" if d0 > 0 else "bad", **kw0))
        elif abs(d0) >= Decimal("0.5"):
            F(Fact("projected", "", numbers=[proj0, abs(d0), me], **kw0))
    mine_all = [sv.score[w][pid] for w in sv.final_weeks if w <= wk.week and pid in sv.score.get(w, {})]
    if len(mine_all) >= 3:
        srk = 1 + sum(1 for v in mine_all if v > me)
        F(Fact("season_rank", "", numbers=[me, srk, len(mine_all)],
               srk="best" if srk == 1 else ("worst" if srk == len(mine_all) else ordinal(srk) + "-best"), g=len(mine_all)))
    avg = lg.week_avg(wk.season, wk.week)
    if avg:
        da = dgap(me, avg, d)
        if abs(da) >= 1:
            F(Fact("league", "", numbers=[avg, abs(da), me], avg=num(avg, d), d=num(abs(da), d), ab="above" if da > 0 else "below"))
    elo = lg.elo_as_of(wk.season, wk.week)
    if pid in elo:
        active = [p_ for p_ in sv.pids if p_ in elo]
        er = 1 + sum(1 for p_ in active if elo[p_] > elo[pid])
        F(Fact("elo", "", numbers=[q(elo[pid], 0), er], elo=num(elo[pid], 0), er=ordinal(er)))
    return facts


def _amnum(am):
    """The number inside an American odds string ('−117' -> 117)."""
    digits = re.sub(r"[^\d]", "", am or "")
    return int(digits) if digits else 0


# --------------------------------------------------------------------------- rendering one manager's facts

def _kw(base, f):
    kw = dict(base)
    kw.update({k: x for k, x in f.data.items() if isinstance(x, (str, int, float))})
    return kw


def h2h_options(wk, n, o, r, run_k, run_dir):
    """Self-contained series sentences, from n's side."""
    w, l, t = r["w"], r["l"], r["t"]
    tt = f"-{t}" if t else ""
    out = []
    if run_k >= 2:
        if run_dir == "W":
            out += [f"{n} has won {run_k} straight against {o} and is {w}-{l}{tt} all-time.",
                    f"{n} has beaten {o} {run_k} times in a row; the series stands {w}-{l}{tt}."]
        else:
            out += [f"{n} has lost {run_k} straight to {o} and is {w}-{l}{tt} all-time.",
                    f"{o} has won {run_k} straight in this series; {n} is {w}-{l}{tt} all-time."]
    if w > l:
        out += [f"{n} leads the all-time series with {o} {w}-{l}{tt}.", f"{n} is {w}-{l}{tt} against {o} all-time.",
                f"Against {o}, {n} is now {w}-{l}{tt} all-time."]
    elif w < l:
        out += [f"{n} trails the all-time series with {o} {w}-{l}{tt}.", f"{n} is {w}-{l}{tt} against {o} all-time.",
                f"{o} still holds a {l}-{w}{tt} edge over {n} all-time."]
    else:
        out += [f"{n} and {o} are level at {w}-{l}{tt} all-time.", f"The all-time series between {n} and {o} is even at {w}-{l}{tt}."]
    if wk.tone in HARSH:
        if w > l and w - l < 3 and w < 2 * l:
            out = [f"{n} leads {o} just {w}-{l}{tt} all-time, which {n} will round up to total domination.",
                   f"{n} is {w}-{l}{tt} against {o} all-time; {o} keeps it close and keeps losing anyway."] + out
        elif w < l and l - w < 3 and l < 2 * w:
            out = [f"{n} trails {o} {w}-{l}{tt} all-time and is running out of ways to explain it.",
                   f"{o} holds a {l}-{w}{tt} edge over {n} all-time, and {n} keeps feeding it."] + out
        elif w > l:
            out = [f"{n} owns {o}: {w}-{l}{tt} all-time, and {o} has stopped pretending it's a rivalry.",
                   f"{n} is {w}-{l}{tt} against {o} all-time, which makes {o} less a rival than a customer.",
                   f"{o} is {l}-{w}{tt} against {n} all-time, less a rivalry than a subscription."] + out
        elif w < l:
            out = [f"{n} is {w}-{l}{tt} against {o} all-time and still acts like this is a rivalry.",
                   f"{o} owns {n}, {l}-{w}{tt} all-time, and everyone in the league knows it.",
                   f"{n} trails {o} {w}-{l}{tt} all-time. At some point it's a pattern, not bad luck."] + out
        else:
            out = [f"{n} and {o} are {w}-{l}{tt} all-time: two managers equally unable to separate themselves.",
                   f"{n} vs. {o} is dead even at {w}-{l}{tt}, a rivalry with no winner and plenty of losing."] + out
    elif wk.kit:
        jab = (f", and {o} has heard about it." if w > l else f", so {o} keeps the bragging rights." if w < l else ", which settles nothing.")
        out = [f"{n} is {w}-{l}{tt} against {o} all-time" + jab] + out
    elif wk.tone == "hype":
        out = [f"{n} is {w}-{l}{tt} all-time against {o}!"] + out
    return out


def render_fact(wk, pid, f, base):
    """The fact as a sentence in this week's voice, or None when its phrasings are used up."""
    v, kw = wk.voice, _kw(base, f)
    fam = f"{f.type}-{f.kind}"

    def R(tpls):
        return v.pick(fam, tpls, pid, lambda t: _fmt(t, **kw))
    if f.type == "allplay":
        ap = f.data["ap"]
        kw.update(w=ap["w"], l=ap["l"], tt=f"-{ap['t']}" if ap["t"] else "", N1=wk.n - 1)
        return R(ALLPLAY[f.kind])
    if f.type == "h2h":
        return v.pick(fam, h2h_options(wk, base["n"], base["o"], f.data["r"], f.data["run_k"], f.data["run_dir"]), pid)
    if f.type in ("record", "playoff"):
        kw.setdefault("season", wk.season)
    table = {"odds": ODDS, "streak": STREAK, "record": RECORD, "playoff": PLAYOFF, "belt": BELT, "power": POWER,
             "optimal": OPTIMAL, "dud": DUD, "draft": DRAFT, "luck": LUCK, "median": MEDIAN, "opp": OPP, "trend": TREND,
             "plate_odds": PLATE_ODDS, "purse": PURSE, "injury": INJURY}
    if f.type == "fav":
        return R(FAV[f.kind])
    flat = {"outlook": OUTLOOK, "upset": UPSET, "waiver": WAIVER, "projection": PROJ, "standing": STANDING,
            "margin": MARGIN, "career": CAREER, "projected": PROJECTED, "season_rank": SEASON_RANK, "league": LEAGUE,
            "pregame": PREGAME, "elo": ELO, "plate_clinched": PLATE_CLINCHED, "plate_escape": PLATE_ESCAPE,
            "plate_holder": PLATE_HOLDER}
    if f.type in table:
        return R(table[f.type].get(f.kind, {}))
    if f.type in flat:
        return R(flat[f.type])
    return None


def _lead(wk, pid, facts):
    b = dict(facts["base"])
    nick = wk.nickname(pid)
    if nick:
        b["n"] = nick
        facts["nick"] = nick
    v, m, g = wk.voice, facts["margin"], facts["game"]
    po = g["type"] != "regular"
    if po:
        label = wk.sv.round_label(g)
        label = "title game" if label == "Final" else "consolation bracket" if label == "Consolation" else label.lower()
        b.update(label=label, label_cap=cap1(label))
    res = facts["result"]
    if res == "T":
        tpls, verbs, vls = LEAD_T, [""], [""]
    elif res == "W":
        tpls, verbs, vls = (LEAD_PO_W if po else LEAD_W), verb_win(m), verb_loss(m)
    else:
        tpls, verbs, vls = (LEAD_PO_L if po else LEAD_L), verb_loss(m), verb_win(m)
    # each lead template once a week (a different verb doesn't make it a different line), then any fresh rendering
    tl = v.options(tpls)
    order = list(range(len(tl)))
    random.Random(f"{v.base}-lead-{res}-{po}-{pid}").shuffle(order)
    text = None
    for strict in (True, False):
        for i in order:
            key = "tpl|" + tl[i]
            if strict and key in wk.book.used:
                continue
            for vb in verbs:
                t = _fmt(tl[i], **dict(b, v=vb, vl=vls[0]))
                if t and wk.book.claim(an_fix(t)):
                    text = t
                    wk.book.used.add(key)
                    break
            if text:
                break
        if text:
            break
    if not text:
        word = {"W": "beat", "L": "lost to", "T": "tied"}[res]
        ws, ls = (b["s"], b["os"]) if res != "L" else (b["os"], b["s"])
        text = f"{b['n']} ({b['t']}) {word} {b['o']}, {ws}-{ls}."
        v.book.claim(text)
    kick = (KICK_W if res == "W" else KICK_L if res == "L" else {}).get(wk.tone) if not wk.kit else None
    if kick and "box score" not in text and "Do the math" not in text and not po:
        k = v.pick(f"kick-{res}-{margin_band(m)}", kick[margin_band(m)], pid)
        if k:
            text += " " + k
    return text


def _why(wk, pid, facts):
    """Why it happened: the top performer (with rosters) or where the score ranked (matchup data only)."""
    b = dict(facts["base"])
    v = wk.voice
    if facts.get("top") and facts["result"] != "T":
        p = facts["top"].data["p"]
        b.update(p=p["name"], pos=posf(p["pos"]), pp=num(p["pts"], 2))
        tpl = WHY_TOP_R if facts["result"] == "W" else WHY_LOSER_R
        t = v.pick("why-r-" + facts["result"], tpl, pid, lambda x: _fmt(x, **b))
        if t:
            return t, facts["top"]
    f = facts["rank"]
    rk, n = f.data["rank"], wk.n
    band = "top" if rk == 1 else "bottom" if rk == n else "high" if rk <= max(2, n // 3) else "low" if rk > n - max(2, n // 3) else "mid"
    k = f.data["more"] if band in ("high", "bottom") else f.data["less"]
    b.update(rk=ordinal(rk), N=n, k=k, kw=NUMWORDS.get(k, str(k)), ks="s" if k != 1 else "")
    facts["why_band"] = band
    t = v.pick("why-" + band, WHY_RANK[band], pid, lambda x: _fmt(x, **b))
    if not t:
        t = v.pick("why-any", WHY_ANY, pid, lambda x: _fmt(x, **b)) or _fmt(WHY_ANY[0], **b)
    return t, f


def _contrast(wk, pid, facts, used_types):
    """Winners get a 'but' (with a number or a spelled-out count); losers get a silver lining."""
    b = dict(facts["base"])
    v, sv, g = wk.voice, wk.sv, facts["game"]
    rec = sv.standings(wk.week)[pid]["record"] if g["type"] == "regular" else None
    o1 = facts.get("odds_now")
    a = facts.get("lineup")
    ap = wk.allplay[pid]
    rk = wk.rank[pid]
    band = facts.get("why_band")
    d = facts["d"]
    opts = []  # (kind, extra format values, numbers, variant indexes or None)
    if facts["result"] == "W":
        if g["type"] == "consolation":
            opts.append(("cons", {}, [0], None))
        elif g["type"] == "playoffs" and sv.bracket_size > 1:
            left = (len(bin(sv.bracket_size)) - 3) - (g["week"] - sv.playoff_start) - 1
            if left > 0:
                opts.append(("po", dict(kw=NUMWORDS.get(left, str(left)), ks="s" if left != 1 else ""), [left], None))
        if ap["w"] <= (wk.n - 1) * 0.4 and "allplay" not in used_types:
            opts.append(("gotaway", dict(w=ap["w"], l=ap["l"]), rec_nums(ap), None))
        if a and "optimal" not in used_types:
            left = dgap(a["optimal"], facts["me"], d)
            if left >= 15:
                opts.append(("left", dict(left=num(left, d)), [left], None))
        if g["type"] == "regular":
            if rk > wk.n // 2 and band not in ("low", "mid", "bottom"):
                opts.append(("rank", dict(rk=ordinal(rk)), [facts["me"], rk], None))
            if rec and S.win_pct(rec) < 0.5 and "standing" not in used_types:
                opts.append(("record", dict(rec=rec_str(rec)), rec_nums(rec), None))
            if o1 and 0 < o1["playoff"] < 0.5 and not o1["eliminated"] and "outlook" not in used_types and "odds" not in used_types:
                s_, v_, _ = odds_bits(o1["playoff"])
                opts.append(("odds", dict(p1=s_), [v_], None))
        if facts["margin"] < 5:
            opts.append(("close", {}, [facts["margin"]], None))
        if g["type"] == "regular" and "standing" not in used_types:
            ahead = sv.seed_order(wk.week).index(pid)
            if ahead:
                opts.append(("ahead", dict(kw=NUMWORDS.get(ahead, str(ahead))), [ahead], [0, 1] if ahead == 1 else [2, 3]))
        if rk > 1 and band not in ("high", "mid", "low"):
            opts.append(("more", dict(kw=NUMWORDS.get(rk - 1, str(rk - 1)), ks="s" if rk - 1 != 1 else ""), [rk - 1], None))
        opts.append(("one", {}, [1, facts["margin"]], None))
        table, prefix = (wk.kit.ROAST_BUT if wk.kit else BUT), "but"
    elif facts["result"] == "L":
        if ap["w"] >= (wk.n - 1) / 2 and "allplay" not in used_types:
            opts.append(("allplay", dict(w=ap["w"]), [ap["w"]], None))
        if rk <= wk.n // 2 and band not in ("top", "high", "mid"):
            opts.append(("rank", dict(rk=ordinal(rk)), [facts["me"], rk], None))
        if o1 and 0.5 <= o1["playoff"] and not o1["clinched"] and "odds" not in used_types and "outlook" not in used_types:
            s_, v_, _ = odds_bits(o1["playoff"])
            opts.append(("odds", dict(p1=s_), [v_], None))
        if rec and S.win_pct(rec) >= 0.6 and "standing" not in used_types:
            opts.append(("record", dict(rec=rec_str(rec)), rec_nums(rec), None))
        opts.append(("slate", {}, [], None))
        table, prefix = (wk.kit.ROAST_LINING if wk.kit else LINING), "lining"
    else:
        return None, None
    for kind, extra, nums, idx in opts:
        if wk.kit and kind == "ahead":
            tpls = table["ahead_one" if idx == [0, 1] else "ahead_many"]
        else:
            tpls = table[kind] if idx is None else [table[kind][i] for i in idx]
        kw = dict(b, **extra)
        t = v.pick(f"{prefix}-{kind}", tpls, pid, lambda x: _fmt(x, **kw))
        if t:
            return t, Fact("contrast", f"{prefix}-{kind}", weight=None, numbers=nums)
    return None, None


FWD_REMATCH = ["{n} and {o2} meet again in Week {nw}.", "A rematch with {o2} comes next, in Week {nw}.",
               "Week {nw} brings {o2} right back for {n}.", "{n} sees {o2} again in Week {nw}."]
FWD_REMATCH_PO = ["{n} and {o2} meet again in the {round}.", "A rematch with {o2} comes next, in the {round}.",
                  "Next for {n}: {o2} again, this time in the {round}.", "The {round} brings {o2} right back for {n}."]
FWD_IDLE = ["{n} sits out Week {nw} before the consolation bracket.", "{n} has Week {nw} off, then the consolation bracket.",
            "A week off for {n}, then consolation games.", "{n} waits a week for the consolation bracket.",
            "{n} is idle in Week {nw}, with consolation games after that.", "No game for {n} in Week {nw}; the consolation bracket follows.",
            "{n} gets Week {nw} off before playing for pride.", "The schedule gives {n} Week {nw} off, then a consolation game."]
FWD_UNKNOWN = ["{n} plays again in Week {nw}.", "Week {nw} is next for {n}.", "{n} is back in action in Week {nw}."]


def _series_phrases(n, o2, r):
    w, l, t = r["w"], r["l"], r["t"]
    tt = f"-{t}" if t else ""
    if w > l:
        return [f"{n} leads that series {w}-{l}{tt}", f"{n} is {w}-{l}{tt} against {o2} all-time", f"{n} holds a {w}-{l}{tt} edge"]
    if w < l:
        return [f"{n} trails that series {w}-{l}{tt}", f"{n} is {w}-{l}{tt} against {o2} all-time",
                f"{o2} holds a {l}-{w}{tt} edge in that series"]
    return [f"that series is even at {w}-{l}{tt}", f"{n} and {o2} are level at {w}-{l}{tt} all-time",
            f"neither side leads that series, at {w}-{l}{tt}"]


def _forward(wk, pid, facts):
    """The next game: only the week right after this one, a first-round bye, or the end of the season."""
    b = dict(facts["base"])
    v, sv = wk.voice, wk.sv
    nw = wk.week + 1
    g2 = _next_game(wk, pid)
    if g2:
        _, opp2, _, _, _ = S.side(g2, pid)
        r = wk.lg.h2h(pid, opp2, (wk.season, wk.week))["record"]
        b.update(o2=wk.name(opp2), t2=wk.team(opp2), nw=nw)
        nums = [nw] + rec_nums(r)
        if opp2 == facts["opp"]:
            lbl = sv.round_label(g2)
            rnd = "title game" if lbl == "Final" else lbl.lower()
            tpls = FWD_REMATCH_PO if g2["type"] != "regular" else FWD_REMATCH
            t = v.pick("fwd-rematch", tpls, pid, lambda x: _fmt(x, **dict(b, round=rnd)))
            return t, Fact("forward", "rematch", weight=None, numbers=[nw])
        if sum(r.values()) == 0:
            t = v.pick("fwd-first", FWD_FIRST, pid, lambda x: _fmt(x, **b))
            if not t:
                combos = [cap1(_fmt(x, **b)) + ", " + y + "." for x in FWD_FIRST_A for y in FWD_FIRST_B]
                t = v.pick("fwd-first-c", combos, pid)
            return t, Fact("forward", "first", weight=None, numbers=nums)
        phrases = _series_phrases(b["n"], b["o2"], r)
        lbl = sv.round_label(g2)
        if g2["type"] == "playoffs" or lbl in ("Third-place game", "Fifth-place game"):
            rnd = "title game" if lbl == "Final" else lbl.lower()
            intros = [_fmt(x, **dict(b, round=rnd, round_cap=cap1(rnd), series="{series}")) for x in v.options(FWD_PLAYOFF)]
            kind = "playoff"
        else:
            intros = [_fmt(x, **dict(b, series="{series}")) for x in v.options(FWD_INTRO)]
            kind = "next"
        cands = []
        for i in intros:
            for ph in phrases:
                c = i.replace("{series}", ph)
                cands.append(c[:1].upper() + c[1:])
        t = v.pick("fwd-" + kind, cands, pid)
        if not t:
            src = FWD_PLAYOFF if kind == "playoff" else FWD_INTRO
            more = [_fmt(x, **dict(b, round=rnd, round_cap=cap1(rnd), series="{series}") if kind == "playoff" else dict(b, series="{series}"))
                    for x in v.fallback(src)]
            cands = [cap1(i.replace("{series}", ph)) for i in more for ph in phrases]
            t = v.pick("fwd-" + kind + "-more", cands, pid)
        return t, Fact("forward", kind, weight=None, numbers=nums)
    after = _bye_next(wk, pid)
    if after:
        t = v.pick("fwd-bye", FWD_BYE, pid, lambda x: _fmt(x, **dict(b, after=after)))
        return t, Fact("forward", "bye", weight=None, numbers=[])
    later = [x for x in sv.games + sv.upcoming if x["week"] > nw and pid in (x["a"], x["b"])]
    if later:
        t = v.pick("fwd-idle", FWD_IDLE, pid, lambda x: _fmt(x, **dict(b, nw=nw)))
        return t, Fact("forward", "idle", weight=None, numbers=[nw])
    if not sv.finished and wk.week < sv.reg_weeks:
        t = v.pick("fwd-unknown", FWD_UNKNOWN, pid, lambda x: _fmt(x, **dict(b, nw=nw)))
        return t, Fact("forward", "unknown", weight=None, numbers=[nw])
    if not sv.finished and wk.week == sv.reg_weeks and sv.reg_final(wk.week):
        seed = sv.seeds_final().get(pid)
        if seed and seed <= sv.spots:
            t = v.pick("fwd-bracket", FWD_BRACKET, pid, lambda x: _fmt(x, **dict(b, seed=seed)))
            return t, Fact("forward", "bracket", weight=None, numbers=[seed])
    cands = [_fmt(a_, **dict(b, season=wk.season)) + ", " + b_ + "." for a_ in FWD_OVER_A for b_ in FWD_OVER_B]
    t = v.pick("fwd-over", cands, pid)
    return t, Fact("forward", "over", weight=None, numbers=[wk.season])


SEASON_LINE = {"broadcast": ["{n} is {rec} with {pf} points for this season.", "{n}'s season line reads {rec} and {pf} points for."],
               "hype": ["{n} is {rec} on the season with {pf} points scored!"],
               "analyst": ["{n}'s season to date: {rec}, {pf} points for."],
               "roast": ["{n}'s season so far: {rec}, {pf} points for. Make of that what you will."]}
SEASON_PF = {"broadcast": ["{n} has scored {pf} points this season.", "{n}'s points for on the season: {pf}."],
             "hype": ["{n} has {pf} points on the season and counting!"], "analyst": ["{n}'s season points for: {pf}."],
             "roast": ["{n} has {pf} points this season, for the record."]}
CLOSERS = {"broadcast": ["Plenty to talk about at the next tailgate.", "The story of this season is still being written.",
                         "Another chapter in the league's long history.", "The group chat has material for days."],
           "hype": ["Buckle up, because this league never gets boring!", "Stay tuned, this one's got legs!", "What a week to be watching!"],
           "analyst": ["The rest of the week's data is in the tables.", "The full league picture is below.", "The power rankings below add context."],
           "roast": ["File this one under 'developing story'.", "The group chat will have opinions.", "Somebody screenshot this."]}


# --------------------------------------------------------------------------- trash talk: the joke pools

JAB_BLOCKS = 5  # a manager's candidates for a pool rotate through 5 disjoint blocks: no repeat within 4 weeks
_PERMS = {}


def _segments(wk, pool):
    """A pool's line ranges, tried in order: the brutal voice's own lines first, then the harsh backups."""
    n = len(wk.kit.JABS[pool])
    split = (getattr(wk.kit, "JAB_SPLIT", None) or {}).get(pool)
    return [(0, split), (split, n)] if split and split < n else [(0, n)]


def _perm(wk, pool, key, seg=(0, None)):
    k = (wk.tone, pool, key, seg)
    if k not in _PERMS:
        a, b = seg[0], seg[1] if seg[1] is not None else len(wk.kit.JABS[pool])
        order = list(range(a, b))
        random.Random(f"jab-{pool}-{key}" + (f"-{a}" if a else "")).shuffle(order)
        _PERMS[k] = order
    return _PERMS[k]


def pick_jab(wk, pool, key, kw, nums, pids=(), slot=1, weight=1):
    """One joke from a pool for `key` (a manager, or a league-wide spot): from this week's block of that key's
    shuffled pool, not used yet this week, phrased differently from everything else in the recap."""
    lines = wk.kit.JABS.get(pool) or []
    if not lines:
        return None
    for seg in _segments(wk, pool):
        perm = _perm(wk, pool, key, seg)
        size = max(1, len(perm) // JAB_BLOCKS)
        start = (wk.g % JAB_BLOCKS) * size
        for k in range(size):
            i = perm[(start + k) % len(perm)]
            jid = f"{pool}.{i}"
            if jid in wk.jokes:
                continue
            t = _fmt(lines[i], **kw)
            if not t or wk.banned_hit(pids, t) or not wk.book.claim(an_fix(t)):
                continue
            wk.jokes.add(jid)
            consts = [int(x) for x in re.findall(r"\d+", re.sub(r"\{\w+\}", " ", lines[i]))]  # "0 for 1" is part of the joke
            f = Fact("jab", jid, weight=weight, numbers=list(nums) + consts)
            f.slot, f.text = slot, t
            return f
    return None


def _series(facts):
    h = next((f for f in facts["list"] if f.type == "h2h"), None)
    if not h:
        return None
    r = h.data["r"]
    n = r["w"] + r["l"] + r["t"]
    if n >= 6 and abs(r["w"] - r["l"]) >= 3:
        return ("series_own" if r["w"] > r["l"] else "series_owned"), r, n
    return None


def _jab_kw(wk, pid, facts, pool):
    """Format values and numbers for a pool, or None when this paragraph lacks what the pool's lines need."""
    b = facts["base"]
    kw = dict(n=b["n"], o=b["o"], m=b["m"], s=b["s"], os=b["os"], pm=S.plate_mid(wk.lg.plate_name()), pb=plate_bare(wk.lg.plate_name()))
    nums = list(facts["lead"].numbers)
    by = {}
    for f in facts["list"]:
        by.setdefault(f.type, f)
    if pool in ("w_lucky", "l_unlucky"):
        ap = wk.allplay[pid]
        kw.update(w=ap["w"], l=ap["l"])
        nums += rec_nums(ap) + [wk.n - 1]
    elif pool.startswith("series"):
        sr = _series(facts)
        if not sr:
            return None
        kw.update(w=sr[1]["w"], l=sr[1]["l"])
        nums += rec_nums(sr[1]) + [sr[2]]
    elif pool.startswith("streak"):
        f = by.get("streak")
        if not f or "k" not in f.data:
            return None
        kw["k"] = f.data["k"]
        nums += f.numbers
    elif pool.startswith("bench"):
        f = by.get("optimal")
        if not f or "left" not in f.data:
            return None
        kw.update(left=f.data["left"], bp=f.data["bp"])
        nums += f.numbers
    elif pool == "dud":
        f = by.get("dud")
        if not f:
            return None
        kw["dp"] = f.data["dp"]
        nums += f.numbers
    elif pool.startswith("proj"):
        f = by.get("projection") or by.get("projected")
        if not f:
            return None
        kw["d"] = f.data["d"]
        nums += f.numbers
    return kw, nums


def _title_role(facts):
    """'champion' or 'runner_up' when this paragraph is about the title game, else None."""
    kinds = {f.kind for f in facts["list"] if f.type == "playoff"}
    return "champion" if kinds & {"champion", "co_champion", "champion_split"} else "runner_up" if "runner_up" in kinds else None


def _primary_pools(wk, pid, facts):
    res, m, g = facts["result"], facts["margin"], facts["game"]
    out = []
    role = _title_role(facts)
    if role:   # the title game: jokes about the title, never "next week" or the schedule
        out = [role]
        if role == "champion":
            return out + [p for p, c in (("w_blowout", m >= 40), ("w_close", m < 3)) if c]
        return out + [p for p, c in (("l_blowout", m >= 40), ("l_close", m < 3)) if c]
    if res == "T":
        return out + ["tie"]
    n1 = wk.n - 1
    ap = wk.allplay[pid]
    rk, ork = wk.rank[pid], wk.rank[facts["opp"]]
    if res == "W":
        wp = S.pregame_wp(wk.lg, g, pid)[0]
        out += [p for p, c in (("w_blowout", m >= 40), ("w_close", m < 3), ("w_underdog", wp is not None and wp <= 0.45),
                               ("w_lucky", ap["w"] <= n1 * 0.4), ("w_weak_opp", ork >= wk.n - 2), ("w_ugly", rk > wk.n / 2)) if c]
        return out + ["w_any"]
    out += [p for p, c in (("l_blowout", m >= 40), ("l_close", m < 3), ("l_unlucky", ap["w"] >= n1 * 0.6),
                           ("l_low", rk >= wk.n - 1)) if c]
    return out + ["l_any"]


def _secondary_pools(wk, pid, facts, chosen):
    """(pool, slot) for the second joke: tied to a fact in the paragraph first, then the situation."""
    res = facts["result"]
    out = []
    for f in sorted(chosen, key=lambda x: x.slot):
        pool = None
        if f.type == "playoff":
            pool = {"champion": "champion", "co_champion": "champion", "champion_split": "champion", "runner_up": "runner_up", "out": "playoff_out", "advance": "playoff_adv",
                    "consolation": "consolation" if res == "W" else None, "place_w": "consolation", "place_l": "playoff_out"}.get(f.kind)
        elif f.type == "optimal":
            pool = {"would_have_won": "bench_l", "left_lots": "bench_w" if res == "W" else "bench_any"}.get(f.kind)
        elif f.type == "dud":
            pool = "dud"
        elif f.type == "streak":
            pool = None if _title_role(facts) else {"win": "streak_w", "loss": "streak_l", "snap_w": "snap", "snap_l": "skid_over"}[f.kind]
        elif f.type == "belt":
            pool = {"holder": "belt_holder", "defend": "belt_keep", "fall": "belt_drop", "missed": "belt_drop"}.get(f.kind)
        elif f.type in ("plate_clinched", "plate_holder") or (f.type == "plate_odds" and f.kind != "down"):
            pool = "plate"
        elif f.type == "plate_escape" or (f.type == "plate_odds" and f.kind == "down"):
            pool = "plate_safe"
        elif f.type == "odds":
            pool = {"eliminated": "elim", "clinched": "clinched", "clinched_l": "clinched"}.get(f.kind)
            if f.kind in ("up", "down") and facts.get("odds_now") and facts["odds_now"]["playoff"] < 0.15:
                pool = "odds_low"
        elif f.type == "outlook" and facts.get("odds_now") and facts["odds_now"]["playoff"] < 0.15:
            pool = "odds_low"
        elif f.type in ("projection", "projected"):
            gap = f.numbers[1] if len(f.numbers) > 1 else 0
            if gap >= 10:
                pool = "proj_beat" if f.data.get("ab") == "above" else "proj_miss"
        elif f.type == "h2h" and _series(facts):
            pool = _series(facts)[0]
        if pool:
            out.append((pool, f.slot + 0.5))
    sr = _series(facts)
    if sr:
        out.append((sr[0], 79))
    o1 = facts.get("odds_now")
    if o1 and o1.get("last", 0) >= 0.35 and wk.season >= wk.lg.plate_rules()[0]:
        out.append(("plate", 79))
    if o1 and 0 < o1["playoff"] < 0.15 and not o1["eliminated"]:
        out.append(("odds_low", 79))
    role = _title_role(facts)
    out.append((role or {"W": "w_any", "L": "l_any"}.get(res, "tie"), 79))
    return out


def roast_jabs(wk, pid, facts, chosen):
    """The paragraph's jokes: one about the result right after it, one tied to a fact (or the situation), and in
    the harsh voice a third about whatever else the week offers."""
    pids = [pid, facts["opp"]]
    got = []
    for pool in _primary_pools(wk, pid, facts):
        kn = _jab_kw(wk, pid, facts, pool)
        f = kn and pick_jab(wk, pool, pid, kn[0], kn[1], pids, slot=1, weight=10 ** 6)
        if f:
            got.append(f)
            break
    first = got[0].kind.split(".")[0] if got else None
    for pool, slot in _secondary_pools(wk, pid, facts, chosen):
        if pool == first and pool not in ("w_any", "l_any", "tie"):
            continue
        kn = _jab_kw(wk, pid, facts, pool)
        f = kn and pick_jab(wk, pool, pid, kn[0], kn[1], pids, slot=slot, weight=10 ** 6 - 1)
        if f:
            got.append(f)
            break
    extra = 2 if wk.tone == "brutal" else 1 if wk.tone == "roast" else 0
    while extra and len(got) >= 2:
        extra -= 1
        used = {j.kind.split(".")[0] for j in got}
        for pool, slot in _secondary_pools(wk, pid, facts, chosen) + [(p, 79) for p in _primary_pools(wk, pid, facts)]:
            if pool in used:
                continue
            kn = _jab_kw(wk, pid, facts, pool)
            # a third joke outranks the facts; the brutal voice's fourth only goes in if there's room
            f = kn and pick_jab(wk, pool, pid, kn[0], kn[1], pids, slot=max(slot, 60) + 0.25 * len(got),
                                weight=10 ** 6 - len(got) if len(got) < 3 else 1)
            if f:
                got.append(f)
                break
        else:
            break
    return got


REMIX_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "running_jokes_remix.json")
_REMIX = {"sig": None, "data": {}}


def remixes():
    """running_jokes_remix.json in the app folder: for each manager, funny rewrites of each running joke
    ({"managers": {pid: {"the joke as typed": ["a rewrite using {n}", ...]}}}). Optional; re-read when it changes."""
    try:
        st = os.stat(REMIX_FILE)
        sig = (st.st_mtime_ns, st.st_size)
    except OSError:
        return {}
    if sig != _REMIX["sig"]:
        try:
            with open(REMIX_FILE, encoding="utf-8") as f:
                d = json.load(f).get("managers") or {}
            _REMIX["data"] = {pid: {str(k).strip(): [str(x) for x in v if str(x).strip()] for k, v in m.items() if isinstance(v, list)}
                              for pid, m in d.items() if isinstance(m, dict)}
        except (OSError, ValueError, AttributeError):
            _REMIX["data"] = {}
        _REMIX["sig"] = sig
    return _REMIX["data"]


def _remixed(wk, pid, facts, i, bit):
    """A rewrite of the running joke for this week, if there are any: picked by the week, so the paragraph and the
    matchup write-up agree (and the joke still shows up once). Placeholders: {n} this manager, {o} the opponent."""
    alts = (remixes().get(pid) or {}).get(bit.strip())
    if not alts:
        return None
    line = alts[wk._bit_turn.get(pid, wk.g // 3) % len(alts)]   # a different rewrite each time the premise comes back
    t = _fmt(line, n=facts["base"]["n"], o=wk.name(facts["opp"]) if facts.get("opp") else "")
    if not t or wk.banned_hit([pid, facts["opp"]], t) or not wk.book.claim(t):
        return None
    f = Fact("bit", f"bit.{i}", weight=10 ** 5, numbers=[], bit=t)
    f.slot, f.text = 78, t
    wk.owner_text.append(t)
    return f


def roast_bit(wk, pid, facts):
    """The owner's running joke for this manager (about 1 week in 3): one of its rewrites from
    running_jokes_remix.json if it has any, else the joke as typed, woven in with a connector."""
    b = wk.bit(pid)
    if not b:
        return None
    i, bit = b
    if wk.banned_hit([pid, facts["opp"]], bit):
        return None
    rx = _remixed(wk, pid, facts, i, bit)
    if rx or pid in remixes():   # a premise with rewrites is never shown as typed
        return rx
    bit = bit if bit[-1:] in ".!?" else bit + "."
    first = bit.split(" ", 1)[0]
    starters = {"still", "always", "never", "once", "has", "had", "is", "was", "will", "can't", "won't", "refuses", "thinks"}
    if first[:1].isupper() and first[1:2].islower() and first not in wk.entity_names() and \
            (first.lower() in starters or (first.endswith("s") and len(first) > 3)):
        bit = first[:1].lower() + bit[1:]  # "Classic Dan: still talks about..." (names keep their capital)
    con = wk.kit.BIT_CONNECTORS.get(facts["result"]) or wk.kit.BIT_CONNECTORS["T"]
    for c in random.Random(f"bit-{wk.season}-{wk.week}-{pid}").sample(con, len(con)):
        t = c.format(n=facts["base"]["n"], bit=bit)
        if wk.book.claim(c.format(n=facts["base"]["n"], bit="BIT.")):  # the connector, not the bit, must be fresh
            f = Fact("bit", f"bit.{i}", weight=10 ** 5, numbers=[], bit=bit)
            f.slot, f.text = 78, t
            wk.owner_text.append(bit)
            return f
    return None


def strip_owner(text, owner):
    """The text without the owner's own lines (they never count toward the facts check)."""
    for o in sorted(set(owner), key=len, reverse=True):
        text = text.replace(o, " ")
    return text


NAME_SAFE = {"Week", "Weeks", "Yahoo", "Plate", "Belt", "Game", "The", "Elo", "Coming", "Next", "Up", "Classic", "Same",
             "Monday", "Sunday", "Thursday", "Saturday", "Tuesday", "Wednesday", "Friday", "Final", "Records", "Brace",
             "Somebody", "Bold", "Scoreboard", "But", "And", "Another", "Losing", "Winning", "Not", "Even", "Good", "Luck"}
NAME_KEEP = 1   # a name is written out this many times in a paragraph; later mentions become he/him/his where it reads safely
_OBJ_BEFORE = re.compile(r"(?:\b(?:to|for|against|beat|beats|over|with|from|by|on|at|past|about|of|than|behind|ahead of|"
                         r"handed|gave|cost|left|warn|tell|buried|flattened|crushed|edged|topped|outscored|hit|send|sends)\s+)$", re.I)
_SUBJ_BEFORE = re.compile(r"(?:(?:,|;|:)\s+(?:and|but|so)\s+|\band\s+|\bbut\s+|;\s+|:\s+|\bso\s+|\bwhile\s+|\bwhen\s+|, which\s+|^\W*(?:But|And|So|Still|Now|Then|Yes|Somehow|Meanwhile),?\s+)$")
_PAST = re.compile(r"^(?:[a-z]+ed|won|lost|left|beat|got|had|went|took|put|scored|made|ran|fell|kept|came|gave|set|hit|drew|threw|"
                   r"started|benched|finished|still|never|also|just|only|already)\b")


def name_swaps(text, name, others=(), plural=None):
    """Where a manager's name can become his/him/he (their/them/they for a pair like "Matt & Tom"): every mention after
    the first NAME_KEEP, where it reads unambiguously: possessives, objects, and subjects at the start of a sentence
    or after "and"/"but". Not when a player or another manager could be the "he". [(start, end, new text)]."""
    if not text or not name:
        return []
    plural = (" & " in name or " and " in name) if plural is None else plural
    pr = {"pos": "their" if plural else "his", "obj": "them" if plural else "him", "sub": "they" if plural else "he"}
    others = [o for o in others if o and o != name and name not in o]
    bounds = [0] + [m.end() for m in re.finditer(r"(?<=[.!?])\s+", text)] + [len(text) + 1]
    spans = list(zip(bounds, bounds[1:]))

    def led_by_other(s):
        """The sentence opens with someone else (a player or another manager), so a he/his after it could be them."""
        s = s.lstrip(' "“(')
        if not s or s.startswith(name):
            return False
        if any(s.startswith(o) for o in others):
            return True
        lead = re.match(r"([A-Z][\w'’.-]*)((?:\s+[A-Z][\w'’.-]*)+)?", s)
        # a player: two or more capitalized words up front ("Cole Bennett was..."), not "In Week 2" or "The Plate"
        return bool(lead and lead.group(2)) and lead.group(1) not in NAME_SAFE | {"In", "On", "At", "A", "An", "By", "For", "After", "With", "From", "To"}
    pat = re.compile(r"(?<![\w&])" + re.escape(name) + r"(?![\w&])('s)?")
    out, seen = [], 0
    for m in pat.finditer(text):
        seen += 1
        if seen <= NAME_KEEP:
            continue
        k = next(i for i, (x, y) in enumerate(spans) if x <= m.start() < y)
        s0 = spans[k][0]
        sent = text[s0:spans[k][1]]
        prev = text[spans[k - 1][0]:spans[k - 1][1]] if k else ""
        before, after = text[s0:m.start()], text[m.end():spans[k][1]].lstrip()
        start = not before.strip() or before.rstrip().endswith(('"', "“"))
        other_here = (not start and (led_by_other(sent) or (led_by_other(prev) and name not in before))) or any(o in before for o in others)
        if (start and led_by_other(prev)) or other_here or after.startswith((", who", "who ")):
            continue   # someone else could be "he" here
        cap = (lambda w: w[:1].upper() + w[1:]) if start else (lambda w: w)
        new = None
        if m.group(1):
            new = cap(pr["pos"])
        elif start or _SUBJ_BEFORE.search(before):
            nxt = after.split(" ", 1)[0].lower() if after else ""
            if nxt.startswith(("'", "’")) or not nxt[:1].isalpha() or nxt in ("vs.", "vs", "and", "or", "&", "versus"):
                continue
            if plural and not _PAST.match(nxt):
                continue   # "they is" never: only a past-tense verb after "they"
            new = cap(pr["sub"])
        elif _OBJ_BEFORE.search(before) and (not after or after[:1] in ".,;:!?" or re.match(r"[−-]?\d", after) or after.split(" ", 1)[0].lower() in
                                             ("and", "but", "in", "by", "for", "with", "again", "anyway", "twice", "all-time", "this", "last", "week")):
            new = pr["obj"]
        if new:
            out.append((m.start(), m.end(), new))
    return out


def apply_swaps(text, swaps, offset=0):
    for a, b, new in sorted(swaps, reverse=True):
        a, b = a - offset, b - offset
        if 0 <= a and b <= len(text):
            text = text[:a] + new + text[b:]
    return text


def vary_names(text, name, others=(), plural=None):
    """The text with the manager's name thinned out (see name_swaps)."""
    return apply_swaps(text, name_swaps(text, name, others, plural))


def compose_paragraph(wk, pid, facts, type_counts):
    """The result, why, 2-3 facts chosen by weight (capped per type per week) placed in narrative order, a 'but'
    or silver lining, and the next game: 60-110 words, no phrasing used twice in the recap."""
    base = facts["base"]
    v = wk.voice
    pids = [pid, facts["opp"]]
    lead = _lead(wk, pid, facts)
    why, why_fact = _why(wk, pid, facts)
    fwd, fwd_fact = _forward(wk, pid, facts)
    # dont_mention covers the required sentences too: fall back to plainer wording
    if wk.banned_hit(pids, lead):
        word = {"W": "won", "L": "lost", "T": "tied"}[facts["result"]]
        ws, ls = (base["s"], base["os"]) if facts["result"] != "L" else (base["os"], base["s"])
        lead = f"{base['n']} ({base['t']}) {word}, {ws}-{ls}."
    if wk.banned_hit(pids, why):
        why = ""
    if fwd and wk.banned_hit(pids, fwd):
        fwd = f"On to Week {wk.week + 1}." if fwd_fact.kind in ("next", "playoff", "first", "unknown") else ""
    facts["lead"].text, why_fact.text = lead, why
    if fwd_fact:
        fwd_fact.text = fwd or ""
    cands = sorted(facts["list"], key=lambda f: -f.weight)
    chosen = []

    def try_add(f):
        if type_counts[f.type] >= FACT_CAP or f.type in [c.type for c in chosen] or f in chosen:
            return False
        t = render_fact(wk, pid, f, base)
        if not t:
            return False
        if wk.banned_hit(pids, t):
            v.release(t)
            return False
        f.text = t
        chosen.append(f)
        return True
    for f in cands:
        if len(chosen) >= 3:
            break
        try_add(f)
    contrast, cfact = _contrast(wk, pid, facts, [c.type for c in chosen])
    if contrast and wk.banned_hit(pids, contrast):
        v.release(contrast)
        contrast, cfact = None, None
    if cfact:
        cfact.text = contrast
    if wk.kit:
        jabs = roast_jabs(wk, pid, facts, chosen)
        for j in jabs:  # a joke that restates a record replaces the plain sentence about it
            pool = j.kind.split(".")[0]
            dup = "h2h" if pool.startswith("series") else "allplay" if pool in ("w_lucky", "l_unlucky") else None
            for f in [c for c in chosen if c.type == dup]:
                rec = next((x for x in re.findall(r"\d+-\d+", j.text)), None)
                if rec and (rec in f.text or "-".join(rec.split("-")[::-1]) in f.text):
                    chosen.remove(f)
                    v.release(f.text)
                    j.slot = f.slot
        chosen += jabs
        bf = roast_bit(wk, pid, facts)
        if bf:
            chosen.append(bf)

    def assemble():
        parts = [(0, lead), (10, why)] + [(f.slot, f.text) for f in chosen]
        if contrast:
            parts.append((80, contrast))
        parts.append((90, fwd or ""))
        return " ".join(t for _, t in sorted(parts, key=lambda x: x[0]) if t)
    text = assemble()
    for f in cands:
        if wc(text) >= MIN_WORDS or len(chosen) >= 7:
            break
        if try_add(f):
            text = assemble()
    if wc(text) < MIN_WORDS:
        st = wk.sv.standings(wk.week)[pid]
        has_rec = any(c.type == "standing" for c in chosen) or (cfact is not None and "record" in cfact.kind)
        kw = dict(base, rec=rec_str(st["record"]), pf=num(st["pf"]))
        t = v.pick("season-pf" if has_rec else "season-line", SEASON_PF if has_rec else SEASON_LINE, pid, lambda x: _fmt(x, **kw))
        if t:
            filler = Fact("season", "", weight=0, numbers=rec_nums(st["record"]) + [st["pf"]])
            filler.text = t
            chosen.append(filler)
            text = assemble()
    for i in range(2):
        if wc(text) >= MIN_WORDS:
            break
        if wk.kit:
            pool = _title_role(facts) or {"W": "w_any", "L": "l_any"}.get(facts["result"], "tie")
            kn = _jab_kw(wk, pid, facts, pool)
            j = pick_jab(wk, pool, pid, kn[0], kn[1], [pid, facts["opp"]], slot=79.5, weight=0.5)
            if not j:
                break
            chosen.append(j)
            text = assemble()
            continue
        t = v.pick("closer", CLOSERS, f"{pid}-{i}")
        if not t:
            break
        closer = Fact("closer", str(i), weight=0, numbers=[])
        closer.text = t
        chosen.append(closer)
        text = assemble()
    cap = MAX_WORDS_BRUTAL if wk.tone == "brutal" else MAX_WORDS_ROAST if wk.tone == "roast" else MAX_WORDS
    while wc(text) > cap and chosen:
        drop = min(chosen, key=lambda f: f.weight or 0)
        chosen.remove(drop)
        v.release(drop.text)
        if drop.type == "jab":
            wk.jokes.discard(drop.kind)
        if drop.type == "bit":
            wk.owner_text.remove(drop.data["bit"])
        text = assemble()
    for f in chosen:
        if f.type in WEIGHTS:
            type_counts[f.type] += 1
    used = [facts["lead"], why_fact] + chosen + ([cfact] if cfact else []) + ([fwd_fact] if fwd_fact else [])
    unused = [f for f in facts["list"] if f not in chosen]
    return text, used, unused


# --------------------------------------------------------------------------- league-level pieces

def roast_targets(lg, season, through):
    """The week's main roast target for each final week up to `through`: the lowest scorer, unless he was
    last week's target, then the next-lowest loser (never the same manager two weeks running). The target
    only decides who the lede and headline pick on; superlatives ('the week's low') still go to whoever
    earned them."""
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
    final = [g for g in wk.games if g["type"] == "playoffs" and sv.round_label(g) == "Final"]
    if final:
        return final[0]   # title week: the Game of the Week is the title game, the biggest write-up of the year
    now = wk.odds() if wk.week <= sv.reg_weeks else None
    prev = wk.odds(wk.prev_weeks[-1]) if wk.prev_weeks and wk.week <= sv.reg_weeks else None
    pool = [g for g in wk.games if g["type"] == "playoffs" and not sv.round_label(g).endswith("place game")] or [g for g in wk.games if g["type"] == "regular"] or wk.games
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


GOTW_OPEN = {"broadcast": ["{A} vs. {B} was the week's marquee game, and it delivered.",
                           "The Game of the Week put {A} and {B} in the same ring.",
                           "All eyes were on {A} and {B} this week."],
             "hype": ["{A} vs. {B} had everything, and it lived up to the billing!", "The Game of the Week: {A} vs. {B}, and what a game!"],
             "analyst": ["Game of the Week: {A} ({ta}) vs. {B} ({tb}).", "The week's featured matchup was {A} ({ta}) against {B} ({tb})."],
             "friendly": ["{A} vs. {B} was billed as the Game of the Week, and somebody had to win it.",
                          "The Game of the Week: {A} and {B}, with the whole league watching."],
             "roast": ["Yahoo called {A} vs. {B} the Game of the Week. Yahoo has been wrong before.",
                       "{A} vs. {B} was the Game of the Week, which says a lot about the rest of the schedule.",
                       "The whole league tuned in to {A} vs. {B}, and only one of them showed up.",
                       "{A} and {B} got the Game of the Week spotlight and spent it exposing each other.",
                       "Game of the Week: {A} vs. {B}. Somebody had to lose it in front of everyone."]}
GOTW_RESULT = ["{A} ({ta}) {v} {B} ({tb}) {sa}-{sb}, a {m}-point margin.", "{A} ({ta}) {v} {B} ({tb}) by {m}, {sa} to {sb}.",
               "The final: {A} {sa}, {B} {sb}, a {m}-point gap."]
GOTW_TIE = ["{A} and {B} finished level at {sa}.", "Neither side blinked: {A} {sa}, {B} {sb}."]
GOTW_TOP = ["{pa} ({posa}) led {A} with {ppa}, while {pb} ({posb}) paced {B} with {ppb}.",
            "{A} got {ppa} from {pa} ({posa}); {B}'s best was {pb} ({posb}) with {ppb}."]
GOTW_RANK = ["{A}'s {sa} ranked {ra} of {N} this week; {B}'s {sb} ranked {rb}.",
             "In the weekly scoring, {A} finished {ra} of {N} and {B} {rb}."]
GOTW_ALLPLAY = ["Against every team, {A} went {aw}-{al} and {B} went {bw}-{bl}.",
                "Against the whole league, {A} would have gone {aw}-{al} and {B} {bw}-{bl}."]
GOTW_PROJ = ["Yahoo had projected {pa} for {A} and {pb} for {B}.", "Yahoo's projections were {pa} for {A} and {pb} for {B}."]
GOTW_STAND = ["The standings now have {A} at {reca} and {B} at {recb}.", "{A} is now {reca} on the season, and {B} is {recb}."]
GOTW_ODDS = ["{X}'s playoff odds moved from {p0} to {p1}.", "{X} went from {p0} to {p1} in the playoff odds."]
GOTW_CLINCH = ["{X} has clinched a playoff spot.", "{X} is officially in the playoffs."]
GOTW_ELIM = ["{X} is now mathematically eliminated.", "{X}'s playoff hopes are over, mathematically."]
GOTW_UPSET = ["Before kickoff, {X} had a {wp} chance to win.", "{X} went in with a {wp} pregame win probability."]
GOTW_BENCH = ["{X} will wince at the bench: the optimal lineup scored {opt}.", "{X}'s best possible lineup would have scored {opt}."]
GOTW_STREAK = ["{X} has now {won} {k} straight.", "{X} has {won} {k} in a row."]
GOTW_POWER = ["The power rankings have {A} at No. {pa} and {B} at No. {pb}.", "{A} sits No. {pa} in the power rankings, {B} No. {pb}."]
GOTW_ELO = ["{A} and {B} now carry Elo ratings of {ea} and {eb}.", "Elo has {A} at {ea} and {B} at {eb}."]
GOTW_NEXT2 = ["Next week, {A} meets {X} and {B} meets {Y}.", "Up next: {A} against {X}, {B} against {Y}."]
GOTW_NEXT1 = ["Next week, {A} meets {X}.", "Up next for {A}: {X}."]


def gotw_series(A, B, r):
    """Extra series phrasings for the Game of the Week (the paragraphs may have used the usual ones)."""
    w, l, t = r["w"], r["l"], r["t"]
    tt = f"-{t}" if t else ""
    n = w + l + t
    out = [f"{A} and {B} have now met {n} times; {A} has won {w} and {B} {l}."]
    if w > l:
        out += [f"Head to head, {A} now holds a {w}-{l}{tt} edge over {B}.", f"The series between them tilts to {A}, {w}-{l}{tt}."]
    elif w < l:
        out += [f"Head to head, {B} still holds a {l}-{w}{tt} edge over {A}.", f"The series between them still tilts to {B}, {l}-{w}{tt}."]
    else:
        out += [f"Head to head, {A} and {B} are dead even at {w}-{l}{tt}."]
    return out


GOTW_COMBINED = ["{A} and {B} combined for {c} points.", "Together, {A} and {B} put up {c} points."]
GOTW_SEEDS = ["{A} came in as the No. {sa} seed, {B} as the No. {sb}.", "The seeds: {A} No. {sa}, {B} No. {sb}."]
GOTW_MEDIAN = ["The week's median score was {med}, for context.", "For reference, the weekly median was {med}."]


# The title game, written up bigger and different every year: the storyline picks the opener, the margin picks
# the result line, and the season's own facts (the star, the road, the seed, the title count, the runner-up's
# history, this year's meetings, the scoring rank) are shuffled per season, so no two years read alike.
GOTW_MIN_TITLE, GOTW_MAX_TITLE = 130, 230   # the title game's write-up runs longer than a regular Game of the Week
TT = {
    "open": {"broadcast": ["The {season} championship game: {A} against {B}, with the whole season on the line.",
                           "It all came down to {A} and {B} for the {season} title.",
                           "Two teams left in {season}: {A} and {B}.",
                           "The {season} season ended where it always does, with one title game: {A} vs. {B}."],
             "roast": ["The {season} title game: {A} vs. {B}, two managers who somehow survived the bracket.",
                       "{season}'s final pairing was {A} and {B}, which nobody had in August."],
             "brutal": ["The {season} title game came down to {A} and {B}, proof that the bracket has a sense of humor.",
                        "{season}'s final was {A} against {B}, and somebody was about to be humiliated in front of everyone.",
                        "Of all the teams in {season}, the last two standing were {A} and {B}. Make of that what you will.",
                        "{A} and {B} for the {season} title: not the final anybody wanted, but the one the league deserved.",
                        "The {season} championship: {A} vs. {B}, one ring, one victim.",
                        "A whole season of nonsense in {season}, and it ended with {A} staring down {B}.",
                        "The {season} final put {A} across from {B}. One of them was about to hear about it for a year."]},
    "open_new": {"broadcast": ["Two first-time finalists in {season}: {A} and {B}."],
                 "brutal": ["Neither {A} nor {B} had ever been to a title game before {season}, and it showed.",
                            "{season} brought a brand-new final: {A} and {B}, two first-timers with shaking hands.",
                            "First trip to the title game for both {A} and {B} in {season}. Somebody was going to choke on the moment."]},
    "open_rematch": {"broadcast": ["A rematch of the {prev} final: {A} and {B} met for the title again in {season}."],
                     "brutal": ["{A} and {B} again, a rerun of the {prev} final that nobody asked for.",
                                "The {prev} final got a sequel in {season}: {A} vs. {B}, part two.",
                                "{season}'s title game was a rerun of {prev}: {A} and {B}, back for more."]},
    "close": {"broadcast": ["{A} held on to beat {B} {sa}-{sb}, a {m}-point finish.", "{A} won it {sa}-{sb}, by just {m}."],
              "brutal": ["{A} won {sa}-{sb}. A {m}-point margin, which means {B} lost a title on one bad lineup call.",
                         "{A} survived {sa}-{sb}. {B} was {m} points from a ring and will think about every one of them.",
                         "It finished {sa}-{sb}, {A} by {m}. {B} found the most painful possible way to lose.",
                         "{sa}-{sb}. {B} lost the title by {m} points and will be doing the math on that for a decade.",
                         "{A} {sa}, {B} {sb}. A {m}-point gap: one kicker's extra point, one benched flex, one season gone."]},
    "mid": {"broadcast": ["{A} beat {B} {sa}-{sb}, a {m}-point win.", "{A} took it {sa}-{sb}, {m} points clear of {B}."],
            "brutal": ["{A} beat {B} {sa}-{sb}, a {m}-point win that was never really in doubt.",
                       "The score was {sa}-{sb}. {B} hung around just long enough to make it hurt.",
                       "{A} {sa}, {B} {sb}: a {m}-point win and a long ride home for {B}.",
                       "{A} put {sa} on the board, {B} answered with {sb}, and that was that.",
                       "{A} {sa}, {B} {sb}. Not a blowout, not a thriller, just {B} coming up {m} short when it mattered.",
                       "{B} kept it to {m} points, {sa}-{sb}, which is the kind of moral victory nobody puts on a trophy.",
                       "{A} won {sa}-{sb}, and {B} spent the whole fourth quarter refreshing the app for nothing."]},
    "blowout": {"broadcast": ["{A} ran away from {B}, {sa}-{sb}, a {m}-point win.", "It was never close: {A} {sa}, {B} {sb}."],
                "brutal": ["{A} beat {B} {sa}-{sb}. A {m}-point beating in a title game is not a loss, it's a public service announcement.",
                           "{A} {sa}, {B} {sb}. {B} showed up to the biggest game of the year and got beaten by {m}.",
                           "{A} won by {m}, {sa}-{sb}, and {B} was out of it before the late games.",
                           "{sa}-{sb}. {A} turned the title game into a {m}-point execution with the whole league watching.",
                           "{A} {sa}, {B} {sb}. The title game was over before the Sunday night game, and {B} knew it."]},
    "star": {"broadcast": ["{p} ({pos}) led {A} with {pp}.", "{A}'s best player in the final was {p} ({pos}) with {pp}."],
             "brutal": ["{p} ({pos}) dropped {pp} for {A}, so the ring really belongs to {p}.",
                        "{A} can thank {p} ({pos}) and {pp} points; the manager mostly watched.",
                        "{p} ({pos}) scored {pp} and carried {A} across the line like a sack of laundry.",
                        "The real champion was {p} ({pos}), with {pp}. {A} just set the lineup."]},
    "rstar": {"broadcast": ["{p} ({pos}) had {pp} for {B} in a losing effort."],
              "brutal": ["{p} ({pos}) gave {B} {pp} points and still got stuck with a runner-up season.",
                         "{B} got {pp} from {p} ({pos}) and wasted every one of them.",
                         "{p} ({pos}) put up {pp} for {B}, which only proves {B} was the problem."]},
    "rbench": {"broadcast": ["{B}'s best possible lineup would have scored {opt}, enough to win."],
               "brutal": ["{B}'s best possible lineup scored {opt}, enough to win the title. The points were on the bench.",
                          "With the right starters {B} had {opt} points and a ring. Instead {B} had a bad lineup and a long winter.",
                          "{B} left a title on the bench: the best lineup was worth {opt}."]},
    "road1": {"broadcast": ["{A} reached the final by beating {o}.", "To get here, {A} beat {o}."],
              "brutal": ["{A} got here by going through {o}, who is still asking for a recount.",
                         "The only playoff team {A} had to beat to get here was {o}, and {o} made it easy.",
                         "{o} was the speed bump on {A}'s way to the final."]},
    "road2": {"broadcast": ["{A}'s road to the title went through {o1} and {o2}.", "To get here, {A} beat {o1} and then {o2}."],
              "brutal": ["{A} went through {o1} and then {o2} to get here, and neither of them wants to talk about it.",
                         "First {o1}, then {o2}: {A} cleared the bracket and left two very quiet group chat members behind.",
                         "{A} sent {o1} home, then {o2}, then went looking for a third.",
                         "The bracket gave {A} {o1} and {o2}, and {A} sent both of them home."]},
    "seed_top": {"broadcast": ["{A} went {rec} in the regular season and won it all as the No. 1 seed."],
                 "brutal": ["{A} went {rec} and took the No. 1 seed, then actually finished the job. Rare in this league.",
                            "The No. 1 seed at {rec} and a ring to match: {A} made the rest of the league look like filler.",
                            "{A} was the best team at {rec} all year and proved it, which is boring but correct."]},
    "seed_mid": {"broadcast": ["{A} came in at {rec} as the No. {seed} seed."],
                 "brutal": ["{A} went {rec} as the No. {seed} seed. Good enough, apparently.",
                            "{A} was the No. {seed} seed at {rec}, solid and unremarkable, right up until the ring.",
                            "No. {seed} seed, {rec}, and a ring: {A} did just enough every single week."]},
    "seed_low": {"broadcast": ["{A} went {rec} in the regular season and won it all as the No. {seed} seed."],
                 "brutal": ["{A} went {rec} as the No. {seed} seed, so the regular season is officially meaningless.",
                            "A {rec} regular season and the No. {seed} seed, and somehow a ring: the playoffs are a lottery and {A} bought a ticket.",
                            "{A} was the No. {seed} seed at {rec}. Every manager with a better record should be embarrassed.",
                            "No. {seed} seed, {rec}, champion. {A} snuck into the playoffs and robbed the place.",
                            "A {rec} regular season and the No. {seed} seed: {A} was never the favorite, just the last one standing."]},
    "first": {"broadcast": ["It is the first title for {A}."],
              "brutal": ["First title ever for {A}, and the league will be paying for it in bragging all year.",
                         "{A} finally has a ring, after years of being the manager who never wins one.",
                         "The first title of {A}'s career. The speech has been rehearsed in the mirror for years.",
                         "{A} is no longer ringless. The rest of the league is no longer at peace."]},
    "count": {"broadcast": ["The title is {A}'s {kth} in league history."],
              "brutal": ["Title number {k} for {A}. The speech will be longer than the season.",
                         "That's {k} for {A}, and the group chat is about to hear every one of them.",
                         "Ring number {k} for {A}. At some point the rest of the league has to take responsibility.",
                         "{A} now owns {k} titles, which says as much about the league as it does about {A}."]},
    "repeat": {"broadcast": ["{A} won in {prev} too: back-to-back titles."],
               "brutal": ["{A} won in {prev} too. Back-to-back, and the league let it happen.",
                          "Two straight for {A}, after {prev}. Somebody in this league has to start trying."]},
    "drought": {"broadcast": ["It is {A}'s first title since {last}."],
                "brutal": ["{A}'s first title since {last}. Long enough that the old trophy speech needed updating.",
                           "{A} had not won since {last}, and spent every year since telling people about {last}."]},
    "rlost": {"broadcast": ["{B} has now lost {k} title games."],
              "brutal": ["{B} is now {k} times a runner-up in the title game, the league's most reliable bridesmaid.",
                         "That's title-game loss number {k} for {B}. Some managers just aren't built for the big one.",
                         "{B} has now lost {k} finals. At this point it's a tradition.",
                         "{B} has lost {k} title games now. Close enough to see the trophy, every time."]},
    "rfirst": {"broadcast": ["It was {B}'s first title game."],
               "brutal": ["It was {B}'s first title game, and it looked like it.",
                          "First final ever for {B}, and the moment was clearly too big.",
                          "{B} made a title game for the first time and treated it like a practice round."]},
    "rchamp": {"broadcast": ["{B} already has {k} titles from other years."],
               "brutal": ["{B} has {k} rings already, which will not help at all.",
                          "{B} still has {k} old titles to polish. None of them are from {season}."]},
    "reg_bwon": {"broadcast": ["{B} beat {A} in Week {w1} of the regular season."],
                 "brutal": ["{B} beat {A} back in Week {w1}, which turned out to be worth exactly nothing.",
                            "{B} won the Week {w1} meeting and should have framed that one, because it was the last win over {A} that counted.",
                            "Back in Week {w1}, {B} beat {A}. Nobody will remember that, least of all {A}.",
                            "{B} won their Week {w1} game, then lost the only one anybody cares about."]},
    "reg_awon": {"broadcast": ["{A} also beat {B} in Week {w1} of the regular season."],
                 "brutal": ["{A} beat {B} in Week {w1} too, so this was less a final than a reminder.",
                            "{A} had already beaten {B} in Week {w1}. {B} learned nothing.",
                            "{A} handled {B} in Week {w1} as well. Same matchup, bigger stage, same result."]},
    "reg_split": {"broadcast": ["They split their regular-season meetings."],
                  "brutal": ["They split the regular-season games, so the title game was the tiebreaker, and {B} lost it."]},
    "pf_top": {"broadcast": ["{A} scored the most points in the regular season."],
               "brutal": ["{A} led the league in points in the regular season, so for once the best team won.",
                          "Most points in the regular season and the title: {A} left no room for excuses from anybody."]},
    "pf_low": {"broadcast": ["{A} scored only the {kth}-most points in the regular season."],
               "brutal": ["{A} had just the {kth}-most points in the regular season. A champion by technicality.",
                          "{kth} in points during the regular season, first when it counted: {A} timed it perfectly and knows it."]},
    "upset": {"broadcast": ["Before kickoff, {A} had only a {wp} chance to win the game."],
              "brutal": ["Before kickoff {A} had a {wp} chance to win this game. The math has been fired.",
                         "{A} won the title game with a {wp} chance going in. Somebody check the math."]},
}


TT_MORE = {'open': ['{season} came down to {A} and {B}. Nobody planned for this, least of all the league.', 'The last game of {season}: {A} vs. {B}, and only one of them gets to talk all offseason.', '{A} and {B} met for the {season} title, a matchup that looked impossible in September and inevitable by December.', 'Everyone else in {season} was already done. {A} and {B} still had one more game to ruin for each other.', 'The {season} title game: {A} on one side, {B} on the other, and the rest of the league rooting for a tie.', 'For the {season} trophy, it was {A} and {B}. The league collectively shrugged.', '{A} vs. {B} for the {season} title. One of them was about to become insufferable, the other about to go quiet.', 'The {season} championship somehow landed on {A} and {B}, which tells you everything about the bracket.', 'Two teams, one trophy, a whole league watching to see who would fold: {A} and {B}, {season}.'],
    'open_new': ["{season}'s final had no veterans: {A} and {B}, both trying not to look nervous.", 'Nobody in the {season} title game had been there before. {A} and {B} were both on the clock for the first time.', 'A first title game for {A} and a first for {B}, in {season}. Somebody was about to learn what pressure feels like.', "New faces in the {season} final: {A} and {B}. One of them was about to find out it's harder than it looks."],
    'open_rematch': ['{A} and {B} met in the final again, after {prev}. The league ran out of new matchups.', 'Back in {prev}, {A} and {B} played for the title. In {season} they did it again, because apparently nobody else wanted it.', 'Same two teams as the {prev} final: {A} and {B}. One of them had been waiting years for this.'],
    'close': ['{A} {sa}, {B} {sb}. {m} points: one wrong flex, one late scratch, one long offseason for {B}.', '{A} won it by {m}, {sa}-{sb}. {B} will be reliving every lineup decision until the draft.', 'The title came down to {m} points: {A} {sa}, {B} {sb}. {B} had it in reach and let it go.', '{A} {sa}, {B} {sb}. The closest {B} will ever get to a ring without touching one.', 'A {m}-point title game, {sa}-{sb}, and {A} came out on top. {B} came out with regrets.'],
    'mid': ['{A} {sa}, {B} {sb}. A clean {m}-point win, and {B} never really threatened.', '{A} beat {B} {sa}-{sb}. Comfortable for {A}, and {B} knew it by the late games.', '{A} won {sa}-{sb}. {B} was close enough to hope and far enough to lose.', 'Final score: {A} {sa}, {B} {sb}. A {m}-point win that {B} will describe as close.', "{A} took the title {sa}-{sb}, and {B} spent the night looking at the box score for answers that weren't there."],
    'blowout': ['{A} {sa}, {B} {sb}. The title game was a {m}-point mismatch, and {B} was the mismatch.', '{A} won by {m}. {B} put up {sb} in a title game, which should be printed on the runner-up plaque.', '{sa}-{sb}, {A}. The final had all the drama of a preseason game.', '{A} beat {B} by {m}, {sa}-{sb}. {B} would have needed a second roster to make it close.', '{A} {sa}, {B} {sb}: the biggest game of the year and {B} brought the smallest effort.'],
    'star': ['{p} ({pos}) had {pp} for {A}, and the title should list {p} as co-owner.', '{A} rode {p} ({pos}) and {pp} points all the way to the trophy.', '{p} ({pos}) scored {pp}. {A} gets the ring; {p} did the work.'],
    'rstar': ['{p} ({pos}) scored {pp} for {B}, and the rest of the lineup let {p} down.', '{B} wasted a {pp}-point game from {p} ({pos}) in the biggest week of the year.'],
    'rbench': ['{B} could have scored {opt} with the right lineup, which would have been a title. The bench says sorry.', "The best lineup on {B}'s roster was worth {opt} and a ring. {B} started a different one."],
    'road1': ['{A} beat {o} in the semis, and {o} has been bringing it up ever since as a reason to complain.', '{o} was the last team between {A} and the final, and {o} did not put up much of a fight.', '{A} needed one playoff win to get here and took it from {o}.', 'The semifinal against {o} was the only hurdle, and {A} stepped right over it.'],
    'road2': ['{A} beat {o1}, then {o2}. Two playoff wins, two quiet group chats.', '{o1} and {o2} both had a shot at {A} in the playoffs. Neither of them took it.', 'Before the title game, {A} knocked out {o1} and {o2}. Both are still explaining what went wrong.', '{A} needed three playoff wins. {o1} and {o2} were the first two victims.', '{o1} lost to {A} in the first round, {o2} in the semis. The bracket was a conveyor belt.'],
    'seed_top': ["The No. 1 seed at {rec}, and a title to prove the regular season wasn't a fluke. {A} made it look easy.", '{A} was the top seed at {rec}, the favorite all the way, and actually delivered. Nobody else can say that.', '{rec}, the No. 1 seed, and the ring. {A} did the whole thing in order, which is rare and slightly annoying.', 'Top seed, {rec}, champion: {A} was the best team and nobody could do anything about it.'],
    'seed_mid': ['{A} came in as the No. {seed} seed at {rec}. Not the favorite, not the underdog, just the one left at the end.', 'The No. {seed} seed at {rec}: {A} spent the season in the middle of the pack and finished on top of it.', '{A} went {rec} and took the No. {seed} seed, then outlasted everybody with a better story.', '{rec} and the No. {seed} seed. {A} never looked like a champion until the moment it counted.'],
    'seed_low': ['{A} went {rec}, grabbed the No. {seed} seed, and turned the bracket upside down.', '{A} barely got into the playoffs at {rec} as the No. {seed} seed. Then everybody above {A} fell apart.', 'The No. {seed} seed at {rec} won the title. The regular season is a suggestion in this league.', '{rec}, No. {seed} seed, ring. Every team with a better record gets to think about that.'],
    'first': ['After years of watching, {A} finally won one. Nobody is going to hear the end of it.', '{A} gets a first title, and the league gets a year of hearing about it.', 'Title number one for {A}. It took a while, and {A} will act like it took no time at all.', '{A} had never won a title. Now {A} has, and every group chat argument starts there.', "The first ring of {A}'s career. Expect it to come up in every trade negotiation.", '{A} finally got over the hump. The trophy has a new home and the league has a new headache.'],
    'count': ['{A} has {k} titles now. The rest of the league should be asking hard questions.', 'Title {k} for {A}, which is more than most of this league will win combined.', '{A} adds a {kth} title. At this point the trophy should just stay put.', "That's the {kth} ring for {A}. The rest of the league keeps losing to the same manager and calling it bad luck.", '{A} has now won {k} titles. The league keeps showing up anyway.'],
    'repeat': ["{A} won it in {prev} and won it again. The league had a full year to stop this and didn't.", "Back-to-back for {A}, after {prev}. The trophy didn't even have time to collect dust.", '{A} won in {prev} and refused to give it back.'],
    'drought': ['{A} last won in {last}, and finally has something newer to talk about.', 'The last title for {A} came in {last}. The wait is over, and the bragging resumes.', '{A} went from {last} to now without a ring. That streak is dead.'],
    'rlost': ['{B} has lost {k} title games. The trophy keeps waving and {B} keeps missing.', '{k} trips to the final ending in a loss for {B}. Silver is becoming a brand.', 'Lost final number {k} for {B}. The league should name the runner-up spot after {B}.'],
    'rfirst': ['{B} had never played in a title game. It showed early and often.', "{B}'s first title game ended the way most first tries do.", "It was the first final of {B}'s career, and {B} played like it."],
    'rchamp': ['{B} already has {k} titles, so this loss is just a reminder that the old ones are getting old.', "{B} owns {k} rings and still couldn't get a {season} one."],
    'reg_bwon': ['{B} beat {A} in Week {w1}. {A} got the rematch that mattered.', '{B} had the Week {w1} win over {A}, and will now try to convince everyone it counts for something.', 'The Week {w1} game went to {B}. The title game did not.'],
    'reg_awon': ['{A} beat {B} in Week {w1}, then did it again with a trophy on the line.', 'Week {w1}: {A} over {B}. The title game: {A} over {B}. {B} never figured it out.', '{B} lost to {A} in Week {w1} and apparently learned nothing from it.'],
    'reg_split': ['{A} and {B} split their regular-season meetings. The title game settled it, and {B} came apart.', 'One win each in the regular season, then {A} took the one that counts.', "The regular-season series was even. Now it isn't, and {B} gets to live with that."],
    'pf_top': ['{A} scored more points than anybody in the regular season and finished it off. No lottery this time.', 'The top-scoring team in the regular season won the title. {A} made the whole thing look fair for once.'],
    'pf_low': ['{A} was {kth} in points during the regular season and still won it all. The scoreboard is embarrassed.', 'Only the {kth}-most points in the regular season, and {A} is the champion. Everyone above {A} should resign.', '{A} ranked {kth} in scoring and won the title anyway. Points are overrated, apparently.'],
    'upset': ['{A} had a {wp} chance to win this one before kickoff and won it anyway.', 'The odds gave {A} a {wp} chance. {A} ignored them.']}
for _f, _xs in TT_MORE.items():
    TT[_f]["brutal"] = TT[_f]["brutal"] + _xs


def _titles_of(wk, pid, upto):
    """Seasons up to `upto` that pid won (or shared)."""
    out = []
    for y in wk.lg.years:
        if y > upto:
            continue
        sv = wk.lg.season(y)
        if sv.finished or y == upto:
            if sv.champion() == pid or wk.lg.co_champion(y) == pid:
                out.append(y)
    return out


def _finals_lost(wk, pid, upto):
    out = 0
    for y in wk.lg.years:
        if y <= upto:
            tg = wk.lg.season(y).title_game()
            if tg and pid in (tg["a"], tg["b"]) and S.side(tg, pid)[0] < S.side(tg, pid)[2]:
                out += 1
    return out


def title_text(wk, g, mf):
    """The title game's write-up: an opener picked by the storyline, a result line picked by the margin, then
    this season's own facts in a per-season shuffled order and amount, and a joke on each side. 130-230 words."""
    a, b = (g["a"], g["b"]) if g["ap"] > g["bp"] else (g["b"], g["a"])
    fa, fb = mf[a], mf[b]
    A, B = wk.name(a), wk.name(b)
    d = wk.dec(g)
    sa_, sb_ = max(g["ap"], g["bp"]), min(g["ap"], g["bp"])
    m = dgap(sa_, sb_, d)
    v, sv, yr = wk.voice, wk.sv, wk.season
    rng = random.Random(f"title-{yr}-{wk.tone}")
    kw = dict(A=A, B=B, sa=num(sa_, d), sb=num(sb_, d), m=num(m, d), season=yr)

    def line(fam, extra, nums):
        """This tone's phrasings, started at a different one each season (so back-to-back years differ)."""
        k = dict(kw, **extra)
        opts = v.options(TT[fam])
        if not opts:
            return None
        start = (yr + sum(map(ord, fam))) % len(opts)
        for i in range(len(opts)):
            t = _fmt(opts[(start + i) % len(opts)], **k)
            if t and v.book.claim(an_fix(t)):
                return t, list(nums)
        return None

    # who has been here before
    finals = {y: wk.lg.season(y).title_game() for y in wk.lg.years if y < yr}
    met = [y for y, tg in finals.items() if tg and {tg["a"], tg["b"]} == {a, b}]
    been = lambda pid: any(tg and pid in (tg["a"], tg["b"]) for tg in finals.values())
    if met:
        head = [line("open_rematch", dict(prev=max(met)), [yr, max(met)])]
    elif not been(a) and not been(b) and rng.random() < 0.7:
        head = [line("open_new", {}, [yr])]
    else:
        head = [line("open", {}, [yr])]
    fam = "close" if m < 6 else "blowout" if m >= 30 else "mid"
    head.append(line(fam, {}, [sa_, sb_, m]))

    mid = []
    if fa.get("top"):
        p_ = fa["top"].data["p"]
        mid.append(line("star", dict(p=p_["name"], pos=posf(p_["pos"]), pp=num(p_["pts"], 2)), [p_["pts"]]))
    bench = next((x for x in fb["list"] if x.type == "optimal" and x.kind == "would_have_won"), None)
    if bench:
        mid.append(line("rbench", dict(opt=bench.data["opt"]), bench.numbers))
    elif fb.get("top"):
        p_ = fb["top"].data["p"]
        mid.append(line("rstar", dict(p=p_["name"], pos=posf(p_["pos"]), pp=num(p_["pts"], 2)), [p_["pts"]]))
    road = sorted((x for x in sv.games if x["type"] == "playoffs" and x["week"] < g["week"] and a in (x["a"], x["b"])
                   and S.side(x, a)[0] > S.side(x, a)[2]), key=lambda x: x["week"])
    opps = [wk.name(S.side(x, a)[1]) for x in road]
    if len(opps) == 1:
        mid.append(line("road1", dict(o=opps[0]), []))
    elif len(opps) == 2:
        mid.append(line("road2", dict(o1=opps[0], o2=opps[1]), []))
    sf = sv.seeds_final()
    st = sv.standings(sv.reg_weeks)
    if sf.get(a) and a in st:
        rec, seed = st[a]["record"], sf[a]
        fam = "seed_top" if seed == 1 else "seed_low" if seed >= 4 else "seed_mid"
        mid.append(line(fam, dict(rec=rec_str(rec), seed=seed), rec_nums(rec) + [seed]))
    won = _titles_of(wk, a, yr)
    prev_won = [y for y in won if y < yr]
    if len(won) == 1:
        mid.append(line("first", {}, []))
    elif won:
        opts = [line("count", dict(k=len(won), kth=ordinal(len(won))), [len(won)])]
        if prev_won and prev_won[-1] == yr - 1:
            opts.append(line("repeat", dict(prev=yr - 1), [yr - 1]))
        elif prev_won and yr - prev_won[-1] >= 3:
            opts.append(line("drought", dict(last=prev_won[-1]), [prev_won[-1]]))
        opts = [o for o in opts if o]
        if opts:
            mid.append(rng.choice(opts))
    lost = _finals_lost(wk, b, yr)
    r_titles = _titles_of(wk, b, yr - 1)
    if lost >= 2:
        mid.append(line("rlost", dict(k=lost), [lost]))
    elif not been(b):
        mid.append(line("rfirst", {}, []))
    elif r_titles:
        mid.append(line("rchamp", dict(k=len(r_titles)), [len(r_titles)]))
    meet = [x for x in sv.games if x["type"] == "regular" and {x["a"], x["b"]} == {a, b} and x["ap"] != x["bp"]]
    if meet:
        aw = [x for x in meet if S.side(x, a)[0] > S.side(x, a)[2]]
        bw = [x for x in meet if x not in aw]
        if aw and bw:
            mid.append(line("reg_split", {}, []))
        elif bw:
            mid.append(line("reg_bwon", dict(w1=bw[-1]["week"]), [bw[-1]["week"]]))
        else:
            mid.append(line("reg_awon", dict(w1=aw[-1]["week"]), [aw[-1]["week"]]))
    if a in st:
        order = sorted(st, key=lambda p: -st[p]["pf"])
        rk = order.index(a) + 1
        if rk == 1:
            mid.append(line("pf_top", {}, []))
        elif rk >= 4:
            mid.append(line("pf_low", dict(kth=ordinal(rk)), [rk]))
    up = next((x for x in fa["list"] if x.type == "upset"), None)
    if up:
        mid.append(line("upset", dict(wp=up.data["wp"]), up.numbers))
    hh = wk.lg.h2h(a, b, (yr, wk.week))
    run_k, run_dir = 0, None
    if hh["streak"] and hh["streak"][0] in "WL" and int(hh["streak"][1:]) >= 2:
        run_k, run_dir = int(hh["streak"][1:]), hh["streak"][0]
    series = v.pick("gotw-series", h2h_options(wk, A, B, hh["record"], run_k, run_dir) + gotw_series(A, B, hh["record"]), "title")
    if series:
        mid.append((series, rec_nums(hh["record"]) + [run_k, sum(hh["record"].values())]))

    head = [x for x in head if x]
    mid = [x for x in mid if x]
    rng.shuffle(mid)
    tail = []
    if wk.kit:
        pools = [("runner_up", b, a), ("champion", a, b)]
        rng.shuffle(pools)
        for pool, who, opp in pools:
            lines = wk.kit.JABS.get(pool) or []
            for i in range(len(lines)):
                n_ = (yr * 5 + (pool == "champion") * 3 + i) % len(lines)   # a different joke each season
                jid = f"{pool}.{n_}"
                t = _fmt(lines[n_], n=wk.name(who), o=wk.name(opp))
                if jid in wk.jokes or not t or wk.banned_hit([a, b], t) or not wk.book.claim(an_fix(t)):
                    continue
                wk.jokes.add(jid)
                tail.append((t, [int(x) for x in re.findall(r"\d+", re.sub(r"\{\w+\}", " ", lines[n_]))]))
                break
    target = rng.randint(GOTW_MIN_TITLE + 20, GOTW_MAX_TITLE - 25)
    body = list(head)
    words = lambda xs: wc(" ".join(t for t, _ in xs))
    for x in mid:
        if words(body + tail) >= target:
            v.release(x[0])
            continue
        body.append(x)
    # one side's joke may go if it's long; the middle shrinks before that
    while words(body + tail) > GOTW_MAX_TITLE and len(body) > 2:
        v.release(body.pop()[0])
    while words(body + tail) > GOTW_MAX_TITLE and tail:
        v.release(tail.pop()[0])
    out = body + tail
    return " ".join(t for t, _ in out), [n for _, ns in out for n in ns]


def gotw_text(wk, g, mf):
    """90-150 words on the Game of the Week: result, who carried it, what it means, what's next. Every
    sentence stands alone, the winner's score comes first, and no phrasing repeats the rest of the recap."""
    a, b = (g["a"], g["b"]) if g["ap"] >= g["bp"] else (g["b"], g["a"])
    fa, fb = mf[a], mf[b]
    A, B = wk.name(a), wk.name(b)
    d = wk.dec(g)
    sa_, sb_ = max(g["ap"], g["bp"]), min(g["ap"], g["bp"])
    m = dgap(sa_, sb_, d)
    v = wk.voice
    kw = dict(A=A, B=B, ta=wk.team(a), tb=wk.team(b), sa=num(sa_, d), sb=num(sb_, d), m=num(m, d), N=wk.n)
    parts = []  # (slot, text, numbers, droppable order: 0 = core)

    def add(slot, family, tpls, extra, nums, drop=0, key="gotw"):
        k = dict(kw, **extra)
        t = v.pick("gotw-" + family, tpls, key, lambda x: _fmt(x, **k))
        if t:
            parts.append([slot, t, nums, drop])
        return t
    final = False
    if g["type"] == "playoffs" and wk.sv.round_label(g) == "Final" and sa_ != sb_:
        return title_text(wk, g, mf)
    add(0, "open", GOTW_OPEN, {}, [])
    if sa_ == sb_:
        add(1, "tie", GOTW_TIE, {}, [sa_, q(sa_, d)])
    else:
        verb = random.Random(f"{wk.season}-{wk.week}-{wk.tone}-gotw").choice(verb_win(float(m)))
        add(1, "result", GOTW_RESULT, {"v": verb}, [sa_, sb_, m])
    if fa.get("top") and fb.get("top"):
        pa_, pb_ = fa["top"].data["p"], fb["top"].data["p"]
        add(10, "top", GOTW_TOP, dict(pa=pa_["name"], posa=posf(pa_["pos"]), ppa=num(pa_["pts"], 2), pb=pb_["name"],
                                      posb=posf(pb_["pos"]), ppb=num(pb_["pts"], 2)), [pa_["pts"], pb_["pts"]])
    else:
        ra, rb = wk.rank[a], wk.rank[b]
        add(10, "rank", GOTW_RANK, dict(ra=ordinal(ra), rb=ordinal(rb)), [ra, rb, wk.n, sa_, sb_, q(sa_, d), q(sb_, d)])
    ap_a, ap_b = wk.allplay[a], wk.allplay[b]
    add(30, "allplay", GOTW_ALLPLAY, dict(aw=ap_a["w"], al=ap_a["l"], bw=ap_b["w"], bl=ap_b["l"]), rec_nums(ap_a) + rec_nums(ap_b), drop=3)
    hh = wk.lg.h2h(a, b, (wk.season, wk.week))
    run_k, run_dir = 0, None
    if hh["streak"] and hh["streak"][0] in "WL" and int(hh["streak"][1:]) >= 2:
        run_k, run_dir = int(hh["streak"][1:]), hh["streak"][0]
    series = v.pick("gotw-series", h2h_options(wk, A, B, hh["record"], run_k, run_dir) + gotw_series(A, B, hh["record"]), "gotw")
    if series:
        parts.append([39, series, rec_nums(hh["record"]) + [run_k, sum(hh["record"].values())], 0])
    for pid, f in ((a, fa), (b, fb)):
        X = wk.name(pid)
        for x in f["list"]:
            if x.type == "odds" and x.kind in ("up", "down"):
                add(41, "odds", GOTW_ODDS, dict(X=X, p0=x.data["p0"], p1=x.data["p1"]), x.numbers, drop=2, key=pid)
            elif x.type == "odds" and x.kind in ("clinched", "clinched_l"):
                add(41, "clinch", GOTW_CLINCH, dict(X=X), [], drop=1, key=pid)
            elif x.type == "odds" and x.kind == "eliminated":
                add(41, "elim", GOTW_ELIM, dict(X=X), [], drop=1, key=pid)
            elif x.type == "upset":
                add(24, "upset", GOTW_UPSET, dict(X=X, wp=x.data["wp"]), x.numbers, drop=2, key=pid)
            elif x.type == "optimal" and x.kind == "would_have_won":
                add(13, "bench", GOTW_BENCH, dict(X=X, opt=x.data["opt"]), x.numbers, drop=2, key=pid)
            elif x.type == "playoff" and x.kind in ("champion", "advance", "out", "runner_up"):
                t = render_fact(wk, pid, x, f["base"])
                if t:
                    parts.append([22, t, x.numbers, 1])
    proj_a = g.get("ap_proj") if g["a"] == a else g.get("bp_proj")
    proj_b = g.get("bp_proj") if g["a"] == a else g.get("ap_proj")
    if proj_a and proj_b:
        add(35, "proj", GOTW_PROJ, dict(pa=num(proj_a), pb=num(proj_b)), [proj_a, proj_b], drop=5)
    if g["type"] == "regular":
        st = wk.sv.standings(wk.week)
        add(40, "stand", GOTW_STAND, dict(reca=rec_str(st[a]["record"]), recb=rec_str(st[b]["record"])),
            rec_nums(st[a]["record"]) + rec_nums(st[b]["record"]), drop=4)
    g_a, g_b = _next_game(wk, a), _next_game(wk, b)
    if g_a and g_b:
        X, Y = wk.name(S.side(g_a, a)[1]), wk.name(S.side(g_b, b)[1])
        if S.side(g_a, a)[1] == b:
            add(90, "next1", ["{A} and {B} meet again next week.", "A rematch awaits: {A} and {B} play again next week."], {}, [])
        else:
            add(90, "next2", GOTW_NEXT2, dict(X=X, Y=Y), [])
    elif g_a or g_b:
        who, g2 = (a, g_a) if g_a else (b, g_b)
        add(90, "next1", GOTW_NEXT1, dict(A=wk.name(who), X=wk.name(S.side(g2, who)[1])), [])

    if wk.kit:
        j = pick_jab(wk, "gotw", "gotw", {}, [], pids=[a, b])
        if j:
            parts.append([85, j.text, [], 0])

    def text():
        return " ".join(p[1] for p in sorted(parts, key=lambda p: p[0]))
    pads = []
    for pid in (a, b):
        st_ = S.streak_of(wk.sv.results_seq(pid, wk.week))
        if st_ and st_[0] in "WL" and int(st_[1:]) >= 2:
            k = int(st_[1:])
            pads.append((20, "streak", GOTW_STREAK, dict(X=wk.name(pid), k=k, won="won" if st_[0] == "W" else "lost"), [k], pid))
    pw = wk.sv.power().get(wk.week, {})
    if a in pw and b in pw:
        pads.append((48, "power", GOTW_POWER, dict(pa=pw[a]["rank"], pb=pw[b]["rank"]), [pw[a]["rank"], pw[b]["rank"]], "gotw"))
    elo = wk.lg.elo_as_of(wk.season, wk.week)
    if a in elo and b in elo:
        pads.append((51, "elo", GOTW_ELO, dict(ea=num(elo[a], 0), eb=num(elo[b], 0)), [q(elo[a], 0), q(elo[b], 0)], "gotw"))
    if g["type"] != "regular":
        sf = wk.sv.seeds_final()
        if sf.get(a) and sf.get(b):
            pads.insert(0, (5, "seeds", GOTW_SEEDS, dict(sa=sf[a], sb=sf[b]), [sf[a], sf[b]], "gotw"))
    comb = q(sa_, d) + q(sb_, d)
    pads.append((32, "combined", GOTW_COMBINED, dict(c=num(comb, d)), [comb], "gotw"))
    if wk.median is not None:
        pads.append((33, "median", GOTW_MEDIAN, dict(med=num(wk.median, 2)), [wk.median], "gotw"))
    for slot, fam, tpls, extra, nums, key in pads:
        if wc(text()) >= (GOTW_MIN_TITLE if final else 90):
            break
        add(slot, fam, tpls, extra, nums, drop=6, key=key)
    while wc(text()) > (GOTW_MAX_TITLE if final else 150):
        cand = [p for p in parts if p[3]]
        if not cand:
            break
        worst = max(cand, key=lambda p: (p[3], p[0]))
        parts.remove(worst)
        v.release(worst[1])
    return text(), [x for p in parts for x in p[2]]


# --------------------------------------------------------------------------- every matchup (not just the Game of the Week)
# One paragraph per game about the battle itself: how it went, who carried it, the history between the two
# managers, what it means, and a joke (plus one of the owner's running jokes when there's one left this week).

MU_OPEN = {
    "broadcast": {"blowout": ["{A} vs. {B} was over early.", "This one got out of hand fast: {A} vs. {B}.", "{A} and {B} met, and only one of them competed."],
                  "close": ["{A} vs. {B} came down to the wire.", "{A} and {B} went the distance.", "Nobody could pull away in {A} vs. {B}."],
                  "shootout": ["{A} and {B} both brought their best.", "{A} vs. {B} was a shootout.", "Points everywhere in {A} vs. {B}."],
                  "ugly": ["{A} vs. {B} was not a showcase.", "Neither {A} nor {B} had much this week.", "{A} vs. {B} was a struggle on both sides."],
                  "plain": ["{A} took on {B}.", "{A} and {B} squared off.", "{A} met {B} this week.", "On to {A} vs. {B}."]},
    "hype": {"blowout": ["{A} went off on {B}!", "{A} vs. {B} was a demolition!"],
             "close": ["{A} vs. {B} was a nail-biter!", "{A} and {B} went down to the wire!"],
             "shootout": ["{A} vs. {B} was a fireworks show!", "{A} and {B} lit up the scoreboard!"],
             "ugly": ["{A} vs. {B} was a grind!", "{A} and {B} slugged it out!"],
             "plain": ["{A} vs. {B}, let's go!", "{A} and {B} went at it!"]},
    "analyst": {"plain": ["{A} ({ta}) vs. {B} ({tb}).", "Matchup: {A} ({ta}) against {B} ({tb})."]},
    "friendly": {"blowout": ["{A} vs. {B} was over by halftime of the early games.", "{B} would like to forget {A} vs. {B}."],
                 "close": ["{A} vs. {B} came down to the last few points.", "{A} and {B} kept each other sweating all weekend."],
                 "shootout": ["{A} and {B} both showed up this week.", "{A} vs. {B} was the fun kind of matchup."],
                 "ugly": ["{A} vs. {B} was a game somebody had to win.", "Neither {A} nor {B} will frame this one."],
                 "plain": ["{A} took on {B}.", "{A} and {B} squared off."]},
    "roast": {"blowout": ["{A} vs. {B} was a mugging with a box score.", "{B} showed up to face {A} and immediately regretted it.",
                          "{A} vs. {B} should have been stopped at halftime.", "{A} vs. {B} was less a matchup than a public service announcement."],
              "close": ["{A} vs. {B} was close because both of them kept making mistakes.", "{A} and {B} spent the week trying to lose to each other.",
                        "{A} vs. {B} went to the wire, mostly out of mutual incompetence.", "Nobody could pull away in {A} vs. {B}, which is an indictment of both."],
              "shootout": ["{A} and {B} both showed up, which is rare enough to mention.", "{A} vs. {B} was a real game, a novelty in this league.",
                           "{A} and {B} both put up numbers; only one of them has to explain the loss."],
              "ugly": ["{A} vs. {B} was a race to the bottom, and somebody had to win it.", "{A} vs. {B} was hard to watch from start to finish.",
                       "Two bad lineups met in {A} vs. {B}, and the scoreboard confirmed it.", "{A} vs. {B} set fantasy football back a few years."],
              "plain": ["{A} vs. {B}: somebody had to lose, and the league enjoyed it.", "{A} and {B} squared off, and one of them got embarrassed.",
                        "{A} vs. {B} was the kind of matchup only the two of them cared about.", "{A} met {B}, and the result was predictable in hindsight."]},
}
MU_RESULT = ["{A} ({ta}) {v} {B} ({tb}) {sa}-{sb}.", "{A} ({ta}) {v} {B} ({tb}) by {m}, {sa} to {sb}.", "Final: {A} ({ta}) {sa}, {B} ({tb}) {sb}.",
             "{A}'s {ta} {v} {B}'s {tb}, {sa}-{sb}.", "{A} ({ta}) finished {m} ahead of {B} ({tb}), {sa} to {sb}.",
             "The scoreboard: {A} ({ta}) {sa}, {B} ({tb}) {sb}.", "{A} ({ta}) took it from {B} ({tb}), {sa}-{sb}.",
             "{A} ({ta}) {v} {B} ({tb}), {sa}-{sb}, a {m}-point gap.", "{A} ({ta}) came out {m} ahead of {B} ({tb}), {sa}-{sb}.",
             "{B} ({tb}) fell to {A} ({ta}) {sa}-{sb}.", "{A} ({ta}) over {B} ({tb}), {sa}-{sb}."]
MU_TIE = ["{A} ({ta}) and {B} ({tb}) tied at {sa}.", "Dead even: {A} ({ta}) {sa}, {B} ({tb}) {sb}."]
MU_TOP = ["{pa} ({posa}) led {A} with {ppa}; {pb} ({posb}) had {ppb} for {B}.", "{A} leaned on {pa} ({posa}, {ppa}); {B}'s best was {pb} ({posb}, {ppb}).",
          "The difference makers: {pa} ({posa}) with {ppa} for {A}, {pb} ({posb}) with {ppb} for {B}.",
          "{pa} put up {ppa} at {posa} for {A}, and {pb} answered with {ppb} at {posb} for {B}.",
          "{A}'s top scorer, {pa} ({posa}), had {ppa}; {B}'s, {pb} ({posb}), had {ppb}.",
          "Top performers: {pa} ({posa}, {ppa}) for {A} and {pb} ({posb}, {ppb}) for {B}.",
          "{pa} ({posa}) scored {ppa} for {A}, more than {B}'s best, {pb} ({posb}), at {ppb}.",
          "For {A}, {pa} ({posa}) with {ppa}; for {B}, {pb} ({posb}) with {ppb}."]
MU_RANK = ["{A}'s {sa} was {ra} of {N} this week; {B}'s {sb} was {rb}.", "In the weekly scoring, {A} finished {ra} and {B} {rb} of {N}.",
           "{A} had the {ra}-best score of {N}, {B} the {rb}.", "Ranked against the league, {A}'s {sa} was {ra} and {B}'s {sb} was {rb}.",
           "{A} scored {ra} in the league this week; {B} was {rb} of {N}.", "Weekly scoring ranks: {A} {ra}, {B} {rb}, out of {N}.",
           "{A}'s {sa} placed {ra} of {N}; {B}'s {sb} placed {rb}.", "By the weekly rankings, {A} was {ra} and {B} {rb}."]
MU_BENCH = ["{X} had the win on the bench: the optimal lineup scored {opt}.", "{X}'s best possible lineup, {opt}, would have won this.",
            "{X} lost with {opt} available on the roster; the lineup choice decided it.", "The optimal lineup had {opt} for {X}. {X} didn't start it.",
            "{X} could have won with the roster on hand ({opt} possible) and didn't.", "Lineup regret for {X}: {opt} was sitting there."]
MU_FIRST = ["{A} and {B} had never met before this week.", "This was the first meeting ever between {A} and {B}.",
            "First time {A} and {B} have played each other.", "{A} and {B} met for the first time."]
MU_LAST = ["The last time they met, {ly} Week {lw}, {LW} won {ls1}-{ls2}.", "Their previous meeting went to {LW}, {ls1}-{ls2}, in {ly} Week {lw}.",
           "Last meeting: {ly} Week {lw}, {LW} {ls1}-{ls2}.", "Before this, {LW} had taken their {ly} Week {lw} meeting {ls1}-{ls2}.",
           "{LW} won the previous meeting, {ls1}-{ls2} in {ly} Week {lw}.", "Back in {ly} Week {lw}, {LW} beat {LL} {ls1}-{ls2}.",
           "The {ly} Week {lw} meeting went {LW}'s way, {ls1}-{ls2}.", "{LL} lost their previous meeting, {ls1}-{ls2} in {ly} Week {lw}."]
MU_LAST_SEASON = ["Earlier this season, in Week {lw}, {LW} won {ls1}-{ls2}.", "These two already met in Week {lw}, and {LW} won that one {ls1}-{ls2}.",
                  "{LW} took the Week {lw} meeting, {ls1}-{ls2}.", "Round one, back in Week {lw}, went to {LW}, {ls1}-{ls2}.",
                  "{LL} lost the first meeting this season, {ls1}-{ls2} in Week {lw}.", "In Week {lw}, {LW} beat {LL} {ls1}-{ls2}.",
                  "The Week {lw} meeting went {LW}'s way, {ls1}-{ls2}.", "{LW} won the earlier meeting this season, {ls1}-{ls2} (Week {lw})."]
MU_BIG = ["The series' biggest beatdown is still {X}'s {bm}-point win in {by}.", "{X} holds the biggest win in this series: {bm} points, in {by}.",
          "The most lopsided game between them: {X} by {bm} in {by}.", "{X} once beat {Y} by {bm} ({by}), the series' widest margin.",
          "Series low point for {Y}: a {bm}-point loss to {X} in {by}.", "{X}'s {bm}-point win in {by} remains the high-water mark of this series."]
MU_PLAYOFF = ["They've met {pk} times in the playoffs; {X} has won {pw}.", "Playoff history: {pk} meetings, {pw} won by {X}.",
              "In the playoffs, {X} is {pw}-{pl} against {Y}.", "{X} has won {pw} of their {pk} playoff meetings."]
MU_PLAYOFF_1 = ["They've met once in the playoffs, and {X} won it.", "{X} beat {Y} in their only playoff meeting.",
                "In the playoffs, {X} is 1-0 against {Y}.", "{Y} still hasn't gotten over losing their one playoff meeting to {X}."]
MU_POINTS = ["Across the series, {X} has outscored {Y} {pa}-{pb}.", "All-time in this matchup, {X} leads in points, {pa} to {pb}.",
             "Total points in the series: {X} {pa}, {Y} {pb}.", "{X} has scored {pa} points against {Y}, who has {pb} going the other way."]
MU_STAND = ["{A} moves to {reca}; {B} drops to {recb}.", "Records now: {A} {reca}, {B} {recb}.", "{A} is {reca} after this one, {B} {recb}.",
            "The standings show {A} at {reca} and {B} at {recb}.", "{A} improves to {reca}, {B} falls to {recb}.", "After the week, {A} sits {reca} and {B} {recb}."]
MU_ODDS = {"broadcast": ["{X}'s playoff odds moved from {p0} to {p1}.", "The result swung {X}'s playoff odds from {p0} to {p1}.",
                         "{X} went from {p0} to {p1} in the playoff odds.", "Playoff odds for {X}: {p0} before, {p1} now."]}
MU_ODDS_DOWN = {"broadcast": MU_ODDS["broadcast"],
                "roast": ["{X}'s playoff odds went from {p0} to {p1}, and the trend is not {X}'s friend.", "{X} went from {p0} to {p1} in the playoff odds; plan accordingly.",
                          "The collapse shows up in the odds: {X} from {p0} to {p1}.", "{X}'s playoff odds sank from {p0} to {p1}. The model has noticed."]}
MU_ODDS_UP = {"broadcast": MU_ODDS["broadcast"],
              "roast": ["{X}'s playoff odds jumped from {p0} to {p1}; enjoy it while it lasts.", "{X} went from {p0} to {p1} in the playoff odds, mostly on somebody else's incompetence.",
                        "The model now likes {X}: {p0} to {p1}. The model has been fooled before.", "{X}'s playoff odds climbed from {p0} to {p1}. Don't get comfortable."]}
MU_ELIM = ["The loss eliminates {X} from the playoff race.", "{X} is now officially out of the playoff picture.", "{X}'s playoff hopes end here.",
           "{X} is mathematically done.", "That's it for {X}'s playoff chances."]
MU_CLINCH = ["{X} clinched a playoff spot with it.", "{X} locked up a playoff berth.", "{X} is in the playoffs.", "The win punched {X}'s playoff ticket."]


def _mu_series_bits(wk, a, b, g):
    """History between a and b before this game: (family, templates, kw, numbers) candidates, most interesting first."""
    A, B = wk.name(a), wk.name(b)
    hh = wk.lg.h2h(a, b, (wk.season, wk.week))
    prev = [x for x in hh["games"] if (x["season"], x["week"]) < (g["season"], g["week"])]
    out = []
    if not prev:
        return [("first", MU_FIRST, {}, [])], hh
    last = prev[-1]
    lw_ = last["a"] if last["ap"] >= last["bp"] else last["b"]
    ll_ = last["b"] if lw_ == last["a"] else last["a"]
    if last["ap"] != last["bp"]:
        hi, lo = max(last["ap"], last["bp"]), min(last["ap"], last["bp"])
        ws, ls, _, _ = S.pair_text(hi, lo)
        same = int(last["season"]) == int(wk.season)
        out.append(("last-season" if same else "last", MU_LAST_SEASON if same else MU_LAST,
                    dict(ly=last["season"], lw=last["week"], LW=wk.name(lw_), LL=wk.name(ll_), ls1=ws, ls2=ls),
                    [int(last["season"]), last["week"], hi, lo]))
    big = max(prev, key=lambda x: abs(x["ap"] - x["bp"]))
    if len(prev) >= 3 and abs(big["ap"] - big["bp"]) >= 25:
        X = big["a"] if big["ap"] > big["bp"] else big["b"]
        Y = big["b"] if X == big["a"] else big["a"]
        hi, lo = max(big["ap"], big["bp"]), min(big["ap"], big["bp"])
        _, _, mt, dd = S.pair_text(hi, lo)
        out.append(("big", MU_BIG, dict(X=wk.name(X), Y=wk.name(Y), bm=mt, by=big["season"]),
                    [dgap(hi, lo, dd), int(big["season"]), hi, lo]))
    po = [x for x in prev if x["type"] == "playoffs"]
    if po:
        aw = sum(1 for x in po if (x["ap"] > x["bp"]) == (x["a"] == a))
        X, Y, pw = (a, b, aw) if aw >= len(po) - aw else (b, a, len(po) - aw)
        out.insert(0, ("playoff1" if len(po) == 1 else "playoff", MU_PLAYOFF_1 if len(po) == 1 else MU_PLAYOFF,
                       dict(X=wk.name(X), Y=wk.name(Y), pk=len(po), pw=pw, pl=len(po) - pw), [len(po), pw, len(po) - pw, 1, 0]))
    if len(prev) >= 4:
        pa_, pb_ = hh["pf"], hh["pa"]
        X, Y, px, py = (A, B, pa_, pb_) if pa_ >= pb_ else (B, A, pb_, pa_)
        out.append(("points", MU_POINTS, dict(X=X, Y=Y, pa=num(px), pb=num(py)), [px, py]))
    return out, hh


MU_MAX_BRUTAL = 150   # a brutal matchup write-up has room for both jokes
BRUTAL_MU = B.MU      # (matchup_text uses B for a team name)


def matchup_text(wk, g, mf):
    """70-130 words on one game: the battle, who carried it, the history between them, what it means, a joke."""
    a, b = (g["a"], g["b"]) if g["ap"] >= g["bp"] else (g["b"], g["a"])
    fa, fb = mf[a], mf[b]
    A, B = wk.name(a), wk.name(b)
    d = wk.dec(g)
    sa_, sb_ = max(g["ap"], g["bp"]), min(g["ap"], g["bp"])
    m = dgap(sa_, sb_, d)
    v = wk.voice
    key = f"mu-{a}-{b}"
    kw = dict(A=A, B=B, ta=wk.team(a), tb=wk.team(b), sa=num(sa_, d), sb=num(sb_, d), m=num(m, d), N=wk.n)
    parts = []   # [slot, text, numbers, drop order (0 = keep)]
    brutal = wk.tone == "brutal"

    def mu(name, base):   # the brutal voice's own matchup lines, where it has them
        return BRUTAL_MU.get(name, base) if brutal else base

    def add(slot, family, tpls, extra, nums, drop=0, k=key):
        kk = dict(kw, **extra)
        t = v.pick("mu-" + family, tpls, k, lambda x: _fmt(x, **kk))
        if t:
            parts.append([slot, t, nums, drop])
        return t
    med = wk.median
    kind = ("blowout" if m >= 40 else "close" if m < 5 else
            "shootout" if med is not None and sb_ > med else "ugly" if med is not None and sa_ < med else "plain")
    opens = MU_OPEN.get(wk.tone) or MU_OPEN["broadcast"]
    add(0, "open-" + kind, opens.get(kind) or opens["plain"], {}, [], drop=0 if brutal else 7)
    if sa_ == sb_:
        add(1, "tie", mu("TIE", MU_TIE), {}, [sa_, q(sa_, d)])
    else:
        verb = random.Random(f"{wk.season}-{wk.week}-{wk.tone}-{key}").choice(verb_win(float(m)))
        add(1, "result", mu("RESULT", MU_RESULT), {"v": verb}, [sa_, sb_, m])
    if fa.get("top") and fb.get("top"):
        pa_, pb_ = fa["top"].data["p"], fb["top"].data["p"]
        add(10, "top", mu("TOP", MU_TOP), dict(pa=pa_["name"], posa=posf(pa_["pos"]), ppa=num(pa_["pts"], 2), pb=pb_["name"],
                                    posb=posf(pb_["pos"]), ppb=num(pb_["pts"], 2)), [pa_["pts"], pb_["pts"]], drop=3)
    else:
        ra, rb = wk.rank[a], wk.rank[b]
        add(10, "rank", mu("RANK", MU_RANK), dict(ra=ordinal(ra), rb=ordinal(rb)), [ra, rb, wk.n, sa_, sb_, q(sa_, d), q(sb_, d)], drop=3)
    hurt = next(((pid_, x, f_) for pid_, f_ in ((a, fa), (b, fb)) for x in f_["list"] if x.type == "injury"), None)
    if hurt:
        t = render_fact(wk, hurt[0], hurt[1], hurt[2]["base"])
        if t:
            parts.append([12, t, hurt[1].numbers, 0 if brutal else 3])
    for x in fb["list"]:
        if x.type == "optimal" and x.kind == "would_have_won":
            add(13, "bench", mu("BENCH", MU_BENCH), dict(X=B, opt=x.data["opt"]), x.numbers, drop=0 if brutal else 2)
    # the history between them: the series record first, then the best of the rest
    bits, hh = _mu_series_bits(wk, a, b, g)
    run_k, run_dir = 0, None
    if hh["streak"] and hh["streak"][0] in "WL" and int(hh["streak"][1:]) >= 2:
        run_k, run_dir = int(hh["streak"][1:]), hh["streak"][0]
    if hh["games"] and len(hh["games"]) > 1:
        series = v.pick("mu-series", h2h_options(wk, A, B, hh["record"], run_k, run_dir) + gotw_series(A, B, hh["record"]), key)
        if series:
            parts.append([20, series, rec_nums(hh["record"]) + [run_k, sum(hh["record"].values())], 0])
    for i, (fam, tpls, extra, nums) in enumerate(bits[:2]):
        add(21 + i, fam, tpls, extra, nums, drop=1 if i == 0 else 4)
    # what it means
    for pid, f in ((a, fa), (b, fb)):
        X = wk.name(pid)
        for x in f["list"]:
            if x.type == "odds" and x.kind in ("up", "down"):
                add(40, "odds-" + x.kind, mu("ODDS_UP", MU_ODDS_UP) if x.kind == "up" else mu("ODDS_DOWN", MU_ODDS_DOWN), dict(X=X, p0=x.data["p0"], p1=x.data["p1"]), x.numbers, drop=5, k=pid)
            elif x.type == "odds" and x.kind in ("clinched", "clinched_l"):
                add(40, "clinch", mu("CLINCH", MU_CLINCH), dict(X=X), [], drop=4, k=pid)
            elif x.type == "odds" and x.kind == "eliminated":
                add(40, "elim", mu("ELIM", MU_ELIM), dict(X=X), [], drop=4, k=pid)
            elif x.type == "playoff" and x.kind in ("champion", "advance", "out", "runner_up"):
                t = render_fact(wk, pid, x, f["base"])
                if t:
                    parts.append([38, t, x.numbers, 1])
    if g["type"] == "regular":
        st = wk.sv.standings(wk.week)
        add(42, "stand", mu("STAND", MU_STAND), dict(reca=rec_str(st[a]["record"]), recb=rec_str(st[b]["record"])),
            rec_nums(st[a]["record"]) + rec_nums(st[b]["record"]), drop=6)
    # a joke, and a running joke if one of them still has one to spend this week
    if wk.kit:
        # the brutal voice jokes about both sides (the loser first) and keeps both jokes; the harsh voice one, on the winner
        for n_, (pid, f) in enumerate(((b, fb), (a, fa)) if brutal else ((a, fa),)):
            for pool in _primary_pools(wk, pid, f):
                kn = _jab_kw(wk, pid, f, pool)
                j = kn and pick_jab(wk, pool, f"mu-{pid}", kn[0], kn[1], [a, b], slot=60 + n_, weight=1)
                if j:
                    parts.append([60 + n_, j.text, j.numbers, (0 if n_ == 0 else 2) if brutal else 5])   # brutal: odds and records go first
                    break
        for pid in (b, a):
            bf = roast_bit(wk, pid, mf[pid])
            if bf and bf.data["bit"] not in wk.owner_text[:-1]:
                parts.append([70, bf.text, [], 3])
                break
            if bf:
                wk.owner_text.pop()

    def text():
        return " ".join(p[1] for p in sorted(parts, key=lambda p: p[0]))
    while wc(text()) > (MU_MAX_BRUTAL if brutal else 130):
        cand = [p for p in parts if p[3]]
        if not cand:
            break
        worst = max(cand, key=lambda p: (p[3], p[0]))
        parts.remove(worst)
        v.release(worst[1])
    return text(), [x for p in parts for x in p[2]]


def _award_dec(wk, a):
    """Decimals for an award: the one stored with it, else its team's game (2 in a close pair)."""
    i = a["info"]
    if "dec" in i:
        return i["dec"]
    g = wk.game_of(a["pid"])
    return wk.dec(g) if g else 1


def award_context(wk, a):
    """25 words or fewer of context for one award, with the numbers used. Scores carry the same decimals
    as everywhere else in the recap, and every gap is computed from the numbers shown."""
    i = a["info"]
    pid = a["pid"]
    d = _award_dec(wk, a)
    sc = wk.score.get(pid)
    kw = {"s": num(sc, d) if sc is not None else "", "o": wk.name(i["opp"]) if i.get("opp") else "", "N": wk.n}
    nums = [sc, q(sc, d), wk.n] if sc is not None else [wk.n]
    if "allplay" in i:
        ap = i["allplay"]
        kw.update(w=ap["w"], l=ap["l"], tt=f"-{ap['t']}" if ap["t"] else "")
        nums += rec_nums(ap)
    if "ws" in i:
        ws, ls, mt, dd = S.pair_text(i["ws"], i["ls"])
        kw.update(ws=ws, ls=ls, m=mt)
        nums += [i["ws"], i["ls"], dgap(i["ws"], i["ls"], dd)]
    elif "ls" in i and sc is not None:
        kw.update(ws=num(sc, d), ls=num(i["ls"], d))
        nums += [i["ls"]]
    if "rank" in i:
        rk = i["rank"]
        kw.update(rk=ordinal(rk), rkb="best" if rk == 1 else ordinal(rk) + "-best")
        nums += [rk]
    if "optimal" in i:
        kw.update(opt=num(i["optimal"], d))
        nums.append(i["optimal"])
    if "opp_score" in i:
        kw.update(os=num(i["opp_score"], d), by=num(dgap(i["optimal"], i["opp_score"], d), d))
        nums += [i["opp_score"], dgap(i["optimal"], i["opp_score"], d)]
    if "player" in i:
        pp = i.get("pts")
        if pp is None:
            nv = numbers_in(a["value"])
            pp = nv[0][1] if nv else 0
        kw.update(player=i["player"], pos=posf(i.get("pos", "")), pp=num(pp, 2))
        nums.append(pp)
    if "wp" in i:
        s_, v_, _ = odds_bits(i["wp"])
        kw.update(wp=s_, src="Yahoo" if i.get("source") == "yahoo" else "Elo")
        nums += [v_]
    if "share" in i:
        kw["share"] = S.share_pct(i["share"])
        nums += [_amnum(kw["share"])]
    if "eff" in i:
        kw["eff"] = S.share_pct(i["eff"])
        nums += [_amnum(kw["eff"])]
    if "proj" in i:
        dd = dgap(i["score"], i["proj"], d)
        kw.update(proj=num(i["proj"], d), sd=signed(dd, d), d=num(abs(dd), d))
        nums += [i["proj"], abs(dd)]
    if "starters" in i:
        kw.update(bench=num(i.get("bench", 0), d), st=num(i["starters"], d))
        nums += [i.get("bench", 0), i["starters"]]
    if "since" in i:
        kw.update(fw=i["since"], how={"add": "pickup", "trade": "trade pickup"}.get(i.get("how"), "pickup"))
        nums.append(i["since"])
    pool = (wk.kit.AWARD_ROAST if wk.kit else AWARD_CONTEXT).get(a["id"], [])
    text = wk.voice.pick("award-" + a["id"], pool, pid, lambda x: _fmt(x, **kw)) or ""
    if not text and wk.kit:
        text = wk.voice.pick("award-" + a["id"] + "-plain", AWARD_CONTEXT.get(a["id"], []), pid, lambda x: _fmt(x, **kw)) or ""
    if wc(text) > 25:
        text = " ".join(text.split()[:25]).rstrip(",;:") + "."
    if wk.banned_hit([pid, i.get("opp")], text):
        wk.voice.release(text)
        text = ""
    return text, nums


# --------------------------------------------------------------------------- headline and lede

# Headlines are in sentence case: the first word capitalized, then only names (managers, teams, the Plate's
# name, the Belt). Each story type has several patterns, rotated by week, so no pattern dominates a season.
HEAD_MAIN = {
    "plate_first": ["{L} gets {pm}", "{PC} goes to {L}", "{L} finishes last and takes {pm}"],
    "plate_repeat": ["{PC} stays with {L}", "{L} keeps {pm} for another year", "{L} finishes last again and keeps {pm}"],
    "plate_clinch": ["{L} locks up {pm}", "{PC} is headed to {L}", "{L} clinches last place and {pm}"],
    "title_split": ["{A} and {C} split the {season} title", "{A} and {C} share the {season} championship",
                    "{season} title split between {A} and {C}"],
    "title": ["{A} wins the {season} title", "{A} is the {season} champion", "{A} beats {B} for the {season} title",
              "{A} takes the {season} crown"],
    "clinch": ["{X} clinches a playoff spot", "{X} punches a playoff ticket", "{X} locks up a playoff berth"],
    "clinch2": ["{X} clinch playoff spots", "{X} lock up playoff berths", "{X} punch playoff tickets"],
    "elim": ["{X} is eliminated from playoff contention", "{X} falls out of the playoff race", "{X}'s playoff hopes are over"],
    "elim2": ["{X} are eliminated from playoff contention", "{X} fall out of the playoff race"],
    "record_high": ["{A} sets a league record with {s}", "Record book: {A} hangs {s} on {B}",
                    "{A}'s {s} is the highest score in league history"],
    "record_margin": ["{A} beats {B} by {m}, a league record", "Record book: {A} wins by {m}"],
    "record_low": ["{A}'s {s} is a new league low", "Record book: {A} sinks to {s}"],
    "upset": ["{A} stuns {B} as a {p} underdog", "Upset: {A} beats {B} with {p} pregame odds",
              "{A} takes down {B} despite {p} pregame odds"],
    "top": ["{A} drops {s} on {B}", "{A} tops the league with {s}", "{A} hangs {s} on {B}", "{A} leads all scorers with {s}",
            "Top score of the week: {A} with {s}", "{A} posts {s}, the week's best", "{A}'s {s} paces the league"],
}
HEAD_SECOND = {
    "lowest": ["{T} bottoms out at {s}"],
    "low": ["{T} stumbles at {s}", "{T} stalls at {s}", "{T} is stuck at {s}"],
    "blowout": ["{W} routs {L} by {m}", "{W} beats {L} by {m}"],
    "nail": ["{W} edges {L} by {m}", "{W} survives {L} by {m}"],
    "plate": ["{L} gets {pm}", "{pm} goes to {L}"],
    "plate_repeat": ["{L} keeps {pm}", "{pm} stays with {L}"],
}


def _names(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def headline(wk, awards, mf, target, belt_change, ceremony):
    """(headline of 70 characters or fewer, pattern id, numbers). Priority: the Plate decided, the title
    decided, clinches and eliminations, league records, a big upset (winner's pregame odds 25% or less),
    then the top score; a second clause adds the low score, a blowout or a nail-biter."""
    by = {a["id"]: a for a in awards}
    pname = wk.lg.plate_name()
    pm = S.plate_mid(pname)
    rot = wk.season + wk.week
    cands = []  # (kind, format values, numbers, subject pids)

    def facts_of(ftype, kinds):
        return [(p, f) for p in sorted(mf) for f in mf[p]["list"] if f.type == ftype and f.kind in kinds]
    if ceremony:
        cands.append(("plate_repeat" if ceremony["repeat"] else "plate_first", dict(L=wk.name(ceremony["pid"])), [], [ceremony["pid"]]))
    pc = facts_of("plate_clinched", ("",))
    if pc and not ceremony:
        cands.append(("plate_clinch", dict(L=wk.name(pc[0][0])), [], [pc[0][0]]))
    split = facts_of("playoff", ("champion_split",))
    co = [p for p, _ in facts_of("playoff", ("co_champion",))]
    if split or co:
        a_, c_ = (split[0][0] if split else wk.sv.champion()), (co[0] if co else wk.lg.co_champion(wk.season))
        cands.append(("title_split", dict(A=wk.name(a_), C=wk.name(c_), season=wk.season), [wk.season], [a_, c_]))
    ch = facts_of("playoff", ("champion",))
    if ch:
        p = ch[0][0]
        cands.append(("title", dict(A=wk.name(p), B=wk.name(mf[p]["opp"]), season=wk.season), [wk.season], [p, mf[p]["opp"]]))
    cl = [p for p, _ in facts_of("odds", ("clinched", "clinched_l"))]
    el = [p for p, _ in facts_of("odds", ("eliminated",))]
    if cl:
        cands.append(("clinch" if len(cl) == 1 else "clinch2", dict(X=_names([wk.name(p) for p in cl[:3]])), [], cl))
    if el:
        cands.append(("elim" if len(el) == 1 else "elim2", dict(X=_names([wk.name(p) for p in el[:3]])), [], el))
    for p, f in facts_of("record", ("league_high", "league_margin", "league_low")):
        x = mf[p]
        k = {"league_high": "record_high", "league_margin": "record_margin", "league_low": "record_low"}[f.kind]
        cands.append((k, dict(A=wk.name(p), B=wk.name(x["opp"]), s=x["base"]["s"], m=x["base"]["m"]),
                      [x["me"], q(x["me"], x["d"]), x["margin"]], [p, x["opp"]]))
    u = by.get("upset")
    if u and u["info"]["wp"] <= 0.25:
        p_, pv, _ = odds_bits(u["info"]["wp"])
        cands.append(("upset", dict(A=wk.name(u["pid"]), B=wk.name(u["info"]["opp"]), p=p_), [pv], [u["pid"], u["info"]["opp"]]))
    top = by.get("top_dog")
    if top:
        p = top["pid"]
        cands.append(("top", dict(A=wk.name(p), B=wk.name(mf[p]["opp"]), s=mf[p]["base"]["s"]), [mf[p]["me"], q(mf[p]["me"], mf[p]["d"])],
                      [p, mf[p]["opp"]]))
    if not cands:
        return f"Week {wk.week} is in the books", "plain.0", [wk.week]
    kind, kw, nums, subj = cands[0]
    kw = dict(kw, pm=pm, PC=pname)
    roast = bool(wk.kit)
    tpls = (wk.kit.HEAD_ROAST if roast else HEAD_MAIN)[kind]
    order = [(rot + i) % len(tpls) for i in range(len(tpls))]
    main, idx = None, 0
    for i in order:
        t = _fmt(tpls[i], **kw)
        if t and len(t) <= 70:
            main, idx = t, i
            break
    if not main:
        main, idx = _fmt(tpls[order[0]], **kw)[:70].rstrip(), order[0]
    # the second clause
    seconds = []
    if ceremony and kind not in ("plate_first", "plate_repeat"):
        cp = ceremony["pid"]
        seconds.append(("plate_repeat" if ceremony["repeat"] else "plate", dict(L=wk.name(cp)), [], cp))
    opts = []
    if target and target in wk.score and target not in subj and mf[target]["result"] == "L":
        lowest = wk.score[target] == min(wk.score.values())
        x = mf[target]
        opts.append(("lowest" if lowest and rot % 2 == 0 else "low", dict(T=wk.name(target), s=x["base"]["s"]), [x["me"], q(x["me"], x["d"])], target))
    bl = by.get("blowout")
    if bl and bl["pid"] not in subj and bl["info"]["opp"] not in subj:
        ws, ls, mt, dd = S.pair_text(bl["info"]["ws"], bl["info"]["ls"])
        if dgap(bl["info"]["ws"], bl["info"]["ls"], dd) >= 40:
            opts.append(("blowout", dict(W=wk.name(bl["pid"]), L=wk.name(bl["info"]["opp"]), m=mt), [dgap(bl["info"]["ws"], bl["info"]["ls"], dd)], bl["pid"]))
    nb = by.get("nail_biter")
    if nb and nb["pid"] not in subj and nb["info"]["opp"] not in subj:
        ws, ls, mt, dd = S.pair_text(nb["info"]["ws"], nb["info"]["ls"])
        if dgap(nb["info"]["ws"], nb["info"]["ls"], dd) < 2:
            opts.append(("nail", dict(W=wk.name(nb["pid"]), L=wk.name(nb["info"]["opp"]), m=mt), [dgap(nb["info"]["ws"], nb["info"]["ls"], dd)], nb["pid"]))
    if opts:
        k0 = rot % len(opts)
        seconds += opts[k0:] + opts[:k0]
    head, hn = main, list(nums)
    for sk, skw, snums, _ in seconds:
        stp = (wk.kit.HEAD_SECOND_ROAST if roast else HEAD_SECOND)[sk]
        t = _fmt(stp[(rot // 2) % len(stp)], **dict(skw, pm=pm))
        if t and len(main) + 2 + len(t) <= 70:
            head, hn = main + "; " + t, hn + snums
            break
    return head, f"{'b-' if wk.tone == 'brutal' else 'r-' if wk.tone == 'roast' else 'f-' if roast else ''}{kind}.{idx}", hn + [wk.week]


LEDE_TOP = {"broadcast": ["{A} owned Week {w}, posting {s} points against {B}, a score that would have gone {aw}-{al} against every team.",
                          "Week {w} belonged to {A}, whose {s} topped the league and beat {B}.",
                          "Nobody scored more in Week {w} than {A}, who put up {s} against {B}."],
            "hype": ["WEEK {w} WAS ALL {AU}: {s} points and a week worth {aw}-{al} against every team!", "{A} lit up Week {w} with {s} points against {B}!"],
            "analyst": ["Week {w}'s top score was {A}'s {s} against {B}, good for {aw}-{al} against every team.",
                        "{A} led Week {w} with {s} points against {B}, a {aw}-{al} result against every team."],
            "roast": ["{A} put up {s} in Week {w}, a week worth {aw}-{al} against every team, so brace for the victory lap.",
                      "{A} scored {s} against {B} in Week {w}, and the group chat will hear about it all week."]}
LEDE_LOWEST = {"broadcast": ["At the other end, {T} managed {s} in a loss to {o}, the week's lowest score.",
                             "{T} had the rough afternoon: {s} points, the week's low, and a loss to {o}."],
               "hype": ["{T} hit a wall at {s}, the week's low, but there's always next week."],
               "analyst": ["The low end: {T}, {s} ({rk} of {N}), a loss to {o}."],
               "roast": ["Meanwhile {T} scored {s}, dead last of {N}, and {o} said thank you.",
                         "{T} brought {s} points, the week's worst, to a game against {o}."]}
LEDE_LOW = {"broadcast": ["{T} had a rough afternoon too: {s} points, {rk} of {N}, and a loss to {o}.",
                          "{T} managed just {s} in a loss to {o}, {rk} of {N}."],
            "hype": ["{T} stalled at {s} against {o}, but there's always next week."],
            "analyst": ["{T} scored {s} ({rk} of {N}) in a loss to {o}."],
            "roast": ["Meanwhile {T} scored {s}, {rk} of {N}, and {o} said thank you.",
                      "{T} brought {s} points to a game against {o}, {rk} of {N}."]}


LEDE_TITLE = {"broadcast": ["{C} won the {season} title, beating {R} {cs}-{rs} in Week {w}.",
                             "The {season} championship belongs to {C}, a {cs}-{rs} winner over {R} in Week {w}."],
              "hype": ["{C} IS THE {season} CHAMPION, taking down {R} {cs}-{rs} in Week {w}!"],
              "analyst": ["{C} won the {season} final over {R}, {cs}-{rs}, in Week {w}."],
              "roast": ["{C} beat {R} {cs}-{rs} in Week {w} for the {season} title, and the league will never hear the end of it.",
                        "{R} had one game to win in Week {w} and lost it {cs}-{rs}, so {C} is the {season} champion."],
              "brutal": ["{C} won the {season} title by beating {R} {cs}-{rs} in Week {w}, and {R} gets to live with that {m}-point gap forever.",
                         "{R} reached the {season} final and folded, {cs}-{rs}, handing {C} a title and the league a year of insufferable gloating.",
                         "In the {season} final in Week {w}, {C} beat {R} {cs}-{rs}, so one of them is a champion and the other is a punchline."]}


def lede(wk, awards, gotw, target, belt_change, ceremony):
    """Two or three sentences: the top score, the week's roast target (superlatives only if earned), then
    the money, the Plate or the Game of the Week."""
    by = {a["id"]: a for a in awards}
    v = wk.voice
    out, nums = [], []
    top = by.get("top_dog")
    tg = next((g for g in wk.games if g["type"] == "playoffs" and wk.sv.round_label(g) == "Final" and g["ap"] != g["bp"]), None)
    if tg:
        c, r = (tg["a"], tg["b"]) if tg["ap"] > tg["bp"] else (tg["b"], tg["a"])
        d = wk.dec(tg)
        m = dgap(wk.score[c], wk.score[r], d)
        kw = dict(C=wk.name(c), R=wk.name(r), cs=num(wk.score[c], d), rs=num(wk.score[r], d), m=num(m, d), season=wk.season, w=wk.week)
        t = v.pick("lede-title", LEDE_TITLE, "lede", lambda x: _fmt(x, **kw))
        if t:
            out.append(t)
            nums += [wk.score[c], wk.score[r], q(wk.score[c], d), q(wk.score[r], d), m, wk.season, wk.week]
            top = None   # the title leads; the week's top score can wait
    if top:
        p = top["pid"]
        ap = wk.allplay[p]
        g = wk.game_of(p)
        d = wk.dec(g)
        o = S.side(g, p)[1]
        kw = dict(A=wk.name(p), AU=wk.name(p).upper(), B=wk.name(o), w=wk.week, s=num(wk.score[p], d), aw=ap["w"], al=ap["l"])
        t = v.pick("lede-top", LEDE_TOP, "lede", lambda x: _fmt(x, **kw))
        if t:
            out.append(t)
            nums += [wk.score[p], q(wk.score[p], d), wk.week] + rec_nums(ap)
    if target and target in wk.score and (not top or target != top["pid"]):
        g = wk.game_of(target)
        me, o, op, _, _ = S.side(g, target)
        if me < op:
            d = wk.dec(g)
            rk = wk.rank[target]
            lowest = me == min(wk.score.values())
            kw = dict(T=wk.name(target), s=num(me, d), o=wk.name(o), rk=ordinal(rk), N=wk.n)
            t = v.pick("lede-low", LEDE_LOWEST if lowest else LEDE_LOW, "lede", lambda x: _fmt(x, **kw))
            if t and not wk.banned_hit([target], t):
                out.append(t)
                nums += [me, q(me, d), rk, wk.n]
            elif t:
                v.release(t)
    pu = wk.lg.purse(wk.season)
    third = None
    if pu and pu["results"] and wk.week == max(wk.sv.final_weeks or [0]):
        bits = [f"{wk.name(r['pid'])} {money(r['amount'])}" for r in pu["results"] if r["pid"] and r["amount"]]
        if bits:
            third = "The money: " + ", ".join(bits) + "."
            nums += [r["amount"] for r in pu["results"]]
    elif ceremony:
        st = wk.sv.standings(wk.sv.reg_weeks)[ceremony["pid"]]["record"]
        pm = S.plate_mid(wk.lg.plate_name())
        third = f"The regular season is in the books, and {wk.name(ceremony['pid'])} finishes last at {rec_str(st)} and gets {pm}."
        nums += rec_nums(st)
    elif gotw is not None and gotw.get("ap") is not None and gotw["ap"] != gotw["bp"]:
        a, b = (gotw["a"], gotw["b"]) if gotw["ap"] >= gotw["bp"] else (gotw["b"], gotw["a"])
        ws, ls, _, dd = S.pair_text(max(gotw["ap"], gotw["bp"]), min(gotw["ap"], gotw["bp"]))
        third = v.pick("lede-gotw", [f"The Game of the Week went to {wk.name(a)}, {ws}-{ls} over {wk.name(b)}.",
                                     f"{wk.name(a)} took the Game of the Week from {wk.name(b)}, {ws}-{ls}."], "lede")
        if third:
            out.append(third)
            third = None
        nums += [gotw["ap"], gotw["bp"]]
    if third and v.book.claim(third):
        out.append(third)
    return " ".join(out[:3]), nums


# --------------------------------------------------------------------------- the facts check

_NUM = re.compile(r"(?<![A-Za-z])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(%?)")


def numbers_in(text, names=()):
    for n in names:
        if n and any(c.isdigit() for c in n):
            text = text.replace(n, " ")
    out = []
    for m in _NUM.finditer(text or ""):
        whole, frac, pc = m.group(1), m.group(2), m.group(3)
        v = float(whole.replace(",", "") + ("." + frac if frac else ""))
        out.append((m.group(0), v, len(frac) if frac else 0, bool(pc)))
    return out


def traceable(v, d, is_pct, pool):
    """Is a number shown with d decimals one of the registered numbers, rounded by the display rule?"""
    for n in pool:
        if n is None or isinstance(n, bool):
            continue
        x = abs(float(n))
        if abs(float(q(x, d)) - v) < 1e-6:
            return True
        if is_pct and 0 <= x <= 1 and abs(float(q(x * 100, d)) - v) < 1e-6:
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

def build_weekly(lg, season, week=None, tone=DEFAULT_TONE):
    sv = lg.season(season)
    if week is None:
        week = max(sv.final_weeks) if sv.final_weeks else (sv.current_week or 1)
    week = int(week)
    wk = Week(lg, season, week, tone)
    if not wk.games:
        return _preview(lg, wk)
    recs = _records_before(wk)
    mf = {pid: manager_facts(wk, pid, recs) for pid in wk.score}
    target = roast_targets(lg, wk.season, wk.week).get(wk.week)
    awards = S._week_awards_cached(lg, wk.season, wk.week)
    belt_change = None  # the weekly lineal Belt is gone; the Belt is the champion's (belt_ceremony)
    gotw = pick_gotw(wk)
    names = wk.entity_names()
    checks = []
    # the power blurbs are the same ones /api/insights shows; the rest of the recap must not repeat them
    blurbs = S.power_blurbs(lg, wk.season, wk.week, tone=wk.tone if wk.kit else "plain")
    for blurb, _ in blurbs.values():
        wk.book.claim(blurb)
    # manager paragraphs, the biggest stories first (so the per-type cap leaves room for them)
    type_counts = defaultdict(int)
    order = sorted(mf, key=lambda p: (-max([f.weight for f in mf[p]["list"]] or [0]), p))
    managers = {}
    for pid in order:
        text, used, unused = compose_paragraph(wk, pid, mf[pid], type_counts)
        # the name written out a couple of times, then he/his where that reads clearly; each fact's text follows suit
        sw = name_swaps(text, wk.name(pid), [wk.name(p_) for p_ in mf])
        while sw and wc(apply_swaps(text, sw)) < MIN_WORDS:   # a two-word name shortens the paragraph: keep the minimum
            sw.pop()
        if sw:
            for f_ in used:
                i = text.find(f_.text) if f_.text else -1
                if i >= 0:
                    f_.text = apply_swaps(f_.text, [x for x in sw if i <= x[0] and x[1] <= i + len(f_.text)], offset=i)
            text = apply_swaps(text, sw)
        pool = [x for f in used for x in f.numbers]
        checks.append((f"managers[{pid}].paragraph", text, pool))
        f = mf[pid]
        managers[pid] = {"pid": pid, "team": wk.team(pid), "name": wk.name(pid), "result": f["result"],
                         "score": S.r2(f["me"]), "opp": f["opp"], "opp_score": S.r2(f["op"]), "decimals": f["d"],
                         "paragraph": text, "words": wc(text),
                         "facts": [x.out(True) for x in used] + [x.out(False) for x in unused]}
    man_list = sorted(managers.values(), key=lambda m: (-m["score"], m["pid"]))
    # game of the week
    gotw_out = None
    if gotw is not None:
        gt, gn = gotw_text(wk, gotw, mf)
        checks.append(("gotw.text", gt, gn))
        hh = lg.h2h(gotw["a"], gotw["b"], (wk.season, wk.week))
        gotw_out = {"a": gotw["a"], "b": gotw["b"], "ap": S.r2(gotw["ap"]), "bp": S.r2(gotw["bp"]), "decimals": wk.dec(gotw),
                    "text": gt, "words": wc(gt),
                    "series": {"a_wins": hh["record"]["w"], "b_wins": hh["record"]["l"], "ties": hh["record"]["t"]},
                    "yahoo_flag": bool(gotw.get("gotw"))}
    # every other game gets its own write-up
    mu_out = []
    for g in sorted(wk.games, key=lambda g: -abs(g["ap"] - g["bp"])):
        if gotw is not None and {g["a"], g["b"]} == {gotw["a"], gotw["b"]}:
            continue
        if g["a"] not in mf or g["b"] not in mf:
            continue
        mt, mn = matchup_text(wk, g, mf)
        checks.append((f"matchups[{g['a']}-{g['b']}].text", mt, mn))
        mu_out.append({"a": g["a"], "b": g["b"], "ap": S.r2(g["ap"]), "bp": S.r2(g["bp"]), "decimals": wk.dec(g), "text": mt, "words": wc(mt)})
    # awards
    award_out = []
    for a in awards:
        ctx, nums = award_context(wk, a)
        checks.append((f"awards[{a['id']}].context", ctx, nums))
        checks.append((f"awards[{a['id']}].value", a["value"], nums))
        award_out.append({"id": a["id"], "name": a["name"], "kind": a["kind"], "pid": a["pid"], "value": a["value"],
                          "context": ctx, "data": a["data"], "player": a["info"].get("player")})
        wk.league_facts.append({"type": "award", "id": a["id"], "pid": a["pid"], "numbers": nums})
    # scoreboard: winner first, close pairs to 2 decimals, the margin computed from the scores shown
    scoreboard = []
    for g in sorted(wk.games, key=lambda g: -(g["ap"] + g["bp"])):
        d = wk.dec(g)
        m = abs(dgap(g["ap"], g["bp"], d))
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
        if g["ap"] == g["bp"]:
            text = f"{wk.name(g['a'])} and {wk.name(g['b'])} tied at {num(g['ap'], d)}."
        else:
            verb = random.Random(f"{wk.season}-{wk.week}-{wk.tone}-{g['a']}-{g['b']}").choice(verb_win(float(m)))
            text = f"{wk.name(win)} ({wk.team(win)}) {verb} {wk.name(lose)} ({wk.team(lose)}) {num(wk.score[win], d)}-{num(wk.score[lose], d)}."
        checks.append((f"scoreboard[{g['a']}-{g['b']}].text", text, [g["ap"], g["bp"], m]))
        scoreboard.append({"a": g["a"], "b": g["b"], "ap": S.r2(g["ap"]), "bp": S.r2(g["bp"]), "margin": float(m),
                           "decimals": d, "ap_text": num(g["ap"], d), "bp_text": num(g["bp"], d), "margin_text": num(m, d),
                           "type": g["type"], "tags": tags, "at": g.get("at"), "bt": g.get("bt"),
                           "ap_proj": g.get("ap_proj"), "bp_proj": g.get("bp_proj"), "a_wp": g.get("a_wp"), "b_wp": g.get("b_wp"),
                           "winner": win if g["ap"] != g["bp"] else None, "text": text})
    chat = group_chat(wk, mf, gotw)
    for i, (t, n_) in enumerate(chat):
        if t:
            checks.append((f"chat[{i}]", t, n_))
    cer, cer_nums = plate_ceremony(wk)
    bcer, bcer_nums = belt_ceremony(wk)
    if bcer:
        checks.append(("belt_ceremony.text", bcer["text"], bcer_nums))
    head, pattern, hn = headline(wk, awards, mf, target, belt_change, cer)
    checks.append(("headline", head, hn))
    led, ln = lede(wk, awards, gotw, target, belt_change, cer)
    checks.append(("lede", led, ln))
    # power
    pw = sv.power().get(wk.week, {})
    power_out = []
    for pid, row in sorted(pw.items(), key=lambda kv: kv[1]["rank"]):
        blurb, bn = blurbs.get(pid) or S.power_blurb(lg, wk.season, wk.week, pid, row)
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
    if cer:
        checks.append(("plate_ceremony.text", cer["text"], cer_nums))
    tally = S.award_tally(lg, wk.season, wk.week)
    note = (wk.lore.get("commissioner_notes") or {}).get(f"{wk.season}-{wk.week}")
    out = {
        "season": wk.season, "week": wk.week, "final": wk.final, "has_rosters": wk.lu is not None, "tone": wk.tone,
        "headline": head, "headline_pattern": pattern, "lede": led, "scoreboard": scoreboard, "gotw": gotw_out, "matchups": mu_out,
        "awards": award_out, "power": power_out, "playoff_picture": pp, "records_watch": rw, "rivalry_notes": rv,
        "on_this_day": otd, "transactions": tx, "managers": man_list, "plate_watch": pwatch, "plate_ceremony": cer, "belt_ceremony": bcer,
        "plate": lg.plate_as_of(wk.season, wk.week), "purse": lg.purse(wk.season),
        "award_tally": sorted(({"pid": p, "good": t["good"], "shame": t["shame"]} for p, t in tally.items()),
                              key=lambda r: (-r["good"], r["shame"], r["pid"])),
        "roast_target": target, "commissioner_note": note or "", "chat": [t for t, _ in chat],
        "playoff_week": wk.week > sv.reg_weeks, "bracket": [[g["a"], g["b"]] for g in bracket_games(sv, wk.games)],
        "data": {"M": True, "R": wk.lu is not None, "P": any(g.get("ap_proj") for g in wk.games),
                 "T": bool(lg.roster_extra(wk.season, "transactions")), "D": bool(lg.roster_extra(wk.season, "draft"))},
    }
    out = polish(out)
    checks = [(w_, strip_owner(an_fix(t_), wk.owner_text), p_) for w_, t_, p_ in checks]
    out["facts_check"] = facts_check(checks, names)
    out["_league_facts"] = wk.league_facts + [{"type": "check", "where": w, "numbers": [float(x) if isinstance(x, Decimal) else x
                                                                                      for x in p if x is not None]}
                                              for w, _, p in checks]
    return out


CHAT_TONES = ("brutal", "roast")


def bracket_games(sv, games):
    """The games still played for the title: no consolation, third-place or fifth-place games."""
    return [g for g in games if g["type"] == "playoffs" and sv.round_label(g) not in ("Third-place game", "Fifth-place game")]


def group_chat(wk, mf, gotw):
    """The group chat message for the trash-talk voices: every score with a jab at the loser, then the wall of
    shame (low score, biggest beatdown, lineup crime, dud, fraud, cursed, injury asterisk) and a sign-off.
    [(text, numbers)] in order; [] for the other voices (the page builds its plain summary then)."""
    v, out = wk.voice, []
    sv = wk.sv
    if wk.tone not in CHAT_TONES and wk.week <= sv.reg_weeks:
        return []
    trash = wk.tone in CHAT_TONES   # the plain voices get the same playoff message without the jokes
    # after the regular season the message is about the playoffs only: the bracket games and the teams still in it
    # (placement games, consolation games and teams already out are left out)
    po = wk.week > sv.reg_weeks
    live_games, live, byes = list(wk.games), set(mf), []
    if po:
        live_games = bracket_games(sv, wk.games)
        live = {p for g in live_games for p in (g["a"], g["b"])}
        out_before = {(x["b"] if x["ap"] > x["bp"] else x["a"]) for x in sv.games
                      if x["type"] == "playoffs" and x["week"] < wk.week and x["ap"] != x["bp"]}
        teams = sv.playoff_teams_actual()
        if not any(x["type"] == "playoffs" and x["week"] < wk.week for x in sv.games):
            byes = sorted((p for p in teams if p not in live and p not in out_before), key=wk.name)
        if not live_games:
            return []
    rounds = sorted({sv.round_label(g) for g in live_games}) if po else []
    head = f"THE LEGACY LEDGER, WEEK {wk.week} ({wk.season})"
    if rounds:
        head += ": " + " & ".join(r.upper() + ("S" if r != "Final" else "") for r in rounds)
    out.append((head, [wk.week, wk.season]))
    tg = next((g for g in wk.games if g["type"] == "playoffs" and wk.sv.round_label(g) == "Final" and g["ap"] != g["bp"]), None)
    if tg:
        c, r_ = (tg["a"], tg["b"]) if tg["ap"] > tg["bp"] else (tg["b"], tg["a"])
        d = wk.dec(tg)
        verb = "WIN" if " & " in wk.name(c) or " and " in wk.name(c) else "WINS"
        out.append((f"{wk.name(c).upper()} {verb} THE {wk.season} TITLE, beating {wk.name(r_)} {num(wk.score[c], d)}-{num(wk.score[r_], d)}.",
                    [wk.season, tg["ap"], tg["bp"]]))
    games = sorted(live_games, key=lambda g: (g is not tg, -abs(g["ap"] - g["bp"])))
    for g in games:
        d = wk.dec(g)
        win, lose = (g["a"], g["b"]) if g["ap"] >= g["bp"] else (g["b"], g["a"])
        line = f"{wk.name(win)} {num(wk.score[win], d)} - {wk.name(lose)} {num(wk.score[lose], d)}"
        if po:
            line = sv.round_label(g) + ": " + line
        nums = [g["ap"], g["bp"]]
        if trash and g["ap"] != g["bp"] and lose in mf:
            pools = _primary_pools(wk, lose, mf[lose])
            if po and g is not tg:   # a playoff loss: elimination jokes, not regular-season or whole-league ones
                pools = [x for x in pools if x in ("l_blowout", "l_close")] + ["playoff_out"]
            for pool in pools:
                kn = _jab_kw(wk, lose, mf[lose], pool)
                j = kn and pick_jab(wk, pool, f"chat-{lose}", kn[0], kn[1], [win, lose], slot=0, weight=1)
                if j:
                    line += f". {j.text}"
                    nums += j.numbers
                    break
            else:
                if po and g is not tg:   # this voice's few elimination jokes are used up: borrow a brutal one
                    t = v.pick("chat-out", [x for x in B.JABS["playoff_out"] if not wk.banned_hit([win, lose], x)],
                               lose, lambda x: _fmt(x, n=wk.name(lose), o=wk.name(win)))
                    if t:
                        line += f". {t}"
        out.append((line if line[-1] in ".!?" else line + ".", nums))
    gone = [(g["b"] if g["ap"] > g["bp"] else g["a"]) for g in games if po and g is not tg and g["ap"] != g["bp"]]
    if gone:
        out.append((f"Eliminated: {and_join([wk.name(p) for p in gone])}.", []))
    if byes:
        names = and_join([wk.name(p) for p in byes])
        t = v.pick("chat-po_bye", B.CHAT["po_bye"], "byes", lambda x: _fmt(x, names=names)) if trash and len(byes) > 1 else None
        out.append((f"On a bye: {names}." if not t or wk.banned_hit(byes, t) else t, []))
    if po and not tg:
        nxt = bracket_games(sv, [g for g in sv.games + sv.upcoming if g["week"] == wk.week + 1])
        if nxt:
            what = "For the title" if sv.round_label(nxt[0]) == "Final" else "Next week"
            out.append((f"{what}: {and_join([wk.name(g['a']) + ' vs. ' + wk.name(g['b']) for g in nxt])}.", []))
    if not trash:
        return out
    shame = []

    def say(kind, nums, key, **kw):
        t = v.pick("chat-" + kind, B.CHAT[kind], key, lambda x: _fmt(x, **kw))
        if t:
            shame.append((t, nums))
    sc = {p: s for p, s in wk.score.items() if p in mf and p in live}
    pre = "po_" if po else ""
    if sc and (not po or len(sc) >= 4):   # in the title game the two scores are already the headline
        top = max(sc, key=sc.get)
        d = wk.dec(wk.game_of(top))
        say(pre + "top", [sc[top], q(sc[top], d)], top, n=wk.name(top), s=num(sc[top], d))
        low = min(sc, key=sc.get)
        d = wk.dec(wk.game_of(low))
        say(pre + "low", [sc[low], q(sc[low], d)], low, n=wk.name(low), s=num(sc[low], d))
    real = [g for g in games if g["ap"] != g["bp"]]
    if real:
        g = real[0]
        d = wk.dec(g)
        win, lose = (g["a"], g["b"]) if g["ap"] > g["bp"] else (g["b"], g["a"])
        m = dgap(wk.score[win], wk.score[lose], d)
        if float(m) >= 20 and g is not tg:
            say("blowout", [m, g["ap"], g["bp"]], lose, n=wk.name(lose), o=wk.name(win), m=num(m, d))
    facts = [(p, f) for p, F_ in mf.items() if p in live for f in F_["list"]]
    bench = [(p, f) for p, f in facts if f.type == "optimal" and f.kind == "would_have_won"]
    if bench:
        p, f = max(bench, key=lambda x: x[1].numbers[2] if len(x[1].numbers) > 2 else 0)
        say("bench", f.numbers, p, n=wk.name(p), o=wk.name(mf[p]["opp"]), **{k: f.data[k] for k in ("bp", "bpp", "opt")})
    duds = [(p, f) for p, f in facts if f.type == "dud"]
    if duds:
        p, f = min(duds, key=lambda x: x[1].numbers[0])
        say("dud", f.numbers, p, n=wk.name(p), dp=f.data["dp"], dpp=f.data["dpp"])
    others = len([p for p in wk.score if p in mf]) - 1   # the record against every team still counts the whole league
    winners = [p for p in sc if mf[p]["result"] == "W"]
    losers = [p for p in sc if mf[p]["result"] == "L"]
    if po:   # no whole-league comparisons in the playoffs: only against the other bracket teams
        if winners and losers and not tg:
            p, o = max(losers, key=lambda x: (sc[x], x)), min(winners, key=lambda x: (sc[x], x))
            if sc[p] > sc[o]:
                dp, do = wk.dec(wk.game_of(p)), wk.dec(wk.game_of(o))
                say("po_robbed", [sc[p], sc[o], q(sc[p], dp), q(sc[o], do)], p, n=wk.name(p), o=wk.name(o),
                    s=num(sc[p], dp), os=num(sc[o], do))
        winners = losers = []
    if winners and others > 0:
        p = min(winners, key=lambda x: (wk.allplay[x]["w"], x))
        ap = wk.allplay[p]
        if ap["w"] <= others * 0.4:
            say("fraud", [ap["w"], ap["l"]], p, n=wk.name(p), w=ap["w"], l=ap["l"])
    if losers and others > 0:
        p = max(losers, key=lambda x: (wk.allplay[x]["w"], x))
        ap = wk.allplay[p]
        if ap["w"] >= others * 0.6:
            say("cursed", [ap["w"], ap["l"]], p, n=wk.name(p), w=ap["w"], l=ap["l"])
    hurt = [(p, f) for p, f in facts if f.type == "injury" and f.kind == "opp_hurt_w"]
    if hurt:
        p, f = hurt[0]
        say("injury", f.numbers, p, n=wk.name(p), o=wk.name(mf[p]["opp"]), p=f.data["p"], hurt=f.data["hurt"])
    shame = [(t, n_) for t, n_ in shame if not wk.banned_hit(list(sc), t)]
    if shame:
        out.append(("", []))
        out.append(("WALL OF SHAME", []))
        out += shame
    ck = "po_final_closer" if tg else "po_closer" if po else "closer"
    cl = v.pick("chat-" + ck, B.CHAT[ck], "closer", lambda x: x)
    if cl:
        out += [("", []), (cl, [])]
    return out


def plate_watch(wk, odds_week=None):
    """The bottom 3-4 teams by the odds of finishing last (the Plate), from 4 weeks before the end of the
    regular season (or earlier once someone's odds reach 50%) until it is decided. None otherwise. The
    percentages follow the odds rules ('>99%' unless it is mathematically certain)."""
    sv, lg = wk.sv, wk.lg
    w = wk.week if odds_week is None else odds_week
    if wk.season < lg.plate_rules()[0] or w > sv.reg_weeks or sv.reg_final(w):
        return None, []
    now = wk.odds(w)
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
        ps, pv, _ = odds_bits(now[p]["last"], flags.get(p, (False, False))[0], flags.get(p, (False, False))[1])
        teams.append({"pid": p, "odds": S.r3(now[p]["last"]), "odds_text": ps, "record": dict(st[p]["record"]),
                      "games_back": gb, "pf": S.r2(st[p]["pf"])})
        bits.append(f"{wk.name(p)} {rec_str(st[p]['record'])} ({ps})")
        nums += rec_nums(st[p]["record"]) + [pv, gb]
    left = sv.reg_weeks - w
    pname = lg.plate_name()
    text = f"{pname} watch: " + ", ".join(bits) + f". {left} week{'s' if left != 1 else ''} left in the regular season."
    nums += [left]
    holder = lg.plate_as_of(wk.season, w)
    if holder["holder"] and not holder["decided"]:
        text += f" {wk.name(holder['holder'])} has held {S.plate_mid(pname)} since the end of {holder['holder_season']}."
        nums.append(holder["holder_season"])
    if wk.kit and odds_week is None:
        j = pick_jab(wk, "watch", "watch", {}, [])
        if j:
            text += " " + j.text
    return {"teams": teams, "text": text, "as_of_week": w}, nums


def plate_bare(name):
    """'The Plate' -> 'Plate', for 'the first Plate in league history'."""
    return name[4:] if name.startswith("The ") else name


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
    wpct = lambda p: st[p]["record"]["w"] + st[p]["record"]["t"] / 2
    gap = wpct(above) - wpct(loser)
    L, A, rec = wk.name(loser), wk.name(above), rec_str(st[loser]["record"])
    pname = lg.plate_name()
    pm = S.plate_mid(pname)
    nums = rec_nums(st[loser]["record"]) + [wk.season]
    if gap == 0:
        pgap = dgap(st[above]["pf"], st[loser]["pf"])
        margin = f"{A} also went {rec_str(st[above]['record'])} but escaped on points, by {num(pgap)}."
        nums += rec_nums(st[above]["record"]) + [pgap]
    else:
        gw = "half a game" if gap == 0.5 else ("one game" if gap == 1 else f"{gap:g} games")
        margin = f"{A} finished next-to-last, {gw} clear."
        nums += [gap]
    slogan = f'the cover that reads "{PLATE_SLOGAN}"'
    Slogan = cap1(slogan)
    v = wk.voice
    if wk.kit:
        kind = "first" if prev is None else "repeat" if prev == loser else "handoff"
        n = 1
        y = wk.season - 1
        while kind == "repeat" and (y - 1) in lg.season_info and lg.season(y - 1).plate_loser() == loser:
            n += 1
            y -= 1
        if kind == "repeat":
            nums.append(n + 1)
        kw = dict(L=L, rec=rec, season=wk.season, pm=pm, pb=plate_bare(pname), Slogan=Slogan, slogan=slogan, margin=margin,
                  nth=ordinal(n + 1), P=wk.name(prev) if prev else "")
        text = v.pick("ceremony-" + kind, wk.kit.CEREMONY_ROAST[kind], "ceremony", lambda x: _fmt(x, **kw))
    elif prev is None:
        text = v.pick("ceremony-first", [
            f"{L} finishes the {wk.season} regular season {rec}, last in the league, and becomes the first manager ever to get {pm}. "
            f"{Slogan} goes on {L}'s car for a year. {margin} History has a way of remembering firsts.",
            f"The first {plate_bare(pname)} in league history belongs to {L}, who finishes the regular season {rec}. "
            f"{Slogan} stays on {L}'s car until next year's last-place finisher takes it. {margin}"], "ceremony")
    elif prev == loser:
        n = 1
        y = wk.season - 1
        while (y - 1) in lg.season_info and lg.season(y - 1).plate_loser() == loser:
            n += 1
            y -= 1
        nums.append(n + 1)
        nth = ordinal(n + 1)
        text = v.pick("ceremony-repeat", [
            f"{L} finishes last again, {rec} this time, so {pm} doesn't move. {Slogan} stays on the same bumper for a "
            f"{nth} straight year. {margin} The screwdriver can stay in the drawer.",
            f"Same car, same cover. {L} finishes the regular season {rec} and keeps {pm} for a {nth} straight year. {margin} "
            f"At this point {slogan} is part of the paint job."], "ceremony")
    else:
        P = wk.name(prev)
        text = v.pick("ceremony", [
            f"It's official: {L} finishes the regular season {rec}, last in the league, and {pm} changes hands. {P} can finally "
            f"unscrew {slogan} and ship it to {L}, whose car wears it until next year's regular season ends. {margin}",
            f"Hand-off time. {P} is free, and {L}, last at {rec}, gets {pm}: {slogan} goes on {L}'s car for a year. {margin} "
            f"The league will be checking bumpers."], "ceremony")
    text = text or f"{L} finishes the regular season {rec}, last in the league, and gets {pm}. {margin}"
    while wc(text) > 80 and ". " in text:
        text = text.rsplit(". ", 1)[0] + "."
    return {"pid": loser, "from": prev, "text": text, "season": wk.season, "repeat": prev == loser,
            "first": prev is None, "name": pname}, nums


BELT_CEREMONY = {  # 40-80 words, the week the title is decided
    "broadcast": {
        "handoff": ["{N} beats {O} {ws}-{ls} for the {season} title and takes the Belt from {P}, who held it as last year's "
                    "champion. {N} went {rec} in the regular season as the No. {seed} seed. The Belt stays with {N} until next "
                    "season's champion is decided.",
                    "The Belt changes hands. {N} wins the {season} title with a {ws}-{ls} win over {O} and takes the Belt from "
                    "{P}. A {rec} regular season and the No. {seed} seed ended with a championship, and a year as the league's "
                    "reigning champion."],
        "repeat": ["{N} beats {O} {ws}-{ls} for the {season} title and keeps the Belt: back-to-back championships. {N} went {rec} "
                   "in the regular season as the No. {seed} seed. The Belt stays put for another year, until next season's "
                   "champion is decided.",
                   "Back-to-back. {N} wins the {season} title, {ws}-{ls} over {O}, and holds on to the Belt. A {rec} regular season "
                   "and the No. {seed} seed, and a second straight year as the league's reigning champion."],
        "first": ["{N} beats {O} {ws}-{ls} for the {season} title and becomes the first holder of the Belt. {N} went {rec} in the "
                  "regular season as the No. {seed} seed. The Belt stays with {N} until next season's champion is decided.",
                  "The first Belt in league history goes to {N}, who wins the {season} title with a {ws}-{ls} win over {O}. "
                  "A {rec} regular season and the No. {seed} seed, and the first name in the Belt's lineage."]},
    "hype": {
        "handoff": ["NEW CHAMPION! {N} beats {O} {ws}-{ls} for the {season} title and rips the Belt away from {P}! A {rec} "
                    "regular season, the No. {seed} seed, and now the Belt! What a run, and what a finish! {P}, it's time to "
                    "hand it over!",
                    "The Belt has a new home! {N} takes the {season} title, {ws}-{ls} over {O}, and the Belt from {P}! From the "
                    "No. {seed} seed after a {rec} regular season, all the way to the top! Champion!"],
        "repeat": ["BACK-TO-BACK! {N} beats {O} {ws}-{ls} for the {season} title and keeps the Belt! A {rec} regular season, the "
                   "No. {seed} seed, and another championship! Nobody can take it away! Dynasty talk starts now!",
                   "{N} does it again! {ws}-{ls} over {O} for the {season} title, and the Belt stays home! {rec} in the regular "
                   "season, the No. {seed} seed, and two straight championships! Incredible!"],
        "first": ["HISTORY! {N} beats {O} {ws}-{ls} for the {season} title and becomes the first holder of the Belt! A {rec} "
                  "regular season, the No. {seed} seed, and the first name in the lineage! What a moment for {N}!",
                  "The first Belt ever goes to {N}! A {ws}-{ls} win over {O} for the {season} title caps a {rec} regular season "
                  "from the No. {seed} seed! Champion, and first holder of the Belt!"]},
    "analyst": {
        "handoff": ["{season} title: {N} over {O}, {ws}-{ls}. The Belt passes from {P}, the previous champion, to {N}. {N}'s "
                    "path: a {rec} regular season, the No. {seed} seed, then the playoff bracket. {N} holds the Belt until the "
                    "next title is decided.",
                    "Final: {N} {ws}, {O} {ls}. {N} is the {season} champion and the new holder of the Belt, which moves from "
                    "{P}. Regular season {rec}, seeded No. {seed}. The Belt follows the reigning champion."],
        "repeat": ["{season} title: {N} over {O}, {ws}-{ls}. The Belt stays with {N}, the previous champion: consecutive titles. "
                   "Path: a {rec} regular season and the No. {seed} seed. {N} holds the Belt until the next title is decided.",
                   "Final: {N} {ws}, {O} {ls}. {N} repeats as champion and keeps the Belt. Regular season {rec}, seeded No. "
                   "{seed}. Back-to-back titles are the Belt's longest possible hold in a single handoff."],
        "first": ["{season} title: {N} over {O}, {ws}-{ls}. {N} is the first holder of the Belt. Path: a {rec} regular season and "
                  "the No. {seed} seed. {N} holds the Belt until the next title is decided.",
                  "Final: {N} {ws}, {O} {ls}. {N} is the {season} champion and the first name in the Belt's lineage. Regular "
                  "season {rec}, seeded No. {seed}."]},
}


BELT_SPLIT = {  # added to the Belt ceremony when the league split the title
    "broadcast": "The {season} title was split: {C} is co-champion, and {N} and {C} share the Belt.",
    "hype": "And it's a split title! {C} is co-champion too, and the Belt is shared!",
    "analyst": "The league split the {season} title: {C} is co-champion, and the Belt is shared.",
    "friendly": "The {season} title was split, so {C} is co-champion and shares the Belt. Double the gloating.",
    "roast": "The {season} title was split with {C}, so even the Belt comes with a roommate.",
}
BELT_CEREMONY_CLOSE = {
    "broadcast": "The lineage in the Hall of Champions gets a new line, and every other manager gets a full season to try to take it away.",
    "hype": "The whole league is chasing {N} now, and the Belt is the prize everybody wants! What a season!",
    "analyst": "The Belt changes hands only when a new title is decided, so the next chance to take it comes at the end of next season's playoffs.",
    "friendly": "Everybody else has a full offseason to plan the takeover, and {N} has a full offseason to gloat.",
    "roast": "The rest of the league gets a full offseason to think about how this happened, and to stop letting it happen.",
}


def belt_ceremony(wk):
    """40-80 words in the week the title is decided: the Belt goes to the new champion."""
    sv, lg = wk.sv, wk.lg
    ch = sv.champion()
    if not ch or sv.title_week() != wk.week or not wk.final:
        return None, []
    hist = [h for h in lg.belt_history() if h["season"] == wk.season]
    prev = hist[0]["from"] if hist else None
    g = sv.title_game()
    if not g or ch not in (g["a"], g["b"]):
        g = wk.game_of(ch)
    me, opp, op, _, _ = S.side(g, ch)
    ws, ls, mt, dd = S.pair_text(max(me, op), min(me, op))
    st = sv.standings(sv.reg_weeks)[ch]["record"]
    seed = sv.seeds_final().get(ch)
    kind = "first" if prev is None else "repeat" if prev == ch else "handoff"
    prev_co = hist[0]["from_co"] if hist else None
    pnames = " and ".join(wk.name(p) for p in (prev, prev_co) if p)
    kw = dict(N=wk.name(ch), O=wk.name(opp), P=pnames, season=wk.season, ws=ws, ls=ls, m=mt,
              rec=rec_str(st), seed=seed if seed is not None else "")
    nums = [me, op, dgap(max(me, op), min(me, op), dd), wk.season] + rec_nums(st) + ([seed] if seed else [])
    tpls = wk.kit.BELT_CEREMONY[kind] if wk.kit else BELT_CEREMONY.get(wk.tone, BELT_CEREMONY["broadcast"])[kind]
    text = wk.voice.pick("belt-ceremony-" + kind, tpls, "belt", lambda x: _fmt(x, **kw)) or _fmt(tpls[0], **kw)
    co = lg.co_champion(wk.season)
    if co:  # a split title: both champions share the Belt
        text += " " + _fmt(BELT_SPLIT.get(wk.tone) or BELT_SPLIT.get("roast" if wk.tone == "brutal" else "broadcast") or BELT_SPLIT["broadcast"], C=wk.name(co), N=wk.name(ch), season=wk.season)
    if wc(text) < 40:  # the short phrasings get the tone's closing line
        text += " " + _fmt(BELT_CEREMONY_CLOSE.get(wk.tone) or BELT_CEREMONY_CLOSE.get("roast" if wk.tone == "brutal" else "broadcast") or BELT_CEREMONY_CLOSE["broadcast"], **kw)
    if wk.banned_hit([ch, prev] if prev else [ch], text):
        text = f"{wk.name(ch)} wins the {wk.season} title and the Belt."
    while wc(text) > 80 and ". " in text and not (co and wk.name(co) not in text.rsplit(". ", 1)[0]):
        text = text.rsplit(". ", 1)[0] + "."
    if co and wc(text) > 80:  # keep the split sentence: drop from the middle instead
        sents = text.split(". ")
        while wc(". ".join(sents)) > 80 and len(sents) > 2:
            sents.pop(-2)
        text = ". ".join(sents)
    return {"pid": ch, "co_pid": co, "from": prev, "from_co": prev_co, "text": text, "season": wk.season}, nums


def bracket_picture(wk):
    """The playoff picture once the playoffs start: who is still alive (with title odds while the season is open),
    who is knocked out, who missed, and the title-bracket games being played or up next. Works for a week that is
    still in progress: only final games knock a team out."""
    sv = wk.sv
    by_name = lambda ps: sorted(ps, key=wk.name)
    teams = sv.playoff_teams_actual() or {p for p, s in sv.seeds_final().items() if s <= sv.spots}
    out = {(g["a"] if g["ap"] < g["bp"] else g["b"]) for g in sv.games
           if g["type"] == "playoffs" and g["week"] <= wk.week and g["ap"] != g["bp"]} & teams
    alive = teams - out
    pp = {"clinched": [], "eliminated": [], "bubble": [], "swings": [], "playoffs": True, "champions": [],
          "alive": by_name(alive), "out": by_name(out), "missed": by_name(set(sv.pids) - teams), "title_odds": {}}
    if wk.week <= sv.reg_weeks:
        pp["text"] = f"The field is set: {', '.join(wk.name(p) for p in by_name(teams))}."
        return pp
    tg = sv.title_game()
    if tg and tg["week"] <= wk.week and tg["ap"] != tg["bp"]:
        ch = tg["a"] if tg["ap"] > tg["bp"] else tg["b"]
        co = wk.lg.co_champion(sv.year) if sv.finished else None
        pp["champions"] = [ch] + ([co] if co and co != ch else [])
        pp["alive"], pp["out"] = [], [p for p in by_name(teams) if p not in pp["champions"]]
        pp["text"] = (f"It's over: {and_join([wk.name(p) for p in pp['champions']])} "
                      + ("share the title." if len(pp["champions"]) > 1 else "won the title."))
        return pp
    text = f"Still alive: {', '.join(wk.name(p) for p in pp['alive'])}."
    live = not wk.final
    games = bracket_games(sv, [g for g in sv.games + sv.upcoming if g["week"] == (wk.week if live else wk.week + 1)])
    if games:
        final = sv.round_label(games[0]) == "Final"
        what = (("The title game is being played now" if final else "Being played now") if live
                else "Playing for the title" if final else "Up next")
        text += f" {what}: {and_join([wk.name(g['a']) + ' vs. ' + wk.name(g['b']) for g in games])}."
    pp["text"] = text
    if not sv.finished and sv.final_weeks and wk.week >= max(sv.final_weeks):   # the newest state only
        od = sv.odds_at(wk.week) or {}
        pp["title_odds"] = {p: S.r3(od[p]["title"]) for p in pp["alive"] if p in od}
        pp["alive"].sort(key=lambda p: -pp["title_odds"].get(p, 0))
    return pp


def preview_picture(wk):
    """The playoff picture for a week still being played: the bracket in the playoffs, otherwise where the race
    stood after the last finished week. None before any week is final."""
    if wk.week > wk.sv.reg_weeks:
        return bracket_picture(wk), []
    if not wk.sv.reg_final_weeks:
        return None, []
    pp, nums = playoff_picture(Week(wk.lg, wk.season, max(wk.sv.reg_final_weeks), wk.tone))
    pp["text"] = f"Going into Week {wk.week}. " + pp["text"]
    return pp, nums + [wk.week]


def playoff_picture(wk):
    """Clinched, eliminated, the bubble and the biggest swing, from the same odds /api/insights gives."""
    sv = wk.sv
    nums = []
    if wk.week > sv.reg_weeks or (sv.finished and wk.week >= sv.reg_weeks):
        return bracket_picture(wk), nums
    now = wk.odds() or {}
    prev = wk.odds(wk.prev_weeks[-1]) if wk.prev_weeks else None
    clinched = sorted(p for p, o in now.items() if o["clinched"])
    elim = sorted(p for p, o in now.items() if o["eliminated"])
    bubble = sorted((p for p, o in now.items() if not o["clinched"] and not o["eliminated"] and 0.15 <= o["playoff"] <= 0.85),
                    key=lambda p: -now[p]["playoff"])
    swings = []
    if prev:
        for p, o in now.items():
            if p in prev and abs(o["playoff"] - prev[p]["playoff"]) >= 0.15:
                swings.append({"pid": p, "from": S.r3(prev[p]["playoff"]), "to": S.r3(o["playoff"]),
                               "from_text": odds_bits(prev[p]["playoff"], prev[p]["clinched"], prev[p]["eliminated"])[0],
                               "to_text": odds_bits(o["playoff"], o["clinched"], o["eliminated"])[0]})
        swings.sort(key=lambda s: -abs(s["to"] - s["from"]))
    parts = []
    if clinched:
        parts.append("Clinched: " + ", ".join(wk.name(p) for p in clinched) + ".")
    if elim:
        parts.append("Eliminated: " + ", ".join(wk.name(p) for p in elim) + ".")
    if bubble:
        bits = []
        for p in bubble[:4]:
            s_, v_, _ = odds_bits(now[p]["playoff"])
            bits.append(f"{wk.name(p)} ({s_})")
            nums += [v_]
        parts.append("On the bubble: " + ", ".join(bits) + ".")
    if swings:
        s = swings[0]
        parts.append(f"Biggest swing: {wk.name(s['pid'])}, {s['from_text']} to {s['to_text']}.")
        nums += [numbers_in(s["from_text"])[0][1], numbers_in(s["to_text"])[0][1]]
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
        d = wk.dec(wk.game_of(pid))
        if scores and len(scores) >= 20:
            r = 1 + sum(1 for v in scores if v > s)
            if r <= 5:
                out.append({"pid": pid, "text": f"{wk.name(pid)}'s {num(s, d)} is the {ordinal(r)}-highest score in league history.",
                            "_nums": [s, r]})
            lo = 1 + sum(1 for v in scores if v < s)
            if lo <= 3:
                out.append({"pid": pid, "text": f"{wk.name(pid)}'s {num(s, d)} is the {ordinal(lo)}-lowest score in league history.",
                            "_nums": [s, lo]})
    for pid in wk.sv.pids:
        w = lg.career_record(pid, (wk.season, wk.week))["w"]
        nxt = (w // 25 + 1) * 25
        if w >= 40 and 0 < nxt - w <= 3:
            out.append({"pid": pid, "text": f"{wk.name(pid)} is {nxt - w} win{'s' if nxt - w != 1 else ''} from {nxt} career wins.",
                        "_nums": [nxt - w, nxt, w]})
        pf = sum(S.side(g, pid)[0] for g in lg.career_games(pid, (wk.season, wk.week)))
        mark = (int(pf) // 5000 + 1) * 5000
        need = dgap(mark, pf)
        if pf >= 5000 and need <= 300:
            out.append({"pid": pid, "text": f"{wk.name(pid)} needs {num(need)} points to reach {mark:,} career points.",
                        "_nums": [need, mark, pf]})
    out = [r for r in out if not wk.banned_hit([r["pid"]], r["text"])]
    return out[:6]


def rivalry_notes(wk):
    """Next week's matchups (only the week right after this one) and their history."""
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
            tt = f"-{r['t']}" if r["t"] else ""
            if r["w"] > r["l"]:
                text = f"{A} leads the series with {B} {r['w']}-{r['l']}{tt}"
            elif r["l"] > r["w"]:
                text = f"{B} leads the series with {A} {r['l']}-{r['w']}{tt}"
            else:
                text = f"{A} and {B} are even at {r['w']}-{r['l']}{tt} all-time"
            st = hh["streak"]
            if st and st[0] in "WL" and int(st[1:]) >= 2:
                k = int(st[1:])
                text += f", and {A if st[0] == 'W' else B} has won {k} straight in it"
                nums.append(k)
            last = hh["games"][-1]
            me, _, op, _, _ = S.side(last, a)
            text += "."
            if me != op:
                win = A if me > op else B
                _, _, mt, dd = S.pair_text(max(me, op), min(me, op))
                text += f" Their last meeting, in {last['season']} Week {last['week']}, went to {win} by {mt}."
                nums += [last["season"], last["week"], dgap(max(me, op), min(me, op), dd)]
            else:
                text += f" Their last meeting, in {last['season']} Week {last['week']}, ended in a tie."
                nums += [last["season"], last["week"]]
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
    ws, ls, mt, dd = S.pair_text(max(me, op), min(me, op))
    s_me = ws if me >= op else ls
    text = f"Week {wk.week}, {g['season']}: {wk.name(pid)} put up {s_me} against {wk.name(opp)}"
    nums = [wk.week, g["season"], me, op, dgap(max(me, op), min(me, op), dd), rank]
    if me > op:
        text += f" and won by {mt}"
    text += "."
    if rank <= 10:
        text += f" {wk.name(pid)}'s {s_me} still ranks {ordinal(rank)} on the all-time scoring list."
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
        d = wk.dec(g)
        m = abs(dgap(g["ap"], g["bp"], d))
        sb.append({"a": g["a"], "b": g["b"], "ap": S.r2(g["ap"]), "bp": S.r2(g["bp"]), "margin": float(m), "decimals": d,
                   "ap_text": num(g["ap"], d), "bp_text": num(g["bp"], d), "margin_text": num(m, d),
                   "type": g["type"], "tags": tags, "at": g.get("at"), "bt": g.get("bt"), "ap_proj": g.get("ap_proj"),
                   "bp_proj": g.get("bp_proj"), "a_wp": g.get("a_wp"), "b_wp": g.get("b_wp"), "live": True})
        for pid in (g["a"], g["b"]):
            me, opp, op, _, _ = S.side(g, pid)
            proj = g.get("ap_proj") if g["a"] == pid else g.get("bp_proj")
            oproj = g.get("bp_proj") if g["a"] == pid else g.get("ap_proj")
            wp = g.get("a_wp") if g["a"] == pid else g.get("b_wp")
            hh = lg.h2h(pid, opp, (wk.season, wk.week))
            rec = sv.standings(wk.week)[pid]["record"]
            n, o = wk.name(pid), wk.name(opp)
            nums = rec_nums(hh["record"]) + rec_nums(rec) + [wk.week]
            parts = [f"Week {wk.week}: {n} ({wk.team(pid)}) faces {o} ({wk.team(opp)})."]
            if proj and oproj:
                parts.append(f"Yahoo projects {num(proj)} for {n} and {num(oproj)} for {o}.")
                nums += [proj, oproj]
            if wp is not None and 0 < wp < 1:
                s_, v_, _ = odds_bits(wp)
                parts.append(f"{n}'s pregame win probability is {s_}.")
                nums += [v_]
            parts.append(f"{n} is {rec_str(rec)} on the season and {rec_str(hh['record'])} all-time against {o}.")
            od = wk.odds(max(sv.reg_final_weeks)) if sv.reg_final_weeks else None
            if od and pid in od and not od[pid]["clinched"] and not od[pid]["eliminated"]:
                s_, v_, _ = odds_bits(od[pid]["playoff"])
                parts.append(f"{n}'s playoff odds going in: {s_}.")
                nums += [v_]
            if me or op:
                lead_n, lead_s, trail_n, trail_s = (n, me, o, op) if me >= op else (o, op, n, me)
                parts.append(f"Live score so far: {lead_n} {num(lead_s, d)}, {trail_n} {num(trail_s, d)}.")
                nums += [me, op]
            parts.append("The final word comes when the week is done.")
            text = " ".join(parts)
            checks.append((f"managers[{pid}].paragraph", text, nums))
            mans.append({"pid": pid, "team": wk.team(pid), "name": n, "result": None, "score": S.r2(me), "opp": opp,
                         "opp_score": S.r2(op), "decimals": d, "paragraph": text, "words": wc(text), "facts": []})
    pwatch, pw_nums = (None, [])
    if sv.reg_final_weeks:
        pwatch, pw_nums = plate_watch(wk, max(sv.reg_final_weeks))
        if pwatch:
            checks.append(("plate_watch.text", pwatch["text"], pw_nums))
    pp, pp_nums = preview_picture(wk)
    if pp:
        checks.append(("playoff_picture.text", pp["text"], pp_nums))
    head = f"Week {wk.week} preview: the games are still being played"
    flagged = [g for g in games if g.get("gotw")]
    series = {}
    if flagged:
        r = lg.h2h(flagged[0]["a"], flagged[0]["b"], (wk.season, wk.week))["record"]
        series = {"a_wins": r["w"], "b_wins": r["l"], "ties": r["t"]}
    out = {"season": wk.season, "week": wk.week, "final": False, "has_rosters": False, "tone": wk.tone,
           "headline": head, "headline_pattern": "preview.0",
           "lede": f"Week {wk.week} isn't final yet. Here's where every matchup stands.",
           "scoreboard": sb, "matchups": [], "gotw": ({"a": flagged[0]["a"], "b": flagged[0]["b"], "ap": S.r2(flagged[0]["ap"]),
                                       "bp": S.r2(flagged[0]["bp"]), "decimals": wk.dec(flagged[0]), "text": "", "series": series}
                                      if flagged else None),
           "awards": [], "power": [], "playoff_picture": pp,
           "playoff_week": wk.week > sv.reg_weeks, "bracket": [[g["a"], g["b"]] for g in bracket_games(sv, games)],
           "records_watch": [], "rivalry_notes": [], "on_this_day": None, "transactions": [], "managers": mans,
           "award_tally": [], "roast_target": None, "commissioner_note": "", "data": {"M": True},
           "plate_watch": pwatch, "plate_ceremony": None, "belt_ceremony": None, "plate": lg.plate_as_of(wk.season, wk.week),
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
        d = g.get("decimals", 1)
        (a, ap), (b, bp) = sorted(((g["a"], g["ap"]), (g["b"], g["bp"])), key=lambda x: -(x[1] or 0))
        lines += [f"## Game of the Week: {name(a)} {num(ap, d)}, {name(b)} {num(bp, d)}", "", g["text"], ""]
    if w.get("matchups"):
        lines += ["## Matchups", ""]
        for g in w["matchups"]:
            d = g.get("decimals", 1)
            (a, ap), (b, bp) = sorted(((g["a"], g["ap"]), (g["b"], g["bp"])), key=lambda x: -(x[1] or 0))
            lines += [f"### {name(a)} {num(ap, d)}, {name(b)} {num(bp, d)}", "", g["text"], ""]
    if w["awards"]:
        lines += ["## Awards", ""]
        for a in w["awards"]:
            lines.append(f"- **{a['name']}:** {name(a['pid'])} ({a['value']}). {a['context']}".rstrip())
        lines.append("")
    lines += ["## Scoreboard", "", "| Winner | Score | Loser | Score | Tags |", "|---|---|---|---|---|"]
    for g in w["scoreboard"]:
        d = g.get("decimals", 1)
        a, b, ap, bp = (g["a"], g["b"], g["ap"], g["bp"]) if (g["ap"] or 0) >= (g["bp"] or 0) else (g["b"], g["a"], g["bp"], g["ap"])
        lines.append(f"| {name(a)} | {num(ap or 0, d)} | {name(b)} | {num(bp or 0, d)} | {' '.join(g['tags'])} |")
    lines.append("")
    if w["managers"]:
        lines += ["## Around the league", ""]
        for m in w["managers"]:
            d = m.get("decimals", 1)
            res = {"W": "won", "L": "lost", "T": "tied"}.get(m["result"], "in progress")
            hi, lo = max(m["score"] or 0, m["opp_score"] or 0), min(m["score"] or 0, m["opp_score"] or 0)
            lines += [f"**{m['name']} ({m['team']})**, {res} {num(hi, d)}-{num(lo, d)} vs. {name(m['opp'])}. " + m["paragraph"], ""]
    if w["power"]:
        lines += ["## Power rankings", ""]
        for p in w["power"]:
            mv = "" if not p["prev_rank"] else (f" (up {p['prev_rank'] - p['rank']})" if p["prev_rank"] > p["rank"] else
                                                f" (down {p['rank'] - p['prev_rank']})" if p["prev_rank"] < p["rank"] else " (=)")
            lines.append(f"{p['rank']}. **{name(p['pid'])}**{mv}: {p['blurb']}")
        lines.append("")
    if (w.get("playoff_picture") or {}).get("text"):
        lines += ["## Playoff picture", "", w["playoff_picture"]["text"], ""]
    for title, key in (("Records watch", "records_watch"), ("Rivalry notes", "rivalry_notes"), ("Transactions", "transactions")):
        if w.get(key):
            lines += [f"## {title}", ""] + [f"- {r['text']}" for r in w[key]] + [""]
    if w.get("plate_ceremony"):
        lines += [f"## {w['plate_ceremony'].get('name', 'The Plate')}", "", w["plate_ceremony"]["text"], ""]
    if w.get("belt_ceremony"):
        lines += ["## The Belt", "", w["belt_ceremony"]["text"], ""]
    if w.get("plate_watch"):
        lines += [f"## {(w.get('plate') or {}).get('name', 'The Plate')} watch", "", w["plate_watch"]["text"], ""]
    if w.get("on_this_day"):
        lines += ["## On this day", "", w["on_this_day"]["text"], ""]
    return "\n".join(lines).rstrip() + "\n"


# The trash-talk phrasings (yff_trash.ROAST) become each table's "friendly" and "roast" lists; yff_harsh.ROAST
# replaces some of the "roast" ones.
for _key, _lst in T.ROAST.items():
    _tab, _, _kind = _key.partition(".")
    _obj = globals()[_tab]
    (_obj[_kind] if _kind else _obj)["friendly"] = list(_lst)
    (_obj[_kind] if _kind else _obj)["roast"] = list(H.ROAST.get(_key, _lst))
    (_obj[_kind] if _kind else _obj)["brutal"] = list(B.ROAST.get(_key, H.ROAST.get(_key, _lst)))
MU_OPEN["brutal"] = {k: list(v) for k, v in B.MU_OPEN.items()}
for _k, _v in MU_OPEN["roast"].items():
    MU_OPEN["brutal"].setdefault(_k, list(_v))
for _odds in (MU_ODDS_UP, MU_ODDS_DOWN):
    _odds["brutal"] = list(_odds.get("roast") or _odds["broadcast"])
