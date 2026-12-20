"""Keepers, worked out from data the player download already saves: every season's draft and every week's rosters.

Yahoo puts keepers into the draft at the round they cost, so a keeper is a player a manager "drafted" who was
already on that manager's roster at the end of the previous season. The league's rules (Legacy's):
  - two keepers a year;
  - the first year a player is kept he costs the round he was drafted the year before, the next year one round
    earlier, the year after that two rounds earlier; three years at most;
  - a 1st-rounder can be kept once (in the 1st), then goes back into the pool;
  - an undrafted pickup costs a 10th;
  - two keepers costing the same round, or a keeper whose round was traded away, use the next earlier round
    (so the round used can be one earlier than the cost; the draft shows the round actually used).
Players match across seasons by Yahoo's player id (the number after ".p."; the game part changes every year).
"""

from collections import defaultdict

MAX_KEEPERS = 2
MAX_YEARS = 3
UNDRAFTED_ROUND = 10


def pid_of(player_key):
    return str(player_key or "").rsplit(".p.", 1)[-1]


def _started(p):
    return (p.get("slot") or "BN") not in ("BN", "IR", "IR+", "NA")


class Keepers:
    def __init__(self, lg, rosters=None):
        self.lg = lg
        self.rc = rosters if rosters is not None else lg.rosters
        self.seasons = sorted((s for s in lg.h.get("seasons") or []), key=lambda s: int(s["season"]))
        self.owner = {}   # team key -> manager pid
        for p in lg.h["people"]:
            for t in p["teams"]:
                self.owner[t["team_key"]] = p["id"]

    # ---- the saved data, per season
    def draft(self, s):
        return self.rc.extra(s["league_key"], "draft") or []

    def _weeks(self, s):
        return self.rc.weeks(s["league_key"])

    def final_rosters(self, s):
        """manager pid -> {player id: player} on his last saved roster of the season."""
        out = {}
        weeks = self._weeks(s)
        for w in reversed(weeks):
            for tk, players in self.rc.week(s["league_key"], w).items():
                m = self.owner.get(tk)
                if m and m not in out:
                    out[m] = {pid_of(p["key"]): p for p in players}
            if len(out) >= int(s.get("num_teams") or 0):
                break
        return out

    def flagged(self, s):
        """Yahoo's own keeper marks from the season's first saved week: {manager: {player id: player}}, or None
        when the saved rosters carry no marks (saved before 1.18, or Yahoo sent none for that season)."""
        weeks = self._weeks(s)
        if not weeks:
            return None
        known, out = False, defaultdict(dict)
        for tk, players in self.rc.week(s["league_key"], weeks[0]).items():
            m = self.owner.get(tk)
            for p in players:
                if p.get("keeper") is not None:
                    known = True
                if p.get("keeper") and m:
                    out[m][pid_of(p["key"])] = p
        return dict(out) if known and out else None

    def season_points(self, s):
        """(manager pid, player id) -> [points on his roster, points started], regular season."""
        pts = defaultdict(lambda: [0.0, 0.0])
        reg = int(s.get("reg_weeks") or 0) or 99
        for w in self._weeks(s):
            if w > reg:
                continue
            for tk, players in self.rc.week(s["league_key"], w).items():
                m = self.owner.get(tk)
                for p in players:
                    k = pts[(m, pid_of(p["key"]))]
                    k[0] += p.get("pts") or 0
                    if _started(p):
                        k[1] += p.get("pts") or 0
        return pts

    # ---- the report
    def build(self):
        seasons, missing = [], []
        prev = None
        streak = {}   # (manager, player id) -> (years kept in a row, base round of the first keep)
        drafted_round = {}  # season -> {player id: round}
        for s in self.seasons:
            y = int(s["season"])
            picks = self.draft(s)
            drafted_round[y] = {pid_of(p["player_key"]): p["round"] for p in picks if p.get("player_key")}
            if not picks or not self._weeks(s):
                missing.append(y)
            if prev is None or not picks:
                prev, streak = s, {}
                continue
            ends = self.final_rosters(prev)
            if not ends:
                prev, streak = s, {}
                continue
            pts = self.season_points(s)
            marks = self.flagged(s)
            by_team = defaultdict(list)
            if marks:
                # Yahoo says who was kept; the draft says the round each one took up
                rnd = {(self.owner.get(p.get("team_key")), pid_of(p.get("player_key"))): p for p in picks}
                for m, ps in marks.items():
                    for k, pl in ps.items():
                        by_team[m].append(rnd.get((m, k)) or {"round": None, "player_key": pl["key"], "team_key": None})
                        ends.setdefault(m, {}).setdefault(k, pl)
            else:
                for p in picks:
                    m = self.owner.get(p.get("team_key"))
                    if m and pid_of(p.get("player_key")) in (ends.get(m) or {}):
                        by_team[m].append(p)
            kept, new_streak = [], {}
            py = int(prev["season"])
            for m, cand in by_team.items():
                def expect(p):
                    k = pid_of(p["player_key"])
                    yrs, base = streak.get((m, k), (0, None))
                    if yrs == 0:
                        base = drafted_round.get(py, {}).get(k) or UNDRAFTED_ROUND
                    return yrs, base, max(1, base - yrs)
                # more than two of last year's players re-drafted: the keepers are the ones sitting at their cost
                cand.sort(key=lambda p: (abs((p["round"] or 99) - expect(p)[2]) > 1, abs((p["round"] or 99) - expect(p)[2]), p["round"] or 99))
                for p in cand[:MAX_KEEPERS]:
                    k = pid_of(p["player_key"])
                    yrs, base, cost = expect(p)
                    player = ends[m][k]
                    got = pts.get((m, k), [0.0, 0.0])
                    note = []
                    if p["round"] is not None and p["round"] < cost:
                        note.append(f"used {_an(p['round'])} {_ord(p['round'])} for {_an(cost)} {_ord(cost)}-round cost (a traded pick, or two keepers in one round)")
                    if yrs >= MAX_YEARS:
                        note.append("kept more than 3 years in a row")
                    if base == 1 and yrs >= 1:
                        note.append("a 1st-rounder kept a second time")
                    kept.append({"manager": m, "player": player["name"], "pos": player.get("pos") or "", "player_id": k,
                                 "round": p["round"], "cost": cost, "year": yrs + 1, "base": base,
                                 "pts": round(got[0], 2), "pts_started": round(got[1], 2), "note": "; ".join(note)})
                    new_streak[(m, k)] = (yrs + 1, base)
            kept.sort(key=lambda x: (x["round"] or 99, self.lg.name(x["manager"])))
            seasons.append({"season": y, "keepers": kept, "source": "yahoo" if marks else "estimated"})
            streak, prev = new_streak, s
        options = self.options(streak, drafted_round)
        return {"rules": {"keepers": MAX_KEEPERS, "years": MAX_YEARS, "undrafted_round": UNDRAFTED_ROUND},
                "estimated": [x["season"] for x in seasons if x["source"] == "estimated"],
                "seasons": seasons, "options": options, "missing": missing, **self.summaries(seasons)}

    def options(self, streak, drafted_round):
        """Next year's choices: everyone on each manager's latest roster, what he'd cost and whether he can be kept."""
        if not self.seasons:
            return None
        s = self.seasons[-1]
        y = int(s["season"])
        ends = self.final_rosters(s)
        if not ends:
            return None
        pts = self.season_points(s)
        out = []
        for m, players in ends.items():
            rows = []
            for k, p in players.items():
                yrs, base = streak.get((m, k), (0, None))
                if yrs == 0:
                    base = drafted_round.get(y, {}).get(k) or UNDRAFTED_ROUND
                cost = max(1, base - yrs)
                why = ""
                if yrs >= MAX_YEARS:
                    why = "already kept 3 years"
                elif base == 1 and yrs >= 1:
                    why = "1st-rounder already kept once"
                got = pts.get((m, k), [0.0, 0.0])
                rows.append({"player": p["name"], "pos": p.get("pos") or "", "player_id": k, "cost": cost,
                             "years_kept": yrs, "eligible": not why, "why": why,
                             "drafted": drafted_round.get(y, {}).get(k), "pts": round(got[0], 2)})
            rows.sort(key=lambda r: (not r["eligible"], -r["pts"]))
            out.append({"manager": m, "players": rows})
        out.sort(key=lambda r: self.lg.name(r["manager"]))
        return {"for_season": y + 1, "from_season": y, "managers": out}

    def summaries(self, seasons):
        allk = [dict(k, season=s["season"]) for s in seasons for k in s["keepers"]]
        best = sorted(allk, key=lambda k: -k["pts"])[:10]
        bargains = sorted((k for k in allk if (k["round"] or 0) >= 6), key=lambda k: -k["pts"])[:10]
        busts = sorted((k for k in allk if (k["round"] or 99) <= 4), key=lambda k: k["pts"])[:10]
        times = defaultdict(list)
        for k in allk:
            times[(k["player_id"], k["player"])].append(k)
        most = sorted(({"player": n, "pos": v[0]["pos"], "times": len(v), "managers": sorted({x["manager"] for x in v}),
                        "seasons": sorted(x["season"] for x in v)} for (i, n), v in times.items()),
                      key=lambda r: (-r["times"], r["player"]))[:10]
        per = defaultdict(list)
        for k in allk:
            per[k["manager"]].append(k)
        mgr = sorted(({"manager": m, "keepers": len(v), "pts": round(sum(x["pts"] for x in v), 1),
                       "avg": round(sum(x["pts"] for x in v) / len(v), 1),
                       "best": max(v, key=lambda x: x["pts"])} for m, v in per.items()), key=lambda r: -r["avg"])
        return {"best": best, "bargains": bargains, "busts": busts, "most_kept": most, "by_manager": mgr}


def _an(n):
    return "an" if int(n) in (8, 11, 18) or 80 <= int(n) < 90 else "a"


def _ord(n):
    n = int(n)
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"
