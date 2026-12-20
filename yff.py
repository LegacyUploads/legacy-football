#!/usr/bin/env python3
"""
yff.py - Pull stats from Yahoo Fantasy Football leagues via the Yahoo Fantasy Sports API.

Standard library only (Python 3.8+). No pip installs needed.

Quick start:
    python yff.py auth                 # one-time sign-in (needs a Yahoo developer app)
    python yff.py leagues              # list your NFL leagues + IDs
    python yff.py use 123456           # set your default league (ID from the league URL)
    python yff.py standings
    python yff.py scoreboard --week 14
    python yff.py roster --team 3 --week 14
    python yff.py players --position RB --status FA --sort PTS --count 50
    python yff.py weekly-points --csv points.csv
    python yff.py raw "league/{league}/transactions;types=trade"

Every command accepts --json (print raw-ish JSON) or --csv FILE (save a CSV).
Run `python yff.py <command> -h` for options.
"""

import argparse
import base64
import csv
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

__version__ = "1.19.0"  # bump this (and CHANGELOG.md) with every release

API_BASE = "https://fantasysports.yahooapis.com/fantasy/v2/"
AUTH_URL = "https://api.login.yahoo.com/oauth2/request_auth"
TOKEN_URL = "https://api.login.yahoo.com/oauth2/get_token"
CONFIG_DIR = os.environ.get("YFF_HOME", os.path.join(os.path.expanduser("~"), ".yff"))
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")


# --------------------------------------------------------------------------- config

CONFIG_LOCK = threading.RLock()
_CFG_CACHE = {"stamp": None, "text": None}


def _retry_io(fn, tries=12):
    """Windows refuses to read or swap a file another program (or another copy of this app, or an antivirus scan)
    has open for a moment ("[WinError 5] Access is denied"); wait a little and try again."""
    delay = 0.02
    for i in range(tries):
        try:
            return fn()
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(delay)
            delay = min(delay * 2, 0.4)


def load_config():
    """The settings file, read again only when it changed on disk (pages ask for it many times a second, and
    every open handle on Windows can block the next save). Each call gets its own copy to change."""
    with CONFIG_LOCK:
        try:
            st = os.stat(CONFIG_PATH)
        except OSError:
            _CFG_CACHE.update(stamp=None, text=None)
            return {}
        stamp = (st.st_mtime_ns, st.st_size)
        if _CFG_CACHE["stamp"] != stamp or _CFG_CACHE["text"] is None:
            def read():
                with open(CONFIG_PATH) as f:
                    return f.read()
            _CFG_CACHE.update(stamp=stamp, text=_retry_io(read))
        return json.loads(_CFG_CACHE["text"]) if _CFG_CACHE["text"].strip() else {}


