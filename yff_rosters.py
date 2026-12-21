"""
yff_rosters.py - weekly rosters (data tag R): the opt-in one-time download, its cache, and lineup math.

Rosters are optional. The owner starts the download from the app; it asks Yahoo for one team-week at a
time (team/{team_key}/roster;week={w}/players/stats;type=week;week={w}), at most one request per
second, and saves each answer permanently in ~/.yff/rosters_cache.json. Weeks already saved are never
requested again, so stopping and starting again simply carries on. The same run also saves each
season's draft results and transactions once (one request each), which the weekly write-ups use for
waiver and draft notes. There is no automatic polling: nothing here runs unless the owner asks.

Standard library only.
"""

import datetime
import json
import os
import threading
import time

import yff
import yff_news

SCHEMA = 1
MIN_INTERVAL = 1.0   # seconds between Yahoo requests (skipped in demo mode)
MAX_ERRORS = 5       # stop after this many errors in a row
SAVE_EVERY = 10      # write the cache after this many new answers (and at the end)...
SAVE_SECONDS = 5.0   # ...but not more often than this (the file grows to a few MB)

BENCH_SLOTS = {"BN", "IR", "IR+", "IL", "IL+", "NA", "DL"}
INJURED_SLOTS = BENCH_SLOTS - {"BN"}
FLEX_LETTERS = {"W": "WR", "R": "RB", "T": "TE", "Q": "QB"}

_MODE = {"demo": False, "demo_version": None}


def set_demo(on, demo_version=None):
    """Demo mode keeps its own cache file, like the history cache. A demo cache made by another version of
    the demo league is thrown away (it's fake data). The real cache is never touched by this."""
    _MODE["demo"] = bool(on)
    _MODE["demo_version"] = demo_version


def cache_path():
    return os.path.join(yff.CONFIG_DIR, "demo_rosters_cache.json" if _MODE["demo"] else "rosters_cache.json")


# --------------------------------------------------------------------------- parsing Yahoo answers

def keeper_flag(p):
    """Yahoo's keeper mark on a rostered player, when the league uses keepers: True/False, or None if Yahoo
    sent nothing. It comes as is_keeper {status, cost, kept} (or a bare value) depending on the season."""
    v = p.get("is_keeper") if isinstance(p, dict) else None
    if v is None:
        return None
    if isinstance(v, dict):
        v = v.get("kept", v.get("status"))
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "kept")
    return bool(v)


def parse_roster(fc):
    """Normalized Yahoo roster answer -> list of players with slot, positions and the week's points."""
    team = fc.get("team", {}) if isinstance(fc, dict) else {}
    out = []
    for p in yff.entities(yff.dig(team, "roster", "players"), "player"):
        sel = p.get("selected_position")
        slot = yff.dig(sel, "position") if isinstance(sel, dict) else None
        elig = [str(e) for e in yff.pluck(p.get("eligible_positions"), "position") if e not in (None, "")]
        out.append({"key": p.get("player_key"), "name": yff.dig(p, "name", "full") or p.get("player_key"),
                    "pos": p.get("display_position") or "", "elig": elig, "slot": slot,
                    "nfl": p.get("editorial_team_abbr") or "",
                    "pts": round(yff._num(yff.dig(p, "player_points", "total")) or 0.0, 2),
                    "status": p.get("status") or "", "keeper": keeper_flag(p)})
    return out


def parse_draft(fc):
    picks = []
    for d in yff.entities(yff.dig(fc, "league", "draft_results"), "draft_result"):
        extra = {k: v for k, v in d.items() if k not in ("pick", "round", "team_key", "player_key") and not isinstance(v, (dict, list))}
        picks.append({"pick": yff._num(d.get("pick"), int), "round": yff._num(d.get("round"), int),
                      "team_key": d.get("team_key"), "player_key": d.get("player_key"), **({"extra": extra} if extra else {})})
    return picks


def parse_transactions(fc):
    out = []
    for tx in yff.entities(yff.dig(fc, "league", "transactions"), "transaction"):
        players = []
        for p in yff.entities(tx.get("players"), "player"):
            td = p.get("transaction_data", {})
            td = td[0] if isinstance(td, list) and td else td
            td = td if isinstance(td, dict) else {}
            players.append({"key": p.get("player_key"), "name": yff.dig(p, "name", "full"),
                            "pos": p.get("display_position"), "action": td.get("type"),
                            "from": td.get("source_team_key") or td.get("source_type"),
                            "to": td.get("destination_team_key") or td.get("destination_type")})
        out.append({"type": tx.get("type"), "status": tx.get("status"), "ts": yff._num(tx.get("timestamp"), int),
                    "faab": yff._num(tx.get("faab_bid"), int), "players": players})
    return out


