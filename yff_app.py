#!/usr/bin/env python3
"""
yff_app.py - point-and-click window for yff.py.

Double-click "Start Yahoo Stats.bat" (Windows) or run:  python yff_app.py
It opens in your browser at http://127.0.0.1:8771 (or the next free port) and runs only on
your computer. Keep the black console window open while you use it; close it to quit.

This file is the small local web server. The page itself (HTML, CSS, JavaScript) lives in the
web/ folder next to this file and is served as-is, except that index.html gets this run's
security token filled in.
"""

import argparse
import json
import os
import re
import secrets
import sys
import threading
import time
import traceback
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

import yff
import yff_demo
import yff_lore
import yff_keepers
import yff_rosters
import yff_stats
import yff_weekly

# --------------------------------------------------------------------------- settings

PORT = 8771  # unusual port so it won't collide with other local apps
TOKEN = secrets.token_urlsafe(16)  # blocks other websites from calling this local app
APP_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(APP_DIR, "web")  # not the current folder
EXPORT_DIR = os.path.join(APP_DIR, "exports")  # The Weekly's saved files (git-ignored)

# Only these kinds of files are served from web/.
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}

# --------------------------------------------------------------------------- demo mode

DEMO = {"on": False}
_UNTRACKED_GET_RAW = yff.Yahoo.get_raw
_REAL_CACHE = yff.HISTORY_CACHE


# --------------------------------------------------------------------------- Yahoo connection status
# The status button in the top bar says whether Yahoo answers with your keys. It learns from every real
# Yahoo request the app makes, and makes one small request of its own (your league list) only when it knows
# nothing from the last 10 minutes or you click "Check now". It works in demo mode too, with your real keys.

CONN = {"result": None, "at": 0.0}
CONN_LOCK = threading.Lock()
CONN_TTL = 600        # reuse an answer for 10 minutes
CONN_MIN_GAP = 10     # "Check now" asks Yahoo at most once every 10 seconds


def _yahoo_words(body):
    """Yahoo's own explanation from an error body (JSON or XML), else its first 300 characters."""
    body = (body or "").strip()
    try:
        j = json.loads(body)
        err = j.get("error")
        d = (err.get("description") if isinstance(err, dict) else None) or j.get("error_description") \
            or (err if isinstance(err, str) else None) or j.get("description")
        if d:
            return str(d)[:300]
    except (ValueError, AttributeError):
        pass
    m = re.search(r"<description>(.*?)</description>", body, re.S)
    return (m.group(1).strip() if m else body)[:300]


def classify_yahoo_error(err):
    """A failed Yahoo request as a status for the top bar, or None when it says nothing about the connection
    (for example a page asking for something that doesn't exist)."""
    text = str(err)
    if isinstance(err, yff.YffError):
        m = re.match(r"Yahoo API (\d{3})[^\n]*\n?(.*)", text, re.S)
        if m:
            code, words = int(m.group(1)), _yahoo_words(m.group(2))
            if code == 403:
                return {"state": "waiting", "http_status": 403, "yahoo_message": words}
            if code == 401:
                return {"state": "expired", "http_status": 401, "yahoo_message": words}
            if code in (429, 999):
                return {"state": "busy", "http_status": code, "yahoo_message": words}
            if code >= 500:
                return {"state": "down", "http_status": code, "yahoo_message": words}
            return None
        m = re.match(r"token request failed \((\d{3})\): ?(.*)", text, re.S)
        if m:
            return {"state": "expired", "http_status": int(m.group(1)), "yahoo_message": _yahoo_words(m.group(2))}
        if text.startswith("not signed in"):
            return {"state": "signed_out", "http_status": None, "yahoo_message": None}
        return None
    if isinstance(err, OSError):  # urllib.error.URLError, timeouts, no network
        return {"state": "offline", "http_status": None, "yahoo_message": str(getattr(err, "reason", err))[:300]}
    return None


def _note_connection(result):
    prev = CONN["result"] or {}
    if result.get("state") == "connected" and "leagues" not in result and prev.get("state") == "connected":
        result = dict(result, leagues=prev.get("leagues"))
    CONN["result"], CONN["at"] = dict(result, checked_at=int(time.time())), time.time()


def _tracked_get_raw(self, path):
    """The real Yahoo request, noting what Yahoo's answer says about the connection."""
    try:
        out = _UNTRACKED_GET_RAW(self, path)
    except Exception as e:
        c = classify_yahoo_error(e)
        if c:
            _note_connection(c)
        raise
    _note_connection({"state": "connected", "http_status": 200, "yahoo_message": None})
    return out