def save_config(cfg):
    """Write the whole file to a temporary file and swap it in, so a crash or a reader in another thread
    never sees a half-written config (which would lose the sign-in). Retries the swap while Windows has the
    file locked for a moment."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    text = json.dumps(cfg, indent=2)
    with CONFIG_LOCK:
        tmp = CONFIG_PATH + ".tmp"

        def write():
            with open(tmp, "w") as f:
                f.write(text)
        _retry_io(write)
        _retry_io(lambda: os.replace(tmp, CONFIG_PATH))
        try:
            st = os.stat(CONFIG_PATH)
            _CFG_CACHE.update(stamp=(st.st_mtime_ns, st.st_size), text=text)
        except OSError:
            _CFG_CACHE.update(stamp=None, text=None)
    try:
        os.chmod(CONFIG_PATH, 0o600)  # tokens live here; keep it private
    except OSError:
        pass


class YffError(Exception):
    pass


def die(msg):
    raise YffError(msg)


# --------------------------------------------------------------------------- OAuth

def _token_request(cfg, data):
    basic = base64.b64encode(f"{cfg['client_id']}:{cfg['client_secret']}".encode()).decode()
    req = urllib.request.Request(
        TOKEN_URL,
        data=urllib.parse.urlencode(data).encode(),
        headers={
            "Authorization": f"Basic {basic}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            tok = json.load(r)
    except urllib.error.HTTPError as e:
        die(f"token request failed ({e.code}): {e.read().decode(errors='replace')}")
    fields = {"access_token": tok["access_token"],
              "expires_at": time.time() + int(tok.get("expires_in", 3600)) - 60}
    if tok.get("refresh_token"):
        fields["refresh_token"] = tok["refresh_token"]
    cfg.update(fields)
    # Save only the token fields onto what's on disk now: this cfg may be an old copy (a long roster download
    # keeps one), and writing it whole would undo settings changed since (demo mode, default league).
    with CONFIG_LOCK:
        disk = load_config()
        if disk.get("client_id", cfg.get("client_id")) == cfg.get("client_id"):
            disk.update(fields)
            save_config(disk)
        else:  # a new sign-in with different keys: this cfg is the newest
            save_config(cfg)


def auth_url(cfg, client_id, client_secret, redirect_uri=None):
    """Save app credentials and return the Yahoo sign-in URL."""
    if not client_id or not client_secret:
        die("client ID and secret are required")
    redirect = redirect_uri or cfg.get("redirect_uri") or "oob"
    cfg.update(client_id=client_id.strip(), client_secret=client_secret.strip(), redirect_uri=redirect.strip())
    save_config(cfg)
    return AUTH_URL + "?" + urllib.parse.urlencode(
        {"client_id": cfg["client_id"], "redirect_uri": cfg["redirect_uri"],
         "response_type": "code", "language": "en-us"})


def finish_auth(cfg, code_or_url):
    """Exchange the code Yahoo gave you (or the redirected URL) for tokens."""
    raw = (code_or_url or "").strip()
    if not raw:
        die("paste the code from Yahoo")
    code = raw
    if "code=" in raw:
        code = urllib.parse.parse_qs(urllib.parse.urlparse(raw).query).get("code", [raw])[0]
    _token_request(cfg, {"grant_type": "authorization_code",
                         "redirect_uri": cfg.get("redirect_uri", "oob"), "code": code})


def cmd_auth(args):
    cfg = load_config()
    print("You need a Yahoo developer app (free): https://developer.yahoo.com/apps/create/")
    print("  - Redirect URI: oob   (or https://localhost:8080 if 'oob' is rejected)")
    print("  - API Permissions: Fantasy Sports -> Read\n")
    cid = input("Client ID: ").strip() or cfg.get("client_id")
    sec = input("Client Secret: ").strip() or cfg.get("client_secret")
    url = auth_url(cfg, cid, sec, args.redirect_uri)
    print("\nOpen this URL, sign in, and click Agree:\n\n  " + url + "\n")
    try:
        webbrowser.open(url)
    except Exception:
        pass
    raw = input("Paste the code (or the full redirected URL) here: ")
    finish_auth(cfg, raw)
    print(f"\nSigned in. Tokens saved to {CONFIG_PATH}")
    print("Next: python yff.py leagues")


def access_token(cfg, force_refresh=False):
    if not cfg.get("refresh_token"):
        die("not signed in - run: python yff.py auth")
    if force_refresh or time.time() >= cfg.get("expires_at", 0):
        _token_request(cfg, {
            "grant_type": "refresh_token",
            "refresh_token": cfg["refresh_token"],
            "redirect_uri": cfg.get("redirect_uri", "oob"),
        })
    return cfg["access_token"]


# --------------------------------------------------------------------------- API

class ResponseCache:
    """Yahoo's answers saved on this computer (CONFIG_DIR/yahoo_cache/), so pages open from disk instead of
    waiting on Yahoo. An answer about a finished season never changes and is kept for good. Anything else is
    shown straight away and, when it's more than FRESH_SECS old, asked for again in the background (one request
    at a time); if Yahoo's answer changed, `rev` goes up so the app can redraw the page. Only Yahoo objects made
    with cache=True use it (the app's pages and reports); the command line, the connection check and the one-time
    player download always ask Yahoo directly."""
    FRESH_SECS = 120

    def __init__(self):
        self.dir = os.path.join(CONFIG_DIR, "yahoo_cache")
        self.final_keys = set()   # league keys of finished seasons
        self.rev = 0
        self._lock = threading.Condition()
        self._queue, self._queued, self._busy = [], set(), False

    def _file(self, path):
        import hashlib
        return os.path.join(self.dir, hashlib.sha1(path.encode("utf-8")).hexdigest() + ".json")

    def read(self, path):
        try:
            with open(self._file(path), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def write(self, path, data):
        try:
            os.makedirs(self.dir, exist_ok=True)
            tmp = self._file(path) + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"path": path, "t": time.time(), "data": data}, f, separators=(",", ":"))
            os.replace(tmp, self._file(path))
        except OSError:
            pass

    def is_final(self, path):
        m = re.search(r"\d+\.l\.\d+", path)
        return bool(m) and m.group(0) in self.final_keys

    def get(self, y, path):
        hit = self.read(path)
        if getattr(y, "force_fresh", False) and not self.is_final(path):
            hit = None   # the Refresh button: ask Yahoo now
        if hit is not None and "data" in hit:
            if not self.is_final(path) and time.time() - hit.get("t", 0) > self.FRESH_SECS:
                self._refresh_later(y, path, json.dumps(hit["data"], sort_keys=True))
            return hit["data"]
        data = y.get_raw(path)
        self.write(path, data)
        return data

    def _refresh_later(self, y, path, old):
        with self._lock:
            if path in self._queued:
                return
            self._queued.add(path)
            self._queue.append((y, path, old))
            if not self._busy:
                self._busy = True
                threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        while True:
            with self._lock:
                if not self._queue:
                    self._busy = False
                    self._lock.notify_all()
                    return
                y, path, old = self._queue.pop(0)
            try:
                data = y.get_raw(path)
                self.write(path, data)
                if json.dumps(data, sort_keys=True) != old:
                    with self._lock:
                        self.rev += 1
            except Exception:  # noqa: BLE001  (offline or Yahoo hiccup: the saved answer stays)
                pass
            finally:
                with self._lock:
                    self._queued.discard(path)

    def wait_idle(self, timeout):
        """Block until no background refresh is pending (or timeout); returns the current rev."""
        end = time.time() + timeout
        with self._lock:
            while (self._busy or self._queue) and time.time() < end:
                self._lock.wait(max(0.05, end - time.time()))
            return self.rev


RESPONSES = ResponseCache()


class Yahoo:
    def __init__(self, cfg, verbose=False, cache=False):
        self.cfg = cfg
        self.verbose = verbose
        self._settings = None
        self._league_key = None
        self.cache = cache   # True: answer from RESPONSES first (see ResponseCache)

    def get_raw(self, path):
        """GET a Yahoo Fantasy path, return parsed JSON (un-normalized)."""
        path = path.lstrip("/")
        sep = "&" if "?" in path else "?"
        url = API_BASE + path + sep + "format=json"
        for attempt in range(4):
            tok = access_token(self.cfg, force_refresh=(attempt > 0 and self._last == 401))
            req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"})
            if self.verbose:
                print(f"GET {url}", file=sys.stderr)
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    self._last = r.status
                    return json.load(r)
            except urllib.error.HTTPError as e:
                self._last = e.code
                body = e.read().decode(errors="replace")
                if e.code == 401 and attempt == 0:
                    continue  # token expired/revoked -> refresh and retry
                if e.code in (429, 999, 500, 502, 503) and attempt < 3:
                    time.sleep(2 ** (attempt + 1))  # Yahoo uses 999 for rate limiting
                    continue
                die(f"Yahoo API {e.code} for {path}\n{body[:800]}")
            except (urllib.error.URLError, OSError):
                self._last = None
                if attempt < 3:  # a dropped connection or a timeout: wait and try again
                    time.sleep(2 ** (attempt + 1))
                    continue
                raise
        die("gave up after retries")

    _last = None

    def get(self, path):
        path = path.lstrip("/")
        raw = RESPONSES.get(self, path) if self.cache else self.get_raw(path)
        return norm(raw).get("fantasy_content", {})

    # ---- keys
    def nfl_game_key(self, season=None):
        if season:
            fc = self.get(f"games;game_codes=nfl;seasons={season}")
            games = as_list(fc.get("games"))
            if not games:
                die(f"no NFL game found for season {season}")
            return games[0]["game"]["game_key"]
        return self.get("game/nfl")["game"]["game_key"]

    def league_key(self, league_arg=None, season=None):
        if self._league_key:
            return self._league_key
        lid = league_arg or self.cfg.get("default_league")
        if not lid:
            die("no league set - pass --league ID or run: python yff.py use ID")
        lid = str(lid)
        if ".l." in lid:
            self._league_key = lid
        else:
            self._league_key = f"{self.nfl_game_key(season)}.l.{lid}"
        return self._league_key

    def settings(self, lk):
        if self._settings is None:
            self._settings = self.get(f"league/{lk}/settings")["league"]
        return self._settings

    def stat_names(self, lk):
        s = self.settings(lk).get("settings", {})
        names = {}
        for st in pluck(dig(s, "stat_categories", "stats"), "stat"):
            names[str(st.get("stat_id"))] = st.get("display_name") or st.get("name")
        return names


# --------------------------------------------------------------------------- Yahoo JSON normalizer
#
# Yahoo's JSON is awkward: collections are dicts keyed "0","1",... plus "count", and
# single entities are arrays of fragments like [[{"name":..},{"team_id":..}], {"team_stats":..}].
# norm() turns collections into real lists and merges fragment arrays into one dict.

def norm(o):
    if isinstance(o, dict):
        digit = [k for k in o if k.isdigit()]
        other = [k for k in o if not k.isdigit() and not (digit and k == "count")]
        if digit and not other:
            return [norm(o[k]) for k in sorted(digit, key=int)]
        out = {k: norm(o[k]) for k in other}
        for k in sorted(digit, key=int):  # mixed: merge fragment-ish digit children
            v = norm(o[k])
            if isinstance(v, dict):
                _merge(out, v)
        return out
    if isinstance(o, list):
        out = {}
        scalars = []
        for item in o:
            v = norm(item)
            if isinstance(v, dict):
                _merge(out, v)
            elif isinstance(v, list):
                for sub in v:
                    if isinstance(sub, dict):
                        _merge(out, sub)
            else:
                scalars.append(v)
        if scalars and not out:
            return scalars
        return out
    return o


def _merge(out, d):
    for k, v in d.items():
        if k in out:
            if not isinstance(out[k], list) or k not in out.get("__multi__", set()):
                out[k] = [out[k]]
                out.setdefault("__multi__", set()).add(k)
            out[k].append(v)
        else:
            out[k] = v


def clean(o):
    """Strip internal markers so output is JSON-serializable."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items() if k != "__multi__"}
    if isinstance(o, list):
        return [clean(v) for v in o]
    return o


def as_list(x):
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def dig(d, *keys, default=None):
    for k in keys:
        if isinstance(d, dict):
            d = d.get(k)
        else:
            return default
    return default if d is None else d


def pluck(block, name):
    """Items named `name` from a normalized array block, e.g. pluck(stats_block, 'stat')."""
    if isinstance(block, dict):
        return [v for v in as_list(block.get(name)) if v is not None]
    return [x.get(name, x) if isinstance(x, dict) else x for x in as_list(block)]


def entities(coll, name):
    """[{'team': {...}}, ...] -> [{...}, ...]"""
    return [x.get(name, x) for x in as_list(coll) if isinstance(x, dict)]


def team_logo(t):
    logos = pluck(t.get("team_logos"), "team_logo")
    return (logos[0].get("url") if logos and isinstance(logos[0], dict) else "") or ""


def team_basic(t):
    mgrs = pluck(t.get("managers"), "manager")
    return {
        "team_id": t.get("team_id"),
        "team": t.get("name"),
        "manager": ", ".join(str(m.get("nickname", "")) for m in mgrs),
        "logo": team_logo(t),
    }


def stats_map(stats_block, names):
    out = {}
    for s in pluck(dig(stats_block, "stats"), "stat"):
        sid = str(s.get("stat_id"))
        out[names.get(sid, f"stat_{sid}")] = s.get("value")
    return out


# --------------------------------------------------------------------------- output

def _cell(v):
    return "" if v is None else v


def emit(rows, args, raw=None):
    collect = getattr(args, "_collect", None)
    if collect is not None:  # used by the app: hand rows back instead of printing
        collect.extend(rows)
        return
    if getattr(args, "json", False):
        print(json.dumps(clean(raw if raw is not None else rows), indent=2, default=str))
        return
    if not rows:
        print("(no rows)")
        return
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    if getattr(args, "csv", None):
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for r in rows:
                w.writerow({c: _cell(r.get(c)) for c in cols})
        print(f"wrote {len(rows)} rows to {args.csv}")
        return
    widths = {c: min(28, max(len(c), *(len(str(_cell(r.get(c)))) for r in rows))) for c in cols}
    print("  ".join(c.ljust(widths[c]) for c in cols))
    print("  ".join("-" * widths[c] for c in cols))
    for r in rows:
        print("  ".join(str(_cell(r.get(c)))[:28].ljust(widths[c]) for c in cols))


# --------------------------------------------------------------------------- commands

def cmd_leagues(y, args):
    gk = y.nfl_game_key(args.season)
    fc = y.get(f"users;use_login=1/games;game_keys={gk}/leagues")
    rows = []
    for u in entities(fc.get("users"), "user"):
        for g in entities(u.get("games"), "game"):
            for lg in entities(g.get("leagues"), "league"):
                rows.append({
                    "league_id": lg.get("league_id"),
                    "league_key": lg.get("league_key"),
                    "name": lg.get("name"),
                    "season": lg.get("season"),
                    "teams": lg.get("num_teams"),
                    "scoring": lg.get("scoring_type"),
                    "current_week": lg.get("current_week"),
                    "url": lg.get("url"),
                })
    emit(rows, args, fc)


def cmd_use(cfg, args):
    cfg["default_league"] = args.league_id
    save_config(cfg)
    print(f"default league set to {args.league_id}")


def cmd_settings(y, args):
    lk = y.league_key(args.league, args.season)
    lg = y.settings(lk)
    s = lg.get("settings", {})
    if args.json:
        return emit([], args, lg)
    mods = {}
    for m in pluck(dig(s, "stat_modifiers", "stats"), "stat"):
        mods[str(m.get("stat_id"))] = m.get("value")
    rows = []
    for st in pluck(dig(s, "stat_categories", "stats"), "stat"):
        sid = str(st.get("stat_id"))
        rows.append({
            "stat_id": sid,
            "stat": st.get("display_name"),
            "name": st.get("name"),
            "points_per": mods.get(sid, ""),
        })
    print(f"{lg.get('name')}  ({lk})  scoring={lg.get('scoring_type')}  teams={lg.get('num_teams')}")
    pos = pluck(s.get("roster_positions"), "roster_position")
    print("Roster: " + ", ".join(f"{p.get('position')}x{p.get('count')}" for p in pos) + "\n")
    emit(rows, args)


def cmd_standings(y, args):
    lk = y.league_key(args.league, args.season)
    fc = y.get(f"league/{lk}/standings")
    rows = []
    for t in entities(dig(fc, "league", "standings", "teams"), "team"):
        st = t.get("team_standings", {})
        ot = st.get("outcome_totals", {})
        rows.append({
            "rank": st.get("rank"),
            **team_basic(t),
            "W": ot.get("wins"), "L": ot.get("losses"), "T": ot.get("ties"),
            "pct": ot.get("percentage"),
            "PF": st.get("points_for"), "PA": st.get("points_against"),
            "streak": f"{dig(st, 'streak', 'type', default='')[:1].upper()}{dig(st, 'streak', 'value', default='')}",
            "playoff_seed": st.get("playoff_seed", ""),
            "moves": t.get("number_of_moves"), "trades": t.get("number_of_trades"),
            "faab": t.get("faab_balance", ""),
        })
    rows.sort(key=lambda r: int(r["rank"] or 999))
    emit(rows, args, fc)


def cmd_teams(y, args):
    lk = y.league_key(args.league, args.season)
    fc = y.get(f"league/{lk}/teams")
    rows = []
    for t in entities(dig(fc, "league", "teams"), "team"):
        rows.append({**team_basic(t), "team_key": t.get("team_key"),
                     "moves": t.get("number_of_moves"), "trades": t.get("number_of_trades"),
                     "waiver_priority": t.get("waiver_priority"), "faab": t.get("faab_balance", ""),
                     "url": t.get("url")})
    emit(rows, args, fc)


def _matchup_rows(matchups):
    rows = []
    for m in entities(matchups, "matchup"):
        teams = entities(m.get("teams"), "team")
        row = {"week": m.get("week"), "status": m.get("status"),
               "playoffs": m.get("is_playoffs"), "consolation": m.get("is_consolation")}
        for i, t in enumerate(teams[:2], 1):
            row[f"team{i}"] = t.get("name")
            row[f"pts{i}"] = dig(t, "team_points", "total")
            row[f"proj{i}"] = dig(t, "team_projected_points", "total")
        row["winner"] = next((t.get("name") for t in teams if t.get("team_key") == m.get("winner_team_key")), "")
        if m.get("is_tied") in ("1", 1):
            row["winner"] = "TIE"
        rows.append(row)
    return rows


def cmd_scoreboard(y, args):
    lk = y.league_key(args.league, args.season)
    path = f"league/{lk}/scoreboard" + (f";week={args.week}" if args.week else "")
    fc = y.get(path)
    emit(_matchup_rows(dig(fc, "league", "scoreboard", "matchups")), args, fc)


def cmd_weekly_points(y, args):
    lk = y.league_key(args.league, args.season)
    lg = y.settings(lk)
    start = int(args.start or lg.get("start_week") or 1)
    end = int(args.end or lg.get("current_week") or start)
    rows = []
    for w in range(start, end + 1):
        fc = y.get(f"league/{lk}/scoreboard;week={w}")
        for m in entities(dig(fc, "league", "scoreboard", "matchups"), "matchup"):
            teams = entities(m.get("teams"), "team")
            for t in teams:
                opp = next((o for o in teams if o is not t), {})
                pts = float(dig(t, "team_points", "total", default=0) or 0)
                opp_pts = float(dig(opp, "team_points", "total", default=0) or 0)
                rows.append({
                    "week": w, **team_basic(t),
                    "points": pts,
                    "projected": dig(t, "team_projected_points", "total"),
                    "opponent": opp.get("name"), "opp_points": opp_pts,
                    "result": "" if m.get("status") != "postevent" else
                              ("T" if pts == opp_pts else "W" if pts > opp_pts else "L"),
                    "playoffs": m.get("is_playoffs"),
                })
    emit(rows, args)


def _player_row(p, names, extra=None):
    row = {
        "player": dig(p, "name", "full"),
        "pos": p.get("display_position"),
        "nfl_team": p.get("editorial_team_abbr"),
        "status": p.get("status", ""),
        "player_key": p.get("player_key"),
    }
    if extra:
        row.update(extra)
    if p.get("player_points"):
        row["fpts"] = dig(p, "player_points", "total")
    sel = p.get("selected_position")
    if sel:
        row = {"slot": dig(sel, "position"), **row}
    own = p.get("ownership")
    if own:
        row["owner"] = own.get("owner_team_name", own.get("ownership_type", ""))
    pct = p.get("percent_owned")
    if pct:
        row["pct_owned"] = dig(pct, "value")
    if p.get("player_stats"):
        row.update(stats_map(p["player_stats"], names))
    return row


def _stats_suffix(week):
    return f"stats;type=week;week={week}" if week else "stats;type=season"


def cmd_roster(y, args):
    lk = y.league_key(args.league, args.season)
    tk = f"{lk}.t.{args.team}"
    names = y.stat_names(lk)
    wk = f";week={args.week}" if args.week else ""
    fc = y.get(f"team/{tk}/roster{wk}/players/{_stats_suffix(args.week)}")
    team = fc.get("team", {})
    players = entities(dig(team, "roster", "players"), "player")
    rows = [_player_row(p, names) for p in players]
    print(f"{team.get('name')}  week {dig(team, 'roster', 'week', default=args.week or 'current')}\n")
    emit(rows, args, fc)


def cmd_players(y, args):
    lk = y.league_key(args.league, args.season)
    names = y.stat_names(lk)
    filt = ""
    if args.position:
        filt += f";position={args.position}"
    if args.status:
        filt += f";status={args.status}"
    if args.search:
        filt += f";search={urllib.parse.quote(args.search)}"
    if args.sort:
        filt += f";sort={args.sort}"
        if args.week:
            filt += f";sort_type=week;sort_week={args.week}"
        else:
            filt += ";sort_type=season"
    rows, start = [], 0
    while start < args.count:
        n = min(25, args.count - start)  # Yahoo caps player pages at 25
        fc = y.get(f"league/{lk}/players{filt};start={start};count={n}/{_stats_suffix(args.week)}")
        batch = entities(dig(fc, "league", "players"), "player")
        rows += [_player_row(p, names) for p in batch]
        if len(batch) < n:
            break
        start += n
    emit(rows, args)


def cmd_matchups(y, args):
    lk = y.league_key(args.league, args.season)
    tk = f"{lk}.t.{args.team}"
    wk = f";weeks={args.weeks}" if args.weeks else ""
    fc = y.get(f"team/{tk}/matchups{wk}")
    emit(_matchup_rows(dig(fc, "team", "matchups")), args, fc)


def cmd_transactions(y, args):
    lk = y.league_key(args.league, args.season)
    f = ""
    if args.type:
        f += f";types={args.type}"
    f += f";count={args.count}"
    fc = y.get(f"league/{lk}/transactions{f}")
    rows = []
    for tx in entities(dig(fc, "league", "transactions"), "transaction"):
        ts = tx.get("timestamp")
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(int(ts))) if ts else ""
        for p in entities(tx.get("players"), "player"):
            td = p.get("transaction_data", {})
            td = td[0] if isinstance(td, list) else td
            rows.append({
                "date": when, "tx_type": tx.get("type"), "status": tx.get("status"),
                "player": dig(p, "name", "full"), "pos": p.get("display_position"),
                "nfl_team": p.get("editorial_team_abbr"),
                "action": td.get("type"),
                "from": td.get("source_team_name") or td.get("source_type"),
                "to": td.get("destination_team_name") or td.get("destination_type"),
                "faab_bid": tx.get("faab_bid", ""),
            })
    emit(rows, args, fc)


