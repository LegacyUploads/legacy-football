"""
yff_demo.py - a made-up Yahoo fantasy league for trying the app before Yahoo approves API access.

12 seasons (2015-2026), 12 teams every season (like the real league), team names change every year,
"Mikey" goes by "Mike" from 2019, one manager leaves after 2018 and a replacement joins in 2019.
14-week regular season; a 4-team playoff (weeks 15-16) through 2020 and a 6-team playoff with byes for
the top 2 seeds (weeks 15-17) from 2021. The current season (2026) is unfinished, with week 14 in progress.
Demo mode also has its own lore file (demo_league_lore.json): the Plate since 2019 and this season's purse.

Everything is consistent the way Yahoo's data is: every team has a real weekly roster (starters in
the league's slots plus bench and IR), a team's score is exactly the sum of its starters' points,
projections and pre-game win probabilities come from the players, waiver adds and trades change the
rosters from the week they happen, and the draft results are the opening rosters. Answers the same
API paths as Yahoo, in Yahoo's JSON shape, so the real code runs unchanged. Nothing here is real.
"""

import calendar
import json
import math
import os
import random
import re

FIRST_SEASON, CUR_SEASON, CUR_WEEK = 2015, 2026, 14
# Bump when the made-up league changes: demo caches built by an older demo are thrown away and rebuilt
# (fake data, so that costs no Yahoo requests). 1 = the 1.3.0 demo (10 teams, random scores).
DEMO_VERSION = 2
REG_WEEKS = 14
END_WEEK = 16  # weeks in a 4-team-playoff season (kept for older callers); see end_week()
LEAGUE_NAME = "Demo League (fake data)"

MANAGERS = [  # guid, nickname, skill (avg points), seasons active
    ("DEMO1", "Dan", 118, None), ("DEMO2", "Mike", 114, None), ("DEMO3", "Steve", 103, None),
    ("DEMO4", "Rob", 110, None), ("DEMO5", "Chris", 106, None), ("DEMO6", "Joe", 101, None),
    ("DEMO7", "Tony", 112, None), ("DEMO8", "Matt", 99, None), ("DEMO9", "Jeff", 108, None),
    ("DEMO10", "Nick", 104, (2015, 2018)), ("DEMO11", "Alex", 109, (2019, 2026)),
    ("DEMO12", "Kevin", 107, None), ("DEMO13", "Sam", 102, None),
]
OLD_NICK = {("DEMO2", y): "Mikey" for y in range(2015, 2019)}  # display name changed in 2019
SKILL_ADJ = {}  # (guid, season) -> skill change, to script a story beat
TEAM_WORDS = ["Gridiron Gang", "Hail Marys", "Blitz Brigade", "Red Zone Rats", "Fourth & Long",
              "Pick Six Pack", "End Zone Express", "Sunday Sharks", "Waiver Wire Kings", "Bye Week Blues",
              "Turf Monsters", "Fumble Factory", "Two-Point Tribe", "Hang Time", "Draft Dodgers",
              "Goal Line Stand", "Punt Gods", "Audible Attack", "Flea Flicker", "Ice the Kicker",
              "Bench Mob", "Taco Tuesday", "Late Hit Crew", "Dime Defense", "Wildcat Wonders"]
FIRST = ["Jalen", "Marcus", "Tyler", "Derrick", "Andre", "Cole", "Bryce", "Jordan", "Malik", "Trey",
         "Devin", "Austin", "Isaiah", "Caleb", "Darius", "Logan", "Xavier", "Cam", "Nate", "Elijah"]
LAST = ["Brooks", "Hayes", "Carter", "Mitchell", "Reed", "Coleman", "Price", "Bennett", "Ward", "Foster",
        "Hughes", "Sanders", "Griffin", "Barnes", "Perry", "Powell", "Long", "Jenkins", "Butler", "Bryant"]
NFL = ["MIA", "BUF", "NYJ", "NE", "KC", "DAL", "PHI", "SF", "GB", "DET", "BAL", "CIN", "LAR", "SEA"]
STATS = [("4", "Pass Yds", 0.04), ("5", "Pass TD", 4), ("6", "Int", -1), ("9", "Rush Yds", 0.1),
         ("10", "Rush TD", 6), ("12", "Rec Yds", 0.1), ("13", "Rec TD", 6), ("11", "Rec", 1)]
# The league's roster slots (Yahoo's roster_positions). W/R/T is the flex.
ROSTER_POSITIONS = [("QB", 1), ("WR", 2), ("RB", 2), ("TE", 1), ("W/R/T", 1), ("K", 1), ("DEF", 1),
                    ("BN", 6), ("IR", 1)]
STARTERS = [p for p, n in ROSTER_POSITIONS for _ in range(n) if p not in ("BN", "IR")]
SLOTS = STARTERS + ["BN"] * 6  # one opening roster: 9 starters + 6 bench (draft has 15 rounds)
BUILD = [("QB", 19), ("QB", 12), ("RB", 15), ("RB", 12), ("RB", 9), ("RB", 6), ("WR", 15), ("WR", 12),
         ("WR", 10), ("WR", 7), ("WR", 5), ("TE", 9), ("TE", 5), ("K", 8), ("DEF", 7)]  # (position, base)
