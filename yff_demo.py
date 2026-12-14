"""
yff_demo.py - a made-up Yahoo fantasy league for trying the app before Yahoo approves API access.

12 seasons (2015-2026), 10 managers, team names change every year, one manager leaves and is
replaced, 14-week regular season + 2-week 4-team playoff. Answers the same API paths as Yahoo,
in Yahoo's JSON shape, so the real code runs unchanged. Nothing here is real.
"""

import random
import re

FIRST_SEASON, CUR_SEASON, CUR_WEEK = 2015, 2026, 14
REG_WEEKS, END_WEEK = 14, 16
LEAGUE_NAME = "Demo League (fake data)"

MANAGERS = [  # guid, nickname, skill (avg points), seasons active
    ("DEMO1", "Dan", 118, None), ("DEMO2", "Mike", 114, None), ("DEMO3", "Steve", 103, None),
    ("DEMO4", "Rob", 110, None), ("DEMO5", "Chris", 106, None), ("DEMO6", "Joe", 101, None),
    ("DEMO7", "Tony", 112, None), ("DEMO8", "Matt", 99, None), ("DEMO9", "Jeff", 108, None),
    ("DEMO10", "Nick", 104, (2015, 2018)), ("DEMO11", "Alex", 109, (2019, 2026)),
]
OLD_NICK = {("DEMO2", y): "Mikey" for y in range(2015, 2019)}  # display name changed in 2019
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
SLOTS = ["QB", "RB", "RB", "WR", "WR", "TE", "W/R/T", "K", "DEF", "BN", "BN", "BN", "BN", "BN", "BN"]


def gk(season):
    return str(300 + season - 2000)  # fake game keys, e.g. 2026 -> "326"


def lkey(season):
    return f"{gk(season)}.l.{77000 + season}"


def _members(season):
    return [m for m in MANAGERS if not m[3] or m[3][0] <= season <= m[3][1]]


