"""
yff_stats.py - league analytics over the assembled history (yff.assemble_history output).

Pure functions and small classes: no Yahoo calls, standard library only. Everything is keyed by pid
(the manager's account), never by team name. Rosters (R) come from yff_rosters' cache when present;
anything that needs them returns None when they are missing.

Main entry point: LeagueStats(history, league_key, lore). It computes lazily and caches what it
computed, so build one per loaded history and reuse it.
"""

import math
import random
import re
import statistics
import threading
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

import yff
import yff_rosters
import yff_brutal
import yff_harsh
import yff_trash

K_SHRINK = 3            # playoff odds: weeks of league-average scoring blended into each team's mean
SIMS = 10000            # simulations for the current odds
HISTORY_SIMS = 2000     # simulations for each past week's odds (odds history, prev_playoff, swings)
ELO_START, ELO_K, ELO_REGRESS = 1500.0, 20.0, 0.30
UPSET_WP = 0.35         # a winner below this pre-game win probability pulled an upset

PLATE_NAME = "The Plate"
PLATE_TEXT = ('A license plate cover that says "I suck at Fantasy Football". Last place at the end of the regular '
              "season puts it on their car for a year, then sends it to the next season's loser.")

_ODDS_CACHE = {}        # (league key, season, data signature) -> odds by week
_NORM = []
_NORM_LOCK = threading.Lock()


# --------------------------------------------------------------------------- display numbers (the UI's rules)
#
# One rule everywhere: round half-up from the decimal text of the number (120.05 -> 120.1), never Python's
# round(). Derived numbers (margins, gaps) are computed from the rounded parts that are shown next to them.

MINUS = "\u2212"


def q(x, d=1):
    """x rounded half-up to d decimals, as a Decimal."""
    return Decimal(str(float(x))).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP)


def num(x, d=1, comma=True):
    """Display text for a number: 1,505.2 / \u22123.4 (real minus sign)."""
    v = q(x, d)
    body = format(abs(v), (",." if comma else ".") + f"{d}f")
    return (MINUS if v < 0 else "") + body


def signed(x, d=1):
    """+38.1 / \u221228.2 / 0.0."""
    v = q(x, d)
    return ("+" if v > 0 else MINUS if v < 0 else "") + format(abs(v), f",.{d}f")


def dgap(a, b, d=1):
    """a - b computed from the displayed (rounded) parts, as a Decimal."""
    return q(a, d) - q(b, d)


def pair_dec(a, b):
    """Decimals for real matchup scores and their margins: always 2, the way Yahoo scores them."""
    return 2


def half_pct(p):
    """A share as a whole percent, half-up (efficiency, one-man show): 0.335 -> 34."""
    return int(q(float(p) * 100, 0))


def share_pct(p):
    """A share as display text ('34%'), never '100%' short of all of it or '0%' above nothing."""
    v = half_pct(p)
    if v >= 100 and p < 1:
        return ">99%"
    if v <= 0 < p:
        return "<1%"
    return f"{v}%"


def odds_pct(p, yes=False, no=False):
    """(text, number shown, show American odds?) for a probability, by the UI's rules: '100%' only when
    mathematically certain, '0%' only when mathematically out, '<1%' and '>99%' near the ends, American odds
    only between 1% and 99%."""
    if yes:
        return "100%", 100, False
    if no:
        return "0%", 0, False
    p = float(q(p, 3))  # the same 3-decimal number /api/insights gives
    if p >= 0.995:
        return ">99%", 99, False
    if p < 0.005:
        return "<1%", 1, False
    v = min(99, max(1, int(q(p * 100, 0))))
    return f"{v}%", v, True


def odds_texts(o):
    """Display text for one team's odds, by the rules above: {"playoff", "bye", "title", "last"}. '100%' and
    '0%' only when certain: clinched / eliminated / the Plate decided, or a finished season."""
    fin = o.get("final", False)
    out_ = o.get("eliminated", False)

    def t(p, yes, no):
        return odds_pct(p, yes or (fin and p >= 1), no or (fin and p <= 0))[0]
    return {"playoff": t(o["playoff"], o.get("clinched", False), out_),
            "bye": t(o["bye"], o.get("bye_clinched", False), out_ or o.get("bye_out", False)),
            "title": t(o["title"], o.get("title_clinched", False), out_ or o.get("title_out", False)),
            "last": t(o["last"], o.get("plate_clinched", False), o.get("plate_safe", False))}


def american_pct(v):
    """American odds from the whole percent that is shown (derived from the displayed number)."""
    a = american(v / 100.0)
    if a is None:
        return None
    return ("+" if a > 0 else MINUS) + str(abs(a))


def r2(x):
    return None if x is None else round(float(x) + 0.0, 2)


def r3(x):
    return None if x is None else round(float(x) + 0.0, 3)


def rec0():
    return {"w": 0, "l": 0, "t": 0}


def add_result(rec, me, op):
    rec["w" if me > op else "l" if me < op else "t"] += 1


def win_pct(rec):
    n = rec["w"] + rec["l"] + rec["t"]
    return (rec["w"] + rec["t"] / 2) / n if n else 0.0


def rec_str(rec):
    return f"{rec['w']}-{rec['l']}" + (f"-{rec['t']}" if rec.get("t") else "")


def res(me, op):
    return "W" if me > op else "L" if me < op else "T"


def side(g, pid):
    """(my score, opp pid, opp score, my team, opp team) of a game from pid's side."""
    if g["a"] == pid:
        return g["ap"], g["b"], g["bp"], g.get("at"), g.get("bt")
    return g["bp"], g["a"], g["ap"], g.get("bt"), g.get("at")


def streak_of(seq):
    """'W3' style current streak of a W/L/T sequence (oldest first)."""
    if not seq:
        return None
    n = 0
    for r in reversed(seq):
        if r != seq[-1]:
            break
        n += 1
    return f"{seq[-1]}{n}"


def bracket_order(size):
    """Standard bracket slots: 4 -> [1, 4, 2, 3]; 8 -> [1, 8, 4, 5, 2, 7, 3, 6]."""
    order = [1]
    while len(order) < size:
        n = len(order) * 2
        order = [x for s in order for x in (s, n + 1 - s)]
    return order


def next_pow2(n):
    size = 1
    while size < max(1, n):
        size *= 2
    return size


def norm_table():
    """Inverse-normal lookup table: 65,536 equally likely standard normal values (fast sampling)."""
    # built whole, then swapped in under a lock: the server is threaded, and a half-built table read by a second
    # request (the first page load asks for insights and the Weekly at once) raised IndexError
    if len(_NORM) < 65536:
        with _NORM_LOCK:
            if len(_NORM) < 65536:
                nd = statistics.NormalDist()
                _NORM[:] = [nd.inv_cdf((i + 0.5) / 65536) for i in range(65536)]
    return _NORM


def american(p):
    """American odds for a probability: 20% -> +400, 75% -> -300 (None at 0 or 1)."""
    if p is None or p <= 0 or p >= 1:
        return None
    if p <= 0.5:  # even money is +100
        return int(q(100 * (1 - p) / p, 0))
    return -int(q(100 * p / (1 - p), 0))


def ordinal(n):
    n = int(n)
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


HOW = {
    "power": "Power score = 0.40 x season all-play win % + 0.25 x all-play win % over the last 3 weeks played "
             "+ 0.20 x points per game scaled 0-1 across the league + 0.15 x actual win %. A new tier starts "
             "when the gap to the next team's score is more than half the standard deviation of all scores.",
    "odds": "10,000 simulations of the rest of the regular season and the playoffs (2,000 for past weeks). "
            "Each weekly score is drawn from a normal curve centred on the team's average blended with 3 weeks "
            "of league-average scoring, with the league's pooled week-to-week spread; Yahoo's projections are "
            "used for the week being played when known. Seeds go by record, then points for, with the league's "
            "own playoff size (top seeds get byes when the bracket needs them). Last = finishing last in the "
            "regular-season standings (wins + ties/2, then points for), which earns the Plate. Clinched and eliminated "
            "are mathematical: no remaining results can change them. Finished seasons show what actually happened.",
    "plate": "The Plate goes to last place in the regular-season standings once the regular season is final: fewest "
             "wins (ties count half), then fewest points for. Playoff and consolation games never matter. The holder "
             "keeps it until the next season's regular season ends. Plate clinched = no remaining result can lift "
             "the team out of last on records alone; safe = some other team can no longer catch it from below.",
    "xw": "Expected wins (xW): each week a team earns the share of the other teams it outscored (ties count "
          "half), summed over the regular season. All-play is the same comparison as a record.",
    "luck": "Luck = actual wins + ties/2 - xW. A lucky win is a win while scoring below that week's median; an "
            "unlucky loss is a loss while scoring above it.",
    "opp_luck": "Opponent luck = gifts - steals. A steal is a loss where you outscored what that opponent usually "
                "scores (his regular-season average that year, not counting this game), so his big night cost you "
                "the win. A gift is a win where you scored less than his usual and he laid an egg. Ties count half.",
    "elo": "Elo: everyone starts at 1500; after each game the winner takes K=20 x (1 - expected) points from the "
           "loser, where expected = 1 / (1 + 10^((opponent - you) / 400)). Each new season pulls ratings 30% back "
           "toward 1500. Playoff and consolation games count.",
    "belt": "The Belt belongs to the reigning champion: the champion of a season holds it from the week the title "
            "is decided until the next season's champion is decided, then hands it over.",
}


# --------------------------------------------------------------------------- one season