_REAL_GET_RAW = _tracked_get_raw


def connection_status(refresh=False):
    """What the top bar shows. One small Yahoo request at most, and only when nothing recent is known."""
    cfg = yff.load_config()
    base = {"demo": DEMO["on"], "app_key": ("…" + cfg["client_id"][-4:]) if cfg.get("client_id") else None}
    if not cfg.get("client_id") or not cfg.get("refresh_token"):
        return dict(base, state="signed_out", http_status=None, yahoo_message=None, checked_at=int(time.time()),
                    cached=False)
    with CONN_LOCK:
        age = time.time() - CONN["at"]
        if CONN["result"] and (age < CONN_MIN_GAP or (not refresh and age < CONN_TTL)):
            return dict(base, **CONN["result"], cached=True)
        before = CONN["at"]
        try:
            data = _tracked_get_raw(yff.Yahoo(cfg), "users;use_login=1/games;game_keys=nfl/leagues")
            _note_connection({"state": "connected", "http_status": 200, "yahoo_message": None,
                              "leagues": json.dumps(data).count('"league_key"')})
        except Exception as e:  # noqa: BLE001 - every failure becomes a status, never a crash
            if CONN["at"] == before:  # the request itself didn't say what went wrong
                _note_connection(classify_yahoo_error(e) or
                                 {"state": "error", "http_status": None, "yahoo_message": str(e)[:300]})
        return dict(base, **CONN["result"], cached=False)


def set_demo(on):
    if yff_rosters.JOB.state.get("running") and bool(on) != DEMO["on"]:
        yff_rosters.JOB.stop()      # a download started in one mode must not continue in the other
        yff_rosters.JOB.wait(10)
    DEMO["on"] = bool(on)
    yff.Yahoo.get_raw = yff_demo.get_raw if on else _REAL_GET_RAW
    yff.HISTORY_CACHE = os.path.join(yff.CONFIG_DIR, "demo_history_cache.json") if on else _REAL_CACHE
    if on and yff_demo.check_history_cache(yff.HISTORY_CACHE):
        print("Rebuilt the demo league: the saved one came from an older version of the demo.")
    yff_rosters.set_demo(on, yff_demo.DEMO_VERSION if on else None)
    yff_rosters.CACHE.reset_memory()
    _LEAGUES.clear()
    _LORE.update(path=None, mtime=None, data={})


# --------------------------------------------------------------------------- league data kept in memory
#
# The assembled history is kept per league key, so the analytics endpoints never go back to Yahoo on
# their own. It is (re)loaded only by /api/history, or the first time a league is asked about.
# A LeagueStats object (all the analytics, lazily computed) sits next to it and is rebuilt whenever the
# history reloads, the rosters change or the lore file is edited.

_LEAGUES = {}
_LOCK = threading.RLock()
_LORE = {"path": None, "mtime": None, "data": {}, "version": 0}


def lore_path():
    """~/.yff/league_lore.json, or demo_league_lore.json in demo mode (the two never mix)."""
    return os.path.join(yff.CONFIG_DIR, "demo_league_lore.json" if DEMO["on"] else "league_lore.json")


def load_lore():
    """The optional lore file (Plate rules, purse, bios, dont_mention lists, manual plaques). Re-read when it
    changes; demo mode seeds its own file the first time."""
    path = lore_path()
    if DEMO["on"]:
        yff_demo.ensure_lore(path)
    try:
        mt = os.path.getmtime(path)
    except OSError:
        mt = None
    al = yff.load_config().get("person_aliases") or {}
    if path != _LORE["path"] or mt != _LORE["mtime"] or al != _LORE.get("aliases"):
        _LORE.update(path=path, mtime=mt, aliases=al, data=fold_merged_lore(yff_lore.read(path) if mt is not None else {}, al))
        _LORE["version"] += 1
    return _LORE["data"]


def fold_merged_lore(lore, aliases):
    """League details entered for a manager who was later merged ("Same person as") follow him into the
    merged manager: a nickname, Name to show, favorite team or the like fills in where the merged manager has
    none, and running jokes and never-mention lists are combined. The file itself isn't changed."""
    mg = lore.get("managers") if isinstance(lore, dict) else None
    if not aliases or not isinstance(mg, dict):
        return lore

    def final(pid):
        for _ in range(10):
            if aliases.get(pid) in (None, pid):
                return pid
            pid = aliases[pid]
        return pid
    out = dict(mg)
    for f in sorted(aliases):
        src = mg.get(f)
        into = final(f)
        if not isinstance(src, dict) or into == f:
            continue
        dst = dict(out.get(into) or {})
        for k, v in src.items():
            if isinstance(v, list):
                dst[k] = list(dst.get(k) or []) + [x for x in v if x not in (dst.get(k) or [])]
            elif v not in (None, "") and dst.get(k) in (None, ""):
                dst[k] = v
        out[into] = dst
    return dict(lore, managers=out)