def parse_trades(fc):
    """Completed trades with their players and draft picks. Yahoo's draft pick trading trades next season's
    picks; each pick names who sent it, who got it, whose pick it was to begin with, and the round."""
    out = []
    for tx in yff.entities(yff.dig(fc, "league", "transactions"), "transaction"):
        if not isinstance(tx, dict) or tx.get("type") != "trade" or tx.get("status") not in (None, "successful"):
            continue
        try:
            out.append(_trade(tx))
        except Exception as e:  # noqa: BLE001  one odd trade shouldn't lose the season's others
            out.append({"ts": yff._num(tx.get("timestamp"), int), "picks": [], "players": [], "bad": str(e)[:200],
                        "keys": sorted(k for k in tx if k != "__multi__")})
    return out


def _items(block, field):
    """Every dict carrying `field` inside a block, whatever shape Yahoo sent it in: a collection, a list,
    or several same-named entries merged into a list (how a trade with two or more picks comes back)."""
    out = []

    def walk(o):
        if isinstance(o, dict):
            if field in o:
                out.append(o)
            else:
                for k, v in o.items():
                    if k != "__multi__":
                        walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(block)
    return out


def _trade(tx):
    picks = []
    for pk in _items(tx.get("picks"), "round"):
        picks.append({"round": yff._num(pk.get("round"), int), "from": pk.get("source_team_key"),
                      "to": pk.get("destination_team_key"), "orig": pk.get("original_team_key")})
    players = []
    for p in _items(tx.get("players"), "player_key"):
        td = p.get("transaction_data", {})
        td = td[0] if isinstance(td, list) and td else td
        td = td if isinstance(td, dict) else {}
        players.append({"key": p.get("player_key"), "name": yff.dig(p, "name", "full"),
                        "from": td.get("source_team_key"), "to": td.get("destination_team_key")})
    return {"ts": yff._num(tx.get("timestamp"), int), "trader": tx.get("trader_team_key"),
            "tradee": tx.get("tradee_team_key"), "picks": picks, "players": players,
            "keys": sorted(k for k in tx if k != "__multi__")}   # what Yahoo sent, to spot a pick under another name


def trades_stale(lk):
    """A season's trades need fetching: never saved, or saved with a trade an older version couldn't read."""
    tr = CACHE.extra(lk, "trades")
    return tr is None or any(t.get("bad") for t in tr)


def news_window(start, end):
    """A Yahoo week's dates -> the injury news window: from the week's first day through two days after its last
    (Eastern time, close enough at 5 a.m. UTC), so news about Monday night's game still counts."""
    d0 = datetime.datetime.fromisoformat(start).replace(tzinfo=datetime.timezone.utc) + datetime.timedelta(hours=5)
    d1 = datetime.datetime.fromisoformat(end).replace(tzinfo=datetime.timezone.utc) + datetime.timedelta(days=3, hours=5)
    return d0, d1


TRADES_PAGE = 25   # Yahoo hands transactions out a page at a time


# --------------------------------------------------------------------------- the cache