class SeasonView:
    def __init__(self, lg, info):
        self.lg = lg
        self.info = info
        self.year = int(info["season"])
        self.finished = bool(info.get("finished"))
        self.league_key = info.get("league_key")
        fin = [f for f in lg.h["finishes"] if int(f["season"]) == self.year]
        self.pids = [f["pid"] for f in fin]
        self.team = {f["pid"]: f.get("team") for f in fin}
        self.team_key = {f["pid"]: f.get("team_key") for f in fin}
        self.pid_by_team_key = {v: k for k, v in self.team_key.items() if v}
        self.yahoo_rank = {f["pid"]: f.get("rank") for f in fin}
        self.yahoo_seed = {f["pid"]: f.get("seed") for f in fin}
        self.games = sorted((g for g in lg.h["games"] if g["season"] == self.year),
                            key=lambda g: (g["week"], g["a"], g["b"]))
        self.upcoming = sorted((g for g in lg.h.get("upcoming", []) if g["season"] == self.year),
                               key=lambda g: (g["week"], g["a"], g["b"]))
        reg = [g["week"] for g in self.games + self.upcoming if g["type"] == "regular"]
        self.reg_weeks = info.get("reg_weeks") or (max(reg) if reg else 13)
        self.playoff_start = info.get("playoff_start") or self.reg_weeks + 1
        self.spots = info.get("playoff_spots") or lg.default_spots(self.year)
        self.spots = max(1, min(self.spots, len(self.pids) or self.spots))
        self.bracket_size = next_pow2(self.spots)
        self.byes = self.bracket_size - self.spots
        self.current_week = info.get("current_week")
        self.final_weeks = sorted({g["week"] for g in self.games})
        self.reg_final_weeks = sorted({g["week"] for g in self.games if g["type"] == "regular"})
        self.weeks_played = max(self.reg_final_weeks) if self.reg_final_weeks else 0
        self.by_week = defaultdict(list)
        self.score = defaultdict(dict)   # week -> pid -> score
        self.opp = defaultdict(dict)     # week -> pid -> game
        for g in self.games:
            self.by_week[g["week"]].append(g)
            self.score[g["week"]][g["a"]] = g["ap"]
            self.score[g["week"]][g["b"]] = g["bp"]
            self.opp[g["week"]][g["a"]] = g
            self.opp[g["week"]][g["b"]] = g
        self._allplay = {}
        self._cache = {}

    # ---- weekly building blocks
    def allplay_week(self, week):
        """pid -> {"w","l","t"} against every other team that played that week."""
        if week not in self._allplay:
            sc = self.score.get(week, {})
            vals = list(sc.values())
            out = {}
            for pid, s in sc.items():
                w = sum(1 for v in vals if v < s)
                t = sum(1 for v in vals if v == s) - 1
                out[pid] = {"w": w, "l": len(vals) - 1 - w - t, "t": t}
            self._allplay[week] = out
        return self._allplay[week]

    def median(self, week):
        vals = list(self.score.get(week, {}).values())
        return statistics.median(vals) if vals else None

    def week_rank(self, week):
        """pid -> rank of that week's score (1 = highest; equal scores share a rank)."""
        sc = self.score.get(week, {})
        return {pid: 1 + sum(1 for v in sc.values() if v > s) for pid, s in sc.items()}

    def week_final(self, week):
        return week in self.by_week and not any(g["week"] == week for g in self.upcoming)

    def games_through(self, week, types=("regular",)):
        return [g for g in self.games if g["week"] <= week and g["type"] in types]

    def standings(self, week=None, types=("regular",)):
        """pid -> {"record","pf","pa","games"} through a week (default: every final game)."""
        week = 99 if week is None else week
        out = {p: {"record": rec0(), "pf": 0.0, "pa": 0.0, "games": 0} for p in self.pids}
        for g in self.games_through(week, types):
            for pid in (g["a"], g["b"]):
                me, op, os_, _, _ = side(g, pid)
                row = out.setdefault(pid, {"record": rec0(), "pf": 0.0, "pa": 0.0, "games": 0})
                add_result(row["record"], me, os_)
                row["pf"] += me
                row["pa"] += os_
                row["games"] += 1
        return out

    def seed_order(self, week=None):
        """pids by record (win %), then points for, through a regular-season week."""
        st = self.standings(week)
        return sorted(self.pids, key=lambda p: (-win_pct(st[p]["record"]), -st[p]["pf"], p))

    def results_seq(self, pid, week=None, types=("regular", "playoffs", "consolation")):
        week = 99 if week is None else week
        seq = []
        for g in self.games:
            if g["week"] <= week and g["type"] in types and pid in (g["a"], g["b"]):
                me, _, op, _, _ = side(g, pid)
                seq.append(res(me, op))
        return seq

    # ---- the Plate (last place in the regular season)
    def reg_final(self, week=None):
        """Is the regular season over (as of a week)?"""
        if week is not None and week < self.reg_weeks:
            return False
        if self.finished:
            return True
        return self.weeks_played >= self.reg_weeks and not any(g["type"] == "regular" for g in self.upcoming)

    def plate_loser(self):
        """This season's Plate: last in the regular-season standings (None until the regular season is final,
        or before the first Plate season). A lore override wins."""
        since, overrides = self.lg.plate_rules()
        if self.year < since or not self.reg_final():
            return None
        if overrides.get(self.year) in self.pids:
            return overrides[self.year]
        order = self.seed_order(self.reg_weeks)
        return order[-1] if order else None

    def remaining_reg(self, week):
        """pid -> regular-season games left after a week (unknown weeks count one game each)."""
        remaining = defaultdict(int)
        sched = [g for g in self.games + self.upcoming if g["type"] == "regular" and g["week"] > week]
        known = {g["week"] for g in sched}
        for g in sched:
            remaining[g["a"]] += 1
            remaining[g["b"]] += 1
        for w in range(week + 1, self.reg_weeks + 1):
            if w not in known:
                for p in self.pids:
                    remaining[p] += 1
        return remaining

    def plate_flags(self, week):
        """pid -> (plate_clinched, plate_safe) after a week, on records alone. Once the regular season is
        final it is decided: the loser is clinched and everyone else is safe."""
        if self.reg_final(week):
            loser = self.plate_loser() or (self.seed_order(self.reg_weeks) or [None])[-1]
            return {p: (p == loser, p != loser) for p in self.pids}
        st = self.standings(week)
        rem = self.remaining_reg(week)
        wp = {p: st[p]["record"]["w"] + st[p]["record"]["t"] / 2 for p in self.pids}
        out = {}
        for p in self.pids:
            mx = wp[p] + rem[p]
            others = [q for q in self.pids if q != p]
            clinched = bool(others) and all(wp[q] > mx for q in others)
            safe = any(wp[q] + rem[q] < wp[p] for q in others)
            out[p] = (clinched, safe)
        return out

    def plate_clinched_week(self):
        """First week the loser was certain on records alone (None when decided on the last week or on points)."""
        loser = self.plate_loser()
        since, overrides = self.lg.plate_rules()
        if not loser or self.year in overrides:
            return None
        for w in self.reg_final_weeks:
            if w >= self.reg_weeks:
                break
            if self.plate_flags(w)[loser][0]:
                return w
        return None

    # ---- luck lab
    def luck_table(self, week=None):
        """pid -> allplay record, xw, luck, lucky wins, unlucky losses (regular season through week), and the
        opponents' side of luck: stolen (losses where you beat what that opponent usually scores; he had a big
        night), gifted (wins where you didn't, and he laid an egg) and opp_luck = gifted - stolen. "Usually" is the
        opponent's regular-season average through `week` without this game. Ties count half."""
        week = self.weeks_played if week is None else week
        blank = lambda: {"allplay": rec0(), "xw": 0.0, "wins": 0.0, "lucky": 0, "unlucky": 0, "stolen": 0.0, "gifted": 0.0}
        out = {p: blank() for p in self.pids}
        tot, cnt = defaultdict(float), defaultdict(int)
        for w in self.reg_final_weeks:
            if w > week:
                break
            for pid, v in self.score[w].items():
                if v is not None:
                    tot[pid] += v
                    cnt[pid] += 1
        for w in self.reg_final_weeks:
            if w > week:
                break
            ap = self.allplay_week(w)
            med = self.median(w)
            n = len(self.score[w])
            for pid, r in ap.items():
                row = out.setdefault(pid, blank())
                for k in ("w", "l", "t"):
                    row["allplay"][k] += r[k]
                if n > 1:
                    row["xw"] += (r["w"] + r["t"] / 2) / (n - 1)
                g = self.opp[w][pid]
                if g["type"] != "regular":
                    continue
                me, _, op, _, _ = side(g, pid)
                row["wins"] += 1 if me > op else 0.5 if me == op else 0
                if me > op and me < med:
                    row["lucky"] += 1
                if me < op and me > med:
                    row["unlucky"] += 1
                o = g["b"] if g["a"] == pid else g["a"]
                if cnt[o] > 1:
                    usual = (tot[o] - op) / (cnt[o] - 1)
                    if me <= op and me > usual:
                        row["stolen"] += 1 if me < op else 0.5
                    elif me >= op and me < usual:
                        row["gifted"] += 1 if me > op else 0.5
        for row in out.values():
            row["luck"] = row["wins"] - row["xw"]
            row["opp_luck"] = row["gifted"] - row["stolen"]
        return out

    # ---- power rankings
    def power(self):
        """week -> pid -> {"rank","prev_rank","score","tier", parts}; every final week of the season."""
        if "power" in self._cache:
            return self._cache["power"]
        out, prev = {}, None
        hist_ap = defaultdict(list)  # pid -> [(week, allplay pct)]
        res_ = defaultdict(lambda: rec0())
        pts = defaultdict(list)
        for w in self.final_weeks:
            ap = self.allplay_week(w)
            for pid, r in ap.items():
                n = r["w"] + r["l"] + r["t"]
                hist_ap[pid].append((r["w"] + r["t"] / 2, n))
                pts[pid].append(self.score[w][pid])
                me, _, op, _, _ = side(self.opp[w][pid], pid)
                add_result(res_[pid], me, op)
            ppg = {p: sum(v) / len(v) for p, v in pts.items() if v}
            lo, hi = (min(ppg.values()), max(ppg.values())) if ppg else (0, 0)
            rows = {}
            for pid in ppg:
                a = hist_ap[pid]
                season_ap = sum(x for x, _ in a) / max(1, sum(n for _, n in a))
                last3 = a[-3:]
                l3 = sum(x for x, _ in last3) / max(1, sum(n for _, n in last3))
                ppg_s = (ppg[pid] - lo) / (hi - lo) if hi > lo else 0.5
                wp = win_pct(res_[pid])
                score = 0.40 * season_ap + 0.25 * l3 + 0.20 * ppg_s + 0.15 * wp
                rows[pid] = {"score": score, "allplay_pct": season_ap, "last3_pct": l3, "ppg": ppg[pid],
                             "win_pct": wp, "record": dict(res_[pid])}
            order = sorted(rows, key=lambda p: (-rows[p]["score"], -rows[p]["ppg"], p))
            scores = [rows[p]["score"] for p in order]
            sd = statistics.pstdev(scores) if len(scores) > 1 else 0
            tier = 1
            for i, p in enumerate(order):
                if i and scores[i - 1] - scores[i] > 0.5 * sd:
                    tier += 1
                rows[p]["rank"] = i + 1
                rows[p]["tier"] = tier
                rows[p]["prev_rank"] = prev[p]["rank"] if prev and p in prev else None
            out[w] = rows
            prev = rows
        self._cache["power"] = out
        return out

    def power_at(self, week):
        pw = self.power()
        ws = [w for w in pw if w <= week]
        return pw[max(ws)] if ws else {}

    # ---- playoff odds
    def _signature(self):
        since, over = self.lg.plate_rules()
        sig = [(since, tuple(sorted(over.items())))]
        sig += [(g["week"], g["a"], g["b"], g["ap"], g["bp"], g["type"]) for g in self.games]
        sig += [(g["week"], g["a"], g["b"], g.get("ap_proj"), g.get("bp_proj"), g["type"]) for g in self.upcoming]
        return hash(tuple(sig)) ^ hash((self.spots, self.reg_weeks, self.playoff_start, tuple(self.pids)))

    def seeds_final(self):
        """pid -> seed after the regular season (Yahoo's seed when it gave one, else record then points)."""
        ys = {p: s for p, s in self.yahoo_seed.items() if s}
        if len(ys) >= self.spots and sorted(ys.values())[:self.spots] == list(range(1, self.spots + 1)):
            order = sorted(ys, key=lambda p: ys[p])
            rest = [p for p in self.seed_order(self.reg_weeks) if p not in ys]
            return {p: i + 1 for i, p in enumerate(order + rest)}
        return {p: i + 1 for i, p in enumerate(self.seed_order(self.reg_weeks))}

    def playoff_teams_actual(self):
        teams = set()
        for g in self.games:
            if g["type"] == "playoffs":
                teams.update([g["a"], g["b"]])
        # mid-playoffs a team on a bye hasn't played a playoff game yet, but it is in: add it from the schedule
        # and the seeds
        if teams and not self.finished:
            for g in self.upcoming:
                if g["type"] == "playoffs":
                    teams.update([g["a"], g["b"]])
            if len(teams) < self.spots:
                sf = self.seeds_final()
                teams.update(p for p in self.pids if sf.get(p, 99) <= self.spots)
        return teams

    def _known_playoff_results(self):
        known = {}
        for g in self.games:
            if g["type"] == "playoffs" and g["ap"] != g["bp"]:
                win = g["a"] if g["ap"] > g["bp"] else g["b"]
                known[(g["week"], frozenset((g["a"], g["b"])))] = win
        return known

    def _model(self, week):
        """Inputs to the simulation as of the end of `week`."""
        pids = self.pids
        idx = {p: i for i, p in enumerate(pids)}
        n = len(pids)
        base_w, base_pf, cnt, tot = [0.0] * n, [0.0] * n, [0] * n, [0.0] * n
        mine = defaultdict(list)
        for g in self.games:
            if g["type"] != "regular" or g["week"] > week:
                continue
            for pid in (g["a"], g["b"]):
                if pid not in idx:
                    continue
                me, _, op, _, _ = side(g, pid)
                i = idx[pid]
                base_w[i] += 1.0 if me > op else 0.5 if me == op else 0.0
                base_pf[i] += me
                cnt[i] += 1
                tot[i] += me
                mine[pid].append(me)
        allv = [v for vs in mine.values() for v in vs]
        prior_mean, prior_ss, prior_df = self.lg.prior_scoring(self.year)
        lmean = (sum(allv) / len(allv)) if allv else (prior_mean or 100.0)
        ss, df = prior_ss, prior_df
        for vs in mine.values():
            if len(vs) > 1:
                m = sum(vs) / len(vs)
                ss += sum((v - m) ** 2 for v in vs)
                df += len(vs) - 1
        sigma = math.sqrt(ss / df) if df > 1 else 20.0
        mu = [(cnt[i] * (tot[i] / cnt[i] if cnt[i] else 0) + K_SHRINK * lmean) / (cnt[i] + K_SHRINK) for i in range(n)]
        sched = defaultdict(list)
        for g in self.games + self.upcoming:
            if g["type"] == "regular" and g["week"] > week and g["a"] in idx and g["b"] in idx:
                sched[g["week"]].append(g)
        rem, unknown = [], []
        for w in range(week + 1, self.reg_weeks + 1):
            if not sched.get(w):
                unknown.append(w)
                continue
            for g in sched[w]:
                i, j = idx[g["a"]], idx[g["b"]]
                mi = g.get("ap_proj") if (w == week + 1 and g.get("ap_proj")) else mu[i]
                mj = g.get("bp_proj") if (w == week + 1 and g.get("bp_proj")) else mu[j]
                rem.append((i, j, mi, mj))
        proj = {}
        for g in self.upcoming:
            if g["week"] == week + 1 and g["type"] == "playoffs" and g.get("ap_proj") and g.get("bp_proj"):
                proj[(g["week"], g["a"])] = g["ap_proj"]
                proj[(g["week"], g["b"])] = g["bp_proj"]
        return {"idx": idx, "base_w": base_w, "base_pf": base_pf, "mu": mu, "sigma": sigma, "rem": rem,
                "unknown": unknown, "proj": proj, "lmean": lmean}

    def _simulate(self, week, sims):
        pids, n = self.pids, len(self.pids)
        m = self._model(week)
        rnd = random.Random(self.year * 100 + week)  # fixed per (season, week): repeatable
        T = norm_table()
        gb = rnd.getrandbits
        sig, mu, rem = m["sigma"], m["mu"], m["rem"]
        spots, byes = self.spots, self.byes
        playoff, bye, title, last = [0] * n, [0] * n, [0] * n, [0] * n
        seed_ct = [[0] * spots for _ in range(n)]
        reg_done = week >= self.reg_weeks
        fixed_order = None
        fixed_last = None
        if reg_done:
            sf = self.seeds_final()
            fixed_order = [m["idx"][p] for p in sorted(pids, key=lambda p: sf.get(p, 99))]
            pl = self.plate_loser() if self.reg_final(week) else None
            fixed_last = m["idx"][pl] if pl in m["idx"] else m["idx"][self.seed_order(self.reg_weeks)[-1]]
        known = {k: v for k, v in self._known_playoff_results().items() if k[0] <= week}
        slots_tpl = bracket_order(self.bracket_size)
        proj = m["proj"]
        for _ in range(sims):
            if fixed_order is None:
                wv = m["base_w"][:]
                pf = m["base_pf"][:]
                for i, j, mi, mj in rem:
                    si = mi + sig * T[gb(16)]
                    sj = mj + sig * T[gb(16)]
                    pf[i] += si
                    pf[j] += sj
                    if si > sj:
                        wv[i] += 1.0
                    elif sj > si:
                        wv[j] += 1.0
                    else:
                        wv[i] += 0.5
                        wv[j] += 0.5
                for _w in m["unknown"]:  # schedule not known yet: random pairings
                    order = list(range(n))
                    rnd.shuffle(order)
                    for a in range(0, n - 1, 2):
                        i, j = order[a], order[a + 1]
                        si = mu[i] + sig * T[gb(16)]
                        sj = mu[j] + sig * T[gb(16)]
                        pf[i] += si
                        pf[j] += sj
                        if si > sj:
                            wv[i] += 1.0
                        elif sj > si:
                            wv[j] += 1.0
                        else:
                            wv[i] += 0.5
                            wv[j] += 0.5
                order = sorted(range(n), key=lambda k: (wv[k], pf[k]), reverse=True)
            else:
                order = fixed_order
            for s in range(spots):
                k = order[s]
                playoff[k] += 1
                seed_ct[k][s] += 1
                if s < byes:
                    bye[k] += 1
            last[order[-1] if fixed_last is None else fixed_last] += 1
            # the bracket
            slots = [order[s - 1] if s <= spots else None for s in slots_tpl]
            wk = self.playoff_start
            while len(slots) > 1:
                nxt = []
                for a in range(0, len(slots), 2):
                    i, j = slots[a], slots[a + 1]
                    if i is None or j is None:
                        nxt.append(i if j is None else j)
                        continue
                    kw = known.get((wk, frozenset((pids[i], pids[j]))))
                    if kw is not None:
                        nxt.append(m["idx"][kw])
                        continue
                    si = proj.get((wk, pids[i]), mu[i]) + sig * T[gb(16)]
                    sj = proj.get((wk, pids[j]), mu[j]) + sig * T[gb(16)]
                    nxt.append(i if si >= sj else j)
                slots = nxt
                wk += 1
            title[slots[0]] += 1
        out = {}
        for p, i in m["idx"].items():
            out[p] = {"playoff": playoff[i] / sims, "bye": bye[i] / sims, "title": title[i] / sims,
                      "last": last[i] / sims, "seed_dist": [c / sims for c in seed_ct[i]]}
        return out

    def _math_flags(self, week):
        """Mathematically clinched / eliminated after a regular-season week (conservative: PF tiebreaks
        count as 'could go either way')."""
        st = self.standings(week)
        remaining = self.remaining_reg(week)
        wp = {p: st[p]["record"]["w"] + st[p]["record"]["t"] / 2 for p in self.pids}
        if all(remaining[p] == 0 for p in self.pids):
            sf = self.seeds_final() if week >= self.reg_weeks else {p: i + 1 for i, p in enumerate(self.seed_order(week))}
            return {p: (sf[p] <= self.spots, sf[p] > self.spots) for p in self.pids}
        out = {}
        for p in self.pids:
            lo, hi = wp[p], wp[p] + remaining[p]
            threats = sum(1 for q in self.pids if q != p and wp[q] + remaining[q] >= lo)
            above = sum(1 for q in self.pids if q != p and wp[q] > hi)
            out[p] = (threats < self.spots, above >= self.spots)
        return out

    def knocked_out(self, week):
        """The teams that have lost a playoff game by the end of a week: they can't win the title any more."""
        return {(g["b"] if g["ap"] > g["bp"] else g["a"]) for g in self.games
                if g["type"] == "playoffs" and g["week"] <= week and g["ap"] != g["bp"]}

    def _actual_odds(self):
        sf = self.seeds_final()
        teams = self.playoff_teams_actual()
        if not teams:
            teams = {p for p in self.pids if sf.get(p, 99) <= self.spots}
        first = {g["a"] for g in self.games if g["type"] == "playoffs" and g["week"] == self.playoff_start}
        first |= {g["b"] for g in self.games if g["type"] == "playoffs" and g["week"] == self.playoff_start}
        ranks = {p: r for p, r in self.yahoo_rank.items() if r}
        plate = self.plate_loser() or (self.seed_order(self.reg_weeks) or [None])[-1]
        order = sorted(teams, key=lambda p: sf.get(p, 99))
        out = {}
        for p in self.pids:
            inn = p in teams
            sd = [0.0] * self.spots
            if inn and order.index(p) < self.spots:
                sd[order.index(p)] = 1.0
            out[p] = {"playoff": 1.0 if inn else 0.0,
                      "bye": 1.0 if inn and self.byes and p not in first else 0.0,
                      "title": 1.0 if ranks.get(p) == 1 else 0.0,
                      "last": 1.0 if p == plate else 0.0,
                      "seed_dist": sd, "clinched": inn, "eliminated": not inn,
                      "plate_clinched": p == plate, "plate_safe": p != plate, "final": True}
        return out

    def odds_by_week(self):
        """week -> pid -> odds as of the end of that week, for every final regular-season week (and the
        current state). The latest week uses SIMS simulations, earlier weeks HISTORY_SIMS."""
        key = (self.lg.league_key, self.year, self._signature())
        if key in _ODDS_CACHE:
            return _ODDS_CACHE[key]
        out = {}
        weeks = [w for w in self.reg_final_weeks]
        latest = max(self.final_weeks) if self.final_weeks else 0
        if not self.finished and latest not in weeks and latest:
            weeks.append(latest)  # in the playoffs: odds from the current bracket state
        for w in weeks:
            sims = SIMS if (w == latest and not self.finished) else HISTORY_SIMS
            o = self._simulate(w, sims)
            flags = self._math_flags(min(w, self.reg_weeks))
            pflags = self.plate_flags(min(w, self.reg_weeks))
            out_now = self.knocked_out(w)
            tg = self.title_game() if w > self.reg_weeks else None
            won = tg and tg["week"] <= w and tg["ap"] != tg["bp"]
            champ = (tg["a"] if tg["ap"] > tg["bp"] else tg["b"]) if won else None
            sf = self.seeds_final() if w >= self.reg_weeks else {}   # the seeds are set, so the byes are too
            for p, v in o.items():
                c, e = flags.get(p, (False, False))
                v["clinched"], v["eliminated"] = c, e
                v["title_out"], v["title_clinched"] = e or p in out_now or bool(champ and p != champ), p == champ
                v["bye_clinched"] = bool(sf and self.byes and sf.get(p, 99) <= self.byes)
                v["bye_out"] = bool(sf and not v["bye_clinched"])
                pc, ps = pflags.get(p, (False, False))
                v["plate_clinched"], v["plate_safe"] = pc, ps
                if pc:
                    v["last"] = 1.0
                elif ps:
                    v["last"] = 0.0
                if c:
                    v["playoff"] = 1.0
                if e and w <= self.reg_weeks:
                    v["playoff"] = 0.0
                    v["bye"] = 0.0
            out[w] = o
        _ODDS_CACHE[key] = out
        return out

    def odds_now(self):
        """(as-of week, odds) for the season's current state; finished seasons: what happened."""
        if self.finished:
            return None, self._actual_odds()
        ob = self.odds_by_week()
        if not ob:
            return 0, None
        w = max(ob)
        return w, ob[w]

    def odds_at(self, week):
        """Odds as of the end of a given week (None before week 1 or when unknown)."""
        ob = self.odds_by_week()
        ws = [w for w in ob if w <= week]
        return ob[max(ws)] if ws else None

    # ---- playoffs as they happened
    def bracket_games(self):
        """Playoff and consolation games with rounds and seeds."""
        sf = self.seeds_final()
        out = []
        for g in self.games:
            if g["type"] == "regular":
                continue
            rnd_ = g["week"] - self.playoff_start + 1
            win = g["a"] if g["ap"] > g["bp"] else g["b"] if g["bp"] > g["ap"] else None
            out.append({"week": g["week"], "round": rnd_, "type": g["type"], "a": g["a"], "b": g["b"],
                        "ap": r2(g["ap"]), "bp": r2(g["bp"]), "a_seed": sf.get(g["a"]), "b_seed": sf.get(g["b"]),
                        "winner": win, "label": self.round_label(g)})
        return out

    def title_game(self):
        """The season's final (playoff final), once played; None otherwise."""
        fin = [g for g in self.games if g["type"] == "playoffs" and self.round_label(g) == "Final"]
        return fin[-1] if fin else None

    def champion(self):
        """The season's champion once the title is decided: Yahoo's final rank 1 for a finished season, else the
        winner of the final; None before that."""
        if self.finished:
            one = [p for p, r in self.yahoo_rank.items() if r == 1]
            if one:
                return one[0]
        g = self.title_game()
        if g and g["ap"] != g["bp"]:
            return g["a"] if g["ap"] > g["bp"] else g["b"]
        return None

    def title_week(self):
        """The week the title was decided (the final's week); None while undecided."""
        if not self.champion():
            return None
        g = self.title_game()
        return g["week"] if g else (max(self.final_weeks) if self.final_weeks else None)

    def round_label(self, g):
        if g["type"] == "consolation":
            po = self.playoff_teams_actual()
            if g["a"] in po and g["b"] in po:
                last = max((x["week"] for x in self.games if x["type"] != "regular"), default=g["week"])
                return "Third-place game" if g["week"] >= last else "Fifth-place game"
            return "Consolation"
        # Yahoo types the third-place (and fifth-place) games "playoffs" too: a team that already lost a playoff
        # game is playing for a place, not the title
        out_before = {(x["b"] if x["ap"] > x["bp"] else x["a"]) for x in self.games
                      if x["type"] == "playoffs" and x["week"] < g["week"] and x["ap"] != x["bp"]}
        if g["a"] in out_before or g["b"] in out_before:
            last = max((x["week"] for x in self.games if x["type"] != "regular"), default=g["week"])
            return "Third-place game" if g["week"] >= last else "Fifth-place game"
        rounds = int(math.log2(self.bracket_size)) if self.bracket_size > 1 else 1
        left = rounds - (g["week"] - self.playoff_start)
        return {1: "Final", 2: "Semifinal", 3: "Quarterfinal"}.get(left, f"Round {g['week'] - self.playoff_start + 1}")

    def playoff_result(self, pid):
        """Plain-English playoff result: Champion / Lost final / Lost semifinal / Missed playoffs / ..."""
        if pid not in self.pids:
            return None
        teams = self.playoff_teams_actual()
        if pid not in teams:
            if not self.finished and not teams:
                return "In progress"
            return "Missed playoffs" if (self.finished or teams) else "In progress"
        if self.finished and self.yahoo_rank.get(pid) == 1:
            return "Champion"
        if self.finished and self.lg.co_champion(self.year) == pid:
            return "Co-champion"
        lost = [g for g in self.games if g["type"] == "playoffs" and pid in (g["a"], g["b"])
                and side(g, pid)[0] < side(g, pid)[2]]
        if lost:
            return "Lost " + self.round_label(lost[0]).lower()
        return "Champion" if self.finished else "Alive"

    def toilet_bowl(self):
        """Winner of the consolation bracket among non-playoff teams, when the games show one."""
        po = self.playoff_teams_actual()
        cons = [g for g in self.games if g["type"] == "consolation" and g["a"] not in po and g["b"] not in po]
        if not cons:
            return None
        lost = set()
        for g in cons:
            if g["ap"] != g["bp"]:
                lost.add(g["a"] if g["ap"] < g["bp"] else g["b"])
        lastw = max(g["week"] for g in cons)
        cands = [(g["a"] if g["ap"] > g["bp"] else g["b"]) for g in cons if g["week"] == lastw and g["ap"] != g["bp"]]
        cands = [p for p in cands if p not in lost]
        return cands[0] if len(cands) == 1 else None