def _league_key(lk):
    cfg = yff.load_config()
    lk = lk or (yff_demo.lkey(yff_demo.CUR_SEASON) if DEMO["on"] else cfg.get("default_league"))
    if not lk:
        yff.die("pick a league first")
    return yff.Yahoo(cfg, cache=not DEMO["on"]).league_key(lk)


def _with_lore_names(h, lore):
    names = {pid: yff_stats.shown_name(m) for pid, m in (lore.get("managers") or {}).items()}
    if any(names.values()):
        for p in h["people"]:
            if names.get(p["id"]):
                p.setdefault("yahoo_name", p["name"])
                p["name"] = names[p["id"]]
        yff._unique_initials(h["people"])   # monograms follow the names shown
    return h


def get_history(lk, refresh=False, reload=False, fresh=False):
    """The league's assembled history from memory; loads it (cache + current season) when needed."""
    with _LOCK:
        entry = _LEAGUES.get(lk)
        if entry is None or refresh or reload:
            # saved Yahoo answers first (see yff.ResponseCache); Refresh asks Yahoo directly
            y = yff.Yahoo(yff.load_config(), cache=not refresh and not DEMO["on"])
            y.force_fresh = fresh
            h = yff.league_history(y, lk, refresh=refresh, progress=lambda m: print(m))
            sig = _history_sig(h)
            if entry is None or entry.get("hsig") != sig:   # unchanged: keep the stats already worked out
                entry = {"history": h, "stats": None, "sig": None, "hsig": sig}
                _LEAGUES[lk] = entry
        return entry["history"]