class RosterCache:
    """{"schema": 1, "leagues": {league_key: {"weeks": {"3": {team_key: {"players": [...], "fetched": ts}}},
    "draft": [...] | null, "transactions": [...] | null, "tx_fetched": ts}}}"""

    def __init__(self):
        self.lock = threading.RLock()
        self.data = None
        self.path = None
        self.version = 0  # bumps on every change, so analytics know when to recompute

    def _ensure(self):
        path = cache_path()
        if self.data is not None and self.path == path:
            return
        data = None
        if os.path.exists(path):
            try:
                with open(path) as f:
                    data = json.load(f)
            except (OSError, ValueError):
                data = None
        stale_demo = _MODE["demo"] and isinstance(data, dict) and data.get("demo_version") != _MODE["demo_version"]
        if not isinstance(data, dict) or "leagues" not in data or stale_demo:
            data = {"schema": SCHEMA, "leagues": {}}
            if _MODE["demo"]:
                data["demo_version"] = _MODE["demo_version"]
        self.data, self.path = data, path
        self.version += 1

    def league(self, lk):
        with self.lock:
            self._ensure()
            return self.data["leagues"].setdefault(lk, {"weeks": {}, "draft": None, "transactions": None})

    def has(self, lk, week, tk):
        with self.lock:
            self._ensure()
            return tk in self.data["leagues"].get(lk, {}).get("weeks", {}).get(str(week), {})

    def week(self, lk, week):
        """{team_key: [players]} for one league-week (only the teams saved so far)."""
        with self.lock:
            self._ensure()
            wk = self.data["leagues"].get(lk, {}).get("weeks", {}).get(str(week), {})
            return {tk: v["players"] for tk, v in wk.items()}

    def weeks(self, lk):
        """The weeks of a league with any roster saved, oldest first."""
        with self.lock:
            self._ensure()
            return sorted(int(w) for w in self.data["leagues"].get(lk, {}).get("weeks", {}))

    def put(self, lk, week, tk, players):
        with self.lock:
            self.league(lk)["weeks"].setdefault(str(week), {})[tk] = {"players": players, "fetched": int(time.time())}
            self.version += 1

    def put_extra(self, lk, field, value):
        with self.lock:
            lg = self.league(lk)
            lg[field] = value
            if field == "transactions":
                lg["tx_fetched"] = int(time.time())
            self.version += 1

    def extra(self, lk, field):
        with self.lock:
            self._ensure()
            return self.data["leagues"].get(lk, {}).get(field)

    def save(self):
        with self.lock:
            self._ensure()
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(self.data, f)
            os.replace(tmp, self.path)

    def reset_memory(self):
        """Forget the in-memory copy (tests and demo switching); the file stays."""
        with self.lock:
            self.data, self.path = None, None
            self.version += 1


CACHE = RosterCache()


# --------------------------------------------------------------------------- what to download

def season_team_weeks(history, season_info):
    """[(week, team_key)] for every final game of a season: the team-weeks a download covers."""
    yr = int(season_info["season"])
    tk = {}
    for p in history["people"]:
        for t in p["teams"]:
            if int(t["season"]) == yr and t.get("team_key"):
                tk[p["id"]] = t["team_key"]
    out = set()
    for g in history["games"]:
        if g["season"] == yr:
            for pid in (g["a"], g["b"]):
                if pid in tk:
                    out.add((g["week"], tk[pid]))
    return sorted(out)


def status_for(history, league_key=None):
    """Per-season cached/total week counts for the status endpoint."""
    rows = []
    for s in sorted(history["seasons"], key=lambda s: -int(s["season"])):
        tw = season_team_weeks(history, s)
        weeks = sorted({w for w, _ in tw})
        lk = s["league_key"]
        cached = [w for w in weeks if all(CACHE.has(lk, w, t) for ww, t in tw if ww == w)]
        missing = sum(1 for w, t in tw if not CACHE.has(lk, w, t))
        rows.append({"season": int(s["season"]), "weeks_cached": len(cached), "weeks_total": len(weeks),
                     "missing_requests": missing, "league_key": lk})
    return rows


def annotate_history(history):
    """Fill seasons[].has_rosters (every final week saved) and roster_weeks (weeks saved)."""
    st = {r["season"]: r for r in status_for(history)}
    for s in history["seasons"]:
        r = st.get(int(s["season"]))
        if r:
            s["has_rosters"] = r["weeks_total"] > 0 and r["weeks_cached"] == r["weeks_total"]
            s["roster_weeks"] = r["weeks_cached"]
    return history


def keeper_plan(history):
    """Yahoo's keeper marks: each season's draft again and every team's first-week roster again (rosters saved
    before 1.18 didn't keep the mark). Once per season; a season is done when its week-1 rosters carry the field."""
    tasks = []
    since = yff.load_config().get("keepers_since")
    for s in sorted(history["seasons"], key=lambda s: -int(s["season"])):
        lk = s["league_key"]
        # the trades carry next season's picks: from the season before the first keeper season on
        if since and int(s["season"]) >= int(since) - 1 and (trades_stale(lk) or not s.get("finished")):
            tasks.append(("trades", lk, None, None))
        if CACHE.extra(lk, "keepers_checked"):
            continue
        tw = season_team_weeks(history, s)
        if not tw:
            continue
        w1 = min(w for w, _ in tw)
        tasks += [("roster", lk, w1, tk) for w, tk in tw if w == w1]
        tasks.append(("draft", lk, None, None))
        tasks.append(("keepers_done", lk, w1, None))
    return tasks