# --------------------------------------------------------------------------- the whole league

class LeagueStats:
    def __init__(self, history, league_key=None, lore=None, rosters=None):
        self.h = history
        self.league_key = league_key or (history["seasons"][-1]["league_key"] if history["seasons"] else "")
        self.lore = lore or {}
        self.rosters = rosters if rosters is not None else yff_rosters.CACHE
        self.people = {p["id"]: p for p in history["people"]}
        mg = (self.lore or {}).get("managers") or {}
        if any(shown_name(mg.get(pid)) for pid in self.people):   # monograms follow the names the app shows
            ppl = [dict(p, name=shown_name(mg.get(p["id"])) or p.get("name")) for p in history["people"]]
            yff._unique_initials(ppl)
            self.people = {p["id"]: dict(self.people[p["id"]], initials=p["initials"]) for p in ppl}
        self.season_info = {int(s["season"]): s for s in history["seasons"]}
        self.years = sorted(self.season_info)
        self.games = sorted(history["games"], key=lambda g: (g["season"], g["week"], g["a"], g["b"]))
        self._views = {}
        self._cache = {}
        self._lineups = {}

    # ---- basics
    def name(self, pid):
        """The name the app shows: Name to show, else the nickname, else the Yahoo name."""
        m = (self.lore.get("managers") or {}).get(pid) or {}
        return shown_name(m) or (self.people.get(pid) or {}).get("name") or pid

    def season(self, year):
        year = int(year)
        if year not in self.season_info:
            raise KeyError(year)
        if year not in self._views:
            self._views[year] = SeasonView(self, self.season_info[year])
        return self._views[year]

    def latest_year(self):
        return self.years[-1] if self.years else None

    # ---- the Plate
    def plate_rules(self):
        """(first Plate season, {season: manual loser}) from the lore file."""
        pl = self.lore.get("plate") or {}
        since = pl.get("since")
        try:
            since = int(since) if since not in (None, "") else None
        except (TypeError, ValueError):
            since = None
        over = {}
        for k, v in (pl.get("overrides") or {}).items():
            try:
                over[int(k)] = v
            except (TypeError, ValueError):
                pass
        return (since if since is not None else (self.years[0] if self.years else 0)), over

    def plate_name(self):
        return self.lore.get("sacko_name") or PLATE_NAME

    def plate_losers(self):
        """season -> the Plate loser (only decided seasons)."""
        return {y: self.season(y).plate_loser() for y in self.years if self.season(y).plate_loser()}

    def plate_as_of(self, year=None, week=None):
        """Who holds the Plate as of a season/week: last season's loser until this season's regular season is
        final, then this season's."""
        year = year or self.latest_year()
        since, _ = self.plate_rules()
        sv = self.season(year)
        if sv.reg_final(week) and sv.plate_loser():
            holder, hs, decided = sv.plate_loser(), year, True
        else:
            prev = [y for y in self.years if y < year]
            hs = prev[-1] if prev else None
            holder = self.season(hs).plate_loser() if hs else None
            decided = False
            if holder is None:
                hs = None
        pl = self.lore.get("plate") or {}
        active = year >= since
        if not active:
            holder, hs, decided = None, None, False
        return {"name": self.plate_name(), "active": active, "holder": holder, "holder_season": hs, "decided": decided,
                "since": since, "text": pl.get("text") or PLATE_TEXT}

    # ---- this season's purse (money only ever appears for the current season)
    def purse(self, year=None):
        """{season, buy_in, teams, pot, payouts, results} for the current (latest) season when its money is
        in the lore file; None for any other season. results fill in once the season is finished."""
        cur = self.latest_year()
        if year is not None and int(year) != cur:
            return None
        m = ((self.lore.get("money") or {}).get("seasons") or {}).get(str(cur))
        if not isinstance(m, dict):
            return None
        sv = self.season(cur)
        teams = len(sv.pids)
        buy = m.get("buy_in")
        pays = [x for x in (m.get("payouts") or []) if isinstance(x, (int, float)) and not isinstance(x, bool)]
        results = None
        if sv.finished:
            by_rank = {r: p for p, r in sv.yahoo_rank.items() if r}
            results = [{"place": i + 1, "pid": by_rank.get(i + 1), "amount": a} for i, a in enumerate(pays)]
        return {"season": cur, "buy_in": buy, "teams": teams,
                "pot": round(buy * teams, 2) if isinstance(buy, (int, float)) and not isinstance(buy, bool) else None,
                "payouts": pays, "results": results}

    def default_spots(self, year):
        """Playoff size when the settings are unknown: what the bracket showed, else the nearest season's."""
        for y in sorted(self.years, key=lambda y: (abs(y - year), -y)):
            info = self.season_info[y]
            if info.get("playoff_spots"):
                return info["playoff_spots"]
        return 4

    def prior_scoring(self, year):
        """(mean, sum of squares, degrees of freedom) of regular-season scores in seasons before `year`."""
        key = ("prior", year)
        if key not in self._cache:
            by = defaultdict(list)
            for g in self.games:
                if g["season"] < year and g["type"] == "regular":
                    by[(g["season"], g["a"])].append(g["ap"])
                    by[(g["season"], g["b"])].append(g["bp"])
            allv = [v for vs in by.values() for v in vs]
            ss, df = 0.0, 0
            for vs in by.values():
                if len(vs) > 1:
                    m = sum(vs) / len(vs)
                    ss += sum((v - m) ** 2 for v in vs)
                    df += len(vs) - 1
            self._cache[key] = ((sum(allv) / len(allv)) if allv else None, ss, df)
        return self._cache[key]

    def week_avg(self, season, week):
        key = ("wavg", season, week)
        if key not in self._cache:
            sv = self.season(season)
            vals = list(sv.score.get(week, {}).values())
            self._cache[key] = sum(vals) / len(vals) if vals else None
        return self._cache[key]

    # ---- rosters (R)
    def lineups(self, season, week):
        """pid -> yff_rosters.analyze() for every team that played that week, or None unless every one
        of those teams' rosters is saved."""
        sv = self.season(season)
        key = (season, week, self.rosters.version)
        if key in self._lineups:
            return self._lineups[key]
        playing = list(sv.score.get(week, {}))
        wk = self.rosters.week(sv.league_key, week) if playing else {}
        out = None
        if playing and all(sv.team_key.get(p) in wk for p in playing):
            info = self.season_info[season]
            slots = yff_rosters.starting_slots(info.get("roster_positions"), wk)
            out = {p: yff_rosters.analyze(wk[sv.team_key[p]], slots) for p in playing}
        self._lineups[key] = out
        return out

    def roster_extra(self, season, field):
        return self.rosters.extra(self.season(season).league_key, field)

    def has_rosters(self, season, week):
        return self.lineups(season, week) is not None

    # ---- Elo and the Belt
    def elo(self):
        if "elo" in self._cache:
            return self._cache["elo"]
        ratings, series, pre, log = {}, defaultdict(list), {}, []
        after_week = {}
        prev_season = None
        for g in self.games:
            if g["season"] != prev_season:
                if prev_season is not None:
                    for p in ratings:
                        ratings[p] = ELO_START + (1 - ELO_REGRESS) * (ratings[p] - ELO_START)
                prev_season = g["season"]
            a, b = g["a"], g["b"]
            ra, rb = ratings.get(a, ELO_START), ratings.get(b, ELO_START)
            ea = 1 / (1 + 10 ** ((rb - ra) / 400))
            sa = 1.0 if g["ap"] > g["bp"] else 0.0 if g["ap"] < g["bp"] else 0.5
            na, nb = ra + ELO_K * (sa - ea), rb + ELO_K * ((1 - sa) - (1 - ea))
            ratings[a], ratings[b] = na, nb
            pre[(g["season"], g["week"], a)] = (ra, ea)
            pre[(g["season"], g["week"], b)] = (rb, 1 - ea)
            log.append((g, ra, rb, na, nb))
            series[a].append({"season": g["season"], "week": g["week"], "elo": r2(na)})
            series[b].append({"season": g["season"], "week": g["week"], "elo": r2(nb)})
            after_week[(g["season"], g["week"])] = dict(ratings)
        out = {"ratings": ratings, "series": dict(series), "pre": pre, "log": log, "after_week": after_week}
        self._cache["elo"] = out
        return out

    def elo_as_of(self, season, week):
        aw = self.elo()["after_week"]
        keys = [k for k in aw if k <= (season, week)]
        return aw[max(keys)] if keys else {}

    # ---- the Belt: the reigning champion's
    def belt_history(self):
        """Every decided title, oldest first: {season, pid, team, from, record, seed, week}. The champion of season S
        holds the Belt from the week the title is decided until the next champion is decided."""
        if "belt" in self._cache:
            return self._cache["belt"]
        out, prev, prev_co = [], None, None
        for y in self.years:
            sv = self.season(y)
            ch = sv.champion()
            if not ch:
                continue
            st = sv.standings(sv.reg_weeks) if sv.reg_weeks else {}
            co = self.co_champion(y)
            out.append({"season": y, "pid": ch, "co_pid": co, "team": sv.team.get(ch), "from": prev, "from_co": prev_co,
                        "record": dict(st[ch]["record"]) if ch in st else None, "seed": sv.seeds_final().get(ch),
                        "week": sv.title_week()})
            prev, prev_co = ch, co
        self._cache["belt"] = out
        return out

    def belt_as_of(self, year=None, week=None):
        """{holder, holder_season, decided}: last season's champion until this season's title is decided (as of
        the end of `week`, or now), then this season's."""
        year = int(year or self.latest_year())
        hist = {h["season"]: h for h in self.belt_history()}
        h = hist.get(year)
        if h and (week is None or (h["week"] is not None and week >= h["week"])):
            return {"holder": h["pid"], "co_holder": h["co_pid"], "holder_season": year, "decided": True}
        prev = [y for y in hist if y < year]
        if prev:
            hp = hist[max(prev)]
            return {"holder": hp["pid"], "co_holder": hp["co_pid"], "holder_season": max(prev), "decided": False}
        return {"holder": None, "co_holder": None, "holder_season": None, "decided": False}

    # ---- head to head
    def h2h(self, a, b, through=None):
        """Series between a and b: record from a's side, games list (oldest first)."""
        gs = [g for g in self.games if {g["a"], g["b"]} == {a, b} and (through is None or (g["season"], g["week"]) <= through)]
        r = rec0()
        seq = []
        pf = pa = 0.0
        for g in gs:
            me, _, op, _, _ = side(g, a)
            add_result(r, me, op)
            seq.append(res(me, op))
            pf += me
            pa += op
        return {"record": r, "games": gs, "streak": streak_of(seq), "pf": pf, "pa": pa, "seq": seq}

    def career_games(self, pid, through=None):
        return [g for g in self.games if pid in (g["a"], g["b"]) and (through is None or (g["season"], g["week"]) <= through)]

    def career_record(self, pid, through=None, types=("regular", "playoffs", "consolation")):
        r = rec0()
        for g in self.career_games(pid, through):
            if g["type"] in types:
                me, _, op, _, _ = side(g, pid)
                add_result(r, me, op)
        return r

    # ---- trophies
    def season_awards(self, year):
        """Champion, runner-up, regular-season champ, scoring title, the Plate (field "sacko"), toilet bowl."""
        sv = self.season(year)
        ranks = {p: r for p, r in sv.yahoo_rank.items() if r}
        st = sv.standings(sv.reg_weeks)
        by_rank = {r: p for p, r in ranks.items()}
        reg = sorted(sv.pids, key=lambda p: (-win_pct(st[p]["record"]), -st[p]["pf"], p))
        out = {"season": year, "pid": by_rank.get(1), "team": sv.team.get(by_rank.get(1)) if by_rank.get(1) else None,
               "runner_up": by_rank.get(2),
               "reg_season_champ": reg[0] if reg and st[reg[0]]["games"] else None,
               "scoring_title": max(sv.pids, key=lambda p: (st[p]["pf"], p)) if sv.pids and any(st[p]["games"] for p in sv.pids) else None,
               "sacko": sv.plate_loser(),
               "toilet_bowl": sv.toilet_bowl(),
               "co_champion": self.co_champion(year)}
        return out

    def champions(self):
        return [self.season_awards(y) for y in self.years if self.season_info[y]["finished"]]

    def co_champion(self, year):
        """The second champion of a split title (lore co_champions), or None. Only for a finished season, a manager
        who had a team that season and isn't already its champion."""
        pid = ((self.lore.get("co_champions") or {}).get(str(year)))
        al = yff.load_config().get("person_aliases") or {}
        for _ in range(10):  # the manager may have been merged into someone since ("Same person as")
            if al.get(pid) in (None, pid):
                break
            pid = al[pid]
        if not pid or int(year) not in self.season_info:
            return None
        sv = self.season(int(year))
        champ = next((p for p, r in sv.yahoo_rank.items() if r == 1), None)
        if not sv.finished or pid not in sv.pids or pid == champ:
            return None
        return pid

    def title_holders(self, year):
        """Every champion of a season: [champion] or [champion, co-champion] for a split title."""
        ch = self.season(year).champion()
        co = self.co_champion(year) if ch else None
        return [p for p in (ch, co) if p]

    # ---- per manager season rows
    def season_rows(self, pid):
        rows = []
        for y in self.years:
            sv = self.season(y)
            if pid not in sv.pids:
                continue
            st = sv.standings()[pid]
            lt = sv.luck_table()[pid]
            ap = lt["allplay"]
            n = ap["w"] + ap["l"] + ap["t"]
            rows.append({"season": y, "team": sv.team.get(pid), "record": dict(st["record"]), "pf": r2(st["pf"]),
                         "pa": r2(st["pa"]), "allplay_pct": r3((ap["w"] + ap["t"] / 2) / n) if n else None,
                         "luck": r2(lt["luck"]), "finish": sv.yahoo_rank.get(pid),
                         "playoffs": sv.playoff_result(pid), "seed": sv.seeds_final().get(pid) if sv.finished else None,
                         "teams": len(sv.pids), "finished": sv.finished, "xw": r2(lt["xw"]),
                         "stolen": lt["stolen"], "gifted": lt["gifted"], "opp_luck": lt["opp_luck"]})
        return rows

    def manager_summary(self, pid):
        key = ("msum", pid)
        if key in self._cache:
            return self._cache[key]
        rows = self.season_rows(pid)
        rec = self.career_record(pid)
        games = self.career_games(pid)
        pf = sum(side(g, pid)[0] for g in games)
        titles = sum(1 for r in rows if r["finished"] and (r["finish"] == 1 or self.co_champion(r["season"]) == pid))
        playoffs = sum(1 for y in self.years if pid in self.season(y).playoff_teams_actual())
        fins = [r["finish"] for r in rows if r["finished"] and r["finish"]]
        ap = rec0()
        for y in self.years:
            sv = self.season(y)
            if pid in sv.pids:
                a = sv.luck_table()[pid]["allplay"]
                for k in ap:
                    ap[k] += a[k]
        n = ap["w"] + ap["l"] + ap["t"]
        out = {"record": rec, "win_pct": r3(win_pct(rec)), "titles": titles, "playoffs": playoffs,
               "pf_per_game": r2(pf / len(games)) if games else None,
               "luck": r2(sum(r["luck"] or 0 for r in rows)), "best_finish": min(fins) if fins else None,
               "stolen": sum(r["stolen"] for r in rows), "gifted": sum(r["gifted"] for r in rows),
               "opp_luck": sum(r["opp_luck"] for r in rows),
               "allplay_pct": r3((ap["w"] + ap["t"] / 2) / n) if n else None, "rows": rows,
               "reg_record": self.career_record(pid, types=("regular",)),
               "playoff_record": self.career_record(pid, types=("playoffs",)), "pf": r2(pf), "games": len(games)}
        self._cache[key] = out
        return out


