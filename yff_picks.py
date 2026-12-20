"""Draft picks: who holds whose pick, from Yahoo's trades, checked against each draft.

Yahoo's draft pick trading always trades next season's picks, so a pick in a trade made during the 2026 season
is a 2027 pick. Every completed draft is checked against the trades: in a draft each spot in a round belongs to
one team (worked out from the draft itself: the team that picks in a spot in most rounds owns it), so a pick
made in someone else's spot should match a saved trade, and a saved trade should match who made the pick.
Nothing is guessed: anything that doesn't line up is listed as a problem.
"""

import datetime
from collections import Counter, defaultdict

ORDER_MIN = 0.85   # share of a draft's picks that must fit one draft order before its spots are trusted


def pid_of(player_key):
    return str(player_key or "").rsplit(".p.", 1)[-1]


def ordinal(n):
    n = int(n)
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def article(n):
    return "an" if int(n) in (8, 11, 18) or 80 <= int(n) < 90 else "a"


def day(ts):
    if not ts:
        return "an unknown date"
    d = datetime.datetime.fromtimestamp(int(ts))
    return f"{d:%b} {d.day}, {d.year}"


class Picks:
    """`kp` is a yff_keepers.Keepers: its league, saved data and team-key -> manager map."""

    def __init__(self, kp):
        self.kp, self.lg, self.rc, self.owner = kp, kp.lg, kp.rc, kp.owner
        self.by_year = {int(s["season"]): s for s in kp.seasons}
        self._order, self._names = {}, {}

    def name(self, m):
        return self.lg.name(m) if m else "an unknown team"

    # ---- one season's draft
    def draft(self, y):
        s = self.by_year.get(y)
        return [p for p in self.kp.draft(s) if p.get("pick") and p.get("round")] if s else []

    def rounds(self, y):
        return max((p["round"] for p in self.draft(y)), default=0) or None

    def order(self, y):
        """Who owns each spot of season y's draft: (kind, {spot: manager}, teams), or None when the draft doesn't
        fit one order well enough to tell (then its traded picks can't be checked)."""
        if y in self._order:
            return self._order[y]
        d, s = self.draft(y), self.by_year.get(y) or {}
        n = int(s.get("num_teams") or 0)
        best = None
        if d and n:
            for kind in ("snake", "straight"):
                votes = defaultdict(Counter)
                for p in d:
                    i = p["pick"] - (p["round"] - 1) * n   # Yahoo numbers picks across the whole draft
                    if not 1 <= i <= n:
                        break
                    votes[self._spot(kind, n, p["round"], i)][self.owner.get(p["team_key"])] += 1
                else:
                    owners = {sp: c.most_common(1)[0][0] for sp, c in votes.items()}
                    hit = sum(c.most_common(1)[0][1] for c in votes.values())
                    if len(set(owners.values())) == len(owners) and (best is None or hit > best[0]):
                        best = (hit, kind, owners)
        out = (best[1], best[2], n) if best and best[0] >= ORDER_MIN * len(d) else None
        self._order[y] = out
        return out

    @staticmethod
    def _spot(kind, n, rnd, i):
        return n + 1 - i if kind == "snake" and rnd % 2 == 0 else i

    def spot_owner(self, y, p):
        o = self.order(y)
        if not o:
            return None
        kind, owners, n = o
        return owners.get(self._spot(kind, n, p["round"], p["pick"] - (p["round"] - 1) * n))

    def held(self, y):
        """manager -> Counter of the rounds he picked in, season y's draft (what he actually had)."""
        out = defaultdict(Counter)
        for p in self.draft(y):
            out[self.owner.get(p["team_key"])][p["round"]] += 1
        return out

    def taker(self, y, m, rnd):
        """Who picked in manager m's spot in round rnd of season y's draft, if the order can be read."""
        for p in self.draft(y):
            if p["round"] == rnd and self.spot_owner(y, p) == m:
                return self.owner.get(p["team_key"])
        return None

    def names(self, y):
        if y not in self._names:
            s, out = self.by_year.get(y), {}
            if s:
                for w in self.rc.weeks(s["league_key"]):
                    for players in self.rc.week(s["league_key"], w).values():
                        for p in players:
                            out.setdefault(pid_of(p.get("key")), p.get("name"))
            self._names[y] = out
        return self._names[y]

    # ---- the trades
    def trades_saved(self, y):
        """Season y-1's trades (they carry season y's picks): a list, or None when they aren't saved."""
        prev = self.by_year.get(y - 1)
        return None if not prev else self.rc.extra(prev["league_key"], "trades")

    def trades_error(self, y):
        prev = self.by_year.get(y - 1)
        return prev and self.rc.extra(prev["league_key"], "trades_error")

    def debug(self, since):
        """What was saved of each season's trades: counts, the field names Yahoo sent, and the last error."""
        out = {}
        for y in range(int(since) - 1, max(self.by_year) + 1):
            s = self.by_year.get(y)
            if not s:
                continue
            tr = self.rc.extra(s["league_key"], "trades")
            out[str(y)] = {"saved": tr is not None, "trades": len(tr or []), "with_picks": sum(1 for t in tr or [] if t.get("picks")),
                           "picks": sum(len(t.get("picks") or []) for t in tr or []),
                           "keys": sorted({k for t in tr or [] for k in t.get("keys") or []}),
                           "bad": [t["bad"] for t in tr or [] if t.get("bad")][:3],
                           "error": self.rc.extra(s["league_key"], "trades_error")}
        return out

    def ledger(self, y):
        """Season y's picks after season y-1's trades: ({(original manager, round): holder}, moves, problems),
        or None when the trades aren't saved."""
        tr = self.trades_saved(y)
        if tr is None:
            return None
        holder, moves, problems = {}, [], []
        for t in sorted(tr, key=lambda t: t.get("ts") or 0):
            if t.get("bad"):
                problems.append({"season": y, "text": f"Couldn't read a {day(t.get('ts'))} trade from Yahoo ({t['bad']}), so any picks in it are missing. Click Get keeper data from Yahoo to try again."})
            for pk in t.get("picks") or []:
                r, o, f, to = pk.get("round"), self.owner.get(pk.get("orig")), self.owner.get(pk.get("from")), self.owner.get(pk.get("to"))
                if not (r and o and f and to):
                    problems.append({"season": y, "text": f"A {day(t.get('ts'))} trade has a {y} draft pick that Yahoo listed without its round or teams."})
                    continue
                cur = holder.get((o, r), o)
                if cur != f:
                    problems.append({"season": y, "manager": f, "text": f"Yahoo shows {self.name(f)} trading {self.name(o)}'s {y} {ordinal(r)} to {self.name(to)} on {day(t.get('ts'))}, but by the saved trades {self.name(cur)} had that pick."})
                holder[(o, r)] = to
                moves.append({"draft": y, "ts": t.get("ts"), "round": r, "orig": o, "from": f, "to": to})
        return holder, moves, problems

    # ---- everything, for the Keepers page
    def report(self, since):
        """Every traded pick from `since` on, each completed draft checked against the trades, and who holds
        which picks for the next draft."""
        if not self.kp.seasons:
            return {"moves": [], "problems": [], "needs_trades": [], "next": None, "debug": {}}
        last = int(self.kp.seasons[-1]["season"])
        moves, problems, needs = [], [], []
        for y in range(int(since), last + 2):
            if y - 1 not in self.by_year:
                continue
            led = self.ledger(y)
            if led is None:
                needs.append(y - 1)
                continue
            holder, mv, probs = led
            problems += probs
            done = y in self.by_year and self.draft(y)
            if done and self.order(y) is None:
                problems.append({"season": y, "text": f"The {y} draft results don't fit one draft order, so its traded picks can't be checked."})
            elif done:
                names = self.names(y)
                made = {}
                for p in self.draft(y):
                    made[(self.spot_owner(y, p), p["round"])] = p
                for (o, r), p in sorted(made.items(), key=lambda kv: (kv[0][1], self.name(kv[0][0]))):
                    by, want = self.owner.get(p["team_key"]), holder.get((o, r), o)
                    if by == want:
                        continue
                    if want != o:
                        t = f"Yahoo's trades gave {self.name(want)} {self.name(o)}'s {ordinal(r)} for the {y} draft, but {self.name(by)} made that pick."
                    else:
                        t = f"{self.name(by)} picked in {self.name(o)}'s {ordinal(r)}-round spot in the {y} draft, but no saved {y - 1} trade sent him that pick."
                    problems.append({"season": y, "manager": by, "text": t})
                for m in mv:
                    p = made.get((m["orig"], m["round"]))
                    if p:
                        m["used_by"], m["used_on"] = self.owner.get(p["team_key"]), names.get(pid_of(p.get("player_key")))
            moves += mv
        return {"moves": sorted(moves, key=lambda m: (-m["draft"], m["ts"] or 0)), "problems": problems,
                "needs_trades": sorted(set(needs)), "next": self.next_draft(last + 1), "debug": self.debug(since)}

    def next_draft(self, y):
        """Who holds which picks for the coming draft (season y), from season y-1's trades."""
        led, rounds = self.ledger(y), self.rounds(y - 1)
        if led is None or not rounds:
            return None
        holder = led[0]
        prev = self.by_year[y - 1]
        managers = sorted({m for tk, m in self.owner.items() if tk.startswith(prev["league_key"] + ".t.")}, key=self.name)
        held = defaultdict(Counter)
        for o in managers:
            for r in range(1, rounds + 1):
                held[holder.get((o, r), o)][r] += 1
        rows = []
        for m in managers:
            extra = [{"round": r, "orig": o} for (o, r), h in holder.items() if h == m and o != m]
            away = [{"round": r, "to": h} for (o, r), h in holder.items() if o == m and h != m]
            rows.append({"manager": m, "picks": sum(held[m].values()), "extra": sorted(extra, key=lambda x: x["round"]),
                         "away": sorted(away, key=lambda x: x["round"]), "rounds": {str(r): c for r, c in sorted(held[m].items())}})
        return {"season": y, "rounds": rounds, "managers": rows, "holder": holder, "held": held}

    @staticmethod
    def latest_at_or_before(held, cost):
        """The pick a keeper costing `cost` would use: the latest round at or before it that the team still has."""
        return max((r for r, c in held.items() if c > 0 and r <= cost), default=None)

    def expected(self, held, costs):
        """The rounds a team's keepers should use: each takes the latest pick at or before his cost still free."""
        avail, out = Counter(held), []
        for c in sorted(costs, reverse=True):
            r = self.latest_at_or_before(avail, c)
            if r:
                avail[r] -= 1
            out.append(r)
        return sorted((r for r in out if r), reverse=True)