def plan(history, league_key, scope):
    """The requests a download would make, newest season first, skipping everything already saved."""
    if scope == "keepers":
        return keeper_plan(history)
    seasons = sorted(history["seasons"], key=lambda s: -int(s["season"]))
    if scope == "current":
        pick = [s for s in seasons if s["league_key"] == league_key] or seasons[:1]
        seasons = pick
    tasks = []
    for s in seasons:
        lk = s["league_key"]
        for w, tk in season_team_weeks(history, s):
            if not CACHE.has(lk, w, tk):
                tasks.append(("roster", lk, w, tk))
        if CACHE.extra(lk, "draft") is None:
            tasks.append(("draft", lk, None, None))
        if CACHE.extra(lk, "transactions") is None or not s.get("finished"):
            tasks.append(("transactions", lk, None, None))  # the unfinished season's list is refreshed per run
        if yff.load_config().get("keepers_since") and not s.get("finished"):
            tasks.append(("trades", lk, None, None))   # this season's trades carry next season's picks
        news = news_weeks_needed(history, s)
        if news:
            tasks.append(("news", lk, None, tuple(news)))   # after the rosters: the injury news for the latest weeks
    return tasks


def news_weeks_needed(history, s):
    """The season's latest final weeks (the last two) with no injury news yet, or news fetched before the week's news
    window closed (two days after its last game), so a Monday-night injury reported Tuesday still gets in."""
    have = CACHE.extra(s["league_key"], "injury_news") or {}
    weeks = sorted({w for w, _ in season_team_weeks(history, s)})[-2:]

    def stale(x):
        try:
            return not x.get("skipped") and datetime.datetime.fromisoformat(x["fetched"]) < datetime.datetime.fromisoformat(x["end"])
        except (KeyError, TypeError, ValueError):
            return False
    return [w for w in weeks if str(w) not in have or stale(have[str(w)])]


# --------------------------------------------------------------------------- the background job