# --------------------------------------------------------------------------- formatting helpers

def fmt_score(x):
    """A real game score for prose: 2 decimals, half-up."""
    return num(x, 2)


def pct(x):
    return half_pct(x)


def pair_text(a, b):
    """(winner text, loser text, margin text, decimals) as shown everywhere."""
    d = pair_dec(a, b)
    return num(a, d), num(b, d), num(dgap(a, b, d), d), d


def words(text):
    return len(str(text).split())


# --------------------------------------------------------------------------- power blurbs

# --------------------------------------------------------------------------- phrase variety

_NUMBER = re.compile(r"[+\u2212-]?\$?\d[\d,]*(?:\.\d+)?%?")


def split_sentences(text):
    text = re.sub(r"\b(No|vs)\. ", r"\1 ", str(text or ""))
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+", text) if x.strip()]


def mask(sentence, names=()):
    """A sentence with names and numbers blanked out, to compare phrasings: two sentences that mask the same
    are the same template."""
    s = sentence
    for n in names:
        if n:
            s = s.replace(n, "@")
    s = _NUMBER.sub("#", s)
    s = re.sub(r"#(?:st|nd|rd|th)\b", "#th", s)
    s = re.sub(r"\b(#[\w-]*\s+\w+?)s\b", r"\1", s)       # "1 team" / "2 teams"
    s = re.sub(r"\b[Aa]n?\b", "a", s)
    return re.sub(r"\s+", " ", s).strip().lower()


class Phrasebook:
    """Remembers every sentence written for one recap (masked), so no phrasing is used twice."""

    def __init__(self, names=()):
        self.names = sorted({n for n in names if n}, key=len, reverse=True)
        self.used = set()

    def fresh(self, text):
        return all(mask(x, self.names) not in self.used for x in split_sentences(text))

    def claim(self, text):
        if not text or not self.fresh(text):
            return False
        for x in split_sentences(text):
            self.used.add(mask(x, self.names))
        return True


# --------------------------------------------------------------------------- power blurbs

BLURB_UP = ["Up {d} spots; a {l3}% win rate against every team over the last 3 weeks says this climb is real.",
            "Climbs {d} spots on the back of a {l3}% win rate against every team in the last 3 weeks.",
            "A {d}-spot jump. {ppg} points a game will do that.",
            "Rises {d} places after a {l3}% win rate against every team over 3 weeks.",
            "Up {d} to No. {rank}, riding {ppg} points a game.",
            "Moves up {d} spots; the last 3 weeks produced a {l3}% win rate against every team.",
            "Gains {d} spots and looks like a different team lately."]
BLURB_DOWN = ["Slides {d} spots as the win rate against every team cooled to {l3}% over the last 3 weeks.",
              "Down {d} spots. The last 3 weeks produced a {l3}% win rate against every team.",
              "A {d}-spot drop; {ppg} points a game is starting to look like the ceiling.",
              "Falls {d} places to No. {rank} after a {l3}% win rate against every team over 3 weeks.",
              "Drops {d} spots; the recent form ({l3}% win rate against every team) is the worry.",
              "Loses {d} spots. {ppg} points a game hasn't been enough lately.",
              "Down {d} to No. {rank}, and the last 3 weeks explain why."]
BLURB_TOP = ["The class of the league: {ap}% win rate against every team and {ppg} points a game.",
             "No. 1 with a bullet. {rec} and a {ap}% win rate against every team.",
             "Top spot, earned: {ppg} points a game, {ap}% win rate against every team.",
             "Still the team to beat: {rec}, {ap}% win rate against every team."]
BLURB_BOTTOM = ["{ppg} points a game ranks last; the {ap}% win rate against every team agrees.",
                "Bottom of the board at {rec}. A {ap}% win rate against every team offers no defense.",
                "Last in the poll. {ppg} points a game has to climb, fast.",
                "No. {rank} of {n}: {rec} with a {ap}% win rate against every team."]
BLURB_UNLUCKY = ["The record says {rec}; a {ap}% win rate against every team says this team deserves better.",
                 "{rec} undersells it. Against every team, it wins {ap}% of the time.",
                 "Better than {rec} suggests: {ap}% win rate against every team.",
                 "A team that would win {ap}% against every team, stuck at {rec}."]
BLURB_LUCKY = ["{rec} with only a {ap}% win rate against every team. Living right, for now.",
               "A {rec} record built on a {ap}% win rate against every team. The schedule has been kind.",
               "{rec}, but a {ap}% win rate against every team says the bill is coming.",
               "Outrunning a {ap}% win rate against every team at {rec}."]
BLURB_HOT = ["Won {k} straight; the {ap}% win rate against every team backs it up.", "{k} wins in a row at {ppg} points a game.",
             "Riding a {k}-game win streak into next week.", "Hot: {k} straight wins and a {l3}% win rate against every team lately."]
BLURB_COLD = ["Lost {k} straight. {ppg} points a game needs another gear.", "{k} losses in a row; the win rate against every team sits at {ap}%.",
              "A {k}-game skid, and a {ap}% win rate against every team explains it.", "Cold: {k} straight losses at {ppg} points a game."]
BLURB_STEADY = ["{rec}, {ap}% win rate against every team, {ppg} points a game. Steady at No. {rank}.",
                "Holds at No. {rank} on a {ap}% win rate against every team and {ppg} points a game.",
                "Unchanged at No. {rank}; {ppg} points a game keeps it there.",
                "Stays put at No. {rank} with a {ap}% win rate against every team.",
                "No movement at No. {rank}: {rec}, {ppg} points a game.",
                "Parked at No. {rank} for another week."]
BLURB_ANY = ["Sits No. {rank} on a {ap}% win rate against every team and {ppg} points a game.",
             "{ppg} points a game and a {ap}% win rate against every team put this team at No. {rank}.",
             "{rec} with a {ap}% win rate against every team; No. {rank} this week.",
             "No. {rank}: {ppg} points a game, {l3}% win rate against every team over the last 3 weeks.",
             "A team that would win {ap}% against every team,, No. {rank} in the poll.",
             "{rec} and No. {rank}, scoring {ppg} a game.",
             "In the No. {rank} spot with a {l3}% win rate against every team lately.",
             "{ppg} points a game earns the No. {rank} spot.",
             "No. {rank}, winning {ap}% against every team.",
             "Checks in at No. {rank} with {ppg} points a game.",
             "No. {rank} on the strength of a {ap}% win rate against every team.",
             "Scoring {ppg} a game, good for No. {rank}."]


def power_blurb_options(lg, year, week, pid, row, streak=None, tone="plain"):
    """Candidate blurbs (20 words or fewer) in order of preference, each with the numbers it uses."""
    rng = random.Random(f"power-{year}-{week}-{pid}")
    rank, prev = row["rank"], row.get("prev_rank")
    ap, l3 = pct(row["allplay_pct"]), pct(row["last3_pct"])
    ppg = num(row["ppg"])
    rec = row["record"]
    n = len(lg.season(year).pids)
    kw = {"rank": rank, "ap": ap, "l3": l3, "ppg": ppg, "rec": rec_str(rec), "n": n}
    nums = [rank, ap, l3, float(q(row["ppg"])), rec["w"], rec["l"], rec["t"], 3, n]
    groups = []
    G = yff_brutal.blurbs() if tone == "brutal" else yff_harsh.BLURB_ROAST if tone == "roast" else yff_trash.BLURB_ROAST if tone == "friendly" else {
        "up": BLURB_UP, "down": BLURB_DOWN, "top": BLURB_TOP, "bottom": BLURB_BOTTOM, "unlucky": BLURB_UNLUCKY,
        "lucky": BLURB_LUCKY, "hot": BLURB_HOT, "cold": BLURB_COLD, "steady": BLURB_STEADY, "any": BLURB_ANY}
    if prev and prev - rank >= 2:
        kw["d"] = prev - rank
        groups.append(G["up"])
    if prev and rank - prev >= 2:
        kw["d"] = rank - prev
        groups.append(G["down"])
    if prev:
        nums += [prev, abs(prev - rank)]
    if rank == 1:
        groups.append(G["top"])
    if rank == n:
        groups.append(G["bottom"])
    if win_pct(rec) + 0.15 < row["allplay_pct"]:
        groups.append(G["unlucky"])
    elif win_pct(rec) > row["allplay_pct"] + 0.15:
        groups.append(G["lucky"])
    if streak and streak[0] in "WL" and int(streak[1:]) >= 3:
        kw["k"] = int(streak[1:])
        nums.append(kw["k"])
        groups.append(G["hot"] if streak[0] == "W" else G["cold"])
    if prev == rank:
        groups.append(G["steady"])
    groups.append(G["any"])
    if tone == "brutal":  # the harsh ones back the brutal ones up
        groups.append(yff_harsh.BLURB_ROAST["any"])
    if tone in ("brutal", "roast", "friendly"):  # the plain ones back the trash talk up, so a week never runs dry
        groups.append(BLURB_ANY)
    out = []
    for grp in groups:
        opts = list(grp)
        rng.shuffle(opts)
        for o in opts:
            try:
                t = o.format(**kw)
            except KeyError:
                continue
            if words(t) <= 20:
                out.append((re.sub(r"\b([Aa]) (?=8|1[18](?:[.\-%]|\b))", lambda m: m.group(1) + "n ", t), nums))
    return out or [(f"No. {rank}.", nums)]