def _history_sig(h):
    import hashlib
    return hashlib.sha1(json.dumps(h, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def merges_status(lk):
    """Managers the owner has merged ("same person as"), for the League details page. Yahoo hides account ids,
    so the app matches people by nickname and team name; anything it can't tell apart the owner merges here."""
    cfg = yff.load_config()
    info = cfg.get("person_alias_info") or {}
    al = cfg.get("person_aliases") or {}
    return {"merges": [{"from": f, "into": t, "name": (info.get(f) or {}).get("name") or f,
                        "years": (info.get(f) or {}).get("years") or []} for f, t in al.items()]}


def merges_save(lk, body):
    """{"merge": {"from": pid, "into": pid}} joins two managers; {"undo": pid} splits one back out."""
    h = get_history(lk)
    people = {p["id"]: p for p in h["people"]}
    with yff.CONFIG_LOCK:
        cfg = yff.load_config()
        al = dict(cfg.get("person_aliases") or {})
        info = dict(cfg.get("person_alias_info") or {})
        if body.get("undo"):
            f = str(body["undo"])
            if f not in al:
                yff.die("that manager isn't merged")
            al.pop(f)
            info.pop(f, None)
        else:
            m = body.get("merge") or {}
            f, t = str(m.get("from") or ""), str(m.get("into") or "")
            if f not in people or t not in people:
                yff.die("pick two managers from this league")
            if f == t:
                yff.die("pick two different managers")
            p = people[f]
            ya = sorted({int(x["season"]) for x in people[t]["teams"]})
            yb = sorted({int(x["season"]) for x in p["teams"]})
            both = sorted(set(ya) & set(yb))
            if both:
                yff.die(f"{p['name']} and {people[t]['name']} both had a team in {', '.join(map(str, both))}, "
                        "so they can't be the same person")
            for k, v in list(al.items()):  # anything already merged into f moves along with it
                if v == f:
                    al[k] = t
            al[f] = t
            info[f] = {"name": p["name"], "years": yb}
        cfg["person_aliases"], cfg["person_alias_info"] = al, info
        yff.save_config(cfg)
    with _LOCK:
        _LEAGUES.clear()
    return merges_status(lk)


def get_stats(lk):
    """LeagueStats for the league, rebuilt when the history, the rosters or the lore change."""
    h = get_history(lk)
    lore = load_lore()
    with _LOCK:
        entry = _LEAGUES[lk]
        sig = (id(h), yff_rosters.CACHE.version, _LORE["version"])
        if entry["stats"] is None or entry["sig"] != sig:
            entry["stats"] = yff_stats.LeagueStats(h, lk, lore)
            entry["sig"] = sig
            if not DEMO["on"]:
                threading.Thread(target=write_snapshot, args=(lk, h, lore, entry["stats"]), daemon=True).start()
        return entry["stats"]


SNAPSHOT = os.path.join(APP_DIR, "league_snapshot.json")


def write_snapshot(lk, h, lore, stats=None):
    """league_snapshot.json in the app folder: the league's history with merges applied and the names the app shows,
    so a copy of the numbers outside the app matches what the app shows, plus the running jokes and never-mention
    lines (Daniel asked for them to be readable, to write the remixes). No keys, tokens or money.
    Best effort: a failure here never affects the app."""
    try:
        mgrs = lore.get("managers") or {}
        al = yff.load_config().get("person_aliases") or {}
        hist = _with_lore_names(json.loads(json.dumps(h)), lore)
        out = {"about": "Written by Legacy Football whenever the league data or names change. Safe to delete.",
               "app_version": yff.__version__, "league_key": lk,
               "names": {p["id"]: p["name"] for p in hist["people"]},
               "merged": [{"from": f, "into": t} for f, t in sorted(al.items())],
               "co_champions": lore.get("co_champions") or {},
               "plate": {k: v for k, v in (lore.get("plate") or {}).items() if k in ("since", "overrides")},
               "nicknames": {pid: m.get("nickname") for pid, m in mgrs.items() if isinstance(m, dict) and m.get("nickname")},
               "running_jokes": {pid: {"bits": list(m.get("bits") or []), "dont_mention": list(m.get("dont_mention") or [])}
                                 for pid, m in mgrs.items() if isinstance(m, dict) and (m.get("bits") or m.get("dont_mention"))},
               "history": hist}
        if stats is not None:
            try:
                out["keepers"] = yff_keepers.Keepers(stats).build(since=yff.load_config().get("keepers_since"))
            except Exception as e:  # noqa: BLE001
                out["keepers_error"] = str(e)
        data = json.dumps(out, indent=1, sort_keys=True)
        with _SNAP_LOCK:
            try:
                with open(SNAPSHOT, encoding="utf-8") as f:
                    if f.read() == data:
                        return
            except OSError:
                pass
            tmp = SNAPSHOT + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(data)
            os.replace(tmp, SNAPSHOT)
    except Exception as e:  # noqa: BLE001
        print(f"(couldn't write league_snapshot.json: {e})")


_SNAP_LOCK = threading.Lock()


def _season_arg(lg, body):
    yr = body.get("season")
    if yr in (None, ""):
        return lg.latest_year()
    try:
        yr = int(yr)
    except (TypeError, ValueError):
        yff.die("season must be a year, like 2025")
    if yr not in lg.season_info:
        yff.die(f"no {yr} season in this league's history")
    return yr


def _week_arg(lg, yr, body):
    w = body.get("week")
    sv = lg.season(yr)
    if w in (None, ""):
        return max(sv.final_weeks) if sv.final_weeks else (sv.current_week or 1)
    try:
        w = int(w)
    except (TypeError, ValueError):
        yff.die("week must be a number")
    known = set(sv.final_weeks) | {g["week"] for g in sv.upcoming}
    if w not in known:
        yff.die(f"no week {w} in {yr}")
    return w


def export_week(lg, yr, week, tone=None):
    """Write exports/<season>-week-<NN>.json (full weekly + facts) and .md next to the app."""
    tone = tone or yff_weekly.DEFAULT_TONE
    w = yff_weekly.build_weekly(lg, yr, week, tone)
    os.makedirs(EXPORT_DIR, exist_ok=True)
    stem = os.path.join(EXPORT_DIR, f"{yr}-week-{int(week):02d}")
    data = dict(yff_weekly.public(w))
    data["facts"] = {"league": w.get("_league_facts", []),
                     "managers": {m["pid"]: m["facts"] for m in w["managers"]},
                     "names": {p: lg.name(p) for p in lg.people}}
    data["exported_by"] = f"Legacy Football {yff.__version__}"
    for path, text in ((stem + ".json", json.dumps(data, indent=2, default=str)), (stem + ".md", yff_weekly.to_markdown(w, lg))):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    return {"json_path": stem + ".json", "md_path": stem + ".md"}


def roster_status(lk):
    h = get_history(lk)
    st = yff_rosters.JOB.status()
    rows = yff_rosters.status_for(h)
    cur = next((r for r in rows if r["league_key"] == lk), rows[0] if rows else None)
    out = {"seasons": [{k: r[k] for k in ("season", "weeks_cached", "weeks_total", "missing_requests")} for r in rows],
           "running": st["running"], "done": st["done"], "total": st["total"], "eta_seconds": st["eta_seconds"],
           "last_error": st["last_error"], "stopped": st["stopped"], "scope": st["scope"],
           "requests_needed": {"current": cur["missing_requests"] if cur else 0, "all": sum(r["missing_requests"] for r in rows)},
           "seconds_per_request": 0 if DEMO["on"] else yff_rosters.MIN_INTERVAL,
           "note": "A one-time download: every week is saved on this computer and never requested from Yahoo again."}
    return out


# --------------------------------------------------------------------------- API (POST /api/...)

REPORTS = {
    # key: (label, handler name, fields shown)
    "standings":     ("Standings", "standings", []),
    "versus":        ("Team vs Team", None, ["team", "team2", "vsyear"]),
    "scoreboard":    ("Scoreboard (one week)", "scoreboard", ["week"]),
    "weekly-points": ("Weekly points (every team, every week)", "weekly-points", []),
    "roster":        ("Team roster + player stats", "roster", ["team", "week"]),
    "matchups":      ("One team's matchups", "matchups", ["team"]),
    "players":       ("Players / free agents", "players", ["position", "status", "sort", "week", "count", "search"]),
    "transactions":  ("Transactions", "transactions", ["txtype", "count"]),
    "draft":         ("Draft results", "draft", []),
    "teams":         ("Teams & managers", "teams", []),
    "settings":      ("Scoring settings", "settings", []),
}


def run_command(name, **kw):
    ns = argparse.Namespace(league=None, season=None, json=False, csv=None, verbose=False,
                            week=None, team=None, position=None, status=None, search=None,
                            sort=None, count=25, type=None, weeks=None, start=None, end=None,
                            _collect=[])
    for k, v in kw.items():
        if v not in (None, ""):
            setattr(ns, k, v)
    y = yff.Yahoo(yff.load_config(), cache=not DEMO["on"])
    y.force_fresh = bool(kw.pop("_fresh", False))
    yff.HANDLERS[name](y, ns)
    rows = [{k: ("" if v is None else v) for k, v in r.items()} for r in ns._collect]
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    # Rows can differ (kickers and defenses have their own stats); give every row every column.
    rows = [{c: r.get(c, "") for c in cols} for r in rows]
    if "manager" in cols and "team_id" in cols and y._league_key:
        names = _team_manager_names(y._league_key)
        for r in rows:
            r["manager"] = names.get(str(r["team_id"]), r["manager"])
    return {"columns": cols, "rows": rows}


def _team_manager_names(season_lk):
    """team_id -> the name the app shows for that team's manager (Name to show, nickname, merges), for one season's
    league key. Yahoo's own rows carry Yahoo's nickname, which may be hidden or not what the league calls them.
    Uses the league history already loaded; {} when it isn't (the rows then keep Yahoo's names)."""
    try:
        with _LOCK:
            hists = [e["history"] for e in _LEAGUES.values() if e.get("history")]
        if not hists:
            return {}
        lore = load_lore()
        out, pre = {}, season_lk + ".t."
        for h in hists:
            for p in _with_lore_names(json.loads(json.dumps({"people": h["people"]})), lore)["people"]:
                for t in p.get("teams") or []:
                    if str(t.get("team_key", "")).startswith(pre):
                        out[t["team_key"][len(pre):]] = p["name"]
        return out
    except Exception:  # noqa: BLE001  (names are cosmetic; never break a report over them)
        return {}


# Pages that take real work to build (playoff odds, the Weekly, the Hall of Champions...) are saved on this computer
# once built (CONFIG_DIR/page_cache/), keyed by everything they're built from: the app version, the league's games,
# the lore file and the player details. The next start opens them from disk; anything new gets a new key.
PAGE_CACHED = {"/api/insights", "/api/weekly", "/api/trophies", "/api/managers", "/api/manager", "/api/elo", "/api/keepers"}
PAGE_CACHE_DIR = os.path.join(yff.CONFIG_DIR, "page_cache")
_PAGE_MEM = {}


def _page_key(path, body):
    import hashlib
    lk = _league_key(body.get("league"))
    get_history(lk)
    with _LOCK:
        hsig = (_LEAGUES.get(lk) or {}).get("hsig")
    lore = json.dumps(load_lore(), sort_keys=True, default=str)
    try:
        rp = yff_rosters.cache_path()
        rsig = f"{os.path.getmtime(rp)}:{os.path.getsize(rp)}"
    except OSError:
        rsig = "-"
    raw = json.dumps([yff.__version__, path, body, lk, hsig, lore, rsig, yff.load_config().get("keepers_since")], sort_keys=True, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _page_cached(path, body, build):
    if DEMO["on"] or path not in PAGE_CACHED:
        return build()
    key = _page_key(path, body)
    if key in _PAGE_MEM:
        return json.loads(_PAGE_MEM[key])
    f = os.path.join(PAGE_CACHE_DIR, key + ".json")
    try:
        with open(f, encoding="utf-8") as fh:
            txt = fh.read()
        _PAGE_MEM[key] = txt
        return json.loads(txt)
    except (OSError, ValueError):
        pass
    out = build()
    txt = json.dumps(out, separators=(",", ":"), default=str)
    _PAGE_MEM[key] = txt
    if len(_PAGE_MEM) > 200:
        _PAGE_MEM.pop(next(iter(_PAGE_MEM)))
    try:
        os.makedirs(PAGE_CACHE_DIR, exist_ok=True)
        with open(f + ".tmp", "w", encoding="utf-8") as fh:
            fh.write(txt)
        os.replace(f + ".tmp", f)
        olds = sorted((os.path.join(PAGE_CACHE_DIR, n) for n in os.listdir(PAGE_CACHE_DIR) if n.endswith(".json")),
                      key=os.path.getmtime)
        for p in olds[:-400]:   # keep the newest 400 pages
            os.remove(p)
    except OSError:
        pass
    return json.loads(txt)


def api(path, body):
    if path in PAGE_CACHED:
        return _page_cached(path, body, lambda: _api(path, body))
    if path == "/api/fresh":
        # wait (up to ~20s) for saved Yahoo answers being re-checked in the background; changed: redraw the page
        rev = yff.RESPONSES.wait_idle(min(25.0, float(body.get("wait") or 20)))
        return {"rev": rev, "changed": rev != body.get("since")}
    return _api(path, body)


def _api(path, body):
    cfg = yff.load_config()
    if path == "/api/status":
        return {"signed_in": DEMO["on"] or bool(cfg.get("refresh_token")), "data_rev": yff.RESPONSES.rev,
                "demo": DEMO["on"],
                "version": yff.__version__,
                "has_app": bool(cfg.get("client_id")),
                "redirect_uri": cfg.get("redirect_uri", "oob"),
                "default_league": yff_demo.lkey(yff_demo.CUR_SEASON) if DEMO["on"] else cfg.get("default_league"),
                "reports": {k: {"label": v[0], "fields": v[2]} for k, v in REPORTS.items()},
                "this_year": date.today().year}
    if path == "/api/auth/start":
        return {"url": yff.auth_url(cfg, body.get("client_id") or cfg.get("client_id"),
                                    body.get("client_secret") or cfg.get("client_secret"),
                                    body.get("redirect_uri") or "oob")}
    if path == "/api/auth/finish":
        yff.finish_auth(cfg, body.get("code"))
        return {"ok": True}
    if path == "/api/leagues":
        return run_command("leagues", season=body.get("season"))
    if path == "/api/teams":
        return run_command("teams", league=body.get("league"), season=body.get("season"))
    if path == "/api/keepers":
        lk = _league_key(body.get("league"))
        get_history(lk)
        return yff_keepers.Keepers(get_stats(lk)).build(since=yff.load_config().get("keepers_since"))
    if path == "/api/keepers/since":   # the league's first keeper season (null clears it)
        v = body.get("season")
        with yff.CONFIG_LOCK:
            cfg = yff.load_config()
            if v in (None, ""):
                cfg.pop("keepers_since", None)
            else:
                cfg["keepers_since"] = int(v)
            yff.save_config(cfg)
        _PAGE_MEM.clear()
        return {"since": yff.load_config().get("keepers_since")}
    if path == "/api/first_season":
        lk = _league_key(body.get("league"))
        h = get_history(lk)
        if "season" in body:   # save: a season, or null for "count every season Yahoo has"
            fs = body.get("season")
            if fs not in (None, ""):
                fs = int(fs)
                if fs not in (h.get("all_seasons") or []):
                    yff.die(f"{fs} isn't one of this league's seasons")
            with yff.CONFIG_LOCK:
                cfg = yff.load_config()
                if fs in (None, ""):
                    cfg.pop("first_season", None)
                else:
                    cfg["first_season"] = fs
                yff.save_config(cfg)
            with _LOCK:
                _LEAGUES.clear()
            _PAGE_MEM.clear()
            h = get_history(lk)
        return {"first": yff.load_config().get("first_season"), "seasons": h.get("all_seasons") or []}
    if path == "/api/merges":
        return merges_status(_league_key(body.get("league")))
    if path == "/api/merges/save":
        return merges_save(_league_key(body.get("league")), body)
    if path == "/api/connection":
        return connection_status(bool(body.get("refresh")))
    if path == "/api/demo":
        set_demo(body.get("on"))
        cfg["demo"] = DEMO["on"]  # remember across restarts
        yff.save_config(cfg)
        return {"demo": DEMO["on"]}
    if path == "/api/default":
        if DEMO["on"]:
            return {"ok": True}
        cfg["default_league"] = body.get("league")
        yff.save_config(cfg)
        return {"ok": True}
    if path == "/api/history":
        lk = _league_key(body.get("league"))
        h = get_history(lk, refresh=bool(body.get("refresh")), reload=True, fresh=bool(body.get("fresh")))
        if body.get("refresh"):
            _PAGE_MEM.clear()
        yff_rosters.annotate_history(h)
        out = _with_lore_names(json.loads(json.dumps(h)), load_lore())
        lg = get_stats(lk)
        losers = lg.plate_losers()
        for s in out["seasons"]:
            s["plate"] = losers.get(int(s["season"]))
        out["plate"] = lg.plate_as_of()
        b = lg.belt_as_of()
        out["belt"] = {"holder": b["holder"], "co_holder": b["co_holder"], "holder_season": b["holder_season"]}
        out["co_champions"] = {str(y): lg.co_champion(y) for y in lg.years if lg.co_champion(y)}
        return out
    if path == "/api/lore":
        lk = _league_key(body.get("league"))
        lg = get_stats(lk)
        teams = {y: len(lg.season(y).pids) for y in lg.years}
        out = yff_lore.effective(load_lore(), lg.years, teams, yff_stats.PLATE_TEXT)
        out["current_season"] = lg.latest_year()
        out["path_note"] = "Saved on this computer only, never in the app's folder."
        return out
    if path == "/api/lore/save":
        lk = _league_key(body.get("league"))
        lg = get_stats(lk)
        clean = yff_lore.validate(body.get("patch"), lg.years, set(lg.people), league=lg)
        with _LOCK:
            path_ = lore_path()
            current = yff_lore.read(path_, strict=True)
            yff_lore.write(path_, yff_lore.merge(current, clean))
            _LORE.update(path=None, mtime=None)  # force a re-read; analytics rebuild on the next request
        load_lore()
        return api("/api/lore", {"league": lk})
    if path == "/api/insights":
        lg = get_stats(_league_key(body.get("league")))
        yr = _season_arg(lg, body)
        return yff_stats.insights(lg, yr, _week_arg(lg, yr, body) if body.get("week") not in (None, "") else None)
    if path == "/api/weekly":
        lg = get_stats(_league_key(body.get("league")))
        yr = _season_arg(lg, body)
        tone = body.get("tone") or yff_weekly.DEFAULT_TONE
        if tone not in yff_weekly.TONES:
            yff.die("tone must be brutal (the default), roast (trash talk), friendly (light trash talk), broadcast, hype or analyst")
        return yff_weekly.public(yff_weekly.build_weekly(lg, yr, _week_arg(lg, yr, body), tone))
    if path == "/api/managers":
        return yff_stats.managers_list(get_stats(_league_key(body.get("league"))))
    if path == "/api/manager":
        lg = get_stats(_league_key(body.get("league")))
        pid = body.get("pid")
        if pid not in lg.people:
            yff.die("unknown manager")
        return yff_stats.manager_detail(lg, pid)
    if path == "/api/trophies":
        return yff_stats.trophies(get_stats(_league_key(body.get("league"))))
    if path == "/api/elo":
        return yff_stats.elo_report(get_stats(_league_key(body.get("league"))))
    if path == "/api/rosters/status":
        return roster_status(_league_key(body.get("league")))
    if path == "/api/update":
        # the top bar's Update button: this season's scores and results straight from Yahoo, then whatever player
        # details, transactions and trades are missing for it (only what isn't saved yet)
        lk = _league_key(body.get("league"))
        before = _history_sig(get_history(lk))
        h = get_history(lk, reload=True, fresh=True)
        if not yff_rosters.JOB.status()["running"] and yff_rosters.plan(h, lk, "current"):
            yff_rosters.JOB.start(h, lk, "current", demo=DEMO["on"])
        return {**roster_status(lk), "changed": _history_sig(h) != before}
    if path == "/api/rosters/download":
        lk = _league_key(body.get("league"))
        scope = body.get("scope") or "current"
        yff_rosters.JOB.start(get_history(lk), lk, scope, demo=DEMO["on"])
        return roster_status(lk)
    if path == "/api/export/week":
        lg = get_stats(_league_key(body.get("league")))
        yr = _season_arg(lg, body)
        tone = body.get("tone") or yff_weekly.DEFAULT_TONE
        if tone not in yff_weekly.TONES:
            raise yff.YffError(f"unknown tone {tone!r}; use one of {', '.join(yff_weekly.TONES)}")
        return export_week(lg, yr, _week_arg(lg, yr, body), tone)
    if path == "/api/report":
        key = body.get("report")
        if key not in REPORTS:
            yff.die("unknown report")
        num = lambda v: int(v) if str(v or "").strip().isdigit() else None
        return run_command(
            REPORTS[key][1], league=body.get("league"), season=None,
            week=num(body.get("week")), team=body.get("team"),
            position=body.get("position"), status=body.get("status"),
            sort=body.get("sort"), search=body.get("search"),
            count=num(body.get("count")) or 25, type=body.get("txtype"), _fresh=bool(body.get("fresh")))
    yff.die("not found")


# --------------------------------------------------------------------------- page and static files (GET)

def page():
    """index.html with this run's token filled in."""
    with open(os.path.join(WEB_DIR, "index.html"), "rb") as f:
        return f.read().replace(b"__TOKEN__", TOKEN.encode())


def static_file(url_path):
    """(bytes, content type) for a file inside web/, or None. Never reads anything outside web/."""
    rel = unquote(url_path)
    parts = rel.split("/")[1:] if rel.startswith("/") else []
    # no empty, hidden, "." or ".." segments, and nothing Windows could read as a separator or drive
    if not parts or any(not p or p.startswith(".") or "\\" in p or ":" in p or "\x00" in p for p in parts):
        return None
    root = os.path.realpath(WEB_DIR)
    full = os.path.realpath(os.path.join(root, *parts))
    try:
        if os.path.commonpath([root, full]) != root:
            return None
    except ValueError:  # different drive on Windows
        return None
    ctype = CONTENT_TYPES.get(os.path.splitext(full)[1].lower())
    if not ctype or not os.path.isfile(full):
        return None
    with open(full, "rb") as f:
        return f.read(), ctype


# --------------------------------------------------------------------------- HTTP server

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, data, ctype="application/json"):
        payload = data if isinstance(data, bytes) else json.dumps(data, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")  # edits to web/ show up on the next reload
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def _local_only(self):
        """Answer only pages opened as 127.0.0.1 or localhost on this port. A web page that points its own
        name at this computer (DNS rebinding) would send its own Host or Origin and is turned away."""
        port = self.server.server_address[1]
        ok = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if (self.headers.get("Host") or "").lower() not in ok:
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin.lower() in {f"http://{h}" for h in ok}

    def do_GET(self):
        if not self._local_only():
            return self._send(403, {"error": "forbidden"})
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self._send(200, page(), "text/html; charset=utf-8")
        found = static_file(path)
        if found:
            return self._send(200, *found)
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._local_only() or self.headers.get("X-Token") != TOKEN:
            return self._send(403, {"error": "forbidden"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}") if 0 <= n <= 5_000_000 else None
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return self._send(400, {"error": "bad request: send a JSON object"})
        try:
            self._send(200, api(urlparse(self.path).path, body))
        except yff.YffError as e:
            self._send(400, {"error": str(e)})
        except Exception as e:
            traceback.print_exc()
            self._send(500, {"error": f"{type(e).__name__}: {e}"})


def main():
    import socket
    if not os.path.isfile(os.path.join(WEB_DIR, "index.html")):
        sys.exit(f"Can't find the app's web folder: {WEB_DIR}\nKeep the web folder next to yff_app.py.")
    set_demo(yff.load_config().get("demo", False))  # demo mode is remembered between runs

    def in_use(p):
        # Windows can let two programs share a port, so check if anything already answers there
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            return s.connect_ex(("127.0.0.1", p)) == 0

    port = PORT
    for attempt in range(30):
        if in_use(port):
            port += 1
            continue
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            port += 1
    else:
        sys.exit("couldn't find a free port")
    url = f"http://127.0.0.1:{port}/"
    print(f"Legacy Football v{yff.__version__} is running at {url}")
    print("Keep this window open while you use it. Close it to quit.")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