FLEX_OK = {"RB", "WR", "TE"}
SIGMA = 19.0  # rough weekly team standard deviation, for pre-game win probabilities


def gk(season):
    return str(300 + season - 2000)  # fake game keys, e.g. 2026 -> "326"


def lkey(season):
    return f"{gk(season)}.l.{77000 + season}"


def playoff_teams(season):
    return 4 if season <= 2020 else 6


def end_week(season):
    return 16 if playoff_teams(season) == 4 else 17


def _members(season):
    return [m for m in MANAGERS if not m[3] or m[3][0] <= season <= m[3][1]]


def _round_robin(n):
    ids = list(range(n))
    rounds = []
    for _ in range(n - 1):
        rounds.append([(ids[i], ids[n - 1 - i]) for i in range(n // 2)])
        ids = [ids[0]] + [ids[-1]] + ids[1:-1]
    return rounds


def _bracket_order(size):
    order = [1]
    while len(order) < size:
        n = len(order) * 2
        order = [x for s in order for x in (s, n + 1 - s)]
    return order


def _week_ts(season, week):
    """Tuesday of a given week (waivers clear), as a Unix timestamp. Week 1 starts the second Thursday of Sept."""
    day = 1
    while calendar.weekday(season, 9, day) != 3:
        day += 1
    kickoff = calendar.timegm((season, 9, day + 7, 12, 0, 0))
    return kickoff + (week - 1) * 7 * 86400 - 2 * 86400


class Season:
    def __init__(self, season):
        rnd = random.Random(season * 7919)
        self.season = season
        self.key = lkey(season)
        self.finished = season < CUR_SEASON
        self.end_week = end_week(season)
        self.num_playoff = playoff_teams(season)
        self.last_week = self.end_week if self.finished else CUR_WEEK
        mem = _members(season)
        rnd.shuffle(mem)
        names = rnd.sample(TEAM_WORDS, len(mem))
        self.teams = []
        for i, (guid, nick, skill, _) in enumerate(mem):
            self.teams.append({"key": f"{self.key}.t.{i + 1}", "id": str(i + 1), "guid": guid,
                               "nick": OLD_NICK.get((guid, season), nick), "skill": skill + SKILL_ADJ.get((guid, season), 0),
                               "name": names[i], "moves": rnd.randint(3, 40), "trades": rnd.randint(0, 4)})
        self.by_key = {t["key"]: t for t in self.teams}
        self.players = {}
        self._next_pid = season * 1000
        self._build_players(rnd)
        self._build_moves(rnd)
        self._build_weeks(rnd)
        self._build_schedule(rnd)

    # ---- players, draft, moves
    def _new_player(self, rnd, pos, base, owner):
        self._next_pid += 1
        key = f"{gk(self.season)}.p.{self._next_pid}"
        name = f"{rnd.choice(NFL)} Defense" if pos == "DEF" else f"{rnd.choice(FIRST)} {rnd.choice(LAST)}"
        elig = [pos]
        if pos in ("RB", "WR") and rnd.random() < 0.06:  # the odd dual-eligible player tests the flex logic
            elig = ["RB", "WR"]
        self.players[key] = {"pid": self._next_pid, "name": name, "pos": pos, "elig": elig,
                             "team": rnd.choice(NFL), "owner": owner, "base": round(base, 2),
                             "sd": base * (0.4 if pos == "QB" else 0.55)}
        return key

    def _build_players(self, rnd):
        self.opening = {}  # team key -> draft order of its players (round 1 first)
        for t in self.teams:
            scale = t["skill"] / 107.0
            keys = [self._new_player(rnd, pos, base * scale * rnd.uniform(0.75, 1.25), t["name"]) for pos, base in BUILD]
            value = {k: self.players[k]["base"] * rnd.uniform(0.8, 1.2) - (100 if self.players[k]["pos"] in ("K", "DEF") else 0)
                     for k in keys}
            self.opening[t["key"]] = sorted(keys, key=lambda k: -value[k])
        self.free_agents = []
        for _ in range(120):
            pos = rnd.choice(["QB", "RB", "RB", "WR", "WR", "WR", "TE", "K", "DEF"])
            base = dict(BUILD)[pos] * rnd.uniform(0.35, 0.95)
            self.free_agents.append(self._new_player(rnd, pos, base, None))

    def _build_moves(self, rnd):
        """Waiver adds (add a free agent, drop the weakest bench player of the same kind) and a few
        same-position trades. Each takes effect in the week it is listed under."""
        self.moves = []  # dict(week, type, team, add, drop) or dict(week, type="trade", a, b, pa, pb)
        pool = sorted(self.free_agents, key=lambda k: -self.players[k]["base"])
        last_move = self.last_week if self.finished else CUR_WEEK
        for t in self.teams:
            for _ in range(min(t["moves"], rnd.randint(2, 6))):
                if not pool:
                    break
                self.moves.append({"week": rnd.randint(2, max(2, last_move)), "type": "add/drop",
                                   "team": t["key"], "add": pool.pop(rnd.randint(0, min(6, len(pool) - 1)))})
        for _ in range(rnd.randint(1, 3)):
            a, b = rnd.sample(self.teams, 2)
            self.moves.append({"week": rnd.randint(4, 10), "type": "trade", "a": a["key"], "b": b["key"],
                               "pos": rnd.choice(["RB", "WR", "WR", "TE"])})
        self.moves.sort(key=lambda m: (m["week"], m["type"], m.get("team", m.get("a"))))
        self.injuries = {}  # player key -> set of weeks out
        for t in self.teams:
            if rnd.random() < 0.7:
                k = rnd.choice([k for k in self.opening[t["key"]] if self.players[k]["pos"] not in ("K", "DEF")])
                w0 = rnd.randint(2, self.end_week - 1)
                self.injuries[k] = set(range(w0, w0 + rnd.randint(2, 4)))

    def points(self, key, week):
        """A player's fantasy points for a week (deterministic; 0 when injured)."""
        if week in self.injuries.get(key, ()):
            return 0.0
        p = self.players[key]
        r = random.Random(f"{key}-{week}")
        if r.random() < 0.03:
            return 0.0  # a dud: hurt early, benched by his coach
        floor = -4.0 if p["pos"] in ("DEF", "QB") else 0.0
        return round(max(floor, r.gauss(p["base"], p["sd"])), 2)

    def live(self, key, week):
        """Points showing so far: in the in-progress week only some games have been played."""
        if self.finished or week < CUR_WEEK:
            return self.points(key, week)
        return self.points(key, week) if random.Random(f"{key}-{week}-live").random() < 0.55 else 0.0

    def _lineup(self, rnd, roster, week):
        """The manager's lineup: best by his own (noisy) projection, injured players to IR."""
        guess = {k: self.players[k]["base"] + rnd.gauss(0, self.players[k]["base"] * 0.3) for k in roster}
        hurt = [k for k in roster if week in self.injuries.get(k, ())]
        avail = sorted((k for k in roster if k not in hurt), key=lambda k: -guess[k])
        slots, used = [], set()
        for slot in STARTERS:
            ok = FLEX_OK if slot == "W/R/T" else {slot}
            pick = next((k for k in avail if k not in used and ok & set(self.players[k]["elig"])), None)
            if pick:
                used.add(pick)
                slots.append((slot, pick))
        ir = hurt[:1]
        slots += [("BN", k) for k in avail if k not in used] + [("IR", k) for k in ir] + [("BN", k) for k in hurt[1:]]
        return slots

    def _build_weeks(self, rnd):
        self.week_roster = {}  # (team key, week) -> [(slot, player key)]
        self.score = {}        # (team key, week) -> points (final, or live in the current week)
        self.proj = {}         # (team key, week) -> projected points
        self.tx = []           # Yahoo-style transactions, built from the moves as they happen
        rosters = {t["key"]: list(self.opening[t["key"]]) for t in self.teams}
        self._joined = {}  # player key -> week he joined his current team (after the draft)
        moves = list(self.moves)
        for w in range(1, self.last_week + 1):
            while moves and moves[0]["week"] == w:
                self._apply(rnd, moves.pop(0), rosters, w)
            for t in self.teams:
                lineup = self._lineup(rnd, rosters[t["key"]], w)
                self.week_roster[(t["key"], w)] = lineup
                starters = [k for s, k in lineup if s not in ("BN", "IR")]
                self.score[(t["key"], w)] = round(sum(self.live(k, w) for k in starters), 2)
                self.proj[(t["key"], w)] = round(sum(self.players[k]["base"] for k in starters) + rnd.uniform(-3, 3), 2)
        self.final_roster = rosters

    def _apply(self, rnd, mv, rosters, week):
        ts = _week_ts(self.season, week) + rnd.randint(0, 20000)
        if mv["type"] == "add/drop":
            roster = rosters[mv["team"]]
            pos = self.players[mv["add"]]["pos"]
            fresh = {k for k, w in self._joined.items() if w >= week - 1}  # don't cut a pickup straight away
            same = ([k for k in roster if self.players[k]["pos"] == pos and k not in fresh]
                    or [k for k in roster if k not in fresh] or roster)
            drop = min(same, key=lambda k: self.players[k]["base"] + (5 if week in self.injuries.get(k, ()) else 0))
            roster[roster.index(drop)] = mv["add"]
            self._joined[mv["add"]] = week
            mv["drop"] = drop
            self.players[mv["add"]]["owner"] = self.by_key[mv["team"]]["name"]
            if mv["add"] in self.free_agents:
                self.free_agents.remove(mv["add"])
            self.players[drop]["owner"] = None
            self.free_agents.append(drop)
            self.tx.append({"type": "add/drop", "ts": ts, "week": week, "team": mv["team"], "add": mv["add"],
                            "drop": drop, "faab": rnd.randint(0, 30)})
        else:
            ra, rb = rosters[mv["a"]], rosters[mv["b"]]
            pa = [k for k in ra if self.players[k]["pos"] == mv["pos"]]
            pb = [k for k in rb if self.players[k]["pos"] == mv["pos"]]
            if not pa or not pb:
                return
            ka, kb = rnd.choice(pa), rnd.choice(pb)
            ra[ra.index(ka)], rb[rb.index(kb)] = kb, ka
            self._joined[ka] = self._joined[kb] = week
            self.players[ka]["owner"], self.players[kb]["owner"] = self.by_key[mv["b"]]["name"], self.by_key[mv["a"]]["name"]
            self.tx.append({"type": "trade", "ts": ts, "week": week, "a": mv["a"], "b": mv["b"], "pa": ka, "pb": kb})

    # ---- schedule and results
    def _play(self, rnd, week, a, b, playoffs=False, consolation=False):
        ka, kb = a["key"], b["key"]
        ap, bp = self.score[(ka, week)], self.score[(kb, week)]
        final = self.finished or week < CUR_WEEK
        if final and not playoffs and rnd.random() < 0.004 and abs(ap - bp) < 15:  # the occasional tie: the kicker made it so
            k = next(k for s, k in self.week_roster[(kb, week)] if s == "K")
            self._adjust[(k, week)] = round(ap - bp, 2)
            self.score[(kb, week)] = bp = ap
        pa, pb = self.proj[(ka, week)], self.proj[(kb, week)]
        wpa = round(0.5 * (1 + math.erf((pa - pb) / (SIGMA * 2))), 3)  # Normal CDF of the projected gap
        self.games.append({"week": week, "a": ka, "b": kb, "ap": ap, "bp": bp, "playoffs": playoffs,
                           "consolation": consolation, "final": final, "proj_a": pa, "proj_b": pb,
                           "wp_a": wpa, "wp_b": round(1 - wpa, 3), "gotw": False})
        if not final:
            return a, b
        return (a, b) if ap >= bp else (b, a)

    def _build_schedule(self, rnd):
        self._adjust = {}
        n = len(self.teams)
        rr = _round_robin(n)
        self.games = []  # dict(week, a, b, ap, bp, playoffs, consolation, final, proj, wp, gotw)
        for w in range(1, REG_WEEKS + 1):
            for i, j in rr[(w - 1) % len(rr)]:
                self._play(rnd, w, self.teams[i], self.teams[j])
        rec = self._records(lambda g: not g["playoffs"] and not g["consolation"])
        order = sorted(self.teams, key=lambda t: (-(rec[t["key"]]["w"] + rec[t["key"]]["t"] / 2), -rec[t["key"]]["pf"]))
        self.seed = {t["key"]: i + 1 for i, t in enumerate(order)}
        self.rank = dict(self.seed)
        if self.last_week > REG_WEEKS:
            self._playoffs(rnd, order)
        for w in range(1, self.last_week + 1):  # Yahoo's matchup of the week: the biggest projected game
            wk = [g for g in self.games if g["week"] == w and not g["consolation"]]
            if wk:
                max(wk, key=lambda g: g["proj_a"] + g["proj_b"])["gotw"] = True
        self.rec = self._records(lambda g: not g["playoffs"] and not g["consolation"])

    def _playoffs(self, rnd, order):
        k = self.num_playoff
        P = 15
        size = 1
        while size < k:
            size *= 2
        alive = [order[s - 1] if s <= k else None for s in _bracket_order(size)]
        week, losers = P, []
        while len(alive) > 1:
            nxt, out = [], []
            for i in range(0, len(alive), 2):
                a, b = alive[i], alive[i + 1]
                if a and b:
                    win, lose = self._play(rnd, week, a, b, playoffs=True)
                    nxt.append(win)
                    out.append(lose)
                else:
                    nxt.append(a or b)
            losers.append((week, out))
            alive = nxt
            week += 1
        champ = alive[0]
        (runner,) = losers[-1][1]
        self.rank[champ["key"]], self.rank[runner["key"]] = 1, 2
        place = 3
        for wk, out in reversed(losers[:-1]):  # semifinal losers play for 3rd, quarterfinal losers for 5th
            out = sorted(out, key=lambda t: self.seed[t["key"]])
            if len(out) == 2 and wk + 1 <= self.end_week:
                w, l = self._play(rnd, wk + 1, out[0], out[1], playoffs=True, consolation=True)
                self.rank[w["key"]], self.rank[l["key"]] = place, place + 1
            else:
                for t in out:
                    self.rank[t["key"]] = place
                    place += 1
                continue
            place += 2
        rest = order[k:]
        if len(rest) >= 4:  # consolation ("toilet bowl") bracket for the top 4 non-playoff teams, last 2 weeks
            c1, c2 = self.end_week - 1, self.end_week
            w1, l1 = self._play(rnd, c1, rest[0], rest[3], playoffs=True, consolation=True)
            w2, l2 = self._play(rnd, c1, rest[1], rest[2], playoffs=True, consolation=True)
            tb, tb2 = self._play(rnd, c2, w1, w2, playoffs=True, consolation=True)
            if len(rest) == 4 or self.num_playoff == 6:  # 6-team era: games for 9th and for 11th place too
                lw, ll = self._play(rnd, c2, l1, l2, playoffs=True, consolation=True)
                tail = [tb, tb2, lw, ll]
                if len(rest) == 6:  # 11th-place game (Yahoo's last place can differ from the regular season's)
                    tail += list(self._play(rnd, c1, rest[4], rest[5], playoffs=True, consolation=True))
                else:
                    tail += rest[4:]
            else:
                tail = [tb, tb2] + sorted([l1, l2], key=lambda t: self.seed[t["key"]]) + rest[4:]
            for i, t in enumerate(tail):
                self.rank[t["key"]] = k + 1 + i
        else:
            for i, t in enumerate(rest):
                self.rank[t["key"]] = k + 1 + i

    def _records(self, which):
        rec = {t["key"]: {"w": 0, "l": 0, "t": 0, "pf": 0.0, "pa": 0.0} for t in self.teams}
        for g in self.games:
            if not g["final"] or not which(g):
                continue
            for me, op, mp, opp in ((g["a"], g["b"], g["ap"], g["bp"]), (g["b"], g["a"], g["bp"], g["ap"])):
                r = rec[me]
                r["pf"] += mp
                r["pa"] += opp
                r["w" if mp > opp else "l" if mp < opp else "t"] += 1
        return rec

    def streak(self, team_key):
        res = []
        for g in sorted(self.games, key=lambda g: g["week"]):
            if g["final"] and team_key in (g["a"], g["b"]):
                me, op = (g["ap"], g["bp"]) if g["a"] == team_key else (g["bp"], g["ap"])
                res.append("win" if me > op else "loss" if me < op else "tie")
        if not res:
            return "", 0
        n = 0
        for r in reversed(res):
            if r != res[-1]:
                break
            n += 1
        return res[-1], n

    def player_points(self, key, week):
        """Points for a player in a week, including the tie-making nudge on a kicker."""
        return round(self.live(key, week) + self._adjust.get((key, week), 0), 2)

    def season_points(self, key):
        weeks = range(1, (self.last_week if self.finished else CUR_WEEK - 1) + 1)
        return round(sum(self.points(key, w) for w in weeks), 2)


_SEASONS = {}


def season_obj(season):
    if season not in _SEASONS:
        _SEASONS[season] = Season(season)
    return _SEASONS[season]


def _season_from_key(key):
    m = re.match(r"(\d+)\.l\.(\d+)", key)
    return int(m.group(1)) - 300 + 2000 if m else None


# --------------------------------------------------------------------------- Yahoo-shaped builders

def _wrap(**fc):
    return {"fantasy_content": fc}


def _coll(items):
    d = {str(i): x for i, x in enumerate(items)}
    d["count"] = len(items)
    return d


def _league_meta(s):
    return {"league_key": s.key, "league_id": s.key.split(".")[-1], "name": LEAGUE_NAME,
            "season": str(s.season), "num_teams": len(s.teams), "scoring_type": "head",
            "start_week": "1", "end_week": str(s.end_week),
            "current_week": str(s.end_week if s.finished else s.last_week),
            "is_finished": 1 if s.finished else 0,
            "renew": f"{gk(s.season - 1)}_{77000 + s.season - 1}" if s.season > FIRST_SEASON else "",
            "url": "https://football.fantasysports.yahoo.com/ (demo)"}


def _team(s, t, extra=None):
    meta = [{"team_key": t["key"]}, {"team_id": t["id"]}, {"name": t["name"]}, {"url": "demo"},
            {"number_of_moves": str(t["moves"])}, {"number_of_trades": t["trades"]},
            {"waiver_priority": t["id"]}, {"faab_balance": str(100 - t["moves"])},
            {"managers": [{"manager": {"manager_id": t["id"], "nickname": t["nick"], "guid": t["guid"]}}]}]
    return {"team": [meta] + (extra or [])}


def _matchup(s, g):
    a, b = s.by_key[g["a"]], s.by_key[g["b"]]
    status = "postevent" if g["final"] else "midevent" if g["week"] == CUR_WEEK else "preevent"
    win = g["a"] if g["ap"] > g["bp"] else g["b"] if g["bp"] > g["ap"] else None
    shown = g["final"] or g["week"] == CUR_WEEK

    def side(t, pts, proj, wp):
        return _team(s, t, [{"win_probability": wp},
                            {"team_points": {"coverage_type": "week", "week": str(g["week"]), "total": str(pts if shown else 0)}},
                            {"team_projected_points": {"coverage_type": "week", "week": str(g["week"]), "total": str(proj)}}])
    return {"matchup": {
        "week": str(g["week"]), "status": status, "is_playoffs": "1" if g["playoffs"] else "0",
        "is_consolation": "1" if g["consolation"] else "0", "is_tied": 1 if g["final"] and not win else 0,
        "is_matchup_of_the_week": "1" if g["gotw"] else "0",
        **({"winner_team_key": win} if g["final"] and win else {}),
        "0": {"teams": _coll([side(a, g["ap"], g["proj_a"], g["wp_a"]), side(b, g["bp"], g["proj_b"], g["wp_b"])])}}}


def _player_meta(s, key):
    p = s.players[key]
    disp = ",".join(p["elig"])
    elig = p["elig"] + (["W/R/T"] if set(p["elig"]) & FLEX_OK else []) + ["BN", "IR"]
    return [{"player_key": key}, {"player_id": str(p["pid"])}, {"name": {"full": p["name"]}},
            {"editorial_team_abbr": p["team"]}, {"display_position": disp},
            {"eligible_positions": [{"position": e} for e in elig]}]


def _player_json(s, key, week=None, slot=None):
    p = s.players[key]
    rnd = random.Random(f"{key}-{week}-stats")
    pts = s.player_points(key, week) if week else s.season_points(key)
    mult = 1 if week else min(s.last_week, REG_WEEKS)
    stats = []
    for sid, _, _ in STATS:
        v = 0
        if p["pos"] == "QB" and sid in ("4", "5", "6", "9"):
            v = {"4": rnd.randint(150, 330), "5": rnd.randint(0, 3), "6": rnd.randint(0, 2), "9": rnd.randint(0, 40)}[sid] * mult
        elif p["pos"] == "RB" and sid in ("9", "10", "11", "12"):
            v = {"9": rnd.randint(20, 120), "10": rnd.randint(0, 2), "11": rnd.randint(0, 5), "12": rnd.randint(0, 50)}[sid] * mult
        elif p["pos"] in ("WR", "TE") and sid in ("11", "12", "13"):
            v = {"11": rnd.randint(1, 9), "12": rnd.randint(10, 130), "13": rnd.randint(0, 2)}[sid] * mult
        stats.append({"stat": {"stat_id": sid, "value": str(v)}})
    extra = [{"player_stats": {"0": {"coverage_type": "week" if week else "season"}, "stats": stats},
              "player_points": {"coverage_type": "week" if week else "season", "total": str(pts)}}]
    if slot:
        extra.insert(0, {"selected_position": [{"coverage_type": "week"}, {"week": str(week or s.last_week)}, {"position": slot}]})
    if p["owner"] is None:
        extra.append({"ownership": {"ownership_type": "freeagents"}})
    return {"player": [_player_meta(s, key)] + extra}


def _settings(s):
    return _wrap(league=[_league_meta(s), {"settings": [{
        "playoff_start_week": str(REG_WEEKS + 1),
        "num_playoff_teams": str(s.num_playoff),
        "uses_playoff": "1",
        "roster_positions": [{"roster_position": {"position": p, "count": n}} for p, n in ROSTER_POSITIONS],
        "stat_categories": {"stats": [{"stat": {"stat_id": int(i), "name": n, "display_name": n}} for i, n, _ in STATS]},
        "stat_modifiers": {"stats": [{"stat": {"stat_id": int(i), "value": str(v)}} for i, _, v in STATS]},
    }]}])


def _weeks(arg):
    return {int(w) for w in arg.split(",") if w.strip().isdigit()}


def _tx_json(s, tx):
    def pj(k, td):
        return {"player": [_player_meta(s, k)[:5], {"transaction_data": td}]}
    if tx["type"] == "trade":
        ta, tb = s.by_key[tx["a"]], s.by_key[tx["b"]]
        players = [pj(tx["pa"], [{"type": "trade", "source_type": "team", "source_team_key": ta["key"], "source_team_name": ta["name"],
                                  "destination_type": "team", "destination_team_key": tb["key"], "destination_team_name": tb["name"]}]),
                   pj(tx["pb"], [{"type": "trade", "source_type": "team", "source_team_key": tb["key"], "source_team_name": tb["name"],
                                  "destination_type": "team", "destination_team_key": ta["key"], "destination_team_name": ta["name"]}])]
        head = {"type": "trade", "status": "successful", "timestamp": str(tx["ts"]),
                "trader_team_key": ta["key"], "tradee_team_key": tb["key"]}
        if tx["ts"] % 2:   # some demo trades throw in a next-season draft pick, the way Yahoo lists one
            rnd = 3 + tx["ts"] % 7
            return {"transaction": [head, {"picks": _coll([{"pick": {"source_team_key": ta["key"], "destination_team_key": tb["key"],
                                                                    "original_team_key": ta["key"], "round": str(rnd)}}])},
                                    {"players": _coll(players)}]}
    else:
        t = s.by_key[tx["team"]]
        players = [pj(tx["add"], [{"type": "add", "source_type": "freeagents", "destination_type": "team",
                                   "destination_team_key": t["key"], "destination_team_name": t["name"]}]),
                   pj(tx["drop"], {"type": "drop", "source_type": "team", "source_team_key": t["key"],
                                   "source_team_name": t["name"], "destination_type": "waivers"})]
        head = {"type": "add/drop", "status": "successful", "timestamp": str(tx["ts"]), "faab_bid": str(tx["faab"])}
    return {"transaction": [head, {"players": _coll(players)}]}


# --------------------------------------------------------------------------- router

def get_raw(self, path):
    """Drop-in replacement for yff.Yahoo.get_raw that serves the fake league."""
    path = path.lstrip("/").split("?")[0]
    if path == "game/nfl":
        return _wrap(game=[{"game_key": gk(CUR_SEASON), "code": "nfl", "season": str(CUR_SEASON)}])
    m = re.fullmatch(r"games;game_codes=nfl;seasons=(\d+)", path)
    if m:
        yr = int(m.group(1))
        games = [{"game": [{"game_key": gk(yr)}]}] if FIRST_SEASON <= yr <= CUR_SEASON else []
        return _wrap(games=_coll(games))
    m = re.fullmatch(r"users;use_login=1/games;game_keys=(\d+)/leagues", path)
    if m:
        yr = int(m.group(1)) - 300 + 2000
        leagues = [{"league": [_league_meta(season_obj(yr))]}] if FIRST_SEASON <= yr <= CUR_SEASON else []
        return _wrap(users=_coll([{"user": [{"guid": "DEMO1"}, {"games": _coll([{"game": [{"game_key": gk(yr)}, {"leagues": _coll(leagues)}]}])}]}]))

    m = re.match(r"(league|team)/(\d+\.l\.\d+)(?:\.t\.(\d+))?(.*)$", path)
    if not m:
        raise _err(f"demo has no data for {path}")
    yr = _season_from_key(m.group(2))
    if not yr or not FIRST_SEASON <= yr <= CUR_SEASON:
        raise _err(f"demo has no league {m.group(2)}")
    s = season_obj(yr)
    rest = m.group(4)

    if m.group(1) == "team":
        t = s.by_key.get(f"{s.key}.t.{m.group(3)}")
        if not t:
            raise _err("no such team in demo")
        mm = re.match(r"/matchups(?:;weeks=([\d,]+))?", rest)
        if mm:
            wk = _weeks(mm.group(1)) if mm.group(1) else set(range(1, s.last_week + 1))
            gs = [g for g in s.games if t["key"] in (g["a"], g["b"]) and g["week"] in wk]
            return _wrap(team=[[{"team_key": t["key"]}, {"name": t["name"]}], {"matchups": _coll([_matchup(s, g) for g in gs])}])
        mr = re.match(r"/roster(?:;week=(\d+))?/players/stats;type=(week|season)", rest)
        if mr:
            week = int(mr.group(1)) if mr.group(1) else None
            if week is not None and not 1 <= week <= s.last_week:
                raise _err(f"demo has no roster for week {week}")
            lineup = s.week_roster[(t["key"], week or s.last_week)]
            ps = [_player_json(s, k, week if mr.group(2) == "week" else None, slot) for slot, k in lineup]
            return _wrap(team=[[{"team_key": t["key"]}, {"name": t["name"]}],
                               {"roster": {"coverage_type": "week", "week": str(week or s.last_week), "0": {"players": _coll(ps)}}}])
        raise _err(f"demo has no data for {path}")

    meta = _league_meta(s)
    if rest == "/settings":
        return _settings(s)
    if rest == "/teams":
        return _wrap(league=[meta, {"teams": _coll([_team(s, t) for t in s.teams])}])
    if rest == "/standings":
        teams = []
        for t in sorted(s.teams, key=lambda t: s.rank[t["key"]]):
            r = s.rec[t["key"]]
            n = r["w"] + r["l"] + r["t"]
            kind, run = s.streak(t["key"])
            seeded = s.finished and s.seed[t["key"]] <= s.num_playoff
            teams.append(_team(s, t, [{"clinched_playoffs": 1} if seeded else {}, {"team_standings": {
                "rank": str(s.rank[t["key"]]), "points_for": f"{r['pf']:.2f}", "points_against": f"{r['pa']:.2f}",
                "outcome_totals": {"wins": str(r["w"]), "losses": str(r["l"]), "ties": r["t"],
                                   "percentage": f"{(r['w'] + r['t'] / 2) / n:.3f}" if n else "0"},
                "streak": {"type": kind, "value": str(run)},
                **({"playoff_seed": str(s.seed[t["key"]])} if seeded else {})}}]))
        return _wrap(league=[meta, {"standings": [{"teams": _coll(teams)}]}])
    ms = re.fullmatch(r"/scoreboard(?:;week=(\d+))?", rest)
    if ms:
        week = int(ms.group(1)) if ms.group(1) else s.last_week
        gs = [g for g in s.games if g["week"] == week]
        return _wrap(league=[meta, {"scoreboard": {"0": {"matchups": _coll([_matchup(s, g) for g in gs])}, "week": str(week)}}])
    mt = re.fullmatch(r"/teams/matchups;weeks=([\d,]+)", rest)
    if mt:
        wk = _weeks(mt.group(1))
        out = []
        for t in s.teams:
            gs = [g for g in s.games if t["key"] in (g["a"], g["b"]) and g["week"] in wk]
            out.append(_team(s, t, [{"matchups": _coll([_matchup(s, g) for g in gs])}]))
        return _wrap(league=[meta, {"teams": _coll(out)}])
    if rest == "/draftresults":
        order = list(s.teams)
        picks, n = [], 0
        for rd in range(1, len(SLOTS) + 1):
            seq = order if rd % 2 else order[::-1]
            for t in seq:
                n += 1
                picks.append({"draft_result": {"pick": n, "round": rd, "team_key": t["key"],
                                               "player_key": s.opening[t["key"]][rd - 1]}})
        return _wrap(league=[meta, {"draft_results": _coll(picks)}])
    mp = re.fullmatch(r"/players;player_keys=([^/]+)", rest)
    if mp:
        keys = [k for k in mp.group(1).split(",") if k in s.players]
        return _wrap(league=[meta, {"players": _coll([_player_json(s, k) for k in keys])}])
    mp = re.fullmatch(r"/players((?:;[^/]*)?)/stats;type=(week|season)(?:;week=(\d+))?", rest)
    if mp:
        f = dict(x.split("=", 1) for x in mp.group(1).split(";") if "=" in x)
        week = int(mp.group(3)) if mp.group(3) else None
        status = f.get("status", "A")
        owned = [k for t in s.teams for k in s.final_roster[t["key"]]]
        if status in ("A", "FA", "W"):
            keys = sorted(s.free_agents, key=lambda k: -s.players[k]["base"])
        elif status == "T":
            keys = owned
        else:
            keys = sorted(s.free_agents, key=lambda k: -s.players[k]["base"]) + owned
        pos = f.get("position")
        if pos:
            ok = {"W/R/T": {"WR", "RB", "TE"}}.get(pos, {pos})
            keys = [k for k in keys if ok & set(s.players[k]["elig"])]
        q = f.get("search", "").lower().replace("%20", " ")
        if q:
            keys = [k for k in keys if q in s.players[k]["name"].lower()]
        start, count = int(f.get("start", 0)), int(f.get("count", 25))
        return _wrap(league=[meta, {"players": _coll([_player_json(s, k, week) for k in keys[start:start + count]])}])
    mx = re.fullmatch(r"/transactions((?:;[^/]*)?)", rest)
    if mx:
        f = dict(x.split("=", 1) for x in mx.group(1).split(";") if "=" in x)
        txs = sorted(s.tx, key=lambda t: -t["ts"])  # Yahoo lists the newest first
        types = f.get("types")
        if types:
            want = set(types.split(","))
            txs = [t for t in txs if t["type"] == "trade" and "trade" in want
                   or t["type"] == "add/drop" and want & {"add", "drop", "add/drop"}]
        start = int(f.get("start", 0))
        txs = txs[start:start + int(f["count"])] if f.get("count") else txs[start:]
        return _wrap(league=[meta, {"transactions": _coll([_tx_json(s, t) for t in txs])}])
    raise _err(f"demo has no data for {path}")


def _err(msg):
    import yff
    return yff.YffError(msg)


# --------------------------------------------------------------------------- demo lore and cache versions

DEMO_LORE_VERSION = 2  # 2: sample manager details (nicknames, favorite teams, running jokes)
DEMO_MANAGERS = {
    "DEMO1": {"nickname": "The Commish", "favorite_team": "Dolphins",
              "bits": ["Still talks about the 2015 title", "Sets his lineup one minute before kickoff, every week"]},
    "DEMO7": {"display_name": "Tony", "nickname": "Big Tony", "favorite_team": "Cowboys",
              "bits": ["Starts a kicker on bye at least once a year", "Treats every trade offer like a scam"]},
    "DEMO9": {"nickname": "Waiver Jeff", "favorite_team": "Bills",
              "bits": ["Has never met a waiver claim he didn't like", "Still waiting on that one trade to work out"]},
    "DEMO12": {"nickname": "Special K", "favorite_team": "Eagles",
               "bits": ["Swears his team is one move away", "Asks for a rules review after every loss"]},
}


def default_lore():
    """The demo's lore: the Plate since 2019, this season's purse ($100 x 12 teams, paid 700/400/100) and a few
    managers' nicknames, favorite teams and running jokes. Money only ever exists for the current season."""
    return {"trophy_name": "", "sacko_name": "The Plate",
            "plate": {"since": 2019},
            "money": {"seasons": {str(CUR_SEASON): {"buy_in": 100, "payouts": [700, 400, 100]}}},
            "managers": json.loads(json.dumps(DEMO_MANAGERS)),
            "demo": True, "demo_lore_version": DEMO_LORE_VERSION}


def ensure_lore(path):
    """Write the demo lore file if it doesn't exist yet; an older demo file gets the sample manager details
    added (managers already there are left alone). Never touches the real league_lore.json."""
    data = None
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict) or not data.get("demo") or data.get("demo_lore_version", 1) >= DEMO_LORE_VERSION:
            return
        ms = data.setdefault("managers", {})
        for pid, m in DEMO_MANAGERS.items():
            ms.setdefault(pid, json.loads(json.dumps(m)))
        data["demo_lore_version"] = DEMO_LORE_VERSION
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data if data is not None else default_lore(), f, indent=2)
    os.replace(tmp, path)


def check_history_cache(path):
    """Throw away a demo history cache built by an older demo; leave a stamped empty one in its place."""
    data = None
    if os.path.exists(path):
        try:
            with open(path) as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = None
    if isinstance(data, dict) and data.get("_demo_version") == DEMO_VERSION:
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"_demo_version": DEMO_VERSION}, f)
    os.replace(tmp, path)
    return data is not None