class DownloadJob:
    def __init__(self):
        self.lock = threading.Lock()
        self.thread = None
        self.state = {"running": False, "done": 0, "total": 0, "eta_seconds": 0, "last_error": None,
                      "scope": None, "league": None, "errors_in_a_row": 0, "stopped": None}
        self._stop = threading.Event()

    def status(self):
        with self.lock:
            return dict(self.state)

    def start(self, history, league_key, scope, demo=False, on_change=None):
        if scope not in ("current", "all", "keepers"):
            yff.die('scope must be "current", "all" or "keepers"')
        with self.lock:
            if self.thread and self.thread.is_alive():
                return dict(self.state)
            tasks = plan(history, league_key, scope)
            self._stop.clear()
            self.state.update(running=bool(tasks), done=0, total=len(tasks), last_error=None, scope=scope,
                              league=league_key, errors_in_a_row=0, stopped=None,
                              eta_seconds=0 if demo else int(len(tasks) * MIN_INTERVAL))
            if not tasks:
                return dict(self.state)
            self.thread = threading.Thread(target=self._run, args=(tasks, demo, on_change), daemon=True)
            self.thread.start()
            return dict(self.state)

    def stop(self):
        self._stop.set()

    def wait(self, timeout=None):
        t = self.thread
        if t:
            t.join(timeout)

    def _run(self, tasks, demo, on_change):
        y = yff.Yahoo(yff.load_config())
        last_request = 0.0
        unsaved = 0
        began = last_save = time.monotonic()
        try:
            for i, (kind, lk, week, tk) in enumerate(tasks):
                if self._stop.is_set():
                    with self.lock:
                        self.state["stopped"] = "stopped by request"
                    break
                if kind == "keepers_done":   # no request: marks the season's keeper check finished (if the rosters came)
                    if any("keeper" in p for ps in CACHE.week(lk, week).values() for p in ps):
                        CACHE.put_extra(lk, "keepers_checked", int(time.time()))
                    self._tick(i, len(tasks), began, demo)
                    continue
                if kind == "roster" and CACHE.has(lk, week, tk) and self.state.get("scope") != "keepers":  # saved meanwhile
                    self._tick(i, len(tasks), began, demo)
                    continue
                if not demo:
                    wait = MIN_INTERVAL - (time.monotonic() - last_request)
                    if wait > 0:
                        time.sleep(wait)
                last_request = time.monotonic()
                try:
                    if kind == "roster":
                        fc = y.get(f"team/{tk}/roster;week={week}/players/stats;type=week;week={week}")
                        CACHE.put(lk, week, tk, parse_roster(fc))
                    elif kind == "draft":
                        CACHE.put_extra(lk, "draft", parse_draft(y.get(f"league/{lk}/draftresults")))
                    elif kind == "trades":
                        CACHE.put_extra(lk, "trades", self._trades(y, lk, demo))
                        CACHE.put_extra(lk, "trades_error", None)
                    elif kind == "news":
                        self._news(y, lk, tk, demo)
                    else:
                        CACHE.put_extra(lk, "transactions", parse_transactions(y.get(f"league/{lk}/transactions")))
                    unsaved += 1
                    with self.lock:
                        self.state["errors_in_a_row"] = 0
                except Exception as e:  # keep going; the item stays missing so the next run retries it
                    if kind == "trades":   # kept so the Keepers page can say what Yahoo answered
                        CACHE.put_extra(lk, "trades_error", f"{e}"[:300])
                    with self.lock:
                        self.state["errors_in_a_row"] += 1
                        self.state["last_error"] = f"{kind} {lk} week {week}: {e}"[:400]
                        if self.state["errors_in_a_row"] >= MAX_ERRORS:
                            self.state["stopped"] = f"stopped after {MAX_ERRORS} errors in a row"
                            break
                if unsaved >= SAVE_EVERY and time.monotonic() - last_save >= SAVE_SECONDS:
                    CACHE.save()
                    unsaved = 0
                    last_save = time.monotonic()
                    if on_change:
                        on_change()
                self._tick(i, len(tasks), began, demo)
        finally:
            if unsaved:
                CACHE.save()
            with self.lock:
                self.state["running"] = False
                self.state["eta_seconds"] = 0
            if on_change:
                on_change()

    def _news(self, y, lk, weeks, demo):
        """Rotoworld's injury news for these weeks (yff_news), with each week's dates from Yahoo. A week that ended
        too long ago to reach in the news list is marked as checked with no news. The demo league has none."""
        if demo:
            CACHE.put_extra(lk, "injury_news", {**(CACHE.extra(lk, "injury_news") or {}),
                                                **{str(w): {"items": [], "skipped": "demo"} for w in weeks}})
            return
        gw = CACHE.extra(lk, "game_weeks")
        if not gw:
            gw = {}
            for d in _items(y.get(f"game/{lk.split('.l.')[0]}/game_weeks"), "start"):
                if d.get("week") and d.get("start") and d.get("end"):
                    gw[str(d["week"])] = [str(d["start"]), str(d["end"])]
            CACHE.put_extra(lk, "game_weeks", gw)
        have = dict(CACHE.extra(lk, "injury_news") or {})
        now = datetime.datetime.now(datetime.timezone.utc)
        want = {}
        for w in weeks:
            if str(w) not in gw:
                continue
            start, end = news_window(*gw[str(w)])
            if now - end > datetime.timedelta(days=yff_news.MAX_AGE_DAYS):
                have[str(w)] = {"start": start.isoformat(), "end": end.isoformat(), "items": [], "skipped": "too old"}
            else:
                want[str(w)] = (start, end)
        if want:
            items, complete = yff_news.collect(min(s for s, _ in want.values()))
            for w, (start, end) in want.items():
                have[w] = {"start": start.isoformat(), "end": end.isoformat(), "complete": complete, "fetched": now.isoformat(),
                           "items": [x for x in items if (yff_news.when(x) and start <= yff_news.when(x) <= end)]}
        CACHE.put_extra(lk, "injury_news", have)

    def _trades(self, y, lk, demo):
        """Every trade of a season, a page at a time (seasons have few, so usually one request)."""
        out, start = [], 0
        while True:
            try:
                fc = y.get(f"league/{lk}/transactions;types=trade;start={start};count={TRADES_PAGE}")
            except Exception:
                if start:
                    raise
                if not demo:   # Yahoo turned the paged ask down: once more the plain way
                    time.sleep(MIN_INTERVAL)
                return parse_trades(y.get(f"league/{lk}/transactions;types=trade"))
            out += parse_trades(fc)
            n = len(yff.entities(yff.dig(fc, "league", "transactions"), "transaction"))
            if n < TRADES_PAGE or start >= 10 * TRADES_PAGE:
                return out
            start += TRADES_PAGE
            if not demo:
                time.sleep(MIN_INTERVAL)

    def _tick(self, i, total, began, demo):
        with self.lock:
            self.state["done"] = i + 1
            left = total - i - 1
            per = (time.monotonic() - began) / (i + 1)
            self.state["eta_seconds"] = 0 if demo else int(left * max(MIN_INTERVAL, per))


JOB = DownloadJob()


# --------------------------------------------------------------------------- lineup math