def cmd_draft(y, args):
    lk = y.league_key(args.league, args.season)
    fc = y.get(f"league/{lk}/draftresults")
    picks = entities(dig(fc, "league", "draft_results"), "draft_result")
    tfc = y.get(f"league/{lk}/teams")
    tnames = {t.get("team_key"): t.get("name") for t in entities(dig(tfc, "league", "teams"), "team")}
    # resolve player names in batches of 25
    keys = [p.get("player_key") for p in picks if p.get("player_key")]
    pinfo = {}
    for i in range(0, len(keys), 25):
        pfc = y.get(f"league/{lk}/players;player_keys={','.join(keys[i:i+25])}")
        for p in entities(dig(pfc, "league", "players"), "player"):
            pinfo[p.get("player_key")] = p
    rows = []
    for d in picks:
        p = pinfo.get(d.get("player_key"), {})
        rows.append({"pick": d.get("pick"), "round": d.get("round"),
                     "team": tnames.get(d.get("team_key"), d.get("team_key")),
                     "player": dig(p, "name", "full", default=d.get("player_key")),
                     "pos": p.get("display_position"), "nfl_team": p.get("editorial_team_abbr"),
                     "cost": d.get("cost", "")})
    emit(rows, args, fc)


def cmd_raw(y, args):
    path = args.path
    if "{league}" in path:
        path = path.replace("{league}", y.league_key(args.league, args.season))
    data = y.get_raw(path) if args.unnormalized else clean(y.get(path))
    print(json.dumps(data, indent=2, default=str))



