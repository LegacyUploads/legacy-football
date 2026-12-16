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
import secrets
import sys
import threading
import traceback
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

import yff
import yff_demo

# --------------------------------------------------------------------------- settings

PORT = 8771  # unusual port so it won't collide with other local apps
TOKEN = secrets.token_urlsafe(16)  # blocks other websites from calling this local app
WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")  # not the current folder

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
_REAL_GET_RAW = yff.Yahoo.get_raw
_REAL_CACHE = yff.HISTORY_CACHE


def set_demo(on):
    DEMO["on"] = bool(on)
    yff.Yahoo.get_raw = yff_demo.get_raw if on else _REAL_GET_RAW
    yff.HISTORY_CACHE = os.path.join(yff.CONFIG_DIR, "demo_history_cache.json") if on else _REAL_CACHE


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
    y = yff.Yahoo(yff.load_config())
    yff.HANDLERS[name](y, ns)
    rows = [{k: ("" if v is None else v) for k, v in r.items()} for r in ns._collect]
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    return {"columns": cols, "rows": rows}


def api(path, body):
    cfg = yff.load_config()
    if path == "/api/status":
        return {"signed_in": DEMO["on"] or bool(cfg.get("refresh_token")),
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
        lk = body.get("league") or (None if DEMO["on"] else cfg.get("default_league"))
        if not lk:
            yff.die("pick a league first")
        y = yff.Yahoo(cfg)
        return yff.league_history(y, y.league_key(lk), refresh=bool(body.get("refresh")),
                                  progress=lambda m: print(m))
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
            count=num(body.get("count")) or 25, type=body.get("txtype"))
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

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self._send(200, page(), "text/html; charset=utf-8")
        found = static_file(path)
        if found:
            return self._send(200, *found)
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.headers.get("X-Token") != TOKEN:
            return self._send(403, {"error": "forbidden"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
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
