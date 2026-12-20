"""Keepers, from Yahoo's own keeper marks on each season's first-week rosters, checked against the league's rules.

Nothing is guessed. Seasons start at the league's first keeper season (set on the Keepers page); a season
without Yahoo's marks, or a keeper that breaks a rule, shows up under problems so it can be fixed.
Legacy's rules:
  - two keepers a year;
  - the first year a player is kept he costs the round he was drafted the year before, the next year one round
    earlier, the year after that two rounds earlier; three years at most;
  - a 1st-rounder can be kept once (in the 1st), then goes back into the pool;
  - an undrafted pickup costs a 10th (a 7th in 2024, the first keeper year);
  - a kept player traded to another team keeps his keeper years and cost there;
  - two keepers costing the same round, or a keeper whose round was traded away, use the next earlier round,
    so a keeper can sit in an earlier round than his cost, never a later one. A keeper moved up that way counts
    down from the round he moved to the next year (Bowers: a 10th moved to a 9th in 2025, so an 8th in 2026);
    one put in an earlier round for no such reason keeps counting from his cost.
Traded draft picks come from Yahoo's trades (yff_picks), checked against each draft.
Players match across seasons by Yahoo's player id (the number after ".p."; the game part changes every year).
"""

from collections import defaultdict

import yff_picks

MAX_KEEPERS = 2
MAX_YEARS = 3
UNDRAFTED_ROUND = 10
UNDRAFTED_BY_SEASON = {2024: 7}   # Legacy's first keeper year: an undrafted pickup cost a 7th; a 10th since