# --------------------------------------------------------------------------- league history
#
# Each Yahoo season is its own league; league metadata "renew" points at last year's league
# ("390_123456" -> "390.l.123456"). We walk that chain back, map every team to the manager's
# Yahoo account ID (guid) so name changes don't matter, and pull every matchup.
# Finished seasons are cached in ~/.yff/history_cache.json, so only the current season refetches.

HISTORY_CACHE = os.path.join(CONFIG_DIR, "history_cache.json")
# Version of what a cached season entry contains. Entries written before 1.4.0 have no "schema" key
# (= 1): no projections, win probabilities, matchup-of-the-week flags, playoff team count or roster
# slots. Those read as unknown; nothing is re-downloaded to fill them.
CACHE_SCHEMA = 2
HIDDEN = {"", "--hidden--", "-- hidden --", None}


def _renew_to_key(r):
    r = str(r or "").strip()
    if "_" in r:
        g, l = r.split("_", 1)
        return f"{g}.l.{l}"
    return None


def _primary_manager(t):
    mgrs = pluck(t.get("managers"), "manager")
    if not mgrs:
        return {}
    main = [m for m in mgrs if str(m.get("is_comanager", "0")) != "1"]
    return (main or mgrs)[0]


def _num(v, typ=float):
    """Yahoo sends numbers as strings, numbers or nothing; return typ(v) or None."""
    if v is None or v == "" or isinstance(v, (dict, list)):
        return None
    try:
        return typ(float(v)) if typ is int else typ(v)
    except (TypeError, ValueError):
        return None


