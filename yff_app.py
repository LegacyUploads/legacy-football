#!/usr/bin/env python3
"""
yff_app.py - point-and-click window for yff.py.

Double-click "Start Yahoo Stats.bat" (Windows) or run:  python yff_app.py
It opens in your browser at http://127.0.0.1:8765 and runs only on your computer.
Keep the black console window open while you use it; close it to quit.
"""

import argparse
import json
import secrets
import sys
import threading
import traceback
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import os

import yff
import yff_demo

DEMO = {"on": False}
_REAL_GET_RAW = yff.Yahoo.get_raw
_REAL_CACHE = yff.HISTORY_CACHE


def set_demo(on):
    DEMO["on"] = bool(on)
    yff.Yahoo.get_raw = yff_demo.get_raw if on else _REAL_GET_RAW
    yff.HISTORY_CACHE = os.path.join(yff.CONFIG_DIR, "demo_history_cache.json") if on else _REAL_CACHE

PORT = 8771  # unusual port so it won't collide with other local apps
TOKEN = secrets.token_urlsafe(16)  # blocks other websites from calling this local app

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


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, data, ctype="application/json"):
        payload = data if isinstance(data, bytes) else json.dumps(data, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if urlparse(self.path).path in ("/", "/index.html"):
            return self._send(200, PAGE.replace("__TOKEN__", TOKEN).encode(), "text/html; charset=utf-8")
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


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Legacy Football</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600;700&family=Barlow+Condensed:wght@600;700&display=swap" rel="stylesheet">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  /* Legacy Football: night-game navy, varsity gold for brand and trophy moments only,
     condensed scoreboard numerals. Chart colors (blue/orange, blue/red) validated on --panel. */
  :root {
    --bg:#0c1524; --panel:#132037; --panel2:#18284a; --line:#22324d; --text:#edf2f9; --muted:#8e9cb4;
    --gold:#f2b640; --gold-ink:#1d1606; --accent:#f2b640; --accent2:#ffd27a;
    --good:#3fb950; --bad:#eb6263; --s1:#338ced; --s2:#e76624; --neg:#eb6263; --grid:#22324d;
    --disp:"Barlow Condensed", "Arial Narrow", "Segoe UI", sans-serif;
    --body:"Barlow", "Segoe UI", system-ui, sans-serif;
  }
  * { box-sizing:border-box; }
  body { margin:0; font:15px/1.45 var(--body); background:var(--bg); color:var(--text);
         background-image: radial-gradient(1200px 500px at 20% -200px, rgba(51,140,237,.10), transparent 70%); background-attachment:fixed; }
  :focus-visible { outline:2px solid var(--gold); outline-offset:2px; }
  @media (prefers-reduced-motion: reduce) { * { animation:none !important; transition:none !important; } }

  header { display:flex; align-items:center; gap:14px; padding:12px 26px; border-bottom:1px solid var(--line);
           background:rgba(12,21,36,.85); backdrop-filter:blur(6px); position:sticky; top:0; z-index:30; }
  header h1 { margin:0; font:700 26px/1 var(--disp); letter-spacing:.01em; display:flex; align-items:baseline; gap:10px; }
  header h1 .mark { display:inline-block; width:12px; height:22px; background:var(--gold); border-radius:2px; transform:skewX(-14deg); align-self:center; }
  header h1 small { font:500 14px var(--body); color:var(--muted); letter-spacing:0; }
  header h1 #appVer { font-size:12px; padding:1px 7px; border:1px solid var(--line); border-radius:999px; align-self:center; }
  header .spacer { flex:1; }
  .pill { font-size:12.5px; padding:3px 10px; border-radius:999px; background:var(--line); color:var(--muted); white-space:nowrap; }
  .pill.ok { background:rgba(63,185,80,.14); color:#6fd17f; }
  main { padding:20px 26px 40px; max-width:1500px; }

  .bar { display:flex; flex-wrap:wrap; gap:14px; align-items:flex-end; background:var(--panel);
         border:1px solid var(--line); border-radius:12px; padding:14px 16px; }
  .bar.shared { background:transparent; border:0; padding:0 0 4px; }
  label { display:flex; flex-direction:column; gap:5px; font-size:13px; color:var(--muted); }
  select, input { background:#0f1a2d; color:var(--text); border:1px solid var(--line); border-radius:8px;
                  padding:8px 10px; font:inherit; min-width:120px; }
  select:hover, input:hover { border-color:#30456a; }
  select:focus, input:focus { outline:2px solid var(--gold); border-color:transparent; }
  button { background:var(--gold); color:var(--gold-ink); border:0; border-radius:8px; padding:9px 18px;
           font:700 15px var(--body); cursor:pointer; }
  button:hover { background:var(--accent2); }
  button.ghost { background:transparent; border:1px solid var(--line); color:var(--text); font-weight:600; }
  button.ghost:hover { border-color:#3a5480; background:rgba(255,255,255,.03); }
  button:disabled { opacity:.5; cursor:default; }
  .hidden { display:none !important; }
  .tools { display:flex; gap:10px; align-items:center; margin:16px 0 8px; }
  .tools .count { color:var(--muted); font-size:13px; flex:1; }
  .tablewrap { overflow:auto; max-height:calc(100vh - 260px); border:1px solid var(--line); border-radius:12px; background:var(--panel); }
  table { border-collapse:collapse; width:100%; font-size:14px; }
  th, td { padding:8px 12px; border-bottom:1px solid var(--line); white-space:nowrap; text-align:left; }
  th { position:sticky; top:0; background:var(--panel2); cursor:pointer; user-select:none; font-weight:600; color:var(--muted); font-size:13px; }
  th:hover { color:var(--text); }
  tbody tr:nth-child(even) td { background:rgba(255,255,255,.015); }
  tr:hover td { background:rgba(242,182,64,.06) !important; }
  td.num { text-align:right; font-variant-numeric:tabular-nums; }
  .msg { padding:34px; text-align:center; color:var(--muted); }
  .err { color:#ffb3b0; background:rgba(235,98,99,.1); border:1px solid rgba(235,98,99,.35);
         padding:10px 14px; border-radius:10px; margin-top:12px; white-space:pre-wrap; }
  dialog { background:var(--panel); color:var(--text); border:1px solid var(--line); border-radius:14px;
           width:min(560px, 92vw); padding:24px; max-height:92vh; overflow:auto; }
  dialog::backdrop { background:rgba(4,8,15,.7); }
  dialog h2 { margin:0 0 4px; font:700 26px var(--disp); }
  .step { border-left:3px solid var(--gold); padding:4px 0 4px 14px; margin:18px 0; }
  .step > b { display:block; margin-bottom:6px; }
  .step label { margin-top:8px; }
  .step input { width:100%; }
  a { color:var(--accent2); }
  .small { font-size:13px; color:var(--muted); }
  .row { display:flex; gap:10px; justify-content:flex-end; margin-top:14px; }
  .spin { display:inline-block; width:14px; height:14px; border:2px solid var(--muted);
          border-top-color:transparent; border-radius:50%; animation:s .8s linear infinite; vertical-align:-2px; }
  @keyframes s { to { transform:rotate(360deg); } }

  .tabs { display:flex; gap:2px; margin-left:22px; }
  .tab { background:transparent; color:var(--muted); border:0; padding:8px 14px; border-radius:8px; font:600 16px var(--body); }
  .tab:hover { background:rgba(255,255,255,.04); color:var(--text); }
  .tab.on { color:var(--text); box-shadow: inset 0 -3px 0 var(--gold); border-radius:8px 8px 0 0; }
  .shared { margin-bottom:12px; }
  .sub { display:flex; gap:6px; margin:16px 0 4px; flex-wrap:wrap; align-items:center; }
  .sub button { background:transparent; border:1px solid var(--line); color:var(--muted); font-weight:600; padding:7px 14px; border-radius:999px; }
  .sub button.on { border-color:var(--gold); color:var(--text); background:rgba(242,182,64,.10); }

  .cards { display:grid; grid-template-columns:repeat(auto-fill, minmax(230px, 1fr)); gap:10px; margin:14px 0; }
  .card { background:var(--panel2); border:1px solid var(--line); border-radius:12px; padding:12px 16px 14px; }
  .card .k { font-size:13.5px; color:var(--muted); font-weight:500; }
  .card .v { font:700 30px/1.05 var(--disp); margin-top:4px; font-variant-numeric:tabular-nums; letter-spacing:.01em; }
  .card .d { font-size:13px; color:var(--muted); margin-top:4px; }
  .card.hero { grid-column: span 2; background: linear-gradient(135deg, #1b2c50 0%, var(--panel2) 60%); border-color:#2e4470; }
  .card.hero .v { font-size:56px; }
  .card.hero .k { color:var(--text); font-weight:600; }
  .vs { align-self:center; color:var(--muted); font:700 20px var(--disp); padding-bottom:6px; }
  .win { color:#6fd17f; } .loss { color:#ff8a8a; }
  td.cell-good { background:rgba(51,140,237,.20) !important; } td.cell-bad { background:rgba(235,98,99,.16) !important; }
  td.cell-even { background:rgba(142,156,180,.10) !important; } td.diag { background:var(--bg) !important; }
  h3 { font:600 15px var(--body); margin:20px 0 8px; color:var(--muted); }

  .summary { background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:18px 20px 20px; margin-top:16px; }
  .summary .ttl { font:700 34px/1.05 var(--disp); letter-spacing:.005em; padding-left:14px; border-left:4px solid var(--gold); }
  .summary .desc { color:var(--muted); margin:6px 0 12px; max-width:78ch; }
  .summary .cards { margin:12px 0 4px; }
  .chartbox { margin-top:18px; }
  .chartbox .ctitle { font-size:14px; color:var(--text); font-weight:600; margin-bottom:8px; }
  svg.chart { width:100%; height:auto; display:block; overflow:visible; }
  svg.chart text { fill:var(--muted); font:12.5px var(--body); }
  svg.chart text.lbl { fill:var(--text); }
  svg.chart text.val { fill:var(--text); font-weight:600; font-variant-numeric:tabular-nums; }
  svg.chart [data-tip]:hover { opacity:.82; }
  .legend { display:flex; gap:16px; font-size:13.5px; margin:2px 0 10px; flex-wrap:wrap; }
  .legend i { display:inline-block; width:12px; height:12px; border-radius:3px; margin-right:6px; vertical-align:-1px; }
  #tip { position:fixed; pointer-events:none; background:#09111e; border:1px solid #30456a; color:var(--text);
         padding:7px 10px; border-radius:8px; font-size:13px; z-index:50; display:none; max-width:320px; box-shadow:0 8px 24px rgba(0,0,0,.45); }
  .split { display:flex; height:40px; border-radius:8px; overflow:hidden; gap:2px; margin:6px 0; }
  .split div { display:flex; align-items:center; justify-content:center; font:700 20px var(--disp); color:#fff; min-width:0; }
  .tape { max-width:820px; display:grid; grid-template-columns:1fr auto 1fr; gap:0; border:1px solid var(--line); border-radius:12px; overflow:hidden; margin-top:14px; background:var(--panel2); }
  .tape div { padding:9px 16px; border-bottom:1px solid var(--line); font-variant-numeric:tabular-nums; }
  .tape .m { color:var(--muted); text-align:center; font-size:13px; background:rgba(0,0,0,.12); }
  .tape .l { text-align:right; } .tape .best { font-weight:700; color:var(--text); }
  .tape .hd { font:700 22px var(--disp); display:flex; align-items:center; gap:8px; }
  .tape .l.hd { justify-content:flex-end; }
  .chip { display:inline-block; width:10px; height:10px; border-radius:3px; margin:0 6px; vertical-align:0; }
  .mcards { display:grid; grid-template-columns:repeat(auto-fill, minmax(300px,1fr)); gap:10px; }
  .mcard { background:var(--panel2); border:1px solid var(--line); border-radius:12px; padding:12px 14px; }
  .mrow { display:grid; grid-template-columns: 1fr 74px; gap:8px; align-items:center; margin:4px 0; }
  .mrow .nm { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .mrow .sc { text-align:right; font:700 22px var(--disp); font-variant-numeric:tabular-nums; }
  .mbar { height:6px; border-radius:0 4px 4px 0; background:var(--grid); grid-column: 1 / span 2; }

  /* avatars: Yahoo team logo when we have one, initials otherwise */
  .av { display:inline-flex; align-items:center; justify-content:center; width:26px; height:26px; border-radius:50%;
        background:#243a63; color:#d9e4f5; font:700 12px var(--body); flex:none; overflow:hidden; vertical-align:middle; margin-right:8px; }
  .av img { width:100%; height:100%; object-fit:cover; }
  .who { display:inline-flex; align-items:center; }
  .delta-up { color:#7db8f5; font-weight:700; } .delta-down { color:#ff8a8a; font-weight:700; }
  .tag { display:inline-block; font-size:12px; padding:1px 8px; border-radius:999px; border:1px solid var(--line); color:var(--muted); margin-left:6px; }
  .tag.in { border-color:rgba(51,140,237,.6); color:#9ccaf8; } .tag.out { border-color:rgba(235,98,99,.6); color:#ffaaaa; }
  .trophy { color:var(--gold); }

  .shell { display:flex; flex-wrap:wrap; min-height:100vh; }
  .side { flex:1 1 240px; max-width:264px; box-sizing:border-box; padding:22px 14px; background:#0f1a2d; border-right:1px solid var(--line);
          display:flex; flex-direction:column; gap:2px; position:sticky; top:0; height:100vh; overflow:auto; }
  .side .brand { display:flex; align-items:center; gap:10px; font:700 24px var(--disp); padding:2px 10px 12px; white-space:nowrap; }
  .side .mark { display:inline-block; flex:none; width:12px; height:24px; background:var(--gold); border-radius:2px; transform:skewX(-14deg); }
  .navgrp { font-size:13px; color:#62728f; padding:12px 12px 3px; }
  .nav { display:flex; align-items:center; gap:10px; width:100%; text-align:left; background:transparent; color:var(--muted);
         border:0; border-radius:10px; padding:7px 12px; font:600 15px var(--body); }
  .nav::before { content:""; width:7px; height:7px; border-radius:50%; background:#33476b; flex:none; }
  .nav:hover { background:rgba(255,255,255,.04); color:var(--text); }
  .nav.on { background:rgba(242,182,64,.12); color:var(--text); }
  .nav.on::before { background:var(--gold); }
  .sidefoot { margin-top:auto; padding:14px 6px 0; display:flex; flex-direction:column; gap:10px; }
  .sidefoot select { width:100%; min-width:0; }
  .content { flex:999 1 560px; min-width:0; box-sizing:border-box; padding:22px 34px 44px; }
  .topbar { display:flex; flex-wrap:wrap; align-items:flex-end; gap:12px; margin-bottom:16px; }
  .topbar h1 { margin:2px 0 0; font:700 46px/1 var(--disp); }
  #histSub > button { display:none; }
  @media (max-width: 820px) { .side { position:static; height:auto; max-width:none; } .content { padding:18px; } }
  body.stream .side { display:none !important; }
  body.stream { font-size:18px; }
  body.stream .tools, body.stream #signinBtn, body.stream #demoBtn, body.stream #streamBtn, body.stream .tabs,
  body.stream #histBar, body.stream .shared, body.stream #hCopy { display:none !important; }
  body.stream .card .v { font-size:40px; } body.stream .card.hero .v { font-size:72px; }
  body.stream .summary .ttl { font-size:48px; } body.stream .summary .desc { font-size:18px; }
  body.stream svg.chart text { font-size:15px; }
  body.stream svg.chart { max-width:none !important; }
  body.stream .tablewrap { max-height:none; }
  body.stream .tape { max-width:none; }
  #streamExit { position:fixed; right:16px; bottom:16px; z-index:40; }
</style></head>
<body>
<div class="shell">
<nav class="side" aria-label="Sections">
  <div class="brand"><span class="mark"></span>Legacy Football</div>
  <div class="navgrp">This season</div>
  <button class="nav" data-go="r:standings">Standings</button>
  <button class="nav" data-go="r:scoreboard">Scoreboard</button>
  <button class="nav" data-go="r:weekly-points">Weekly scoring</button>
  <button class="nav" data-go="r:versus">Team vs Team</button>
  <button class="nav" data-go="r:roster">Rosters</button>
  <button class="nav" data-go="r:matchups">Team schedule</button>
  <button class="nav" data-go="r:players">Players</button>
  <button class="nav" data-go="r:transactions">Transactions</button>
  <button class="nav" data-go="r:draft">Draft</button>
  <div class="navgrp">League history</div>
  <button class="nav" data-go="h:h2h">Head-to-head</button>
  <button class="nav" data-go="h:standings">All-time standings</button>
  <button class="nav" data-go="h:grid">Rivalry grid</button>
  <button class="nav" data-go="h:records">Records</button>
  <button class="nav" data-go="h:median">Median scoring</button>
  <button class="nav" data-go="h:swap">Schedule swap</button>
  <div class="navgrp">League</div>
  <button class="nav" data-go="r:teams">Teams and managers</button>
  <button class="nav" data-go="r:settings">Scoring settings</button>
  <div class="sidefoot">
    <label>League <select id="league"><option value="">Sign in first</option></select></label>
    <label>Season <select id="season"></select></label>
    <div class="small" style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span id="authPill" class="pill">Not signed in</span><span id="appVer"></span></div>
  </div>
</nav>
<div class="content">
  <div class="topbar">
    <div style="flex:1 1 260px;min-width:0">
      <div class="small" id="lgName"></div>
      <h1 id="pageTitle">Standings</h1>
    </div>
    <span id="demoPill" class="pill hidden" style="background:rgba(255,166,0,.18);color:#ffb340">Demo league, fake data</span>
    <button class="ghost" id="goBtn" title="Load this report again">Refresh</button>
    <button class="ghost" id="streamBtn" title="Hide the menu and enlarge everything for screen-sharing">Stream mode</button>
    <button class="ghost" id="demoBtn" title="Try the app with a made-up league">Demo mode: OFF</button>
    <button class="ghost" id="signinBtn">Sign in to Yahoo</button>
  </div>
<section id="tab-reports">
  <div class="bar" id="repBar">
    <label class="hidden">Report <select id="report"></select></label>
    <label data-f="team">Team <select id="team"></select></label>
    <label data-f="team2">vs Team <select id="team2"></select></label>
    <label data-f="vsyear">Year <select id="vsyear"></select></label>
    <label data-f="week">Week <select id="week"></select></label>
    <label data-f="position">Position <select id="position">
      <option value="">All</option><option>QB</option><option>RB</option><option>WR</option><option>TE</option>
      <option value="W/R/T">FLEX (W/R/T)</option><option>K</option><option>DEF</option></select></label>
    <label data-f="status">Status <select id="status">
      <option value="">All players</option><option value="A">All available</option>
      <option value="FA">Free agents</option><option value="W">On waivers</option><option value="T">Taken</option></select></label>
    <label data-f="sort">Sort by <select id="sort">
      <option value="PTS">Fantasy points</option><option value="OR">Overall rank</option>
      <option value="AR">Actual rank</option><option value="">Yahoo default</option></select></label>
    <label data-f="txtype">Type <select id="txtype">
      <option value="">All</option><option value="add">Adds</option><option value="drop">Drops</option>
      <option value="trade">Trades</option></select></label>
    <label data-f="count">How many <select id="count">
      <option>25</option><option selected>50</option><option>100</option><option>200</option></select></label>
    <label data-f="search">Name search <input id="search" placeholder="optional"></label>
  </div>
  <div id="err" class="err hidden"></div>
  <div id="summary" class="summary hidden"></div>
  <div class="tools">
    <span class="count" id="countLbl"></span>
    <input id="filter" placeholder="Filter rows…" style="min-width:200px">
    <button class="ghost" id="csvBtn" disabled>Download CSV</button>
  </div>
  <div class="tablewrap"><div class="msg" id="msg">Sign in, pick your league and a report, then hit <b>Get stats</b>.</div>
    <table id="tbl" class="hidden"><thead></thead><tbody></tbody></table></div>
</section>

<section id="tab-history" class="hidden">
  <div class="bar" id="histBar">
    <button id="histLoad">Load league history</button>
    <button class="ghost" id="histRefresh" title="Re-download every season from Yahoo">Re-download all seasons</button>
    <span class="small" id="histInfo">Pulls every season of your league (follows it back year to year) and matches people by Yahoo account, so team names don't matter. First load can take a minute; after that it's fast.</span>
  </div>
  <div id="histErr" class="err hidden"></div>
  <div id="histBody" class="hidden">
    <div class="sub" id="histSub">
      <button data-v="h2h" class="on">Head-to-Head</button>
      <button data-v="standings">All-Time Standings</button>
      <button data-v="grid">Rivalry Grid</button>
      <button data-v="records">League Records</button>
      <button data-v="median">Median Scoring</button>
      <span style="flex:1"></span>
      <label id="hFiltWrap" style="flex-direction:row;align-items:center;gap:8px">Games
        <select id="hFilter"><option value="all">All games</option><option value="regular">Regular season only</option><option value="playoffs">Playoffs only</option></select></label>
      <label id="hRangeWrap" style="flex-direction:row;align-items:center;gap:8px">Seasons
        <select id="hFrom"></select> to <select id="hTo"></select></label>
    </div>

    <div data-view="h2h">
      <div class="bar" style="margin-top:10px">
        <label style="min-width:240px">Manager <select id="hA"></select></label>
        <span class="vs">vs</span>
        <label style="min-width:240px">Manager <select id="hB"></select></label>
        <button class="ghost" id="hSwap" title="Swap sides">⇄ Swap</button>
        <span style="flex:1"></span>
        <button class="ghost" id="hCopy">Copy summary for the group chat</button>
      </div>
      <div class="cards" id="hCards"></div>
      <div id="hViz"></div>
      <h3>Every game</h3>
      <div class="tablewrap"><table id="hLog"><thead></thead><tbody></tbody></table></div>
    </div>
    <div data-view="standings" class="hidden">
      <h3>All-time standings, click a column to sort</h3>
      <div class="tablewrap"><table id="hStand"><thead></thead><tbody></tbody></table></div>
    </div>
    <div data-view="grid" class="hidden">
      <h3>Row manager's record vs column manager</h3>
      <div class="tablewrap"><table id="hGrid"><thead></thead><tbody></tbody></table></div>
    </div>
    <div data-view="swap" class="hidden">
      <div class="bar" style="margin-top:10px">
        <label>Season <select id="sSeason"></select></label>
        <span class="small" style="align-self:center;max-width:72ch">Each row keeps that team's own weekly scores and plays the schedule of the team in each column. When the schedule would make a team play itself, it plays the schedule's owner instead. Regular season only.</span>
      </div>
      <div id="sBody"></div>
    </div>
    <div data-view="median" class="hidden">
      <div class="bar" style="margin-top:10px">
        <label>Season <select id="mSeason"></select></label>
        <span class="small" style="align-self:center;max-width:70ch">Every week, each team also plays the league median: score above it for an extra win, below it for an extra loss. Seeds go by record, then points scored.</span>
      </div>
      <div id="mBody"></div>
    </div>
    <div data-view="records" class="hidden">
      <div class="cards" id="hRecords"></div>
    </div>
  </div>
</section>
</div>
</div>
<div id="tip"></div>
<button id="streamExit" class="hidden">Exit stream mode (Esc)</button>

<dialog id="authDlg">
  <h2>Connect your Yahoo account</h2>
  <div class="small">One-time setup. Your keys stay on this computer.</div>
  <div class="step"><b>1. Get Yahoo approval and make an app</b>
    Yahoo has to approve Fantasy API access first. Apply at
    <a href="https://sports.yahoo.com/developer/access/" target="_blank">sports.yahoo.com/developer/access</a> and sign the agreement they email you.
    <div class="small" style="margin-top:6px">Then create an app at <a href="https://developer.yahoo.com/apps/create/" target="_blank">developer.yahoo.com/apps/create</a>:
    Confidential Client, Redirect URI <b>https://localhost:8080</b>, Fantasy Sports (Read). Send its Client ID on
    Yahoo's <a href="https://sports.yahoo.com/developer/application-confirmation/" target="_blank">confirmation form</a>.</div>
  </div>
  <div class="step"><b>2. Paste the keys Yahoo shows you</b>
    <label>Client ID <input id="cid" autocomplete="off"></label>
    <label>Client Secret <input id="csec" type="password" autocomplete="off"></label>
    <label>Redirect URI <input id="ruri" value="https://localhost:8080"></label>
    <div class="small">Must match the Redirect URI on your Yahoo app exactly.</div>
    <div class="row" style="justify-content:flex-start"><button id="openYahoo">Open Yahoo sign-in</button></div>
  </div>
  <div class="step"><b>3. Agree, then paste the address</b>
    <div class="small">Yahoo sends you to a page that won't load. That's expected: copy the whole address from the address bar.</div>
    <label>Address (or code) from Yahoo <input id="code" autocomplete="off"></label>
  </div>
  <div id="authErr" class="err hidden"></div>
  <div class="row"><button class="ghost" id="tryDemo" style="margin-right:auto">Just try the demo instead</button><button class="ghost" id="cancelAuth">Cancel</button><button id="finishAuth">Finish</button></div>
</dialog>

<script>
const TOKEN = "__TOKEN__";
const $ = id => document.getElementById(id);
let STATUS = {}, DATA = {columns:[], rows:[]}, sortCol = null, sortDir = 1;

async function call(path, body={}) {
  const r = await fetch(path, {method:"POST", headers:{"Content-Type":"application/json","X-Token":TOKEN},
                               body: JSON.stringify(body)});
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
function showErr(el, e) { el.textContent = e ? (e.message || e) : ""; el.classList.toggle("hidden", !e); }
function opts(sel, items, keep) {
  const prev = sel.value; sel.innerHTML = "";
  for (const [v, t] of items) { const o = document.createElement("option"); o.value = v; o.textContent = t; sel.appendChild(o); }
  if (keep && [...sel.options].some(o => o.value === prev)) sel.value = prev;
}

async function init() {
  STATUS = await call("/api/status");
  $("appVer").textContent = "v" + STATUS.version;
  const y = STATUS.this_year, seasons = [];
  // NFL season year = the year it kicks off (Jan/Feb games belong to last year's season)
  const cur = new Date().getMonth() < 2 ? y - 1 : y;
  for (let s = cur; s >= cur - 10; s--) seasons.push([s, s]);
  opts($("season"), seasons);
  opts($("report"), Object.entries(STATUS.reports).map(([k, v]) => [k, v.label]));
  fillVsYears(seasons.map(s => s[0]));
  opts($("week"), [["", "Current"], ...Array.from({length:18}, (_, i) => [i+1, "Week " + (i+1)])]);
  $("ruri").value = STATUS.redirect_uri && STATUS.redirect_uri !== "oob" ? STATUS.redirect_uri : "https://localhost:8080";
  $("demoBtn").textContent = STATUS.demo ? "Demo mode: ON" : "Demo mode: OFF";
  $("demoPill").classList.toggle("hidden", !STATUS.demo);
  $("signinBtn").classList.toggle("hidden", STATUS.demo);
  setAuth(STATUS.signed_in);
  toggleFields();
  if (STATUS.signed_in) loadLeagues().then(() => { if ($("league").value) navTo("r:standings"); });
}
function setAuth(ok) {
  $("authPill").textContent = ok ? "Signed in" : "Not signed in";
  $("authPill").classList.toggle("ok", ok);
  $("signinBtn").textContent = ok ? "Re-connect Yahoo" : "Sign in to Yahoo";
  if (!ok) $("authDlg").showModal();
}
function toggleFields() {
  const f = (STATUS.reports[$("report").value] || {}).fields || [];
  document.querySelectorAll("[data-f]").forEach(el => el.classList.toggle("hidden", !f.includes(el.dataset.f)));
  $("repBar").classList.toggle("hidden", !f.length);
}

async function loadLeagues() {
  $("league").innerHTML = "<option>Loading…</option>";
  try {
    const d = await call("/api/leagues", {season: $("season").value});
    if (!d.rows.length) { opts($("league"), [["", "No leagues that season"]]); return; }
    opts($("league"), d.rows.map(r => [r.league_key, `${r.name} (${r.teams} teams)`]));
    const def = STATUS.default_league;
    const match = d.rows.find(r => r.league_key === def || String(r.league_id) === String(def));
    if (match) $("league").value = match.league_key;
    setLgName();
    loadTeams();
  } catch (e) { opts($("league"), [["", "Couldn't load leagues"]]); showErr($("err"), e); }
}
async function loadTeams() {
  if (!$("league").value) return;
  try {
    const d = await call("/api/teams", {league: $("league").value});
    const tm = d.rows.map(r => [r.team_id, `${r.team} — ${r.manager}`]);
    opts($("team"), tm, true); opts($("team2"), tm, true);
    if ($("team2").value === $("team").value && tm.length > 1) $("team2").value = tm[1][0];
  } catch (e) { showErr($("err"), e); }
}

async function go() {
  showErr($("err"), null);
  if (!$("league").value) return showErr($("err"), "Pick a league first.");
  const body = {report: $("report").value, league: $("league").value};
  for (const k of ["team","week","position","status","sort","txtype","count","search"]) body[k] = $(k).value;
  $("goBtn").disabled = true;
  $("msg").innerHTML = '<span class="spin"></span> Pulling from Yahoo…' +
     (body.report === "weekly-points" ? "<br><span class='small'>This one makes a call per week, give it a few seconds.</span>" : "");
  $("msg").classList.remove("hidden"); $("tbl").classList.add("hidden");
  $("summary").classList.add("hidden");
  try {
    if (body.report === "versus" && $("vsyear").value !== "cur") {
      if ($("team").value === $("team2").value) throw new Error("Pick two different teams.");
      if (!H) { $("msg").innerHTML = '<span class="spin"></span> Loading league history (first time takes about a minute)…'; await loadHistory(false); }
      if (!H) throw new Error("Couldn't load league history.");
      renderVersusHist($("vsyear").value);
    } else if (body.report === "versus") {
      if ($("team").value === $("team2").value) throw new Error("Pick two different teams.");
      $("msg").innerHTML = '<span class="spin"></span> Pulling every week of the season…';
      const [wp, st] = await Promise.all([call("/api/report", {...body, report: "weekly-points"}),
                                          call("/api/report", {...body, report: "standings"})]);
      DATA = versusData(wp, st); sortCol = null; render();
      renderVersus(wp, st);
    } else {
      DATA = await call("/api/report", body); sortCol = null; render();
      renderSummary(body.report, DATA.rows);
    }
    call("/api/default", {league: body.league});
  } catch (e) { $("msg").textContent = "No data."; showErr($("err"), e); }
  finally { $("goBtn").disabled = false; }
}

const isNum = v => v !== "" && v !== null && !isNaN(v);
function rowsView() {
  const q = $("filter").value.trim().toLowerCase();
  let rows = DATA.rows.filter(r => !q || DATA.columns.some(c => String(r[c]).toLowerCase().includes(q)));
  if (sortCol) rows = [...rows].sort((a, b) => {
    const x = a[sortCol], y = b[sortCol];
    return (isNum(x) && isNum(y) ? x - y : String(x).localeCompare(String(y))) * sortDir;
  });
  return rows;
}
function render() {
  const rows = rowsView();
  $("csvBtn").disabled = !DATA.rows.length;
  $("countLbl").textContent = DATA.rows.length ? `${rows.length} of ${DATA.rows.length} rows, click a column to sort` : "";
  if (!DATA.rows.length) { $("msg").textContent = "Yahoo returned no rows for that."; $("msg").classList.remove("hidden"); $("tbl").classList.add("hidden"); return; }
  $("msg").classList.add("hidden"); $("tbl").classList.remove("hidden");
  const hide = new Set(["player_key", "team_key", "url", "league_key", "logo"]);
  const cols = DATA.columns.filter(c => !hide.has(c));
  $("tbl").tHead.innerHTML = "<tr>" + cols.map(c =>
    `<th data-c="${c}">${c.replace(/_/g, " ")}${sortCol === c ? (sortDir > 0 ? " ▲" : " ▼") : ""}</th>`).join("") + "</tr>";
  const esc = s => String(s).replace(/[&<>"]/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[ch]));
  $("tbl").tBodies[0].innerHTML = rows.map(r => "<tr>" + cols.map(c =>
    `<td class="${isNum(r[c]) ? "num" : ""}">${esc(r[c])}</td>`).join("") + "</tr>").join("");
}
function downloadCsv() {
  const q = v => { const s = String(v ?? ""); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
  const lines = [DATA.columns.map(q).join(","), ...rowsView().map(r => DATA.columns.map(c => q(r[c])).join(","))];
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([lines.join("\r\n")], {type:"text/csv"}));
  a.download = `${$("report").value}-${$("season").value}.csv`; a.click();
}

$("report").onchange = toggleFields;
$("season").onchange = () => { fillVsYears([...$("season").options].map(o => o.value)); STATUS.signed_in && loadLeagues(); };
$("league").onchange = () => { loadTeams(); setLgName(); };
function setLgName() { const t = $("league").selectedOptions[0]?.textContent || ""; $("lgName").textContent = $("league").value ? t.replace(/ \(\d+ teams\)$/, "") : ""; }
$("goBtn").onclick = go;
$("filter").oninput = render;
$("csvBtn").onclick = downloadCsv;
$("tbl").tHead.onclick = e => { const c = e.target.dataset.c; if (!c) return;
  sortDir = sortCol === c ? -sortDir : (isNum(DATA.rows[0]?.[c]) ? -1 : 1); sortCol = c; render(); };
$("signinBtn").onclick = () => $("authDlg").showModal();
$("demoBtn").onclick = async () => { await call("/api/demo", {on: !STATUS.demo}); location.reload(); };
$("cancelAuth").onclick = () => $("authDlg").close();
$("tryDemo").onclick = async () => { await call("/api/demo", {on: true}); location.reload(); };
$("openYahoo").onclick = async () => {
  showErr($("authErr"), null);
  try { const d = await call("/api/auth/start", {client_id: $("cid").value, client_secret: $("csec").value, redirect_uri: $("ruri").value});
        window.open(d.url, "_blank"); $("code").focus(); }
  catch (e) { showErr($("authErr"), e); }
};
$("finishAuth").onclick = async () => {
  showErr($("authErr"), null);
  try { await call("/api/auth/finish", {code: $("code").value});
        $("authDlg").close(); STATUS.signed_in = true; setAuth(true); loadLeagues(); }
  catch (e) { showErr($("authErr"), e); }
};

// ============================================================ League history
let H = null, hView = "h2h";
const fmt = (n, d=1) => Number(n).toLocaleString(undefined, {minimumFractionDigits:d, maximumFractionDigits:d});
const esc2 = s => String(s ?? "").replace(/[&<>"]/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[ch]));
const NAME = id => (H.peopleById[id] || {}).name || id;
const gameLbl = g => `${g.season} Wk ${g.week}${g.type === "playoffs" ? " (playoffs)" : g.type === "consolation" ? " (consolation)" : ""}`;

document.querySelectorAll(".tab").forEach(b => b.onclick = () => {
  document.querySelectorAll(".tab").forEach(x => x.classList.toggle("on", x === b));
  $("tab-reports").classList.toggle("hidden", b.dataset.tab !== "reports");
  $("tab-history").classList.toggle("hidden", b.dataset.tab !== "history");
});

async function loadHistory(refresh) {
  showErr($("histErr"), null);
  if (!$("league").value) return showErr($("histErr"), "Pick your league at the top first.");
  $("histLoad").disabled = $("histRefresh").disabled = true;
  $("histInfo").innerHTML = '<span class="spin"></span> Pulling every season from Yahoo… (first time can take a minute)';
  try {
    H = await call("/api/history", {league: $("league").value, refresh});
    H.peopleById = Object.fromEntries(H.people.map(p => [p.id, p]));
    const yrs = H.seasons.map(s => s.season);
    $("histInfo").textContent = `${yrs.length} seasons (${yrs[0]}–${yrs[yrs.length-1]}), ${H.people.length} managers, ${H.games.length} games`;
    opts($("hFrom"), yrs.map(y => [y, y])); opts($("hTo"), yrs.map(y => [y, y]));
    $("hFrom").value = yrs[0]; $("hTo").value = yrs[yrs.length - 1];
    const ppl = [...H.people].sort((a, b) => a.name.localeCompare(b.name))
      .map(p => [p.id, `${p.name} (${p.latest_team})`]);
    opts($("hA"), ppl, true); opts($("hB"), ppl, true);
    if ($("hA").value === $("hB").value && ppl.length > 1) $("hB").value = ppl[1][0];
    $("histBody").classList.remove("hidden");
    fillVsYears([...yrs].reverse());
    opts($("mSeason"), [...[...yrs].reverse().map(y => [y, y]), ["all", "All seasons"]], true);
    opts($("sSeason"), [...yrs].reverse().map(y => [y, y]), true);
    $("histLoad").textContent = "Reload (new games only)";
    renderHistory();
  } catch (e) { $("histInfo").textContent = ""; showErr($("histErr"), e); }
  finally { $("histLoad").disabled = $("histRefresh").disabled = false; }
}

function hGames() {
  const f = $("hFilter").value, lo = +$("hFrom").value, hi = +$("hTo").value;
  return H.games.filter(g => g.season >= Math.min(lo, hi) && g.season <= Math.max(lo, hi) &&
    (f === "all" || g.type === f));
}
// orient a game from person `me`'s side
const side = (g, me) => g.a === me ? {me: g.ap, op: g.bp, opp: g.b, myTeam: g.at, oppTeam: g.bt}
                                   : {me: g.bp, op: g.ap, opp: g.a, myTeam: g.bt, oppTeam: g.at};
const res = (x, y) => x > y ? "W" : x < y ? "L" : "T";

function streaks(seq) { // seq of "W"/"L"/"T" oldest->newest
  let best = {W:0, L:0}, run = 0, cur = null;
  for (const r of seq) { if (r === cur) run++; else { cur = r; run = 1; } if (r in best) best[r] = Math.max(best[r], run); }
  let cr = 0, last = seq[seq.length - 1];
  for (let i = seq.length - 1; i >= 0 && seq[i] === last; i--) cr++;
  return {bestW: best.W, bestL: best.L, current: seq.length ? `${last}${cr}` : "—"};
}

function h2hStats(A, B) {
  const gs = hGames().filter(g => (g.a === A && g.b === B) || (g.a === B && g.b === A))
                     .sort((x, y) => x.season - y.season || x.week - y.week);
  const rows = gs.map(g => { const s = side(g, A); return {...g, ...s, r: res(s.me, s.op), m: s.me - s.op}; });
  const n = rows.length, w = rows.filter(r => r.r === "W").length, l = rows.filter(r => r.r === "L").length;
  const pa = rows.reduce((t, r) => t + r.me, 0), pb = rows.reduce((t, r) => t + r.op, 0);
  const by = (arr, f) => arr.length ? arr.reduce((a, b) => f(b) > f(a) ? b : a) : null;
  const po = rows.filter(r => r.type === "playoffs");
  return {rows, n, w, l, t: n - w - l, pa, pb,
    bigA: by(rows.filter(r => r.m > 0), r => r.m), bigB: by(rows.filter(r => r.m < 0), r => -r.m),
    close: by(rows, r => -Math.abs(r.m)), hiA: by(rows, r => r.me), hiB: by(rows, r => r.op),
    shootout: by(rows, r => r.me + r.op), streak: streaks(rows.map(r => r.r)),
    po: {w: po.filter(r => r.r === "W").length, l: po.filter(r => r.r === "L").length, n: po.length}};
}

const card = (k, v, d = "", cls = "") => `<div class="card ${cls}"><div class="k">${esc2(k)}</div><div class="v">${v}</div><div class="d">${d}</div></div>`;

function renderH2H() {
  const A = $("hA").value, B = $("hB").value, a = NAME(A), b = NAME(B);
  if (A === B) { $("hCards").innerHTML = card("Pick two different managers", "—"); fillLog([]); return; }
  const s = h2hStats(A, B);
  if (!s.n) { $("hCards").innerHTML = card(`${a} vs ${b}`, "Never played", "with the current filters"); fillLog([]); return; }
  const lead = s.w > s.l ? `${esc2(a)} leads` : s.l > s.w ? `${esc2(b)} leads` : "All square";
  const rec = `<span class="${s.w > s.l ? "win" : s.l > s.w ? "loss" : ""}">${s.w}-${s.l}${s.t ? "-" + s.t : ""}</span>`;
  const g = r => r ? gameLbl(r) : "";
  const st = s.streak.current, stWho = st[0] === "W" ? a : st[0] === "L" ? b : "Tied";
  $("hCards").innerHTML = [
    card(`${a} vs ${b}: all-time record`, rec, `${lead}, ${s.n} game${s.n > 1 ? "s" : ""}, ${fmt(100 * (s.w + s.t / 2) / s.n)}% for ${esc2(a)}`, "hero"),
    card("Total points", `${fmt(s.pa, 0)} – ${fmt(s.pb, 0)}`, `${esc2(a)} – ${esc2(b)}, difference ${s.pa - s.pb >= 0 ? "+" : ""}${fmt(s.pa - s.pb)}`),
    card("Average score", `${fmt(s.pa / s.n)} – ${fmt(s.pb / s.n)}`, `avg margin ${s.pa >= s.pb ? esc2(a) : esc2(b)} by ${fmt(Math.abs(s.pa - s.pb) / s.n)}`),
    card(`${a}'s biggest win`, s.bigA ? `+${fmt(s.bigA.m)}` : "—", s.bigA ? `${fmt(s.bigA.me)}–${fmt(s.bigA.op)}, ${g(s.bigA)}` : "never beat them"),
    card(`${b}'s biggest win`, s.bigB ? `+${fmt(-s.bigB.m)}` : "—", s.bigB ? `${fmt(s.bigB.op)}–${fmt(s.bigB.me)}, ${g(s.bigB)}` : "never beat them"),
    card("Closest game", s.close.m === 0 ? "TIE" : fmt(Math.abs(s.close.m)), `${fmt(s.close.me)}–${fmt(s.close.op)}, ${g(s.close)}`),
    card("Highest-scoring game", fmt(s.shootout.me + s.shootout.op), `combined, ${fmt(s.shootout.me)}–${fmt(s.shootout.op)}, ${g(s.shootout)}`),
    card(`${a}'s best score vs ${b}`, fmt(s.hiA.me), g(s.hiA)),
    card(`${b}'s best score vs ${a}`, fmt(s.hiB.op), g(s.hiB)),
    card("Current streak", st === "—" ? "—" : `${esc2(stWho)} ${st.slice(1)}`, st[0] === "T" ? "last game was a tie" : `${st.slice(1)} straight`),
    card("Longest win streak", `${s.streak.bestW} – ${s.streak.bestL}`, `${esc2(a)} – ${esc2(b)}`),
    card("Playoff meetings", s.po.n ? `${s.po.w}-${s.po.l}` : "0", s.po.n ? `${esc2(a)}'s playoff record vs ${esc2(b)}` : "never met in the playoffs"),
    card("First / last meeting", `${s.rows[0].season} / ${s.rows[s.n - 1].season}`, `last: ${s.rows[s.n-1].r === "W" ? esc2(a) : s.rows[s.n-1].r === "L" ? esc2(b) : "tie"} ${fmt(Math.max(s.rows[s.n-1].me, s.rows[s.n-1].op))}–${fmt(Math.min(s.rows[s.n-1].me, s.rows[s.n-1].op))}`),
  ].join("");
  fillLog(s.rows);
  $("hCopy").onclick = () => {
    const txt = `${a} vs ${b}, all-time (${s.n} games): ${s.w > s.l ? a + " leads" : s.l > s.w ? b + " leads" : "tied"} ` +
      `${Math.max(s.w, s.l)}-${Math.min(s.w, s.l)}${s.t ? "-" + s.t : ""}. ` +
      `Points ${fmt(s.pa)} to ${fmt(s.pb)} (avg ${fmt(s.pa / s.n)} to ${fmt(s.pb / s.n)}). ` +
      (s.bigA ? `${a}'s biggest win: by ${fmt(s.bigA.m)} (${g(s.bigA)}). ` : "") +
      (s.bigB ? `${b}'s biggest win: by ${fmt(-s.bigB.m)} (${g(s.bigB)}). ` : "") +
      (st !== "—" && st[0] !== "T" ? `${stWho} has won ${st.slice(1)} straight.` : "");
    navigator.clipboard.writeText(txt).then(() => { $("hCopy").textContent = "Copied ✓"; setTimeout(() => $("hCopy").textContent = "Copy summary for the group chat", 1500); });
  };
}

// generic sortable table: cols = [{k, label, num}]
function sortTable(tbl, cols, rows, rowHtml) {
  const st = tbl._sort || (tbl._sort = {});
  const draw = () => {
    let rs = rows;
    if (st.k) rs = [...rows].sort((x, y) => { const a = x[st.k], b = y[st.k];
      return (typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b))) * st.d; });
    tbl.tHead.innerHTML = "<tr>" + cols.map(c => `<th data-k="${c.k}">${c.label}${st.k === c.k ? (st.d > 0 ? " ▲" : " ▼") : ""}</th>`).join("") + "</tr>";
    tbl.tBodies[0].innerHTML = rs.map(rowHtml).join("") || `<tr><td colspan="${cols.length}" class="msg">No games with these filters.</td></tr>`;
  };
  tbl.tHead.onclick = e => { const k = e.target.dataset.k; if (!k) return;
    st.d = st.k === k ? -st.d : (typeof rows[0]?.[k] === "number" ? -1 : 1); st.k = k; draw(); };
  draw();
}
const td = (v, num) => `<td class="${num ? "num" : ""}">${v}</td>`;

function fillLog(rows) {
  const A = NAME($("hA").value), B = NAME($("hB").value);
  const data = [...rows].reverse().map(r => ({season: r.season, week: r.week, type: r.type, myTeam: r.myTeam, me: r.me, op: r.op, oppTeam: r.oppTeam, r: r.r, m: r.m}));
  sortTable($("hLog"), [
    {k:"season", label:"season"}, {k:"week", label:"week"}, {k:"type", label:"type"},
    {k:"myTeam", label:`${esc2(A)}'s team`}, {k:"me", label:esc2(A)}, {k:"op", label:esc2(B)},
    {k:"oppTeam", label:`${esc2(B)}'s team`}, {k:"r", label:"result"}, {k:"m", label:"margin"}],
    data, r => "<tr>" + td(r.season, 1) + td(r.week, 1) + td(r.type) + td(esc2(r.myTeam)) + td(fmt(r.me), 1) + td(fmt(r.op), 1) +
      td(esc2(r.oppTeam)) + `<td class="${r.r === "W" ? "win" : r.r === "L" ? "loss" : ""}">${r.r === "W" ? A + " won" : r.r === "L" ? B + " won" : "Tie"}</td>` +
      td((r.m > 0 ? "+" : "") + fmt(r.m), 1) + "</tr>");
}

function renderStandings() {
  const gs = hGames(), lo = Math.min(+$("hFrom").value, +$("hTo").value), hi = Math.max(+$("hFrom").value, +$("hTo").value);
  const S = {};
  const P = id => S[id] || (S[id] = {id, name: NAME(id), seasons: new Set(), w:0, l:0, t:0, pf:0, pa:0, n:0, pw:0, pl:0, titles:0, best:99});
  for (const g of gs) for (const me of [g.a, g.b]) {
    const s = side(g, me), p = P(me), r = res(s.me, s.op);
    p.n++; p.pf += s.me; p.pa += s.op; p.seasons.add(g.season);
    if (r === "W") p.w++; else if (r === "L") p.l++; else p.t++;
    if (g.type === "playoffs") { if (r === "W") p.pw++; else if (r === "L") p.pl++; }
  }
  for (const f of H.finishes) if (+f.season >= lo && +f.season <= hi && f.finished && f.rank) {
    const p = P(f.pid); p.seasons.add(+f.season); if (f.rank === 1) p.titles++; p.best = Math.min(p.best, f.rank);
  }
  const rows = Object.values(S).map(p => ({id: p.id, name: p.name, seasons: p.seasons.size, w: p.w, l: p.l, t: p.t,
    pct: p.n ? (p.w + p.t / 2) / p.n : 0, pf: p.pf, pa: p.pa, avg: p.n ? p.pf / p.n : 0, diff: p.pf - p.pa,
    po: p.pw + p.pl ? `${p.pw}-${p.pl}` : "—", titles: p.titles, best: p.best === 99 ? "—" : p.best}));
  rows.sort((a, b) => b.pct - a.pct);
  sortTable($("hStand"), [
    {k:"name", label:"manager"}, {k:"seasons", label:"seasons"}, {k:"w", label:"W"}, {k:"l", label:"L"}, {k:"t", label:"T"},
    {k:"pct", label:"win %"}, {k:"pf", label:"points for"}, {k:"pa", label:"points against"}, {k:"avg", label:"avg score"},
    {k:"diff", label:"point diff"}, {k:"po", label:"playoff W-L"}, {k:"titles", label:"🏆 titles"}, {k:"best", label:"best finish"}],
    rows, r => "<tr>" + td(whoHtml(r.id)) + td(r.seasons, 1) + td(r.w, 1) + td(r.l, 1) + td(r.t, 1) + td((100 * r.pct).toFixed(1) + "%", 1) +
      td(fmt(r.pf), 1) + td(fmt(r.pa), 1) + td(fmt(r.avg), 1) + td((r.diff >= 0 ? "+" : "") + fmt(r.diff), 1) + td(r.po, 1) +
      td(r.titles ? "🏆".repeat(Math.min(r.titles, 5)) + (r.titles > 5 ? ` ×${r.titles}` : "") : "", 0) + td(r.best, 1) + "</tr>");
}

function renderGrid() {
  const gs = hGames(), ppl = [...H.people].sort((a, b) => a.name.localeCompare(b.name));
  const rec = {};
  for (const g of gs) for (const me of [g.a, g.b]) {
    const s = side(g, me), key = me + "|" + s.opp, r = res(s.me, s.op);
    const o = rec[key] || (rec[key] = {W:0, L:0, T:0}); o[r]++;
  }
  $("hGrid").tHead.innerHTML = "<tr><th></th>" + ppl.map(p => `<th title="${esc2(p.latest_team)}">${esc2(p.name)}</th>`).join("") + "</tr>";
  $("hGrid").tBodies[0].innerHTML = ppl.map(r => `<tr><th style="position:sticky;left:0">${esc2(r.name)}</th>` + ppl.map(c => {
    if (r.id === c.id) return '<td class="diag"></td>';
    const o = rec[r.id + "|" + c.id];
    if (!o) return '<td class="small" style="text-align:center">—</td>';
    const cls = o.W > o.L ? "cell-good" : o.W < o.L ? "cell-bad" : "cell-even";
    return `<td class="${cls}" style="text-align:center;cursor:pointer" data-a="${r.id}" data-b="${c.id}">${o.W}-${o.L}${o.T ? "-" + o.T : ""}</td>`;
  }).join("") + "</tr>").join("");
  $("hGrid").tBodies[0].onclick = e => { const c = e.target.closest("td[data-a]"); if (!c) return;
    $("hA").value = c.dataset.a; $("hB").value = c.dataset.b; setView("h2h"); };
}

function renderRecords() {
  const gs = hGames();
  if (!gs.length) { $("hRecords").innerHTML = card("No games", "—"); return; }
  const scores = gs.flatMap(g => [{...g, who: g.a, pts: g.ap, opp: g.b, op: g.bp}, {...g, who: g.b, pts: g.bp, opp: g.a, op: g.ap}]);
  const max = (arr, f) => arr.reduce((a, b) => f(b) > f(a) ? b : a);
  const hi = max(scores, s => s.pts), lo = max(scores, s => -s.pts);
  const blow = max(gs, g => Math.abs(g.ap - g.bp)), close = max(gs.filter(g => g.ap !== g.bp), g => -Math.abs(g.ap - g.bp));
  const big = max(gs, g => g.ap + g.bp), small = max(gs, g => -(g.ap + g.bp));
  const winner = g => g.ap >= g.bp ? [g.a, g.ap, g.b, g.bp] : [g.b, g.bp, g.a, g.ap];
  const desc = g => { const [w, wp, l, lp] = winner(g); return `${esc2(NAME(w))} ${fmt(wp)} – ${esc2(NAME(l))} ${fmt(lp)}, ${gameLbl(g)}`; };
  // season totals (regular season) and streaks
  const seas = {}, seqs = {}, done = new Set(H.seasons.filter(x => x.finished).map(x => +x.season));
  for (const g of [...gs].sort((x, y) => x.season - y.season || x.week - y.week)) for (const me of [g.a, g.b]) {
    const s = side(g, me);
    if (g.type === "regular" && done.has(g.season)) { const k = me + "|" + g.season; seas[k] = (seas[k] || 0) + s.me; }
    (seqs[me] || (seqs[me] = [])).push(res(s.me, s.op));
  }
  const bestSeason = Object.entries(seas).reduce((a, b) => b[1] > a[1] ? b : a, ["|", 0]);
  const worstSeason = Object.entries(seas).reduce((a, b) => b[1] < a[1] ? b : a, ["|", Infinity]);
  const stk = Object.entries(seqs).map(([id, q]) => ({id, ...streaks(q)}));
  const wst = stk.reduce((a, b) => b.bestW > a.bestW ? b : a), lst = stk.reduce((a, b) => b.bestL > a.bestL ? b : a);
  const most = {}; for (const g of gs) { const k = [g.a, g.b].sort().join("|"); most[k] = (most[k] || 0) + 1; }
  const rival = Object.entries(most).reduce((a, b) => b[1] > a[1] ? b : a);
  $("hRecords").innerHTML = [
    card("Highest score ever", fmt(hi.pts), `${esc2(NAME(hi.who))} vs ${esc2(NAME(hi.opp))}, ${gameLbl(hi)}`),
    card("Lowest score ever", fmt(lo.pts), `${esc2(NAME(lo.who))} vs ${esc2(NAME(lo.opp))}, ${gameLbl(lo)}`),
    card("Biggest blowout", fmt(Math.abs(blow.ap - blow.bp)), desc(blow)),
    card("Closest game (not a tie)", close ? fmt(Math.abs(close.ap - close.bp)) : "—", close ? desc(close) : ""),
    card("Highest combined score", fmt(big.ap + big.bp), desc(big)),
    card("Lowest combined score", fmt(small.ap + small.bp), desc(small)),
    card("Most regular-season points (season)", bestSeason[1] ? fmt(bestSeason[1]) : "—", bestSeason[1] ? `${esc2(NAME(bestSeason[0].split("|")[0]))}, ${bestSeason[0].split("|")[1]}` : ""),
    card("Fewest regular-season points (season)", isFinite(worstSeason[1]) ? fmt(worstSeason[1]) : "—", isFinite(worstSeason[1]) ? `${esc2(NAME(worstSeason[0].split("|")[0]))}, ${worstSeason[0].split("|")[1]}` : "finished seasons only"),
    card("Longest win streak", wst.bestW, esc2(NAME(wst.id))),
    card("Longest losing streak", lst.bestL, esc2(NAME(lst.id))),
    card("Most-played matchup", rival[1] + " games", rival[0].split("|").map(id => esc2(NAME(id))).join(" vs ")),
    card("Total games in range", gs.length, `${new Set(gs.map(g => g.season)).size} seasons`),
  ].join("");
}

function setView(v) {
  hView = v;
  document.querySelectorAll("#histSub button").forEach(b => b.classList.toggle("on", b.dataset.v === v));
  document.querySelectorAll("[data-view]").forEach(d => d.classList.toggle("hidden", d.dataset.view !== v));
  renderHistory();
}
function renderHistory() {
  if (!H) return;
  $("hFiltWrap").classList.toggle("hidden", hView === "median" || hView === "swap");
  $("hRangeWrap").classList.toggle("hidden", hView === "median" || hView === "swap");
  ({h2h: renderH2H, standings: renderStandings, grid: renderGrid, records: renderRecords, median: renderMedian, swap: renderSwap})[hView]();
}
document.querySelectorAll("#histSub button").forEach(b => b.onclick = () => setView(b.dataset.v));
["hA", "hB", "hFilter", "hFrom", "hTo"].forEach(id => $(id).onchange = renderHistory);
$("hSwap").onclick = () => { const a = $("hA").value; $("hA").value = $("hB").value; $("hB").value = a; renderHistory(); };
$("histLoad").onclick = () => loadHistory(false);
$("histRefresh").onclick = () => loadHistory(true);
$("league").addEventListener("change", () => { H = null; $("histBody").classList.add("hidden"); $("histLoad").textContent = "Load league history"; });

// ============================================================ charts (hand-built SVG, dark palette validated)
const C = {s1: "#338ced", s2: "#e76624", neg: "#eb6263", mute: "#3a4757", grid: "#2a3542"};
const N = v => { const x = parseFloat(v); return isNaN(x) ? 0 : x; };
const f1 = v => fmt(v, 1);
const tipAttr = s => `data-tip="${esc2(s)}"`;

// horizontal bars: items [{label, value, color, tip, note}]
function hbar(items, {height = 16, gap = 5, labelW = 190, valFmt = f1, max} = {}) {
  const W = 720, plotW = W - labelW - 80, m = max ?? Math.max(...items.map(i => i.value), 1);
  const H = items.length * (height + gap);
  const rows = items.map((it, i) => {
    const y = i * (height + gap), w = Math.max(2, plotW * Math.max(0, it.value) / m);
    return `<text class="lbl" x="${labelW - 10}" y="${y + height / 2 + 4}" text-anchor="end">${esc2(it.label.length > 30 ? it.label.slice(0, 29) + "…" : it.label)}</text>
      <path d="M${labelW},${y} h${w - 4} a4,4 0 0 1 4,4 v${height - 8} a4,4 0 0 1 -4,4 h-${w - 4} z" fill="${it.color || C.s1}" ${tipAttr(it.tip || `${it.label}: ${valFmt(it.value)}`)}/>
      <text class="val" x="${labelW + w + 8}" y="${y + height / 2 + 4}">${valFmt(it.value)}${it.note ? ` <tspan style="fill:var(--muted);font-weight:400">${esc2(it.note)}</tspan>` : ""}</text>`;
  }).join("");
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${rows}</svg>`;
}

// vertical bars around zero: items [{x, value, color, tip}]
function vbars(items, {H = 170, yLabel = ""} = {}) {
  const W = 820, L = 46, R = 10, T = 14, B = 26, n = items.length;
  const mx = Math.max(...items.map(i => Math.abs(i.value)), 1), mn = Math.min(0, ...items.map(i => i.value));
  const hasNeg = mn < 0, top = mx, bot = hasNeg ? -mx : 0;
  const y = v => T + (H - T - B) * (top - v) / (top - bot);
  const slot = (W - L - R) / n, bw = Math.max(3, Math.min(26, slot - 3));
  const ticks = hasNeg ? [top, top / 2, 0, -top / 2, -top] : [top, top / 2, 0];
  let s = ticks.map(t => `<line x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}" stroke="${t === 0 ? "#556273" : C.grid}" stroke-width="1"/>
     <text x="${L - 6}" y="${y(t) + 4}" text-anchor="end">${t > 0 && hasNeg ? "+" : ""}${Math.round(t)}</text>`).join("");
  const every = Math.ceil(n / 18);
  items.forEach((it, i) => {
    const cx = L + slot * i + slot / 2, y0 = y(0), y1 = y(it.value), h = Math.max(2, Math.abs(y1 - y0)), up = it.value >= 0;
    const r = Math.min(4, bw / 2, h);
    const d = up ? `M${cx - bw / 2},${y0} v-${h - r} a${r},${r} 0 0 1 ${r},-${r} h${bw - 2 * r} a${r},${r} 0 0 1 ${r},${r} v${h - r} z`
                 : `M${cx - bw / 2},${y0} v${h - r} a${r},${r} 0 0 0 ${r},${r} h${bw - 2 * r} a${r},${r} 0 0 0 ${r},-${r} v-${h - r} z`;
    s += `<path d="${d}" fill="${it.color}" ${tipAttr(it.tip)}/><rect x="${cx - slot / 2}" y="${T}" width="${slot}" height="${H - T - B}" fill="transparent" ${tipAttr(it.tip)}/>`;
    if (i % every === 0) s += `<text x="${cx}" y="${H - 8}" text-anchor="middle">${esc2(it.x)}</text>`;
  });
  if (yLabel) s += `<text x="${L}" y="9">${esc2(yLabel)}</text>`;
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

// line chart: series [{name, color, values:[number|null]}], xs labels
function lines(series, xs, {H = 200, mark = []} = {}) {
  const W = 820, L = 46, R = 120, T = 12, B = 26;
  const all = series.flatMap(s => s.values.filter(v => v != null));
  const lo = Math.floor(Math.min(...all) / 10) * 10 - 5, hi = Math.ceil(Math.max(...all) / 10) * 10 + 5;
  const x = i => L + (W - L - R) * (xs.length < 2 ? 0.5 : i / (xs.length - 1)), y = v => T + (H - T - B) * (hi - v) / (hi - lo);
  const step = Math.ceil((hi - lo) / 5 / 10) * 10 || 10;
  let s = "";
  for (let t = Math.ceil(lo / step) * step; t <= hi; t += step)
    s += `<line x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}" stroke="${C.grid}"/><text x="${L - 6}" y="${y(t) + 4}" text-anchor="end">${t}</text>`;
  mark.forEach(i => s += `<rect x="${x(i) - 9}" y="${T}" width="18" height="${H - T - B}" fill="rgba(255,255,255,.06)" rx="4"/>`);
  const every = Math.ceil(xs.length / 18);
  xs.forEach((l, i) => { if (i % every === 0) s += `<text x="${x(i)}" y="${H - 8}" text-anchor="middle">${esc2(l)}</text>`; });
  series.forEach(se => {
    const pts = se.values.map((v, i) => v == null ? null : [x(i), y(v)]);
    let d = "", pen = false;
    pts.forEach(p => { if (!p) { pen = false; return; } d += (pen ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1); pen = true; });
    s += `<path d="${d}" fill="none" stroke="${se.color}" stroke-width="2" stroke-linejoin="round"/>`;
    pts.forEach((p, i) => { if (p) s += `<circle cx="${p[0]}" cy="${p[1]}" r="4" fill="${se.color}" stroke="var(--panel)" stroke-width="2"/>`; });
    const li = se.values.map((v, i) => v == null ? -1 : i).filter(i => i >= 0).pop();
    if (li != null) s += `<text class="lbl" x="${x(li) + 10}" y="${y(se.values[li]) + 4}">${esc2(se.name.length > 14 ? se.name.slice(0, 13) + "…" : se.name)}</text>`;
  });
  // hover columns
  xs.forEach((l, i) => {
    const tip = `${l}: ` + series.map(se => `${se.name} ${se.values[i] == null ? "—" : f1(se.values[i])}`).join(", ");
    const wcol = (W - L - R) / Math.max(1, xs.length - 1);
    s += `<rect x="${x(i) - wcol / 2}" y="${T}" width="${wcol}" height="${H - T - B}" fill="transparent" ${tipAttr(tip)}/>`;
  });
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

// heatmap teams x weeks, single-hue blue ramp (dark mode: dim -> bright)
// heat scale like the ISP packet-loss PDF: green (low) -> yellow -> orange -> red -> deep red (high)
const HEAT = ["#2e7d4f", "#6aa84f", "#c9c13a", "#f2b33a", "#f07d32", "#e0423a", "#a8161c"];
const HEAT_DARK_TEXT = new Set(["#6aa84f", "#c9c13a", "#f2b33a", "#f07d32"]);
function heat(rowsL, colsL, val, {cellH = 20} = {}) {
  const cw = Math.max(34, Math.min(52, 640 / colsL.length)), L = 170, T = 20, W = L + cw * colsL.length, H = T + rowsL.length * (cellH + 2);
  const vs = []; rowsL.forEach(r => colsL.forEach(c => { const v = val(r, c); if (v != null) vs.push(v); }));
  const sorted = [...vs].sort((x, y) => x - y), q = p => sorted[Math.min(sorted.length - 1, Math.floor(p * sorted.length))];
  const lo = q(0.05), hi = q(0.95), step = (hi - lo) / (HEAT.length - 2);
  // band edges: below lo, then equal steps, then above hi (rounded to whole points for the legend)
  const edges = Array.from({length: HEAT.length - 1}, (_, k) => Math.round(lo + step * k));
  const band = v => { let k = 0; while (k < edges.length && v >= edges[k]) k++; return k; };
  let s = colsL.map((c, j) => `<text x="${L + cw * j + cw / 2}" y="13" text-anchor="middle">${esc2(c)}</text>`).join("");
  rowsL.forEach((r, i) => {
    const yy = T + i * (cellH + 2);
    s += `<text class="lbl" x="${L - 8}" y="${yy + cellH / 2 + 4}" text-anchor="end">${esc2(r.length > 24 ? r.slice(0, 23) + "…" : r)}</text>`;
    colsL.forEach((c, j) => {
      const v = val(r, c); if (v == null) return;
      const fill = HEAT[band(v)];
      s += `<rect x="${L + cw * j + 1}" y="${yy}" width="${cw - 2}" height="${cellH}" rx="3" fill="${fill}" ${tipAttr(`${r}, ${c}: ${f1(v)}`)}/>`;
      s += `<text x="${L + cw * j + cw / 2}" y="${yy + cellH / 2 + 4}" text-anchor="middle" style="fill:${HEAT_DARK_TEXT.has(fill) ? "#14181d" : "#ffffff"};font-size:11px;font-weight:600;pointer-events:none">${Math.round(v)}</text>`;
    });
  });
  const labels = HEAT.map((_, k) => k === 0 ? `under ${edges[0]}` : k === HEAT.length - 1 ? `${edges[k - 1]}+` : `${edges[k - 1]}–${edges[k] - 1}`);
  const lg = `<div class="legend" style="gap:2px;align-items:stretch">${HEAT.map((c, k) => `<span style="background:${c};color:${HEAT_DARK_TEXT.has(c) ? "#14181d" : "#fff"};padding:3px 9px;border-radius:3px;font-size:12px;font-weight:600">${labels[k]}</span>`).join("")}</div>`;
  return lg + `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}
const legendHtml = items => `<div class="legend">${items.map(([c, l]) => `<span><i style="background:${c}"></i>${esc2(l)}</span>`).join("")}</div>`;
const box = (title, svg, extra = "") => `<div class="chartbox"><div class="ctitle">${esc2(title)}</div>${extra}${svg}</div>`;

// tooltip
document.addEventListener("mousemove", e => {
  const t = e.target.closest && e.target.closest("[data-tip]"), tip = $("tip");
  if (!t) { tip.style.display = "none"; return; }
  tip.textContent = t.getAttribute("data-tip"); tip.style.display = "block";
  const x = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8), y = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8);
  tip.style.left = x + "px"; tip.style.top = y + "px";
});

// ============================================================ report summaries
const ctxLabel = () => {
  const wk = $("week").value, lg = $("league").selectedOptions[0]?.textContent?.replace(/ \(\d+ teams\)$/, "") || "";
  return {lg, season: $("season").value, wk};
};
const teamName = sel => ($(sel).selectedOptions[0]?.textContent || "").split(" — ")[0];

function showSummary(title, desc, cards, charts) {
  $("summary").innerHTML = `<div class="ttl">${esc2(title)}</div><div class="desc">${esc2(desc)}</div>` +
    (cards.length ? `<div class="cards">${cards.join("")}</div>` : "") + (charts || "");
  $("summary").classList.remove("hidden");
}

function renderSummary(rep, rows) {
  if (!rows.length) return;
  const {lg, season, wk} = ctxLabel();
  const by = (arr, f) => arr.reduce((a, b) => f(b) > f(a) ? b : a);
  if (rep === "standings") {
    const lead = rows.find(r => +r.rank === 1) || rows[0], pf = by(rows, r => N(r.PF)), pa = by(rows, r => N(r.PA));
    const hot = by(rows, r => r.streak?.[0] === "W" ? N(r.streak.slice(1)) : 0);
    const items = [...rows].sort((a, b) => N(b.PF) - N(a.PF)).map(r => ({label: r.team, value: N(r.PF), note: `${r.W}-${r.L}${N(r.T) ? "-" + r.T : ""}`,
      color: C.s1, tip: `${r.team} (${r.manager}): ${f1(N(r.PF))} PF, ${f1(N(r.PA))} PA, ${r.W}-${r.L}`}));
    showSummary(`${season} standings`, "Where every team stands right now: record, points scored (PF) and points allowed (PA).",
      [card("In first place", esc2(lead.team), `${lead.W}-${lead.L}${N(lead.T) ? "-" + lead.T : ""}, ${esc2(lead.manager)}`),
       card("Most points scored", f1(N(pf.PF)), `${esc2(pf.team)} (${pf.W}-${pf.L})`),
       card("Toughest schedule", f1(N(pa.PA)), `points against, ${esc2(pa.team)}`),
       card("Hottest streak", hot.streak?.[0] === "W" ? `W${hot.streak.slice(1)}` : "—", esc2(hot.team))],
      box("Points scored this season (record shown at the end of each bar)", hbar(items)));
  } else if (rep === "scoreboard") {
    const done = rows.filter(r => r.pts1 !== "" && r.pts2 !== "");
    const scores = done.flatMap(r => [{t: r.team1, p: N(r.pts1), o: r.team2}, {t: r.team2, p: N(r.pts2), o: r.team1}]);
    const hi = by(scores, s => s.p), lo = by(scores, s => -s.p);
    const close = by(done, r => -Math.abs(N(r.pts1) - N(r.pts2))), blow = by(done, r => Math.abs(N(r.pts1) - N(r.pts2)));
    const mx = Math.max(...scores.map(s => s.p), 1);
    const mc = done.map(r => {
      const a = N(r.pts1), b = N(r.pts2), wa = a >= b;
      const row = (n, p, win) => `<div class="mrow"><span class="nm" style="${win ? "font-weight:700" : "color:var(--muted)"}">${esc2(n)}</span><span class="sc">${f1(p)}</span>
        <div class="mbar" style="width:${100 * p / mx}%;background:${win ? C.s1 : C.mute}" ${tipAttr(`${n}: ${f1(p)}`)}></div></div>`;
      return `<div class="mcard">${row(r.team1, a, wa)}${row(r.team2, b, !wa)}<div class="small" style="margin-top:4px">${r.status === "postevent" ? "Final" : "In progress"}, margin ${f1(Math.abs(a - b))}${r.playoffs === "1" ? ", playoffs" : ""}</div></div>`;
    }).join("");
    showSummary(`Week ${rows[0].week} scoreboard, ${season}`, "Every matchup for the week. The winner's bar is blue.",
      [card("Top score", f1(hi.p), `${esc2(hi.t)} vs ${esc2(hi.o)}`), card("Lowest score", f1(lo.p), `${esc2(lo.t)} vs ${esc2(lo.o)}`),
       card("Closest game", f1(Math.abs(N(close.pts1) - N(close.pts2))), `${esc2(close.team1)} vs ${esc2(close.team2)}`),
       card("Biggest blowout", f1(Math.abs(N(blow.pts1) - N(blow.pts2))), `${esc2(N(blow.pts1) > N(blow.pts2) ? blow.team1 : blow.team2)} won`)],
      `<div class="chartbox"><div class="mcards">${mc}</div></div>`);
  } else if (rep === "weekly-points") {
    const done = rows.filter(r => r.result !== "" || N(r.points) > 0);
    const teams = [...new Set(done.map(r => r.team))], weeks = [...new Set(done.map(r => +r.week))].sort((a, b) => a - b);
    const m = {}; done.forEach(r => m[r.team + "|" + r.week] = N(r.points));
    const stats = teams.map(t => { const v = weeks.map(w => m[t + "|" + w]).filter(x => x != null);
      const avg = v.reduce((a, b) => a + b, 0) / v.length, sd = Math.sqrt(v.reduce((a, b) => a + (b - avg) ** 2, 0) / v.length);
      return {t, avg, sd, hi: Math.max(...v)}; });
    const topWeek = {}; weeks.forEach(w => { const best = by(teams.filter(t => m[t + "|" + w] != null), t => m[t + "|" + w]); topWeek[best] = (topWeek[best] || 0) + 1; });
    const hiRow = by(done, r => N(r.points)), avgT = by(stats, s => s.avg), steady = by(stats, s => -s.sd), tw = by(Object.entries(topWeek), e => e[1]);
    const order = [...stats].sort((a, b) => b.avg - a.avg).map(s => s.t);
    showSummary(`${season} weekly scoring`, "Every team's score, every week, as a heat map: the redder the square, the bigger the week, and green means a low score. Teams are sorted by average.",
      [card("Best single week", f1(N(hiRow.points)), `${esc2(hiRow.team)}, week ${hiRow.week}`),
       card("Highest average", f1(avgT.avg), esc2(avgT.t)),
       card("Most consistent", `±${f1(steady.sd)}`, `${esc2(steady.t)} (smallest week-to-week swing)`),
       card("Most weeks as top scorer", tw[1], esc2(tw[0]))],
      box("Points by week", heat(order, weeks.map(w => "Wk " + w), (r, c) => m[r + "|" + c.slice(3)] ?? null)));
  } else if (rep === "roster") {
    const tn = teamName("team"), st = rows.filter(r => r.slot !== "BN" && r.slot !== "IR"), bn = rows.filter(r => r.slot === "BN");
    const sum = a => a.reduce((t, r) => t + N(r.fpts), 0), top = by(rows, r => N(r.fpts)), btop = bn.length ? by(bn, r => N(r.fpts)) : null;
    const items = [...rows].sort((a, b) => N(b.fpts) - N(a.fpts)).map(r => ({label: `${r.player} (${r.slot || r.pos})`, value: N(r.fpts),
      color: r.slot === "BN" ? C.mute : C.s1, tip: `${r.player}, ${r.pos} ${r.nfl_team}, ${r.slot === "BN" ? "bench" : "starting " + r.slot}: ${f1(N(r.fpts))} pts`}));
    showSummary(`${tn}: ${wk ? "week " + wk + " roster" : season + " roster"}`, `Each player's fantasy points ${wk ? "for the week" : "for the season so far"}. Blue = starters, gray = bench.`,
      [card("Starters total", f1(sum(st)), `${st.length} starters`), card("Points left on bench", f1(sum(bn)), btop ? `best: ${esc2(btop.player)} ${f1(N(btop.fpts))}` : ""),
       card("Top scorer", f1(N(top.fpts)), `${esc2(top.player)}, ${top.pos}`)],
      box("Fantasy points by player", legendHtml([[C.s1, "Starter"], [C.mute, "Bench"]]) + hbar(items, {height: 15, gap: 4})));
  } else if (rep === "matchups") {
    const tn = teamName("team");
    const g = rows.filter(r => r.status === "postevent").map(r => { const me = r.team1 === tn; const a = N(me ? r.pts1 : r.pts2), b = N(me ? r.pts2 : r.pts1);
      return {w: r.week, me: a, op: b, opp: me ? r.team2 : r.team1, m: a - b}; });
    if (!g.length) return;
    const w = g.filter(x => x.m > 0).length, l = g.filter(x => x.m < 0).length, avg = g.reduce((t, x) => t + x.me, 0) / g.length;
    const bw = by(g, x => x.m), wl = by(g, x => -x.m);
    showSummary(`${tn}, ${season} week by week`, "Every game this season. Bars above the line are wins (blue) and below are losses (red). Height is the margin.",
      [card("Record", `${w}-${l}`, `${g.length} games played`), card("Average score", f1(avg), "per week"),
       card("Biggest win", bw.m > 0 ? `+${f1(bw.m)}` : "—", bw.m > 0 ? `vs ${esc2(bw.opp)}, week ${bw.w}` : ""),
       card("Worst loss", wl.m < 0 ? f1(wl.m) : "—", wl.m < 0 ? `vs ${esc2(wl.opp)}, week ${wl.w}` : "")],
      box("Margin of victory or defeat by week", vbars(g.map(x => ({x: "Wk " + x.w, value: x.m, color: x.m >= 0 ? C.s1 : C.neg,
        tip: `Week ${x.w} vs ${x.opp}: ${f1(x.me)}–${f1(x.op)} (${x.m >= 0 ? "W" : "L"} by ${f1(Math.abs(x.m))})`})))));
  } else if (rep === "players") {
    const top = rows.slice().sort((a, b) => N(b.fpts) - N(a.fpts)), t1 = top[0];
    const pos = $("position").selectedOptions[0]?.textContent, stt = $("status").selectedOptions[0]?.textContent;
    showSummary(`${$("position").value ? pos : "Players"}: ${stt.toLowerCase()}`, `Fantasy points ${wk ? "in week " + wk : "for the season"}. The top 15 are shown in the chart and everyone is in the table below.`,
      [card("Top player", t1 ? f1(N(t1.fpts)) : "—", t1 ? `${esc2(t1.player)}, ${t1.pos} ${t1.nfl_team}` : ""), card("Players listed", rows.length, "")],
      box("Top 15 by fantasy points", hbar(top.slice(0, 15).map(r => ({label: `${r.player} (${r.pos})`, value: N(r.fpts), color: C.s1,
        tip: `${r.player}, ${r.pos} ${r.nfl_team}${r.owner ? ", " + r.owner : ""}: ${f1(N(r.fpts))}`})), {height: 15, gap: 4})));
  } else if (rep === "transactions") {
    const cnt = {}; rows.forEach(r => { const t = r.action === "drop" ? r.from : r.to; if (t && !/^(freeagents|waivers|team)$/.test(t)) cnt[t] = (cnt[t] || 0) + 1; });
    const items = Object.entries(cnt).sort((a, b) => b[1] - a[1]).map(([t, n]) => ({label: t, value: n, color: C.s1, tip: `${t}: ${n} moves`}));
    const adds = rows.filter(r => r.action === "add").length, drops = rows.filter(r => r.action === "drop").length, trades = rows.filter(r => r.tx_type === "trade").length;
    showSummary("Transactions", "Recent adds, drops and trades, newest first.",
      [card("Adds", adds, ""), card("Drops", drops, ""), card("Trade pieces", trades, ""), card("Most active", items[0] ? esc2(items[0].label) : "—", items[0] ? `${items[0].value} moves in this list` : "")],
      items.length ? box("Moves per team (in this list)", hbar(items, {valFmt: v => v})) : "");
  } else if (rep === "draft") {
    const rounds = Math.max(...rows.map(r => N(r.round))), first = rows.find(r => N(r.pick) === 1);
    const posCount = {}; rows.filter(r => N(r.round) <= 3).forEach(r => posCount[r.pos] = (posCount[r.pos] || 0) + 1);
    showSummary(`${season} draft`, "Every pick in order. The chart shows which positions went in the first 3 rounds.",
      [card("First overall pick", first ? esc2(first.player) : "—", first ? `${first.pos}, by ${esc2(first.team)}` : ""), card("Rounds", rounds, `${rows.length} picks`)],
      box("Positions taken in rounds 1–3", hbar(Object.entries(posCount).sort((a, b) => b[1] - a[1]).map(([p, n]) => ({label: p, value: n, color: C.s1})), {valFmt: v => v, labelW: 80})));
  } else if (rep === "teams") {
    const most = by(rows, r => N(r.moves));
    showSummary(`${season} teams and managers`, "Every team, who runs it, and how active they've been.",
      [card("Teams", rows.length, ""), card("Most roster moves", most.moves, `${esc2(most.team)}, ${esc2(most.manager)}`)],
      box("Roster moves this season", hbar([...rows].sort((a, b) => N(b.moves) - N(a.moves)).map(r => ({label: r.team, value: N(r.moves), color: C.s1, note: r.manager})), {valFmt: v => v})));
  } else if (rep === "settings") {
    showSummary("Scoring settings", "How many fantasy points each stat is worth in this league.", [card("Scored stats", rows.length, "")], "");
  }
}

// ============================================================ Team vs Team (this season)
function versusData(wp, st) {
  const A = teamName("team"), B = teamName("team2");
  const weeks = [...new Set(wp.rows.map(r => +r.week))].sort((a, b) => a - b);
  const get = (t, w) => wp.rows.find(r => r.team === t && +r.week === w);
  const rows = weeks.map(w => { const a = get(A, w), b = get(B, w);
    return {week: w, [A]: a ? N(a.points) : "", [`${A} vs`]: a ? a.opponent : "", [`${A} result`]: a?.result || "",
            [B]: b ? N(b.points) : "", [`${B} vs`]: b ? b.opponent : "", [`${B} result`]: b?.result || "",
            "head-to-head": a && a.opponent === B ? "⚔️ played each other" : ""}; });
  return {columns: rows.length ? Object.keys(rows[0]) : [], rows};
}
function renderVersus(wp, st) {
  const A = teamName("team"), B = teamName("team2"), {season} = ctxLabel();
  const sA = st.rows.find(r => r.team === A) || {}, sB = st.rows.find(r => r.team === B) || {};
  const done = r => r.result !== "";
  const ga = wp.rows.filter(r => r.team === A && done(r)), gb = wp.rows.filter(r => r.team === B && done(r));
  const pts = g => g.map(r => N(r.points)), avg = v => v.length ? v.reduce((a, b) => a + b, 0) / v.length : 0;
  const va = pts(ga), vb = pts(gb);
  const meets = ga.filter(r => r.opponent === B);
  const wk = [...new Set(wp.rows.map(r => +r.week))].sort((a, b) => a - b);
  const series = [{name: A, color: C.s1, values: wk.map(w => { const r = ga.find(x => +x.week === w); return r ? N(r.points) : null; })},
                  {name: B, color: C.s2, values: wk.map(w => { const r = gb.find(x => +x.week === w); return r ? N(r.points) : null; })}];
  const markIdx = meets.map(r => wk.indexOf(+r.week));
  const line = (label, a, b, better = "high", f = v => v) => {
    const na = N(a), nb = N(b), ab = better === "high" ? na > nb : better === "low" ? na < nb : false, bb = better === "high" ? nb > na : better === "low" ? nb < na : false;
    return `<div class="l ${ab ? "best" : ""}">${f(a)}</div><div class="m">${label}</div><div class="${bb ? "best" : ""}">${f(b)}</div>`;
  };
  const rec = s => `${s.W ?? "—"}-${s.L ?? "—"}${N(s.T) ? "-" + s.T : ""}`;
  const tape = `<div class="tape">
    <div class="l hd">${esc2(A)}<span class="chip" style="background:${C.s1}"></span></div><div class="m">${season}</div><div class="hd"><span class="chip" style="background:${C.s2}"></span>${esc2(B)}</div>
    ${line("Manager", esc2(sA.manager || ""), esc2(sB.manager || ""), "none")}
    ${line("Rank", sA.rank, sB.rank, "low")}
    <div class="l">${rec(sA)}</div><div class="m">Record</div><div>${rec(sB)}</div>
    ${line("Points for", sA.PF, sB.PF, "high", v => f1(N(v)))}
    ${line("Points against", sA.PA, sB.PA, "none", v => f1(N(v)))}
    ${line("Avg per week", avg(va), avg(vb), "high", f1)}
    ${line("Best week", va.length ? Math.max(...va) : 0, vb.length ? Math.max(...vb) : 0, "high", f1)}
    ${line("Worst week", va.length ? Math.min(...va) : 0, vb.length ? Math.min(...vb) : 0, "high", f1)}
    ${line("Weeks over 120", va.filter(v => v >= 120).length, vb.filter(v => v >= 120).length, "high")}
  </div>`;
  const outscored = wk.filter((w, i) => series[0].values[i] != null && series[1].values[i] != null && series[0].values[i] > series[1].values[i]).length;
  const both = wk.filter((w, i) => series[0].values[i] != null && series[1].values[i] != null).length;
  const meetTxt = meets.length ? meets.map(r => `Wk ${r.week}: ${r.result === "W" ? esc2(A) : r.result === "L" ? esc2(B) : "Tie"} ${f1(Math.max(N(r.points), N(r.opp_points)))}–${f1(Math.min(N(r.points), N(r.opp_points)))}`).join(", ") : "Haven't played each other yet this season";
  showSummary(`${A} vs ${B}, ${season}`, "Side by side for this season. Bold marks who's better on each line. The chart shows their scores every week, and shaded weeks are when they played each other.",
    [card("Head-to-head this season", meets.length ? `${meets.filter(r => r.result === "W").length}-${meets.filter(r => r.result === "L").length}` : "—", meetTxt, "hero"),
     card("Outscored the other", `${outscored} of ${both}`, `weeks ${esc2(A)} scored more than ${esc2(B)}`),
     card("Avg difference", `${avg(va) >= avg(vb) ? "+" : ""}${f1(avg(va) - avg(vb))}`, `${esc2(A)} per week vs ${esc2(B)}`)],
    tape + box("Weekly score race", legendHtml([[C.s1, A], [C.s2, B]]) + lines(series, wk.map(w => "Wk " + w), {mark: markIdx})) +
    `<div class="row" style="justify-content:flex-start"><button class="ghost" id="vsAllTime">See their all-time head-to-head</button></div>`);
  $("vsAllTime").onclick = async () => {
    navMark("h:h2h");
    showSection("history");
    if (!H) await loadHistory(false);
    if (!H) return;
    const pick = name => (H.people.find(p => p.latest_team === name) || {}).id;
    const a = pick(A), b = pick(B);
    if (a && b) { $("hA").value = a; $("hB").value = b; setView("h2h"); }
  };
}

// ============================================================ all-time H2H visuals
const _renderH2H = renderH2H;
renderH2H = function () {
  _renderH2H();
  const A = $("hA").value, B = $("hB").value;
  if (!H || A === B) { $("hViz").innerHTML = ""; return; }
  const s = h2hStats(A, B), a = NAME(A), b = NAME(B);
  if (!s.n) { $("hViz").innerHTML = ""; return; }
  const pw = v => 100 * v / s.n;
  const split = `<div class="split">
    ${s.w ? `<div style="flex:${s.w};background:${C.s1}" ${tipAttr(`${a}: ${s.w} wins`)}>${s.w} W</div>` : ""}
    ${s.t ? `<div style="flex:${s.t};background:${C.mute}" ${tipAttr(`${s.t} ties`)}>${s.t}</div>` : ""}
    ${s.l ? `<div style="flex:${s.l};background:${C.s2}" ${tipAttr(`${b}: ${s.l} wins`)}>${s.l} W</div>` : ""}</div>`;
  const bars = vbars(s.rows.map(r => ({x: `'${String(r.season).slice(2)} W${r.week}`, value: r.m, color: r.m >= 0 ? C.s1 : C.s2,
    tip: `${gameLbl(r)}: ${a} ${f1(r.me)} – ${b} ${f1(r.op)} (${r.m > 0 ? a : r.m < 0 ? b : "tie"}${r.m ? " by " + f1(Math.abs(r.m)) : ""})`})), {H: 180});
  // running series lead
  let run = 0; const lead = s.rows.map(r => run += r.r === "W" ? 1 : r.r === "L" ? -1 : 0);
  const leadBars = vbars(s.rows.map((r, i) => ({x: `'${String(r.season).slice(2)}`, value: lead[i], color: lead[i] >= 0 ? C.s1 : C.s2,
    tip: `After ${gameLbl(r)}: ${lead[i] > 0 ? a + " up " + lead[i] : lead[i] < 0 ? b + " up " + -lead[i] : "series tied"}`})), {H: 130});
  $("hViz").innerHTML = `<div class="summary">
    <div class="ttl">${esc2(a)} vs ${esc2(b)}</div>
    <div class="desc">Every meeting${$("hFilter").value !== "all" ? " (" + $("hFilter").selectedOptions[0].textContent.toLowerCase() + ")" : ""}, ${$("hFrom").value}–${$("hTo").value}. Blue is ${esc2(a)} and orange is ${esc2(b)}.</div>
    ${legendHtml([[C.s1, a + " wins"], [C.mute, "ties"], [C.s2, b + " wins"]])}${split}
    ${box("Margin in every game (up = " + a + " won, down = " + b + " won)", bars)}
    ${box("Who's ahead in the series over time", leadBars)}</div>`;
};

// ============================================================ stream mode
function setStream(on) {
  document.body.classList.toggle("stream", on);
  $("streamExit").classList.toggle("hidden", !on);
}
$("streamBtn").onclick = () => setStream(true);
$("streamExit").onclick = () => setStream(false);
document.addEventListener("keydown", e => { if (e.key === "Escape") setStream(false); });

// ============================================================ Team vs Team: any season or all-time (uses league history)
function fillVsYears(years) {
  const cur = $("season").value, keep = $("vsyear").value;
  const items = [["cur", `This season (${cur})`], ...years.filter(y => String(y) !== String(cur)).map(y => [String(y), String(y)]), ["all", "All-time (every season)"]];
  opts($("vsyear"), items); if ([...$("vsyear").options].some(o => o.value === keep)) $("vsyear").value = keep;
}
function personForSelect(sel) {
  const txt = $(sel).selectedOptions[0]?.textContent || "", [team, mgr] = txt.split(" — ");
  const p = H.people.find(p => p.latest_team === team) || H.people.find(p => p.name === mgr);
  if (!p) throw new Error(`Couldn't match "${team}" to a manager in league history.`);
  return p;
}
function tapeHtml(A, B, mid, rows) {
  const cell = (v, f) => v == null || v === "" ? "—" : f ? f(v) : esc2(v);
  return `<div class="tape">
    <div class="l hd">${esc2(A)}<span class="chip" style="background:${C.s1}"></span></div><div class="m">${esc2(mid)}</div><div class="hd"><span class="chip" style="background:${C.s2}"></span>${esc2(B)}</div>
    ${rows.map(([label, x, y, better, f]) => {
      const nx = typeof x === "number" ? x : NaN, ny = typeof y === "number" ? y : NaN, ok = !isNaN(nx) && !isNaN(ny);
      const ax = ok && (better === "high" ? nx > ny : better === "low" ? nx < ny : false), by_ = ok && (better === "high" ? ny > nx : better === "low" ? ny < nx : false);
      return `<div class="l ${ax ? "best" : ""}">${cell(x, f)}</div><div class="m">${esc2(label)}</div><div class="${by_ ? "best" : ""}">${cell(y, f)}</div>`;
    }).join("")}</div>`;
}
function oriented(pid, games) {
  return games.filter(g => g.a === pid || g.b === pid).map(g => { const s = side(g, pid);
    return {season: g.season, week: g.week, type: g.type, me: s.me, op: s.op, opp: s.opp, team: s.myTeam, r: res(s.me, s.op)}; });
}
const recStr = gs => { const w = gs.filter(g => g.r === "W").length, l = gs.filter(g => g.r === "L").length, t = gs.length - w - l; return `${w}-${l}${t ? "-" + t : ""}`; };
const avgOf = v => v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;

function renderVersusHist(mode) {
  const pA = personForSelect("team"), pB = personForSelect("team2"), A = pA.id, B = pB.id, a = pA.name, b = pB.name;
  const finish = (pid, yr) => (H.finishes.find(f => f.pid === pid && +f.season === +yr && f.finished) || {}).rank ?? null;
  if (mode !== "all") {
    const yr = +mode, gs = H.games.filter(g => g.season === yr), ga = oriented(A, gs), gb = oriented(B, gs);
    if (!ga.length || !gb.length) throw new Error(`${!ga.length ? a : b} wasn't in the league in ${yr}.`);
    const weeks = [...new Set([...ga, ...gb].map(g => g.week))].sort((x, y) => x - y);
    const at = w => ga.find(g => g.week === w), bt = w => gb.find(g => g.week === w);
    const meets = ga.filter(g => g.opp === B), reg = g => g.type === "regular";
    const va = ga.map(g => g.me), vb = gb.map(g => g.me);
    const tA = ga[ga.length - 1].team, tB = gb[gb.length - 1].team;
    const pw = gs => { const p = gs.filter(g => g.type === "playoffs"); return p.length ? recStr(p) : "—"; };
    DATA = {columns: ["week", `${a} (${tA})`, `${a} vs`, `${b} (${tB})`, `${b} vs`, "head-to-head"], rows: weeks.map(w => { const x = at(w), y = bt(w);
      return {week: w, [`${a} (${tA})`]: x ? x.me : "", [`${a} vs`]: x ? NAME(x.opp) : "", [`${b} (${tB})`]: y ? y.me : "", [`${b} vs`]: y ? NAME(y.opp) : "",
              "head-to-head": x && x.opp === B ? "⚔️ played each other" : ""}; })};
    sortCol = null; render();
    const outs = weeks.filter(w => at(w) && bt(w) && at(w).me > bt(w).me).length, both = weeks.filter(w => at(w) && bt(w)).length;
    const meetTxt = meets.length ? meets.map(m => `Wk ${m.week}${m.type !== "regular" ? " (" + m.type + ")" : ""}: ${m.r === "W" ? esc2(a) : m.r === "L" ? esc2(b) : "Tie"} ${f1(Math.max(m.me, m.op))}–${f1(Math.min(m.me, m.op))}`).join(", ") : `Didn't play each other in ${yr}`;
    showSummary(`${a} vs ${b}, ${yr}`, `${a} was "${tA}" and ${b} was "${tB}" that year. Bold marks who did better on each line. Shaded weeks in the chart are when they played each other.`,
      [card(`Head-to-head in ${yr}`, meets.length ? recStr(meets) : "—", meetTxt, "hero"),
       card("Outscored the other", `${outs} of ${both}`, `weeks ${esc2(a)} scored more than ${esc2(b)}`),
       card("Avg difference", `${avgOf(va) >= avgOf(vb) ? "+" : ""}${f1(avgOf(va) - avgOf(vb))}`, `${esc2(a)} per week vs ${esc2(b)}`)],
      tapeHtml(a, b, String(yr), [
        ["Team", tA, tB, "none"], ["Final finish", finish(A, yr), finish(B, yr), "low", v => ordinal(v)],
        ["Regular season", recStr(ga.filter(reg)), recStr(gb.filter(reg)), "none"], ["Playoffs", pw(ga), pw(gb), "none"],
        ["Points for (reg.)", ga.filter(reg).reduce((t, g) => t + g.me, 0), gb.filter(reg).reduce((t, g) => t + g.me, 0), "high", f1],
        ["Avg per week", avgOf(va), avgOf(vb), "high", f1], ["Best week", Math.max(...va), Math.max(...vb), "high", f1],
        ["Worst week", Math.min(...va), Math.min(...vb), "high", f1], ["Weeks over 120", va.filter(v => v >= 120).length, vb.filter(v => v >= 120).length, "high"]]) +
      box(`Weekly score race, ${yr}`, legendHtml([[C.s1, a], [C.s2, b]]) +
        lines([{name: a, color: C.s1, values: weeks.map(w => at(w)?.me ?? null)}, {name: b, color: C.s2, values: weeks.map(w => bt(w)?.me ?? null)}],
              weeks.map(w => "Wk " + w), {mark: meets.map(m => weeks.indexOf(m.week))})));
    return;
  }
  // ---- all-time
  const ga = oriented(A, H.games), gb = oriented(B, H.games), reg = g => g.type === "regular";
  const yrs = H.seasons.map(s => +s.season);
  const seasonAvg = (gs, y) => avgOf(gs.filter(g => g.season === y).map(g => g.me));
  const titles = pid => H.finishes.filter(f => f.pid === pid && f.finished && f.rank === 1).length;
  const best = pid => { const r = H.finishes.filter(f => f.pid === pid && f.finished && f.rank).map(f => f.rank); return r.length ? Math.min(...r) : null; };
  const nSeasons = gs => new Set(gs.map(g => g.season)).size;
  const pct = gs => { const r = gs.filter(reg); return r.length ? (r.filter(g => g.r === "W").length + r.filter(g => g.r === "T").length / 2) / r.length : null; };
  const h2h = ga.filter(g => g.opp === B), hw = h2h.filter(g => g.r === "W").length, hl = h2h.filter(g => g.r === "L").length;
  const po = gs => { const p = gs.filter(g => g.type === "playoffs"); return p.length ? recStr(p) : "—"; };
  DATA = {columns: ["season", `${a} team`, `${a} record`, `${a} avg`, `${a} finish`, `${b} team`, `${b} record`, `${b} avg`, `${b} finish`, "head-to-head that year"],
    rows: [...yrs].reverse().map(y => { const xa = ga.filter(g => g.season === y), xb = gb.filter(g => g.season === y), hh = xa.filter(g => g.opp === B);
      return {season: y, [`${a} team`]: xa[0]?.team ?? "—", [`${a} record`]: xa.length ? recStr(xa.filter(reg)) : "—", [`${a} avg`]: xa.length ? +avgOf(xa.map(g => g.me)).toFixed(1) : "",
              [`${a} finish`]: finish(A, y) ?? "", [`${b} team`]: xb[0]?.team ?? "—", [`${b} record`]: xb.length ? recStr(xb.filter(reg)) : "—",
              [`${b} avg`]: xb.length ? +avgOf(xb.map(g => g.me)).toFixed(1) : "", [`${b} finish`]: finish(B, y) ?? "", "head-to-head that year": hh.length ? recStr(hh) : ""}; })};
  sortCol = null; render();
  const lead = hw > hl ? `${esc2(a)} leads` : hl > hw ? `${esc2(b)} leads` : "Dead even";
  showSummary(`${a} vs ${b}, all-time`, `Every season both managers have played (${yrs[0]}–${yrs[yrs.length - 1]}), whatever their teams were called. Bold marks who's better on each line.`,
    [card("All-time head-to-head", h2h.length ? recStr(h2h) : "—", h2h.length ? `${lead}, ${h2h.length} games` : "never played each other", "hero"),
     card("Championships", `${titles(A)} – ${titles(B)}`, `${esc2(a)} – ${esc2(b)}`),
     card("Career avg difference", `${avgOf(ga.map(g => g.me)) >= avgOf(gb.map(g => g.me)) ? "+" : ""}${f1(avgOf(ga.map(g => g.me)) - avgOf(gb.map(g => g.me)))}`, `${esc2(a)} per week vs ${esc2(b)}`)],
    tapeHtml(a, b, "career", [
      ["Seasons", nSeasons(ga), nSeasons(gb), "none"], ["Regular season", recStr(ga.filter(reg)), recStr(gb.filter(reg)), "none"],
      ["Win %", pct(ga), pct(gb), "high", v => (100 * v).toFixed(1) + "%"], ["Playoff record", po(ga), po(gb), "none"],
      ["🏆 Titles", titles(A), titles(B), "high"], ["Best finish", best(A), best(B), "low", v => ordinal(v)],
      ["Avg per week", avgOf(ga.map(g => g.me)), avgOf(gb.map(g => g.me)), "high", f1],
      ["Best week ever", Math.max(...ga.map(g => g.me)), Math.max(...gb.map(g => g.me)), "high", f1],
      ["Worst week ever", Math.min(...ga.map(g => g.me)), Math.min(...gb.map(g => g.me)), "high", f1]]) +
    box("Average score by season", legendHtml([[C.s1, a], [C.s2, b]]) +
      lines([{name: a, color: C.s1, values: yrs.map(y => seasonAvg(ga, y))}, {name: b, color: C.s2, values: yrs.map(y => seasonAvg(gb, y))}], yrs.map(String))) +
    (h2h.length ? box(`Every meeting (up = ${a} won, down = ${b} won)`, vbars(h2h.map(g => ({x: `'${String(g.season).slice(2)} W${g.week}`, value: g.me - g.op,
      color: g.me >= g.op ? C.s1 : C.s2, tip: `${g.season} Wk ${g.week}${g.type !== "regular" ? " (" + g.type + ")" : ""}: ${a} ${f1(g.me)} – ${b} ${f1(g.op)}`})))) : ""));
}
const ordinal = n => n == null ? "—" : n + (["th", "st", "nd", "rd"][(n % 100 - 20) % 10] || ["th", "st", "nd", "rd"][n % 100] || "th");

// ============================================================ avatars
const initials = n => String(n || "?").split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0].toUpperCase()).join("");
const avatar = (name, logo) => logo ? `<span class="av"><img src="${esc2(logo)}" alt="" loading="lazy"></span>` : `<span class="av" aria-hidden="true">${esc2(initials(name))}</span>`;
const whoHtml = pid => { const p = H.peopleById[pid] || {}; return `<span class="who">${avatar(p.name, p.logo)}${esc2(p.name || pid)}</span>`; };

// ============================================================ median scoring
const medianOf = v => { const s = [...v].sort((a, b) => a - b), n = s.length; return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2; };
function playoffTeams(yr) { const s = new Set(); H.games.filter(g => g.season === yr && g.type === "playoffs").forEach(g => { s.add(g.a); s.add(g.b); }); return s; }
function playoffSpots(yr) {
  const n = playoffTeams(yr).size; if (n) return n;
  const prev = H.seasons.filter(s => s.finished).map(s => +s.season).sort((a, b) => b - a);
  for (const y of prev) { const m = playoffTeams(y).size; if (m) return m; }
  return 4;
}
function medianSeason(yr) {
  const gs = H.games.filter(g => g.season === yr && g.type === "regular");
  const weeks = [...new Set(gs.map(g => g.week))].sort((a, b) => a - b);
  const T = {}, medByWeek = {};
  const P = (pid, team) => T[pid] || (T[pid] = {pid, team, w: 0, l: 0, t: 0, mw: 0, ml: 0, mt: 0, pf: 0, wk: {}});
  for (const g of gs) for (const [me, op, ms, os, tm] of [[g.a, g.b, g.ap, g.bp, g.at], [g.b, g.a, g.bp, g.ap, g.bt]]) {
    const p = P(me, tm); p.team = tm; p.pf += ms; p[ms > os ? "w" : ms < os ? "l" : "t"]++; p.wk[g.week] = {s: ms};
  }
  for (const w of weeks) {
    const sc = Object.values(T).filter(p => p.wk[w]).map(p => p.wk[w].s), med = medianOf(sc); medByWeek[w] = med;
    Object.values(T).forEach(p => { const c = p.wk[w]; if (!c) return; c.d = c.s > med ? 1 : c.s < med ? -1 : 0; p[c.d > 0 ? "mw" : c.d < 0 ? "ml" : "mt"]++; });
  }
  const pct = (w, l, t) => (w + l + t) ? (w + t / 2) / (w + l + t) : 0;
  const rows = Object.values(T);
  rows.forEach(p => { p.pct = pct(p.w, p.l, p.t); p.cw = p.w + p.mw; p.cl = p.l + p.ml; p.ct = p.t + p.mt; p.cpct = pct(p.cw, p.cl, p.ct); });
  [...rows].sort((a, b) => b.pct - a.pct || b.pf - a.pf).forEach((p, i) => p.seed = i + 1);
  [...rows].sort((a, b) => b.cpct - a.cpct || b.pf - a.pf).forEach((p, i) => p.mseed = i + 1);
  const spots = playoffSpots(yr);
  rows.forEach(p => { p.inA = p.seed <= spots; p.inM = p.mseed <= spots; p.delta = p.seed - p.mseed; });
  return {yr, weeks, rows, spots, medByWeek, finished: !!(H.seasons.find(s => +s.season === yr) || {}).finished};
}
const rec = (w, l, t) => `${w}-${l}${t ? "-" + t : ""}`;
const deltaHtml = d => d > 0 ? `<span class="delta-up">▲ ${d}</span>` : d < 0 ? `<span class="delta-down">▼ ${-d}</span>` : `<span class="small">no change</span>`;

// slope chart: actual seed (left) -> median seed (right)
function slope(rows, spots) {
  const n = rows.length, rowH = 30, T = 34, W = 760, xL = 250, xR = 510, H = T + n * rowH + 10;
  const y = seed => T + (seed - 0.5) * rowH;
  const col = d => d > 0 ? C.s1 : d < 0 ? C.neg : "#4a5b78";
  let s = `<text x="${xL}" y="16" text-anchor="end" class="lbl" style="font-weight:600">Actual seed</text>
           <text x="${xR}" y="16" class="lbl" style="font-weight:600">With median games</text>`;
  const cut = T + spots * rowH;
  s += `<line x1="20" x2="${W - 20}" y1="${cut}" y2="${cut}" stroke="${getComputedStyle(document.body).getPropertyValue("--gold")}" stroke-dasharray="5 5" stroke-width="1.5" opacity=".8"/>
        <text x="${W - 20}" y="${cut - 6}" text-anchor="end" style="fill:var(--gold);font-weight:600">Playoff line</text>`;
  const byDelta = [...rows].sort((a, b) => Math.abs(a.delta) - Math.abs(b.delta));  // draw movers on top
  for (const p of byDelta) {
    const c = col(p.delta), y1 = y(p.seed), y2 = y(p.mseed), nm = NAME(p.pid);
    const tip = `${nm}: seed ${p.seed} → ${p.mseed} (${rec(p.w, p.l, p.t)} actual, ${rec(p.cw, p.cl, p.ct)} with median games)`;
    s += `<path d="M${xL + 12},${y1} C${(xL + xR) / 2},${y1} ${(xL + xR) / 2},${y2} ${xR - 12},${y2}" fill="none" stroke="${c}" stroke-width="${p.delta ? 3 : 2}" opacity="${p.delta ? 1 : .55}"/>
          <circle cx="${xL + 12}" cy="${y1}" r="5" fill="${c}" stroke="var(--panel)" stroke-width="2"/><circle cx="${xR - 12}" cy="${y2}" r="5" fill="${c}" stroke="var(--panel)" stroke-width="2"/>
          <text x="${xL - 4}" y="${y1 + 4}" text-anchor="end" class="lbl">${p.seed}. ${esc2(nm)}</text>
          <text x="${xR + 4}" y="${y2 + 4}" class="lbl">${p.mseed}. ${esc2(nm)} ${p.delta ? `<tspan style="fill:${c};font-weight:700">${p.delta > 0 ? "▲" : "▼"}${Math.abs(p.delta)}</tspan>` : ""}</text>
          <rect x="${xL - 200}" y="${Math.min(y1, y2) - rowH / 2}" width="${xR + 200 - xL + 200}" height="${Math.abs(y2 - y1) + rowH}" fill="transparent" ${tipAttr(tip)}/>`;
  }
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

// above/below the median, week by week
function medianGrid(m) {
  const rows = [...m.rows].sort((a, b) => a.mseed - b.mseed), cw = Math.max(34, Math.min(50, 620 / m.weeks.length)), L = 170, T = 20, ch = 22;
  const W = L + cw * m.weeks.length, H = T + (rows.length + 1) * (ch + 2) + 6;
  let s = m.weeks.map((w, j) => `<text x="${L + cw * j + cw / 2}" y="13" text-anchor="middle">Wk ${w}</text>`).join("");
  rows.forEach((p, i) => {
    const yy = T + i * (ch + 2);
    s += `<text class="lbl" x="${L - 8}" y="${yy + ch / 2 + 4}" text-anchor="end">${esc2(NAME(p.pid))}</text>`;
    m.weeks.forEach((w, j) => { const c = p.wk[w]; if (!c) return;
      const fill = c.d > 0 ? "#2f6fbf" : c.d < 0 ? "#a9474b" : "#3a4a66";
      s += `<rect x="${L + cw * j + 1}" y="${yy}" width="${cw - 2}" height="${ch}" rx="3" fill="${fill}" ${tipAttr(`${NAME(p.pid)}, week ${w}: ${f1(c.s)} (median ${f1(m.medByWeek[w])}) ${c.d > 0 ? "above" : c.d < 0 ? "below" : "equal"}`)}/>
            <text x="${L + cw * j + cw / 2}" y="${yy + ch / 2 + 4}" text-anchor="middle" style="fill:#fff;font-size:11px;pointer-events:none">${Math.round(c.s)}</text>`; });
  });
  const yy = T + rows.length * (ch + 2) + 4;
  s += `<text x="${L - 8}" y="${yy + ch / 2 + 4}" text-anchor="end" style="fill:var(--gold);font-weight:600">League median</text>`;
  m.weeks.forEach((w, j) => s += `<text x="${L + cw * j + cw / 2}" y="${yy + ch / 2 + 4}" text-anchor="middle" style="fill:var(--gold);font-size:11px;font-weight:600">${Math.round(m.medByWeek[w])}</text>`);
  return legendHtml([["#2f6fbf", "Above the median (extra win)"], ["#a9474b", "Below the median (extra loss)"]]) + `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

// horizontal bars around zero, names on the left
function hdiverge(items, {valFmt = v => (v > 0 ? "+" : "") + v} = {}) {
  const W = 720, L = 190, mid = L + (W - L - 60) / 2, half = (W - L - 60) / 2, h = 18, gap = 6, H = items.length * (h + gap);
  const mx = Math.max(1, ...items.map(i => Math.abs(i.value)));
  let s = `<line x1="${mid}" x2="${mid}" y1="0" y2="${H}" stroke="#556273"/>`;
  items.forEach((it, i) => {
    const y = i * (h + gap), w = Math.max(2, half * Math.abs(it.value) / mx), x = it.value >= 0 ? mid : mid - w;
    s += `<text class="lbl" x="${L - 10}" y="${y + h / 2 + 4}" text-anchor="end">${esc2(it.label)}</text>
          <rect x="${x}" y="${y}" width="${it.value ? w : 2}" height="${h}" rx="4" fill="${it.value > 0 ? C.s1 : it.value < 0 ? C.neg : "#4a5b78"}" ${tipAttr(it.tip)}/>
          <text class="val" x="${it.value > 0 ? mid + w + 6 : mid + 6}" y="${y + h / 2 + 4}" text-anchor="start">${valFmt(it.value)}</text>`;
  });
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" style="max-width:${W}px">${s}</svg>`;
}

function renderMedian() {
  const sel = $("mSeason").value;
  if (sel === "all") return renderMedianAll();
  const m = medianSeason(+sel);
  if (!m.rows.length) { $("mBody").innerHTML = `<div class="msg">No finished regular-season games in ${sel} yet.</div>`; return; }
  const by = (arr, f) => arr.reduce((a, b) => f(b) > f(a) ? b : a);
  const up = by(m.rows, p => p.delta), down = by(m.rows, p => -p.delta);
  const ins = m.rows.filter(p => p.inM && !p.inA), outs = m.rows.filter(p => p.inA && !p.inM);
  const steady = by(m.rows, p => p.mw - p.ml);
  const field = ins.length ? `${ins.map(p => NAME(p.pid)).join(" and ")} in, ${outs.map(p => NAME(p.pid)).join(" and ")} out` : "Same playoff teams";
  const tbl = [...m.rows].sort((a, b) => a.mseed - b.mseed).map(p => `<tr>
      <td class="num">${p.mseed}</td><td>${deltaHtml(p.delta)}</td><td>${whoHtml(p.pid)}</td><td class="small">${esc2(p.team || "")}</td>
      <td class="num">${rec(p.w, p.l, p.t)}</td><td class="num">${rec(p.mw, p.ml, p.mt)}</td><td class="num"><b>${rec(p.cw, p.cl, p.ct)}</b></td>
      <td class="num">${f1(p.pf)}</td>
      <td>${p.inM && !p.inA ? '<span class="tag in">makes playoffs</span>' : p.inA && !p.inM ? '<span class="tag out">misses playoffs</span>' : p.inM ? '<span class="small">in</span>' : ""}</td></tr>`).join("");
  $("mBody").innerHTML = `<div class="summary">
    <div class="ttl">${m.yr} with median scoring</div>
    <div class="desc">${m.finished ? "Regular season" : "Season so far"}, ${m.weeks.length} weeks. ${m.spots} teams make the playoffs${playoffTeams(m.yr).size ? "" : " (based on last season)"}. Seeds go by record, then points scored, so your league's tiebreakers may differ slightly.</div>
    <div class="cards">
      ${card("Playoff picture", ins.length ? `${ins.length} change${ins.length > 1 ? "s" : ""}` : "No change", esc2(field), "hero")}
      ${card("Biggest climber", up.delta > 0 ? `▲ ${up.delta}` : "—", up.delta > 0 ? `${esc2(NAME(up.pid))}, seed ${up.seed} to ${up.mseed}` : "nobody moves up")}
      ${card("Biggest drop", down.delta < 0 ? `▼ ${-down.delta}` : "—", down.delta < 0 ? `${esc2(NAME(down.pid))}, seed ${down.seed} to ${down.mseed}` : "nobody moves down")}
      ${card("Most weeks above the median", `${steady.mw} of ${m.weeks.length}`, esc2(NAME(steady.pid)))}
    </div>
    ${box("How the seeds move", slope(m.rows, m.spots))}
    ${box("Every week against the median", medianGrid(m))}
    <div class="chartbox"><div class="ctitle">Standings with median games</div>
      <div class="tablewrap" style="max-height:none"><table><thead><tr><th>seed</th><th>change</th><th>manager</th><th>team</th><th>actual</th><th>vs median</th><th>combined</th><th>points</th><th></th></tr></thead><tbody>${tbl}</tbody></table></div></div>
  </div>`;
}

function renderMedianAll() {
  const yrs = H.seasons.filter(s => s.finished).map(s => +s.season);
  const agg = {};
  for (const y of yrs) for (const p of medianSeason(y).rows) {
    const a = agg[p.pid] || (agg[p.pid] = {pid: p.pid, n: 0, w: 0, l: 0, t: 0, cw: 0, cl: 0, ct: 0, pa: 0, pm: 0, seedDelta: 0});
    a.n++; a.w += p.w; a.l += p.l; a.t += p.t; a.cw += p.cw; a.cl += p.cl; a.ct += p.ct; a.pa += p.inA; a.pm += p.inM; a.seedDelta += p.delta;
  }
  const rows = Object.values(agg).map(a => ({...a, pct: (a.w + a.t / 2) / Math.max(1, a.w + a.l + a.t), cpct: (a.cw + a.ct / 2) / Math.max(1, a.cw + a.cl + a.ct), trips: a.pm - a.pa}));
  if (!rows.length) { $("mBody").innerHTML = `<div class="msg">No finished seasons yet.</div>`; return; }
  const by = (arr, f) => arr.reduce((a, b) => f(b) > f(a) ? b : a);
  const gain = by(rows, r => r.trips), loss = by(rows, r => -r.trips), robbed = by(rows, r => r.cpct - r.pct);
  const items = [...rows].sort((a, b) => b.trips - a.trips || b.seedDelta - a.seedDelta).map(r => ({label: NAME(r.pid), value: r.trips,
    tip: `${NAME(r.pid)}: ${r.pa} playoff trips actually, ${r.pm} with median scoring (${r.n} seasons)`}));
  const tbl = [...rows].sort((a, b) => b.cpct - a.cpct).map(r => `<tr><td>${whoHtml(r.pid)}</td><td class="num">${r.n}</td>
      <td class="num">${rec(r.w, r.l, r.t)}</td><td class="num">${(100 * r.pct).toFixed(1)}%</td><td class="num"><b>${rec(r.cw, r.cl, r.ct)}</b></td><td class="num">${(100 * r.cpct).toFixed(1)}%</td>
      <td class="num">${r.pa}</td><td class="num">${r.pm}</td><td>${r.trips ? deltaHtml(r.trips) : '<span class="small">same</span>'}</td></tr>`).join("");
  $("mBody").innerHTML = `<div class="summary">
    <div class="ttl">Every season with median scoring</div>
    <div class="desc">${yrs.length} finished seasons (${Math.min(...yrs)} to ${Math.max(...yrs)}), regular season only. Playoff trips use each season's playoff size, seeded by record, then points.</div>
    <div class="cards">
      ${card("Would gain the most playoff trips", gain.trips > 0 ? `+${gain.trips}` : "—", gain.trips > 0 ? esc2(NAME(gain.pid)) : "nobody gains", "hero")}
      ${card("Would lose the most", loss.trips < 0 ? `${loss.trips}` : "—", loss.trips < 0 ? esc2(NAME(loss.pid)) : "nobody loses a trip")}
      ${card("Most underrated by the schedule", `+${(100 * (robbed.cpct - robbed.pct)).toFixed(1)}%`, `${esc2(NAME(robbed.pid))}'s win % with median games`)}
    </div>
    ${box("Playoff trips gained or lost with median scoring", hdiverge(items))}
    <div class="chartbox"><div class="ctitle">Career records, actual and with median games</div>
      <div class="tablewrap" style="max-height:none"><table><thead><tr><th>manager</th><th>seasons</th><th>actual</th><th>win %</th><th>with median</th><th>win %</th><th>playoff trips</th><th>with median</th><th>change</th></tr></thead><tbody>${tbl}</tbody></table></div></div>
  </div>`;
}
$("mSeason").onchange = () => renderHistory();

// ============================================================ sidebar navigation
function showSection(n) {
  $("goBtn").classList.toggle("hidden", n !== "reports");
  $("tab-reports").classList.toggle("hidden", n !== "reports");
  $("tab-history").classList.toggle("hidden", n !== "history");
}
function navMark(key) {
  let label = "";
  document.querySelectorAll(".nav").forEach(b => { const on = b.dataset.go === key; b.classList.toggle("on", on); if (on) label = b.textContent; });
  if (label) $("pageTitle").textContent = label;
}
async function navTo(key) {
  const [kind, v] = key.split(":");
  navMark(key);
  if (kind === "r") {
    showSection("reports");
    $("report").value = v; toggleFields(); go();
  } else {
    showSection("history");
    if (!H) await loadHistory(false);
    if (H) setView(v);
  }
}
document.querySelectorAll(".nav").forEach(b => b.onclick = () => navTo(b.dataset.go));
// filters reload the open report as soon as they change
["team", "team2", "vsyear", "week", "position", "status", "sort", "txtype", "count", "search"].forEach(id =>
  $(id).addEventListener("change", () => { if (!$("tab-reports").classList.contains("hidden")) go(); }));
$("league").addEventListener("change", () => setTimeout(() => {
  const cur = document.querySelector(".nav.on"); if (cur && cur.dataset.go.startsWith("r:")) navTo(cur.dataset.go);
}, 400));

// ============================================================ schedule swap
function swapSeason(yr) {
  const gs = H.games.filter(g => g.season === yr && g.type === "regular");
  const weeks = [...new Set(gs.map(g => g.week))].sort((a, b) => a - b);
  const sc = {}, opp = {}, team = {};
  for (const g of gs) {
    (sc[g.a] ||= {})[g.week] = g.ap; (sc[g.b] ||= {})[g.week] = g.bp;
    (opp[g.a] ||= {})[g.week] = g.b; (opp[g.b] ||= {})[g.week] = g.a;
    team[g.a] = g.at; team[g.b] = g.bt;
  }
  const ids = Object.keys(sc);
  const recFor = (r, c) => {  // r's scores against c's schedule
    let w = 0, l = 0, t = 0;
    for (const wk of weeks) {
      if (sc[r][wk] == null || !opp[c] || opp[c][wk] == null) continue;
      let o = opp[c][wk]; if (o === r) o = c;           // would play itself: plays the schedule's owner
      if (o === r || sc[o]?.[wk] == null) continue;
      const a = sc[r][wk], b = sc[o][wk]; if (a > b) w++; else if (a < b) l++; else t++;
    }
    return {w, l, t, pct: (w + l + t) ? (w + t / 2) / (w + l + t) : 0};
  };
  const M = {}; ids.forEach(r => { M[r] = {}; ids.forEach(c => M[r][c] = recFor(r, c)); });
  // all-play: every team every week
  const allPlay = {}; ids.forEach(r => { let w = 0, l = 0, t = 0;
    for (const wk of weeks) for (const o of ids) { if (o === r || sc[r][wk] == null || sc[o][wk] == null) continue; const a = sc[r][wk], b = sc[o][wk]; if (a > b) w++; else if (a < b) l++; else t++; }
    allPlay[r] = {w, l, t, pct: (w + l + t) ? (w + t / 2) / (w + l + t) : 0}; });
  return {yr, weeks, ids, M, team, allPlay};
}
function renderSwap() {
  const yr = +$("sSeason").value; if (!yr) return;
  const S = swapSeason(yr);
  if (!S.ids.length) { $("sBody").innerHTML = `<div class="msg">No finished regular-season games in ${yr} yet.</div>`; return; }
  const n = S.ids.length;
  const order = [...S.ids].sort((a, b) => S.M[b][b].pct - S.M[a][a].pct || NAME(a).localeCompare(NAME(b)));
  const avgPct = r => S.ids.reduce((t, c) => t + S.M[r][c].pct, 0) / n;
  const schedEase = c => S.ids.filter(r => r !== c).reduce((t, r) => t + S.M[r][c].w - S.M[r][r].w, 0) / (n - 1);  // extra wins others get from c's schedule
  const by = (arr, f) => arr.reduce((a, b) => f(b) > f(a) ? b : a);
  const easiest = by(S.ids, schedEase), hardest = by(S.ids, c => -schedEase(c));
  const avgWins = r => S.ids.reduce((t, c) => t + S.M[r][c].w, 0) / n;
  const robbed = by(S.ids, r => avgWins(r) - S.M[r][r].w), lucky = by(S.ids, r => S.M[r][r].w - avgWins(r));
  const bestFor = r => by(S.ids, c => S.M[r][c].pct), worstFor = r => by(S.ids, c => -S.M[r][c].pct);
  const games = S.weeks.length;
  const cell = (r, c) => {
    const x = S.M[r][c], act = S.M[r][r], d = x.w - act.w;
    const bg = r === c ? "rgba(242,182,64,.16)" : d > 0 ? `rgba(51,140,237,${Math.min(.55, .12 + .1 * d)})` : d < 0 ? `rgba(235,98,99,${Math.min(.5, .1 + .1 * -d)})` : "transparent";
    const tip = r === c ? `${NAME(r)}'s actual record: ${rec(x.w, x.l, x.t)}` : `${NAME(r)} with ${NAME(c)}'s schedule: ${rec(x.w, x.l, x.t)} (${d > 0 ? "+" : ""}${d} wins vs actual)`;
    return `<td class="num" style="background:${bg};text-align:center;${r === c ? "font-weight:700;color:var(--gold)" : ""}" ${tipAttr(tip)}>${rec(x.w, x.l, x.t)}</td>`;
  };
  const head = `<tr><th style="position:sticky;left:0;z-index:2">Team's scores \\ schedule</th>${order.map(c => `<th style="text-align:center" title="${esc2(S.team[c] || "")}">${esc2(NAME(c))}</th>`).join("")}<th style="text-align:center">All-play</th><th>Best schedule</th></tr>`;
  const body = order.map(r => { const b = bestFor(r), ap = S.allPlay[r];
    return `<tr><th style="position:sticky;left:0;background:var(--panel2);text-align:left">${whoHtml(r)}</th>${order.map(c => cell(r, c)).join("")}
      <td class="num" style="text-align:center">${(100 * ap.pct).toFixed(0)}%</td><td class="small">${esc2(NAME(b))}'s (${rec(S.M[r][b].w, S.M[r][b].l, S.M[r][b].t)})</td></tr>`; }).join("");
  const range = r => { const ws = S.ids.map(c => S.M[r][c].w); return [Math.min(...ws), Math.max(...ws)]; };
  const rows = order.map(r => { const [lo, hi] = range(r), act = S.M[r][r].w; return {label: NAME(r), lo, hi, act}; });
  // range chart: each team's possible wins across all schedules, actual marked
  const W = 720, L = 150, plotW = W - L - 40, h = 22, gap = 6, Hh = rows.length * (h + gap) + 26, x = v => L + plotW * v / games;
  let svg = ""; for (let t = 0; t <= games; t += Math.max(1, Math.round(games / 7))) svg += `<line x1="${x(t)}" x2="${x(t)}" y1="0" y2="${Hh - 22}" stroke="var(--grid)"/><text x="${x(t)}" y="${Hh - 6}" text-anchor="middle">${t}</text>`;
  rows.forEach((r, i) => { const y = i * (h + gap);
    svg += `<text class="lbl" x="${L - 10}" y="${y + h / 2 + 4}" text-anchor="end">${esc2(r.label)}</text>
      <rect x="${x(r.lo)}" y="${y + 6}" width="${Math.max(3, x(r.hi) - x(r.lo))}" height="${h - 12}" rx="5" fill="#2b4a78" ${tipAttr(`${r.label}: between ${r.lo} and ${r.hi} wins depending on schedule; actually ${r.act}`)}/>
      <circle cx="${x(r.act)}" cy="${y + h / 2}" r="7" fill="var(--gold)" stroke="var(--panel)" stroke-width="2" ${tipAttr(`${r.label}: actual ${r.act} wins`)}/>`; });
  const rangeSvg = `<svg class="chart" viewBox="0 0 ${W} ${Hh}" style="max-width:${W}px">${svg}</svg>`;
  $("sBody").innerHTML = `<div class="summary">
    <div class="ttl">${yr} schedule swap</div>
    <div class="desc">${games} regular-season weeks. Read across a row to see that team's record with every other team's schedule. Gold is their actual record, blue cells are better than actual, red are worse. Hover any cell for details.</div>
    <div class="cards">
      ${card("Most robbed by the schedule", `+${(avgWins(robbed) - S.M[robbed][robbed].w).toFixed(1)} wins`, `${esc2(NAME(robbed))} averages that many more wins across every schedule. ${rec(S.M[robbed][robbed].w, S.M[robbed][robbed].l, S.M[robbed][robbed].t)} actual, best possible ${rec(S.M[robbed][bestFor(robbed)].w, S.M[robbed][bestFor(robbed)].l, S.M[robbed][bestFor(robbed)].t)}`, "hero")}
      ${card("Luckiest with their schedule", esc2(NAME(lucky)), `${(S.M[lucky][lucky].w - avgWins(lucky)).toFixed(1)} more wins than average. ${rec(S.M[lucky][lucky].w, S.M[lucky][lucky].l, S.M[lucky][lucky].t)} actual, worst case ${rec(S.M[lucky][worstFor(lucky)].w, S.M[lucky][worstFor(lucky)].l, S.M[lucky][worstFor(lucky)].t)}`)}
      ${card("Easiest schedule to have", esc2(NAME(easiest)) + "'s", `other teams gain ${schedEase(easiest).toFixed(1)} wins on average with it`)}
      ${card("Toughest schedule to have", esc2(NAME(hardest)) + "'s", `other teams lose ${(-schedEase(hardest)).toFixed(1)} wins on average with it`)}
    </div>
    ${box("Possible wins with any schedule (bar) and actual wins (gold dot)", rangeSvg)}
    <div class="chartbox"><div class="ctitle">Every team with every schedule</div>
      <div class="tablewrap" style="max-height:none"><table><thead>${head}</thead><tbody>${body}</tbody></table></div></div>
  </div>`;
}
$("sSeason").onchange = () => renderHistory();

init().catch(e => showErr($("err"), e));
</script>
</body></html>
"""


def main():
    import socket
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