def power_blurbs(lg, year, week, book=None, tone="plain"):
    """pid -> (blurb, numbers) for every team in a week, no phrasing used twice (a Phrasebook may be shared
    with the rest of a recap)."""
    key = ("blurbs", year, week, tone)
    if book is None and key in lg._cache:
        return lg._cache[key]
    sv = lg.season(year)
    rows = sv.power().get(week, {})
    own = book is None
    book = book or Phrasebook()
    out = {}
    for pid, row in sorted(rows.items(), key=lambda kv: kv[1]["rank"]):
        opts = power_blurb_options(lg, year, week, pid, row, streak_of(sv.results_seq(pid, week)), tone)
        pick = next((o for o in opts if book.claim(o[0])), None)
        out[pid] = pick or opts[-1]
    if own:
        lg._cache[key] = out
    return out


def power_blurb(lg, year, week, pid, row, streak=None):
    """One team's blurb for a week (unique within that week's set)."""
    return power_blurbs(lg, year, week).get(pid) or power_blurb_options(lg, year, week, pid, row, streak)[0]


# --------------------------------------------------------------------------- insights (/api/insights)

def insights(lg, year, week=None):
    """One season's analytics, as of its latest week or (with week) as of the end of that week."""
    sv = lg.season(year)
    latest = max(sv.final_weeks) if sv.final_weeks else None
    if week is not None and latest is not None and week >= latest:
        week = None
    as_of, odds = sv.odds_now()
    ob = sv.odds_by_week()
    if week is not None:
        ws = [w for w in ob if w <= week]
        as_of, odds = (max(ws), ob[max(ws)]) if ws else (0, None)
    lt = sv.luck_table(week)
    st = sv.standings(week)
    pw_all = sv.power()
    last_w = latest if week is None else max([w for w in sv.final_weeks if w <= week], default=None)
    pw = pw_all.get(last_w, {}) if last_w else {}
    reg_ws = sorted(ob)
    if sv.finished and week is None:
        prev_w = reg_ws[-2] if len(reg_ws) > 1 else None
    else:
        prev_w = max([w for w in reg_ws if w < (as_of or 0)], default=None)
    prev = ob.get(prev_w) if prev_w else None
    plate = lg.plate_as_of(year, last_w if week is not None else None)
    elo = lg.elo_as_of(year, last_w) if last_w else {}
    max_week = max([sv.info.get("end_week") or 0, max(sv.final_weeks or [0]),
                    max([g["week"] for g in sv.upcoming] or [0])])
    seeds = sv.seeds_final() if (sv.finished or sv.weeks_played >= sv.reg_weeks) and week is None else \
        {p: i + 1 for i, p in enumerate(sv.seed_order(week))}
    # rank = the regular-season standing as of that week (wins + ties/2, then points for), finished seasons too
    standing = {p: i + 1 for i, p in enumerate(sv.seed_order(None if week is None else min(sv.reg_weeks, last_w or 0)))}
    teams = []
    for pid in sv.pids:
        s, l = st[pid], lt[pid]
        seq = sv.results_seq(pid, week)
        p = pw.get(pid)
        o = (odds or {}).get(pid)
        blurb = power_blurb(lg, year, last_w, pid, p, streak_of(seq))[0] if p else None
        rank = standing.get(pid)
        person = lg.people.get(pid, {})
        teams.append({
            "pid": pid, "team": sv.team.get(pid), "logo": person.get("logo", ""), "name": lg.name(pid),
            "color": person.get("color"), "initials": person.get("initials"),
            "rank": rank, "seed": seeds.get(pid), "final_rank": sv.yahoo_rank.get(pid) if sv.finished else None,
            "record": dict(s["record"]), "pf": r2(s["pf"]), "pa": r2(s["pa"]),
            "allplay": dict(l["allplay"]), "xw": r2(l["xw"]), "luck": r2(l["luck"]),
            "stolen": l["stolen"], "gifted": l["gifted"], "opp_luck": l["opp_luck"],
            "lucky_wins": l["lucky"], "unlucky_losses": l["unlucky"],
            "streak": streak_of(seq), "last5": seq[-5:],
            "pf_by_week": [r2(sv.score.get(w, {}).get(pid)) if week is None or w <= week else None for w in range(1, max_week + 1)],
            "power": {"rank": p["rank"], "prev_rank": p["prev_rank"], "score": r3(p["score"]), "tier": p["tier"],
                      "blurb": blurb} if p else None,
            "odds": {"playoff": r3(o["playoff"]), "bye": r3(o["bye"]), "title": r3(o["title"]), "last": r3(o["last"]),
                     "prev_playoff": r3(prev[pid]["playoff"]) if prev and pid in prev else None,
                     "clinched": o["clinched"], "eliminated": o["eliminated"],
                     "title_clinched": o.get("title_clinched", False), "title_out": o.get("title_out", False),
                     "bye_clinched": o.get("bye_clinched", False), "bye_out": o.get("bye_out", False),
                     "plate_clinched": o.get("plate_clinched", False), "plate_safe": o.get("plate_safe", False),
                     "seed_dist": [r3(x) for x in o["seed_dist"]], "text": odds_texts(o)} if o else None,
            "elo": r2(elo.get(pid)) if pid in elo else None,
            "plate_holder": plate["holder"] == pid,
            "playoff_result": sv.playoff_result(pid),
        })
    teams.sort(key=lambda t: (t["rank"] or 99, t["pid"]))
    return {
        "season": year, "finished": sv.finished, "weeks_played": sv.weeks_played,
        "current_week": sv.current_week, "reg_weeks": sv.reg_weeks, "playoff_spots": sv.spots, "byes": sv.byes,
        "playoff_start": sv.playoff_start, "as_of_week": last_w if (sv.finished or week is not None) else as_of,
        "plate": plate, "purse": lg.purse(year), "teams": teams,
        "power_history": [{"week": w, "ranks": {p: r["rank"] for p, r in rows.items()}} for w, rows in sorted(pw_all.items())],
        "odds_history": [{"week": w, "playoff": {p: r3(v["playoff"]) for p, v in o.items()},
                          "title": {p: r3(v["title"]) for p, v in o.items()}} for w, o in sorted(ob.items())],
        "median_by_week": {str(w): r2(sv.median(w)) for w in sv.final_weeks},
        "belt": lg.belt_as_of(year, last_w if week is not None else None),
        "how": {k: HOW[k] for k in ("power", "odds", "xw", "luck", "opp_luck", "elo", "belt", "plate")},
    }


# --------------------------------------------------------------------------- weekly awards (data only)

AWARDS = {  # id: (name, kind, data)
    "top_dog": ("Top Dog", "good", "M"),
    "sacko_week": ("Plate Material", "shame", "M"),  # id kept from the contract; the league calls it the Plate
    "blowout": ("Blowout of the Week", "good", "M"),
    "nail_biter": ("Nail-Biter", "good", "M"),
    "deserved_better": ("Deserved Better", "good", "M"),
    "got_away": ("Got Away With It", "shame", "M"),
    "self_inflicted": ("Self-Inflicted Wound", "shame", "R"),
    "benchwarmer": ("Benchwarmer of the Week", "shame", "R"),
    "upset": ("Upset of the Week", "good", "M"),
    "highest_in_loss": ("Highest in a Loss", "good", "M"),
    "lowest_in_win": ("Lowest in a Win", "shame", "M"),
    "double_up": ("Double Up", "good", "M"),
    "beast": ("Beast of the Week", "good", "R"),
    "one_man_show": ("One-Man Show", "good", "R"),
    "bench_outscored": ("Bench Outscored Starters", "shame", "R"),
    "most_efficient": ("Most Efficient Manager", "good", "R"),
    "least_efficient": ("Least Efficient Manager", "shame", "R"),
    "overachiever": ("Overachiever", "good", "P"),
    "underachiever": ("Underachiever", "shame", "P"),
    "waiver_wizard": ("Waiver Wizard", "good", "T+R"),
}


def _award(aid, pid, value, **info):
    """value is the display text (real scores keep 2 decimals; signs for +/-)."""
    name, kind, data = AWARDS[aid]
    return {"id": aid, "name": name, "kind": kind, "pid": pid, "value": value if isinstance(value, str) else num(value, 2),
            "data": info.pop("data", data), "info": info}


def pregame_wp(lg, g, pid):
    """(win probability, source) before the game: Yahoo's when it looks pre-game, else Elo's."""
    wp = g.get("a_wp") if g["a"] == pid else g.get("b_wp")
    if wp is not None and 0 < wp < 1:
        return wp, "yahoo"
    pre = lg.elo()["pre"].get((g["season"], g["week"], pid))
    return (pre[1], "elo") if pre else (None, None)


def first_seen(lg, year, team_key):
    """player key -> first week on this team's roster this season, from saved rosters; None unless
    every week from week 1 up to the latest saved one is there (gaps would fake 'new' players)."""
    sv = lg.season(year)
    key = ("first", year, team_key, lg.rosters.version)
    if key not in lg._cache:
        first, w = {}, 1
        while True:
            wk = lg.rosters.week(sv.league_key, w)
            if team_key not in wk:
                break
            for p in wk[team_key]:
                first.setdefault(p["key"], w)
            w += 1
        lg._cache[key] = (first, w - 1) if w > 1 else (None, 0)
    return lg._cache[key]


def acquisitions(lg, year, week, pid):
    """Players on pid's roster this week who joined it within the last 2 weeks (needs saved rosters for
    every week of the season up to this one). {player key: (first week, how)}; how = add/trade/pickup."""
    sv = lg.season(year)
    tk = sv.team_key.get(pid)
    if not tk or week <= 2:
        return {}
    first, through = first_seen(lg, year, tk)
    if not first or through < week:
        return {}
    how = {}
    for tx in lg.rosters.extra(sv.league_key, "transactions") or []:
        for p in tx.get("players", []):
            if p.get("to") == tk and p.get("action") in ("add", "trade"):
                how[p["key"]] = p["action"]
    return {k: (w, how.get(k, "pickup")) for k, w in first.items() if 1 < w <= week and w >= week - 1}


def week_awards(lg, year, week):
    """Every award earned in a week, as data (pid, value, info). The Weekly adds the words."""
    sv = lg.season(year)
    gs = sv.by_week.get(week, [])
    if not gs:
        return []
    sc = sv.score[week]
    ap = sv.allplay_week(week)
    rank = sv.week_rank(week)
    n = len(sc)
    out = []

    def gdec(p):
        """Decimals for p's game: 2 in a close pair, else 1."""
        g = sv.opp[week][p]
        return pair_dec(g["ap"], g["bp"])

    def shown(p):
        """A team's score as the recap shows it."""
        return num(sc[p], gdec(p))
    top = min(sc, key=lambda p: (-sc[p], p))
    low = min(sc, key=lambda p: (sc[p], p))
    out.append(_award("top_dog", top, shown(top), opp=side(sv.opp[week][top], top)[1], allplay=ap[top]))
    out.append(_award("sacko_week", low, shown(low), opp=side(sv.opp[week][low], low)[1], allplay=ap[low]))
    decided = [g for g in gs if g["ap"] != g["bp"]]
    win = lambda g: g["a"] if g["ap"] > g["bp"] else g["b"]
    lose = lambda g: g["b"] if g["ap"] > g["bp"] else g["a"]
    margin = lambda g: abs(g["ap"] - g["bp"])
    if decided:
        bg = max(decided, key=lambda g: (margin(g), g["a"]))
        out.append(_award("blowout", win(bg), pair_text(sc[win(bg)], sc[lose(bg)])[2], opp=lose(bg), ws=sc[win(bg)], ls=sc[lose(bg)]))
        ng = min(decided, key=lambda g: (margin(g), g["a"]))
        out.append(_award("nail_biter", win(ng), pair_text(sc[win(ng)], sc[lose(ng)])[2], opp=lose(ng), ws=sc[win(ng)], ls=sc[lose(ng)]))
        losers = [lose(g) for g in decided]
        winners = [win(g) for g in decided]
        apv = lambda p: ap[p]["w"] + ap[p]["t"] / 2
        db = max(losers, key=lambda p: (apv(p), sc[p], p))
        out.append(_award("deserved_better", db, shown(db), allplay=ap[db], opp=side(sv.opp[week][db], db)[1]))
        ga = min(winners, key=lambda p: (apv(p), sc[p], p))
        out.append(_award("got_away", ga, shown(ga), allplay=ap[ga], opp=side(sv.opp[week][ga], ga)[1]))
        # situational (M)
        ups = []
        for g in decided:
            wp, src = pregame_wp(lg, g, win(g))
            if wp is not None:
                ups.append((wp, win(g), lose(g), src))
        if ups:
            wp, w_, l_, src = min(ups, key=lambda x: (x[0], x[1]))
            if wp < UPSET_WP:
                out.append(_award("upset", w_, odds_pct(wp)[0], wp=wp, source=src, opp=l_, ws=sc[w_], ls=sc[l_],
                                  data="M+P" if src == "yahoo" else "M"))
        hl = max(losers, key=lambda p: (sc[p], p))
        if rank[hl] <= 3 and n >= 6:
            out.append(_award("highest_in_loss", hl, shown(hl), rank=rank[hl], opp=side(sv.opp[week][hl], hl)[1]))
        lw = min(winners, key=lambda p: (sc[p], p))
        if rank[lw] >= n - 2 and n >= 6:
            out.append(_award("lowest_in_win", lw, shown(lw), rank=rank[lw], opp=side(sv.opp[week][lw], lw)[1]))
        dbl = [(sc[win(g)] / sc[lose(g)], g) for g in decided if sc[lose(g)] > 0 and sc[win(g)] >= 2 * sc[lose(g)]]
        if dbl:
            ratio, g = max(dbl, key=lambda x: (x[0], x[1]["a"]))
            out.append(_award("double_up", win(g), shown(win(g)), ratio=ratio, opp=lose(g), ls=sc[lose(g)]))
    # projections (P)
    proj = {}
    for g in gs:
        if g.get("ap_proj") and g.get("bp_proj"):
            proj[g["a"]], proj[g["b"]] = g["ap_proj"], g["bp_proj"]
    if len(proj) == n and n:
        d = {p: sc[p] - proj[p] for p in proj}
        hi = max(d, key=lambda p: (d[p], p))
        lo = min(d, key=lambda p: (d[p], p))
        dh = max(gdec(hi), pair_dec(sc[hi], proj[hi]))
        if dgap(sc[hi], proj[hi], dh) > 0:
            out.append(_award("overachiever", hi, signed(dgap(sc[hi], proj[hi], dh), dh), proj=proj[hi], score=sc[hi], dec=dh))
        dl = max(gdec(lo), pair_dec(sc[lo], proj[lo]))
        if dgap(sc[lo], proj[lo], dl) < 0:
            out.append(_award("underachiever", lo, signed(dgap(sc[lo], proj[lo], dl), dl), proj=proj[lo], score=sc[lo], dec=dl))
    # rosters (R)
    lu = lg.lineups(year, week)
    if lu:
        cands = []
        for g in decided:
            l_ = lose(g)
            opp_s = sc[win(g)]
            if lu[l_]["optimal"] > opp_s:
                cands.append((lu[l_]["optimal"] - opp_s, l_, opp_s))
        if cands:
            by, l_, opp_s = max(cands, key=lambda x: (x[0], x[1]))
            ds = max(gdec(l_), pair_dec(lu[l_]["optimal"], opp_s))
            out.append(_award("self_inflicted", l_, num(dgap(lu[l_]["optimal"], opp_s, ds), ds), optimal=lu[l_]["optimal"],
                              left=lu[l_]["left_on_bench"], opp=side(sv.opp[week][l_], l_)[1], opp_score=opp_s, score=sc[l_], dec=ds))
        bench = [(p["pts"], pid, p) for pid, a in lu.items() for p in a["bench"]]
        if bench:
            pts_, pid, pl = max(bench, key=lambda x: (x[0], x[1]))
            if pts_ > 0:
                out.append(_award("benchwarmer", pid, pts_, player=pl["name"], pos=pl["pos"]))
        starters = [(p["pts"], pid, p) for pid, a in lu.items() for p in a["starters"]]
        if starters:
            pts_, pid, pl = max(starters, key=lambda x: (x[0], x[1]))
            out.append(_award("beast", pid, pts_, player=pl["name"], pos=pl["pos"]))
        shares = [(a["top"]["pts"] / a["actual"], pid, a["top"]) for pid, a in lu.items() if a["actual"] > 0 and a["top"]]
        if shares:
            sh, pid, pl = max(shares, key=lambda x: (x[0], x[1]))
            if sh >= 0.30:
                out.append(_award("one_man_show", pid, share_pct(sh), share=sh, player=pl["name"], pos=pl["pos"], pts=pl["pts"]))
        bo = [(a["bench_pts"] - a["actual"], pid) for pid, a in lu.items() if a["bench_pts"] > a["actual"]]
        if bo:
            d, pid = max(bo)
            out.append(_award("bench_outscored", pid, num(lu[pid]["bench_pts"], gdec(pid)), starters=lu[pid]["actual"],
                              bench=lu[pid]["bench_pts"], dec=gdec(pid)))
        eff = [(a["efficiency"], sc[pid], pid) for pid, a in lu.items() if a["efficiency"] is not None]
        if eff:
            e, _, pid = max(eff)
            out.append(_award("most_efficient", pid, share_pct(e), eff=e, optimal=lu[pid]["optimal"], score=sc[pid]))
            e, _, pid = min(eff)
            out.append(_award("least_efficient", pid, share_pct(e), eff=e, optimal=lu[pid]["optimal"], score=sc[pid],
                              left=lu[pid]["left_on_bench"]))
        ww = []
        for pid, a in lu.items():
            acq = acquisitions(lg, year, week, pid)
            for p in a["starters"]:
                if p["key"] in acq and p["pts"] >= 10:
                    ww.append((p["pts"], pid, p, acq[p["key"]]))
        if ww:
            pts_, pid, pl, (fw, how) = max(ww, key=lambda x: (x[0], x[1]))
            out.append(_award("waiver_wizard", pid, pts_, player=pl["name"], pos=pl["pos"], since=fw, how=how,
                              data="T+R" if how != "pickup" else "R"))
    return out