def _flag(v):
    """Yahoo booleans arrive as "1"/"0", 1/0 or True/False; None stays None (unknown)."""
    if v is None or v == "":
        return None
    return str(v).strip().lower() in ("1", "true", "yes")


def _team_order(tk):
    try:
        return int(str(tk).rsplit(".t.", 1)[1])
    except (IndexError, ValueError):
        return 0


def fetch_season(y, lk, progress=None):
    meta = y.get(f"league/{lk}/settings")["league"]
    st = meta.get("settings", {})
    season = str(meta.get("season"))
    if progress:
        progress(f"Loading {season} season…")
    finished = str(meta.get("is_finished", "0")) == "1"
    start = int(meta.get("start_week") or 1)
    end = int(meta.get("end_week") or 17)
    cur = _num(meta.get("current_week"), int)
    last = end if finished else max(start, cur or start)
    playoff_start = int(st.get("playoff_start_week") or 0) or None
    positions = [{"position": str(p.get("position")), "count": _num(p.get("count"), int) or 0}
                 for p in pluck(st.get("roster_positions"), "roster_position")
                 if isinstance(p, dict) and p.get("position")]

    teams = {}
    for t in entities(dig(y.get(f"league/{lk}/teams"), "league", "teams"), "team"):
        m = _primary_manager(t)
        teams[t.get("team_key")] = {
            "team": t.get("name"),
            "logo": team_logo(t),
            "guid": m.get("guid"),
            "nickname": m.get("nickname"),
        }
    for t in entities(dig(y.get(f"league/{lk}/standings"), "league", "standings", "teams"), "team"):
        sd = t.get("team_standings", {})
        ot = sd.get("outcome_totals", {})
        teams.setdefault(t.get("team_key"), {}).update({
            "rank": sd.get("rank"), "w": ot.get("wins"), "l": ot.get("losses"), "t": ot.get("ties"),
            "pf": sd.get("points_for"), "pa": sd.get("points_against"),
            "seed": _num(sd.get("playoff_seed"), int), "clinched": _flag(t.get("clinched_playoffs")),
        })

    # Unfinished seasons also ask for the rest of the regular season in the same single call, so the
    # playoff odds know who plays whom. No extra requests unless Yahoo refuses the longer week list.
    fetch_last = last
    if not finished and playoff_start and last < playoff_start - 1:
        fetch_last = min(end, playoff_start - 1)

    def batch(hi):
        out = []
        fc = y.get(f"league/{lk}/teams/matchups;weeks=" + ",".join(str(w) for w in range(start, hi + 1)))
        for t in entities(dig(fc, "league", "teams"), "team"):
            out += entities(t.get("matchups"), "matchup")
        return out

    try:  # one call per season if Yahoo allows it
        matchups = batch(fetch_last)
    except YffError:
        try:
            if fetch_last == last:
                raise
            matchups = batch(last)
        except YffError:  # fallback: one call per week
            matchups = []
            for w in range(start, last + 1):
                fc = y.get(f"league/{lk}/scoreboard;week={w}")
                matchups += entities(dig(fc, "league", "scoreboard", "matchups"), "matchup")

    games, seen = [], set()
    for m in matchups:
        ts = entities(m.get("teams"), "team")
        if len(ts) != 2:
            continue
        k1, k2 = ts[0].get("team_key"), ts[1].get("team_key")
        sig = (str(m.get("week")), tuple(sorted([k1, k2])))
        if sig in seen:
            continue
        seen.add(sig)
        games.append({
            "week": int(m.get("week") or 0),
            "final": m.get("status") == "postevent",
            "status": m.get("status"),
            "playoffs": str(m.get("is_playoffs", "0")) == "1",
            "consolation": str(m.get("is_consolation", "0")) == "1",
            "t1": k1, "p1": float(dig(ts[0], "team_points", "total", default=0) or 0),
            "t2": k2, "p2": float(dig(ts[1], "team_points", "total", default=0) or 0),
            "winner": m.get("winner_team_key"),
            "gotw": _flag(m.get("is_matchup_of_the_week")),
            "proj1": _num(dig(ts[0], "team_projected_points", "total")),
            "proj2": _num(dig(ts[1], "team_projected_points", "total")),
            "wp1": _num(ts[0].get("win_probability")),
            "wp2": _num(ts[1].get("win_probability")),
        })
    games.sort(key=lambda g: g["week"])
    return {"schema": CACHE_SCHEMA, "league_key": lk, "name": meta.get("name"), "season": season,
            "finished": finished, "prev": _renew_to_key(meta.get("renew")), "playoff_start": playoff_start,
            "start_week": start, "end_week": end, "current_week": cur,
            "playoff_spots": _num(st.get("num_playoff_teams"), int), "num_teams": _num(meta.get("num_teams"), int),
            "roster_positions": positions, "teams": teams, "games": games}