def undrafted_round(season):
    """The round an undrafted pickup costs when kept in `season`."""
    return UNDRAFTED_BY_SEASON.get(int(season), UNDRAFTED_ROUND)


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
    def build(self, since=None):
        """Keepers from Yahoo's own marks only, for seasons from `since` (the league's first keeper season) on.
        Nothing is guessed: a season without Yahoo's marks, or a keeper that breaks the rules, is listed under
        problems so it can be fixed."""
        seasons, problems = [], []
        pk = yff_picks.Picks(self)
        # player id -> (years kept in a row, base round of the first keep). Keyed by the player, not the team:
        # a kept player traded to another team keeps his keeper years and cost there.
        streak = {}
        drafted_round = {}   # season -> {player id: round}
        drafted_at = {}
        for s in self.seasons:
            y = int(s["season"])
            picks = self.draft(s)
            drafted_round[y] = {pid_of(p["player_key"]): p["round"] for p in picks if p.get("player_key")}
            drafted_at[y] = defaultdict(list)   # every pick of the player in that draft, to show where a cost came from
            for p in picks:
                if p.get("player_key"):
                    drafted_at[y][pid_of(p["player_key"])].append({"round": p["round"], "pick": p.get("pick"), "by": self.owner.get(p.get("team_key"))})
            if since is None or y < int(since):
                continue
            marks = self.flagged(s)
            if not picks:
                problems.append({"season": y, "text": f"No {y} draft results are saved. Click Get keeper data from Yahoo to fetch them."})
            if not marks:
                if not self.rc.extra(s["league_key"], "keepers_checked"):
                    t = f"Yahoo's keeper marks for {y} aren't saved yet. Click Get keeper data from Yahoo."
                elif y == int(since):
                    t = (f"Yahoo has no keepers marked in {y}. If {y} was the league's first draft, change "
                         f"Keepers started in (top right) to {y + 1}.")
                else:
                    t = f"Yahoo has no keepers marked in {y}."
                problems.append({"season": y, "text": t})
                seasons.append({"season": y, "keepers": [], "ok": False})
                streak = {}
                continue
            pts = self.season_points(s)
            rnd = {(self.owner.get(p.get("team_key")), pid_of(p.get("player_key"))): p for p in picks}
            kept, new_streak = [], {}
            for m, ps in marks.items():
                if len(ps) > MAX_KEEPERS:
                    problems.append({"season": y, "manager": m, "text": f"{self.lg.name(m)} has {len(ps)} players marked as keepers in {y} (the limit is {MAX_KEEPERS})."})
                for k, pl in ps.items():
                    pick = rnd.get((m, k))
                    yrs, base, orig = streak.get(k, (0, None, None))
                    if yrs == 0:
                        base = orig = drafted_round.get(y - 1, {}).get(k) or undrafted_round(y)
                    cost = max(1, base - yrs)
                    got = pts.get((m, k), [0.0, 0.0])
                    note, bad = [], []
                    r = pick["round"] if pick else None
                    if pick is None:
                        bad.append(f"{pl['name']} is marked as {self.lg.name(m)}'s keeper in {y} but isn't in that team's draft results")
                    elif r > cost:
                        bad.append(f"{self.lg.name(m)} kept {pl['name']} in the {_ord(r)} in {y}, but the rules say {_an(cost)} {_ord(cost)} or earlier")
                    if yrs >= MAX_YEARS:
                        bad.append(f"{self.lg.name(m)} kept {pl['name']} a {_ord(yrs + 1)} year in a row in {y} (the limit is {MAX_YEARS})")
                    if orig == 1 and yrs >= 1:
                        bad.append(f"{self.lg.name(m)} kept {pl['name']}, a 1st-rounder, a second time in {y}")
                    for t in bad:
                        problems.append({"season": y, "manager": m, "text": t + "."})
                    kept.append({"manager": m, "player": pl["name"], "pos": pl.get("pos") or "", "player_id": k,
                                 "round": r, "cost": cost, "year": yrs + 1, "base": base,
                                 "pts": round(got[0], 2), "pts_started": round(got[1], 2),
                                 "note": "; ".join(note), "problem": "; ".join(bad),
                                 "drafted_before": drafted_at.get(y - 1, {}).get(k, [])})
                    new_streak[k] = (yrs + 1, base, orig)
            # moved up a round for a traded pick or a doubled-up round: next year counts down from where he went
            for k, r in self._explain_early(pk, y, kept).items():
                n, _, o = new_streak[k]
                new_streak[k] = (n, r + n - 1, o)
            # keeping nobody, or one, is allowed: a note on the season, not a problem
            teams = {self.owner[t] for t in self.owner if t.startswith(s["league_key"] + ".t.")}
            none_ = sorted(teams - set(marks), key=self.lg.name)
            one = sorted((m for m, ps in marks.items() if len(ps) == 1), key=self.lg.name)
            kept.sort(key=lambda x: (x["round"] or 99, self.lg.name(x["manager"])))
            seasons.append({"season": y, "keepers": kept, "ok": True, "kept_none": none_, "kept_one": one})
            streak = new_streak
        picks = pk.report(since) if since is not None else None
        nxt = picks["next"] if picks else None
        if picks:
            problems += picks["problems"]
            for x in picks["needs_trades"]:
                err = pk.trades_error(x + 1)
                problems.append({"season": x + 1, "text": f"Traded picks for the {x + 1} draft ({x}'s trades) aren't saved yet. " + (
                    f"The last try failed: {err}" if err else "Click Get keeper data from Yahoo.")})
        last_ok = bool(seasons) and seasons[-1]["ok"]
        options = self.options(streak, drafted_round, nxt) if last_ok else None
        if picks:
            refetch = sorted(int(y) for y, v in picks["debug"].items() if v["bad"])
            picks = {"moves": picks["moves"], "needs_trades": sorted(set(picks["needs_trades"]) | set(refetch)), "debug": picks["debug"],
                     "next": {k: v for k, v in nxt.items() if k not in ("holder", "held")} if nxt else None}
        return {"rules": {"keepers": MAX_KEEPERS, "years": MAX_YEARS, "undrafted_round": UNDRAFTED_ROUND,
                          "undrafted_by_season": {str(k): v for k, v in UNDRAFTED_BY_SEASON.items()}},
                "since": since, "seasons_all": [int(x["season"]) for x in self.seasons],
                "seasons": seasons, "options": options, "problems": problems,
                "needs_marks": [x["season"] for x in seasons if not x["ok"]], "picks": picks, **self.summaries([x for x in seasons if x["ok"]])}

    def _explain_early(self, pk, y, kept):
        """A note on each keeper sitting in an earlier round than his cost: his pick was traded, or his other
        keeper took that round (both fine), or he used an earlier pick than he had to. Returns {player id: round}
        for the keepers moved up for one of the fine reasons."""
        held, moved = pk.held(y), {}
        by = defaultdict(list)
        for k in kept:
            by[k["manager"]].append(k)
        for m, ks in by.items():
            h = held.get(m)
            exp = pk.expected(h, [k["cost"] for k in ks]) if h else None
            act = sorted((k["round"] for k in ks if k["round"]), reverse=True)
            for k in ks:
                r, c = k["round"], k["cost"]
                if not r or r >= c:
                    continue
                if not h:
                    t = f"used {_an(r)} {_ord(r)} for {_an(c)} {_ord(c)}-round cost (a traded pick, or two keepers in one round)"
                elif not h.get(c):
                    to = pk.taker(y, m, c)
                    t = f"his {_ord(c)} was traded{f' to {self.lg.name(to)}' if to and to != m else ''}, so he used {_an(r)} {_ord(r)}"
                    moved[k["player_id"]] = r
                elif act == exp:
                    t = f"his other keeper took the {_ord(c)}, so he used {_an(r)} {_ord(r)}"
                    moved[k["player_id"]] = r
                else:
                    t = f"used {_an(r)} {_ord(r)} for {_an(c)} {_ord(c)}-round cost, earlier than he had to"
                k["note"] = "; ".join(x for x in (k["note"], t) if x)
        return moved

    def options(self, streak, drafted_round, nxt=None):
        """Next year's choices: everyone on each manager's latest roster, what he'd cost and whether he can be kept."""
        if not self.seasons:
            return None
        s = self.seasons[-1]
        y = int(s["season"])
        ends = self.final_rosters(s)
        if not ends:
            return None
        pts = self.season_points(s)
        whole = defaultdict(float)   # player id -> his season points on any team (a mid-season trade counts in full)
        for (_, k), v in pts.items():
            whole[k] += v[0]
        out = []
        for m, players in ends.items():
            rows = []
            for k, p in players.items():
                yrs, base, orig = streak.get(k, (0, None, None))
                if yrs == 0:
                    base = orig = drafted_round.get(y, {}).get(k) or undrafted_round(y + 1)
                cost = max(1, base - yrs)
                why = ""
                if yrs >= MAX_YEARS:
                    why = "already kept 3 years"
                elif orig == 1 and yrs >= 1:
                    why = "1st-rounder already kept once"
                got = pts.get((m, k), [0.0, 0.0])
                uses, uses_why = cost, ""
                if nxt:
                    uses = yff_picks.Picks.latest_at_or_before(nxt["held"].get(m, {}), cost)
                    if uses is None:
                        uses_why = f"he has no {y + 1} pick in the {_ord(cost)} round or earlier"
                    elif uses != cost:
                        h = nxt["holder"].get((m, cost), m)
                        gone = f"his {_ord(cost)} belongs to {self.lg.name(h)}" if h != m else f"he has no {_ord(cost)}"
                        uses_why = f"{gone}, so he'd use {_an(uses)} {_ord(uses)}"
                rows.append({"player": p["name"], "pos": p.get("pos") or "", "player_id": k, "cost": cost,
                             "uses": uses, "uses_why": uses_why,
                             "years_kept": yrs, "eligible": not why, "why": why,
                             "drafted": drafted_round.get(y, {}).get(k), "pts": round(got[0], 2),
                             "pts_season": round(whole.get(k, 0.0), 2)})
            rows.sort(key=lambda r: (not r["eligible"], -r["pts_season"]))
            out.append({"manager": m, "players": rows})
        out.sort(key=lambda r: self.lg.name(r["manager"]))
        return {"for_season": y + 1, "from_season": y, "managers": out, "picks_known": bool(nxt)}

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