def award_tally(lg, year=None, through_week=None):
    """pid -> {"good","shame","by_award"} over one season (through a week) or every season."""
    key = ("tally", year, through_week, lg.rosters.version)
    if key in lg._cache:
        return lg._cache[key]
    out = defaultdict(lambda: {"good": 0, "shame": 0, "by_award": defaultdict(int)})
    for y in ([year] if year else lg.years):
        sv = lg.season(y)
        for w in sv.final_weeks:
            if through_week is not None and w > through_week:
                continue
            for a in _week_awards_cached(lg, y, w):
                t = out[a["pid"]]
                t[a["kind"]] += 1
                t["by_award"][a["id"]] += 1
    res_ = {p: {"good": v["good"], "shame": v["shame"], "by_award": dict(v["by_award"])} for p, v in out.items()}
    lg._cache[key] = res_
    return res_


def _week_awards_cached(lg, year, week):
    key = ("awards", year, week, lg.rosters.version)
    if key not in lg._cache:
        lg._cache[key] = week_awards(lg, year, week)
    return lg._cache[key]


# --------------------------------------------------------------------------- Elo (/api/elo)

def elo_report(lg):
    e = lg.elo()
    latest = lg.latest_year()
    active = set(lg.season(latest).pids) if latest else set()
    cur = sorted(((p, r) for p, r in e["ratings"].items() if p in active), key=lambda x: -x[1])
    peaks = []
    for p, ser in e["series"].items():
        pk = max(ser, key=lambda x: (x["elo"], -x["season"], -x["week"]))
        peaks.append({"pid": p, "elo": pk["elo"], "season": pk["season"], "week": pk["week"]})
    peaks.sort(key=lambda x: -x["elo"])
    ups = []
    for g, ra, rb, na, nb in e["log"]:
        if g["ap"] == g["bp"]:
            continue
        w, l, wr, lr = (g["a"], g["b"], ra, rb) if g["ap"] > g["bp"] else (g["b"], g["a"], rb, ra)
        if lr > wr:
            ups.append({"season": g["season"], "week": g["week"], "winner": w, "loser": l, "elo_gap": r2(lr - wr),
                        "text": f"{lg.name(w)} ({num(wr, 0)}) beat {lg.name(l)} ({num(lr, 0)}) in {g['season']} week {g['week']}, "
                                f"a {num(dgap(lr, wr, 0), 0)}-point Elo gap."})
    ups.sort(key=lambda x: -x["elo_gap"])

    return {
        "series": e["series"],
        "current": [{"pid": p, "elo": r2(r), "rank": i + 1} for i, (p, r) in enumerate(cur)],
        "peaks": peaks, "upsets": ups[:10],
        "how": {"elo": HOW["elo"]},
    }


# --------------------------------------------------------------------------- managers (/api/managers, /api/manager)

def managers_list(lg):
    latest = lg.latest_year()
    active = set(lg.season(latest).pids) if latest else set()
    elo = lg.elo()["ratings"]
    plates = lg.plate_losers()
    out = []
    for p in lg.h["people"]:
        pid = p["id"]
        s = lg.manager_summary(pid)
        out.append({"pid": pid, "name": lg.name(pid), "color": p.get("color"), "initials": lg.people[pid].get("initials"),
                    "logo": p.get("logo", ""), "since": p.get("since"), "seasons": p.get("seasons"),
                    "record": s["record"], "win_pct": s["win_pct"], "titles": s["titles"], "playoffs": s["playoffs"],
                    "pf_per_game": s["pf_per_game"], "luck": s["luck"], "best_finish": s["best_finish"],
                    "opp_luck": s["opp_luck"], "stolen": s["stolen"], "gifted": s["gifted"],
                    "last_team": p.get("latest_team"), "active": pid in active, "elo": r2(elo.get(pid)),
                    "plates": sum(1 for x in plates.values() if x == pid)})
    out.sort(key=lambda m: (not m["active"], -(m["titles"] or 0), -(m["win_pct"] or 0)))
    return out


def _rivals(lg, pid):
    opps = defaultdict(lambda: {"record": rec0(), "pf": 0.0, "pa": 0.0, "seq": [], "last": None, "po": rec0()})
    for g in lg.career_games(pid):
        me, opp, op, _, _ = side(g, pid)
        o = opps[opp]
        add_result(o["record"], me, op)
        o["pf"] += me
        o["pa"] += op
        o["seq"].append(res(me, op))
        o["last"] = {"season": g["season"], "week": g["week"]}
        if g["type"] == "playoffs":
            add_result(o["po"], me, op)
    rows = []
    for opp, o in opps.items():
        n = sum(o["record"].values())
        rows.append({"pid": opp, "record": dict(o["record"]), "pf": r2(o["pf"]), "pa": r2(o["pa"]),
                     "streak": streak_of(o["seq"]), "last": o["last"], "meetings": n,
                     "win_pct": r3(win_pct(o["record"])), "playoff_record": dict(o["po"])})
    rows.sort(key=lambda r: (-r["meetings"], r["pid"]))
    elig = [r for r in rows if r["meetings"] >= 5]
    me = lg.name(pid)

    def text(r, kind):
        o = lg.name(r["pid"])
        rs = rec_str(r["record"])
        if kind == "nemesis":
            return f"{me} is {rs} against {o} over {r['meetings']} meetings, the worst mark against anyone."
        if kind == "victim":
            return f"{me} is {rs} against {o} over {r['meetings']} meetings, the best mark against anyone."
        return f"{me} is {rs} against {o} over {r['meetings']} meetings, the closest series among frequent opponents."
    riv = {"nemesis": None, "victim": None, "rival": None}
    if elig:
        nem = min(elig, key=lambda r: (r["win_pct"], -r["meetings"], r["pf"] - r["pa"]))
        vic = max(elig, key=lambda r: (r["win_pct"], r["meetings"], r["pf"] - r["pa"]))
        most = max(r["meetings"] for r in rows)
        rest = [r for r in elig if r["pid"] not in (nem["pid"], vic["pid"])] or elig
        pool = [r for r in rest if r["meetings"] >= max(5, 0.6 * most)] or rest  # a rival is someone you play a lot
        rv = min(pool, key=lambda r: (abs(r["record"]["w"] - r["record"]["l"]) / r["meetings"], -r["meetings"], abs(r["pf"] - r["pa"])))
        riv = {k: {"pid": r["pid"], "record": r["record"], "text": text(r, k), "meetings": r["meetings"]}
               for k, r in (("nemesis", nem), ("victim", vic), ("rival", rv))}
    return riv, rows


def _signature_games(lg, pid):
    games = lg.career_games(pid)
    cands = []
    for g in games:
        me, opp, op, _, _ = side(g, pid)
        sv = lg.season(g["season"])
        if g["type"] == "playoffs" and me > op and sv.round_label(g) == "Final":
            a_, b_, _, _ = pair_text(me, op)
            cands.append((100, g, f"Won the {g['season']} title game {a_}-{b_} over {lg.name(opp)}."))
    if games:
        hi = max(games, key=lambda g: side(g, pid)[0])
        me, opp, op, _, _ = side(hi, pid)
        cands.append((90, hi, f"Career-high {fmt_score(me)} points against {lg.name(opp)} in {hi['season']} week {hi['week']}."))
        wins = [g for g in games if side(g, pid)[0] > side(g, pid)[2]]
        if wins:
            bw = max(wins, key=lambda g: side(g, pid)[0] - side(g, pid)[2])
            me, opp, op, _, _ = side(bw, pid)
            cands.append((80, bw, f"Beat {lg.name(opp)} by {pair_text(me, op)[2]}, a career-best margin."))
            pre = lg.elo()["pre"]
            ups = [(pre[(g["season"], g["week"], pid)][1], g) for g in wins if (g["season"], g["week"], pid) in pre]
            if ups:
                e, ug = min(ups, key=lambda x: x[0])
                if e < 0.4:
                    me, opp, op, _, _ = side(ug, pid)
                    a_, b_, _, _ = pair_text(me, op)
                    cands.append((70, ug, f"Beat {lg.name(opp)} {a_}-{b_} with a {odds_pct(e)[0]} Elo win expectancy."))
            po = [g for g in wins if g["type"] == "playoffs"]
            if po:
                cg = min(po, key=lambda g: side(g, pid)[0] - side(g, pid)[2])
                me, opp, op, _, _ = side(cg, pid)
                cands.append((60, cg, f"Survived {lg.name(opp)} by {pair_text(me, op)[2]} in the {cg['season']} playoffs."))
    out, seen = [], set()
    for w, g, text in sorted(cands, key=lambda x: (-x[0], -x[1]["season"])):
        k = (g["season"], g["week"])
        if k in seen:
            continue
        seen.add(k)
        out.append({"season": g["season"], "week": g["week"], "text": text, "a": g["a"], "b": g["b"],
                    "ap": r2(g["ap"]), "bp": r2(g["bp"]), "type": g["type"]})
    return out[:5]


def _tier(n, bronze, silver, gold):
    return "gold" if n >= gold else "silver" if n >= silver else "bronze" if n >= bronze else None


def plate_escapes(lg, pid):
    """Seasons where pid was last going into the final regular-season week and escaped the Plate."""
    out = []
    for y in lg.years:
        sv = lg.season(y)
        if pid not in sv.pids or not sv.reg_final() or y < lg.plate_rules()[0]:
            continue
        before = [w for w in sv.reg_final_weeks if w < sv.reg_weeks]
        if before and sv.seed_order(before[-1])[-1] == pid and sv.plate_loser() != pid:
            out.append(y)
    return out


def _badges(lg, pid, summary, trophies, plates=()):
    games = lg.career_games(pid)
    out = []

    def add(bid, name, tier, text):
        if tier:
            out.append({"id": bid, "name": name, "tier": tier, "text": text})
    n150 = sum(1 for g in games if side(g, pid)[0] >= 150)
    add("century_club", "Century Club", _tier(n150, 1, 3, 6), f"{n150} games of 150 or more points.")
    hb = sum(1 for g in games if 0 < side(g, pid)[2] - side(g, pid)[0] < 1)
    add("heartbreaker", "Heartbreaker", _tier(hb, 1, 2, 4), f"Lost by less than a point {hb} time{'s' if hb != 1 else ''}.")
    perfect = 0
    for g in games:
        sv = lg.season(g["season"])
        a = sv.allplay_week(g["week"]).get(pid)
        if a and a["l"] == 0 and a["t"] == 0 and a["w"] > 0:
            perfect += 1
    add("perfect_week", "Perfect Week", _tier(perfect, 1, 5, 10), f"Had the top score of the week {perfect} time{'s' if perfect != 1 else ''}.")
    comebacks, title_comebacks = 0, 0
    for y in lg.years:
        sv = lg.season(y)
        if pid not in sv.pids or not sv.finished:
            continue
        seq = sv.results_seq(pid, types=("regular",))
        if seq[:3] == ["L", "L", "L"] and pid in sv.playoff_teams_actual():
            comebacks += 1
            if pid in lg.title_holders(y):
                title_comebacks += 1
    if comebacks:
        add("comeback_kid", "Comeback Kid", "gold" if title_comebacks else _tier(comebacks, 1, 2, 3),
            f"Started 0-3 and made the playoffs {comebacks} time{'s' if comebacks != 1 else ''}"
            + (", and won the title" if title_comebacks else "") + ".")
    if lg.people[pid].get("seasons") == len(lg.years) and len(lg.years) >= 3:
        add("iron_man", "Iron Man", "gold", f"Played all {len(lg.years)} seasons.")
    champs = sorted(t["season"] for t in trophies if t["name"] in ("Champion", "Co-champion"))
    b2b = [y for y in champs if y - 1 in champs]
    if b2b:
        add("dynasty", "Dynasty", "gold", f"Back-to-back titles ({b2b[0] - 1}-{b2b[0]}).")
    if champs:
        add("champion", "Champion", _tier(len(champs), 1, 2, 3), f"{len(champs)} title{'s' if len(champs) != 1 else ''}: {', '.join(map(str, champs))}.")
    since = lg.plate_rules()[0]
    plate_seasons = sum(1 for y in lg.years if y >= since and pid in lg.season(y).pids and lg.season(y).reg_final())
    if plate_seasons >= 5 and not plates:
        add("plate_free", "Plate-free", "gold" if plate_seasons >= 10 else "silver",
            f"{plate_seasons} seasons and never finished last: {plate_mid(lg.plate_name())} has never been on this car.")
    esc = plate_escapes(lg, pid)
    if esc:
        add("escape_artist", "Escape Artist", _tier(len(esc), 1, 2, 3),
            f"Was last going into the final week of the regular season and escaped {plate_mid(lg.plate_name())} ({', '.join(map(str, esc))}).")
    seasons_done = sum(1 for y in lg.years if lg.season_info[y]["finished"] and pid in lg.season(y).pids)
    if seasons_done >= 4 and summary["playoffs"]:
        share = summary["playoffs"] / seasons_done
        add("postseason_regular", "Postseason Regular", "gold" if share >= 0.75 else "silver" if share >= 0.5 else None,
            f"Made the playoffs in {summary['playoffs']} of {seasons_done} finished seasons.")
    return out


