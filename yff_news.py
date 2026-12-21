"""
yff_news.py - NFL injury news for The Weekly, from NBC Sports' Rotoworld player news.

Yahoo's API gives a player's injury status and a one-word note, never the news itself, so it can't say a player
got hurt during a game. Rotoworld's player news (much of Yahoo's news comes from it) does: "left Sunday's game with
a knee injury and did not return". This module reads the public injury news list
(https://www.nbcsports.com/fantasy/football/player-news, filtered to Injury) a page at a time, newest first,
going back only as far as the weeks it was asked about, gently (one page every NEWS_INTERVAL seconds), and keeps
just what each item says. Nothing is sent: no keys, no league data, only page requests.

The Weekly uses it to tell when a starter went down mid-game (in_game()), and only reports what the item says.
Standard library only.
"""

import datetime
import html
import re
import time
import urllib.request

NEWS_URL = "https://www.nbcsports.com/fantasy/football/player-news?f0=INJURY&p={page}"
NEWS_INTERVAL = 1.2     # seconds between page requests
MAX_PAGES = 40          # about a week and a half of injury news (each page is a big download, so no more)
MAX_AGE_DAYS = 10       # weeks that ended longer ago than this are too deep in the list to fetch
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LegacyFootball (personal league stats app)"

POSITIONS = {"quarterback": "QB", "running back": "RB", "wide receiver": "WR", "tight end": "TE", "kicker": "K",
             "fullback": "RB"}

# what an item says when a player got hurt during the game (not at practice, not before it)
IN_GAME = re.compile(
    r"\b(left|exited|departed)\b[^.]{0,60}\b(game|contest|loss|win|victory|defeat|matchup|quarter|half)\b"
    r"|\bdid(n't| not) return\b|\b(won't|will not|would not|wouldn't) return\b|\b(questionable|doubtful|ruled out) to return\b"
    r"|\bcarted off\b|\bwas carted\b|\bgot hurt (in|during)\b|\bwent down (in|during|with)\b"
    r"|\bsuffered an? [^.]{0,40}\b(during|in) (the )?(first|second|third|fourth|1st|2nd|3rd|4th|opening|final) (quarter|half)"
    r"|\b(injured|hurt) (in|during) (sunday|monday|thursday|saturday|friday)'s (game|loss|win|victory|defeat|contest|matchup)"
    r"|\bsuffered an? [^.]{0,40}\b(in|during) (sunday|monday|thursday|saturday|friday)'s (game|loss|win|victory|defeat|contest|matchup)"
    r"|\b(remainder|rest) of (the|sunday's|monday's|thursday's|saturday's) (game|contest|loss|win)\b", re.I)
NOT_IN_GAME = re.compile(r"\bpractice\b|\bwarmups?\b|\bpregame\b|\binactive\b", re.I)
BODY = re.compile(r"\(([a-z][a-z /-]{2,24})\)")
BODY_WITH = re.compile(r"\b(?:with|suffered|sustained|aggravated) an? ([a-z][a-z /-]{2,24}?) (injury|issue|strain|sprain|contusion|bruise)\b", re.I)


def _text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _one(pat, s):
    m = re.search(pat, s, re.S)
    return _text(m.group(1)) if m else ""


def parse(page):
    """One page of the news list -> items: name, team, pos, date (ISO, UTC), type, headline, analysis, url."""
    out = []
    for block in re.split(r'<div class="PlayerNewsPost"[\s>]', page or "")[1:]:
        first = _one(r'PlayerNewsPost-firstName">(.*?)</span>', block)
        last = _one(r'PlayerNewsPost-lastName">(.*?)</span>', block)
        date = re.search(r'PlayerNewsPost-date"[^>]*data-date="([^"]+)"', block)
        if not (first or last) or not date:
            continue
        analysis = re.search(r'PlayerNewsPost-analysis">(.*?)<div class="PlayerNewsPost-author"', block, re.S)
        pos = _one(r'PlayerNewsPost-position">(.*?)</span>', block)
        url = re.search(r'PlayerNewsPost-moreNewsLink"[^>]*href="([^"]+)"', block) or re.search(r'href="(https://www\.nbcsports\.com/nfl/[^"]+)"', block)
        out.append({"name": f"{first} {last}".strip(), "team": _one(r'PlayerNewsPost-team-abbr">(.*?)</span>', block).upper(),
                    "pos": POSITIONS.get(pos.lower(), pos), "date": date.group(1),
                    "type": _one(r'PlayerNewsPost-type">(.*?)</div>', block),
                    "headline": _one(r'PlayerNewsPost-headline">(.*?)</h3>', block)[:400],
                    "analysis": _text(analysis.group(1))[:900] if analysis else "",
                    "url": html.unescape(url.group(1)).split("/news")[0] if url else ""})
    return out


def fetch_page(page):
    req = urllib.request.Request(NEWS_URL.format(page=page), headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def when(item):
    try:
        return datetime.datetime.fromisoformat(item["date"].replace("Z", "+00:00"))
    except (KeyError, ValueError, AttributeError):
        return None


def collect(since, fetch=fetch_page, sleep=time.sleep, max_pages=MAX_PAGES):
    """Injury news newer than `since` (an aware datetime), newest first, a page at a time; stops at the first page
    that reaches back past `since`. Returns (items, complete): complete is False if it ran out of pages first."""
    items = []
    for p in range(1, max_pages + 1):
        if p > 1:
            sleep(NEWS_INTERVAL)
        got = parse(fetch(p))
        if not got:
            return items, True
        items += [x for x in got if (when(x) or since) >= since]
        oldest = min((when(x) for x in got if when(x)), default=None)
        if oldest is not None and oldest < since:
            return items, True
    return items, False


def norm_name(s):
    s = re.sub(r"[.'’]", "", str(s or "").lower())
    s = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", " ", s)
    return re.sub(r"[^a-z]+", " ", s).strip()


IDP = {"DEF", "D", "DB", "LB", "DL", "DE", "DT", "CB", "S"}
TEAM_SAME = {"LA": "LAR", "LAR": "LAR", "WSH": "WAS", "WAS": "WAS", "JAC": "JAX", "JAX": "JAX", "ARZ": "ARI", "ARI": "ARI"}


def same_team(a, b):
    a, b = str(a or "").upper(), str(b or "").upper()
    return not a or not b or TEAM_SAME.get(a, a) == TEAM_SAME.get(b, b)


def in_game(item):
    """True when the item says the player got hurt during a game."""
    t = f"{item.get('headline', '')} {item.get('analysis', '')}"
    return bool(IN_GAME.search(t)) and not NOT_IN_GAME.search(item.get("headline", ""))


def body_part(item):
    for s in (item.get("headline", ""), item.get("analysis", "")):
        m = BODY.search(s) or BODY_WITH.search(s)
        if m:
            return m.group(1).lower().strip()
    return ""


def hurt_mid_game(news, player, start, end):
    """The news item saying this starter got hurt during that week's games, or None. `news`: the week's items;
    start/end: the week's dates (aware datetimes); items up to two days after the week still count."""
    nm = norm_name(player.get("name"))
    for x in news or []:
        if norm_name(x.get("name")) != nm or not same_team(x.get("team"), player.get("nfl")):
            continue
        mine = {s.strip() for s in str(player.get("pos") or "").split(",") if s.strip()}
        if mine and (x.get("pos") not in mine if x.get("pos") in POSITIONS.values() else not mine & IDP):
            continue   # a linebacker Josh Allen is not the quarterback Josh Allen
        t = when(x)
        if t and start <= t <= end and in_game(x):
            return x
    return None