def _write_json_atomic(path, data):
    """Write JSON to a temp file, then swap it in, so a crash never leaves half a cache behind."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def load_history_cache():
    if os.path.exists(HISTORY_CACHE):
        try:
            with open(HISTORY_CACHE) as f:
                return json.load(f)
        except (OSError, ValueError):
            pass
    return {}


def league_history(y, lk, refresh=False, progress=None):
    """Every season of the league, newest first in the chain. Finished seasons come from the cache
    (entries from older versions lack the newer fields; those simply read as unknown) and are never
    requested again unless refresh=True; the unfinished season is fetched fresh."""
    cache = load_history_cache()
    RESPONSES.final_keys.update(k for k, v in cache.items() if isinstance(v, dict) and v.get("finished"))
    seasons, key, seen = [], lk, set()
    while key and key not in seen:
        seen.add(key)
        entry = cache.get(key)
        if refresh or not entry or not entry.get("finished"):
            try:
                entry = fetch_season(y, key, progress)
            except YffError as e:
                if not seasons:
                    raise
                if progress:
                    progress(f"Stopped at {key}: {e}")
                break
            cache[key] = entry
            _write_json_atomic(HISTORY_CACHE, cache)
        seasons.append(entry)
        key = entry.get("prev")
    cfg = load_config()
    every = sorted(int(s["season"]) for s in seasons)
    first = cfg.get("first_season")
    if first and any(int(s["season"]) >= int(first) for s in seasons):
        # the league counts from this season; Yahoo's earlier ones are left out everywhere (and kept in the cache)
        seasons = [s for s in seasons if int(s["season"]) >= int(first)]
    h = assemble_history(seasons, cfg.get("person_aliases", {}))
    h["all_seasons"] = every
    return h


def assign_colors(seasons_by_person):
    """Identity color slots. People come in order of first appearance; each gets the lowest slot not held by
    anyone whose seasons overlap theirs, so no two people in the same season share a color and a replacement
    inherits the departed manager's slot. Earlier people are assigned first, so adding seasons never changes
    their colors (unless a departed manager comes back and now overlaps a later holder of the slot). If every
    slot is taken by someone overlapping (more than 12 people in one season), the slot whose holders overlap
    the fewest seasons is shared."""
    slots, n = {}, len(IDENTITY_COLORS)
    for pid, seasons in seasons_by_person:
        mine = set(seasons)
        clash = [0] * n
        for other, s2 in seasons_by_person:
            if other == pid:
                break
            shared = len(mine & set(s2))
            if shared:
                clash[slots[other]] += shared
        free = [i for i in range(n) if clash[i] == 0]
        slots[pid] = free[0] if free else min(range(n), key=lambda i: (clash[i], i))
    return slots


# Fixed manager identity colors: avatar discs with white (#FFFFFF) or near-white (#EAF0FA) initials on
# the dark navy UI (#0A1120 page, #15233C cards). Each has >= 5.4:1 contrast with white text and
# >= 4.7:1 with #EAF0FA, and >= 2.8:1 against #0A1120, so the disc reads as a shape. None is gold
# (#F5B82E is reserved for champions). Order interleaves hues so early managers differ most.
IDENTITY_COLORS = [
    "#2B63D9",  # royal blue
    "#C22D45",  # crimson
    "#17784C",  # emerald
    "#6E47D6",  # violet
    "#B04C14",  # burnt orange
    "#0B7270",  # teal
    "#B8336A",  # raspberry
    "#55731A",  # olive
    "#1A6FA3",  # cerulean
    "#A2348C",  # orchid
    "#8A4E2C",  # copper
    "#5C6784",  # slate
]


def _initials(name):
    words = [w for w in "".join(c if c.isalnum() else " " for c in str(name or "")).split() if w]
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[1][0]).upper()


def _unique_initials(people):
    """Two-letter monograms; when two managers would share one, use another letter of the name."""
    taken = {}
    for p in people:
        base = _initials(p["name"])
        cand = [base]
        letters = [c for c in str(p["name"] or "").upper() if c.isalnum()]
        if letters:
            cand += [letters[0] + c for c in letters[2:]] + [letters[0] + c for c in "XYZQJKV"]
        pick = next((c for c in cand if c not in taken), base)
        taken[pick] = p["id"]
        p["initials"] = pick


def _game_type(g):
    return "consolation" if g.get("consolation") else "playoffs" if g.get("playoffs") else "regular"


def _season_summary(s):
    """Season fields for /api/history. Cached entries from older versions lack some settings: those
    stay null, except what the games themselves show (the playoff field of a finished season)."""
    ps = s.get("playoff_start")
    spots = s.get("playoff_spots")
    if spots is None and s.get("finished"):
        teams = set()
        for g in s.get("games", []):
            if g.get("playoffs") and not g.get("consolation"):
                teams.update([g["t1"], g["t2"]])
        spots = len(teams) or None
    reg = ps - 1 if ps else None
    if reg is None and s.get("finished"):
        weeks = [g["week"] for g in s.get("games", []) if _game_type(g) == "regular"]
        reg = max(weeks) if weeks else None
    return {"season": s["season"], "name": s["name"], "finished": s["finished"], "league_key": s["league_key"],
            "playoff_spots": spots, "playoff_start": ps, "reg_weeks": reg,
            "current_week": s.get("current_week"), "has_rosters": False,
            "start_week": s.get("start_week"), "end_week": s.get("end_week"),
            "num_teams": s.get("num_teams") or len(s.get("teams", {})) or None,
            "roster_positions": s.get("roster_positions"), "schema": s.get("schema", 1)}


def _pregame_wp(p):
    """Yahoo's win_probability on a finished game is the final result (1 or 0), not the pre-game chance.
    Keep it only when it's a real probability between the two."""
    return p if isinstance(p, (int, float)) and 0 < p < 1 else None