def manager_trophies(lg, pid):
    out = []
    lore = lg.lore
    names = {"pid": "Champion", "runner_up": "Runner-up", "reg_season_champ": "Regular-season champ",
             "scoring_title": "Scoring title", "sacko": lg.plate_name(), "toilet_bowl": "Consolation bracket winner"}
    for c in lg.champions():
        for k, nm in names.items():
            if c.get(k) == pid:
                out.append({"season": c["season"], "name": nm, "id": "plate" if k == "sacko" else k if k != "pid" else "champion",
                            "label": (lore.get("trophy_name") or nm) if k == "pid" else nm, "kind": "shame" if k == "sacko" else "good"})
        if c.get("co_champion") == pid:
            out.append({"season": c["season"], "name": "Co-champion", "id": "champion", "label": "Co-champion", "kind": "good",
                        "split": True})
    return out


def shown_name(m):
    """A manager's chosen name from the lore: Name to show, else the nickname; None when neither is set."""
    m = m if isinstance(m, dict) else {}
    for k in ("display_name", "nickname"):
        v = str(m.get(k) or "").strip()
        if v:
            return v
    return None


# records that are one real game's points (or a player's): 2 decimals; season totals and averages keep 1
SCORE_RECORDS = {"Highest score", "Lowest score", "Biggest blowout", "Closest game", "Most combined points", "Highest score in a loss",
                 "Lowest score in a win", "Highest playoff score", "Biggest playoff win", "Highest-scoring starter",
                 "Highest-scoring benched player", "Most points left on the bench"}


def held_value(name, v):
    """A record book value as display text, by the display rules (half-up, real minus, signs for luck)."""
    if isinstance(v, bool) or v is None:
        return str(v)
    if isinstance(v, int):
        return f"{v:,}"
    if name in ("Best record", "Worst record", "Best win %"):
        return num(100 * v, 1, comma=False) + "%"
    if name in ("Luckiest season", "Unluckiest season"):
        return signed(v, 1)
    if name in SCORE_RECORDS:
        return num(v, 2)
    return num(v, 1)


def manager_detail(lg, pid):
    if pid not in lg.people:
        raise KeyError(pid)
    p = lg.people[pid]
    s = lg.manager_summary(pid)
    ser = lg.elo()["series"].get(pid, [])
    trophies = manager_trophies(lg, pid)
    riv, h2h = _rivals(lg, pid)
    rb = record_book(lg)
    held = []
    for cat in rb:
        if cat["entries"] and cat["entries"][0]["pid"] == pid:
            e = cat["entries"][0]
            held.append({"name": cat["name"], "category": cat["category"], "value": held_value(cat["name"], e["value"]),
                         "season": e.get("season"), "week": e.get("week")})
    tally = award_tally(lg).get(pid, {"good": 0, "shame": 0, "by_award": {}})
    bio = ((lg.lore.get("managers") or {}).get(pid) or {})
    plates = sorted(y for y, p in lg.plate_losers().items() if p == pid)
    pr = plate_report(lg)
    close = sorted(c["season"] for c in pr["close_calls"] if c["pid"] == pid)
    return {
        "pid": pid, "name": lg.name(pid), "color": p.get("color"), "initials": p.get("initials"), "logo": p.get("logo", ""),
        "since": p.get("since"), "seasons": p.get("seasons"),
        "team_names": [{"season": int(t["season"]), "team": t["team"]} for t in p["teams"]],
        "kpis": {"titles": s["titles"], "playoffs": s["playoffs"], "record": s["record"], "win_pct": s["win_pct"],
                 "pf_per_game": s["pf_per_game"], "luck": s["luck"],
                 "opp_luck": s["opp_luck"], "stolen": s["stolen"], "gifted": s["gifted"],
                 "elo_peak": max((x["elo"] for x in ser), default=None), "elo_now": ser[-1]["elo"] if ser else None,
                 "allplay_pct": s["allplay_pct"], "reg_record": s["reg_record"], "playoff_record": s["playoff_record"],
                 "plates": len(plates)},
        "plates": plates, "plate_close_calls": close,
        "belt_years": belt_years(lg, pid), "belt_holder": pid in (lg.belt_as_of()["holder"], lg.belt_as_of()["co_holder"]),
        "seasons_table": [{k: v for k, v in r.items() if k not in ("teams",)} for r in s["rows"]],
        "finishes": [{"season": r["season"], "rank": r["finish"], "teams": r["teams"],
                      "champion": r["finish"] == 1 or lg.co_champion(r["season"]) == pid,
                      "co_champion": lg.co_champion(r["season"]) == pid,
                      "last": r["season"] in plates, "plate": r["season"] in plates}
                     for r in s["rows"] if r["finished"] and r["finish"]],
        "trophies": trophies,
        "rivals": riv,
        "h2h": [{k: r[k] for k in ("pid", "record", "pf", "pa", "streak", "last", "meetings", "win_pct", "playoff_record")} for r in h2h],
        "records_held": held,
        "signature_games": _signature_games(lg, pid),
        "elo_series": ser,
        "badges": _badges(lg, pid, s, trophies, plates),
        "award_tally": dict(tally, names={k: AWARDS[k][0] for k in tally.get("by_award", {}) if k in AWARDS}),
        "bio": {"favorite_team": bio.get("favorite_team", ""), "philosophy": bio.get("philosophy", "")},
    }


# --------------------------------------------------------------------------- record book and trophies (/api/trophies)

def _entry(lg, pid, value, season=None, week=None, text="", index=None):
    return {"pid": pid, "value": value, "index": None if index is None else round(index, 1),
            "season": season, "week": week, "text": text}


def record_book(lg):
    if "record_book" in lg._cache:
        return lg._cache["record_book"]
    cats = []

    def cat(category, name, entries, adjustable=False, reverse_index=False):
        c = {"category": category, "name": name, "entries": entries[:10]}
        if adjustable:
            adj = [e for e in entries if e["index"] is not None]
            adj.sort(key=lambda e: (e["index"] if reverse_index else -e["index"]))
            c["entries_adjusted"] = adj[:10]
        cats.append(c)
    sides = []
    for g in lg.games:
        avg = lg.week_avg(g["season"], g["week"]) or 0
        for pid in (g["a"], g["b"]):
            me, opp, op, _, _ = side(g, pid)
            sides.append((g, pid, me, opp, op, avg))
    t = lambda g, pid, opp: f"{lg.name(pid)} vs {lg.name(opp)}, {g['season']} week {g['week']}" + ("" if g["type"] == "regular" else f" ({g['type']})")
    cat("Single game", "Highest score", [_entry(lg, pid, r2(me), g["season"], g["week"], t(g, pid, opp), me / avg * 100 if avg else None)
                                         for g, pid, me, opp, op, avg in sorted(sides, key=lambda x: -x[2])], True)
    cat("Single game", "Lowest score", [_entry(lg, pid, r2(me), g["season"], g["week"], t(g, pid, opp), me / avg * 100 if avg else None)
                                        for g, pid, me, opp, op, avg in sorted(sides, key=lambda x: x[2])], True, True)
    dec = [x for x in sides if x[2] > x[4]]
    cat("Single game", "Biggest blowout", [_entry(lg, pid, r2(me - op), g["season"], g["week"], t(g, pid, opp) + ", {}-{}".format(*pair_text(me, op)[:2]),
                                                  (me - op) / avg * 100 if avg else None) for g, pid, me, opp, op, avg in sorted(dec, key=lambda x: -(x[2] - x[4]))], True)
    cat("Single game", "Closest game", [_entry(lg, pid, r2(me - op), g["season"], g["week"], t(g, pid, opp) + f", {num(me, 2)}-{num(op, 2)}")
                                        for g, pid, me, opp, op, avg in sorted(dec, key=lambda x: (x[2] - x[4], x[0]["season"]))])
    cat("Single game", "Most combined points", [_entry(lg, pid, r2(me + op), g["season"], g["week"], t(g, pid, opp) + ", {}-{}".format(*pair_text(me, op)[:2]),
                                                       (me + op) / (2 * avg) * 100 if avg else None) for g, pid, me, opp, op, avg in sorted(dec, key=lambda x: -(x[2] + x[4]))], True)
    cat("Single game", "Highest score in a loss", [_entry(lg, pid, r2(me), g["season"], g["week"], t(g, pid, opp) + f", lost by {pair_text(op, me)[2]}",
                                                          me / avg * 100 if avg else None) for g, pid, me, opp, op, avg in sorted((x for x in sides if x[2] < x[4]), key=lambda x: -x[2])], True)
    cat("Single game", "Lowest score in a win", [_entry(lg, pid, r2(me), g["season"], g["week"], t(g, pid, opp) + f", won by {pair_text(me, op)[2]}",
                                                        me / avg * 100 if avg else None) for g, pid, me, opp, op, avg in sorted(dec, key=lambda x: x[2])], True, True)
    # seasons (finished, regular season)
    srows = []
    for y in lg.years:
        sv = lg.season(y)
        if not sv.finished:
            continue
        st, lt = sv.standings(sv.reg_weeks), sv.luck_table()
        avg_pf = sum(st[p]["pf"] for p in sv.pids) / len(sv.pids) if sv.pids else 0
        for p in sv.pids:
            srows.append((y, p, st[p], lt[p], avg_pf))
    sname = lambda y, p: f"{lg.name(p)}, {y}"
    cat("Season", "Most points", [_entry(lg, p, r2(s["pf"]), y, None, sname(y, p) + f" ({rec_str(s['record'])})", s["pf"] / a * 100 if a else None)
                                  for y, p, s, l, a in sorted(srows, key=lambda x: -x[2]["pf"])], True)
    cat("Season", "Fewest points", [_entry(lg, p, r2(s["pf"]), y, None, sname(y, p) + f" ({rec_str(s['record'])})", s["pf"] / a * 100 if a else None)
                                    for y, p, s, l, a in sorted(srows, key=lambda x: x[2]["pf"])], True, True)
    cat("Season", "Best record", [_entry(lg, p, r3(win_pct(s["record"])), y, None, sname(y, p) + f": {rec_str(s['record'])}")
                                  for y, p, s, l, a in sorted(srows, key=lambda x: (-win_pct(x[2]["record"]), -x[2]["pf"]))])
    cat("Season", "Worst record", [_entry(lg, p, r3(win_pct(s["record"])), y, None, sname(y, p) + f": {rec_str(s['record'])}")
                                   for y, p, s, l, a in sorted(srows, key=lambda x: (win_pct(x[2]["record"]), x[2]["pf"]))])
    cat("Season", "Most all-play wins", [_entry(lg, p, l["allplay"]["w"], y, None, sname(y, p) + f": {rec_str(l['allplay'])} all-play")
                                         for y, p, s, l, a in sorted(srows, key=lambda x: -x[3]["allplay"]["w"])])
    cat("Season", "Luckiest season", [_entry(lg, p, r2(l["luck"]), y, None, sname(y, p) + f": {rec_str(s['record'])} with {num(l['xw'])} expected wins")
                                      for y, p, s, l, a in sorted(srows, key=lambda x: -x[3]["luck"])])
    cat("Season", "Unluckiest season", [_entry(lg, p, r2(l["luck"]), y, None, sname(y, p) + f": {rec_str(s['record'])} with {num(l['xw'])} expected wins")
                                        for y, p, s, l, a in sorted(srows, key=lambda x: x[3]["luck"])])
    # careers
    cr = [(p, lg.manager_summary(p)) for p in lg.people]
    cat("Career", "Most wins", [_entry(lg, p, s["record"]["w"], text=f"{lg.name(p)}: {rec_str(s['record'])}") for p, s in sorted(cr, key=lambda x: -x[1]["record"]["w"])])
    cat("Career", "Best win %", [_entry(lg, p, s["win_pct"], text=f"{lg.name(p)}: {rec_str(s['record'])} (min. 30 games)")
                                 for p, s in sorted((x for x in cr if x[1]["games"] >= 30), key=lambda x: -x[1]["win_pct"])])
    cat("Career", "Most points", [_entry(lg, p, s["pf"], text=f"{lg.name(p)}: {s['games']} games") for p, s in sorted(cr, key=lambda x: -x[1]["pf"])])
    cat("Career", "Most titles", [_entry(lg, p, s["titles"], text=f"{lg.name(p)}") for p, s in sorted(cr, key=lambda x: -x[1]["titles"]) if s["titles"]])
    cat("Career", "Most playoff appearances", [_entry(lg, p, s["playoffs"], text=f"{lg.name(p)}") for p, s in sorted(cr, key=lambda x: -x[1]["playoffs"]) if s["playoffs"]])
    cat("Career", "Most points per game", [_entry(lg, p, s["pf_per_game"], text=f"{lg.name(p)}: {s['games']} games")
                                           for p, s in sorted((x for x in cr if x[1]["games"] >= 30), key=lambda x: -x[1]["pf_per_game"])])
    # playoffs
    po = [x for x in sides if x[0]["type"] == "playoffs"]
    cat("Playoffs", "Highest playoff score", [_entry(lg, pid, r2(me), g["season"], g["week"], t(g, pid, opp), me / avg * 100 if avg else None)
                                              for g, pid, me, opp, op, avg in sorted(po, key=lambda x: -x[2])], True)
    cat("Playoffs", "Most playoff wins", [_entry(lg, p, s["playoff_record"]["w"], text=f"{lg.name(p)}: {rec_str(s['playoff_record'])} in the playoffs")
                                          for p, s in sorted(cr, key=lambda x: (-x[1]["playoff_record"]["w"], x[1]["playoff_record"]["l"])) if s["playoff_record"]["w"]])
    cat("Playoffs", "Biggest playoff win", [_entry(lg, pid, r2(me - op), g["season"], g["week"], t(g, pid, opp) + ", {}-{}".format(*pair_text(me, op)[:2]))
                                            for g, pid, me, opp, op, avg in sorted((x for x in po if x[2] > x[4]), key=lambda x: -(x[2] - x[4]))])
    # streaks
    wins, losses = [], []
    for p in lg.people:
        cur, start, kind = 0, None, None
        gs = lg.career_games(p)
        for i, g in enumerate(gs + [None]):
            r = res(side(g, p)[0], side(g, p)[2]) if g else None
            if r == kind and r in ("W", "L"):
                cur += 1
            else:
                if kind in ("W", "L") and cur >= 2:
                    end = gs[i - 1]
                    row = (cur, p, start, end)
                    (wins if kind == "W" else losses).append(row)
                kind, cur, start = r, 1, g
    sk = lambda c, p, a, b, k: _entry(lg, p, c, b["season"], b["week"],
                                      f"{lg.name(p)}: {c} straight {k}, {a['season']} week {a['week']} to {b['season']} week {b['week']}")
    cat("Streaks", "Longest winning streak", [sk(c, p, a, b, "wins") for c, p, a, b in sorted(wins, key=lambda x: (-x[0], x[3]["season"]))])
    cat("Streaks", "Longest losing streak", [sk(c, p, a, b, "losses") for c, p, a, b in sorted(losses, key=lambda x: (-x[0], x[3]["season"]))])
    runs = []
    for p in lg.people:
        run, best, end = 0, 0, None
        for y in lg.years:
            sv = lg.season(y)
            if not sv.finished:
                continue
            if p in sv.playoff_teams_actual():
                run += 1
                if run > best:
                    best, end = run, y
            else:
                run = 0
        if best >= 2:
            runs.append(_entry(lg, p, best, end, None, f"{lg.name(p)}: {best} straight playoff trips, through {end}"))
    cat("Streaks", "Most straight playoff appearances", sorted(runs, key=lambda e: -e["value"]))
    # players (R)
    starters, benched, left = [], [], []
    for y in lg.years:
        sv = lg.season(y)
        for w in sv.final_weeks:
            lu = lg.lineups(y, w)
            if not lu:
                continue
            avg = lg.week_avg(y, w)
            for pid, a in lu.items():
                for pl in a["starters"]:
                    starters.append(_entry(lg, pid, pl["pts"], y, w, f"{pl['name']} ({pl['pos']}) for {lg.name(pid)}, {y} week {w}"))
                for pl in a["bench"]:
                    benched.append(_entry(lg, pid, pl["pts"], y, w, f"{pl['name']} ({pl['pos']}) on {lg.name(pid)}'s bench, {y} week {w}"))
                left.append(_entry(lg, pid, a["left_on_bench"], y, w, f"{lg.name(pid)}, {y} week {w}: {num(a['actual'], 2)} scored, {num(a['optimal'], 2)} possible"))
    if starters:
        cat("Players", "Highest-scoring starter", sorted(starters, key=lambda e: -e["value"]))
        cat("Players", "Highest-scoring benched player", sorted(benched, key=lambda e: -e["value"]))
        cat("Players", "Most points left on the bench", sorted(left, key=lambda e: -e["value"]))
    lg._cache["record_book"] = cats
    return cats