def _round_robin(n):
    ids = list(range(n))
    rounds = []
    for _ in range(n - 1):
        rounds.append([(ids[i], ids[n - 1 - i]) for i in range(n // 2)])
        ids = [ids[0]] + [ids[-1]] + ids[1:-1]
    return rounds


class Season:
    def __init__(self, season):
        rnd = random.Random(season * 7919)
        self.season = season
        self.key = lkey(season)
        self.finished = season < CUR_SEASON
        self.last_week = END_WEEK if self.finished else CUR_WEEK
        mem = _members(season)
        rnd.shuffle(mem)
        names = rnd.sample(TEAM_WORDS, len(mem))
        self.teams = []
        for i, (guid, nick, skill, _) in enumerate(mem):
            self.teams.append({"key": f"{self.key}.t.{i + 1}", "id": str(i + 1), "guid": guid,
                               "nick": OLD_NICK.get((guid, season), nick), "skill": skill,
                               "name": names[i], "moves": rnd.randint(3, 40), "trades": rnd.randint(0, 4)})
        self.by_key = {t["key"]: t for t in self.teams}
        n = len(self.teams)
        rr = _round_robin(n)
        self.games = []  # dict(week, a, b, ap, bp, playoffs, consolation, final)
        for w in range(1, REG_WEEKS + 1):
            for i, j in rr[(w - 1) % len(rr)]:
                self._play(rnd, w, self.teams[i], self.teams[j])
        # standings after regular season
        rec = self._records(lambda g: not g["playoffs"] and not g["consolation"])
        order = sorted(self.teams, key=lambda t: (-rec[t["key"]]["w"], -rec[t["key"]]["pf"]))
        self.rank = {t["key"]: i + 1 for i, t in enumerate(order)}
        if self.last_week > REG_WEEKS:  # playoffs: 1v4, 2v3, then final; others play consolation
            s1 = self._play(rnd, 15, order[0], order[3], playoffs=True)
            s2 = self._play(rnd, 15, order[1], order[2], playoffs=True)
            for k in range(4, n - 1, 2):
                self._play(rnd, 15, order[k], order[k + 1], consolation=True)
            w1, l1 = s1
            w2, l2 = s2
            champ, runner = self._play(rnd, 16, w1, w2, playoffs=True)
            third, fourth = self._play(rnd, 16, l1, l2, consolation=True)
            for k in range(4, n - 1, 2):
                self._play(rnd, 16, order[k], order[k + 1], consolation=True)
            for r, t in enumerate([champ, runner, third, fourth], 1):
                self.rank[t["key"]] = r
        self.rec = self._records(lambda g: not g["playoffs"] and not g["consolation"])
        # fake players: 15 per team + a free-agent pool
        self.players = {}
        self.roster = {}
        pid = season * 1000
        for t in self.teams:
            self.roster[t["key"]] = []
            for slot in SLOTS:
                pid += 1
                pos = slot if slot not in ("BN", "W/R/T") else rnd.choice(["RB", "WR", "WR", "TE", "QB"])
                self.players[f"{gk(season)}.p.{pid}"] = self._player(rnd, pid, pos, t["name"])
                self.roster[t["key"]].append((slot, f"{gk(season)}.p.{pid}"))
        self.free_agents = []
        for _ in range(120):
            pid += 1
            k = f"{gk(season)}.p.{pid}"
            self.players[k] = self._player(rnd, pid, rnd.choice(["QB", "RB", "RB", "WR", "WR", "WR", "TE", "K", "DEF"]), None)
            self.free_agents.append(k)
        self.free_agents.sort(key=lambda k: -self.players[k]["season_pts"])

    def _player(self, rnd, pid, pos, owner):
        if pos == "DEF":
            name = f"{rnd.choice(NFL)} Defense"
        else:
            name = f"{rnd.choice(FIRST)} {rnd.choice(LAST)}"
        base = {"QB": 18, "RB": 12, "WR": 11, "TE": 8, "K": 8, "DEF": 7}[pos]
        return {"pid": pid, "name": name, "pos": pos, "team": rnd.choice(NFL), "owner": owner,
                "base": (b := base * rnd.uniform(0.4, 1.4)), "season_pts": round(b * min(self.last_week, REG_WEEKS), 2)}

    def _play(self, rnd, week, a, b, playoffs=False, consolation=False):
        ap = round(max(55, rnd.gauss(a["skill"], 19)), 2)
        bp = round(max(55, rnd.gauss(b["skill"], 19)), 2)
        if rnd.random() < 0.004:
            bp = ap  # the occasional tie
        final = self.finished or week < CUR_WEEK
        self.games.append({"week": week, "a": a["key"], "b": b["key"], "ap": ap, "bp": bp,
                           "playoffs": playoffs, "consolation": consolation, "final": final,
                           "proj_a": round(a["skill"] + rnd.uniform(-8, 8), 2),
                           "proj_b": round(b["skill"] + rnd.uniform(-8, 8), 2)})
        if not final:
            return a, b
        return (a, b) if ap >= bp else (b, a)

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
            "start_week": "1", "end_week": str(END_WEEK), "current_week": str(s.last_week if not s.finished else END_WEEK),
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
    status = "postevent" if g["final"] else "midevent"
    win = g["a"] if g["ap"] > g["bp"] else g["b"] if g["bp"] > g["ap"] else None
    return {"matchup": {
        "week": str(g["week"]), "status": status, "is_playoffs": "1" if g["playoffs"] else "0",
        "is_consolation": "1" if g["consolation"] else "0", "is_tied": 1 if g["final"] and not win else 0,
        **({"winner_team_key": win} if g["final"] and win else {}),
        "0": {"teams": _coll([
            _team(s, a, [{"team_points": {"coverage_type": "week", "week": str(g["week"]), "total": str(g["ap"] if g["final"] or g["week"] == CUR_WEEK else 0)}},
                         {"team_projected_points": {"total": str(g["proj_a"])}}]),
            _team(s, b, [{"team_points": {"coverage_type": "week", "week": str(g["week"]), "total": str(g["bp"] if g["final"] or g["week"] == CUR_WEEK else 0)}},
                         {"team_projected_points": {"total": str(g["proj_b"])}}]),
        ])}}}


def _player_json(s, key, week=None, slot=None):
    p = s.players[key]
    rnd = random.Random(f"{key}-{week}")
    pts = round(max(0, rnd.gauss(p["base"], p["base"] * 0.45)), 2) if week else round(p["base"] * min(s.last_week, REG_WEEKS), 2)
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
    meta = [{"player_key": key}, {"player_id": str(p["pid"])}, {"name": {"full": p["name"]}},
            {"editorial_team_abbr": p["team"]}, {"display_position": p["pos"]}]
    extra = [{"player_stats": {"0": {"coverage_type": "week" if week else "season"}, "stats": stats},
              "player_points": {"coverage_type": "week" if week else "season", "total": str(pts)}}]
    if slot:
        extra.insert(0, {"selected_position": [{"coverage_type": "week"}, {"position": slot}]})
    if p["owner"] is None:
        extra.append({"ownership": {"ownership_type": "freeagents"}})
    return {"player": [meta] + extra}


def _settings(s):
    return _wrap(league=[_league_meta(s), {"settings": [{
        "playoff_start_week": "15",
        "roster_positions": [{"roster_position": {"position": p, "count": SLOTS.count(p)}} for p in dict.fromkeys(SLOTS)],
        "stat_categories": {"stats": [{"stat": {"stat_id": int(i), "name": n, "display_name": n}} for i, n, _ in STATS]},
        "stat_modifiers": {"stats": [{"stat": {"stat_id": int(i), "value": str(v)}} for i, _, v in STATS]},
    }]}])


def _weeks(arg):
    return {int(w) for w in arg.split(",") if w.strip().isdigit()}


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
            ps = [_player_json(s, k, week, slot) for slot, k in s.roster[t["key"]]]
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
            teams.append(_team(s, t, [{"team_standings": {
                "rank": str(s.rank[t["key"]]), "points_for": f"{r['pf']:.2f}", "points_against": f"{r['pa']:.2f}",
                "outcome_totals": {"wins": str(r["w"]), "losses": str(r["l"]), "ties": r["t"],
                                   "percentage": f"{(r['w'] + r['t'] / 2) / n:.3f}" if n else "0"},
                "streak": {"type": "win", "value": "1"},
                **({"playoff_seed": str(s.rank[t["key"]])} if s.rank[t["key"]] <= 4 else {})}}]))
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
                                               "player_key": s.roster[t["key"]][rd - 1][1]}})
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
        if status in ("A", "FA", "W"):
            keys = s.free_agents
        elif status == "T":
            keys = [k for t in s.teams for _, k in s.roster[t["key"]]]
        else:
            keys = s.free_agents + [k for t in s.teams for _, k in s.roster[t["key"]]]
        pos = f.get("position")
        if pos:
            ok = {"W/R/T": {"WR", "RB", "TE"}}.get(pos, {pos})
            keys = [k for k in keys if s.players[k]["pos"] in ok]
        q = f.get("search", "").lower().replace("%20", " ")
        if q:
            keys = [k for k in keys if q in s.players[k]["name"].lower()]
        start, count = int(f.get("start", 0)), int(f.get("count", 25))
        return _wrap(league=[meta, {"players": _coll([_player_json(s, k, week) for k in keys[start:start + count]])}])
    mx = re.fullmatch(r"/transactions((?:;[^/]*)?)", rest)
    if mx:
        f = dict(x.split("=", 1) for x in mx.group(1).split(";") if "=" in x)
        rnd = random.Random(yr)
        txs = []
        for i in range(int(f.get("count", 25))):
            t = rnd.choice(s.teams)
            add, drop = rnd.choice(s.free_agents), rnd.choice(s.roster[t["key"]])[1]
            ts = 1600000000 + (yr - 2020) * 31536000 + i * 86400 * 3
            pj = lambda k, td: {"player": [[{"player_key": k}, {"name": {"full": s.players[k]["name"]}},
                                            {"editorial_team_abbr": s.players[k]["team"]},
                                            {"display_position": s.players[k]["pos"]}], {"transaction_data": td}]}
            txs.append({"transaction": [{"type": "add/drop", "status": "successful", "timestamp": str(ts),
                                         "faab_bid": str(rnd.randint(0, 30))},
                                        {"players": _coll([pj(add, [{"type": "add", "source_type": "freeagents", "destination_type": "team", "destination_team_name": t["name"]}]),
                                                           pj(drop, {"type": "drop", "source_type": "team", "source_team_name": t["name"], "destination_type": "waivers"})])}]})
        types = f.get("types")
        if types and "add" not in types and "drop" not in types:
            txs = []
        return _wrap(league=[meta, {"transactions": _coll(txs)}])
    raise _err(f"demo has no data for {path}")


def _err(msg):
    import yff
    return yff.YffError(msg)