def _team_norm(name):
    """A team name reduced for matching: lower case, letters and digits only, repeated letters collapsed
    ("Letssssss goooooo" and "Letsssssssss Goooo" both become "letsgo")."""
    t = re.sub(r"[^a-z0-9]", "", str(name or "").lower().replace("’", "'"))
    return re.sub(r"(.)\1+", r"\1", t)


def _same_team_name(a, b):
    """Two team names that are the same team: equal once reduced, or sharing a long start (Yahoo cuts long
    names, and people tweak the ending: "jeff's Splendid Team" / "jeff's Splendid Sh...")."""
    if not a or not b:
        return False
    if a == b:
        return True
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n >= 10 or (min(len(a), len(b)) >= 8 and (a.startswith(b) or b.startswith(a)))


def _resolve_people(seasons):
    """Who managed each team, season by season: {(season, team_key): pid}.

    Yahoo hides account ids (guid) for every manager in many leagues, so people are matched by Yahoo
    nickname. When the nickname is hidden too, the team is matched by its name instead: first to a named
    manager who used that team name in another season (and isn't already in this season), then to other
    hidden teams with the same name in other seasons. Anything still unsure stays separate, and the owner can
    merge it on the League details page."""
    out, named_team_names, hidden = {}, {}, []
    for s in seasons:
        yr = int(s["season"])
        for tk, t in s["teams"].items():
            guid, nick = t.get("guid"), t.get("nickname")
            if guid not in HIDDEN:
                pid = guid
            elif nick not in HIDDEN:
                pid = "nick:" + str(nick).strip().lower()
            else:
                hidden.append((yr, s["season"], tk, _team_norm(t.get("team"))))
                continue
            out[(s["season"], tk)] = pid
            named_team_names.setdefault(pid, set()).add(_team_norm(t.get("team")))
    in_season = {}
    for (season, tk), pid in out.items():
        in_season.setdefault(pid, set()).add(int(season))
    chains = []  # [{"key", "names", "years"}] for hidden teams nobody named claims
    for yr, season, tk, norm in sorted(hidden):
        owners = [pid for pid, names in named_team_names.items()
                  if yr not in in_season.get(pid, ()) and any(_same_team_name(norm, n) for n in names)]
        if len(owners) == 1:
            pid = owners[0]
        else:
            chain = next((c for c in chains if yr not in c["years"] and any(_same_team_name(norm, n) for n in c["names"])), None)
            if chain is None:
                chain = {"key": "team:" + (norm or tk), "names": set(), "years": set()}
                chains.append(chain)
            chain["names"].add(norm)
            chain["years"].add(yr)
            pid = chain["key"]
        out[(season, tk)] = pid
        in_season.setdefault(pid, set()).add(yr)
    return out