def starting_slots(roster_positions, week_rosters=None):
    """[(slot, count)] of starting slots from the league settings, leaving out BN and IR-type slots.
    Old cached seasons lack the settings: then use the most of each slot any team started that week."""
    slots = [(p["position"], int(p.get("count") or 0)) for p in (roster_positions or [])
             if p.get("position") and p["position"] not in BENCH_SLOTS and int(p.get("count") or 0) > 0]
    if slots or not week_rosters:
        return slots
    most = {}
    for players in week_rosters.values():
        used = {}
        for p in players:
            if p.get("slot") and p["slot"] not in BENCH_SLOTS:
                used[p["slot"]] = used.get(p["slot"], 0) + 1
        for s, n in used.items():
            most[s] = max(most.get(s, 0), n)
    return sorted(most.items())


def accepts(slot):
    """Positions a slot accepts: W/R/T takes WR, RB and TE; a plain slot takes its own position."""
    if "/" in slot:
        return {FLEX_LETTERS.get(x, x) for x in slot.split("/")}
    return {slot}


def positions(p):
    return set(p.get("elig") or []) | {x.strip() for x in str(p.get("pos") or "").split(",") if x.strip()}


def can_fill(p, slot):
    pos = positions(p)
    return slot == p.get("slot") or slot in pos or bool(accepts(slot) & pos)


def optimal_lineup(players, slots):
    """Exact best lineup: the highest-scoring assignment of players to the starting slots.

    Dynamic programming over players, with the state = how many of each slot type are still open
    (for QB/RB/RB/WR/WR/TE/FLEX/K/DEF that is at most 288 states). Each player either sits or fills
    one open slot he is eligible for, so multi-position players and FLEX slots are handled exactly
    (greedy filling gets those wrong). Players in IR-type slots can't start; a player with zero or
    negative points never helps, so an empty slot (0) beats him. Returns (points, [(slot, player)])."""
    types = [s for s, n in slots]
    caps = tuple(n for s, n in slots)
    pool = [p for p in players if p.get("slot") not in INJURED_SLOTS and (p.get("pts") or 0) > 0]
    pool.sort(key=lambda p: -p["pts"])
    states = {caps: (0.0, None)}  # open slots -> (points, chain of (player index, slot index))
    for i, p in enumerate(pool):
        el = [k for k, s in enumerate(types) if can_fill(p, s)]
        if not el:
            continue
        nxt = dict(states)
        for st, (v, chain) in states.items():
            nv = v + p["pts"]
            for k in el:
                if st[k]:
                    ns = st[:k] + (st[k] - 1,) + st[k + 1:]
                    cur = nxt.get(ns)
                    if cur is None or nv > cur[0] + 1e-9:
                        nxt[ns] = (nv, (i, k, chain))
        states = nxt
    best, chain = max(states.values(), key=lambda x: x[0])
    assign = []
    while chain:
        i, k, chain = chain
        assign.append((types[k], pool[i]))
    assign.reverse()
    return round(best, 2), assign


def is_valid_assignment(assign, slots):
    """Every assigned player can play his slot, no player twice, no slot over its count."""
    left = dict(slots)
    seen = set()
    for slot, p in assign:
        if left.get(slot, 0) <= 0 or not can_fill(p, slot) or p.get("key") in seen:
            return False
        left[slot] -= 1
        seen.add(p.get("key"))
    return True


def analyze(players, slots):
    """One team-week: actual starters, optimal lineup, bench, best and worst starter."""
    starters = [p for p in players if p.get("slot") and p["slot"] not in BENCH_SLOTS]
    bench = [p for p in players if p.get("slot") == "BN"]
    actual = round(sum(p["pts"] for p in starters), 2)
    opt, assign = optimal_lineup(players, slots) if slots else (actual, [])
    opt = max(opt, actual)  # a lineup the settings don't describe can't be "beaten" by our own math
    return {
        "actual": actual, "optimal": opt, "left_on_bench": round(opt - actual, 2),
        "bench_pts": round(sum(p["pts"] for p in bench), 2),
        "efficiency": round(actual / opt, 4) if opt > 0 else None,
        "top": max(starters, key=lambda p: p["pts"]) if starters else None,
        "dud": min(starters, key=lambda p: p["pts"]) if starters else None,
        "best_bench": max(bench, key=lambda p: p["pts"]) if bench else None,
        "starters": starters, "bench": bench,
        "optimal_lineup": [{"slot": s, "key": p["key"], "name": p["name"], "pts": p["pts"]} for s, p in assign],
    }