def hall(lg):
    """Automatic Hall of Fame and Hall of Shame plaques, plus manual ones from the lore file."""
    rb = {c["name"]: c for c in record_book(lg)}
    fame, shame = [], []

    def top(name):
        c = rb.get(name)
        return c["entries"][0] if c and c["entries"] else None
    e = top("Highest score")
    if e:
        fame.append({"title": "The high-water mark", "pid": e["pid"], "season": e["season"], "kind": "game",
                     "text": f"{lg.name(e['pid'])} scored {fmt_score(e['value'])} in {e['season']} week {e['week']}, the most in league history."})
    e = top("Best record")
    if e:
        fame.append({"title": "Best regular season ever", "pid": e["pid"], "season": e["season"], "kind": "season",
                     "text": e["text"] + ", the best regular-season record the league has seen."})
    e = top("Most titles")
    if e:
        fame.append({"title": "Most decorated", "pid": e["pid"], "season": None, "kind": "career",
                     "text": f"{lg.name(e['pid'])} owns {e['value']} title{'s' if e['value'] != 1 else ''}, more than anyone."})
    champs = lg.champions()

    def once(dst, title, kind, cands, text):
        """One plaque per title: the most notable instance (cands sorted best first), the rest in `also`."""
        if not cands:
            return
        best = cands[0]
        extra = f" One of {len(cands)} in league history." if len(cands) > 1 else ""
        dst.append({"title": title, "pid": best["pid"], "season": best["season"], "kind": kind, "text": text(best) + extra,
                    "also": [{"pid": c["pid"], "season": c["season"]} for c in cands[1:]]})
    runs = []
    i = 0
    while i < len(champs):
        j = i
        while j + 1 < len(champs) and champs[j + 1]["pid"] and champs[j + 1]["pid"] == champs[i]["pid"] \
                and champs[j + 1]["season"] == champs[j]["season"] + 1:
            j += 1
        if j > i and champs[i]["pid"]:
            runs.append({"pid": champs[i]["pid"], "season": champs[j]["season"], "from": champs[i]["season"], "n": j - i + 1})
        i = j + 1
    runs.sort(key=lambda r: (-r["n"], -r["season"]))
    once(fame, "Back-to-back", "season", runs,
         lambda r: f"{lg.name(r['pid'])} won {r['n']} straight titles, {r['from']} through {r['season']}.")
    cind = []
    for c in champs:
        sv = lg.season(c["season"])
        seed = sv.seeds_final().get(c["pid"]) if c["pid"] else None
        if seed and seed >= max(3, sv.spots - 1):
            cind.append({"pid": c["pid"], "season": c["season"], "seed": seed})
    cind.sort(key=lambda c: (-c["seed"], -c["season"]))
    once(fame, "Cinderella", "season", cind, lambda c: f"{lg.name(c['pid'])} won the {c['season']} title as the No. {c['seed']} seed.")
    e = top("Longest winning streak")
    if e:
        fame.append({"title": "The streak", "pid": e["pid"], "season": e["season"], "kind": "career", "text": e["text"] + "."})
    e = top("Lowest score")
    if e:
        shame.append({"title": "Rock bottom", "pid": e["pid"], "season": e["season"], "kind": "game",
                      "text": f"{lg.name(e['pid'])} scored {fmt_score(e['value'])} in {e['season']} week {e['week']}, the fewest in league history."})
    e = top("Worst record")
    if e:
        shame.append({"title": "The lost season", "pid": e["pid"], "season": e["season"], "kind": "season",
                      "text": e["text"] + ", the worst regular-season record on the books."})
    plates = defaultdict(list)
    for y, p in sorted(lg.plate_losers().items()):
        plates[p].append(y)
    if plates:
        p, ys = max(plates.items(), key=lambda kv: (len(kv[1]), kv[1][-1]))
        shame.append({"title": "Frequent flyer", "pid": p, "season": ys[-1], "kind": "career",
                      "text": f"{lg.name(p)} has had {plate_mid(lg.plate_name())} {len(ys)} time{'s' if len(ys) != 1 else ''} ({', '.join(map(str, ys))})."})
    reps = [{"pid": r["pid"], "season": r["seasons"][-1], "seasons": r["seasons"]} for r in plate_report(lg)["repeats"]]
    reps.sort(key=lambda r: (-len(r["seasons"]), -r["season"]))
    once(shame, "Never took it off", "season", reps,
         lambda r: f"{lg.name(r['pid'])} finished last in the regular season in {', '.join(map(str, r['seasons']))}, "
                   f"so {plate_mid(lg.plate_name())} stayed put.")
    e = top("Unluckiest season")
    if e:
        shame.append({"title": "Snakebitten", "pid": e["pid"], "season": e["season"], "kind": "season",
                      "text": e["text"] + f": a luck score of {signed(e['value'])} wins, the cruelest schedule ever."})
    e = top("Longest losing streak")
    if e:
        shame.append({"title": "The skid", "pid": e["pid"], "season": e["season"], "kind": "career", "text": e["text"] + "."})
    ones = []
    for c in champs:
        sv = lg.season(c["season"])
        sf = sv.seeds_final()
        one = next((p for p, s in sf.items() if s == 1), None)
        first = [g for g in sv.games if g["type"] == "playoffs" and one in (g["a"], g["b"])]
        if one and first and side(first[0], one)[0] < side(first[0], one)[2]:
            rec = sv.standings(sv.reg_weeks)[one]["record"]
            ones.append({"pid": one, "season": c["season"], "rec": rec, "pct": win_pct(rec)})
    ones.sort(key=lambda o: (-o["pct"], -o["season"]))  # the best regular season that went nowhere
    once(shame, "One and done", "season", ones,
         lambda o: f"{lg.name(o['pid'])} went {rec_str(o['rec'])} as the No. 1 seed in {o['season']} and lost the first playoff game.")
    for src, dst in (("hall_of_fame_manual", fame), ("hall_of_shame_manual", shame)):
        for m in lg.lore.get(src) or []:
            if isinstance(m, dict):
                dst.append({"title": m.get("title", ""), "pid": m.get("pid"), "season": m.get("season"),
                            "text": m.get("text", ""), "kind": m.get("kind", "season"), "manual": True})
    for x in fame + shame:
        x.setdefault("also", [])
    return fame, shame


def playoff_history(lg):
    apps = defaultdict(list)
    seed_wins = defaultdict(int)
    brackets = []
    precord = defaultdict(lambda: rec0())
    for y in lg.years:
        sv = lg.season(y)
        for p in sv.playoff_teams_actual():
            apps[p].append(y)
        bg = sv.bracket_games()
        if bg:
            brackets.append({"season": y, "playoff_spots": sv.spots, "byes": sv.byes, "games": bg,
                             "seeds": {p: s for p, s in sv.seeds_final().items() if s <= sv.spots}})
        for g in sv.games:
            if g["type"] == "playoffs":
                for p in (g["a"], g["b"]):
                    me, _, op, _, _ = side(g, p)
                    add_result(precord[p], me, op)
        if sv.finished:
            for champ in lg.title_holders(y):  # a split title counts for both champions' seeds
                seed_wins[sv.seeds_final().get(champ)] += 1
    latest = lg.latest_year()
    active = set(lg.season(latest).pids) if latest else set()
    finished = [y for y in lg.years if lg.season_info[y]["finished"]]
    droughts = []
    for p in active:
        mine = [y for y in finished if p in lg.season(y).pids]
        made = [y for y in mine if y in apps.get(p, [])]
        since = made[-1] if made else None
        n = len([y for y in mine if since is None or y > since])
        if n:
            droughts.append({"pid": p, "since": since, "seasons": n, "never": since is None})
    droughts.sort(key=lambda d: (-d["seasons"], d["pid"]))
    return {"appearances": [{"pid": p, "seasons": sorted(apps.get(p, []))} for p in lg.people],
            "droughts": droughts,
            "seed_wins": [{"seed": s, "titles": n} for s, n in sorted(seed_wins.items(), key=lambda kv: (kv[0] is None, kv[0] or 0))],
            "brackets": brackets,
            "records": [{"pid": p, "record": dict(r)} for p, r in sorted(precord.items(), key=lambda kv: -kv[1]["w"])]}


def plate_mid(name):
    """'The Plate' -> 'the Plate' in the middle of a sentence."""
    return "the" + name[3:] if name.startswith("The ") else name


def plate_report(lg):
    """The Plate: holder, every season's loser and how it happened, counts, repeats, close calls."""
    now = lg.plate_as_of()
    losers = lg.plate_losers()
    since, overrides = lg.plate_rules()
    history, counts = [], defaultdict(list)
    close = []
    for y in lg.years:
        sv = lg.season(y)
        if y < since or not sv.reg_final():
            continue
        st = sv.standings(sv.reg_weeks)
        order = sv.seed_order(sv.reg_weeks)
        loser = losers.get(y)
        if not loser:
            continue
        above = [p for p in order if p != loser][-1] if len(order) > 1 else None
        wp = lambda p: st[p]["record"]["w"] + st[p]["record"]["t"] / 2
        prev = losers.get(y - 1)
        entry = {"season": y, "pid": loser, "team": sv.team.get(loser), "record": dict(st[loser]["record"]),
                 "pf": r2(st[loser]["pf"]), "from": prev,
                 "behind": {"pid": above, "games": wp(above) - wp(loser), "points": r2(st[above]["pf"] - st[loser]["pf"])} if above else None,
                 "clinched_week": sv.plate_clinched_week(), "override": y in overrides}
        history.append(entry)
        counts[loser].append(y)
        if above:
            g_, pts_ = wp(above) - wp(loser), st[above]["pf"] - st[loser]["pf"]
            if abs(g_) <= 1 or abs(pts_) <= 25:
                A, L, P = lg.name(above), lg.name(loser), plate_mid(lg.plate_name())
                pgap = num(abs(dgap(st[above]["pf"], st[loser]["pf"])))
                if g_ == 0:
                    text = f"{A} finished next-to-last in {y}, level with {L} on record and only {pgap} points for clear of {P}."
                elif g_ <= 1:
                    text = f"{A} finished next-to-last in {y}, just {'half a game' if g_ == 0.5 else '1 game'} clear of {L} and {P}."
                else:
                    text = (f"{A} finished next-to-last in {y}, {g_:g} games clear of {L} despite scoring {pgap} fewer points."
                            if pts_ < 0 else f"{A} finished next-to-last in {y}, {g_:g} games clear of {L} with only {pgap} more points.")
                close.append({"pid": above, "season": y, "games": g_, "points": r2(pts_), "text": text})
    repeats = []
    for p, ys in counts.items():
        run = [ys[0]]
        for y in ys[1:] + [None]:
            if y is not None and y == run[-1] + 1:
                run.append(y)
                continue
            if len(run) >= 2:
                repeats.append({"pid": p, "seasons": list(run)})
            if y is not None:
                run = [y]
    eligible = defaultdict(int)
    for y in lg.years:
        sv = lg.season(y)
        if y >= since and sv.reg_final():
            for p in sv.pids:
                eligible[p] += 1
    never = sorted((p for p, n in eligible.items() if n >= 3 and p not in counts), key=lg.name)
    out = dict(now)
    out.update({"history": sorted(history, key=lambda e: -e["season"]),
                "counts": sorted(({"pid": p, "plates": len(ys), "seasons": ys} for p, ys in counts.items()),
                                 key=lambda r: (-r["plates"], r["seasons"][-1])),
                "repeats": repeats, "close_calls": sorted(close, key=lambda c: -c["season"]), "never": never})
    return out


def trophies(lg):
    fame, shame = hall(lg)
    by = defaultdict(list)
    champs = lg.champions()
    for c in champs:
        for p in (c["pid"], c.get("co_champion")):
            if p:
                by[p].append(c["season"])
    return {
        "champions": champs,
        "titles_by_manager": sorted(({"pid": p, "titles": len(ys), "seasons": ys} for p, ys in by.items()),
                                    key=lambda r: (-r["titles"], r["seasons"][0])),
        "hall_of_fame": fame, "hall_of_shame": shame,
        "record_book": record_book(lg),
        "playoff_history": playoff_history(lg),
        "plate": plate_report(lg),
        "belt": belt_report(lg),
        "lore": {"trophy_name": lg.lore.get("trophy_name", ""), "sacko_name": lg.plate_name()},
    }


def belt_report(lg):
    """The champion's Belt: who holds it now and every handoff, newest first."""
    now = lg.belt_as_of()
    hist = [{k: h[k] for k in ("season", "pid", "co_pid", "team", "from", "from_co", "record", "seed")} for h in reversed(lg.belt_history())]
    return {"holder": now["holder"], "co_holder": now["co_holder"], "holder_season": now["holder_season"], "decided": now["decided"],
            "how": HOW["belt"], "history": hist}


def belt_years(lg, pid):
    """[{title, through}] for each title the manager won: the Belt from that title until the next champion
    (`through` = the season it was handed over in, null while they still hold it)."""
    hist = lg.belt_history()
    out = []
    for i, h in enumerate(hist):
        if pid in (h["pid"], h["co_pid"]):
            nxt = hist[i + 1]["season"] if i + 1 < len(hist) else None
            out.append({"title": h["season"], "through": nxt})
    return out