def assemble_history(seasons, aliases=None):
    """Turn raw seasons into people, games (per person) and season finishes."""
    aliases = aliases or {}
    seasons = sorted(seasons, key=lambda s: int(s["season"]))
    who = _resolve_people(seasons)
    people, team_pid, games, finishes, upcoming = {}, {}, [], [], []
    for s in seasons:
        for tk in sorted(s["teams"], key=_team_order):
            t = s["teams"][tk]
            nick = t.get("nickname")
            pid = who[(s["season"], tk)]
            for _ in range(10):  # follow merges (a -> b -> c), never in a loop
                if aliases.get(pid) in (None, pid):
                    break
                pid = aliases[pid]
            team_pid[(s["season"], tk)] = pid
            p = people.setdefault(pid, {"id": pid, "name": None, "teams": [], "logo": ""})
            if nick not in HIDDEN:
                p["name"] = nick  # latest season wins
            p["teams"].append({"season": s["season"], "team": t.get("team"), "team_key": tk})
            if t.get("logo"):
                p["logo"] = t["logo"]  # latest season wins
            finishes.append({
                "season": s["season"], "pid": pid, "team": t.get("team"),
                "rank": int(t["rank"]) if str(t.get("rank") or "").isdigit() else None,
                "finished": s["finished"], "team_key": tk, "seed": t.get("seed"),
            })
        for g in s["games"]:
            a, b = team_pid.get((s["season"], g["t1"])), team_pid.get((s["season"], g["t2"]))
            if not a or not b:
                continue
            row = {
                "season": int(s["season"]), "week": g["week"], "type": _game_type(g),
                "a": a, "b": b, "ap": g["p1"], "bp": g["p2"],
                "at": s["teams"].get(g["t1"], {}).get("team"), "bt": s["teams"].get(g["t2"], {}).get("team"),
                "gotw": g.get("gotw"), "ap_proj": g.get("proj1"), "bp_proj": g.get("proj2"),
                "a_wp": _pregame_wp(g.get("wp1")), "b_wp": _pregame_wp(g.get("wp2")),
            }
            if g["final"]:
                games.append(row)
            elif not s["finished"]:
                row["status"] = g.get("status")
                upcoming.append(row)
    order = list(people)  # insertion order = order of first appearance (oldest season, then team id)
    slots = assign_colors([(pid, sorted({int(t["season"]) for t in people[pid]["teams"]})) for pid in order])
    for pid in order:
        p = people[pid]
        if not p["name"]:
            p["name"] = p["teams"][-1]["team"] if p["teams"] else p["id"]
        p["latest_team"] = p["teams"][-1]["team"] if p["teams"] else ""
        yrs = sorted({int(t["season"]) for t in p["teams"]})
        p["since"] = yrs[0] if yrs else None
        p["seasons"] = len(yrs)
        p["color"] = IDENTITY_COLORS[slots[pid]]
    _unique_initials([people[pid] for pid in order])
    return {"seasons": [_season_summary(s) for s in seasons],
            "people": list(people.values()), "games": games, "finishes": finishes, "upcoming": upcoming}


def cmd_history(y, args):
    lk = y.league_key(args.league, args.season)
    h = league_history(y, lk, refresh=args.refresh, progress=lambda m: print(m, file=sys.stderr))
    names = {p["id"]: p["name"] for p in h["people"]}
    rows = [{"season": g["season"], "week": g["week"], "type": g["type"],
             "manager_a": names[g["a"]], "team_a": g["at"], "pts_a": g["ap"],
             "pts_b": g["bp"], "team_b": g["bt"], "manager_b": names[g["b"]]} for g in h["games"]]
    emit(rows, args, h)


# --------------------------------------------------------------------------- CLI

def main(argv=None):
    p = argparse.ArgumentParser(description="Pull stats from Yahoo Fantasy Football.",
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    p.add_argument("--version", action="version", version=f"Legacy Football {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, help_, league=True):
        sp = sub.add_parser(name, help=help_)
        if league:
            sp.add_argument("--league", help="league ID (from URL) or full key like 461.l.123456")
            sp.add_argument("--season", type=int, help="season year, e.g. 2024 (default: current)")
        sp.add_argument("--json", action="store_true", help="print JSON instead of a table")
        sp.add_argument("--csv", metavar="FILE", help="save rows to a CSV file")
        sp.add_argument("-v", "--verbose", action="store_true", help="show API URLs")
        return sp

    a = sub.add_parser("auth", help="one-time Yahoo sign-in")
    a.add_argument("--redirect-uri", help="redirect URI registered on your Yahoo app (default: oob)")

    u = sub.add_parser("use", help="set your default league ID")
    u.add_argument("league_id")

    sp = add("leagues", "list your NFL leagues", league=False)
    sp.add_argument("--season", type=int)
    add("settings", "scoring settings and roster slots")
    add("standings", "league standings")
    add("teams", "teams and managers")
    sp = add("scoreboard", "matchups and scores for a week")
    sp.add_argument("--week", type=int)
    sp = add("weekly-points", "every team's score for every week (great for CSV)")
    sp.add_argument("--start", type=int)
    sp.add_argument("--end", type=int)
    sp = add("roster", "a team's roster with player stats")
    sp.add_argument("--team", required=True, help="team ID number (see `teams`)")
    sp.add_argument("--week", type=int, help="week (omit for current roster + season stats)")
    sp = add("players", "search/sort league players with stats")
    sp.add_argument("--position", help="QB, RB, WR, TE, K, DEF, W/R/T ...")
    sp.add_argument("--status", help="A=all available, FA=free agents, W=waivers, T=taken")
    sp.add_argument("--search", help="name search")
    sp.add_argument("--sort", help="PTS (fantasy pts), AR (actual rank), OR (overall rank), or a stat_id")
    sp.add_argument("--week", type=int, help="stats/sort for this week (default: season)")
    sp.add_argument("--count", type=int, default=25)
    sp = add("matchups", "one team's matchups")
    sp.add_argument("--team", required=True)
    sp.add_argument("--weeks", help="comma list, e.g. 1,2,3")
    sp = add("transactions", "adds, drops, trades")
    sp.add_argument("--type", help="add, drop, trade, commish (comma list)")
    sp.add_argument("--count", type=int, default=25)
    add("draft", "draft results")
    sp = add("history", "every game in league history (all seasons), by manager account")
    sp.add_argument("--refresh", action="store_true", help="re-download finished seasons too")
    sp = add("raw", "call any API path; use {league} as a placeholder")
    sp.add_argument("path", help='e.g. "league/{league}/scoreboard;week=3"')
    sp.add_argument("--unnormalized", action="store_true", help="print Yahoo's JSON as-is")

    args = p.parse_args(argv)
    cfg = load_config()
    if args.cmd == "auth":
        return cmd_auth(args)
    if args.cmd == "use":
        return cmd_use(cfg, args)
    y = Yahoo(cfg, verbose=getattr(args, "verbose", False))
    HANDLERS[args.cmd](y, args)


HANDLERS = {
    "leagues": cmd_leagues, "settings": cmd_settings, "standings": cmd_standings,
    "teams": cmd_teams, "scoreboard": cmd_scoreboard, "weekly-points": cmd_weekly_points,
    "roster": cmd_roster, "players": cmd_players, "matchups": cmd_matchups,
    "transactions": cmd_transactions, "draft": cmd_draft, "raw": cmd_raw,
    "history": cmd_history,
}


if __name__ == "__main__":
    try:
        main()
    except YffError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
